"""고른 원 해상도 PNG → 화면용 최종 그림 (×2, nearest) + 개요 이미지

    python prevention/art/finalize.py survey_counselor OUT_DIR picks_seed.json
      OUT_DIR = art/out/survey_counselor (base_B/<id>/s<seed>_native.png, expr_B/...)
      picks_seed.json = {"cafe_night": 23, "haram_neutral": 11, ...}
결과: web/public/art/<persona>/<id>.png, art/out/<persona>/overview.png
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sheets import overview  # noqa: E402


NEAR_WHITE = (238, 234, 228)  # 순백 대신 (UI: 흰 카드와 겹쳐 사라짐 방지)


def no_white(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA") if "A" in im.getbands() else im.convert("RGB")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            c = px[x, y]
            if min(c[:3]) >= 248:
                px[x, y] = NEAR_WHITE + tuple(c[3:])
    return im


def drop_lone(im: Image.Image, passes: int = 4) -> Image.Image:
    """외톨이 픽셀(상하좌우 네 이웃과 모두 다른 색)을 주변 8칸에서 가장 흔한 색으로 바꾼다 (UI 규칙: 외톨이 없음)."""
    px, w, h = im.load(), im.width, im.height
    for _ in range(passes):
        n = 0
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                c = px[x, y]
                if all(px[x + dx, y + dy] != c for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    nb = [px[x + dx, y + dy] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
                    px[x, y] = max(set(nb), key=nb.count)
                    n += 1
        if not n:
            break
    return im


def check(nat: Image.Image, big: Image.Image) -> list[str]:
    """UI 도트 규칙 점검 (공유 노트 prev-ui_도트품질_화면규칙.md): 64색 이하·순백 없음·알파 0/255·×2 블록 균일·외톨이 픽셀"""
    bad = []
    cols = {c[:3] for c in nat.getdata() if len(c) < 4 or c[3]}
    if len(cols) > 64:
        bad.append(f"{len(cols)}색")
    if (255, 255, 255) in cols:
        bad.append("순백")
    if "A" in nat.getbands() and set(nat.getchannel("A").getdata()) - {0, 255}:
        bad.append("반투명")
    if big.resize(nat.size, Image.NEAREST).resize(big.size, Image.NEAREST).tobytes() != big.tobytes():
        bad.append("블록 섞임")
    p, w, h, lone = nat.load(), nat.width, nat.height, 0
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            c = p[x, y]
            if all(p[x + dx, y + dy] != c for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                lone += 1
    if lone > w * h * 0.002:
        bad.append(f"외톨이 {lone}")
    return bad


def main() -> None:
    persona, out_dir, picks = sys.argv[1], Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    web = HERE.parent / "web" / "public" / "art" / persona
    web.mkdir(parents=True, exist_ok=True)
    for i, seed in picks.items():
        src = next((p for p in (out_dir / d / i / f"s{seed}_native.png" for d in ("redo_B", "bgfix_B", "expr_B", "base_B")) if p.exists()), None)
        if not src:
            print("없음:", i, seed, file=sys.stderr)
            continue
        im = drop_lone(no_white(Image.open(src)))
        big = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
        big.save(web / f"{i}.png")
        bad = check(im, big)
        print(i, seed, "OK" if not bad else "점검 실패: " + ", ".join(bad))
    overview(web, out_dir / "overview.png")


if __name__ == "__main__":
    main()
