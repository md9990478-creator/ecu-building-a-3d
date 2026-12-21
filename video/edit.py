"""Assemble the rendered frames into the final film: letterbox, captions, end card, MP4.

    blender -b --factory-startup --python video/edit.py -- final|preview
"""
import glob
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
mode = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "preview"
FULL = mode in ("final", "web")                 # web = same film, smaller file for the site
FRAMES = os.path.join(HERE, "frames" if FULL else "frames_preview")
FPS = 30 if FULL else 10
W, H = (1920, 1080) if FULL else (640, 360)
K = H / 1080                                    # scale for font sizes / margins

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.fps = FPS
# frames are already tone-mapped by the 3D render: no second view transform here
S.view_settings.view_transform = "Standard"
S.view_settings.look = "None"
S.sequencer_colorspace_settings.name = "sRGB"
S.render.resolution_x, S.render.resolution_y = W, H
S.render.resolution_percentage = 100
se = S.sequence_editor_create()
STRIPS = getattr(se, "strips", None) or se.sequences

files = sorted(os.path.basename(f) for f in glob.glob(os.path.join(FRAMES, "f_*.png")))
assert files, f"no frames in {FRAMES}"
END = len(files)
S.frame_start, S.frame_end = 1, END
film = STRIPS.new_image("film", os.path.join(FRAMES, files[0]), channel=1, frame_start=1, fit_method="FIT")
for f in files[1:]:
    film.elements.append(f)


def fr(t):
    return max(1, int(round(t * FPS)) + 1)


def font(name):
    p = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", name)
    return bpy.data.fonts.load(p) if os.path.exists(p) else None


F_BOLD = font("segoeuib.ttf") or font("arialbd.ttf")
F_REG = font("segoeui.ttf") or font("arial.ttf")
F_LABEL = font("bahnschrift.ttf") or F_BOLD
GOLD = (0.96, 0.80, 0.42, 1)
WHITE = (1, 1, 1, 1)


def fade(strip, t0, t1, d=0.45, alpha=1.0):
    for f, a in ((fr(t0), 0.0), (fr(t0 + d), alpha), (fr(t1 - d), alpha), (fr(t1), 0.0)):
        strip.blend_alpha = a
        strip.keyframe_insert("blend_alpha", frame=f)


def text(name, s, t0, t1, ch, size, x, y, color=WHITE, f=None, anchor_x="LEFT", anchor_y="BOTTOM", box=False, shadow=True):
    st = STRIPS.new_effect(name, type="TEXT", channel=ch, frame_start=fr(t0), frame_end=fr(t1))
    st.text = s
    st.font_size = int(size * K)
    st.color = color
    st.location = (x, y)
    st.anchor_x, st.anchor_y = anchor_x, anchor_y
    st.use_shadow = shadow
    if shadow:
        st.shadow_color = (0, 0, 0, 0.75)
    if box:
        st.use_box = True
        st.box_color = (0.06, 0.06, 0.07, 0.72)
        st.box_margin = 0.012
    if f:
        st.font = f
    st.blend_type = "ALPHA_OVER"
    fade(st, t0, t1)
    return st


def image(name, path, t0, t1, ch, scale, ox, oy):
    st = STRIPS.new_image(name, path, channel=ch, frame_start=fr(t0), fit_method="ORIGINAL")
    st.frame_final_duration = fr(t1) - fr(t0)
    st.blend_type = "ALPHA_OVER"
    st.transform.scale_x = st.transform.scale_y = scale * K
    st.transform.offset_x = ox * W
    st.transform.offset_y = oy * H
    fade(st, t0, t1, 0.6)
    return st


def color(name, rgba, t0, t1, ch, scale_y=1.0, offset_y=0.0):
    st = STRIPS.new_effect(name, type="COLOR", channel=ch, frame_start=fr(t0), frame_end=fr(t1))
    st.color = rgba[:3]
    st.blend_type = "ALPHA_OVER"
    st.blend_alpha = rgba[3]
    st.transform.scale_y = scale_y
    st.transform.offset_y = offset_y
    return st


# full frame (no letterbox): captions sit on a soft dark gradient at the bottom
bar = 0


