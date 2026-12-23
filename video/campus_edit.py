"""Finish the campus film: captions, end card, soundtrack, H.264/AAC.

    python video/campus_edit.py            -> video/out/ECU_Campus_film.mp4 (high quality)
    python video/campus_edit.py web        -> web/public/film/ecu-campus-film.mp4 (< 30 MB) and ecu-campus-poster.jpg
    python video/campus_edit.py cards      -> only draws the caption cards (video/cards_campus/)
    ... still 12.0,30.5 out_%.png          -> finished frames of the edit, to check it (no video)

Run it with the project's Python (needs Pillow). It draws the cards, makes the soundtrack if it is missing,
then starts Blender's video sequencer with this same file to encode. Set BLENDER to use another blender.exe.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import campus_story as ST  # noqa: E402

try:
    import bpy
except ImportError:
    bpy = None
FRAMES, CARDS, OUT = (os.path.join(HERE, d) for d in ("frames_campus", "cards_campus", "out"))
FRAMES = os.environ.get("CAMPUS_FRAMES", FRAMES)          # only for tests
WAV = os.path.join(OUT, "campus_audio.wav")
W, H, FPS, END, T = 1920, 1080, ST.FPS, ST.END, ST.T
LINK = "md9990478-creator.github.io/ecu-building-a-3d"
AUTHOR = "Mohamed Soliman Dawood"
END_IN = T["end"] + 0.2                     # the end card appears with the last big hit
POSTER_T = T["hero"] + 5.6

# =============================================================================================
# part 1 (project Python): draw the cards
# =============================================================================================
def draw_cards():
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
    os.makedirs(CARDS, exist_ok=True)
    fonts = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")

    def font(name, size):
        return ImageFont.truetype(os.path.join(fonts, name), size)

    BOLD, SEMI, REG, LAB = "segoeuib.ttf", "seguisb.ttf", "segoeui.ttf", "bahnschrift.ttf"
    GOLD, WHITE, SOFT = (244, 204, 110, 255), (255, 255, 255, 255), (222, 224, 236, 255)

    def width(d, s, f, track=0):
        return d.textlength(s, font=f) + track * max(0, len(s) - 1)

    def text(d, xy, s, f, fill, track=0):
        x, y = xy
        if not track:
            d.text((x, y), s, font=f, fill=fill, anchor="ls")
            return
        for ch in s:
            d.text((x, y), ch, font=f, fill=fill, anchor="ls")
            x += d.textlength(ch, font=f) + track

    def fit(d, s, name, size, room):
        while width(d, s, font(name, size)) > room:
            size -= 1
        return font(name, size)

    def shadowed(layer, blur=14, strength=0.85):
        """the text with a soft dark glow behind it"""
        a = layer.getchannel("A").filter(ImageFilter.GaussianBlur(blur))
        a = a.point(lambda v: min(255, int(v * 2.2 * strength)))
        sh = Image.new("RGBA", layer.size, (6, 8, 16, 0))
        sh.putalpha(a)
        return Image.alpha_composite(sh, layer)

    def save(im, name):
        im.save(os.path.join(CARDS, name + ".png"))
        return name

    # the dark foot under the captions
    g = Image.new("L", (1, H))
    for y in range(H):
        u = max(0.0, (y - 760) / (H - 760))
        g.putpixel((0, y), int(205 * u ** 1.35))
    foot = Image.new("RGBA", (W, H), (8, 9, 18, 0))
    foot.putalpha(g.resize((W, H)))
    save(foot, "foot")

    def caption(name, label, line):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((96, 908, 101, 1010), fill=GOLD)
        text(d, (128, 938), label, font(LAB, 34), GOLD, 5)
        assert width(d, line, font(BOLD, 54)) < W - 128 - 96, line
        text(d, (126, 1003), line, font(BOLD, 54), WHITE)
        save(shadowed(im), name)

    for i, (_, _, label, line) in enumerate(ST.CAPTIONS):
        if line:
            caption(f"cap_{i:02d}", label, line)
        else:                                          # the counters run up while the layers are drawn
            for k in range(25):
                u = 1 - (1 - k / 24) ** 3
                v = [round(n * u) for n in (ST.N_POLY, ST.N_LINE, ST.N_POINT)]
                caption(f"cap_{i:02d}_{k:02d}", label, f"{v[0]} polygons  ·  {v[1]} lines  ·  {v[2]} points")

    # the end card: the sky of the last shot is its background --------------------------------------
    g = Image.new("L", (1, H))
    for y in range(H):
        u = max(0.0, 1 - y / 620) ** 0.8 * 0.45
        v = max(0.0, (y - 800) / (H - 800)) ** 0.8 * 0.94
        g.putpixel((0, y), int(255 * max(u, v)))
    shade = Image.new("RGBA", (W, H), (7, 8, 20, 0))
    shade.putalpha(g.resize((W, H)))
    save(shade, "end_shade")

    X = 120
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font(BOLD, 122)
    s = "ECU CAMPUS 3D"
    m = Image.new("L", (W, H), 0)
    text(ImageDraw.Draw(m), (X - 6, 214), s, f, 255, 3)
    grad = Image.new("RGBA", (1, H))
    for y in range(H):
        u = min(1, max(0, (y - 122) / 96))
        grad.putpixel((0, y), tuple(int(a + (b - a) * u) for a, b in zip((255, 236, 178), (214, 158, 62))) + (255,))
    im.paste(grad.resize((W, H)), (0, 0), m)
    save(shadowed(im, 18, 0.6), "end_title")
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    text(d, (X, 284), "Buildings A and B, 1st floor: from two wall plaques to a walkable 3D map", font(SEMI, 36), WHITE)
    d.rectangle((X, 318, X + 84, 322), fill=GOLD)
    text(d, (X, 384), AUTHOR, font(BOLD, 52), WHITE)
    text(d, (X, 428), "3D project  ·  Data Science, ECU", font(REG, 30), SOFT)
    save(shadowed(im, 16, 0.6), "end_name")

    # QR on a white tile with the link below
    qr = Image.open(os.path.join(HERE, "assets", "qr.png")).convert("L")
    check_qr(qr)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    size, x0, y0 = 300, W - 120 - 300, 96
    d.rounded_rectangle((x0, y0, x0 + size, y0 + size), 18, fill=(255, 255, 255, 255))
    bb = ImageChops.invert(qr).getbbox()
    k = (size - 2 * 26) // round((bb[2] - bb[0]) / module(qr))                       # whole pixels per module: sharp edges
    n = round((bb[2] - bb[0]) / module(qr))
    code = qr.crop(bb).resize((n, n), Image.NEAREST if module(qr) == 1 else Image.BOX).point(lambda v: 255 if v > 127 else 0).resize((n * k, n * k), Image.NEAREST)
    im.paste(code.convert("RGBA"), (x0 + (size - n * k) // 2, y0 + (size - n * k) // 2))
    f = fit(d, "Scan to walk through it", SEMI, 28, size)
    d.text((x0 + size / 2, y0 + size + 40), "Scan to walk through it", font=f, fill=WHITE, anchor="ms")
    save(im, "end_qr")

    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lines = [("Floor plans: Faculty of Humanities Surveying Project wall plaques, by the Alpha Geo Team (Building A) and the Mapping Legends Team (Building B)", SEMI, 27, SOFT, 960),
             ("The links between the buildings, the scale, the heights and the interiors are estimated, so all distances are estimates.", REG, 27, SOFT, 1000),
             (LINK, SEMI, 27, GOLD, 1042)]
    for s, fn, size_, c, y in lines:
        f = fit(d, s, fn, size_, W - 2 * X)
        d.text((X, y), s, font=f, fill=c, anchor="ls")
    save(shadowed(im, 10, 0.7), "end_credits")
    print("cards in", CARDS)


def module(qr):
    """pixels per QR module: the finder pattern is 7 modules wide"""
    from PIL import ImageChops
    bb = ImageChops.invert(qr).getbbox()
    x = bb[0]
    while qr.getpixel((x, bb[1])) < 128:
        x += 1
    return (x - bb[0]) / 7


def check_qr(im):
    """the picture must hold exactly the live address: compare it with a freshly made code"""
    import qrcode
    from PIL import ImageChops
    url = f"https://{LINK}/"
    px = module(im)
    bb = ImageChops.invert(im).getbbox()
    n = round((bb[2] - bb[0]) / px)
    got = [[im.getpixel((int(bb[0] + (x + 0.5) * px), int(bb[1] + (y + 0.5) * px))) < 128 for x in range(n)] for y in range(n)]
    for u in (url, url.rstrip("/")):
        for ec in (qrcode.constants.ERROR_CORRECT_L, qrcode.constants.ERROR_CORRECT_M, qrcode.constants.ERROR_CORRECT_Q, qrcode.constants.ERROR_CORRECT_H):
            for mask in range(8):
                q = qrcode.QRCode(error_correction=ec, border=0, mask_pattern=mask)
                q.add_data(u)
                q.make(fit=True)
                if q.get_matrix() == got:
                    print("QR verified:", u)
                    return
    raise SystemExit("video/assets/qr.png does not encode " + url)


# =============================================================================================
# part 2 (Blender): put it together
# =============================================================================================
def assemble(mode, args):
    import glob
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = bpy.context.scene
    S.render.fps = FPS
    S.view_settings.view_transform = "Standard"                 # the frames are already tone-mapped
    S.view_settings.look = "None"
    S.sequencer_colorspace_settings.name = "sRGB"
    S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = W, H, 100
    S.frame_start, S.frame_end = 1, END
    se = S.sequence_editor_create()
    STRIPS = getattr(se, "strips", None) or se.sequences

    def fr(t):
        return max(1, int(round(t * FPS)) + 1)

    files = {int(os.path.basename(f)[2:6]): os.path.basename(f) for f in glob.glob(os.path.join(FRAMES, "f_*.jpg"))}
    missing = [f for f in range(1, END + 1) if f not in files]
    if mode == "still":                                         # only the wanted frames have to exist
        for t in args[0].split(","):
            f = min(END, fr(float(t)))
            src = files.get(f) or files[min(files, key=lambda q: abs(q - f))]
            STRIPS.new_image(f"film_{f}", os.path.join(FRAMES, src), channel=1, frame_start=f, fit_method="FIT")
    else:
        if missing:
            raise SystemExit(f"{len(missing)} of {END} frames are missing in {FRAMES}, first: {missing[:8]}. Render them first.")
        film = STRIPS.new_image("film", os.path.join(FRAMES, files[1]), channel=1, frame_start=1, fit_method="FIT")
        for f in range(2, END + 1):
            film.elements.append(files[f])
        snd = STRIPS.new_sound("music", WAV, channel=2, frame_start=1)
        snd.volume = 1.0

    def card(name, t0, t1, ch, d0=0.4, d1=0.35, slide=0.0):
        f0, f1 = fr(t0), min(END + 1, fr(t1))
        st = STRIPS.new_image(name, os.path.join(CARDS, name + ".png"), channel=ch, frame_start=f0, fit_method="ORIGINAL")
        st.frame_final_duration = f1 - f0
        st.blend_type = "ALPHA_OVER"
        keys = [(f0, 0.0 if d0 else 1.0), (f0 + round(d0 * FPS), 1.0)]
        if d1:
            keys += [(f1 - round(d1 * FPS) - 1, 1.0), (f1 - 1, 0.0)]
        for f, a in keys:
            st.blend_alpha = a
            st.keyframe_insert("blend_alpha", frame=f)
        if slide:                                               # the card glides in
            for f, x in ((f0, -slide), (f0 + round((d0 + 0.25) * FPS), 0.0)):
                st.transform.offset_x = x
                st.transform.keyframe_insert("offset_x", frame=f)
        return st

    for i, (t0, t1, _, line) in enumerate(ST.CAPTIONS):
        card_foot = STRIPS.new_image(f"foot_{i}", os.path.join(CARDS, "foot.png"), channel=3 + i % 2, frame_start=fr(t0), fit_method="ORIGINAL")
        card_foot.frame_final_duration = fr(t1) - fr(t0)
        card_foot.blend_type = "ALPHA_OVER"
        for f, a in ((fr(t0), 0.0), (fr(t0) + 10, 0.85), (fr(t1) - 9, 0.85), (fr(t1) - 1, 0.0)):
            card_foot.blend_alpha = a
            card_foot.keyframe_insert("blend_alpha", frame=f)
        if line:
            card(f"cap_{i:02d}", t0, t1, 5 + i % 2, slide=46)
        else:
            step = 3.6 / 24                                      # the last layer is drawn 3.6 s after the first
            for k in range(25):
                card(f"cap_{i:02d}_{k:02d}", t0 + k * step, t1 if k == 24 else t0 + (k + 1) * step, 5, 0.3 if k == 0 else 0, 0.35 if k == 24 else 0)
    card("end_shade", END_IN - 0.4, ST.END_T + 1, 3, 0.8, 0)
    card("end_title", END_IN, ST.END_T + 1, 7, 0.6, 0, slide=60)
    card("end_name", END_IN + 0.45, ST.END_T + 1, 8, 0.6, 0, slide=60)
    card("end_qr", END_IN + 0.7, ST.END_T + 1, 9, 0.6, 0)
    card("end_credits", END_IN + 0.95, ST.END_T + 1, 10, 0.6, 0)
    # out of black at the start, to black at the very end
    for nm, keys in (("in", ((1, 1.0), (12, 0.0))), ("out", ((END - 16, 0.0), (END, 1.0)))):
        st = STRIPS.new_effect(name="black_" + nm, type="COLOR", channel=12, frame_start=keys[0][0], frame_end=keys[1][0] + 1)
        st.color = (0, 0, 0)
        st.blend_type = "ALPHA_OVER"
        for f, a in keys:
            st.blend_alpha = a
            st.keyframe_insert("blend_alpha", frame=f)

    S.render.use_sequencer = True
    if mode == "still":
        S.render.image_settings.file_format = "PNG"
        for t in args[0].split(","):
            f = min(END, fr(float(t)))
            S.frame_set(f)
            S.render.filepath = os.path.abspath(args[1]).replace("%", f"{f:04d}")
            bpy.ops.render.render(write_still=True)
        return
    web = mode == "web"
    if web:                                                     # poster: a finished picture of the whole campus
        os.makedirs(os.path.join(ROOT, "web", "public", "film"), exist_ok=True)
        S.render.image_settings.file_format = "JPEG"
        S.render.image_settings.quality = 88
        S.frame_set(fr(POSTER_T))
        S.render.filepath = os.path.join(ROOT, "web", "public", "film", "ecu-campus-poster.jpg")
        bpy.ops.render.render(write_still=True)
    ff = S.render.ffmpeg
    S.render.image_settings.file_format = "FFMPEG"
    ff.format, ff.codec = "MPEG4", "H264"
    ff.ffmpeg_preset = "GOOD"
    ff.gopsize = FPS
    if web:                                                     # fixed average rate: 72 s at 2.9 Mbit/s is about 27 MB
        ff.constant_rate_factor = "NONE"
        ff.video_bitrate, ff.minrate, ff.maxrate, ff.buffersize = 2750, 0, 5200, 5200 * 2
    else:
        ff.constant_rate_factor = "HIGH"
    ff.audio_codec, ff.audio_bitrate, ff.audio_mixrate, ff.audio_channels = "AAC", 192 if web else 320, 48000, "STEREO"
    path = os.path.join(ROOT, "web", "public", "film", "ecu-campus-film.mp4") if web else os.path.join(OUT, "ECU_Campus_film.mp4")
    S.render.filepath = path
    bpy.ops.render.render(animation=True)
    mb = os.path.getsize(path) / 1e6
    print(f"WROTE {path}  {mb:.1f} MB", flush=True)
    if web and mb >= 30:
        raise SystemExit("the web version is over 30 MB: lower video_bitrate in campus_edit.py")


if bpy:
    a_ = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["final"]
    assemble(a_[0], a_[1:])
else:
    import subprocess
    a_ = sys.argv[1:] or ["final"]
    os.makedirs(OUT, exist_ok=True)
    draw_cards()
    if a_[0] != "cards":
        if not os.path.exists(WAV) and a_[0] != "still":
            subprocess.run([sys.executable, os.path.join(HERE, "campus_audio.py")], check=True)
        exe = os.environ.get("BLENDER", os.path.expanduser(r"~\Tools\blender-4.5.18-windows-x64\blender.exe"))
        r = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.abspath(__file__), "--", *a_])
        sys.exit(r.returncode)
