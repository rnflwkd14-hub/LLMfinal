"""피드백 실험: Claude(Sonnet) 직접 추출 결과 검증·통계.

    python scripts/feedback_lab/claude_summary.py
입력: data/feedback_lab/claude_extract/*.jsonl (git 제외) · 원문 data/feedback_lab/raw/*.txt
출력: data/feedback_lab/claude_summary.json (git 포함: 통계 + 의역 사례만, 근거 원문 구절은 넣지 않음)
"""
from __future__ import annotations

import collections
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "feedback_lab"
CB = json.loads((D / "codebook_v0.json").read_text(encoding="utf-8"))
EXCLUDE = {"22", "23", "30"}  # 사용자 제외 12/03
NAMES = ["신천지", "이만희", "이만이", "정명석", "jms", "대순", "증산도", "하나님의교회", "안상홍", "통일교"]


def sq(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s.lower())


def main() -> None:
    meta = {r["no"]: r for r in csv.DictReader(open(D / "video_candidates.csv", encoding="utf-8"))}
    rows, per_video = [], {}
    for f in sorted((D / "claude_extract").glob("*.jsonl")):
        no = f.stem[:2].lstrip("0")
        if no in EXCLUDE:
            continue
        raw = sq((D / "raw" / f"{f.stem}.txt").read_text(encoding="utf-8"))
        rs = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        for r in rs:
            ev = re.sub(r"\[(단체|인물)\]", "", r.get("evidence", ""))
            # 가림 때문에 끊긴 근거는 조각마다 대조
            parts = [p for p in re.split(r"\[(?:단체|인물)\]", r.get("evidence", "")) if len(sq(p)) >= 4]
            r["ev_ok"] = bool(parts) and all(sq(p) in raw for p in parts) if "[" in r.get("evidence", "") else sq(ev) in raw
            r["name_leak"] = any(n in sq(r.get("tactic", "") + r.get("signal", "") + r.get("evidence", "")) for n in NAMES)
            r["bad_code"] = [c for c in r.get("codes", []) if c not in CB["codes"]] or (r.get("stage") not in CB["stages"])
            r["group"] = meta.get(no, {}).get("group", "")
            rows.append(r)
        per_video[f.stem] = len(rs)
    n = len(rows)
    ok = [r for r in rows if r["ev_ok"] and not r["name_leak"] and not r["bad_code"]]
    code_n = collections.Counter(c for r in ok for c in r["codes"])
    pair_n = collections.Counter(tuple(sorted(r["codes"])) for r in ok if len(r["codes"]) == 2)
    by_group = collections.defaultdict(collections.Counter)
    by_stage = collections.defaultdict(collections.Counter)
    for r in ok:
        for c in r["codes"]:
            by_group[r["group"]][c] += 1
            by_stage[r["stage"]][c] += 1
    s = {
        "videos": len(per_video), "videos_empty": sorted(k for k, v in per_video.items() if v == 0),
        "cases": n, "evidence_ok": sum(r["ev_ok"] for r in rows), "name_leak": sum(r["name_leak"] for r in rows),
        "bad_code": sum(bool(r["bad_code"]) for r in rows), "cases_clean": len(ok),
        "per_video": per_video,
        "codes": dict(code_n.most_common()), "unused_codes": [c for c in CB["codes"] if not code_n[c]],
        "stages": dict(collections.Counter(r["stage"] for r in ok).most_common()),
        "code_pairs_top": [f"{a}+{b}: {k}" for (a, b), k in pair_n.most_common(10)],
        "codes_by_stage": {k: dict(v.most_common()) for k, v in by_stage.items()},
        "codes_by_group": {k: dict(v.most_common()) for k, v in by_group.items()},
        "cases_paraphrased": [{"video": r["video"], "stage": r["stage"], "codes": r["codes"], "tactic": r["tactic"],
                               "signal": r.get("signal", "")} for r in ok],
    }
    (D / "claude_summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in s.items() if k not in ("cases_paraphrased", "per_video", "codes_by_group", "codes_by_stage")},
                     ensure_ascii=False))
    for r in rows:
        if not r["ev_ok"] or r["name_leak"] or r["bad_code"]:
            print("문제:", r["video"], "근거불일치" if not r["ev_ok"] else "", "이름노출" if r["name_leak"] else "",
                  "코드오류" if r["bad_code"] else "", "|", r["tactic"][:50])


if __name__ == "__main__":
    main()
