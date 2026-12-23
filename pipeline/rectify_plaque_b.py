"""Perspective-correct the photo of the Building B wall plaque.

Run:  python pipeline/rectify_plaque_b.py

Reads   source/building_b_plaque_photo.jpg (read-only)
Writes  source/building_b_plaque_rectified.jpg   the image building_b_data.py is digitized on
        web/public/plan_b.jpg                    a smaller web copy
"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PHOTO = ROOT / "source" / "building_b_plaque_photo.jpg"
RECTIFIED = ROOT / "source" / "building_b_plaque_rectified.jpg"
WEB_COPY = ROOT / "web" / "public" / "plan_b.jpg"

# Corners of the plaque's printed face in the 2000 x 1500 photo (inner side of the dark border line):
# top-left, top-right, bottom-right, bottom-left.
CORNERS_PX = [(73.5, 294.5), (1763.5, 310.5), (1750.0, 1406.0), (117.0, 1414.0)]

# Both wall plaques are the same product, so B gets Building A's aspect ratio (1200 x 810),
# at 1.5x the resolution because the photo has the detail.
RECTIFIED_SIZE = (1800, 1215)
WEB_SIZE = (1200, 810)


def perspective_coeffs(dst, src):
    """The 8 coefficients PIL wants: they map OUTPUT pixels (dst) back to INPUT pixels (src)."""
    rows, rhs = [], []
    for (x, y), (u, v) in zip(dst, src):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs += [u, v]
    return np.linalg.solve(np.array(rows, float), np.array(rhs, float)).tolist()


def rectify(corners=CORNERS_PX, size=RECTIFIED_SIZE):
    w, h = size
    coeffs = perspective_coeffs([(0, 0), (w, 0), (w, h), (0, h)], corners)
    with Image.open(PHOTO) as photo:
        return photo.convert("RGB").transform(size, Image.Transform.PERSPECTIVE, coeffs,
                                              resample=Image.Resampling.BICUBIC)


def main():
    img = rectify()
    img.save(RECTIFIED, quality=93)
    img.resize(WEB_SIZE, Image.Resampling.LANCZOS).save(WEB_COPY, quality=82, optimize=True)
    print(f"{RECTIFIED.name} {img.size} · {WEB_COPY.name} {WEB_SIZE}")


if __name__ == "__main__":
    main()
