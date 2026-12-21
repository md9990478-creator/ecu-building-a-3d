"""Render film.blend to PNG frames, resumably (existing frames are skipped).

    blender -b video/film.blend --python video/render.py -- final|preview
final:   1920x1080, every frame, 12 samples   -> video/frames/   (~9 s/frame on an Intel UHD iGPU)
preview: 640x360,   every 3rd frame, 8 samples -> video/frames_preview/
"""
import os
import sys

import bpy

mode = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "preview"
S = bpy.context.scene
here = os.path.dirname(bpy.data.filepath)
if mode == "final":
    S.render.resolution_x, S.render.resolution_y = 1920, 1080
    S.frame_step = 1
    S.eevee.taa_render_samples = 12
    S.render.use_motion_blur = False       # roughly halves the time on an integrated GPU
    S.eevee.shadow_ray_count = 1
    S.eevee.shadow_step_count = 4
    out = os.path.join(here, "frames", "f_")
else:
    S.render.resolution_x, S.render.resolution_y = 640, 360
    S.frame_step = 3
    S.eevee.taa_render_samples = 8
    out = os.path.join(here, "frames_preview", "f_")
S.render.resolution_percentage = 100
S.render.image_settings.file_format = "PNG"
S.render.image_settings.color_mode = "RGB"
S.render.filepath = out
S.render.use_overwrite = False        # resume: skip frames that already exist
S.render.use_placeholder = True
bpy.ops.render.render(animation=True)
print("DONE", mode)
