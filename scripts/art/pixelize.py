"""생성 이미지 → 진짜 도트 (격자·공용 팔레트). 원칙: docs/ART_STYLE.md

    python pixelize.py SPEC.json RAW_DIR OUT_DIR [ids...]   # 후보 전부 (판독용 시트)
    python pixelize.py SPEC.json RAW_DIR OUT_DIR --final   # 고른 것만, 팔레트 다시 뽑아 최종본

RAW_DIR/<id>/s<seed>.png 를 읽어
  1) 모든 원본에서 공용 팔레트 하나를 뽑고 (median cut, spec.pixel.palette_colors)
  2) 원본을 팔레트에 맞춘 뒤 (디더링 없음)
  3) 칸(block)마다 가장 많은 색으로 내린다 (근소하면 평균색 → 가까운 팔레트색)
  4) 외톨이 픽셀을 주변 다수색으로 지우고
  5) 초상만: 테두리에서 번지는 배경을 걷어내 투명하게 하고, 인물 가장자리에 1px 짙은 갈색 외곽선을 그린다
  6) 정수 배율 nearest 로 다시 키운다.
OUT_DIR/<id>/s<seed>.png (게임용 확대본), s<seed>_native.png (원 해상도), palette.png, sheet_<id>.png
numpy + Pillow 만 쓴다 (서버·노트북 어디서나).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def build_palette(images: list[Image.Image], colors: int, accents: int = 16) -> Image.Image:
    """공용 팔레트 = 기본색 (colors - accents, 전체 몽타주 median cut) + 강조색 (채도 높은 픽셀만 따로 median cut).
    넓은 흙빛 면이 색 자리를 다 가져가 머리칼·옷 같은 좁은 진한 색이 사라지는 것을 막는다."""
    thumbs = [np.asarray(im.convert("RGB").resize((im.width // 4, im.height // 4), Image.BOX)) for im in images]
    flat_px = np.concatenate([t.reshape(-1, 3) for t in thumbs])
    hsv = np.asarray(Image.fromarray(flat_px[None]).convert("HSV"))[0]
    sat = flat_px[(hsv[:, 1] > 115) & (hsv[:, 2] > 70)]

    def mc(px: np.ndarray, k: int) -> np.ndarray:
        w = 512
        n = (len(px) // w) * w
        img = Image.fromarray(px[:n].reshape(-1, w, 3).astype(np.uint8))
        q = img.quantize(colors=k, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        return np.array(q.getpalette()[: k * 3]).reshape(-1, 3)

    base = mc(flat_px, colors - accents)
    acc = mc(sat, accents) if len(sat) >= 512 * 4 else np.zeros((0, 3), int)
    pal = np.concatenate([base, acc])
    pal_img = Image.new("P", (1, 1))
    pal = np.concatenate([pal, np.repeat(pal[:1], 256 - len(pal), 0)])  # 빈 칸은 첫 색 반복 (검정이 끼지 않게)
    pal_img.putpalette([int(v) for v in pal.reshape(-1)])
    return pal_img


def pal_array(pal_img: Image.Image, colors: int) -> np.ndarray:
    return np.array(pal_img.getpalette()[: colors * 3], dtype=np.int32).reshape(-1, 3)


def nearest(rgb: np.ndarray, pal: np.ndarray) -> np.ndarray:
    d = ((rgb[..., None, :].astype(np.int32) - pal[None, :, :]) ** 2).sum(-1)
    return d.argmin(-1)


def block_down(idx: np.ndarray, rgb: np.ndarray, pal: np.ndarray, b: int) -> np.ndarray:
    h, w = idx.shape[0] // b, idx.shape[1] // b
    blocks = idx[: h * b, : w * b].reshape(h, b, w, b)
    k = len(pal)
    counts = np.stack([(blocks == c).sum((1, 3)) for c in range(k)], -1)
    order = np.argsort(counts, -1)
    top, second = order[..., -1], order[..., -2]
    share_top = np.take_along_axis(counts, top[..., None], -1)[..., 0] / (b * b)
    share_sec = np.take_along_axis(counts, second[..., None], -1)[..., 0] / (b * b)
    out = top.copy()
    close = (share_top - share_sec) < 0.05
    if close.any():
        mean = rgb[: h * b, : w * b].reshape(h, b, w, b, 3).mean((1, 3))
        out[close] = nearest(mean[close], pal)
    return out


def despeckle(idx: np.ndarray) -> np.ndarray:
    p = np.pad(idx, 1, mode="edge")
    h, w = idx.shape
    neigh = np.stack([p[1 + dy : 1 + dy + h, 1 + dx : 1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx], -1)
    lonely = (neigh != idx[..., None]).all(-1)
    out = idx.copy()
    if lonely.any():
        n = neigh[lonely]
        out[lonely] = np.array([np.bincount(r).argmax() for r in n])
    return out


OUTLINE_RGB = (45, 28, 30)  # 짙은 갈색 (순검정 금지)


def shift(m: np.ndarray, dy: int, dx: int, fill) -> np.ndarray:
    p = np.pad(m, 1, mode="constant", constant_values=fill)
    return p[1 + dy : 1 + dy + m.shape[0], 1 + dx : 1 + dx + m.shape[1]]


def bg_mask(mean: np.ndarray, step: float = 14.0, far: float = 70.0, all_sides: bool = False) -> np.ndarray:
    """원 해상도 평균색에서 테두리(위·양옆 위쪽 70%)부터 매끈하게 이어진 배경을 번져 찾는다.
    인물의 짙은 외곽선이 둑 역할을 해서 비슷한 회색 머리로 새지 않는다."""
    h, w, _ = mean.shape
    seed = np.zeros((h, w), bool)
    seed[0, :] = True
    seed[: int(h * 0.7), 0] = True
    seed[: int(h * 0.7), -1] = True
    if all_sides:  # 건물·소품: 네 변 모두 배경 (초상은 아래가 몸통에 잘림)
        seed[-1, :] = True
        seed[:, 0] = True
        seed[:, -1] = True
    ref = np.median(mean[seed], 0)
    near_ref = np.sqrt(((mean - ref) ** 2).sum(-1)) < far
    region = seed & near_ref
    while True:
        grow = region.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb = shift(region, dy, dx, False)
            nb_col = np.stack([shift(mean[..., c], dy, dx, 0.0) for c in range(3)], -1)
            smooth = np.sqrt(((mean - nb_col) ** 2).sum(-1)) < step
            grow |= nb & smooth & near_ref
        if (grow == region).all():
            return region
        region = grow


def drop_specks(fig: np.ndarray, min_px: int = 12) -> np.ndarray:
    """배경 속에 떠 있는 작은 인물 조각(잡티)을 지운다. 아래 테두리에 닿은 덩어리는 남긴다."""
    h, w = fig.shape
    lab = -np.ones((h, w), int)
    keep = np.zeros((h, w), bool)
    n = 0
    for y, x in zip(*np.nonzero(fig)):
        if lab[y, x] >= 0:
            continue
        stack, comp = [(y, x)], []
        lab[y, x] = n
        while stack:
            cy, cx = stack.pop()
            comp.append((cy, cx))
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < h and 0 <= nx < w and fig[ny, nx] and lab[ny, nx] < 0:
                    lab[ny, nx] = n
                    stack.append((ny, nx))
        ys = [c[0] for c in comp]
        if len(comp) >= min_px or max(ys) == h - 1:
            for c in comp:
                keep[c] = True
        n += 1
    return keep


def pixelize(im: Image.Image, pal_img: Image.Image, pal: np.ndarray, native: tuple[int, int], cutout: bool | str = False) -> tuple[Image.Image, Image.Image]:
    im = im.convert("RGB")
    b = im.width // native[0]
    im = im.crop((0, 0, native[0] * b, native[1] * b))
    rgb = np.asarray(im)
    idx = np.asarray(im.quantize(palette=pal_img, dither=Image.Dither.NONE)).astype(np.int64)
    small = despeckle(block_down(idx, rgb, pal, b))
    out = pal[small].astype(np.uint8)
    if not cutout:
        nat = Image.fromarray(out, "RGB")
        return nat, nat.resize((native[0] * b, native[1] * b), Image.NEAREST)
    mean = rgb.reshape(native[1], b, native[0], b, 3).mean((1, 3))
    fig = drop_specks(~bg_mask(mean, all_sides=(cutout == "all")))
    bg = ~fig
    edge = fig & (shift(bg, 1, 0, False) | shift(bg, -1, 0, False) | shift(bg, 0, 1, False) | shift(bg, 0, -1, False))
    oc = pal[nearest(np.array(OUTLINE_RGB), pal)].astype(np.uint8)
    out[edge] = oc
    rgba = np.dstack([out, np.where(fig, 255, 0).astype(np.uint8)])
    nat = Image.fromarray(rgba, "RGBA")
    return nat, nat.resize((native[0] * b, native[1] * b), Image.NEAREST)


def flat(im: Image.Image, color=(72, 66, 78)) -> Image.Image:
    if im.mode != "RGBA":
        return im.convert("RGB")
    bg = Image.new("RGB", im.size, color)
    bg.paste(im, mask=im.getchannel("A"))
    return bg


def sheet(paths: list[Path], labels: list[str], out: Path, cell_w: int = 640) -> None:
    ims = [flat(Image.open(p)) for p in paths]
    cell_h = round(ims[0].height * cell_w / ims[0].width)
    s = Image.new("RGB", (cell_w * 2, (cell_h + 18) * ((len(ims) + 1) // 2)), (30, 30, 30))
    d = ImageDraw.Draw(s)
    for i, (im, lab) in enumerate(zip(ims, labels)):
        x, y = (i % 2) * cell_w, (i // 2) * (cell_h + 18)
        s.paste(im.resize((cell_w, cell_h), Image.NEAREST), (x, y + 18))
        d.text((x + 4, y + 3), lab, fill=(230, 230, 230))
    s.save(out)


def final(spec: dict, raw: Path, out: Path) -> None:
    """고른 것(picked + edits_picked)만으로 팔레트를 다시 뽑아 최종본을 <id>.png / <id>_native.png 로 쓴다."""
    px = spec["pixel"]
    chosen = {**spec["picked"], **spec.get("edits_picked", {})}
    role_of = {j["id"]: j["role"] for j in spec["candidates"]}
    role_of.update({e["id"]: role_of[e["from"]] for e in spec.get("edits", [])})
    srcs = {i: raw / i / f"s{seed}.png" for i, seed in chosen.items()}
    pal_img = build_palette([Image.open(p) for p in srcs.values()], px["palette_colors"])
    pal = pal_array(pal_img, px["palette_colors"])
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.repeat(np.repeat(pal[None].astype(np.uint8), 24, 0), 24, 1), "RGB").save(out / "palette.png")
    (out / "palette.json").write_text(json.dumps(["#%02x%02x%02x" % tuple(c) for c in pal.tolist()]), encoding="utf-8")
    for i, p in srcs.items():
        role = role_of[i]
        nat, big = pixelize(Image.open(p), pal_img, pal, tuple(px[role]["native"]), cutout=px[role].get("cutout", role == "portrait"))
        nat.save(out / f"{i}_native.png")
        big.save(out / f"{i}.png")
        print(i, chosen[i], flush=True)
    print("FINAL_DONE", flush=True)


def main() -> None:
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    raw, out = Path(sys.argv[2]), Path(sys.argv[3])
    if sys.argv[4:] == ["--final"]:
        final(spec, raw, out)
        return
    only = set(sys.argv[4:])
    px = spec["pixel"]
    jobs = [j for j in spec["candidates"] + spec.get("edits", []) if (raw / j["id"]).is_dir() and (not only or j["id"] in only)]
    files = {j["id"]: sorted((raw / j["id"]).glob("s*.png")) for j in jobs}
    allims = [Image.open(f) for fs in files.values() for f in fs]
    pal_img = build_palette(allims, px["palette_colors"])
    pal = pal_array(pal_img, px["palette_colors"])
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.repeat(np.repeat(pal[None].astype(np.uint8), 24, 0), 24, 1), "RGB").save(out / "palette.png")
    role_of = {j["id"]: j.get("role") for j in spec["candidates"]}
    for j in jobs:
        role = j.get("role") or role_of.get(j.get("from"), "portrait")
        native = tuple(px[role]["native"])
        d = out / j["id"]
        d.mkdir(exist_ok=True)
        done = []
        for f in files[j["id"]]:
            nat, big = pixelize(Image.open(f), pal_img, pal, native, cutout=px[role].get("cutout", role == "portrait"))
            nat.save(d / f"{f.stem}_native.png")
            big.save(d / f"{f.stem}.png")
            done.append(d / f"{f.stem}.png")
        sheet(done, [f"{j['id']} {p.stem}" for p in done], out / f"sheet_{j['id']}.png")
        print(j["id"], len(done), native, flush=True)
    print("PIXEL_DONE", flush=True)


if __name__ == "__main__":
    main()
