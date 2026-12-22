"""Assemble the 30-second film: captions, QR code and name on the end card, MP4.

    blender -b --factory-startup --python video/edit30.py
"""
import glob
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(HERE, "frames30")
FPS = 30
W, H = 1920, 1080
K = 1.0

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
assert len(files) == 900, f"expected 900 frames in {FRAMES}, found {len(files)}"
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


# captions: a gold chapter label and a white line, lower left (times follow the shot frame ranges)
CAP = [
    (0.4, 3.9, "THE MAP", "One wall plaque  ·  37 polygons  ·  39 lines  ·  69 points"),
    (4.6, 8.9, "THE BUILD", "Every wall generated from the data"),
    (9.2, 13.9, "THE FLOOR", "546 seats  ·  35 door openings  ·  34 windows"),
    (14.2, 18.9, "WALK IT", "Explore it as a student, in your browser"),
    (19.2, 22.9, "LECTURE HALL A1", "126 seats"),
    (23.2, 26.9, "THE WAY OUT", "Room A104  →  Stairwell (W): 23.4 m"),
]
for i, (t0, t1, label, line) in enumerate(CAP):
    text(f"cap_label_{i}", label, t0, t1, 4, 28, 0.045, 0.138, GOLD, F_LABEL)
    text(f"cap_line_{i}", line, t0, t1, 5, 42, 0.045, 0.045, WHITE, F_BOLD, box=True)

# end card: the 3D title is already in the frames; add the QR (top right) and the name (bottom)
qr = os.path.join(HERE, "assets", "qr.png")
size = bpy.data.images.load(qr).size[0]
image("qr", qr, 27.8, 31.0, 8, 260 / size, 0.32, 0.33)
text("end_credit", "Mohamed Soliman Dawood  ·  Data Science, ECU  ·  student project", 27.9, 31.0, 9, 28,
     0.5, 0.068, WHITE, F_BOLD, "CENTER", "CENTER")
text("end_link", "md9990478-creator.github.io/ecu-building-a-3d", 27.9, 31.0, 10, 26,
     0.5, 0.030, GOLD, F_REG, "CENTER", "CENTER")

# output: H.264 MP4
S.render.image_settings.file_format = "FFMPEG"
S.render.ffmpeg.format = "MPEG4"
S.render.ffmpeg.codec = "H264"
WEB = "web" in sys.argv          # -- web: smaller file for the site
S.render.ffmpeg.constant_rate_factor = "MEDIUM" if WEB else "HIGH"
S.render.ffmpeg.ffmpeg_preset = "BEST" if WEB else "GOOD"
S.render.ffmpeg.gopsize = FPS
S.render.use_sequencer = True
os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
S.render.filepath = os.path.join(HERE, "out", "ECU_BuildingA_30s_web.mp4" if WEB else "ECU_BuildingA_30s.mp4")
bpy.ops.render.render(animation=True)
print("WROTE", S.render.filepath)
