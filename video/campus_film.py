"""Campus film (72 s, 2160 frames, 30 fps): Buildings A and B, the links, the network, the people.

One file, four jobs (run from the project folder; blender = blender.exe 4.5):

    blender -b --factory-startup --python video/campus_film.py                        build video/campus_film.blend
    blender -b video/campus_film.blend --python video/campus_film.py -- render [a b]   1920x1080 JPEGs (quality 98), resumable
    blender -b video/campus_film.blend --python video/campus_film.py -- stills [name]  960x540, one per key moment
    blender -b video/campus_film.blend --python video/campus_film.py -- frame 300,420 out_%.png [width]

Everything comes from web/public/campus.json, the two plaque images and video/assets/furniture.glb;
textures, people and effects are made in code. Timing and numbers: campus_story.py.
The look, the people and the helpers follow film30.py.
"""
import glob
import json
import math
import os
import random
import shutil
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.geometry import tessellate_polygon

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import campus_story as ST  # noqa: E402

BLEND = os.path.join(HERE, "campus_film.blend")
FRAMES = os.path.join(HERE, "frames_campus")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["build"]
MODE = ARGS[0]
FPS, END, T = ST.FPS, ST.END, ST.T
SAMPLES = 8
STILLS = [1.0, 3.6, 6.4, 9.2, 10.9, 12.0, 13.6, 15.0, 16.6, 18.4, 21.0, 23.0, 24.4, 25.6, 27.6, 30.4, 32.4, 33.8, 35.6, 37.6,
          39.4, 41.9, 43.6, 45.2, 46.6, 49.6, 51.4, 53.2, 54.8, 56.0, 57.6, 59.4, 61.2, 63.6, 66.0, 71.0]


def quality(samples, w=1920, h=1080):
    s = bpy.context.scene
    s.eevee.taa_render_samples = samples
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = w, h, 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.image_settings.compression = 30


def go_to(f):
    """set the frame, with sharp shadows from high above; close to the student full shadow
    resolution would cost 6 s more a frame (the setting cannot be keyframed)"""
    s = bpy.context.scene
    t = (f - 1) / FPS
    s.eevee.shadow_resolution_scale = 0.4 if T["walk"] - 0.01 < t < T["hero"] + 1.6 else 0.75
    s.frame_set(f)


def one(f, path):
    s = bpy.context.scene
    go_to(f)
    s.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {f} {time.time() - t:.1f}s", flush=True)


def do_render(a=1, b=END, out=FRAMES):
    """existing frames are skipped; half-written ones (power cut, crash) are removed first"""
    s = bpy.context.scene
    quality(SAMPLES)
    s.render.image_settings.file_format = "JPEG"          # 0.8 MB a frame; PNG would need 4.6 GB in all
    s.render.image_settings.quality = 98
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "f_*.jpg")):
        with open(f, "rb") as fh:
            fh.seek(0, 2)
            n = fh.tell()
            fh.seek(max(0, n - 2))
            ok = fh.read() == b"\xff\xd9"
        if not ok:
            os.remove(f)
            print("removed incomplete", f)
    todo = [f for f in range(a, b + 1) if not os.path.exists(os.path.join(out, f"f_{f:04d}.jpg"))]
    need, free = len(todo) * 0.9e-3, shutil.disk_usage(out).free / 1e9
    print(len(todo), f"frames to render, about {need:.1f} GB; {free:.1f} GB free", flush=True)
    if free < need + 0.4:
        sys.exit("NOT ENOUGH DISK SPACE: free some, then run the same command again")
    t = time.time()
    for i, f in enumerate(todo):
        go_to(f)
        s.render.filepath = os.path.join(out, f"f_{f:04d}.jpg")
        bpy.ops.render.render(write_still=True)
        if shutil.disk_usage(out).free < 2e8:
            sys.exit(f"DISK NEARLY FULL after frame {f}: free some space, then run the same command again")
        if i % 20 == 19 or f == todo[-1]:
            e = (time.time() - t) / (i + 1)
            print(f"PROGRESS {i + 1}/{len(todo)}  {e:.2f} s/frame  {e * (len(todo) - i - 1) / 60:.0f} min left", flush=True)
    print(f"DONE {a}-{b} in {time.time() - t:.0f}s", flush=True)


if MODE == "render":
    do_render(*([int(x) for x in ARGS[1:3]] or [1, END]), *ARGS[3:4])
    sys.exit(0)
if MODE == "stills":
    quality(SAMPLES, 960, 540)
    d_ = os.path.join(HERE, "stills_campus", ARGS[1] if len(ARGS) > 1 else "frames")
    os.makedirs(d_, exist_ok=True)
    for t_ in STILLS:
        f_ = min(END, int(round(t_ * FPS)) + 1)
        one(f_, os.path.join(d_, f"f_{f_:04d}.png"))
    sys.exit(0)
if MODE == "frame":
    W_ = int(ARGS[3]) if len(ARGS) > 3 else 960
    quality(SAMPLES, W_, W_ * 9 // 16)
    for f_ in ARGS[1].split(","):
        one(int(f_), os.path.abspath(ARGS[2]).replace("%", f_.zfill(4)))
    sys.exit(0)

# =============================================================================================
# BUILD
# =============================================================================================
DATA = ST.DATA
rng = random.Random(30)
nrng = np.random.default_rng(30)
CX, CY = 35.4, 38.4
GROUND = DATA["surroundings"]["groundLevel"]
RC = DATA["meta"]["placement"]["rotundaCentre"]
WEST = next(s for s in DATA["spaces"] if s["id"] == "west-link")
WEST_TOP = max(p[1] for p in WEST["outer"])


def P(x, y, z=0.0):
    """data metres -> Blender (Z up)"""
    return Vector((x - CX, y - CY, z))


def sec(t):
    return int(round(t * FPS)) + 1


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, k):
    return a + (b - a) * k


bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.name = "CampusFilm"
S.render.fps = FPS
S.frame_start, S.frame_end = 1, END
VL = bpy.context.view_layer


def col(name):
    c = bpy.data.collections.new(name)
    S.collection.children.link(c)
    return c


C_BUILD, C_GIS, C_FURN, C_PEOPLE, C_FX = (col(n) for n in ("Building", "GIS", "Furniture", "People", "FX"))

# ---------------------------------------------------------------------------------------------
# keyframe helpers
# ---------------------------------------------------------------------------------------------

def key(ob, path, frame, value, index=-1, interp=None, easing=None):
    if index >= 0:
        getattr(ob, path)[index] = value
    else:
        setattr(ob, path, value)
    ob.keyframe_insert(path, index=index, frame=frame)
    if interp:
        for fc in ob.animation_data.action.fcurves:
            if fc.data_path == path and (index < 0 or fc.array_index == index):
                kp = fc.keyframe_points[-1]
                kp.interpolation = interp
                if easing:
                    kp.easing = easing


def key_hide(ob, frame, hidden):
    ob.hide_render = hidden
    ob.hide_viewport = hidden
    ob.keyframe_insert("hide_render", frame=frame)
    ob.keyframe_insert("hide_viewport", frame=frame)


def visible(ob, f0, f1):
    """visible in frames f0..f1 only"""
    if f0 > 1:
        key_hide(ob, 1, True)
    key_hide(ob, f0, False)
    if f1 < END:
        key_hide(ob, f1 + 1, True)


def bake(ob, path, f0, rows):
    """one key per frame from f0, linear; rows = list of tuples (or floats)"""
    rows = [tuple(r) if hasattr(r, "__len__") else (r,) for r in rows]
    setattr(ob, path, rows[0] if len(rows[0]) > 1 else rows[0][0])
    ob.keyframe_insert(path, frame=f0)
    n = len(rows)
    for fc in ob.animation_data.action.fcurves:
        if fc.data_path != path:
            continue
        kp = fc.keyframe_points
        kp.add(n - len(kp))
        co = np.empty(2 * n, dtype=np.float32)
        co[0::2] = np.arange(f0, f0 + n)
        co[1::2] = [r[fc.array_index] for r in rows]
        kp.foreach_set("co", co)
        kp.foreach_set("interpolation", np.ones(n, dtype=np.int32))      # 1 = LINEAR
        fc.update()


def bake_socket(sock, f0, values):
    for i, v in enumerate(values):
        sock.default_value = v
        sock.keyframe_insert("default_value", frame=f0 + i)


# ---------------------------------------------------------------------------------------------
# procedural textures (numpy ports of web/src/build/textures.js)
# ---------------------------------------------------------------------------------------------
def srgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def hex_rgb(h):
    c = srgb(h)
    return tuple(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4))


def hsl(h, s, l):
    import colorsys
    return np.array(colorsys.hls_to_rgb(h / 360, l, s))


def make_image(name, arr):
    n, m = arr.shape[:2]
    im = bpy.data.images.new(name, m, n)
    im.colorspace_settings.name = "sRGB"
    px = np.ones((n, m, 4), dtype=np.float32)
    px[..., :3] = np.clip(arr, 0, 1)
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


def tex_wood(n=1024):
    a = np.zeros((n, n, 3))
    rows, h = 12, n / 12
    xs = np.arange(n)
    for i in range(rows):
        y0, y1 = int(i * h), int((i + 1) * h)
        cuts = sorted({0, int(n * (0.12 + 0.25 * rng.random())), int(n * (0.55 + 0.25 * rng.random())), n})
        for x0, x1 in zip(cuts[:-1], cuts[1:]):
            hue = 27 + rng.random() * 8
            a[y0:y1, x0:x1] = hsl(hue, 0.44 + rng.random() * 0.1, 0.50 + rng.random() * 0.12)
            dark = hsl(hue - 6, 0.45, 0.3)
            for _ in range(16):
                y = y0 + rng.random() * (y1 - y0)
                yy = y + 5 * np.sin(xs[x0:x1] / n * (3 + 5 * rng.random()) + 6 * rng.random())
                yy = np.clip(yy.astype(int), y0, y1 - 1)
                k = 0.12 + 0.25 * rng.random()
                a[yy, xs[x0:x1]] = a[yy, xs[x0:x1]] * (1 - k) + dark * k
            a[y0:y1, x0:x0 + 3] *= 0.55
        a[y0:y0 + 3] *= 0.6
    return a + (nrng.random((n, n, 1)) - 0.5) * 0.03


def tex_terrazzo(n=1024):
    a = np.zeros((n, n, 3))
    t = n // 3 + 1
    for i in range(3):
        for j in range(3):
            a[i * t:(i + 1) * t, j * t:(j + 1) * t] = hsl(36, 0.16 + rng.random() * 0.05, 0.74 + rng.random() * 0.06)
    chips = [srgb(c) for c in ("#8c2f2a", "#b08d4a", "#6f6a63", "#f7f2e8", "#9a9286")]
    for _ in range(3400):
        rx, ry = 1.4 + rng.random() * 5, 1.2 + rng.random() * 3.6
        r = int(max(rx, ry)) + 1
        x, y, th = rng.randrange(n), rng.randrange(n), rng.random() * 3.14
        gy, gx = np.mgrid[-r:r + 1, -r:r + 1]
        u, v = gx * math.cos(th) + gy * math.sin(th), -gx * math.sin(th) + gy * math.cos(th)
        m = (u / rx) ** 2 + (v / ry) ** 2 <= 1
        k = 0.3 + 0.45 * rng.random()
        yy, xx = (gy[m] + y) % n, (gx[m] + x) % n
        a[yy, xx] = a[yy, xx] * (1 - k) + chips[rng.randrange(5)] * k
    for q in range(3):
        p = q * n // 3
        a[p:p + 5] = a[p:p + 5] * 0.55 + srgb("#6e5f4b") * 0.45
        a[:, p:p + 5] = a[:, p:p + 5] * 0.55 + srgb("#6e5f4b") * 0.45
    return a + (nrng.random((n, n, 1)) - 0.5) * 0.025


def tex_tiles(n=512):
    a = np.ones((n, n, 3)) * srgb("#eef0f0")
    for q in range(4):
        p = q * n // 4
        a[p:p + 4] = srgb("#a9b1b5")
        a[:, p:p + 4] = srgb("#a9b1b5")
    return a


def tex_grass(n=512):
    a = np.ones((n, n, 3)) * srgb("#6f9f4c")
    for _ in range(12000):
        x, y = rng.randrange(n), rng.randrange(n - 7)
        a[y:y + 6, x:x + 2] = a[y:y + 6, x:x + 2] * 0.5 + hsl(86 + rng.random() * 22, 0.42, 0.28 + rng.random() * 0.24) * 0.5
    return a


def tex_flat(c, amt, n=256):
    return np.ones((n, n, 3)) * srgb(c) + (nrng.random((n, n, 1)) - 0.5) * amt



TEX = {"wood": (tex_wood(), 2.4, 0.38), "stone": (tex_terrazzo(), 1.8, 0.2), "tiles": (tex_tiles(), 1.2, 0.3),
       "grass": (tex_grass(), 3.0, 0.95), "concrete": (tex_flat("#bdbab3", 0.06), 2.0, 0.85),
       "vinyl": (tex_flat("#c2c5c7", 0.04), 2.0, 0.6), "carpet": (tex_flat("#4d586b", 0.09), 1.5, 0.95)}
KIND = {"classroom": "wood", "meeting": "wood", "office": "wood", "lecture_hall": "wood", "corridor": "stone", "lobby": "stone", "wc": "tiles",
        "courtyard": "grass", "stair": "concrete", "external_stair": "concrete", "link": "stone", "rotunda": "stone"}


# ---------------------------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------------------------
def mat_basic(name, color, rough=0.6, metal=0.0, emit=None, strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*hex_rgb(color), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*hex_rgb(emit), 1)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "DITHERED"
    return m


