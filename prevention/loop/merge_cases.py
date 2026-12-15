"""사례 모음 갱신: 기존 c001~c122 + 새 영상(45번~) + 웹 자료 → data/feedback_lab/cases_v1.json

    python prevention/loop/merge_cases.py

- 기존 사례 번호(cNNN)는 그대로 둔다. 새 영상 사례는 vNNN, 웹 사례는 wNNN.
- 영상 사례는 evidence 가 원문 자막에 있는지 대조 ([단체] 조각 허용). 웹 사례는 원문을 저장하지 않으므로 대조하지 않고 출처만 남긴다.
- 출력에는 의역(tactic·signal·detail·line)만 담는다 (evidence 원문 문구는 넣지 않음 → 저장소에 올려도 됨).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "feedback_lab"
BANNED = ["신천지", "이만희", "정명석", "JMS", "하나님의교회", "안상홍", "통일교", "대순", "증산도", "구원파", "만민", "섭리"]


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def ev_ok(ev: str, raw: str) -> bool:
    parts = [norm(p) for p in ev.split("[단체]") if norm(p)]
    r = norm(raw)
    return bool(parts) and all(p in r for p in parts)


def main() -> None:
    codebook = json.loads((D / "codebook_v0.json").read_text(encoding="utf-8"))
    codes = set(codebook["codes"]) if isinstance(codebook["codes"], list) else set(codebook["codes"])
    if codes and isinstance(next(iter(codes)), dict):
        codes = {c["name"] for c in codebook["codes"]}
    old = json.loads((D / "claude_summary.json").read_text(encoding="utf-8"))["cases_paraphrased"]
    out = [{"id": f"c{i:03d}", "source": c["video"], "kind": "영상", **{k: c.get(k, "") for k in ("stage", "codes", "tactic", "signal")},
            "detail": "", "line": ""} for i, c in enumerate(old, 1)]
    stats = {"old": len(out), "video_new": 0, "video_bad_ev": 0, "web_new": 0, "dropped_name": 0, "bad_code": 0}
    vids = sorted(f for f in (D / "claude_extract").glob("*.jsonl") if int(f.name[:2]) >= 45)
    n = 0
    for f in vids:
        raw_p = D / "raw" / (f.stem + ".txt")
        raw = raw_p.read_text(encoding="utf-8") if raw_p.exists() else ""
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            c = json.loads(line)
            if not ev_ok(c.get("evidence", ""), raw):
                stats["video_bad_ev"] += 1
                continue
            text = " ".join(str(c.get(k, "")) for k in ("tactic", "signal", "detail", "line"))
            if any(b in text for b in BANNED):
                stats["dropped_name"] += 1
                continue
            bad = [x for x in c.get("codes", []) if x not in codes]
            stats["bad_code"] += len(bad)
            n += 1
            out.append({"id": f"v{n:03d}", "source": f.stem, "kind": "영상", "stage": c.get("stage", ""),
                        "codes": [x for x in c.get("codes", []) if x in codes], "tactic": c.get("tactic", ""),
                        "signal": c.get("signal", ""), "detail": c.get("detail", ""), "line": c.get("line", "")})
    stats["video_new"] = n
    n = 0
    for f in sorted((D / "web_extract").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            c = json.loads(line)
            text = " ".join(str(c.get(k, "")) for k in ("tactic", "signal", "detail", "line"))
            if any(b in text for b in BANNED):
                stats["dropped_name"] += 1
                continue
            n += 1
            out.append({"id": f"w{n:03d}", "source": c.get("source", f.stem), "kind": c.get("kind", "기사"),
                        "stage": c.get("stage", ""), "codes": [x for x in c.get("codes", []) if x in codes],
                        "tactic": c.get("tactic", ""), "signal": c.get("signal", ""), "detail": c.get("detail", ""),
                        "line": c.get("line", "")})
    stats["web_new"] = n
    by_code: dict[str, int] = {}
    for c in out:
        for x in c["codes"]:
            by_code[x] = by_code.get(x, 0) + 1
    res = {"version": 1, "note": "cNNN=claude_summary 순번 그대로, vNNN=12/03 보강 영상, wNNN=웹 기사·경험담 (의역만)",
           "stats": stats, "by_code": dict(sorted(by_code.items(), key=lambda x: -x[1])), "cases": out}
    (D / "cases_v1.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
