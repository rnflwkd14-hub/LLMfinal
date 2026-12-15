"""비교 시안 시트 · 결과 개요 이미지 (numpy 없이 Pillow만)

    python prevention/art/sheets.py compare A_OUT B_OUT CEL_RAW OUT.png     # 줄 = 그림·seed, 칸 = 시안 A·B·C
    python prevention/art/sheets.py overview ART_DIR OUT.png [--cols 6]      # 최종 그림 전체 한 장
    python prevention/art/sheets.py raw RAW_DIR OUT_DIR                       # 원본(도트화 전) 그림별 접촉 시트
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

BG = (28, 27, 32)
FG = (232, 230, 236)


def flat(im: Image.Image, color=(72, 66, 78)) -> Image.Image:
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        b = Image.new("RGB", im.size, color)
        b.paste(im, mask=im.getchannel("A"))
        return b
    return im.convert("RGB")


def fit(im: Image.Image, w: int, h: int, smooth: bool) -> Image.Image:
    r = min(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS if smooth else Image.NEAREST)
    c = Image.new("RGB", (w, h), BG)
    c.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return c


def compare(a: Path, b: Path, c: Path, out: Path) -> None:
    W, H, T = 480, 270, 16
    rows = []
    for d in sorted(p for p in c.iterdir() if p.is_dir()):
        for f in sorted(d.glob("s*.png")):
            if f.stem.endswith("_native"):
                continue
            cells = []
            for lab, src, smooth in (("A 320x180", a / d.name / f.name, False), ("B 480x270", b / d.name / f.name, False),
                                     ("C cel", f, True)):
                cells.append((lab, fit(flat(Image.open(src)), W, H, smooth) if src.exists() else None))
            rows.append((f"{d.name} {f.stem}", cells))
    s = Image.new("RGB", (W * 3, (H + T) * len(rows)), BG)
    dr = ImageDraw.Draw(s)
    for r, (name, cells) in enumerate(rows):
        y = r * (H + T)
        for k, (lab, im) in enumerate(cells):
            if im:
                s.paste(im, (k * W, y + T))
            dr.text((k * W + 4, y + 2), f"{lab} | {name}", fill=FG)
    s.save(out)
    print(out, len(rows), "줄")


def overview(art: Path, out: Path, cols: int = 6) -> None:
    W, H, T = 320, 180, 14
    fs = sorted(p for p in art.glob("*.png") if not p.stem.endswith("_native"))
    s = Image.new("RGB", (W * cols, (H + T) * ((len(fs) + cols - 1) // cols)), BG)
    dr = ImageDraw.Draw(s)
    for i, f in enumerate(fs):
        x, y = (i % cols) * W, (i // cols) * (H + T)
        s.paste(fit(flat(Image.open(f)), W, H, False), (x, y + T))
        dr.text((x + 3, y + 1), f.stem, fill=FG)
    s.save(out)
    print(out, len(fs), "장")


def raw(rawdir: Path, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    for d in sorted(p for p in rawdir.iterdir() if p.is_dir()):
        fs = sorted(d.glob("s*.png"))
        if not fs:
            continue
        W, H, T = 480, 270, 14
        s = Image.new("RGB", (W * 2, (H + T) * ((len(fs) + 1) // 2)), BG)
        dr = ImageDraw.Draw(s)
        for i, f in enumerate(fs):
            x, y = (i % 2) * W, (i // 2) * (H + T)
            s.paste(fit(flat(Image.open(f)), W, H, True), (x, y + T))
            dr.text((x + 3, y + 1), f"{d.name} {f.stem}", fill=FG)
        s.save(outdir / f"rawsheet_{d.name}.jpg", quality=85)


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    if cmd == "compare":
        compare(Path(a[0]), Path(a[1]), Path(a[2]), Path(a[3]))
    elif cmd == "overview":
        overview(Path(a[0]), Path(a[1]), int(a[3]) if len(a) > 3 and a[2] == "--cols" else 6)
    elif cmd == "raw":
        raw(Path(a[0]), Path(a[1]))
    else:
        sys.exit("compare | overview | raw")
