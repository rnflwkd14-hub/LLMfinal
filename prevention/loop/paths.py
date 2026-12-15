"""대본을 실제로 한 길씩 따라가 '그 길에서 보이는 줄만' 평문으로 뽑는다 (선택 어긋남 검사용).

    python prevention/loop/paths.py prevention/story/survey_counselor.json OUT_DIR [--n 12] [--seed 0]

- 모든 선택지를 고르게 섞은 무작위 길 N개 + '항상 첫째/둘째/마지막 선택' 길 3개
- 엔진과 같은 규칙: fx(clamp 0~10, flag), beat if, branch(첫 일치) → next
- 자유 입력은 fallback_options 로 처리
- OUT_DIR/path_XX.txt (장면 id · 보인 줄 · 고른 선택 · 숨은 값) + summary.json (결말 분포)
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

COND = re.compile(r"^\s*(?:flag:([\w가-힣]+)|(suspicion|reliance|ties)\s*(>=|<=|==|>|<)\s*(-?\d+))\s*$")


def test(expr: str, v: dict, flags: set) -> bool:
    for part in expr.split("&&"):
        m = COND.match(part)
        if not m:
            return False
        if m.group(1):
            if m.group(1) not in flags:
                return False
            continue
        a, op, n = v[m.group(2)], m.group(3), int(m.group(4))
        if not {">=": a >= n, "<=": a <= n, ">": a > n, "<": a < n, "==": a == n}[op]:
            return False
    return True


def walk(s: dict, policy) -> tuple[list[str], str]:
    scenes, endings = {}, {e["id"]: e for e in s["endings"]}
    for ch in s["chapters"]:
        for sc in ch["scenes"]:
            scenes[sc["id"]] = sc
    end_of = {}
    for e in s["endings"]:
        for sc in e["scenes"]:
            scenes[sc["id"]] = sc
            end_of[sc["id"]] = e["id"]
    cast = s["cast"]
    v, flags = dict(s["vars_init"]), set()
    cur, out, ending = s["chapters"][0]["scenes"][0]["id"], [], ""
    for _ in range(400):
        if cur in endings:
            cur = endings[cur]["scenes"][0]["id"]
        sc = scenes[cur]
        out.append(f"\n## {cur}  {json.dumps(v, ensure_ascii=False)} flags={sorted(flags)}")
        for b in sc.get("beats", []):
            if b.get("if") and not test(b["if"], v, flags):
                continue
            if "who" in b:
                name = s["protagonist"]["name"] if b["who"] == "me" else cast.get(b["who"], {}).get("name", b["who"])
                out.append(f"{name}: {b.get('t', '')}")
            elif "think" in b:
                out.append(f"(속) {b['think']}")
            elif "phone" in b:
                out.append(f"[폰 {cast.get(b['phone']['from'], {}).get('name', b['phone']['from'])}] {b['phone']['t']}")
            elif "signal" in b:
                out.append(f"  …? [{b['signal']}] {b.get('hint', '')}")
            else:
                t = b.get("n") or b.get("t") or ""
                if t:
                    out.append(f"- {t}")
        opts = sc.get("choice", {}).get("options") or sc.get("input", {}).get("fallback_options")
        nxt = None
        if opts:
            o = policy(opts)
            out.append(f">> 선택: {o['t']}  fx={o.get('fx', {})}")
            for k in ("suspicion", "reliance", "ties"):
                if o.get("fx", {}).get(k):
                    v[k] = max(0, min(10, v[k] + o["fx"][k]))
            if o.get("fx", {}).get("flag"):
                flags.add(o["fx"]["flag"])
            nxt = o.get("next")
        if not nxt:
            for br in sc.get("branch", []):
                if test(br["if"], v, flags):
                    nxt = br["next"]
                    break
        nxt = nxt or sc.get("next")
        if not nxt:
            ending = end_of.get(cur, "?")
            break
        cur = nxt
    return out, ending


def main() -> None:
    src, outd = Path(sys.argv[1]), Path(sys.argv[2])
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 12
    rnd = random.Random(int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 0)
    s = json.loads(src.read_text(encoding="utf-8"))
    outd.mkdir(parents=True, exist_ok=True)
    pols = [("first", lambda o: o[0]), ("second", lambda o: o[min(1, len(o) - 1)]), ("last", lambda o: o[-1])]
    pols += [(f"rand{i}", lambda o: rnd.choice(o)) for i in range(n)]
    dist = {}
    for i, (name, pol) in enumerate(pols):
        lines, end = walk(s, pol)
        dist[end] = dist.get(end, 0) + 1
        (outd / f"path_{i:02d}_{name}_{end}.txt").write_text("\n".join(lines), encoding="utf-8")
    (outd / "summary.json").write_text(json.dumps(dist, ensure_ascii=False), encoding="utf-8")
    print(dist)


if __name__ == "__main__":
    main()