def math_node(nt, op, a, b=None, c=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


# values shared by many shaders and animated in one place
SHARED = bpy.data.node_groups.new("CampusState", "ShaderNodeTree")
FLOATS = ("burstA", "burstB", "sky", "plaque", "wipe", "scan", "scanamt")
for nm in FLOATS:
    SHARED.interface.new_socket(nm, in_out="OUTPUT", socket_type="NodeSocketFloat")
for nm in ("horizon", "zenith"):
    SHARED.interface.new_socket(nm, in_out="OUTPUT", socket_type="NodeSocketColor")
_out = SHARED.nodes.new("NodeGroupOutput")
SV = {nm: SHARED.nodes.new("ShaderNodeValue") for nm in FLOATS}
for nm in ("horizon", "zenith"):
    SV[nm] = SHARED.nodes.new("ShaderNodeRGB")
for nm, nd in SV.items():
    SHARED.links.new(nd.outputs[0], _out.inputs[nm])


def shared(nt):
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = SHARED
    return g


def key_shared(nm, keys):
    so = SV[nm].outputs[0]
    for t, v in keys:
        so.default_value = v
        so.keyframe_insert("default_value", frame=sec(t))


def radius_node(nt, center):
    """horizontal distance (m) of the shaded point from `center`"""
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sub = nt.nodes.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = P(*center)
    mul = nt.nodes.new("ShaderNodeVectorMath"); mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = (1, 1, 0)
    ln = nt.nodes.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"
    nt.links.new(geo.outputs["Position"], sub.inputs[0])
    nt.links.new(sub.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], ln.inputs[0])
    return ln.outputs["Value"]


def wall_material():
    """web/src/build/trim.js: dark skirting, beige dado, thin gold rail, warm white above"""
    m = mat_basic("wall", "#f6f0e4", 0.75)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], xyz.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    r = ramp.color_ramp.elements
    stops = [(0.0, "#4a2a1e"), (0.12, "#d9c3a0"), (0.95, "#c9a227"), (0.995, "#f6f0e4")]
    r[0].position, r[0].color = 0, (*hex_rgb(stops[0][1]), 1)
    r[1].position, r[1].color = 0.995 / 5, (*hex_rgb(stops[3][1]), 1)
    for h, c in stops[1:3]:
        e = r.new(h / 5)
        e.color = (*hex_rgb(c), 1)
    nt.links.new(math_node(nt, "DIVIDE", xyz.outputs["Z"], 5.0), ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    # the rail is metal, the skirting is varnished
    rail = math_node(nt, "MULTIPLY", math_node(nt, "GREATER_THAN", xyz.outputs["Z"], 0.95),
                     math_node(nt, "LESS_THAN", xyz.outputs["Z"], 0.995))
    nt.links.new(math_node(nt, "MULTIPLY", rail, 0.8), b.inputs["Metallic"])
    nt.links.new(math_node(nt, "SUBTRACT", 0.75, math_node(nt, "MULTIPLY", rail, 0.45)), b.inputs["Roughness"])
    return m


def tex_material(kind):
    arr, meters, rough = TEX[kind]
    m = mat_basic("floor_" + kind, "#ffffff", rough)
    nt = m.node_tree
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sc = nt.nodes.new("ShaderNodeVectorMath"); sc.operation = "SCALE"
    sc.inputs["Scale"].default_value = 1 / meters
    ti = nt.nodes.new("ShaderNodeTexImage")
    ti.image = make_image("tex_" + kind, arr)
    nt.links.new(geo.outputs["Position"], sc.inputs[0])
    nt.links.new(sc.outputs[0], ti.inputs["Vector"])
    nt.links.new(ti.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    return m


def in_poly(x, y, poly):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


M_FLOOR = {k: tex_material(k) for k in TEX}
M_WALL = wall_material()
M_TOP = mat_basic("wall_top", "#4a4844", 0.9)
M_FRAME = mat_basic("frame", "#5d6268", 0.35, 0.6)
M_GLASS = mat_basic("glass", "#bfe3f6", 0.12, 0.0, alpha=0.2)
M_GLASS.surface_render_method = "BLENDED"
M_SLAB = mat_basic("slab", "#a49f95", 0.95)
M_STAGE = mat_basic("stage", "#b07a46", 0.4)
M_COLUMN = mat_basic("column", "#d8cdb8", 0.7)
M_PAVE = mat_basic("paving", "#8f8474", 0.8)
M_MEDAL = mat_basic("medallion", "#7c2a24", 0.7)


def base_material():
    """the storey below the plan: plain stone with thin joints (nothing about it is known)"""
    m = mat_basic("base_stone", "#cdbfa6", 0.85)
    nt = m.node_tree
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], xyz.inputs[0])
    j = math_node(nt, "LESS_THAN", math_node(nt, "PINGPONG", math_node(nt, "ADD", xyz.outputs["Z"], 0.12), 0.68), 0.02)
    top = math_node(nt, "GREATER_THAN", xyz.outputs["Z"], -0.32)
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
    mix.inputs[6].default_value = (*hex_rgb("#cdbfa6"), 1)
    mix.inputs[7].default_value = (*hex_rgb("#7d3a2c"), 1)
    nt.links.new(math_node(nt, "MAXIMUM", math_node(nt, "MULTIPLY", j, 0.45), top), mix.inputs[0])
    nt.links.new(mix.outputs[2], nt.nodes["Principled BSDF"].inputs["Base Color"])
    return m


M_BASE = base_material()


# ---------------------------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------------------------
def prism(outer, holes, z0, z1, side=0, top=0, caps=True):
    """polygon with holes extruded from z0 to z1 -> (verts, faces, material slots) in world metres"""
    flat = [[P(x, y) for x, y in ring] for ring in [outer] + list(holes or [])]
    pts = [v for r in flat for v in r]
    n = len(pts)
    verts = [(v.x, v.y, z0) for v in pts] + [(v.x, v.y, z1) for v in pts]
    faces, idx = [], []
    if caps:
        for a, b, c in tessellate_polygon(flat):
            faces += [(c, b, a), (a + n, b + n, c + n)]
            idx += [side, top]
    k0 = 0
    for r in flat:
        k = len(r)
        for i in range(k):
            j = (i + 1) % k
            faces.append((k0 + i, k0 + j, k0 + j + n, k0 + i + n))
            idx.append(side)
        k0 += k
    return verts, faces, idx


def make(name, parts, mats, coll, origin=None, parent=None, frame=None):
    """one object from (verts, faces, slots) parts; origin in world metres (z too).
    frame: optional 2D unit vector that becomes the object's local y axis"""
    verts, faces, idx = [], [], []
    for v, f, i in parts:
        n = len(verts)
        verts += v
        faces += [tuple(a + n for a in q) for q in f]
        idx += i
    if origin is None:
        a = np.array(verts)
        o = Vector((*(a[:, :2].min(0) + a[:, :2].max(0)) / 2, 0))
    else:
        o = Vector(origin)
    R = Matrix.Identity(3)
    if frame:
        R = Matrix(((frame[1], frame[0], 0), (-frame[0], frame[1], 0), (0, 0, 1)))        # columns: local x, local y
    Ri = R.transposed()
    me = bpy.data.meshes.new(name)
    me.from_pydata([Ri @ (Vector(v) - o) for v in verts], [], faces)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", idx)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = o
    if frame:
        ob.rotation_euler = R.to_euler()
    ob.parent = parent
    ob.visible_shadow = mats[0] is not M_GLASS                # half-transparent shadows are grainy at 8 samples
    coll.objects.link(ob)
    return ob


def centre(ring):
    return (min(p[0] for p in ring) + max(p[0] for p in ring)) / 2, (min(p[1] for p in ring) + max(p[1] for p in ring)) / 2


def zone(tag, x, y):
    """which part of the film an item belongs to: A, B, or a link (west / centre / east)"""
    if tag == "B" and 20.0 < x < 26.1 and y < 40.5:          # the two small flights hang on the west link
        return "west"
    if tag == "link" or (tag != "B" and tag != "A"):
        return "west" if x < 30 else "east" if x > 56 else "centre"
    return tag


# ---------------------------------------------------------------------------------------------
# the build: a calm wave crosses each building from west to east; walls grow out of their
# footprints, the map underneath dissolves into the real floors, furniture settles last
# ---------------------------------------------------------------------------------------------
WAVE, GROW = 2.1, 1.6
SWEEP = Vector((0.96, -0.28, 0.0))
SOFT = 22.0
START = {"A": ST.T_BUILD_A, "B": ST.T_BUILD_B}
OUTLINE = {}
for b in DATA["meta"]["buildings"]:
    # B's plaque outline contains the first metres of the west link: that part belongs to the link here
    OUTLINE[b["id"]] = [p for p in b["outline"] if not (b["id"] == "B" and 23.5 < p[0] < 26.1 and p[1] < WEST_TOP - 0.05)]
ALONG = {b: [P(*p).dot(SWEEP) for p in ring] for b, ring in OUTLINE.items()}
S0 = {b: min(v) - 3 for b, v in ALONG.items()}
S1 = {b: max(v) + 1 for b, v in ALONG.items()}


def wave_time(b, loc):
    k = (loc[0] * SWEEP.x + loc[1] * SWEEP.y - S0[b]) / (S1[b] - S0[b])
    return START[b] + WAVE * max(0.0, min(1.0, k))


def map_front(b, t):
    return S0[b] - 8.0 - SOFT + (S1[b] - S0[b]) / WAVE * max(0.0, t - START[b] - 0.65)


GIS_END = {}
for b in "AB":
    so = SV["burst" + b].outputs[0]
    so.default_value = map_front(b, 0)
    bake_socket(so, sec(START[b]) - 1, [map_front(b, START[b] + i / FPS) for i in range(-1, 140)])
    GIS_END[b] = sec(START[b] + 0.65 + (S1[b] - S0[b] + 16 + SOFT) / ((S1[b] - S0[b]) / WAVE))
DONE = {b: sec(START[b] + WAVE + GROW + 0.35) for b in "AB"}      # everything of that building stands


def rise(ob, t, grow=GROW):
    key(ob, "scale", sec(t), 0.001, 2, interp="CUBIC", easing="EASE_IN_OUT")
    key(ob, "scale", sec(t + grow), 1.0, 2)


# floors, slabs, the plain storey below ---------------------------------------------------------
FK = list(TEX)
floor_mats = [M_FLOOR[k] for k in FK]
pits = [p["outer"] for p in DATA["pits"]]
for b in "AB":
    parts = []
    for s in DATA["spaces"]:
        if zone(s["building"], *s["label"]) != b:
            continue
        k = FK.index(KIND.get(s["kind"], "vinyl"))
        for q in s.get("floor") or [s]:
            parts.append(prism(q["outer"], q["holes"], -0.02, 0.05, k, k))
    ob = make("floors_" + b, parts, floor_mats, C_BUILD)
    visible(ob, sec(START[b]) - 1, END)
    inside = [h for h in pits if in_poly(*centre(h), OUTLINE[b])]
    ext = [s for s in DATA["spaces"] if s["kind"] == "external_stair" and zone(s["building"], *s["label"]) == b]
    ob = make("slab_" + b, [prism(OUTLINE[b], inside, -0.12, 0.02)] + [prism(q["outer"], q["holes"], -0.12, 0.02) for s in ext for q in s["floor"]],
              [M_SLAB], C_BUILD)
    visible(ob, sec(START[b]) - 1, END)
    ob = make("base_" + b, [prism(r, [], GROUND - 0.05, -0.1, caps=False) for r in [OUTLINE[b]] + [s["outer"] for s in ext]], [M_BASE], C_BUILD)
    visible(ob, sec(T["connect"]) - 5, END)

# walls and glass: single pieces while they grow, one merged object afterwards ------------------------
WM = {"wall": (0, 1), "lintel": (0, 1), "sill": (0, 0), "frame": (2, 2), "railing": (2, 2)}
WALL_MATS = [M_WALL, M_TOP, M_FRAME]
LINK_WALLS, LINK_GLASS = [], []
merged = {b: ([], []) for b in "AB"}
for i, w in enumerate(DATA["walls"]):
    c = centre(w["outer"])
    z = zone(w["building"], *c)
    p = prism(w["outer"], w["holes"], w["base"], w["height"], *WM[w["material"]])
    if z not in "AB":
        LINK_WALLS.append((z, c, p, w))
        continue
    merged[z][0].append(p)
    ob = make(f"wall_{i}", [p], WALL_MATS, C_BUILD)
    rise(ob, wave_time(z, ob.location))
    visible(ob, sec(START[z]) - 1, DONE[z])
for i, g in enumerate(DATA["glass"]):
    c = centre(g["outer"])
    z = zone(g["building"], *c)
    p = prism(g["outer"], g["holes"], g.get("base", 0), g["height"])
    if z not in "AB":
        LINK_GLASS.append((z, c, p, g))
        continue
    merged[z][1].append(p)
    ob = make(f"glass_{i}", [p], [M_GLASS], C_BUILD)
    rise(ob, wave_time(z, ob.location) + 0.1)
    visible(ob, sec(START[z]) - 1, DONE[z])
for i, t in enumerate(DATA["tiers"]):
    b = "A" if t["outer"][0][1] < 36 else "B"
    k = 0 if t["kind"] == "stage" else 1
    ob = make(f"tier_{i}", [prism(t["outer"], t["holes"], 0.02, t["z"] + 0.05, k, k)], [M_STAGE, M_FLOOR["carpet"]], C_BUILD)
    rise(ob, wave_time(b, ob.location) + 0.75)
    visible(ob, sec(START[b]) - 1, END)
for b in "AB":
    visible(make("walls_" + b, merged[b][0], WALL_MATS, C_BUILD), DONE[b] + 1, END)
    visible(make("panes_" + b, merged[b][1], [M_GLASS], C_BUILD), DONE[b] + 1, END)

