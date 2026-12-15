"""보고서 그림 (docs/report/img/). docs/slides/make_charts.py와 같은 방식(matplotlib, 맑은 고딕, 같은 색).

숫자 출처
- 수법 코드 수: data/feedback_lab/cases_v1.json 의 by_code (파일에서 직접 읽음)
- 대본 검수 회차: prevention/docs/LOOP.md 의 두 표
- 규칙 대 LLM: docs/FEEDBACK_LAB.md 피드백 2 비교표
그림 조각: prevention/web/public/art/ 의 최종 그림을 줄여 붙임

    python docs/report/make_charts.py            (저장소 안: docs/report/)
    REPO=<저장소 경로> python make_charts.py     (다른 곳에서 돌릴 때)
"""
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
ROOT = Path(os.environ["REPO"]) if os.environ.get("REPO") else Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "img"
OUT.mkdir(exist_ok=True)
ART = ROOT / "prevention/web/public/art"
GREEN, ACC, GREY = "#4a2e5a", "#b8860b", "#a59eab"


def _clean(ax):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def codes():
    d = json.loads((ROOT / "data/feedback_lab/cases_v1.json").read_text(encoding="utf-8"))["by_code"]
    items = sorted(d.items(), key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(6.4, 5.4), dpi=150)
    top = {k for k, _ in sorted(d.items(), key=lambda x: -x[1])[:3]}
    bars = ax.barh([k for k, _ in items], [v for _, v in items],
                   color=[GREEN if k in top else GREY for k, _ in items], height=0.7)
    for b, (_, v) in zip(bars, items):
        ax.text(v + 1.5, b.get_y() + b.get_height() / 2, str(v), va="center", fontsize=9.5)
    ax.set_xlabel("사례 수 (한 사례에 코드 여러 개 가능)", fontsize=10)
    ax.tick_params(axis="y", labelsize=10)
    ax.set_xlim(0, max(d.values()) * 1.12)
    _clean(ax)
    fig.tight_layout()
    fig.savefig(OUT / "codes.png")
    plt.close(fig)


def loop():
    # LOOP.md: 설문 상담자 1·2·3회차, 동아리 섭외자 1회차
    labels = ["설문 1회차", "설문 2회차", "설문 3회차", "동아리 1회차"]
    grounded = [55.3, 76.1, 97.9, 82.1]
    awkward = [10.94, 3.51, 0.78, 10.35]
    cols = [GREY, GREY, GREEN, ACC]
    fig, axs = plt.subplots(1, 2, figsize=(10.5, 3.5), dpi=150)
    for ax, vals, title, goal, fmt, gtxt in (
        (axs[0], grounded, "근거 일치 '예' 비율 (%)", 90, "{:.1f}", "목표 ≥ 90"),
        (axs[1], awkward, "어색한 문장 (100박자당)", 2, "{:.2f}", "목표 ≤ 2"),
    ):
        bars = ax.bar(range(4), vals, color=cols, width=0.6)
        ax.axhline(goal, ls="--", color="#555", lw=1)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v, fmt.format(v), ha="center", va="bottom", fontsize=10.5, fontweight="bold")
        ax.set_xticks(range(4))
        ax.set_xticklabels(labels, fontsize=9.5)
        ax.set_title(f"{title} — 점선 {gtxt}", fontsize=11.5)
        ax.set_ylim(0, max(vals) * 1.18)
        _clean(ax)
    fig.tight_layout()
    fig.savefig(OUT / "loop.png")
    plt.close(fig)


def cast_strip():
    """포교자 쪽 인물 기준 초상 6 + 친구 2 (두 편)"""
    picks = [("club_recruiter", "doyun_smile"), ("club_recruiter", "sua_smile"), ("club_recruiter", "minjeong_smile"),
             ("club_recruiter", "won_neutral"), ("survey_counselor", "haram_smile"), ("survey_counselor", "seo_neutral"),
             ("club_recruiter", "haeun_neutral"), ("survey_counselor", "hansol_neutral")]
    ims = [Image.open(ART / p / f"{n}.png").convert("RGBA") for p, n in picks]
    h = 240
    ims = [im.resize((round(im.width * h / im.height), h), Image.NEAREST) for im in ims]
    gap = 6
    W = sum(im.width for im in ims) + gap * (len(ims) - 1)
    canvas = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    x = 0
    for im in ims:
        bg = Image.new("RGBA", im.size, (241, 236, 244, 255))
        bg.alpha_composite(im)
        canvas.paste(bg, (x, 0))
        x += im.width + gap
    canvas.save(OUT / "cast.png")


def art_copies():
    for p, n, w in (("club_recruiter", "cg_gate", 960), ("club_recruiter", "cg_welcome", 960),
                    ("club_recruiter", "cg_stage", 960), ("club_recruiter", "cg_rescue", 960),
                    ("survey_counselor", "cg_survey", 960), ("survey_counselor", "cafe_night", 960),
                    ("club_recruiter", "item_cert", 480), ("survey_counselor", "item_result", 480)):
        im = Image.open(ART / p / f"{n}.png").convert("RGB")
        if im.width != w:
            im = im.resize((w, round(im.height * w / im.width)), Image.NEAREST)
        im.save(OUT / f"art_{n}.png")
    for p in ("club_recruiter", "survey_counselor"):
        im = Image.open(ROOT / f"prevention/art/overview_{p}.png").convert("RGB")
        im.thumbnail((1600, 1600))
        im.save(OUT / f"overview_{p}.jpg", quality=88)


codes()
loop()
cast_strip()
art_copies()
print("완료:", sorted(x.name for x in OUT.iterdir()))
