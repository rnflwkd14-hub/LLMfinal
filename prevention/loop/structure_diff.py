"""어투만 고친 판이 구조(장면·선택·분기·flag·조건·사례·그림 키)를 바꾸지 않았는지 비교

    python prevention/loop/structure_diff.py OLD.json NEW.json
"""
import json, sys


def skel(s):
    out = {"cast": {k: v["expressions"] for k, v in s["cast"].items()}, "assets": {k: sorted(v) for k, v in s["assets"].items()},
           "vars": s["vars_init"], "scenes": {}}
    scs = [x for ch in s["chapters"] for x in ch["scenes"]] + [x for e in s["endings"] for x in e["scenes"]]
    for sc in scs:
        opts = sc.get("choice", {}).get("options", []) + sc.get("input", {}).get("fallback_options", [])
        out["scenes"][sc["id"]] = {
            "bg": sc.get("bg"), "cg": sc.get("cg"), "cases": sorted(sc.get("cases", [])), "next": sc.get("next"),
            "branch": sc.get("branch"), "opts": [(o.get("fx"), o.get("next")) for o in opts],
            "judge": {k: (v.get("fx"), v.get("next")) for k, v in sc.get("input", {}).get("judge", {}).items()},
            "ifs": sorted({b["if"] for b in sc["beats"] if "if" in b}),
            "signals": sorted(b["signal"] for b in sc["beats"] if "signal" in b),
            "items": sorted(b.get("item") or b.get("cg") for b in sc["beats"] if "item" in b or "cg" in b)}
    out["endings"] = [(e["id"], e["kind"]) for e in s["endings"]]
    return out


a, b = (skel(json.load(open(p, encoding="utf-8"))) for p in sys.argv[1:3])
diff = []
for k in ("cast", "assets", "vars", "endings"):
    if a[k] != b[k]:
        diff.append(f"{k} 바뀜")
for sid in sorted(set(a["scenes"]) | set(b["scenes"])):
    x, y = a["scenes"].get(sid), b["scenes"].get(sid)
    if x is None or y is None:
        diff.append(f"{sid}: {'새 장면' if x is None else '사라짐'}")
        continue
    for k in x:
        if x[k] != y[k]:
            diff.append(f"{sid}: {k} 바뀜")
print("구조 차이 없음" if not diff else "\n".join(diff))
sys.exit(1 if diff else 0)
