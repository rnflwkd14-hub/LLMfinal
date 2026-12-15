"""어투 고도화 패치 적용기 (장면 박자를 통째로 갈아 끼움, 구조 키는 그대로인지 장면마다 확인)

    python prevention/loop/survey_counselor/voice/apply.py SCRIPT.json PATCH.txt [PATCH2.txt ...]

패치 문법 (한 줄 = 한 박자, 앞에 [if 조건] 붙이면 조건 박자)
  @ 장면id            이 장면의 beats를 아래 줄들로 교체 (선택지 줄만 있으면 beats는 그대로)
  n: 서술 / think: 속마음 / me: 지우 대사 / <cast>.<expr>: 대사 / <cast>: 대사(표정 없음)
  phone <보낸이>: 메시지 / signal <사례>: hint / item <키>: 설명 / cg <키>: 설명
  ? 선택지·입력 prompt / o<번호>: 선택지 문장 || note / j <판정>: note
  @@ 결말id           결말 해설 고치기: summary: / what<번호>: / signal<번호>: / say<번호>: / real<번호>:
  # 주석, 빈 줄 무시
"""
import json, re, sys

path, patches = sys.argv[1], sys.argv[2:]
d = json.load(open(path, encoding="utf-8"))
scenes = {x["id"]: x for ch in d["chapters"] for x in ch["scenes"]}
scenes.update({x["id"]: x for e in d["endings"] for x in e["scenes"]})
ends = {e["id"]: e for e in d["endings"]}
cast = set(d["cast"])
errs = []
touched = set()


def parse_beat(line):
    cond = None
    m = re.match(r"\[if ([^\]]+)\]\s*(.*)", line)
    if m:
        cond, line = m.group(1), m.group(2)
    head, _, body = line.partition(":")
    head, body = head.strip(), body.strip()
    parts = head.split(None, 1)
    if head == "n":
        b = {"n": body}
    elif head == "think":
        b = {"think": body}
    elif head == "me":
        b = {"who": "me", "t": body}
    elif parts[0] in ("phone", "signal", "item", "cg") and len(parts) == 2:
        k, v = parts
        b = {"phone": {"from": v, "t": body}} if k == "phone" else {"signal": v, "hint": body} if k == "signal" else {k: v, "t": body}
    elif head.split(".")[0] in cast:
        w, _, e = head.partition(".")
        b = {"who": w, "expr": e, "t": body} if e else {"who": w, "t": body}
    else:
        raise ValueError(f"모르는 줄: {line}")
    if cond:
        b = {"if": cond, **b}
    return b


def skel(sc):
    return (sorted({b["if"] for b in sc["beats"] if "if" in b}), sorted(b["signal"] for b in sc["beats"] if "signal" in b),
            sorted(b.get("item") or b.get("cg") for b in sc["beats"] if "item" in b or "cg" in b))


def texts(b):
    for k in ("n", "think", "t", "hint"):
        if k in b:
            yield b[k]
    if "phone" in b:
        yield b["phone"]["t"]


for pf in patches:
    cur, beats, mode = None, None, None

    def flush():
        if mode == "scene" and beats:
            sc = scenes[cur]
            old = skel(sc)
            sc["beats"] = beats
            touched.add(cur)
            if skel(sc) != old:
                errs.append(f"{cur}: 구조 키 바뀜 {old} -> {skel(sc)}")
            if not 6 <= len(beats) <= 25:
                errs.append(f"{cur}: 박자 수 {len(beats)}")

    for raw in open(pf, encoding="utf-8"):
        line = raw.rstrip("\n").strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@@"):
            flush()
            cur, beats, mode = line[2:].strip(), [], "end"
            continue
        if line.startswith("@"):
            flush()
            cur, beats, mode = line[1:].strip(), [], "scene"
            if cur not in scenes:
                errs.append(f"없는 장면 {cur}")
            continue
        try:
            if mode == "end":
                k, _, v = line.partition(":")
                k, v = k.strip(), v.strip()
                db = ends[cur]["debrief"]
                m = re.match(r"(what|signal|say|real)(\d+)$", k)
                if k == "summary":
                    db["summary"] = v
                elif k == "help":
                    db["help"] = v
                elif m and m.group(1) == "real":
                    db["real_cases"][int(m.group(2)) - 1] = v
                elif m:
                    db["tactics"][int(m.group(2)) - 1][m.group(1)] = v
                else:
                    raise ValueError(line)
                continue
            sc = scenes[cur]
            box = sc.get("choice") or sc.get("input")
            if line.startswith("?"):
                box["prompt"] = line[1:].strip()
            elif re.match(r"o\d+:", line):
                k, _, v = line.partition(":")
                opts = sc["choice"]["options"] if "choice" in sc else sc["input"]["fallback_options"]
                t, _, note = v.partition("||")
                o = opts[int(k[1:]) - 1]
                o["t"] = t.strip()
                if note.strip():
                    o["note"] = note.strip()
            elif re.match(r"j \S+:", line):
                k, _, v = line.partition(":")
                sc["input"]["judge"][k[2:].strip()]["note"] = v.strip()
            else:
                beats.append(parse_beat(line))
        except Exception as ex:  # noqa
            errs.append(f"{pf}:{cur}: {ex} :: {line[:40]}")
    flush()

for sid, sc in scenes.items():
    if sid not in touched:
        continue
    for b in sc["beats"]:
        for t in texts(b):
            if len(t) > 80:
                errs.append(f"{sid}: 80자 넘음 ({len(t)}) {t[:30]}")

if errs:
    print("\n".join(errs))
    sys.exit(1)
open(path, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, indent=1) + "\n")
print("적용 완료", len(patches))
