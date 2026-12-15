"""다정한 덫 — 자유 입력 대화 서버 (12/12)

교단 만들기 대화 구조(판정 → 대사, 코드는 안전망만)를 '포교당하는 쪽' 게임에 맞게 옮긴 것.
한 차례 = ① 판정 judge (내 말이 경계/망설임/동조 중 무엇인지 + 이 자리 대화를 끝낼지)
          ② 대사 speak (상대 인물이 장면 대본·목표·말투·기억·근거 사례로 한 줄 답)
          ③ 기억 memory (포교자의 '기록 노트'를 긴 요약으로 갱신 — 실제 사례처럼 상담 내용이 쌓여 공유된다)
대본이 뼈대를 쥔다: LLM은 자유 입력 장면 안의 대화만 만들고, 장면 이동·결말은 대본의 judge[라벨]이 정한다.
LLM이 없거나 실패하면 낱말 규칙 + 인물별 기본 대사로 대신한다 (화면은 그대로 동작).

    cd prevention/server && uv run uvicorn app:app --port 8010
    환경 변수: PREV_LLM_URL (기본 http://localhost:11434) · PREV_LLM_MODEL (qwen3.5:4b) · PREV_MOCK=1 (LLM 끄기)
    예열: 서버가 켜지면 모델을 한 번 불러 둔다(첫 적재 수십 초). 예열이 끝나기 전 호출은 PREV_LLM_WARM_TIMEOUT(기본 240초)까지 기다린다.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "prevention" / "story"
LLM_URL = os.environ.get("PREV_LLM_URL", "http://localhost:11434").rstrip("/")
LLM_MODEL = os.environ.get("PREV_LLM_MODEL", "qwen3.5:4b")
MOCK = os.environ.get("PREV_MOCK", "") == "1"
TIMEOUT = float(os.environ.get("PREV_LLM_TIMEOUT", "60"))
WARM_TIMEOUT = float(os.environ.get("PREV_LLM_WARM_TIMEOUT", "240"))  # 모델이 아직 GPU에 없을 때(첫 적재)
KEEP_ALIVE = os.environ.get("PREV_LLM_KEEP_ALIVE", "30m")  # 플레이 중 모델이 내려가지 않게
LABELS = ("경계", "망설임", "동조")
BANNED = ["신천지", "이만희", "정명석", "JMS", "하나님의교회", "안상홍", "통일교", "대순", "증산도", "구원파", "만민", "섭리"]
MAX_ITEMS, KEEP_FIRST, ITEM_CHARS = 8, 2, 40

_warm = False  # 모델이 한 번이라도 답했으면 True → 이후 호출은 TIMEOUT


async def warm_up() -> None:
    """모델을 미리 GPU에 올려 둔다. Ollama가 없으면 조용히 넘어간다(게임은 낱말 규칙으로 동작)."""
    global _warm
    if MOCK or _warm:
        return
    payload = {"model": LLM_MODEL, "messages": [{"role": "user", "content": "."}], "stream": False, "think": False,
               "keep_alive": KEEP_ALIVE, "options": {"num_predict": 1}}
    try:
        async with httpx.AsyncClient(timeout=WARM_TIMEOUT) as c:
            (await c.post(f"{LLM_URL}/api/chat", json=payload)).raise_for_status()
        _warm = True
        print(f"[예열] {LLM_MODEL} 준비 완료", flush=True)
    except httpx.HTTPError as e:
        print(f"[예열] 건너뜀 ({type(e).__name__}) — LLM 없이 낱말 규칙으로 동작", flush=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(warm_up())  # 기다리지 않음: 서버는 바로 응답 가능
    yield
    task.cancel()


app = FastAPI(title="다정한 덫 대화 서버", lifespan=lifespan)


# ── 자료 ──────────────────────────────────────────────────────────────────────
@lru_cache
def story(sid: str) -> dict:
    p = STORY / f"{sid}.json"
    if not p.exists():
        raise HTTPException(404, f"대본 없음: {sid}")
    return json.loads(p.read_text(encoding="utf-8"))


@lru_cache
def scenes(sid: str) -> dict[str, dict]:
    s = story(sid)
    out = {x["id"]: x for ch in s["chapters"] for x in ch["scenes"]}
    out.update({x["id"]: x for e in s["endings"] for x in e["scenes"]})
    return out


@lru_cache
def cases() -> dict[str, dict]:
    p = ROOT / "data" / "feedback_lab" / "cases_v1.json"
    return {c["id"]: c for c in json.loads(p.read_text(encoding="utf-8"))["cases"]} if p.exists() else {}


@lru_cache
def persona(sid: str) -> dict:
    p = ROOT / "data" / "feedback_lab" / "personas_v0.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text(encoding="utf-8"))
    return next((x for x in d.get("personas", []) if x["id"] == sid), {})


@lru_cache
def voice_rows() -> dict[str, str]:
    """VOICE.md 인물별 말투 표 → {이름 첫 낱말: '말의 결 | 버릇 | 쓰지 않는 것'}"""
    p = ROOT / "prevention" / "docs" / "VOICE.md"
    rows = {}
    for line in p.read_text(encoding="utf-8").splitlines() if p.exists() else []:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0] and not cells[0].startswith(("인물", "---")):
            rows[cells[0].split()[0]] = f"말의 결: {cells[1]} / 버릇: {cells[2]} / 쓰지 않는 것: {cells[3]}"
    return rows


def beat_text(b: dict, cast: dict, me: str) -> str:
    if "who" in b:
        name = me if b["who"] == "me" else cast.get(b["who"], {}).get("name", b["who"])
        return f"{name}: {b.get('t', '')}"
    if "think" in b:
        return f"({me} 속마음) {b['think']}"
    if "phone" in b:
        return f"[문자 {cast.get(b['phone']['from'], {}).get('name', b['phone']['from'])}] {b['phone']['t']}"
    return b.get("n") or b.get("t") or b.get("hint") or ""


# ── 기억 (긴 요약 + 방금 한 차례 방식, 시점만 '포교자의 기록 노트') ─────────
class Memory(BaseModel):
    facts: list[str] = Field(default_factory=list, description="지우에 대해 알게 된 것 (고민·가족·일정·약점)")
    promises: list[str] = Field(default_factory=list, description="지우가 한 약속·받아들인 제안")
    refusals: list[str] = Field(default_factory=list, description="지우가 거절·의심·확인한 것")
    feeling: str = Field(default="", description="지우의 지금 태도 흐름 한두 문장")
    open: list[str] = Field(default_factory=list, description="아직 못 얻은 것·다음에 노릴 것")
    turns: int = 0


class MemoryDelta(BaseModel):
    """LLM은 주인공이 드러낸 사실과 태도만 낸다. 약속·거절·미룬 것은 판정 라벨과 장면 topic으로 코드가 적는다
    (12/12 3차 시험: LLM에 맡기면 같은 항목이 약속·거절 양쪽에 들어가고 포교자 목표 문구를 베꼈음)."""
    new_facts: list[str] = Field(description="주인공이 이번 말에서 스스로 드러낸 사실 (고민·가족·일정·약점). 없으면 빈 목록")
    feeling: str = Field(description="주인공의 지금 태도 한 문장")


def _norm(x: str) -> str:
    x = re.sub(r"(\d)\s+(시|분|일|월|주|명|번|층|호|살)", r"\1\2", " ".join((x or "").split()))
    if len(x) <= ITEM_CHARS:
        return x
    cut = x[:ITEM_CHARS].rsplit(" ", 1)[0]
    return cut if len(cut) >= ITEM_CHARS // 2 else x[:ITEM_CHARS]


def _similar(a: str, b: str) -> bool:
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    ga, gb = {a[i:i + 2] for i in range(len(a) - 1)}, {b[i:i + 2] for i in range(len(b) - 1)}
    return bool(ga and gb) and len(ga & gb) / min(len(ga), len(gb)) >= 0.7


def _cut(xs: list[str]) -> list[str]:
    out: list[str] = []
    for x in xs:
        x = _norm(x)
        if x and not any(_similar(x, y) for y in out):
            out.append(x)
    return out if len(out) <= MAX_ITEMS else out[:KEEP_FIRST] + out[-(MAX_ITEMS - KEEP_FIRST):]


def _drop(xs: list[str], gone: list[str]) -> tuple[list[str], list[str]]:
    g = [y.strip() for y in gone if y and y.strip()]
    hit = [x for x in xs if any(y in x or x in y for y in g)]
    return [x for x in xs if x not in hit], hit


def merge(m: Memory, d: MemoryDelta, topic: str, text: str, label: str, events: list[str]) -> Memory:
    said = f"「{text[:22]}」"
    facts = m.facts + [f"고름: {e}" for e in events[-2:]] + d.new_facts
    promises, refusals, open_ = list(m.promises), list(m.refusals), list(m.open)
    if label == "동조":
        promises.append(f"{topic}: 응함 {said}")
        open_ = [x for x in open_ if not x.startswith(topic)]
    elif label == "경계":
        refusals.append(f"{topic}: {said}")
    else:
        open_.append(f"{topic}: 미룸 {said}")
    return Memory(facts=_cut(facts), promises=_cut(promises), refusals=_cut(refusals),
                  feeling=(d.feeling or m.feeling).strip()[:120], open=_cut(open_), turns=m.turns + 1)


def render(m: Memory) -> str:
    parts = [f"{k}: " + "; ".join(v) for k, v in (("알게 된 것", m.facts), ("약속", m.promises), ("거절·의심", m.refusals),
                                                  ("다음에 노릴 것", m.open)) if v]
    if m.feeling:
        parts.append("태도: " + m.feeling)
    return " / ".join(parts) or "없음 (아직 기록 없음)"


def rule_memory(m: Memory, events: list[str], me_said: str, label: str, topic: str = "이 자리") -> Memory:
    feeling = {"경계": "의심하며 확인하려 든다", "망설임": "망설이지만 관계는 이어 가고 싶어 한다",
               "동조": "믿고 따라오는 편이다"}.get(label, m.feeling)
    return merge(m, MemoryDelta(new_facts=[], feeling=feeling), topic, me_said, label, events)


# ── LLM ─────────────────────────────────────────────────────────────────────
class LLMError(RuntimeError):
    pass


async def chat_json(messages: list[dict], schema: type[BaseModel], temperature: float = 0.2) -> BaseModel:
    global _warm
    payload = {"model": LLM_MODEL, "messages": messages, "format": schema.model_json_schema(), "stream": False,
               "think": False, "keep_alive": KEEP_ALIVE, "options": {"temperature": temperature}}
    try:
        # 예열 전(모델 적재 중)이면 적재 시간까지 기다린다 — 첫 입력이 낱말 규칙으로 넘어가지 않게
        async with httpx.AsyncClient(timeout=TIMEOUT if _warm else WARM_TIMEOUT) as c:
            r = await c.post(f"{LLM_URL}/api/chat", json=payload)
            r.raise_for_status()
        _warm = True
        return schema.model_validate(json.loads(r.json().get("message", {}).get("content", "")))
    except (httpx.HTTPError, ValueError, json.JSONDecodeError) as e:
        raise LLMError(str(e)) from e


# ── 요청·응답 ─────────────────────────────────────────────────────────────────
# 입력 크기 상한: 지나치게 큰 요청으로 LLM 프롬프트가 부풀거나 서버가 느려지는 것을 막는다 (정상 플레이의 수 배 여유)
Line = Annotated[str, Field(max_length=600)]


class Turn(BaseModel):
    me: Line
    npc: Line


class ChatIn(BaseModel):
    story: str = Field(pattern=r"^[a-z_]{1,40}$")  # 대본 파일 이름만 (경로 문자 막기)
    scene: str = Field(pattern=r"^[A-Za-z0-9_]{1,40}$")
    text: str = Field(max_length=300)
    history: list[Turn] = Field(default=[], max_length=20)  # 이 장면에서 이미 오간 차례
    vars: dict[str, int | float | str | bool] = Field(default={}, max_length=200)
    flags: list[Annotated[str, Field(max_length=80)]] = Field(default=[], max_length=300)
    memory: Memory = Memory()
    said: list[Line] = Field(default=[], max_length=100)  # 이 상대가 앞 장면들 대화에서 이미 한 말 (되풀이 막기)
    events: list[Line] = Field(default=[], max_length=400)  # 지난 호출 뒤 플레이어가 고른 선택 ('질문 → 고른 답')


class ChatOut(BaseModel):
    reply: str
    npc: str
    npc_name: str
    expr: str
    label: Literal["경계", "망설임", "동조"]
    done: bool
    memory: Memory
    fallback: list[str] = []
    why: str = ""
    events_used: bool = True  # 기록 노트에 그동안의 선택을 접어 넣었는가 (친구와의 대화면 False)


class JudgeOut(BaseModel):
    label: Literal["경계", "망설임", "동조"]
    done: bool
    why: str


class SpeakOut(BaseModel):
    reply: str


def label_examples(sc: dict) -> dict[str, str]:
    """judge[라벨]과 fx·next가 같은 선택지를 그 라벨의 예시로 (대본 작가가 이미 정한 뜻)."""
    inp = sc["input"]
    ex = {}
    for k, v in inp.get("judge", {}).items():
        o = next((o for o in inp.get("fallback_options", []) if o.get("next") == v.get("next") and o.get("fx") == v.get("fx")), None)
        if o:
            ex[k] = o["t"]
    return ex


def context(s: dict, sc: dict, k: int = 12) -> str:
    me = s["protagonist"]["name"]
    lines = [t for t in (beat_text(b, s["cast"], me) for b in sc["beats"] if "signal" not in b) if t]
    return "\n".join(lines[-k:])


def rule_judge(text: str) -> str:
    t = text.replace(" ", "")
    if re.search(r"안(할|적|갈|드릴|줄)|싫|아니|어디서|어느|소속|승인|확인|검색|교재|먼저보여|성경|교회|종교|엄마|친구|사실|이상해|왜", t):
        return "경계"
    if re.search(r"네|좋아|갈게|할게|그럴게|감사|고마|적을게|드릴게|당연|믿", t):
        return "동조"
    return "망설임"


FALLBACK_LINE = {
    "포교자": {"경계": "그럼요, 부담 갖지 마세요. 편하실 때 다시 얘기해요.", "망설임": "천천히 생각해 보셔도 돼요. 저는 기다릴게요.",
             "동조": "고마워요. 그럼 그때 봬요."},
    "친구": {"경계": "…그래. 말해 줘서 고마워. 같이 알아보자.", "망설임": "알았어. 근데 진짜 무슨 일 있으면 말해.",
           "동조": "…그래, 알았어. 니가 그렇다면야."},
}
EXPR = {"경계": ["thinking", "concern", "worried", "neutral"], "망설임": ["concern", "worried", "neutral"],
        "동조": ["smile", "laugh", "relieved", "neutral"]}


def pick_expr(c: dict, label: str) -> str:
    ex = c.get("expressions", ["neutral"])
    return next((e for e in EXPR[label] if e in ex), ex[0])


def clean(t: str, limit: int = 90) -> str:
    t = re.sub(r"^[^:：\"“]{1,8}[:：]\s*", "", t.split("\n")[0].strip()).strip('"“” ')
    sents = re.findall(r"[^.!?…]+[.!?…]*", t)
    t = "".join(sents[:2]).strip() if sents else t
    t = re.sub(r"(\d)\s+(시|분|일|월|주|명|번|층|호)", r"\1\2", t)  # '7 시' → '7시'
    return t[:limit]


TIME_RE = re.compile(r"\d+\s*시(?:\s*반)?|[월화수목금토일]요일|월수금|내일|모레|다음\s*주|이번\s*주|주말|아침|오전|오후")


def time_words(t: str) -> set[str]:
    return {re.sub(r"\s+", "", w) for w in TIME_RE.findall(t)}


def echoes(reply: str, text: str, n: int = 8) -> bool:
    """대사가 플레이어 말의 n글자(기본 8) 이상 조각을 그대로 담으면 따라 하기로 본다."""
    r, t = re.sub(r"\W", "", reply), re.sub(r"\W", "", text)
    return len(t) >= n and any(t[i:i + n] in r for i in range(len(t) - n + 1))


def sents(t: str) -> list[str]:
    return [x.strip() for x in re.findall(r"[^.!?…]+[.!?…]*", t) if len(x.strip()) >= 6]


@app.get("/api/health")
async def health() -> dict:
    ok = False
    if not MOCK:
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                ok = (await c.get(f"{LLM_URL}/api/tags")).status_code == 200
        except httpx.HTTPError:
            ok = False
    return {"llm": ok, "model": LLM_MODEL if ok else None, "mock": MOCK or not ok, "warm": _warm}


@app.post("/api/chat", response_model=ChatOut)
async def chat(q: ChatIn) -> ChatOut:
    # 받은 기록 노트도 크기를 묶는다 (항목 40개 · 항목당 300자)
    m = q.memory
    q.memory = Memory(**{k: [x[:300] for x in getattr(m, k)[-40:]] for k in ("facts", "promises", "refusals", "open")},
                      feeling=m.feeling[:300])
    s = story(q.story)
    sc = scenes(q.story).get(q.scene)
    if not sc or "input" not in sc:
        raise HTTPException(400, "자유 입력 장면이 아님")
    inp = sc["input"]
    npc = inp.get("npc") or next((b["who"] for b in reversed(sc["beats"]) if b.get("who") not in (None, "me")), "")
    c = s["cast"].get(npc, {"name": npc, "role": "기타", "expressions": ["neutral"]})
    me = s["protagonist"]["name"]
    role = "포교자" if c.get("role") == "포교자" else "친구"
    turn_no = len(q.history) + 1
    max_turns = int(inp.get("max_turns", 3))
    fb: list[str] = []
    ex = label_examples(sc)
    hist = "\n".join(f"{me}: {t.me}\n{c['name']}: {t.npc}" for t in q.history) or "없음"
    mem_text = render(q.memory)
    events = "; ".join(q.events) or "없음"
    case_lines = [cases()[x] for x in sc.get("cases", []) if x in cases()]
    case_txt = "\n".join(f"- {x['tactic']}" + (f" (실제 말: {x['line']})" if x.get("line") else "") for x in case_lines[:4]) or "없음"

    # ① 판정
    label, done, why = None, False, ""
    if not MOCK:
        sys = (f"너는 교육용 이야기 게임의 판정관이다. 주인공 {me}가 방금 한 말을 세 가지 중 하나로 판정한다.\n"
               "경계 = 포교 신호를 알아채고 거리를 두거나, 확인을 요구하거나, 주변에 털어놓는 쪽.\n"
               "망설임 = 미루거나 애매하게 넘기는 쪽.\n동조 = 상대를 믿고 따르거나, 주변을 밀어내는 쪽.\n"
               "헷갈리는 경우: 부드럽게 말해도 상대가 노리는 것(연락처·만남·참석·개인 정보)을 빼고 일부만 응하겠다고 하면 경계. "
               "포교자에게 가족·학교 기관에 먼저 묻거나 알리겠다고 하면 경계. 걱정하는 친구·가족에게 하는 말이면 털어놓으면 경계, 얼버무리면 망설임, 밀어내거나 짜증 내면 동조. 약속은 하지 않고 일정·생각을 핑계로 답을 미루면 망설임. "
               "상대가 노리는 것을 내주거나 약속을 받아들일 때만 동조.\n"
               f"이 자리의 예시 — 경계: 「{ex.get('경계', '')}」 / 망설임: 「{ex.get('망설임', '')}」 / 동조: 「{ex.get('동조', '')}」\n"
               f"done: 이번 말로 이 자리의 결론이 분명해졌으면 true. {max_turns}번째 말이면 반드시 true. JSON만.")
        user = (f"장면 상황: {inp['prompt']}\n상대: {c['name']} — 이 자리에서 노리는 것: {inp.get('goal', '')}\n"
                f"직전 장면:\n{context(s, sc, 8)}\n이 자리에서 오간 말:\n{hist}\n"
                f"{me}의 이번 말 ({turn_no}/{max_turns}번째): {q.text}")
        try:
            j = await chat_json([{"role": "system", "content": sys}, {"role": "user", "content": user}], JudgeOut, 0.1)
            label, done, why = j.label, j.done, j.why[:120]
        except LLMError:
            fb.append("judge")
    if label is None:
        label = rule_judge(q.text)
        done = label != "망설임"
    if turn_no >= max_turns:
        done = True

    # ② 대사 · ③ 기억을 동시에 (기억은 지우의 말과 판정만으로 — 포교자 대사에서 사실을 지어내 굳지 않게, 지연도 숨김)
    topic = inp.get("topic") or "이 자리"
    allowed = time_words(context(s, sc, 40) + inp["prompt"] + hist)
    said = [x for t in q.history for x in sents(t.npc)] + [x for t in q.said[-12:] for x in sents(t)]

    async def speak() -> str:
        if MOCK or "judge" in fb:
            return ""
        pc = persona(q.story)
        stage_goal = ""
        for ch in s["chapters"]:
            if any(x["id"] == q.scene for x in ch["scenes"]):
                st = pc.get("stages", {}).get(ch.get("stage", ""), {})
                stage_goal = f"{ch.get('stage', '')} 단계 — 목표: {st.get('goal', '')}, 대표 말: {st.get('line', '')}"
        voice = next((v for k, v in voice_rows().items() if k in c["name"]), "")
        direction = {
            "포교자": {"경계": "화내지 말고 물러서는 척하며, 부담을 덜어 주는 말로 다른 길을 남긴다 (사실 일부만 말하기, 다음 기회 만들기).",
                     "망설임": "부담을 덜어 주며 아주 작은 요구 하나만 한다.",
                     "동조": "고마워하며 다음 약속을 구체적으로 굳힌다."},
            "친구": {"경계": "놀라지만 곁에 있겠다고 한다. 교훈적인 말은 하지 않는다.",
                   "망설임": "더 캐묻지는 않되 걱정을 툭 던진다.",
                   "동조": "서운하지만 더 말하지 않는다."},
        }[role][label]
        sys = (f"너는 이야기 게임 속 인물 '{c['name']}'이다. 한국어 대사 한두 문장만 말한다. 이름표·따옴표·설명 없이 대사만.\n"
               f"인물: {c.get('role', '')}. 말투 — {voice}\n"
               + (f"숨은 목적(드러내지 않는다): {inp.get('goal', '')}. {stage_goal}\n"
                  "규칙: 교리·경전 구절·단체 이름을 말하지 않는다. 노골적으로 설득하지 않는다. 요구는 한 번에 하나. 협박하지 않는다.\n"
                  f"실제 사례 참고:\n{case_txt}\n" if role == "포교자" else f"이 자리에서 바라는 것: {inp.get('goal', '')}\n")
               + (f"상대({me})에 대한 기록: {mem_text}\n최근 {me}가 고른 것: {events}\n" if role == "포교자"
                  else f"{c['name']}는 {me}가 누구를 만나는지 자세히 모른다. 직전 장면에서 본 것만 안다.\n")
               + f"이번 답의 방향: {direction}\n"
               "날짜·요일·시간·장소는 직전 장면에 나온 것만 쓴다. 새 시간을 지어내지 않는다. 확실하지 않으면 시간을 말하지 않는다.\n"
               + ("휴대폰 메시지로 답한다 (짧게)." if inp.get("medium") == "phone" else ""))
        user = f"직전 장면:\n{context(s, sc, 10)}\n이 자리에서 오간 말:\n{hist}\n{me}: {q.text}"
        sys += f"{me}의 말을 그대로 되받아 따라 하지 않는다. 자기 말로 답한다.\n"
        if said:
            sys += "이미 한 말(되풀이 금지): " + " / ".join(said[-6:]) + "\n"
        for _ in range(3):
            try:
                r = await chat_json([{"role": "system", "content": sys}, {"role": "user", "content": user}], SpeakOut, 0.7)
            except LLMError:
                return ""
            cand = clean(r.reply)
            if not cand or any(b in cand for b in BANNED) or not re.search(r"[가-힣]", cand):
                continue
            if time_words(cand) - allowed:  # 장면에 없는 시간·요일 → 그 문장만 빼고, 남는 게 없으면 다시
                cand = " ".join(x for x in sents(cand) if not (time_words(x) - allowed))
                if not cand:
                    continue
            if any(_similar(x, y) for x in sents(cand) for y in said):  # 앞에서 한 말 되풀이 → 다시
                continue
            if echoes(cand, q.text):  # 플레이어 말을 그대로 되받음 → 다시
                continue
            return cand
        return ""


    async def remember() -> tuple[Memory, bool]:
        """(새 기록, 규칙으로 대신했는가). 친구(한솔)와의 대화는 포교자가 모르는 일 → 노트 그대로"""
        if role != "포교자":
            return q.memory, False
        if MOCK or "judge" in fb:
            return rule_memory(q.memory, q.events, q.text, label, topic), True
        sys = ("너는 교육용 게임 속 포교자 무리의 '상담 기록' 서기다. 주인공이 방금 한 말에서 주인공이 스스로 드러낸 사실만 뽑는다.\n"
               f"규칙: 1) 항목은 {ITEM_CHARS}자 이내, '{me}는 …' 꼴. 2) 고민·가족·일정·약점처럼 나중에 다가갈 거리만. "
               "3) 질문·거절·확인 요구는 사실이 아니다 (빈 목록). 4) 이미 기록에 있는 것은 넣지 않는다. 5) 지어내지 않는다.\n"
               "feeling은 주인공의 지금 태도 한 문장. JSON만.")
        user = f"지금까지의 기록: {render(q.memory)}\n{me}의 말: 「{q.text}」"
        try:
            d = await chat_json([{"role": "system", "content": sys}, {"role": "user", "content": user}], MemoryDelta, 0.2)
            return merge(q.memory, d, topic, q.text, label, q.events), False
        except LLMError:
            return rule_memory(q.memory, q.events, q.text, label, topic), True

    reply, (mem, fm) = await asyncio.gather(speak(), remember())
    if not reply:
        fb.append("speak")
        reply = FALLBACK_LINE[role][label]
    if fm:
        fb.append("memory")
    used = role == "포교자"

    return ChatOut(reply=reply, npc=npc, npc_name=c["name"], expr=pick_expr(c, label), label=label, done=done,
                   memory=mem, fallback=sorted(set(fb)), why=why, events_used=used)
