"""Assemble docs/frames/*.png into docs/demo.gif (used by the README).

Usage: python pipeline/tools/make_gif.py docs/frames docs/demo.gif
"""
import sys
from pathlib import Path

from PIL import Image

frames_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
files = sorted(frames_dir.glob("f*.png"))
width = 640
frames = []
for f in files:
    im = Image.open(f).convert("RGB")
    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    frames.append(im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
durations = [140] * len(frames)
frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
print(f"{out}: {len(frames)} frames, {out.stat().st_size / 1e6:.1f} MB")