# ---------------------------------------------------------------------------------------------
# the ground: dark slate with a faint 5 m survey grid; it sinks to the real ground level when the
# storey below appears (equivalent to the floors rising, without moving the data)
# ---------------------------------------------------------------------------------------------
gme = bpy.data.meshes.new("ground")
gme.from_pydata([(-900, -900, -0.13), (900, -900, -0.13), (900, 900, -0.13), (-900, 900, -0.13)], [], [(0, 1, 2, 3)])
gm = mat_basic("ground", "#4b4a4c", 0.55)
nt = gm.node_tree
gb = nt.nodes["Principled BSDF"]
geo = nt.nodes.new("ShaderNodeNewGeometry")
xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(geo.outputs["Position"], xyz.inputs[0])
lines = [math_node(nt, "LESS_THAN", math_node(nt, "PINGPONG", xyz.outputs[ax], 2.5), 0.045) for ax in ("X", "Y")]
grid = math_node(nt, "MAXIMUM", *lines)
rad = radius_node(nt, (CX, CY))
near = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "DIVIDE", rad, 120.0), clamp=True)
mixc = nt.nodes.new("ShaderNodeMix"); mixc.data_type = "RGBA"
mixc.inputs[6].default_value = (*hex_rgb("#4a494d"), 1)
mixc.inputs[7].default_value = (*hex_rgb("#a58a55"), 1)
nt.links.new(math_node(nt, "MULTIPLY", grid, math_node(nt, "MULTIPLY", near, 0.7)), mixc.inputs[0])
nt.links.new(mixc.outputs[2], gb.inputs["Base Color"])
st = shared(nt)
# a golden scan ring that runs over the grid (when the maps lock together, when the campus lifts)
ring = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "DIVIDE", math_node(nt, "ABSOLUTE", math_node(nt, "SUBTRACT", radius_node(nt, RC), st.outputs["scan"])), 7.0), clamp=True)
ring = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", ring, ring), math_node(nt, "ADD", 0.12, math_node(nt, "MULTIPLY", grid, 3.0)))
gb.inputs["Emission Color"].default_value = (*hex_rgb("#ffc65a"), 1)
nt.links.new(math_node(nt, "MULTIPLY", ring, st.outputs["scanamt"]), gb.inputs["Emission Strength"])
em = nt.nodes.new("ShaderNodeEmission")
nt.links.new(st.outputs["horizon"], em.inputs["Color"])
nt.links.new(st.outputs["sky"], em.inputs["Strength"])
mx = nt.nodes.new("ShaderNodeMixShader")
fog = math_node(nt, "SMOOTH_MIN", math_node(nt, "POWER", math_node(nt, "DIVIDE", rad, 260.0), 2.3), 1.0, 0.25)
nt.links.new(fog, mx.inputs[0])
nt.links.new(gb.outputs[0], mx.inputs[1])
nt.links.new(em.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
gme.materials.append(gm)
GND = bpy.data.objects.new("ground", gme)
C_BUILD.objects.link(GND)
LIFT0, LIFT1 = ST.T_LIFT, ST.T_LIFT + 2.2
drop = [(0, 0, (GROUND + 0.13) * smooth((f / FPS) / (LIFT1 - LIFT0))) for f in range(int((LIFT1 - LIFT0) * FPS) + 2)]
bake(GND, "location", sec(LIFT0), drop)
key_shared("scan", [(0, 0), (ST.T["build"] - 0.45, 0), (ST.T["build"] + 1.2, 130), (LIFT0, 131), (LIFT0 + 0.03, 0), (LIFT0 + 2.4, 130)])
key_shared("scanamt", [(0, 0), (T["build"] - 0.5, 0), (T["build"] - 0.35, 0.7), (T["build"] + 1.2, 0), (LIFT0, 0), (LIFT0 + 0.2, 0.6), (LIFT0 + 2.4, 0)])

# plaza and medallion (decorative, estimated): unroll from the middle while the ground sinks
for i, q in enumerate(DATA["surroundings"]["plaza"]):
    o = P(*RC)
    ob = make("plaza_" + q["kind"], [prism(q["outer"], q["holes"], -0.13, -0.10 + 0.02 * i)], [M_PAVE if q["kind"] == "paving" else M_MEDAL], C_BUILD, origin=(o.x, o.y, 0), parent=GND)
    for ax in (0, 1):
        key(ob, "scale", sec(LIFT0 + 0.3 + 0.3 * i), 0.001, ax, interp="CUBIC", easing="EASE_OUT")
        key(ob, "scale", sec(LIFT0 + 2.2 + 0.3 * i), 1.0, ax)
    visible(ob, sec(LIFT0 + 0.3), END)

# ---------------------------------------------------------------------------------------------
# the links: the rotunda rises on its columns, the bridges reach out to A and B, then west and east
# ---------------------------------------------------------------------------------------------
SP = {s["id"]: s for s in DATA["spaces"]}
R0, R1 = ST.T_ROTUNDA, ST.T_ROTUNDA + 1.5
LINK_T = {"centre": (ST.T_BRIDGES + 0.5, 1.5), "west": (ST.T_WEST + 0.5, 1.2), "east": (ST.T_EAST + 0.4, 1.0)}
LINK_FROM = {"centre": RC, "west": (24.9, WEST_TOP), "east": (60.0, 43.7)}
LINK_REACH = {"centre": 14.5, "west": 10.0, "east": 8.0}


def link_time(z, c):
    t0, dur = LINK_T[z]
    return t0 + dur * min(1.0, math.dist(LINK_FROM[z], c) / LINK_REACH[z])


stone = FK.index("stone")
disc = make("deck_rotunda", [prism(SP["rotunda"]["outer"], SP["rotunda"]["holes"], -0.3, 0.05, len(FK), stone)], floor_mats + [M_COLUMN], C_BUILD, origin=P(*RC))
n_ = int((R1 - R0) * FPS) + 2
h_ = [smooth(i / FPS / (R1 - R0)) for i in range(n_)]
bake(disc, "location", sec(R0), [(*P(*RC)[:2], (GROUND + 0.35) * (1 - k)) for k in h_])
visible(disc, sec(R0), END)


def deck(sid, a, b, t0, dur):
    """a floor that reaches from a toward b"""
    d = Vector((b[0] - a[0], b[1] - a[1])).normalized()
    s = SP[sid]
    ob = make("deck_" + sid, [prism(q["outer"], q["holes"], -0.3, 0.05, len(FK), FK.index(KIND[s["kind"]])) for q in s.get("floor") or [s]],
              floor_mats + [M_COLUMN], C_BUILD, origin=P(*a), frame=(d.x, d.y))
    key(ob, "scale", sec(t0), 0.001, 1, interp="CUBIC", easing="EASE_IN_OUT")
    key(ob, "scale", sec(t0 + dur), 1.0, 1)
    visible(ob, sec(t0), END)


N = ST.NODES
deck("central-bridge-south", (42.12, 32.3), N["LINK-C-A"]["pos"], ST.T_BRIDGES, 1.4)
deck("central-bridge-north", (42.62, 44.0), N["LINK-C-B"]["pos"], ST.T_BRIDGES, 1.4)
deck("west-link", (24.95, WEST_TOP), (24.95, 34.1), ST.T_WEST, 1.3)
deck("east-link", N["LINK-E-B"]["pos"], N["LINK-E-A"]["pos"], ST.T_EAST, 1.2)
deck("link-stairs-w-b", (24.0, 38.2), (20.9, 38.2), ST.T_WEST + 0.9, 0.8)
q = SP["link-stairs-w-b"]
ob = make("base_link_stairs", [prism(q["outer"], [], GROUND - 0.05, -0.3, caps=False)], [M_BASE], C_BUILD, origin=(*P(*q["label"])[:2], GROUND))
rise(ob, ST.T_WEST + 0.2, 1.0)
visible(ob, sec(ST.T_WEST + 0.2), END)
for i, c in enumerate(DATA["surroundings"]["columns"]):
    x, y = c["pos"]
    ring_ = [(x + c["radius"] * math.cos(a), y + c["radius"] * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
    ob = make(f"column_{i}", [prism(ring_, [], c["base"], c["top"])], [M_COLUMN], C_BUILD, origin=(*P(x, y)[:2], c["base"]))
    if math.dist((x, y), RC) < 6.5:                                   # carries the disc: same movement
        bake(ob, "scale", sec(R0), [(1, 1, max(0.001, k)) for k in h_])
        visible(ob, sec(R0), END)
    else:
        z = "west" if x < 30 else "east" if x > 56 else "centre"
        t0 = {"centre": ST.T_BRIDGES - 0.3, "west": ST.T_WEST, "east": ST.T_EAST}[z]
        rise(ob, t0, 0.9)
        visible(ob, sec(t0), END)
LINK_DONE = sec(T["network"] - 0.5)
for nm, items, mats in (("lwall", LINK_WALLS, WALL_MATS), ("lglass", LINK_GLASS, [M_GLASS])):
    for i, (z, c, p, src) in enumerate(items):
        ob = make(f"{nm}_{i}", [p], mats, C_BUILD)
        big = len(src["outer"]) > 60                                 # the long handrail and glass follow the posts
        t = LINK_T[z][0] + LINK_T[z][1] * 0.75 if big else link_time(z, c)
        rise(ob, t, 0.8)
        visible(ob, sec(t), LINK_DONE)
    visible(make(nm + "_all", [p for _, _, p, _ in items], mats, C_BUILD), LINK_DONE + 1, END)

# ---------------------------------------------------------------------------------------------
# the two plaques and the GIS layers; Building B's map starts beside A's and docks to the north
# ---------------------------------------------------------------------------------------------
PLANS = {p["building"]: p for p in DATA["meta"]["plans"]}
ea, eb = PLANS["A"]["extent"], PLANS["B"]["extent"]
AC = ((ea[0] + ea[2]) / 2, (ea[1] + ea[3]) / 2)
BC = ((eb[0] + eb[2]) / 2, (eb[1] + eb[3]) / 2)
SIDE = Vector((AC[0] + 77.5 - BC[0], AC[1] - BC[1], 0))
PAIR = (AC[0] + 38.75, AC[1])
SL0, SL1 = T["dock"] + 0.35, T["build"] - 0.35
B_MAP = bpy.data.objects.new("B_map", None)
C_GIS.objects.link(B_MAP)
rows = []
for f in range(int((SL1 - SL0) * FPS) + 2):
    u = min(1.0, f / FPS / (SL1 - SL0))
    ky, kx = smooth(u / 0.62), smooth((u - 0.22) / 0.78)               # first north, then west: never over map A
    rows.append((SIDE.x * (1 - kx), SIDE.y * (1 - ky), 5.0 * math.sin(math.pi * u) ** 2))
B_MAP.location = SIDE
bake(B_MAP, "location", sec(SL0), rows)
MAP_PARENT = {"A": None, "B": B_MAP}


def glow_mat(name, color, strength, alpha=1.0, image=None, blended=False, burst=None):
    """emission; with burst = 'A' / 'B' it dissolves softly as that building's wave passes"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    amt = nt.nodes.new("ShaderNodeValue"); amt.name = "amount"; amt.outputs[0].default_value = alpha
    fac = amt.outputs[0]
    st = shared(nt)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    if burst:
        dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
        dot.inputs[1].default_value = SWEEP
        nt.links.new(geo.outputs["Position"], dot.inputs[0])
        ahead = math_node(nt, "SUBTRACT", dot.outputs["Value"], st.outputs["burst" + burst])
        if blended:
            k = math_node(nt, "DIVIDE", ahead, SOFT, clamp=True)
        else:
            k = math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", ahead, SOFT * 0.4), 2.0, clamp=True)
        fac = math_node(nt, "MULTIPLY", k, fac)
    em = nt.nodes.new("ShaderNodeEmission")
    if image:
        ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = image
        nt.links.new(ti.outputs["Color"], em.inputs["Color"])
        xyz = nt.nodes.new("ShaderNodeSeparateXYZ")                    # the light wipes over the boards from left to right
        nt.links.new(geo.outputs["Position"], xyz.inputs[0])
        lit = math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", st.outputs["wipe"], xyz.outputs["X"]), 26.0, clamp=True)
        edge = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", lit, math_node(nt, "SUBTRACT", 1.0, lit)), 3.4)      # brighter at the front
        nt.links.new(math_node(nt, "MULTIPLY", st.outputs["plaque"], math_node(nt, "ADD", lit, edge)), em.inputs["Strength"])
    else:
        em.inputs["Color"].default_value = (*hex_rgb(color), 1)
        em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac, mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.surface_render_method = "BLENDED" if blended else "DITHERED"
    return m


def amount(m, keys):
    so = m.node_tree.nodes["amount"].outputs[0]
    for t, v in keys:
        so.default_value = v
        so.keyframe_insert("default_value", frame=sec(t))


def flat_obj(name, polys, z, mat, sort, parent=None):
    """flat polygons at height z; `sort` lowers the origin, so blended layers are drawn in order"""
    verts, faces = [], []
    for rings in polys:
        fl = [[P(x, y, z) for x, y in r] for r in rings]
        n = len(verts)
        verts += [v for r in fl for v in r]
        faces += [tuple(a + n for a in tri) for tri in tessellate_polygon(fl)]
    a = np.array(verts)
    o = Vector((*(a[:, :2].min(0) + a[:, :2].max(0)) / 2, sort))
    me = bpy.data.meshes.new(name)
    me.from_pydata([Vector(v) - o for v in verts], [], faces)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.location = o
    ob.parent = parent
    C_GIS.objects.link(ob)
    return ob


key_shared("plaque", [(0, 0.0), (0.4, 1.0), (T["data"] - 0.3, 1.0), (T["data"] + 0.7, 0.30), (T["dock"], 0.30)])
key_shared("wipe", [(0, -45), (0.25, -45), (3.0, 140)])
for b in "AB":
    ex = PLANS[b]["extent"]
    f_ = os.path.join(ROOT, "source", "building_b_plaque_rectified.jpg") if b == "B" else ""      # the sharper copy of the same picture
    img = bpy.data.images.load(f_ if os.path.exists(f_) else os.path.join(ROOT, "web", "public", PLANS[b]["image"]))
    img.pack()
    pm = glow_mat("plan_" + b, "#ffffff", 1, image=img, blended=True)
    ob = flat_obj("plan_" + b, [[[(ex[0], ex[1]), (ex[2], ex[1]), (ex[2], ex[3]), (ex[0], ex[3])]]], 0.07, pm, -30, MAP_PARENT[b])
    uv = ob.data.uv_layers.new(name="UVMap")
    for lp in ob.data.loops:
        v = ob.data.vertices[lp.vertex_index].co + ob.location
        uv.data[lp.index].uv = ((v.x + CX - ex[0]) / (ex[2] - ex[0]), (v.y + CY - ex[1]) / (ex[3] - ex[1]))
    amount(pm, [(T["dock"] - 0.1, 1.0), (T["dock"] + 0.55, 0.0)])
    visible(ob, 1, sec(T["dock"] + 0.6))
    # under the coloured layers: a dark sheet in the shape of the building
    bm_ = glow_mat("board_" + b, "#1a2236", 1.0, 0.0, blended=True, burst=b)
    amount(bm_, [(T["dock"] - 0.4, 0.0), (T["dock"] + 0.2, 0.96)])
    ext = [[s["outer"]] for s in DATA["spaces"] if s["kind"] == "external_stair" and zone(s["building"], *s["label"]) == b]
    visible(flat_obj("board_" + b, [[OUTLINE[b]]] + ext, 0.09, bm_, -20, MAP_PARENT[b]), sec(T["dock"] - 0.4), GIS_END[b])


def curve_obj(name, splines, mat, depth, z, coll=None, parent=None, squash=1.0):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = depth
    cu.bevel_resolution = 1
    cu.bevel_factor_mapping_end = "SPLINE"
    for pts, closed in splines:
        pts = list(pts) + ([pts[0]] if closed else [])
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, (x, y) in zip(sp.points, pts):
            p.co = (*P(x, y, 0), 1)
    ob = bpy.data.objects.new(name, cu)
    ob.location.z = z
    ob.scale.z = squash
    ob.parent = parent
    cu.materials.append(mat)
    (coll or C_FX).objects.link(ob)
    return ob


def draw(ob, t0, t1):
    ob.data.bevel_factor_end = 0.0
    ob.data.keyframe_insert("bevel_factor_end", frame=sec(t0))
    ob.data.bevel_factor_end = 1.0
    ob.data.keyframe_insert("bevel_factor_end", frame=sec(t1))


EDGE = {"Hall": "#ff7a3d", "Room": "#3d8dff", "Courtyard": "#3fd35a", "Facility": "#ff4f94", "Stair": "#ff4040", "Service": "#d8d2c0"}
PCOL = {"Door": "#ff8a3d", "Stair Entry": "#ff3b3b", "Exit": "#34ff6c", "Junction": "#ffffff", "Vertex": "#ffffff", "Link": "#ffd24a"}
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.3, radius2=0.3, depth=0.06)
disc_me = bpy.data.meshes.new("disc"); bm.to_mesh(disc_me); bm.free()
for b, t_ in (("A", T["data"] + 0.1), ("B", T["data"] + 0.6)):
    by_cat = {}
    for s in DATA["spaces"]:
        if zone(s["building"], *s["label"]) == b:
            by_cat.setdefault("Courtyard" if s["kind"] == "courtyard" else s["category"], []).append(s)
    for i, (cat, c) in enumerate(EDGE.items()):
        if cat not in by_cat:
            continue
        t0 = t_ + i * 0.2
        ob = curve_obj(f"gis_{b}_{cat}", [(s["outer"], True) for s in by_cat[cat]], glow_mat(f"edge_{b}_{cat}", c, 5.0, burst=b), 0.13, 0.16, C_GIS, MAP_PARENT[b])
        draw(ob, t0, t0 + 1.1)
        visible(ob, sec(t0), GIS_END[b])
        m = glow_mat(f"fill_{b}_{cat}", c, 1.3, blended=True, burst=b)
        amount(m, [(t0 + 0.5, 0.0), (t0 + 0.75, 0.95), (t0 + 1.4, 0.4 if cat != "Service" else 0.12)])
        ob = flat_obj(f"fill_{b}_{cat}", [[s["outer"]] + s["holes"] for s in by_cat[cat]], 0.12, m, 0, MAP_PARENT[b])
        visible(ob, sec(t0 + 0.5), GIS_END[b])
    own = [e for e in ST.E_OWN if N[e["a"]]["building"] == b]
    net = curve_obj("gis_net_" + b, [((N[e["a"]]["pos"], N[e["b"]]["pos"]), False) for e in own], glow_mat("m_net_" + b, "#ffd24a", 8.0, burst=b), 0.13, 0.2, C_GIS, MAP_PARENT[b])
    draw(net, t_ + 2.0, t_ + 2.9)
    visible(net, sec(t_ + 2.0), GIS_END[b])
    pm = {k: glow_mat(f"pt_{b}_{k}", v, 9, burst=b) for k, v in PCOL.items()}
    meshes = {}
    for n in ST.P_OWN:
        if n["building"] != b:
            continue
        if n["type"] not in meshes:
            meshes[n["type"]] = disc_me.copy()
            meshes[n["type"]].materials.append(pm[n["type"]])
        ob = bpy.data.objects.new("pt_" + n["id"], meshes[n["type"]])
        ob.location = P(*n["pos"], 0.3)
        ob.parent = MAP_PARENT[b]
        C_GIS.objects.link(ob)
        big = 2.1 if n["type"] in ("Exit", "Stair Entry") else 1.15
        t = t_ + 2.5 + abs(n["pos"][0] - 36) / 36 * 0.8
        for tt, v in ((t, 0.001), (t + 0.12, big * 1.8), (t + 0.3, big)):
            key(ob, "scale", sec(tt), (v, v, 1))
        visible(ob, sec(t), GIS_END[b])

# ---------------------------------------------------------------------------------------------
# furniture: the web app's models (furniture.glb holds Building A's), placed from campus.json and
# merged into one mesh per room, so an integrated GPU can handle the whole campus
# ---------------------------------------------------------------------------------------------
bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, "assets", "furniture.glb"))
imported = list(bpy.context.selected_objects)
VL.update()
SRC = json.load(open(os.path.join(ROOT, "web", "public", "scene.json"), encoding="utf-8"))["furniture"]
for m in bpy.data.materials:
    b = m.node_tree.nodes.get("Principled BSDF") if m.use_nodes and m.node_tree else None
    if b and m.name.startswith("glow_"):
        b.inputs["Emission Strength"].default_value = 1.7 if "d8261e" in m.name else 2.2
        if "d8261e" in m.name:
            b.inputs["Emission Color"].default_value = (*hex_rgb("#ff2408"), 1)


def read_parts(obs, inv):
    """[(co (n,3), faces, slot materials per face, smooth per face)] in the frame of `inv`"""
    out = []
    for c in obs:
        me = c.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(inv @ c.matrix_world)
        co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        out.append((co, [tuple(p.vertices) for p in me.polygons], [me.materials[p.material_index] for p in me.polygons],
                    [p.use_smooth for p in me.polygons]))
    return out


SHAPES = {}                                   # type -> [(size, parts, z offset)]
for ob in imported:
    n = ob.name.split(".")[0]
    if ob.type == "EMPTY" and n.startswith("F_"):
        f = SRC[int(n.split("_")[1])]
        known = SHAPES.setdefault(f["type"], [])
        if any(s == f.get("size") for s, _, _ in known):
            continue
        kids = [c for c in ob.children_recursive if c.type == "MESH"]
        known.append((f.get("size"), read_parts(kids, ob.matrix_world.inverted()), ob.matrix_world.translation.z - f["z"]))


class Batch:
    def __init__(self):
        self.v, self.f, self.m, self.s, self.mats, self.n = [], [], [], [], {}, 0

    def add(self, parts, mat4):
        A = np.array(mat4)
        for co, faces, mats, sm in parts:
            self.v.append(co @ A[:3, :3].T + A[:3, 3])
            self.f += [tuple(i + self.n for i in q) for q in faces]
            self.m += [self.mats.setdefault(m, len(self.mats)) for m in mats]
            self.s += sm
            self.n += len(co)

    def build(self, name, coll, origin):
        me = bpy.data.meshes.new(name)
        me.from_pydata((np.vstack(self.v) - np.array(origin)).tolist(), [], self.f)
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", self.m)
        me.polygons.foreach_set("use_smooth", self.s)
        me.set_sharp_from_angle(angle=math.radians(40))
        ob = bpy.data.objects.new(name, me)
        ob.location = origin
        coll.objects.link(ob)
        return ob


def shape_for(f):
    """the model of this type with the nearest size -> parts, scale, z offset"""
    size = f.get("size")
    best = min(SHAPES[f["type"]], key=lambda s: sum(abs(a - b) for a, b in zip(s[0], size)) if s[0] and size else 0)
    k = [b / a if a > 0 else 1 for a, b in zip(best[0], size)] if best[0] and size else (1, 1, 1)
    return best[1], k, best[2]


groups = {}
for f in DATA["furniture"]:
    if f["type"] in ("sign", "mural") and f["type"] not in SHAPES:
        continue
    sp = ST.SPACE.get(f["space"])
    z = zone(sp["building"] if sp else "A", *f["pos"])
    late = f["type"] in ("lantern", "hanging_sign", "tree", "lantern_post")
    parts, k, dz = shape_for(f)
    M = Matrix.Translation(P(*f["pos"], f["z"] + dz)) @ Matrix.Rotation(f["rot"], 4, "Z") @ Matrix.Diagonal((*k, 1))
    groups.setdefault((z, f["space"], late), Batch()).add(parts, M)
for (z, space, late), g in groups.items():
    lo, hi = np.vstack(g.v).min(0), np.vstack(g.v).max(0)
    c = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0)
    ob = g.build(f"furn_{space}{'_late' if late else ''}", C_FURN, c)
    if z in "AB":
        t = wave_time(z, c) + GROW - 0.35 + (0.35 if late else 0)
    else:
        t = ST.T_ROTUNDA + 2.6 if space == "Rotunda" else LINK_T[z][0] + LINK_T[z][1] * 0.8
    key(ob, "scale", sec(t), 0.001, 2, interp="CUBIC", easing="EASE_OUT")
    key(ob, "scale", sec(t + 0.8), 1.0, 2)
    visible(ob, sec(t), END)
print("furniture groups", len(groups), "faces", sum(len(g.f) for g in groups.values()))

# printed faces: Building A's signs and murals come with the model; the others are set in type here
_f = next(o for o in imported if o.type == "EMPTY" and o.name.startswith("F_0_"))       # the model is centred on Building A
GLB_SHIFT = P(*SRC[0]["pos"], 0) - Vector((*_f.matrix_world.translation[:2], 0))
print("shift of the printed signs", [round(v, 2) for v in GLB_SHIFT])
keep = [o for o in imported if o.type == "MESH" and o.parent and o.parent.name.split(".")[0] in ("signs", "murals")]
for ob in keep:
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = Matrix.Translation(GLB_SHIFT) @ mw
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    C_FURN.objects.link(ob)
    t = START["A"] + WAVE + GROW - 0.2
    key(ob, "scale", sec(t), (ob.scale.x, ob.scale.y, 0.001))
    ob.scale.z = 1
    key(ob, "scale", sec(t + 0.8), (ob.scale.x, ob.scale.y, 1.0))
    visible(ob, sec(t), END)
print("printed", [o.name for o in keep])
kept = set(keep)
for ob in imported:
    if ob not in kept:
        bpy.data.objects.remove(ob)

FONT_B = bpy.data.fonts.load(os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", "segoeuib.ttf"))
STYLE = {"room": ("#1d2a3a", "#f4efe2"), "way": ("#0d4f9e", "#ffffff"), "exit": ("#0c8a45", "#ffffff"), "danger": ("#f2c200", "#1a1a1a"),
         "floor": ("#24272b", "#f0b34a")}
S_PLATE = {k: mat_basic("sign_" + k, a, 0.5, emit=a, strength=0.12) for k, (a, _) in STYLE.items()}
S_TEXT = {k: mat_basic("signtext_" + k, c, 0.5, emit=c, strength=0.35) for k, (_, c) in STYLE.items()}
same = {json.dumps(f, sort_keys=True) for f in SRC}
printed = {}
dep = None
for f in DATA["furniture"]:
    if f["type"] not in ("sign", "hanging_sign") or json.dumps(f, sort_keys=True) in same:
        continue
    z = zone(ST.SPACE[f["space"]]["building"], *f["pos"])
    w, d, h = f["size"]
    cu = bpy.data.curves.new("t", "FONT")
    cu.body, cu.font, cu.size = f["text"], FONT_B, h * 0.72
    cu.align_x, cu.align_y, cu.resolution_u = "CENTER", "CENTER", 3
    ob = bpy.data.objects.new("t", cu)
    C_FX.objects.link(ob)
    VL.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    co = np.array([v.co for v in me.vertices]) if len(me.vertices) else np.zeros((1, 3))
    faces = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    bpy.data.objects.remove(ob)
    span = co[:, 0].max() - co[:, 0].min()
    co = co * min(1.0, w * 0.9 / max(span, 1e-6))
    co[:, 1] -= (co[:, 1].max() + co[:, 1].min()) / 2
    g = printed.setdefault(z, Batch())
    for side in ((1, -1) if f.get("double") else (1,)):
        # reading direction -x, up z, facing +y in the sign's own frame
        loc = np.stack([-co[:, 0] * side, np.full(len(co), side * (d / 2 + 0.012)), co[:, 1] + h / 2], 1)
        M = Matrix.Translation(P(*f["pos"], f["z"] + 0.05)) @ Matrix.Rotation(f["rot"], 4, "Z")
        q = side * (d / 2 + 0.006)
        plate = np.array([(-w / 2, q, 0), (w / 2, q, 0), (w / 2, q, h), (-w / 2, q, h)])
        g.add([(plate, [(0, 1, 2, 3)], [S_PLATE[f["style"]]], [False]), (loc, faces, [S_TEXT[f["style"]]] * len(faces), [False] * len(faces))], M)
for z, g in printed.items():
    ob = g.build("signs_" + z, C_FURN, (0, 0, 0))
    t = DONE[z] / FPS if z in "AB" else LINK_T[z][0] + LINK_T[z][1] + 0.6
    key(ob, "scale", sec(t), 0.001, 2, interp="CUBIC", easing="EASE_OUT")
    key(ob, "scale", sec(t + 0.6), 1.0, 2)
    visible(ob, sec(t), END)

# trees on the ground around the campus (decoration): they come with the ground level
tree = SHAPES["tree"][0]
g_ = []
tr = random.Random(9)
hull = [OUTLINE["A"], OUTLINE["B"], SP["rotunda"]["outer"], SP["west-link"]["outer"], SP["east-link"]["outer"]]
boxes = [s["outer"] for s in DATA["spaces"] if s["kind"] == "external_stair"]


def clear(x, y, d):
    for ring_ in hull + boxes:
        if in_poly(x, y, ring_):
            return False
        for (x1, y1), (x2, y2) in zip(ring_, ring_[1:] + ring_[:1]):
            l2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
            u = max(0, min(1, ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / l2)) if l2 else 0
            if math.hypot(x - x1 - u * (x2 - x1), y - y1 - u * (y2 - y1)) < d:
                return False
    return True


spots = []
for _ in range(4000):
    x, y = tr.uniform(-16, 88), tr.uniform(-15, 92)
    if clear(x, y, 3.4) and all(math.dist((x, y), q[:2]) > 7.5 for q in spots) and not (30 < x < 55 and 28 < y < 50):
        spots.append((x, y, tr.uniform(0.85, 1.35)))
    if len(spots) == 46:
        break
bat = Batch()
bat.add(tree[1], Matrix.Identity(4))
tob = bat.build("tree_ground", C_FURN, (0, 0, 0))
tme = tob.data
bpy.data.objects.remove(tob)
for i, (x, y, k) in enumerate(spots):
    ob = bpy.data.objects.new(f"gtree_{i}", tme)
    ob.location = P(x, y, -0.13)
    ob.rotation_euler = (0, 0, tr.random() * 6.28)
    ob.parent = GND
    C_FURN.objects.link(ob)
    t = LIFT0 + 0.5 + math.dist((x, y), RC) / 60 * 1.6
    key(ob, "scale", sec(t), (0.001,) * 3, interp="BACK", easing="EASE_OUT")
    key(ob, "scale", sec(t + 0.9), (k, k, k))
    visible(ob, sec(t), END)

# ---------------------------------------------------------------------------------------------
# people: the web app's student (web/src/controls/avatar.js), jointed, walking with planted feet
# ---------------------------------------------------------------------------------------------
class Geo:
    """collects primitives (person frame: x right, y forward, z up) into one mesh"""

    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def _done(self, verts, mat, smooth_=True):
        if mat not in self.mats:
            self.mats.append(mat)
        k = self.mats.index(mat)
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = k
            f.smooth = smooth_

    def ball(self, c, r, mat, seg=20, stretch=0.0, rot=None):
        """ellipsoid; stretch > 0 makes a capsule of that extra length along local z"""
        v = bmesh.ops.create_uvsphere(self.bm, u_segments=seg, v_segments=max(8, seg * 2 // 3), radius=1)["verts"]
        r = r if hasattr(r, "__len__") else (r, r, r)
        for q in v:
            up = 1 if q.co.z > 1e-4 else -1 if q.co.z < -1e-4 else 0
            q.co = Vector((q.co.x * r[0], q.co.y * r[1], q.co.z * r[2] + up * stretch / 2))
            if rot:
                q.co.rotate(Euler(rot))
            q.co += Vector(c)
        self._done(v, mat)

    def limb(self, a, b, ra, rb, mat, seg=18):
        a, b = Vector(a), Vector(b)
        d = b - a
        v = bmesh.ops.create_cone(self.bm, cap_ends=False, segments=seg, radius1=ra, radius2=rb, depth=d.length)["verts"]
        q = Vector((0, 0, 1)).rotation_difference(d)
        for p in v:
            p.co.rotate(q)
            p.co += (a + b) / 2
        self._done(v, mat)
        self.ball(a, ra, mat, seg)
        self.ball(b, rb, mat, seg)

    def box(self, c, size, mat, r=0.02, seg=3, rot=None):
        v = bmesh.ops.create_cube(self.bm, size=1)["verts"]
        for q in v:
            q.co = Vector((q.co.x * size[0], q.co.y * size[1], q.co.z * size[2]))
        edges = list({e for q in v for e in q.link_edges})
        g = bmesh.ops.bevel(self.bm, geom=edges, offset=min(r, min(size) * 0.49), segments=seg, affect="EDGES", profile=0.5)
        v = list({q for f in g["faces"] for q in f.verts} | {q for q in v if q.is_valid})
        for q in v:
            if rot:
                q.co.rotate(Euler(rot))
            q.co += Vector(c)
        self._done(v, mat)

    def torus(self, c, R, r, mat, tilt=0.0):
        n, m = 24, 10
        vs = []
        for i in range(n):
            a = 2 * math.pi * i / n
            for j in range(m):
                b_ = 2 * math.pi * j / m
                q = Vector(((R + r * math.cos(b_)) * math.cos(a), (R + r * math.cos(b_)) * math.sin(a), r * math.sin(b_)))
                q.rotate(Euler((tilt, 0, 0)))
                vs.append(self.bm.verts.new(q + Vector(c)))
        for i in range(n):
            for j in range(m):
                self.bm.faces.new((vs[i * m + j], vs[((i + 1) % n) * m + j], vs[((i + 1) % n) * m + (j + 1) % m], vs[i * m + (j + 1) % m]))
        self._done(vs, mat)

    def mesh(self, name):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me); self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        return me


L1, L2, ANKLE = 0.42, 0.40, 0.08          # thigh, shin, ankle height
HIP_Z, HIP_X = 0.9, 0.095
MS = {k: mat_basic("p_" + k, c, r) for k, (c, r) in {
    "trousers": ("#2b2f3a", 0.8), "shoes": ("#f2f2f2", 0.45), "sole": ("#8a8f96", 0.6), "eyes": ("#1b1410", 0.15), "white": ("#f4f1ec", 0.3),
    "lips": ("#9a5a4a", 0.5), "pack": ("#c9a227", 0.6), "pocket": ("#8f721a", 0.65), "jeans": ("#3c4f6e", 0.85)}.items()}


def person_parts(shirt, skin, hair, bag=True, legs="trousers", long_hair=False):
    """-> {joint: Geo}, every part modelled around its own joint"""
    sh = mat_basic("p_shirt" + shirt, shirt, 0.8)
    sk = mat_basic("p_skin" + skin, skin, 0.5)
    ha = mat_basic("p_hair" + hair, hair, 0.55)
    T = MS[legs]
    g = {}
    h = g["hips"] = Geo()                                        # origin: hip height, centre line
    h.ball((0, 0, 0.03), (0.158, 0.112, 0.125), T, 24)
    t = g["torso"] = Geo()                                       # origin: waist, z = 1.0
    t.ball((0, 0, 0.19), (0.185, 0.128, 0.17), sh, 26, stretch=0.22)
    t.ball((0, 0, 0.375), (0.088, 0.088, 0.088), sh, 20, stretch=0.27, rot=(0, math.pi / 2, 0))
    t.torus((0, -0.012, 0.03), 0.128, 0.032, sh)                 # hem
    t.torus((0, -0.02, 0.475), 0.085, 0.036, sh, 0.22)            # hood
    t.ball((0, -0.095, 0.43), (0.11, 0.06, 0.085), sh)
    t.box((0, 0.126, 0.2), (0.011, 0.012, 0.33), MS["pocket"], 0.004, 1)          # zip
    for sx_ in (-1, 1):
        t.limb((sx_ * 0.035, 0.112, 0.43), (sx_ * 0.04, 0.133, 0.3), 0.006, 0.005, MS["white"], 8)      # drawstrings
    t.limb((0, 0, 0.46), (0, 0.005, 0.56), 0.055, 0.05, sk)       # neck
    if bag:
        t.box((0, -0.2, 0.2), (0.3, 0.15, 0.4), MS["pack"], 0.06, 4)
        t.box((0, -0.285, 0.11), (0.22, 0.06, 0.17), MS["pocket"], 0.028)
        t.torus((0, -0.17, 0.42), 0.035, 0.01, MS["pocket"], math.pi / 2)
        for sx_ in (-0.115, 0.115):
            t.box((sx_, 0.118, 0.27), (0.045, 0.02, 0.27), MS["pocket"], 0.008, 2, (0.12, 0, 0))
            t.box((sx_, -0.01, 0.452), (0.045, 0.15, 0.02), MS["pocket"], 0.008, 2)
    e = g["head"] = Geo()                                        # origin: top of the neck, z = 1.53
    o = 0.115
    e.ball((0, 0, o), (0.112, 0.122, 0.138), sk, 28)
    e.ball((0, 0.032, o - 0.062), (0.078, 0.082, 0.072), sk, 20)  # jaw
    for sx_ in (-1, 1):
        e.ball((sx_ * 0.041, 0.103, o + 0.012), (0.0175, 0.012, 0.0105), MS["white"], 14)
        e.ball((sx_ * 0.040, 0.1125, o + 0.012), (0.0092, 0.0055, 0.0095), MS["eyes"], 12)
        e.box((sx_ * 0.041, 0.115, o + 0.04), (0.04, 0.011, 0.008), ha, 0.004, 2, (0, sx_ * 0.1, -sx_ * 0.3))
        e.ball((sx_ * 0.112, -0.002, o - 0.005), (0.014, 0.022, 0.03), sk, 14)
    e.ball((0, 0.125, o - 0.02), (0.014, 0.02, 0.02), sk, 14)
    e.ball((0, 0.112, o + 0.002), (0.009, 0.014, 0.026), sk, 12)
    e.ball((0, 0.1085, o - 0.064), (0.02, 0.008, 0.006), MS["lips"], 14)
    for sx_ in (-1, 1):                                          # corners up: a light smile
        e.ball((sx_ * 0.021, 0.1045, o - 0.0605), (0.011, 0.007, 0.0045), MS["lips"], 10, rot=(0, -sx_ * 0.4, 0))
    e.ball((0, -0.022, o + 0.03), (0.119, 0.118, 0.122), ha, 28)                 # hair: back and top
    hr = random.Random(hair + shirt)
    for i in range(46):                                          # overlapping tufts, so it is not a cap
        a_ = 2 * math.pi * i * 0.618
        up = 0.12 + 0.86 * i / 45
        front = max(0.0, math.sin(a_))
        up = max(up, 0.62 * front + 0.1)
        rr = math.sqrt(max(0, 1 - up * up))
        c_ = Vector((math.cos(a_) * rr * 0.114, math.sin(a_) * rr * 0.114 - 0.016, o + 0.026 + up * 0.118))
        e.ball(c_, (0.034, 0.03, 0.017), ha, 9, rot=(hr.uniform(-0.3, 0.3) - 0.9 * math.sin(a_) * rr, 0.9 * math.cos(a_) * rr, hr.uniform(0, 3)))
    for i in range(7):                                           # fringe swept to one side
        fx = -0.072 + 0.024 * i
        e.ball((fx, 0.098 - 3.2 * fx * fx, o + 0.087 - 0.10 * abs(fx - 0.03)), (0.026, 0.018, 0.031), ha, 10, rot=(0.35, 0.55, 0))
    if long_hair:
        e.ball((0, -0.075, o - 0.06), (0.105, 0.055, 0.17), ha, 22)
    for sd, sx_ in (("L", -1), ("R", 1)):
        a = g["arm" + sd] = Geo()
        a.limb((0, 0, 0), (0, 0, -0.28), 0.066, 0.05, sh)
        f = g["fore" + sd] = Geo()
        f.limb((0, 0, 0), (0, 0, -0.23), 0.05, 0.039, sh)
        f.torus((0, 0, -0.235), 0.034, 0.011, sh)
        f.ball((0, 0.004, -0.305), (0.026, 0.042, 0.058), sk, 16)
        f.ball((-sx_ * 0.02, 0.036, -0.285), (0.012, 0.014, 0.032), sk, 10, rot=(0.4, 0, 0))
        l = g["thigh" + sd] = Geo()
        l.limb((0, 0, 0), (0, 0, -L1), 0.09, 0.064, T)
        k = g["shin" + sd] = Geo()
        k.limb((0, 0, 0), (0, 0, -L2 + 0.03), 0.064, 0.05, T)
        q = g["foot" + sd] = Geo()                               # origin: ankle; sole at z = -ANKLE
        q.box((0, 0.05, -0.037), (0.095, 0.26, 0.075), MS["shoes"], 0.036, 4)
        q.ball((0, -0.005, 0.0), (0.05, 0.06, 0.05), MS["shoes"], 16)
        q.box((0, 0.05, -0.068), (0.104, 0.275, 0.024), MS["sole"], 0.01, 2)
    return g


JOINTS = {"hips": (None, (0, 0, 0)), "torso": ("hips", (0, 0, 0.1)), "head": ("torso", (0, 0, 0.53)),
          "armL": ("torso", (-0.225, 0, 0.375)), "armR": ("torso", (0.225, 0, 0.375)), "foreL": ("armL", (0, 0, -0.28)),
          "foreR": ("armR", (0, 0, -0.28)), "thighL": ("hips", (-HIP_X, 0, 0)), "thighR": ("hips", (HIP_X, 0, 0)),
          "shinL": ("thighL", (0, 0, -L1)), "shinR": ("thighR", (0, 0, -L1)), "footL": ("shinL", (0, 0, -L2)), "footR": ("shinR", (0, 0, -L2))}


def make_person(prefix, *a, **k):
    parts = person_parts(*a, **k)
    root = bpy.data.objects.new(prefix + "root", None)
    C_PEOPLE.objects.link(root)
    p = {"root": root}
    for j, (par, off) in JOINTS.items():
        ob = bpy.data.objects.new(prefix + j, parts[j].mesh(prefix + j))
        ob.parent = p[par] if par else root
        ob.location = off
        C_PEOPLE.objects.link(ob)
        p[j] = ob
    return p


CYCLE, STANCE = 1.10, 0.60                 # metres per full stride, share of the cycle a foot is planted
BALL_Y, HEEL_Y = 0.182, -0.083            # pivots of the shoe (toe, heel), from the ankle


def foot_state(ph):
    """ankle (forward, height) relative to the body centre over the ground, and the foot's pitch"""
    half = CYCLE * STANCE / 2

    def planted(q):
        y = half - q * CYCLE                      # moves back exactly as fast as the body moves on
        pit = 0.0
        ay, az = y, ANKLE
        if q < 0.09:                              # heel strike: roll down over the heel
            pit = 0.30 * (1 - q / 0.09)
            c, s_ = math.cos(pit), math.sin(pit)
            ay, az = y + HEEL_Y + (-HEEL_Y * c - ANKLE * s_), (-HEEL_Y * s_ + ANKLE * c)
        elif q > 0.36:                            # push off: the heel lifts, the toe stays down
            pit = -0.62 * ((q - 0.36) / (STANCE - 0.36)) ** 1.4
            c, s_ = math.cos(pit), math.sin(pit)
            ay, az = y + BALL_Y + (-BALL_Y * c - ANKLE * s_), (-BALL_Y * s_ + ANKLE * c)
        return ay, az, pit

    if ph <= STANCE:
        return planted(ph)
    u = (ph - STANCE) / (1 - STANCE)
    a, b = planted(STANCE), planted(0.0)
    k = smooth(u)
    return lerp(a[0], b[0], k), lerp(a[1], b[1], k) + 0.06 * math.sin(math.pi * u) ** 0.7, lerp(a[2], b[2], smooth(u * 1.15))


def hip_table(n=120):
    """hip height over the cycle: as high as the planted legs can reach (so feet never lift or slide), smoothed"""
    reach = L1 + L2 - 0.012
    lim = []
    for i in range(n):
        h = 9.0
        for off in (0.0, 0.5):
            q = (i / n + off) % 1.0
            fy, fz, _ = foot_state(q)
            if q <= STANCE:
                h = min(h, fz + math.sqrt(reach * reach - fy * fy))
        lim.append(h)
    k = 9                                                      # erode, then average: stays under the limit
    low = [min(lim[(i + j) % n] for j in range(-k, k + 1)) for i in range(n)]
    return [sum(low[(i + j) % n] for j in range(-k, k + 1)) / (2 * k + 1) for i in range(n)]


def ik(dy, dz):
    d = min(math.hypot(dy, dz), L1 + L2 - 0.004)
    hip = math.atan2(dy, -dz) + math.acos(max(-1, min(1, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d))))
    knee = -(math.pi - math.acos(max(-1, min(1, (L1 * L1 + L2 * L2 - d * d) / (2 * L1 * L2)))))
    return hip, knee


HIPS = hip_table()
print("hip height", round(min(HIPS), 3), "-", round(max(HIPS), 3))


def walk(p, a, b, t0, t1, speed=1.3, look=(), phase=0.0):
    """walk p in a straight line from a toward b between t0 and t1 (data meters, seconds)"""
    f0, f1 = max(1, sec(t0)), min(END, sec(t1))
    d = Vector((b[0] - a[0], b[1] - a[1])); d.normalize()
    p["root"].rotation_euler = (0, 0, math.atan2(-d.x, d.y))
    tr = {k: [] for k in ("root", "hips", "hipr", "torso", "head", "armL", "armR", "foreL", "foreR", "thighL", "thighR", "shinL", "shinR",
                          "footL", "footR")}
    looks = [(t0, 0, 0)] + sorted(look) + [(t1 + 9, 0, 0)]
    for f in range(f0, f1 + 1):
        t = (f - 1) / FPS
        s_ = (t - t0) * speed
        ph = (s_ / CYCLE + phase) % 1.0
        tr["root"].append(P(a[0] + d.x * s_, a[1] + d.y * s_, 0.05))
        w = 2 * math.pi * ph
        # lowest just after each heel strike, highest over the planted leg
        u_ = ph * len(HIPS)
        hz = lerp(HIPS[int(u_) % len(HIPS)], HIPS[(int(u_) + 1) % len(HIPS)], u_ % 1)
        tr["hips"].append((0.016 * math.sin(w - 0.3) * -1, 0, hz))
        for sd, off in (("L", 0.0), ("R", 0.5)):
            fy, fz, pit = foot_state((ph + off) % 1.0)
            hip, knee = ik(fy, fz - hz)
            tr["thigh" + sd].append((hip, 0, 0))
            tr["shin" + sd].append((knee, 0, 0))
            tr["foot" + sd].append((pit - hip - knee, 0, 0))
        sw = math.cos(w)                          # +1 when the left foot is in front
        tr["hipr"].append((0, 0, 0))
        tr["torso"].append((-0.045, 0.02 * math.sin(w), 0.09 * sw))
        for sd, sg, sx_ in (("L", -1, -1), ("R", 1, 1)):
            q = sg * sw
            tr["arm" + sd].append((0.42 * q + 0.02, -sx_ * 0.09, 0))
            tr["fore" + sd].append((0.32 + 0.22 * max(0, q), 0, 0))
        yaw = pit = 0.0
        for (ta, ya, pa), (tb, yb, pb) in zip(looks[:-1], looks[1:]):
            if ta <= t <= tb:
                k = smooth((t - ta) / max(0.2, min(0.9, tb - ta)))
                yaw, pit = lerp(ya, yb, k), lerp(pa, pb, k)
        tr["head"].append((pit + 0.045, 0, yaw - 0.09 * sw))
    bake(p["root"], "location", f0, tr.pop("root"))
    bake(p["hips"], "location", f0, tr.pop("hips"))
    tr.pop("hipr")
    for j, rows in tr.items():
        bake(p[j], "rotation_euler", f0, rows)
    for j in JOINTS:
        visible(p[j], f0, f1)


HERO_ARGS = ("#a8192e", "#c99a76", "#1d1a18")
HEAD_ON = {}


def track_y(x0, y0, x1, y1, t0, v):
    """straight walk: position at time t"""
    L = math.dist((x0, y0), (x1, y1))
    return lambda t: (x0 + (x1 - x0) / L * v * (t - t0), y0 + (y1 - y0) / L * v * (t - t0))


V = 1.28
F1 = 1 / FPS
# shot 1: out of Building A.  shot 2: across the rotunda.  shot 3: into Building B
W1 = (42.1, 19.7, 42.36, 38.1, T["walk"], T["rotunda"] - F1)
W2 = (42.17, 33.9, 42.6, 44.2, T["rotunda"], T["enter"] - F1)
W3 = (42.6, 50.0, 42.34, 74.0, T["enter"], T["hero"] + 8.5)
WALKS = [(W1, [(T["walk"] + 2.6, 0.45, 0.02), (T["walk"] + 3.7, 0, 0)]),
         (W2, [(T["rotunda"] + 0.5, 0.75, 0.0), (T["rotunda"] + 1.7, -0.8, 0.03), (T["rotunda"] + 3.2, 0.15, 0.1), (T["rotunda"] + 4.0, 0, 0)]),
         (W3, [(T["enter"] + 0.9, -0.5, 0.0), (T["enter"] + 1.9, 0.1, 0.12), (T["enter"] + 3.0, 0, 0)])]
for i, (w, looks) in enumerate(WALKS):
    walk(make_person(f"hero{i}_", *HERO_ARGS), w[:2], w[2:4], w[4], w[5], V, look=looks)
HPOS = [track_y(*w[:4], w[4], V) for w, _ in WALKS]
EXTRA = [
    (("#2f6fb6", "#e0b48f", "#3a2417"), {"legs": "jeans", "long_hair": True}, (41.55, 30.6), (41.5, 12), T["walk"], T["rotunda"], 1.2, 0.3),
    (("#3f8f5a", "#8d5f41", "#14110f"), {"legs": "jeans"}, (42.7, 25.4), (43.0, 60), T["walk"], T["rotunda"], 1.2, 0.1),
    (("#d08a2e", "#c08a63", "#1d1a18"), {}, (42.9, 27.0), (42.8, 20), T["rotunda"], T["enter"], 1.25, 0.5),
    (("#6a4c93", "#d2a47c", "#5a3a22"), {"bag": False, "long_hair": True}, (41.5, 29.0), (41.95, 60), T["rotunda"], T["enter"], 1.15, 0.2),
    (("#e8e2d6", "#d2a47c", "#5a3a22"), {"bag": False, "long_hair": True}, (42.1, 47.0), (42.05, 60), T["enter"], T["hero"] + 3.0, 1.15, 0.7),
    (("#2f6fb6", "#8d5f41", "#14110f"), {"legs": "jeans"}, (47.0, 59.2), (30, 59.2), T["enter"] + 1.0, T["hero"] + 6.0, 1.25, 0.4),
    (("#3f8f5a", "#e0b48f", "#3a2417"), {"long_hair": True}, (37.5, 60.9), (56, 60.9), T["enter"] + 0.6, T["hero"] + 6.0, 1.2, 0.0),
]
for i, (args, kw, a, b, t0, t1, v, ph) in enumerate(EXTRA):
    walk(make_person(f"ex{i}_", *args, **kw), a, b, t0, t1 - F1, v, phase=ph)


def seated(name, *args, **kw):
    """one static mesh of a student sitting in a hall seat (origin: seat origin on the tier)"""
    parts = person_parts(*args, bag=False, **kw)
    pose = {"hips": (0, 0, 0), "torso": (0.05, 0, 0), "head": (-0.12 + 0.1 * rng.random(), 0, 0.3 * (rng.random() - 0.5)),
            "armL": (0.12, 0.1, 0), "armR": (0.35, -0.1, 0), "foreL": (0.95, 0, 0), "foreR": (1.15, 0, 0),
            "thighL": (1.5, 0, 0), "thighR": (1.5, 0, 0), "shinL": (-1.5, 0, 0), "shinR": (-1.62, 0, 0), "footL": (0, 0, 0), "footR": (0.1, 0, 0)}
    mw, bm, mats = {}, bmesh.new(), []
    for j, (par, off) in JOINTS.items():
        loc = Matrix.Translation(Vector(off) if par else Vector((0, -0.09, 0.565)))
        mw[j] = (mw[par] if par else Matrix()) @ loc @ Euler(pose[j]).to_matrix().to_4x4()
        me = parts[j].mesh("tmp")
        remap = []
        for m in me.materials:
            if m not in mats:
                mats.append(m)
            remap.append(mats.index(m))
        idx = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", idx)
        me.polygons.foreach_set("material_index", np.array(remap, dtype=np.int32)[idx])
        me.transform(mw[j])
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    return me


SEATED = [seated("sit0", "#2f6fb6", "#e0b48f", "#3a2417", long_hair=True), seated("sit1", "#3f8f5a", "#8d5f41", "#14110f", legs="jeans"),
          seated("sit2", "#6a4c93", "#c99a76", "#1d1a18")]
bi = 0
for f in DATA["furniture"]:
    if f["type"] == "bench" and f["space"] == "Rotunda":
        for off in ((-0.38,) if bi % 3 == 1 else (0.36,) if bi % 3 == 2 else (-0.4, 0.4)):
            ob = bpy.data.objects.new(f"sit_{bi}_{off}", SEATED[(bi + (off > 0)) % 3])
            M = Matrix.Rotation(f["rot"], 3, "Z") @ Vector((off, 0.06, 0))
            ob.location = P(*f["pos"], -0.02) + M
            ob.rotation_euler = (0, 0, f["rot"])
            C_PEOPLE.objects.link(ob)
            visible(ob, sec(T["walk"]), END)
        bi += 1

# ---------------------------------------------------------------------------------------------
# the walking network, the route, the evacuation
# ---------------------------------------------------------------------------------------------
def flash(name, color, strength, keys, blended=True):
    m = glow_mat(name, color, strength, 0.0, blended=blended)
    amount(m, keys)
    return m


T_NET = T["network"]
E3 = DATA["network"]["edges"]
m_net3 = flash("net3", "#ffc23a", 5.0, [(T_NET, 1.0), (T["route"] - 0.1, 1.0), (T["route"] + 0.5, 0.3), (T["evac"] - 0.2, 0.3), (T["evac"] + 0.3, 0.0)])
for b, t0 in (("A", T_NET + 0.1), ("B", T_NET + 0.1), ("link", T_NET + 1.0)):
    ed = [e for e in E3 if (e in ST.E_OWN and N[e["a"]]["building"] == b) or (b == "link" and e not in ST.E_OWN)]
    ob = curve_obj("net3_" + b, [((N[e["a"]]["pos"], N[e["b"]]["pos"]), False) for e in ed], m_net3, 0.12, 0.16, squash=0.5)
    draw(ob, t0, t0 + 1.0)
    visible(ob, sec(t0), sec(T["evac"] + 0.3))
parts = []
for n in N.values():
    r = 0.42 if n["type"] in ("Exit", "Stair Entry") else 0.24
    parts.append(prism([(n["pos"][0] + r * math.cos(a), n["pos"][1] + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)], [], 0.2, 0.3))
ob = make("net3_nodes", parts, [flash("net3_pt", "#fff2cf", 5.0, [(T_NET + 0.8, 0.0), (T_NET + 1.3, 1.0), (T["route"], 1.0), (T["route"] + 0.5, 0.0)])], C_FX)
visible(ob, sec(T_NET + 0.8), sec(T["route"] + 0.5))

ROUTE = ST.ROUTE
cum = [0.0]
for a, b in zip(ROUTE[:-1], ROUTE[1:]):
    cum.append(cum[-1] + math.dist(a, b))


def on_route(s_):
    s_ = max(0.0, min(cum[-1], s_))
    i = min(max(j for j in range(len(cum)) if cum[j] <= s_), len(ROUTE) - 2)
    k = (s_ - cum[i]) / max(1e-6, cum[i + 1] - cum[i])
    return lerp(ROUTE[i][0], ROUTE[i + 1][0], k), lerp(ROUTE[i][1], ROUTE[i + 1][1], k)


RT0, RT1 = T["route"] + 0.4, T["route"] + 4.0
RF0, RF1 = sec(RT0), sec(T["evac"] + 0.35)


def route_prog(t):
    u = max(0.0, min(1.0, (t - RT0) / (RT1 - RT0)))
    return 0.5 * u + 0.5 * smooth(u)


prog = [route_prog((f - 1) / FPS) for f in range(RF0, sec(RT1) + 1)]
M_ROUTE = flash("route", "#18ff74", 7.0, [(RT0, 1.0), (T["evac"] - 0.15, 1.0), (T["evac"] + 0.3, 0.0)])
M_HALO = flash("route_halo", "#18ff74", 1.6, [(RT0, 0.32), (T["evac"] - 0.15, 0.32), (T["evac"] + 0.3, 0.0)])
for nm, m, dep_, z, sq in (("route_halo", M_HALO, 0.55, 0.10, 0.1), ("route_core", M_ROUTE, 0.15, 0.22, 0.5)):
    ob = curve_obj(nm, [(ROUTE, False)], m, dep_, z, squash=sq)
    bake(ob.data, "bevel_factor_end", RF0, [max(0.0005, v) for v in prog])
    visible(ob, RF0, RF1)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=0.34)
sph = bpy.data.meshes.new("spark"); bm.to_mesh(sph); bm.free()
sph.materials.append(mat_basic("spark", "#000000", emit="#c8ffe0", strength=22))
spark = bpy.data.objects.new("route_spark", sph)
C_FX.objects.link(spark)
bake(spark, "location", RF0, [P(*on_route(v * cum[-1]), 0.4) for v in prog])
visible(spark, RF0, sec(RT1))
gl = bpy.data.lights.new("route_light", "POINT"); gl.color = hex_rgb("#30ff88"); gl.energy = 110; gl.shadow_soft_size = 0.4; gl.use_shadow = False
glo = bpy.data.objects.new("route_light", gl)
C_FX.objects.link(glo)
bake(glo, "location", RF0, [P(*on_route(v * cum[-1]), 1.1) for v in prog])
visible(glo, RF0, sec(T["evac"]))

# pillars of light and rings ------------------------------------------------------------------
bm = bmesh.new()
NR = 64
inner = [bm.verts.new((math.cos(a) * 0.93, math.sin(a) * 0.93, 0)) for a in np.linspace(0, 2 * math.pi, NR, endpoint=False)]
outer = [bm.verts.new((math.cos(a), math.sin(a), 0)) for a in np.linspace(0, 2 * math.pi, NR, endpoint=False)]
for i in range(NR):
    bm.faces.new((inner[i], outer[i], outer[(i + 1) % NR], inner[(i + 1) % NR]))
RING = bpy.data.meshes.new("ring"); bm.to_mesh(RING); bm.free()
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=28, radius1=0.6, radius2=0.6, depth=1.0)
bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 0.5))
PIL = bpy.data.meshes.new("pillar"); bm.to_mesh(PIL); bm.free()


