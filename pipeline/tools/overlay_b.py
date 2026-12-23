"""Draw the digitized Building B data on the rectified plaque photo, to check it by eye.

Run:  python pipeline/tools/overlay_b.py [out.png] [x0 y0 x1 y1 scale]
Default output: docs/campus/overlay_b.png (whole plaque, 2x).
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

import building_b_data as B          # noqa: E402
import config as C                   # noqa: E402
from geometry import plan_b          # noqa: E402

COLORS = {"Room": (70, 160, 255), "Hall": (255, 140, 60), "Facility": (255, 90, 180), "Service": (255, 235, 80),
          "Stair": (255, 60, 60)}


def main(out=None, region=None, scale=2.0):
    img = Image.open(ROOT / "source" / "building_b_plaque_rectified.jpg").convert("RGB")
    x0, y0, x1, y1 = region or (0, 0, *img.size)
    img = img.crop((x0, y0, x1, y1)).resize((int((x1 - x0) * scale), int((y1 - y0) * scale)), Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(img, "RGBA")
    font = ImageFont.truetype("arial.ttf", max(10, int(7 * scale)))
    at = lambda p: ((p[0] - x0) * scale, (p[1] - y0) * scale)
    line = lambda pts, c, w: d.line([at(p) for p in pts], fill=c, width=w)

    for name, (cat, verts) in B.UNITS.items():
        d.polygon([at(p) for p in verts], fill=(*COLORS[cat], 28))
        line([*verts, verts[0]], COLORS[cat], 2)
    line([*B.BUILDING_OUTLINE, B.BUILDING_OUTLINE[0]], (0, 255, 120), 2)
    for a, b in B.OPEN_EDGES:
        line([a, b], (255, 255, 255), 2)
    for a, b in B.STUB_WALLS:
        line([a, b], (255, 0, 255), 2)
    for _, a, b in B.WINDOWS:
        line([a, b], (0, 255, 255), max(3, int(1.5 * scale)))
    for flights in B.STAIR_FLIGHTS.values():
        for direction, a, b, w in flights:
            L = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
            nx, ny = -(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2
            line([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny),
                  (a[0] + nx, a[1] + ny)], (255, 120, 0) if direction == "up" else (160, 0, 255), 2)
    for _, (_, pts) in plan_b().centerlines_px.items():
        line(pts, (0, 80, 255), 2)
    for name, (kind, (x, y), target) in B.DOORS.items():
        half = B.DOOR_WIDTH_M.get(name, C.DOOR_WIDTH["stair" if kind != "Door" else "default"]) / B.METERS_PER_PIXEL / 2
        c = (255, 40, 40) if kind == "Door" else (0, 200, 60)
        X, Y = at((x, y))
        d.ellipse([X - half * scale, Y - half * scale, X + half * scale, Y + half * scale], outline=c, width=2)
        d.text((X + 3, Y + 3), name, fill=c, font=font, stroke_width=1, stroke_fill=(255, 255, 255))
    out = Path(out) if out else ROOT / "docs" / "campus" / "overlay_b.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(out, img.size)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0] if a else None, tuple(map(int, a[1:5])) if len(a) > 4 else None, float(a[5]) if len(a) > 5 else 2.0)
