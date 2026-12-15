"""대본 검사: python prevention/story/validate.py prevention/story/<persona>.json [...]
참조(인물·표정·그림·다음 장면)·조건식·분량·금지어를 검사하고 요약을 낸다. 문제가 있으면 종료 코드 1."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BANNED = ["신천지", "이만희", "정명석", "JMS", "하나님의교회", "안상홍", "통일교", "대순", "증산도", "구원파"]
COND = re.compile(r"^\s*(flag:[\w가-힣]+|(suspicion|reliance|ties)\s*(>=|<=|==|>|<)\s*-?\d+)\s*$")
VARS = {"suspicion", "reliance", "ties", "flag"}


def check(path: Path) -> tuple[list[str], dict]:
    s = json.loads(path.read_text(encoding="utf-8"))
    errs: list[str] = []
    cast, assets = s.get("cast", {}), s.get("assets", {})
    scenes = {}
    for ch in s.get("chapters", []):
        for sc in ch.get("scenes", []):
            scenes[sc["id"]] = sc
    for en in s.get("endings", []):
        for sc in en.get("scenes", []):
            scenes[sc["id"]] = sc
    targets = set(scenes) | {e["id"] for e in s.get("endings", [])}
    lines = chars = signals = choices = inputs = 0

    def nxt(where: str, n: str | None) -> None:
        if n and n not in targets:
            errs.append(f"{where}: next '{n}' 없음")

    def fx(where: str, f: dict) -> None:
        for k in f:
            if k not in VARS:
                errs.append(f"{where}: fx 변수 '{k}'")

    for sid, sc in scenes.items():
        for k in ("bg", "cg"):
            if sc.get(k) and sc[k] not in assets.get(k, {}):
                errs.append(f"{sid}: {k} '{sc[k]}' 없음")
        for b in sc.get("beats", []):
            lines += 1
            txt = b.get("t") or b.get("n") or b.get("think") or (b.get("phone") or {}).get("t") or b.get("hint") or ""
            chars += len(txt)
            if any(w in txt for w in BANNED):
                errs.append(f"{sid}: 금지어 '{txt[:30]}'")
            if "who" in b and b["who"] != "me":
                c = cast.get(b["who"])
                if not c:
                    errs.append(f"{sid}: 인물 '{b['who']}' 없음")
                elif b.get("expr") and b["expr"] not in c.get("expressions", []):
                    errs.append(f"{sid}: {b['who']} 표정 '{b['expr']}' 없음")
            for k in ("cg", "item"):
                if k in b and b[k] not in assets.get(k, {}):
                    errs.append(f"{sid}: {k} '{b[k]}' 없음")
            if "if" in b:
                for part in b["if"].split("&&"):
                    if not COND.match(part):
                        errs.append(f"{sid}: beat 조건식 '{b['if']}'")
            if "signal" in b:
                signals += 1
            if len(b.get("t", "")) > 80:
                errs.append(f"{sid}: 대사 80자 넘음 ({len(b['t'])})")
        if "choice" in sc:
            choices += 1
            for o in sc["choice"]["options"]:
                fx(sid, o.get("fx", {}))
                nxt(sid, o.get("next"))
        if "input" in sc:
            inputs += 1
            npc = sc["input"].get("npc")
            if npc and npc not in cast:
                errs.append(f"{sid}: input.npc '{npc}' 없음")
            if sc["input"].get("medium", "face") not in ("face", "phone"):
                errs.append(f"{sid}: input.medium")
            for o in sc["input"].get("fallback_options", []):
                fx(sid, o.get("fx", {}))
                nxt(sid, o.get("next"))
            for k, v in sc["input"].get("judge", {}).items():
                if k not in ("경계", "망설임", "동조"):
                    errs.append(f"{sid}: judge 키 '{k}'")
                fx(sid, v.get("fx", {}))
                nxt(sid, v.get("next"))
        for br in sc.get("branch", []):
            for part in br["if"].split("&&"):
                if not COND.match(part):
                    errs.append(f"{sid}: 조건식 '{br['if']}'")
            nxt(sid, br.get("next"))
        nxt(sid, sc.get("next"))
        is_end_scene = any(sc in e.get("scenes", []) for e in s.get("endings", []))
        if not (sc.get("next") or sc.get("choice") or sc.get("input") or sc.get("branch")) and not is_end_scene:
            errs.append(f"{sid}: 막다른 장면")
    for e in s.get("endings", []):
        if not e.get("scenes"):
            errs.append(f"{e['id']}: 결말 장면 없음")
        if not e.get("debrief", {}).get("tactics"):
            errs.append(f"{e['id']}: 해설 없음")
    # 도달 가능성
    first = s["chapters"][0]["scenes"][0]["id"] if s.get("chapters") else None
    seen, todo = set(), [first] if first else []
    while todo:
        x = todo.pop()
        if x in seen or x not in targets:
            continue
        seen.add(x)
        sc = scenes.get(x)
        if sc is None:  # 결말 id → 첫 장면
            e = next(e for e in s["endings"] if e["id"] == x)
            todo += [e["scenes"][0]["id"]] if e.get("scenes") else []
            continue
        outs = [sc.get("next")] + [o.get("next") for o in sc.get("choice", {}).get("options", [])]
        outs += [o.get("next") for o in sc.get("input", {}).get("fallback_options", [])]
        outs += [v.get("next") for v in sc.get("input", {}).get("judge", {}).values()]
        outs += [b.get("next") for b in sc.get("branch", [])]
        todo += [o for o in outs if o]
    unreached = sorted(set(scenes) - seen)
    if unreached:
        errs.append(f"닿지 않는 장면 {len(unreached)}개: {unreached[:8]}")
    stats = {"file": path.name, "scenes": len(scenes), "beats": lines, "chars": chars, "signals": signals,
             "choices": choices, "inputs": inputs, "endings": len(s.get("endings", [])),
             "bg": len(assets.get("bg", {})), "cg": len(assets.get("cg", {})), "item": len(assets.get("item", {})),
             "portraits": sum(len(c.get("expressions", [])) for c in cast.values())}
    return errs, stats


if __name__ == "__main__":
    bad = False
    for p in sys.argv[1:]:
        errs, st = check(Path(p))
        print(json.dumps(st, ensure_ascii=False))
        for e in errs[:60]:
            print("  !", e)
        bad |= bool(errs)
    sys.exit(1 if bad else 0)
