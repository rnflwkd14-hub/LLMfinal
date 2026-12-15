"""피드백 실험: 포교 수법 영상 자막 확인·수집 (GPU 불필요).

    uv run python scripts/feedback_lab/collect_subs.py probe     # 길이·자막 유무 → data/feedback_lab/video_probe.csv
    uv run python scripts/feedback_lab/collect_subs.py fetch     # 자막 받기 → data/feedback_lab/raw/ (git 제외) → 평문 txt

원문 자막은 분석용. 저장소에는 video_probe.csv(메타)만 올린다. 재배포 금지.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "feedback_lab"
RAW = D / "raw"
YTDLP = ["uvx", "yt-dlp"]


START = int(sys.argv[2]) if len(sys.argv) > 2 else 0  # 이 번호부터만 (12/03 보강분: probe/fetch 60번대)


def videos() -> list[dict]:
    with open(D / "video_candidates.csv", encoding="utf-8") as f:
        return [v for v in csv.DictReader(f) if int(v["no"]) >= START]


def probe() -> None:
    rows = []
    for v in videos():
        r = subprocess.run(YTDLP + ["-j", "--skip-download", "--no-warnings", v["url"]], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0 or not r.stdout.strip():
            err = (r.stderr.strip().splitlines() or ["?"])[-1][:120]
            rows.append({"no": v["no"], "video_id": v["video_id"], "ok": 0, "title": "", "channel": "", "upload": "", "min": "",
                         "lang": "", "manual_subs": "", "auto_ko": "", "auto_en": "", "error": err})
            print(v["no"], "실패", err, flush=True)
            continue
        j = json.loads(r.stdout.splitlines()[0])
        subs, auto = j.get("subtitles") or {}, j.get("automatic_captions") or {}
        row = {"no": v["no"], "video_id": v["video_id"], "ok": 1, "title": j.get("title", ""), "channel": j.get("channel", ""),
               "upload": j.get("upload_date", ""), "min": round((j.get("duration") or 0) / 60, 1), "lang": j.get("language") or "",
               "manual_subs": "|".join(k for k in subs if k != "live_chat"),
               "auto_ko": int("ko" in auto or "ko-orig" in auto), "auto_en": int("en" in auto or "en-orig" in auto), "error": ""}
        rows.append(row)
        print(v["no"], row["min"], "분", "수동:", row["manual_subs"] or "-", "자동ko:", row["auto_ko"], row["title"][:40], flush=True)
    if START and (D / "video_probe.csv").exists():  # 기존 결과에 덧붙임
        old = [r for r in csv.DictReader(open(D / "video_probe.csv", encoding="utf-8")) if int(r["no"]) < START]
        rows = old + rows
    with open(D / "video_probe.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def vtt_text(p: Path) -> str:
    """VTT → 평문: 시간줄·태그 제거, 자동 자막의 겹치는 줄 중복 제거."""
    out: list[str] = []
    for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip() or "-->" in ln or ln.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        t = re.sub(r"<[^>]+>", "", ln).strip()
        if t and (not out or t != out[-1]):
            out.append(t)
    return "\n".join(out)


def fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    probe_rows = {r["video_id"]: r for r in csv.DictReader(open(D / "video_probe.csv", encoding="utf-8"))}
    for v in videos():
        pr = probe_rows.get(v["video_id"])
        if not pr or pr["ok"] != "1":
            continue
        en = "영어" in v["note"]
        manual = pr["manual_subs"].split("|") if pr["manual_subs"] else []
        lang = next((l for l in manual if l.startswith("en" if en else "ko")), None)
        args = ["--write-subs", "--sub-langs", lang] if lang else ["--write-auto-subs", "--sub-langs", "en.*" if en else "ko.*"]
        if not lang and not int(pr["auto_en" if en else "auto_ko"]):
            print(v["no"], "자막 없음 → whisper 대상", flush=True)
            continue
        out = str(RAW / f"{int(v['no']):02d}_{v['video_id']}.%(ext)s")
        subprocess.run(YTDLP + ["--skip-download", "--no-warnings", "--sub-format", "vtt", *args, "-o", out, v["url"]],
                       capture_output=True, text=True, encoding="utf-8")
        got = sorted(RAW.glob(f"{int(v['no']):02d}_{v['video_id']}*.vtt"))
        if not got:
            print(v["no"], "받기 실패", flush=True)
            continue
        txt = vtt_text(got[0])
        (RAW / f"{int(v['no']):02d}_{v['video_id']}.txt").write_text(txt, encoding="utf-8")
        print(v["no"], "수동" if lang else "자동", len(txt), "자", flush=True)


if __name__ == "__main__":
    {"probe": probe, "fetch": fetch}[sys.argv[1]]()
