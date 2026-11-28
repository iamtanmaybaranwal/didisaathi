"""Draws the demo product photos (reference bag, a good bag, a bag with a loose handle).
Replace them with real photos from the field visit before the final demo."""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .config import ASSETS_DIR

DEMO = ASSETS_DIR / "demo"


def _bag(loose: bool, seed: int, tint=(236, 224, 200)) -> Image.Image:
    rnd = random.Random(seed)
    W, H = 640, 640
    img = Image.new("RGB", (W, H), (250, 244, 247))
    d = ImageDraw.Draw(img)
    # table shadow
    d.ellipse([110, 560, 530, 610], fill=(232, 220, 228))
    x0, y0, x1, y1 = 150, 230, 490, 570
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=tint, outline=(170, 150, 120), width=3)
    # weave texture
    for _ in range(1400):
        x, y = rnd.randint(x0 + 4, x1 - 4), rnd.randint(y0 + 4, y1 - 4)
        c = tuple(max(0, v - rnd.randint(4, 14)) for v in tint)
        d.point((x, y), fill=c)
    # stitching
    for x in range(x0 + 12, x1 - 12, 14):
        d.line([x, y0 + 14, x + 7, y0 + 14], fill=(140, 110, 80), width=2)
    for y in range(y0 + 24, y1 - 12, 14):
        d.line([x0 + 12, y, x0 + 12, y + 7], fill=(140, 110, 80), width=2)
        d.line([x1 - 12, y, x1 - 12, y + 7], fill=(140, 110, 80), width=2)
    # print on bag
    d.ellipse([270, 340, 370, 440], outline=(219, 39, 119), width=5)
    d.ellipse([300, 370, 340, 410], fill=(219, 39, 119))
    # handles
    strap = (190, 165, 130)
    d.arc([200, 90, 300, 330], start=180, end=360, fill=strap, width=16)
    d.rectangle([192, 222, 214, 250], fill=strap)
    d.rectangle([286, 222, 308, 250], fill=strap)
    if loose:
        # right handle: one end torn away and hanging, loose threads
        d.arc([340, 120, 470, 330], start=200, end=330, fill=strap, width=16)
        d.rectangle([424, 222, 446, 250], fill=strap)
        d.line([352, 170, 330, 300], fill=strap, width=16)
        for i in range(6):
            d.line([330 + i * 2, 300, 322 + i * 5, 330 + rnd.randint(0, 18)], fill=(120, 90, 60), width=2)
        d.ellipse([336, 230, 362, 256], outline=(200, 40, 40), width=3)
    else:
        d.arc([340, 90, 440, 330], start=180, end=360, fill=strap, width=16)
        d.rectangle([332, 222, 354, 250], fill=strap)
        d.rectangle([426, 222, 448, 250], fill=strap)
    return img.filter(ImageFilter.SMOOTH)


def ensure() -> dict[str, Path]:
    DEMO.mkdir(parents=True, exist_ok=True)
    files = {
        "bag_reference.png": lambda: _bag(False, 1),
        "bag_good.png": lambda: _bag(False, 7, (232, 220, 196)),
        "bag_loose_handle.png": lambda: _bag(True, 11, (234, 222, 198)),
    }
    out = {}
    for name, make in files.items():
        p = DEMO / name
        if not p.exists():
            make().save(p, optimize=True)
        out[name] = p
    return out


if __name__ == "__main__":
    print(ensure())