def pillar_mat(name, color):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    tc = nt.nodes.new("ShaderNodeTexCoord"); xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], xyz.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (*hex_rgb(color), 1); em.inputs["Strength"].default_value = 3.4
    tr_ = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
    fall = math_node(nt, "SUBTRACT", 1.0, xyz.outputs["Z"], clamp=True)
    nt.links.new(math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", fall, fall), 0.6), mx.inputs[0])
    nt.links.new(tr_.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.surface_render_method = "BLENDED"
    return m


GO, STOP, TURN = "#18ff74", "#ff2a1c", "#ffb020"
M_PIL = {c: pillar_mat("pillar_" + c, c) for c in (GO, STOP)}
M_RING = {c: mat_basic("ringm_" + c, "#000000", emit=c, strength=7) for c in (GO, STOP, "#ffd24a")}


def beacon(name, pos, color, t0, t1, height=7.0, rings=2, size=1.0):
    f0, f1 = sec(t0), sec(t1)
    pm = PIL.copy(); pm.materials.append(M_PIL[color])
    ob = bpy.data.objects.new(name, pm)
    ob.location = P(*pos, 0.06)
    C_FX.objects.link(ob)
    out_ = lambda i: min(1.0, (f1 - f0 - i) / 8)                       # noqa: E731
    bake(ob, "scale", f0, [(size, size, max(0.01, height * (1 - math.exp(-5 * i / FPS)) * out_(i))) for i in range(f1 - f0 + 1)])
    visible(ob, f0, f1)
    rm = RING.copy(); rm.materials.append(M_RING[color])
    for k in range(rings):
        ob = bpy.data.objects.new(f"{name}_ring{k}", rm)
        ob.location = P(*pos, 0.34 + 0.02 * k)
        C_FX.objects.link(ob)
        rows = []
        for i in range(f1 - f0 + 1):
            u = ((i / FPS) / 1.2 + k * 0.5) % 1.0
            r = (0.7 + 2.4 * u) * size
            rows.append((r, r, 1))
        bake(ob, "scale", f0, rows)
        visible(ob, f0, f1)


beacon("route_start", ROUTE[0], GO, RT0 - 0.35, T["evac"], 4.5)
beacon("route_goal", ROUTE[-1], GO, RT1 - 0.05, T["evac"] + 0.1, 8.0)
for w in ST.WAYS:
    t1 = ST.T_BLOCK if w == ST.CLOSED else T["walk"] - F1
    beacon("way_" + w, N[w]["pos"], GO, T["evac"] + 0.15, t1, 6.5, 2 if w == ST.CLOSED else 1)
beacon("closed", N[ST.CLOSED]["pos"], STOP, ST.T_BLOCK, T["walk"] - F1, 9.0, 2, 1.5)
# a barrier across the closed stair
gate = ST.DOOR[ST.CLOSED]
gx, gy = gate["pos"]
gd = Vector(gate["dir"]).normalized()
gw = gate["width"] / 2
gn = Vector((-gd.y, gd.x)) * 0.05
bars = [prism([(gx - gd.x * gw - gn.x, gy - gd.y * gw - gn.y), (gx + gd.x * gw - gn.x, gy + gd.y * gw - gn.y),
               (gx + gd.x * gw + gn.x, gy + gd.y * gw + gn.y), (gx - gd.x * gw + gn.x, gy - gd.y * gw + gn.y)], [], z, z + 0.24) for z in (0.45, 0.95, 1.45)]
ob = make("barrier", bars, [mat_basic("barrier", "#ff2a1c", 0.5, emit="#ff2a1c", strength=5)], C_FX)
rise(ob, ST.T_BLOCK - 0.05, 0.25)
visible(ob, sec(ST.T_BLOCK) - 1, sec(T["walk"]) - 1)

T_EV = T["evac"]
pos_ = lambda e: (N[e[0]]["pos"], N[e[1]]["pos"])                       # noqa: E731
m = flash("evac_lines", GO, 2.6, [(T_EV + 0.1, 0.0), (T_EV + 0.5, 0.8), (T["blocked"], 0.8), (T["blocked"] + 0.6, 0.35), (T["walk"], 0.35)])
ob = curve_obj("evac_lines", [(pos_(e), False) for e in ST.EVAC_EDGES], m, 0.13, 0.14, squash=0.4)
visible(ob, sec(T_EV + 0.1), sec(T["walk"]) - 1)
m = flash("old_lines", STOP, 6.0, [(ST.T_BLOCK, 0.0), (ST.T_BLOCK + 0.1, 1.0), (ST.T_BLOCK + 0.8, 0.9), (ST.T_BLOCK + 1.5, 0.0)])
ob = curve_obj("old_lines", [(pos_(e), False) for e in ST.OLD_EDGES], m, 0.17, 0.2, squash=0.4)
visible(ob, sec(ST.T_BLOCK), sec(ST.T_BLOCK + 1.5))
m = flash("new_lines", TURN, 5.0, [(ST.T_BLOCK + 0.5, 1.0), (T["walk"], 1.0)])
ob = curve_obj("new_lines", [([N[n]["pos"] for n in ids], False) for ids in ST.NEW_PATHS], m, 0.17, 0.24, squash=0.4)
draw(ob, ST.T_BLOCK + 0.5, ST.T_BLOCK + 2.2)
visible(ob, sec(ST.T_BLOCK + 0.5), sec(T["walk"]) - 1)

# the people of the simulation: simple figures, coloured by state
bm = bmesh.new()
v = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.34, radius2=0.17, depth=1.15)["verts"]
bmesh.ops.translate(bm, verts=v, vec=(0, 0, 0.62))
v = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.27)["verts"]
bmesh.ops.translate(bm, verts=v, vec=(0, 0, 1.42))
for f in bm.faces:
    f.smooth = True
