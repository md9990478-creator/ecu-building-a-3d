"""Render a few stills of film.blend for checking: blender -b video/film.blend --python video/stills.py -- 2 8 16 ..."""
import os
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["2", "8", "16", "22", "27", "33", "38", "44", "48", "52", "58"]
S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y = 960, 540
S.eevee.taa_render_samples = 12
outdir = os.path.join(os.path.dirname(bpy.data.filepath), "stills")
os.makedirs(outdir, exist_ok=True)
for a in args:
    f = int(round(float(a) * S.render.fps)) + 1
    S.frame_set(f)
    S.render.filepath = os.path.join(outdir, f"s{float(a):05.1f}.png")
    bpy.ops.render.render(write_still=True)
    print("STILL", a)