# captions: a gold chapter label and a white line, lower left above the bar
CAP = [
    (3.9, 5.0, "01   THE SOURCE", "A photo of the wall plaque, perspective-corrected"),
    (5.2, 11.2, "02   THE DATA", "Digitized into GIS layers  ·  37 polygons  ·  39 lines  ·  69 points"),
    (11.6, 18.6, "03   THE WALLS", "Generated from the polygons  ·  35 door openings  ·  34 windows"),
    (18.9, 26.6, "04   THE ROOMS", "Every space fitted out by rules  ·  546 seats"),
    (27.8, 40.9, "05   WALK IT", "A student walks the real corridor network into Lecture Hall A1"),
    (41.7, 45.9, "06   THE WAY OUT", "Room A104  →  Stairwell (W): 23.4 m, the longest walk on the floor"),
    (46.1, 50.3, "07   WHAT IF?", "Stairwell (W) blocked: 35.1 m (+11.7 m)  ·  everyone re-routed (shown at 3.2× speed)"),
    (50.9, 54.4, "08   STEP-FREE", "Without stairs, the average walk to safety more than doubles: 9.8 m → 22.1 m"),
]
ybase = (bar + 34 * K) / H
for i, (t0, t1, label, line) in enumerate(CAP):
    text(f"cap_label_{i}", label, t0, t1, 4, 26, 0.045, ybase + 0.062, GOLD, F_LABEL)
    text(f"cap_line_{i}", line, t0, t1, 5, 40, 0.045, ybase, WHITE, F_BOLD, box=True)

# opening line under the 3D title
text("open_sub", "From a photo of a wall plaque to a walkable 3D building", 1.2, 3.5, 7, 38, 0.5, 0.2, GOLD, F_REG, "CENTER", "CENTER")

# end card
t0 = 55.0
color("end_dim", (0.03, 0.03, 0.04, 0.55), t0, 60, 3)
fade(STRIPS["end_dim"], t0, 60.0, 0.8, 0.55)
image("emblem", os.path.join(HERE, "assets", "emblem.png"), t0 + 0.2, 60, 8, 0.32, -0.3, 0.12)
text("end_title", "ECU Building A  ·  1st Floor", t0 + 0.3, 60, 9, 70, 0.5, 0.60, WHITE, F_BOLD, "CENTER", "CENTER")
text("end_sub", "A walkable 3D building, generated from indoor vector data", t0 + 0.6, 60, 10, 34, 0.5, 0.52, GOLD, F_REG, "CENTER", "CENTER")
text("end_try", "Try it on your phone", t0 + 1.0, 60, 11, 30, 0.38, 0.36, WHITE, F_BOLD, "RIGHT", "CENTER")
text("end_link", "md9990478-creator.github.io/ecu-building-a-3d", t0 + 1.0, 60, 12, 26, 0.38, 0.31, (0.85, 0.85, 0.85, 1), F_REG, "RIGHT", "CENTER")
image("qr", os.path.join(HERE, "assets", "qr.png"), t0 + 1.0, 60, 13, 0.42, 0.09, -0.17)
text("end_credit", "Mohamed Soliman Dawood  ·  Data Science, ECU  ·  student project", t0 + 1.4, 60, 14, 24, 0.5, (bar + 22 * K) / H,
     (0.8, 0.8, 0.8, 1), F_REG, "CENTER", "BOTTOM")

# fade in from black, fade out to black
fin = color("fade_in", (0, 0, 0, 1), 0, 1.2, 20)
for f, a in ((fr(0), 1.0), (fr(1.1), 0.0)):
    fin.blend_alpha = a; fin.keyframe_insert("blend_alpha", frame=f)
fout = color("fade_out", (0, 0, 0, 1), 59.0, 60.0, 20)
for f, a in ((fr(59.0), 0.0), (fr(59.95), 1.0)):
    fout.blend_alpha = a; fout.keyframe_insert("blend_alpha", frame=f)

# output: H.264 MP4
S.render.image_settings.file_format = "FFMPEG"
S.render.ffmpeg.format = "MPEG4"
S.render.ffmpeg.codec = "H264"
S.render.ffmpeg.constant_rate_factor = {"final": "HIGH", "web": "MEDIUM"}.get(mode, "MEDIUM")
S.render.ffmpeg.ffmpeg_preset = "BEST" if mode == "web" else "GOOD"
S.render.ffmpeg.gopsize = FPS
S.render.use_sequencer = True
os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
S.render.filepath = os.path.join(HERE, "out", {"final": "ECU_BuildingA_film.mp4", "web": "ECU_BuildingA_film_web.mp4"}.get(
    mode, "ECU_BuildingA_film_preview.mp4"))
bpy.ops.render.render(animation=True)
print("WROTE", S.render.filepath)