PAWN = bpy.data.meshes.new("pawn"); bm.to_mesh(PAWN); bm.free()
pm = mat_basic("pawn", "#ffffff", 0.5)
nt = pm.node_tree
oi = nt.nodes.new("ShaderNodeObjectInfo")
nt.links.new(oi.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
nt.links.new(oi.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Emission Color"])
nt.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.1
PAWN.materials.append(pm)
C_GO, C_STOP, C_TURN = ((*hex_rgb(c), 1) for c in ("#d9ffe6", "#ff3020", "#ffc04a"))
for i, (tr_, kind) in enumerate(ST.agents()):
    ob = bpy.data.objects.new(f"agent_{i}", PAWN)
    C_FX.objects.link(ob)
    ob.color = C_GO
    end = min(tr_[-1][0], T["walk"] - F1)
    f0, f1 = sec(tr_[0][0] - 0.3), sec(end)
    rows = []
    for f in range(f0, f1 + 1):
        p, _ = ST.cut_at(tr_, max(tr_[0][0], (f - 1) / FPS))
        rows.append(P(*(p or tr_[-1][1:]), 0.05 + 0.07 * abs(math.sin(f * 0.9 + i))))
    bake(ob, "location", f0, rows)
    if kind == "turn":
        for t, c in ((ST.T_BLOCK, C_GO), (ST.T_BLOCK + 0.1, C_STOP), (ST.T_BLOCK + 0.5, C_STOP), (ST.T_BLOCK + 0.8, C_TURN)):
            key(ob, "color", sec(t), c)
    ob.scale = (1.5,) * 3 if kind == "go" else (1.15,) * 3            # readable from high above
    visible(ob, f0, f1)

# the outline of the links glows when they join the buildings
m = flash("link_glow", "#ffd070", 6.0, [(ST.T_BRIDGES + 1.2, 0.0), (ST.T_BRIDGES + 1.6, 1.0), (T["network"] - 0.6, 1.0), (T["network"] + 0.6, 0.0)])
for z, t in (("centre", ST.T_BRIDGES + 1.2), ("west", ST.T_WEST + 1.2), ("east", ST.T_EAST + 1.1)):
    ob = curve_obj("link_glow_" + z, [(s["outer"], True) for s in DATA["spaces"] if s["building"] == "link" and zone("link", *s["label"]) == z], m, 0.09, 0.12, squash=0.5)
    draw(ob, t, t + 0.8)
    visible(ob, sec(t), sec(T["network"] + 0.6))

# ---------------------------------------------------------------------------------------------
# camera: every frame computed, then baked
# ---------------------------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("cam")
cam_data.clip_start, cam_data.clip_end = 0.05, 2500
CAM = bpy.data.objects.new("cam", cam_data)
CAM.rotation_mode = "QUATERNION"
C_FX.objects.link(CAM)
S.camera = CAM


def spline(keys, t, first=None, last=None):
    """cubic Hermite through (t, v0, v1, ...), monotone tangents; first / last = given end velocities"""
    if t <= keys[0][0]:
        return keys[0][1:]
    if t >= keys[-1][0]:
        return keys[-1][1:]
    i = max(j for j in range(len(keys)) if keys[j][0] <= t)
    a, b = keys[i], keys[i + 1]
    h = b[0] - a[0]
    u = (t - a[0]) / h

    def tan(j, c):
        if j == 0 and first:
            return first[c - 1]
        if j == len(keys) - 1 and last:
            return last[c - 1]
        if j == 0:
            return (keys[1][c] - keys[0][c]) / (keys[1][0] - keys[0][0])
        if j == len(keys) - 1:
            return (keys[j][c] - keys[j - 1][c]) / (keys[j][0] - keys[j - 1][0])
        l = (keys[j][c] - keys[j - 1][c]) / (keys[j][0] - keys[j - 1][0])
        r = (keys[j + 1][c] - keys[j][c]) / (keys[j + 1][0] - keys[j][0])
        return 0.0 if l * r <= 0 else 2 * l * r / (l + r)          # monotone: no wobble between keys
    out = []
    for c in range(1, len(a)):
        m0, m1 = tan(i, c) * h, tan(i + 1, c) * h
        u2, u3 = u * u, u * u * u
        out.append((2 * u3 - 3 * u2 + 1) * a[c] + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * b[c] + (u3 - u2) * m1)
    return tuple(out)


# one unbroken move from the plaques to the evacuation: (t, target x, y, z, distance, azimuth, elevation, lens)
px, py = PAIR
ORB = [(0.0, px, py, 0, 104, -90, 90, 28), (4.8, px, py - 2, 0, 127, -90, 90, 28), (9.7, px, py - 2, 0, 126, -90, 90, 28),
       (10.55, 61, 24, 0, 134, -90, 90, 28), (11.45, 35.6, 35.6, 0, 131, -90, 90, 28), (12.2, 35.6, 35.6, 0, 126, -89, 84, 28), (14.4, 36, 28, 0, 88, -76, 52, 27),
       (16.4, 36.5, 28, 0.5, 74, -58, 37, 26), (18.6, 37, 38, 0.5, 78, -34, 33, 26), (21.0, 39, 41, 0.5, 78, -10, 26, 26),
       (23.0, 42, 40, -1.0, 62, 6, 18, 26), (25.2, 42.4, 38.2, -0.5, 46, -3, 26, 26), (27.4, 42, 38, -0.5, 53, -24, 34, 26),
       (29.0, 38, 37, 0, 78, -56, 46, 26), (30.7, 36, 35, 0, 104, -80, 55, 26),
       (31.9, 40.4, 17, 0, 50, -92, 47, 26), (33.0, 42, 33, 0, 46, -98, 46, 26), (34.1, 38, 54, 0, 45, -95, 48, 26), (35.3, 22, 60.5, 0, 42, -88, 50, 26),
       (37.2, 35.4, 34, 0, 112, -84, 60, 26), (40.2, 36, 34.5, 0, 105, -79, 58, 26), (41.7, 43, 62, 0, 46, -80, 52, 26), (45.7, 41.5, 62.5, 0, 43, -70, 49, 26)]


def orbit_pose(t):
    x_, y_, z_, d, az, el, ln = spline(ORB, t)
    q = Euler((math.pi / 2 - math.radians(el), 0, math.radians(az) + math.pi / 2)).to_quaternion()      # exact at 90 degrees too
    a, e_ = math.radians(az), math.radians(el)
    return P(x_, y_, z_) + Vector((math.cos(e_) * math.cos(a), math.cos(e_) * math.sin(a), math.sin(e_))) * d, q, ln


def look(eye, at, roll=0.0):
    return (Vector(at) - Vector(eye)).to_track_quat("-Z", "Y") @ Euler((0, 0, roll)).to_quaternion()


# around the student: (t, angle from behind (deg, over his left side), distance, height, look height, look-ahead, lens)
ARC1 = [(T["walk"], 10, 4.6, 2.05, 1.35, 3.0, 22), (T["walk"] + 2.4, -8, 3.9, 1.85, 1.4, 3.0, 23), (T["rotunda"], -14, 3.3, 1.7, 1.45, 3.2, 24)]
ARC2 = [(T["rotunda"], 146, 3.35, 1.45, 0.98, 0.0, 25), (T["rotunda"] + 1.8, 108, 3.6, 1.5, 1.0, 0.0, 24), (T["rotunda"] + 3.5, 54, 3.9, 1.75, 1.05, 0.9, 23),
        (T["enter"], 22, 4.1, 1.95, 1.2, 2.0, 23)]


def arc_pose(keys, pos, t):
    a, d, h, lh, ah, ln = spline(keys, t)
    x_, y_ = pos(t)
    a = math.radians(a)                                  # he walks north: behind him is south, his left is west
    eye = P(x_ - math.sin(a) * d, y_ - math.cos(a) * d, h)
    return eye, look(eye, P(x_, y_ + ah, lh)), ln


hz = HPOS[2](T["hero"])
# shot 3: he comes toward us into B, the camera climbs out through the open roof and shows everything
RISE = [(T["enter"], 41.75, 55.6, 1.5, 42.6, 50.0, 1.35, 0, 28), (T["hero"] - 0.6, 41.9, 56.7, 1.55, 42.6, 51.8, 1.3, 0, 27),
        (T["hero"] + 0.6, 42.1, 58.6, 2.9, 42.6, 53.6, 1.1, 0, 25), (T["hero"] + 1.8, 42.8, 63.5, 9.0, 42.5, 52.0, 0.4, 0, 24),
        (T["hero"] + 3.4, 45.5, 77, 22, 41.8, 46.0, 0, 0, 24), (T["hero"] + 5.4, 50, 98, 34, 38.5, 40.0, 0.5, 0, 25),
        (T["end"], 54, 132, 45.0, 36.6, 38.0, 6.0, 0, 26), (T["end"] + 1.6, 53, 138, 45.0, 36.2, 38.0, 9.5, 0, 26), (ST.END_T, 42, 141, 44.0, 35.6, 38, 9.5, 0, 26)]


def cam_pose(t):
    e_ = 1e-4
    if t < T["walk"] - e_:
        p, q, ln = orbit_pose(t)
    elif t < T["rotunda"] - e_:
        p, q, ln = arc_pose(ARC1, HPOS[0], t)
    elif t < T["enter"] - e_:
        p, q, ln = arc_pose(ARC2, HPOS[1], t)
    else:
        ex_, ey, ez, ax, ay, az, roll, ln = spline(RISE, t)
        p = P(ex_, ey, ez)
        q = look(p, P(ax, ay, az), math.radians(roll))
    if T["walk"] - e_ < t < T["hero"] + 1:                             # a breath of hand-held in the walking shots
        h = 0.0035
        q = q @ Euler((h * math.sin(t * 5.1), h * math.sin(t * 3.7 + 1), 0)).to_quaternion()
    return p, q, ln


poses = [cam_pose((f - 1) / FPS) for f in range(1, END + 1)]
quats = [p[1].normalized() for p in poses]
for i in range(1, END):
    if quats[i].dot(quats[i - 1]) < 0:
        quats[i].negate()
bake(CAM, "location", 1, [p[0] for p in poses])
bake(CAM, "rotation_quaternion", 1, quats)
bake(cam_data, "lens", 1, [p[2] for p in poses])

# is the camera ever inside a wall, or too close to one? -----------------------------------------------
solid = [(w["outer"], w["base"], w["height"]) for w in DATA["walls"]] + [(g["outer"], g.get("base", 0), g["height"]) for g in DATA["glass"]]
for f_ in DATA["furniture"]:
    if f_["type"] in ("hanging_sign", "lantern_post", "planter", "lantern", "bench", "plant"):
        dim = DATA["furnitureTypes"][f_["type"]]
        w_, d_ = (f_.get("size") or [dim["w"], dim["d"]])[:2]
        c_, s_ = math.cos(f_["rot"]), math.sin(f_["rot"])
        solid.append(([(f_["pos"][0] + a * c_ - b * s_, f_["pos"][1] + a * s_ + b * c_) for a, b in ((-w_ / 2, -d_ / 2), (w_ / 2, -d_ / 2), (w_ / 2, d_ / 2), (-w_ / 2, d_ / 2))],
                      f_["z"], f_["z"] + dim["h"]))


def ring_dist(x, y, r):
    if in_poly(x, y, r):
        return 0.0
    out_ = 9e9
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        l2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
        u = max(0, min(1, ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / l2)) if l2 else 0
        out_ = min(out_, math.hypot(x - x1 - u * (x2 - x1), y - y1 - u * (y2 - y1)))
    return out_


def nearest(x, y, z):
    return min((math.hypot(ring_dist(x, y, r), max(0, lo - z, z - hi)) for r, lo, hi in solid
                if abs(r[0][0] - x) < 25 and abs(r[0][1] - y) < 25), default=99.0)


worst = {}
for i, (p, _, _) in enumerate(poses):
    if p.z < 8:
        d_ = nearest(p.x + CX, p.y + CY, p.z - 0.05)
        k_ = "enter" if i / FPS >= T["enter"] else "rotunda" if i / FPS >= T["rotunda"] else "walk"
        worst[k_] = min(worst.get(k_, (99, 0)), (round(d_, 2), i + 1))
print("CAMERA CLEARANCE (m, frame):", worst)
for nm, pos, a, b in (("walk", HPOS[0], T["walk"], T["rotunda"]), ("rotunda", HPOS[1], T["rotunda"], T["enter"]), ("enter", HPOS[2], T["enter"], T["hero"] + 8)):
    print("STUDENT CLEARANCE", nm, min((round(nearest(*pos(t), 1.0), 2), round(t, 1)) for t in np.arange(a, b, 0.1)))

for i, (_, _, a, b, t0, t1, v, _) in enumerate(EXTRA):
    q = track_y(*a, *b, t0, v)
    print("EXTRA CLEARANCE", i, min((round(nearest(*q(t), 1.0), 2), round(t, 1)) for t in np.arange(t0, t1, 0.2)))

# ---------------------------------------------------------------------------------------------
# light: night over the maps, sunrise while the walls grow, day for the links, dusk for the
# analysis, warm evening for the walk, blue hour with the lights on at the end
# ---------------------------------------------------------------------------------------------
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.angle = math.radians(1.2)
SUN = bpy.data.objects.new("sun", sun_d)
C_FX.objects.link(SUN)
W_, H_ = T["walk"], T["hero"]
# (t, sun azimuth (where it stands), elevation, energy, colour, horizon, zenith, sky strength)
LIGHT = [(0, 200, 16, 0.0, "#ffb070", "#0b0d18", "#04050c", 0.35), (11.8, 200, 12, 0.0, "#ffb070", "#0b0d18", "#04050c", 0.35),
         (12.8, 200, 10, 2.0, "#ff9a58", "#8a5a5a", "#1c2650", 0.45), (14.2, 200, 12, 8.0, "#ffa566", "#f2a878", "#4467a6", 0.9),
         (17.0, 203, 20, 11.0, "#ffbe84", "#ffc896", "#4a7cc0", 1.1), (21.5, 208, 32, 10.0, "#ffd6a4", "#ffdcb4", "#3f86d8", 1.15),
         (26.5, 214, 30, 10.0, "#ffd2a0", "#ffd8ac", "#3f84d4", 1.1),
         (28.8, 220, 16, 5.0, "#ff9f68", "#b9788a", "#2a3a80", 0.7), (30.6, 224, 26, 3.4, "#8ea4ff", "#4a58a4", "#1c2a68", 1.15),
         (45.55, 224, 26, 3.4, "#8ea4ff", "#4a58a4", "#1c2a68", 1.15),
         (W_, 236, 30, 9.5, "#ffcf9a", "#eef0f2", "#2468d8", 1.2), (T["rotunda"] + 4.7, 238, 27, 9.5, "#ffc88e", "#f2ece6", "#2468d0", 1.2),
         (T["enter"] + 1.0, 238, 26, 9.5, "#ffc88e", "#f6e4d4", "#2c68c8", 1.1), (H_ + 2.0, 236, 19, 7.5, "#ffb070", "#ffb488", "#4a70b4", 0.9),
         (H_ + 4.6, 232, 9, 3.2, "#ff9058", "#d98068", "#2f3f88", 0.75), (T["end"] + 0.4, 230, 5, 0.9, "#ff9a60", "#7a5c92", "#1a2868", 0.95),
         (ST.END_T, 230, 4, 0.35, "#b09aff", "#4a4684", "#101a50", 1.05)]
for t, az, el, en, c, hz_, zn, sk in LIGHT:
    f = sec(t) - (1 if t == 45.55 else 0)
    a, e_ = math.radians(az), math.radians(el)
    to_sun = Vector((math.cos(e_) * math.cos(a), math.cos(e_) * math.sin(a), math.sin(e_)))
    key(SUN, "rotation_euler", f, to_sun.to_track_quat("Z", "Y").to_euler())
    key(sun_d, "energy", f, en)
    key(sun_d, "color", f, hex_rgb(c))
    for nm, v in (("horizon", (*hex_rgb(hz_), 1)), ("zenith", (*hex_rgb(zn), 1)), ("sky", sk)):
        SV[nm].outputs[0].default_value = v
        SV[nm].outputs[0].keyframe_insert("default_value", frame=f)
for act in [a for a in bpy.data.actions if a.name.startswith(("sun", "CampusState"))]:
    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

world = bpy.data.worlds.new("world")
S.world = world
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes["Background"]
st = shared(nt)
tc = nt.nodes.new("ShaderNodeTexCoord")
xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tc.outputs["Generated"], xyz.inputs[0])
mixc = nt.nodes.new("ShaderNodeMix"); mixc.data_type = "RGBA"
nt.links.new(math_node(nt, "POWER", math_node(nt, "MULTIPLY", xyz.outputs["Z"], 1.7, clamp=True), 0.65), mixc.inputs[0])
nt.links.new(st.outputs["horizon"], mixc.inputs[6])
nt.links.new(st.outputs["zenith"], mixc.inputs[7])
nt.links.new(mixc.outputs[2], bg.inputs["Color"])
nt.links.new(st.outputs["sky"], bg.inputs["Strength"])


def lamp(name, pos, keys, color, size=0.3, cut=9.0, f0=1, f1=END):
    d = bpy.data.lights.new(name, "POINT")
    d.color = hex_rgb(color)
    d.use_shadow = False
    d.use_custom_distance = True
    d.cutoff_distance = cut
    d.shadow_soft_size = size
    ob = bpy.data.objects.new(name, d)
    ob.location = P(*pos)
    C_FX.objects.link(ob)
    for t, e_ in keys:
        key(d, "energy", sec(t), e_)
    visible(ob, f0, f1)


for i, f in enumerate(f for f in DATA["furniture"] if f["type"] == "lantern"):
    if f["pos"][1] > 33:                                                # near the walk: also in daylight
        lamp(f"lantern_{i}", (*f["pos"], 2.0), [(W_, 45), (H_ + 3, 45), (H_ + 6, 220)], "#ff7a3a", 0.25, 8, sec(W_))
    else:
        lamp(f"lantern_{i}", (*f["pos"], 2.0), [(H_ + 3, 0), (H_ + 6, 220)], "#ff7a3a", 0.25, 8, sec(H_ + 3))
for i, f in enumerate(f for f in DATA["furniture"] if f["type"] == "lantern_post" and f["space"] == "Rotunda"):
    lamp(f"post_{i}", (*f["pos"], 2.6), [(H_ + 3, 0), (H_ + 5.5, 260)], "#ffc070", 0.25, 10, sec(H_ + 3))
order = sorted((s for s in DATA["spaces"] if s["kind"] in ("classroom", "meeting", "office", "lobby", "lecture_hall")), key=lambda s: -s["label"][1])
for i, s in enumerate(order):                                          # the lights of the rooms come on, nearest first
    t = H_ + 3.0 + 2.6 * i / len(order)
    lamp("room_" + s["id"], (*s["label"], 2.4 if s["kind"] != "lecture_hall" else 3.6), [(t, 0), (t + 0.7, 70 + 3.4 * s["area_m2"])], "#ffbe74", 0.5, 11, sec(t))

# ---------------------------------------------------------------------------------------------
# render settings and compositing
# ---------------------------------------------------------------------------------------------
S.render.engine = "BLENDER_EEVEE_NEXT"
quality(SAMPLES)
E = S.eevee
E.use_raytracing = True
E.ray_tracing_method = "SCREEN"
E.use_shadows = True
E.shadow_ray_count = 1
E.shadow_step_count = 4
E.use_fast_gi = True
E.fast_gi_method = "GLOBAL_ILLUMINATION"
S.render.use_motion_blur = False
S.render.compositor_device = "GPU"          # about 3 s a frame faster than the CPU here
S.view_settings.view_transform = "AgX"
S.view_settings.look = "AgX - Punchy"
S.view_settings.exposure = 0.0
VL.use_pass_z = True
VL.use_pass_vector = True
S.use_nodes = True
cn = S.node_tree
rl, comp = cn.nodes["Render Layers"], cn.nodes["Composite"]
vb = cn.nodes.new("CompositorNodeVecBlur")
vb.samples = 24
cuts = {x for t in ST.CUTS for x in (sec(t) - 1, sec(t))}
for f in sorted({1} | cuts | {c + 1 for c in cuts}):                     # no blur on the frames around a cut
    vb.factor = 0.0 if f in cuts else 0.22
    vb.keyframe_insert("factor", frame=f)
for act in bpy.data.actions:
    for fc in act.fcurves:
        if fc.data_path.endswith(".factor"):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
glare = cn.nodes.new("CompositorNodeGlare")
glare.glare_type = "BLOOM"
glare.quality = "MEDIUM"
for nm, v in (("Threshold", 1.2), ("Strength", 0.55), ("Size", 0.55)):
    if nm in glare.inputs:
        glare.inputs[nm].default_value = v
yy, xx = np.mgrid[-1:1:72j, -1:1:128j]
v = 1 - 0.5 * np.clip(np.hypot(xx * 0.85, yy * 0.8) - 0.45, 0, 1) ** 1.6
vim = bpy.data.images.new("vignette", 128, 72, float_buffer=True)
vim.colorspace_settings.name = "Non-Color"
vim.pixels.foreach_set(np.dstack([v, v, v, np.ones_like(v)]).astype(np.float32).ravel())
vim.pack()
vi = cn.nodes.new("CompositorNodeImage"); vi.image = vim
vs = cn.nodes.new("CompositorNodeScale"); vs.space = "RENDER_SIZE"
vm = cn.nodes.new("CompositorNodeMixRGB"); vm.blend_type = "MULTIPLY"; vm.inputs[0].default_value = 1.0
cn.links.new(rl.outputs["Image"], vb.inputs["Image"])
cn.links.new(rl.outputs["Depth"], vb.inputs["Z"])
cn.links.new(rl.outputs["Vector"], vb.inputs["Speed"])
cn.links.new(vb.outputs["Image"], glare.inputs["Image"])
cn.links.new(vi.outputs["Image"], vs.inputs["Image"])
cn.links.new(glare.outputs["Image"], vm.inputs[1])
vo = cn.nodes.new("CompositorNodeScale"); vo.space = "RELATIVE"       # a little larger than the frame: no soft edge
for nm in ("X", "Y"):
    vo.inputs[nm].default_value = 1.04
cn.links.new(vs.outputs["Image"], vo.inputs["Image"])
cn.links.new(vo.outputs["Image"], vm.inputs[2])
cn.links.new(vm.outputs["Image"], comp.inputs["Image"])

for n, t in T.items():
    S.timeline_markers.new(n, frame=sec(t))
S.frame_set(1)
bpy.data.orphans_purge(do_recursive=True)
bpy.ops.wm.save_as_mainfile(filepath=BLEND, compress=True)
print("SAVED", BLEND, "objects:", len(bpy.data.objects), flush=True)
