"""포교 방지 게임용 도트화 = scripts/art/pixelize.py 를 그대로 쓰되 (교단 만들기 스크립트는 고치지 않는다)
  ① 원 해상도를 시안 A(320×180) 또는 B(480×270)로 바꾸고
  ② 원본을 먼저 '원 해상도 × k'(k = 들어가는 가장 큰 정수)로 고르게 줄여 (생성 크기가 배수가 아니어도 오른쪽·아래가 잘리지 않게) 넘긴다.

    python prevention/art/pixelize_pv.py A|B SPEC.json RAW_DIR OUT_DIR [ids...]
    python prevention/art/pixelize_pv.py B SPEC.json RAW_DIR OUT_DIR --final      # spec["picked"] 만 최종본
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_spec import PIXEL  # noqa: E402

spec_ = importlib.util.spec_from_file_location("pixelize", HERE.parents[1] / "scripts" / "art" / "pixelize.py")
P = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(P)
_orig = P.pixelize


def pixelize(im, pal_img, pal, native, cutout=False):
    im = im.convert("RGB")
    k = max(1, min(im.width // native[0], im.height // native[1]))
    w, h = native[0] * k, native[1] * k
    if im.size != (w, h):
        # 비율이 다르면 가운데를 맞춰 자른 뒤 줄인다
        r = min(im.width / w, im.height / h)
        cw, ch = round(w * r), round(h * r)
        x, y = (im.width - cw) // 2, (im.height - ch) // 2
        im = im.crop((x, y, x + cw, y + ch)).resize((w, h), Image.LANCZOS)
    return _orig(im, pal_img, pal, native, cutout)


P.pixelize = pixelize


def main() -> None:
    mode, spec_path, *rest = sys.argv[1:]
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    spec["pixel"] = PIXEL[mode]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    sys.argv = ["pixelize.py", f.name, *rest]
    P.main()


if __name__ == "__main__":
    main()
