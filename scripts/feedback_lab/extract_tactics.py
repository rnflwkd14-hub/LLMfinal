"""피드백 실험: 자막 평문 → 포교 수법 사례 추출 (서버 Ollama, 기본 qwen3.5:4b).

서버 실행 (저장소 뿌리, nvidia-smi로 VRAM 확인 뒤):
    OLLAMA=http://127.0.0.1:11500 python scripts/feedback_lab/extract_tactics.py \
        --raw /data/20221293/projects/LLM/feedback_lab/raw --out /data/20221293/projects/LLM/feedback_lab/extract [--limit 3]
요약·통계 (저장소에 올리는 것은 이것뿐):
    python scripts/feedback_lab/extract_tactics.py --summary --out <같은 out>

- 긴 자막을 겹침 있는 덩어리로 나눠 덩어리마다 JSON 추출 ("통째로 읽기" = 빠짐없이 전 구간)
- 근거 문장(원문 짧은 인용)이 실제 덩어리에 있는지 대조 → 없으면 verified=false (지어낸 사례 거르기)
- 단체 실명은 결과에서 [단체]로 가림 · 원문 자막·전체 결과는 서버 /data에만
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "feedback_lab"
CB = json.loads((D / "codebook_v0.json").read_text(encoding="utf-8"))
CODES = list(CB["codes"])
STAGES = list(CB["stages"])
# 결과에서 가릴 실존 단체·인물 이름 (원문 자막에 나오는 것들)
MASK = ["신천지", "하나님의교회", "하나님의 교회", "JMS", "제이엠에스", "정명석", "이만희", "통일교", "대순진리회", "대순", "증산도",
        "Shincheonji", "Moonies", "Unification Church", "만민중앙", "구원파", "안상홍",
        "이만이", "이만히", "신천치", "신청지", "정명서"]  # 자동 자막 오인식 변형 포함

SYSTEM = (
    "너는 사이비 포교 예방 교육 자료를 만드는 분석가다. 영상 자막 일부를 읽고, 포교하는 쪽이 실제로 쓴 수법 사례만 뽑는다.\n"
    "규칙:\n"
    "1. 자막에 실제로 나온 사례만. 추측·일반론·교리 설명은 뽑지 않는다. 없으면 빈 목록.\n"
    "   종류: 실제사례(누군가 실제로 겪거나 본 포교 행동) / 일반설명(해설자가 수법을 일반적으로 설명) / 예방조언(이렇게 하라·조심하라) 중 하나.\n"
    f"2. 단계는 다음 중 하나: {', '.join(f'{k}({v})' for k, v in CB['stages'].items())}\n"
    "3. 수법 코드는 다음에서 1~3개:\n" + "\n".join(f"- {k}: {v}" for k, v in CB["codes"].items()) + "\n"
    "4. 포교자_말: 포교자가 한 말이나 행동을 '포교자가 ~했다' 꼴의 짧은 한국어 한 문장(40자 안팎)으로 새로 쓴다. "
    "자막 문장을 길게 옮기지 말 것. 위 수법 정의 문장을 베끼지 말 것. 단체·사람 실명 금지.\n"
    "5. 경고_신호: 당하는 사람이 알아챌 수 있는 신호 한 문장.\n"
    "6. 근거: 자막 원문에서 그대로 복사한 연속된 구절 8~30자. 고치지 말 것.\n"
    "JSON만 출력한다."
)
SCHEMA = {
    "type": "object",
    "properties": {"사례": {"type": "array", "items": {"type": "object", "properties": {
        "종류": {"type": "string", "enum": ["실제사례", "일반설명", "예방조언"]},
        "단계": {"type": "string", "enum": STAGES},
        "수법": {"type": "array", "items": {"type": "string", "enum": CODES}},
        "포교자_말": {"type": "string"}, "경고_신호": {"type": "string"}, "근거": {"type": "string"}},
        "required": ["종류", "단계", "수법", "포교자_말", "경고_신호", "근거"]}}},
    "required": ["사례"],
}


def chunks(text: str, size: int = 1800, overlap: int = 200) -> list[str]:
    text = re.sub(r"\[(음악|박수|웃음|Music|Applause)\]", "", text)
    text = re.sub(r"\n+", " ", text)
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        i += size - overlap
    return [c for c in out if len(c.strip()) > 100]


def chat(model: str, user: str) -> dict:
    payload = {"model": model, "stream": False, "think": False, "format": SCHEMA,
               "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 1600},
               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    req = urllib.request.Request(os.environ.get("OLLAMA", "http://127.0.0.1:11500") + "/api/chat",
                                 data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(json.loads(r.read())["message"]["content"])


def squash(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s.lower())


def sim(a: str, b: str) -> float:
    """a의 글자 3-gram 중 b에도 있는 비율 (베끼기 탐지)."""
    a, b = squash(a), squash(b)
    g = {a[i:i + 3] for i in range(max(len(a) - 2, 0))}
    return sum(x in b for x in g) / max(len(g), 1)


def keep(r: dict) -> bool:
    """통계에 쓰는 사례: 근거 확인 + 실제사례 + 정의·자막 베끼기 아님."""
    return bool(r.get("verified")) and r.get("kind") == "실제사례" and not r.get("copied_def") and not r.get("copied_sub")


def mask(s: str) -> str:
    for m in MASK:
        s = re.sub(re.escape(m), "[단체]", s, flags=re.I)
    return s


def run(a) -> None:
    meta = {r["video_id"]: r for r in csv.DictReader(open(D / "video_candidates.csv", encoding="utf-8"))}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(Path(a.raw).glob("*.txt"))[: a.limit or None]
    for f in files:
        dst = out / f"{f.stem}.jsonl"
        if dst.exists() and not a.force:
            continue
        vid = f.stem.split("_", 1)[1]
        m = meta.get(vid, {})
        en = "영어" in m.get("note", "")
        cs = chunks(f.read_text(encoding="utf-8"), 3000 if en else 1800, 300 if en else 200)
        t0, rows = time.time(), []
        for k, c in enumerate(cs):
            user = (f"영상 종류: {m.get('group', '')} / {m.get('summary', '')}\n"
                    + ("자막은 영어다. 포교자_말·경고_신호는 한국어로, 근거는 영어 원문 그대로.\n" if en else "")
                    + f"자막 일부 ({k + 1}/{len(cs)}):\n{c}")
            res, err = None, ""
            for _ in range(2):  # JSON 끊김이면 한 번 더
                try:
                    res = chat(a.model, user).get("사례", [])
                    break
                except Exception as e:  # noqa: BLE001
                    err = str(e)[:200]
            if res is None:
                rows.append({"video": f.stem, "chunk": k, "error": err})
                continue
            seen: set[str] = set()
            for s in res:
                ev, tac = s.get("근거", ""), s.get("포교자_말", "")
                if squash(tac) in seen:
                    continue
                seen.add(squash(tac))
                rows.append({"video": f.stem, "no": m.get("no"), "group": m.get("group"), "chunk": k, "kind": s.get("종류"),
                             "stage": s.get("단계"), "codes": [x for x in s.get("수법", []) if x in CODES][:3],
                             "tactic": mask(tac), "signal": mask(s.get("경고_신호", "")), "evidence": mask(ev),
                             "verified": len(squash(ev)) >= 6 and squash(ev) in squash(c),
                             "copied_def": any(sim(tac, d) > 0.6 for d in CB["codes"].values()),
                             "copied_sub": len(squash(tac)) > 45 and sim(tac, c) > 0.85})
        with open(dst, "w", encoding="utf-8") as w:
            for r in rows:
                w.write(json.dumps(r, ensure_ascii=False) + "\n")
        n_ok = sum(r.get("verified", False) for r in rows)
        print(f.stem, f"덩어리 {len(cs)} · 사례 {len(rows)} · 근거 확인 {n_ok} · {time.time() - t0:.0f}초", flush=True)


VERIFY_SYSTEM = (
    "너는 포교 수법 추출 결과를 검수한다. 자막 원문 일부와 추출된 사례 하나를 보고 판단한다.\n"
    "- 실제사례: 원문에 누군가 실제로 겪거나 본 포교 행동이 나오는가. 해설자의 이론 설명·예방 조언·뜻 없는 문장이면 false.\n"
    "- 뒷받침: 원문이 '포교자_말' 내용을 직접 뒷받침하는가. 원문에 없는 내용을 덧붙였으면 false.\n"
    "- 맞는_코드: 아래 정의에 비추어 이 사례에 실제로 맞는 수법 코드 0~2개. 애매하면 넣지 않는다. "
    "'정보통제'는 외부 정보·비판을 막는 행동이 원문에 분명할 때만.\n"
    + "\n".join(f"- {k}: {v}" for k, v in CB["codes"].items()) + "\nJSON만 출력한다."
)
VERIFY_SCHEMA = {"type": "object", "properties": {"실제사례": {"type": "boolean"}, "뒷받침": {"type": "boolean"},
                 "맞는_코드": {"type": "array", "items": {"type": "string", "enum": CODES}}},
                 "required": ["실제사례", "뒷받침", "맞는_코드"]}


def verify(a) -> None:
    """2단계 검수: 근거가 확인된 사례마다 근거 주변 원문(±500자)을 다시 보여 주고 같은 모델이 예/아니오로 판정.
    결과는 같은 jsonl에 v_real·v_support·v_codes 칸으로 덧붙인다. 다시 돌리면 이미 검수한 줄은 건너뜀."""
    meta = {r["video_id"]: r for r in csv.DictReader(open(D / "video_candidates.csv", encoding="utf-8"))}
    for f in sorted(Path(a.out).glob("*.jsonl")):
        rows = [json.loads(l) for l in open(f, encoding="utf-8")]
        raw = Path(a.raw) / f"{f.stem}.txt"
        if not raw.exists():
            continue
        m = meta.get(f.stem.split("_", 1)[1], {})
        en = "영어" in m.get("note", "")
        cs = chunks(raw.read_text(encoding="utf-8"), 3000 if en else 1800, 300 if en else 200)
        t0, n = time.time(), 0
        for r in rows:
            if "error" in r or not r.get("verified") or "v_real" in r and not a.force:
                continue
            c = cs[r["chunk"]]
            # 근거 위치 주변만 (덩어리 전체보다 짧게 → 판단이 근거에 묶이도록)
            i = c.find(r["evidence"][:12]) if r["evidence"][:12] in c else len(c) // 2
            ctx = mask(c[max(0, i - 500): i + 500])
            user = f"자막 원문 일부:\n{ctx}\n\n추출된 사례:\n포교자_말: {r['tactic']}\n수법: {', '.join(r['codes'])}\n근거: {r['evidence']}"
            payload = {"model": a.model, "stream": False, "think": False, "format": VERIFY_SCHEMA,
                       "options": {"temperature": 0.0, "num_ctx": 4096, "num_predict": 200},
                       "messages": [{"role": "system", "content": VERIFY_SYSTEM}, {"role": "user", "content": user}]}
            try:
                req = urllib.request.Request(os.environ.get("OLLAMA", "http://127.0.0.1:11500") + "/api/chat",
                                             data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    v = json.loads(json.loads(resp.read())["message"]["content"])
            except Exception as e:  # noqa: BLE001
                r["v_error"] = str(e)[:120]
                continue
            r["v_real"], r["v_support"] = bool(v.get("실제사례")), bool(v.get("뒷받침"))
            r["v_codes"] = [x for x in v.get("맞는_코드", []) if x in CODES][:2]
            n += 1
        with open(f, "w", encoding="utf-8") as w:
            for r in rows:
                w.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f.stem, f"검수 {n}건 · {time.time() - t0:.0f}초", flush=True)


def keep2(r: dict) -> bool:
    """검수까지 통과: keep + 실제사례 + 뒷받침 + 맞는 코드 1개 이상."""
    copied = len(squash(r.get("tactic", ""))) > 15 and sim(r.get("tactic", ""), r.get("evidence", "")) > 0.8  # 근거를 그대로 옮김
    return keep(r) and not copied and r.get("v_real") is True and r.get("v_support") is True and bool(r.get("v_codes"))


def summary(a) -> None:
    rows = [json.loads(l) for f in sorted(Path(a.out).glob("*.jsonl")) for l in open(f, encoding="utf-8")]
    if any("v_real" in r for r in rows):  # 검수를 돌렸으면 검수 통과분 + 검수 코드로 센다
        rows = [dict(r, codes=r.get("v_codes", [])) if keep2(r) else dict(r, verified=False) for r in rows]
    good = [r for r in rows if keep(r)]
    err = [r for r in rows if "error" in r]
    allc = [r for r in rows if "error" not in r]
    kinds = collections.Counter(r.get("kind") for r in allc)
    code_n = collections.Counter(c for r in good for c in r["codes"])
    stage_n = collections.Counter(r["stage"] for r in good)
    by_group = collections.defaultdict(collections.Counter)
    for r in good:
        for c in r["codes"]:
            by_group[r["group"]][c] += 1
    examples = {c: list(dict.fromkeys(r["tactic"] for r in good if c in r["codes"]))[:3] for c in CODES}
    s = {"videos": len({r["video"] for r in rows}), "cases_all": len(allc),
         "evidence_ok": sum(bool(r.get("verified")) for r in allc), "kinds": dict(kinds),
         "copied_def": sum(bool(r.get("copied_def")) for r in allc), "copied_sub": sum(bool(r.get("copied_sub")) for r in allc),
         "cases_kept": len(good), "kept_ratio": round(len(good) / max(len(allc), 1), 3), "errors": len(err),
         "codes": dict(code_n.most_common()), "stages": dict(stage_n.most_common()),
         "codes_by_group": {g: dict(c.most_common()) for g, c in by_group.items()},
         "unused_codes": [c for c in CODES if not code_n[c]], "examples_paraphrased": examples}
    (D / "extract_summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in s.items() if k not in ("examples_paraphrased", "codes_by_group")}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(D / "raw"))
    ap.add_argument("--out", default=str(D / "extract"))
    ap.add_argument("--model", default=os.environ.get("EXTRACT_MODEL", "qwen3.5:4b"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--verify", action="store_true", help="2단계 검수 (추출 뒤)")
    ap.add_argument("--sample", type=int, default=0, help="검수 통과 사례 무작위 N건 출력 (표본 검토용)")
    a = ap.parse_args()
    if a.sample:
        import random
        rs = [json.loads(l) for f in sorted(Path(a.out).glob("*.jsonl")) for l in open(f, encoding="utf-8")]
        rs = [r for r in rs if keep2(r)]
        random.Random(7).shuffle(rs)
        for r in rs[: a.sample]:
            print(json.dumps({k: r[k] for k in ("video", "tactic", "v_codes", "evidence")}, ensure_ascii=False))
    else:
        verify(a) if a.verify else (summary(a) if a.summary else run(a))
