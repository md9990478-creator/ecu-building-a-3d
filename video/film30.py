"""30-second film (900 frames, 30 fps): scene, light, people and camera. See VIDEO_PLAN.md.

One file, four jobs (run from the project folder; blender = blender.exe 4.5):

    blender -b --factory-startup --python video/film30.py                      build video/film30.blend
    blender -b video/film30.blend --python video/film30.py -- stills [1 2 ..]  one 1280x720 still per shot
    blender -b video/film30.blend --python video/film30.py -- render [a b [dir]]  1920x1080 PNGs, resumable
    blender -b video/film30.blend --python video/film30.py -- frame 300 out.png [width]   any single frame

Everything comes from web/public/scene.json and video/assets/furniture.glb; textures, the student
and the effects are made in code. The floor plan, rooms and furniture positions are untouched.
Building helpers (prism, materials, Dijkstra) follow video/film.py.
"""
import glob
import heapq
import json
import math
import os
import random
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.geometry import tessellate_polygon

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BLEND = os.path.join(HERE, "film30.blend")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["build"]
MODE = ARGS[0]
FPS, END = 30, 900
# shot: (first frame, last frame, frame of the preview still)
SHOTS = {1: (1, 120, 99), 2: (121, 270, 148), 3: (271, 420, 362), 4: (421, 570, 540),
         5: (571, 690, 622), 6: (691, 810, 757), 7: (811, 900, 895)}


def quality(samples):
    """the settings of the final render (tuned for an integrated GPU)"""
    s = bpy.context.scene
    s.eevee.taa_render_samples = samples
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"


def do_stills(which):
    s = bpy.context.scene
    quality(16)
    s.render.resolution_x, s.render.resolution_y = 1280, 720
    os.makedirs(os.path.join(HERE, "stills30"), exist_ok=True)
    for n in which:
        s.frame_set(SHOTS[n][2])
        s.render.filepath = os.path.join(HERE, "stills30", f"s{n}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"STILL s{n} frame {SHOTS[n][2]} {time.time() - t:.1f}s", flush=True)


def do_render(a, b, out=os.path.join(HERE, "frames30")):
    """existing frames are skipped; half-written ones (power cut, crash) are removed first"""
    s = bpy.context.scene
    quality(12)
    s.render.resolution_x, s.render.resolution_y = 1920, 1080
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "f_*.png")):
        with open(f, "rb") as fh:
            fh.seek(0, 2)
            n = fh.tell()
            fh.seek(max(0, n - 12))
            if b"IEND" not in fh.read():
                fh.close()
                os.remove(f)
                print("removed incomplete", f)
    s.frame_start, s.frame_end, s.frame_step = a, b, 1
    s.render.filepath = os.path.join(out, "f_")          # f_0001.png ... f_0900.png
    s.render.use_overwrite = False
    s.render.use_placeholder = False
    t = time.time()
    bpy.ops.render.render(animation=True)
    print(f"DONE {a}-{b} in {time.time() - t:.0f}s", flush=True)


if MODE == "stills":
    do_stills([int(x) for x in ARGS[1:]] or list(SHOTS))
    sys.exit(0)
if MODE == "render":
    do_render(*([int(x) for x in ARGS[1:3]] or [1, END]), *ARGS[3:4])
    sys.exit(0)
if MODE == "frame":
    quality(12)
    W_ = int(ARGS[3]) if len(ARGS) > 3 else 640
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = W_, W_ * 9 // 16
    pairs = ARGS[1].split(",")
    for fr_ in pairs:
        bpy.context.scene.frame_set(int(fr_))
        bpy.context.scene.render.filepath = os.path.abspath(ARGS[2]).replace("%", fr_.zfill(4))
        t_ = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {fr_} {time.time() - t_:.1f}s", flush=True)
    sys.exit(0)

# =============================================================================================
# BUILD
# =============================================================================================
DATA = json.load(open(os.path.join(ROOT, "web", "public", "scene.json"), encoding="utf-8"))
rng = random.Random(30)
nrng = np.random.default_rng(30)
minx, miny, maxx, maxy = DATA["meta"]["outlineBounds"]
CX, CY = (minx + maxx) / 2, (miny + maxy) / 2


def P(x, y, z=0.0):
    """data meters -> Blender (Z up), same frame as the web app and the glTF export"""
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
S.name = "Film30"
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
KIND = {"classroom": "wood", "meeting": "wood", "lecture_hall": "wood", "corridor": "stone", "lobby": "stone", "wc": "tiles",
        "courtyard": "grass", "stair": "concrete", "external_stair": "concrete"}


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
SHARED = bpy.data.node_groups.new("Film30State", "ShaderNodeTree")
for nm, ty in (("burst", "NodeSocketFloat"), ("horizon", "NodeSocketColor"), ("zenith", "NodeSocketColor"),
               ("sky", "NodeSocketFloat"), ("plaque", "NodeSocketFloat")):
    SHARED.interface.new_socket(nm, in_out="OUTPUT", socket_type=ty)
_out = SHARED.nodes.new("NodeGroupOutput")
SV = {}
for nm in ("burst", "sky", "plaque"):
    SV[nm] = SHARED.nodes.new("ShaderNodeValue")
for nm in ("horizon", "zenith"):
    SV[nm] = SHARED.nodes.new("ShaderNodeRGB")
for nm, nd in SV.items():
    SHARED.links.new(nd.outputs[0], _out.inputs[nm])


def shared(nt):
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = SHARED
    return g


EPI = (36.0, 16.4)           # epicentre of the burst: the middle of the main corridor


def radius_node(nt, center=EPI):
    """distance (m, horizontal) of the shaded point from `center`"""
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
    m = mat_basic("wall30", "#f6f0e4", 0.75)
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


M_FLOOR = {k: tex_material(k) for k in TEX}
M_WALL = wall_material()
M_TOP = mat_basic("wall_top", "#4a4844", 0.9)
M_FRAME = mat_basic("frame", "#5d6268", 0.35, 0.6)
M_GLASS = mat_basic("glass", "#bfe3f6", 0.12, 0.0, alpha=0.2)
M_GLASS.surface_render_method = "BLENDED"          # no dither noise at 12 samples
M_SLAB = mat_basic("slab", "#a49f95", 0.95)
M_STAGE = mat_basic("stage", "#b07a46", 0.4)


# ---------------------------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------------------------
def prism(name, outer, holes, z0, z1, mats, collection, top_index=0):
    """extrude a polygon with holes from z0 to z1 (data meters); origin at its centre, z = 0"""
    rings = [outer] + list(holes or [])
    o = P(sum(p[0] for p in outer) / len(outer), sum(p[1] for p in outer) / len(outer))
    flat = [[P(x, y) - o for x, y in ring] for ring in rings]
    tris = tessellate_polygon(flat)
    pts = [v for r in flat for v in r]
    n = len(pts)
    verts = [(v.x, v.y, z0) for v in pts] + [(v.x, v.y, z1) for v in pts]
    faces, idx = [], []
    for a, b, c in tris:
        faces += [(c, b, a), (a + n, b + n, c + n)]
        idx += [0, top_index]
    base = 0
    for r in flat:
        k = len(r)
        for i in range(k):
            j = (i + 1) % k
            faces.append((base + i, base + j, base + j + n, base + i + n))
            idx.append(0)
        base += k
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", idx)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = o
    collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------------------------------------
# the build: a calm wave crosses the plan from west to east (toward the camera). Walls grow out of
# their footprints, the map underneath dissolves into the real floors, furniture settles last
# ---------------------------------------------------------------------------------------------
BUILD, WAVE, GROW = 4.25, 1.95, 1.5     # start of the wave, its travel time, growing time of one wall (s)
SWEEP = Vector((0.96, -0.28, 0.0))      # direction the wave travels
S0, S1 = -39.0, 36.0                    # building extent along it (m)
SOFT = 22.0                             # width of the dissolving edge of the map (m)
V_WAVE = (S1 - S0) / WAVE


def wave_time(loc):
    k = (loc.x * SWEEP.x + loc.y * SWEEP.y - S0) / (S1 - S0)
    return BUILD + WAVE * max(0.0, min(1.0, k))


def map_front(t):
    """the map is whole ahead of front + SOFT and gone behind the front"""
    return S0 - 8.0 - SOFT + V_WAVE * max(0.0, t - BUILD - 0.65)


SV["burst"].outputs[0].default_value = map_front(0)
bake_socket(SV["burst"].outputs[0], sec(BUILD) - 1, [map_front(BUILD + i / FPS) for i in range(-1, 140)])


def rise(ob, late=0.0):
    t = wave_time(ob.location) + late
    key(ob, "scale", sec(t), 0.001, 2, interp="CUBIC", easing="EASE_IN_OUT")
    key(ob, "scale", sec(t + GROW), 1.0, 2)


# building ------------------------------------------------------------------------------------
for i, sl in enumerate(DATA["meta"]["slab"]):
    prism(f"slab_{i}", sl["outer"], sl["holes"], -0.12, 0.01, [M_SLAB], C_BUILD)
for s in DATA["spaces"]:
    for k, part in enumerate(s.get("floor") or [s]):
        prism(f"floor_{s['id']}_{k}", part["outer"], part["holes"], 0.0, 0.05, [M_FLOOR[KIND.get(s["kind"], "vinyl")]], C_BUILD)
for i, t in enumerate(DATA["tiers"]):
    rise(prism(f"tier_{i}", t["outer"], t["holes"], 0.02, t["z"] + 0.05, [M_STAGE if t["kind"] == "stage" else M_FLOOR["carpet"]], C_BUILD), 0.75)
WALL_MATS = {"wall": [M_WALL, M_TOP], "lintel": [M_WALL, M_TOP], "sill": [M_WALL, M_WALL], "frame": [M_FRAME, M_FRAME],
             "railing": [M_FRAME, M_FRAME]}
for i, w in enumerate(DATA["walls"]):
    rise(prism(f"wall_{w['material']}_{i}", w["outer"], w["holes"], w["base"], w["height"], WALL_MATS[w["material"]], C_BUILD, 1))
for i, g in enumerate(DATA["glass"]):
    rise(prism(f"glass_{i}", g["outer"], g["holes"], g.get("base", 0), g["height"], [M_GLASS], C_BUILD), 0.1)

# ceiling with light panels in the lecture hall (web/src/build/ceiling.js), only for shot 5
hall = next(s for s in DATA["spaces"] if s["kind"] == "lecture_hall")
HF0, HF1 = SHOTS[5][0], SHOTS[5][1]
visible(prism("hall_ceiling", hall["outer"], [], 4.48, 4.6, [mat_basic("ceiling", "#d9d3c6", 0.95)], C_BUILD), HF0, HF1)


def in_poly(x, y, poly):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


hx, hy = [p[0] for p in hall["outer"]], [p[1] for p in hall["outer"]]
pv, pf = [], []
x = min(hx) + 1.6
while x < max(hx) - 1:
    y = min(hy) + 1.6
    while y < max(hy) - 1:
        if all(in_poly(x + a, y + b, hall["outer"]) for a in (-0.7, 0.7) for b in (-0.35, 0.35)):
            n = len(pv)
            pv += [P(x + a, y + b, 4.46) for a, b in ((-0.6, -0.3), (-0.6, 0.3), (0.6, 0.3), (0.6, -0.3))]
            pf.append((n, n + 1, n + 2, n + 3))
        y += 2.4
    x += 2.6
pme = bpy.data.meshes.new("hall_panels")
pme.from_pydata(pv, [], pf)
pme.materials.append(mat_basic("panel", "#fff4dd", 0.5, emit="#ffe9c4", strength=4.5))
panels = bpy.data.objects.new("hall_panels", pme)
C_BUILD.objects.link(panels)
visible(panels, HF0, HF1)

# the ground: dark slate with a faint 5 m survey grid, melting into the horizon colour
gme = bpy.data.meshes.new("ground")
gme.from_pydata([(-900, -900, -0.13), (900, -900, -0.13), (900, 900, -0.13), (-900, 900, -0.13)], [], [(0, 1, 2, 3)])
gm = mat_basic("ground", "#4b4a4c", 0.55)
nt = gm.node_tree
gb = nt.nodes["Principled BSDF"]
geo = nt.nodes.new("ShaderNodeNewGeometry")
xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(geo.outputs["Position"], xyz.inputs[0])
lines = []
for ax in ("X", "Y"):
    f = math_node(nt, "PINGPONG", xyz.outputs[ax], 2.5)
    lines.append(math_node(nt, "LESS_THAN", f, 0.035))
grid = math_node(nt, "MAXIMUM", *lines)
rad = radius_node(nt, (CX, CY))
near = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "DIVIDE", rad, 95.0), clamp=True)
mixc = nt.nodes.new("ShaderNodeMix"); mixc.data_type = "RGBA"
mixc.inputs["A"].default_value = (*hex_rgb("#4b4a4c"), 1) if "A" in mixc.inputs else 0
mixc.inputs[6].default_value = (*hex_rgb("#4a494d"), 1)
mixc.inputs[7].default_value = (*hex_rgb("#a58a55"), 1)
nt.links.new(math_node(nt, "MULTIPLY", grid, math_node(nt, "MULTIPLY", near, 0.7)), mixc.inputs[0])
nt.links.new(mixc.outputs[2], gb.inputs["Base Color"])
st = shared(nt)
em = nt.nodes.new("ShaderNodeEmission")
nt.links.new(st.outputs["horizon"], em.inputs["Color"])
nt.links.new(st.outputs["sky"], em.inputs["Strength"])
mx = nt.nodes.new("ShaderNodeMixShader")
fog = math_node(nt, "SMOOTH_MIN", math_node(nt, "POWER", math_node(nt, "DIVIDE", rad, 210.0), 2.3), 1.0, 0.25)
nt.links.new(fog, mx.inputs[0])
nt.links.new(gb.outputs[0], mx.inputs[1])
nt.links.new(em.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
gme.materials.append(gm)
C_BUILD.objects.link(bpy.data.objects.new("ground", gme))

# ---------------------------------------------------------------------------------------------
# shot 1: the plaque and the GIS layers, all burnt away by the wave
# ---------------------------------------------------------------------------------------------
GIS_END = sec(BUILD + 0.65 + (S1 - S0 + 16 + SOFT) / V_WAVE)


def glow_mat(name, color, strength, alpha=1.0, image=None, blended=False, lit=False):
    """emission that dissolves softly as the build wave passes"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    st = shared(nt)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = SWEEP
    nt.links.new(geo.outputs["Position"], dot.inputs[0])
    ahead = math_node(nt, "SUBTRACT", dot.outputs["Value"], st.outputs["burst"])
    if blended or image:
        fac = math_node(nt, "DIVIDE", ahead, SOFT, clamp=True)
    else:                                         # thin lines and dots: a quick wipe (long dithered fades look grainy)
        fac = math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", ahead, SOFT * 0.4), 2.0, clamp=True)
    em = nt.nodes.new("ShaderNodeEmission")
    if image:
        ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = image
        nt.links.new(ti.outputs["Color"], em.inputs["Color"])
        nt.links.new(st.outputs["plaque"], em.inputs["Strength"])
        body = em.outputs[0]
        if lit:                                   # printed board: also takes the sun and the walls' shadows
            pb = nt.nodes.new("ShaderNodeBsdfPrincipled")
            pb.inputs["Roughness"].default_value = 0.7
            nt.links.new(ti.outputs["Color"], pb.inputs["Base Color"])
            ad = nt.nodes.new("ShaderNodeAddShader")
            nt.links.new(em.outputs[0], ad.inputs[0]); nt.links.new(pb.outputs[0], ad.inputs[1])
            body = ad.outputs[0]
    else:
        em.inputs["Color"].default_value = (*hex_rgb(color), 1)
        em.inputs["Strength"].default_value = strength
        body = em.outputs[0]
    amt = nt.nodes.new("ShaderNodeValue"); amt.name = "amount"; amt.outputs[0].default_value = alpha
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(math_node(nt, "MULTIPLY", fac, amt.outputs[0]), mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(body, mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.surface_render_method = "BLENDED" if blended else "DITHERED"
    return m


ex = DATA["meta"]["plan"]["extent"]
img = bpy.data.images.load(os.path.join(ROOT, "web", "public", "plan.jpg"))
pme = bpy.data.meshes.new("plan")
pme.from_pydata([P(ex[0], ex[1], 0.09), P(ex[2], ex[1], 0.09), P(ex[2], ex[3], 0.09), P(ex[0], ex[3], 0.09)], [], [(0, 1, 2, 3)])
uvl = pme.uv_layers.new(name="UVMap")
for li, uv in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
    uvl.data[li].uv = uv
pme.materials.append(glow_mat("plan30", "#ffffff", 1, image=img))
plan = bpy.data.objects.new("plan", pme)
C_GIS.objects.link(plan)
MAP_SWAP = 128
visible(plan, 1, MAP_SWAP - 1)
# from the tilt on: a blended twin that fades without grain. Its origin lies lower, so it is sorted
# (drawn) before the coloured layers above it
pm2 = pme.copy()
pm2.materials.clear()
pm2.materials.append(glow_mat("plan30_lit", "#ffffff", 1, image=img, blended=True, lit=True))
pm2.transform(Matrix.Translation((0, 0, 20)))
plan2 = bpy.data.objects.new("plan_lit", pm2)
plan2.location.z = -20
C_GIS.objects.link(plan2)
visible(plan2, MAP_SWAP, GIS_END)
for t, v in ((0, 0.0), (0.5, 1.0), (0.9, 1.0), (1.7, 0.34), (3.45, 0.34), (4.4, 0.34), (5.6, 0.12)):
    SV["plaque"].outputs[0].default_value = v
    SV["plaque"].outputs[0].keyframe_insert("default_value", frame=sec(t))


def curve_obj(name, splines, mat, depth, z):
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
            p.co = (*P(x, y, z), 1)
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(mat)
    return ob


EDGE = {"Hall": "#ff7a3d", "Room": "#3d8dff", "Courtyard": "#3fd35a", "Facility": "#ff4f94", "Stair": "#ff4040", "Service": "#d8d2c0"}
by_cat = {}
for s in DATA["spaces"]:
    by_cat.setdefault("Courtyard" if s["kind"] == "courtyard" else s["category"], []).append(s)
for i, (cat, c) in enumerate(EDGE.items()):
    t0 = 0.8 + i * 0.22
    ob = curve_obj(f"gis_{cat}", [(s["outer"], True) for s in by_cat[cat]], glow_mat("edge_" + cat, c, 5.0), 0.1, 0.16)
    C_GIS.objects.link(ob)
    for t, v in ((t0, 0.0), (t0 + 1.1, 1.0)):
        ob.data.bevel_factor_end = v
        ob.data.keyframe_insert("bevel_factor_end", frame=sec(t))
    visible(ob, sec(t0), GIS_END)
    # Layer A fills: flash bright, then settle to a glass tint
    verts, faces = [], []
    for s in by_cat[cat]:
        rings = [s["outer"]] + s["holes"]
        fl = [[P(x, y, 0.12) for x, y in r] for r in rings]
        n = len(verts)
        verts += [v for r in fl for v in r]
        faces += [tuple(a + n for a in tri) for tri in tessellate_polygon(fl)]
    me = bpy.data.meshes.new("fill_" + cat)
    me.from_pydata(verts, [], faces)
    m = glow_mat("fill_" + cat, c, 1.3, blended=True)
    me.materials.append(m)
    ob = bpy.data.objects.new("fill_" + cat, me)
    C_GIS.objects.link(ob)
    amt = m.node_tree.nodes["amount"].outputs[0]
    for t, v in ((t0 + 0.5, 0.0), (t0 + 0.75, 0.95), (t0 + 1.4, 0.4 if cat != "Service" else 0.12)):
        amt.default_value = v
        amt.keyframe_insert("default_value", frame=sec(t))
    visible(ob, sec(t0 + 0.5), GIS_END)
nodes = {n["id"]: n for n in DATA["network"]["nodes"]}
net = curve_obj("gis_network", [((nodes[e["a"]]["pos"], nodes[e["b"]]["pos"]), False) for e in DATA["network"]["edges"]],
                glow_mat("m_net", "#ffd24a", 8.0), 0.11, 0.2)
C_GIS.objects.link(net)
for t, v in ((2.3, 0.0), (3.1, 1.0)):
    net.data.bevel_factor_end = v
    net.data.keyframe_insert("bevel_factor_end", frame=sec(t))
visible(net, sec(2.3), GIS_END)
PCOL = {"Door": "#ff8a3d", "Stair Entry": "#ff3b3b", "Exit": "#34ff6c", "Junction": "#ffffff", "Vertex": "#ffffff"}
pt_mats = {k: glow_mat("pt_" + k, v, 9) for k, v in PCOL.items()}
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.3, radius2=0.3, depth=0.06)
disc = bpy.data.meshes.new("disc"); bm.to_mesh(disc); bm.free()
for n in DATA["network"]["nodes"]:
    me = disc.copy()
    me.materials.append(pt_mats[n["type"]])
    ob = bpy.data.objects.new("pt_" + n["id"], me)
    ob.location = P(*n["pos"], 0.3)
    C_GIS.objects.link(ob)
    big = 1.9 if n["type"] in ("Exit", "Stair Entry") else 1.0
    t = 2.7 + abs(ob.location.x) / 40 * 0.5
    for tt, v in ((t, 0.001), (t + 0.12, big * 1.8), (t + 0.3, big)):
        key(ob, "scale", sec(tt), (v, v, 1))
    visible(ob, sec(t), GIS_END)

# ring mesh (used at the way out in shot 6) ------------------------------------------------------------------
bm = bmesh.new()
N = 96
inner = [bm.verts.new((math.cos(a) * 0.965, math.sin(a) * 0.965, 0)) for a in np.linspace(0, 2 * math.pi, N, endpoint=False)]
outer = [bm.verts.new((math.cos(a), math.sin(a), 0)) for a in np.linspace(0, 2 * math.pi, N, endpoint=False)]
for i in range(N):
    bm.faces.new((inner[i], outer[i], outer[(i + 1) % N], inner[(i + 1) % N]))
rme = bpy.data.meshes.new("ring"); bm.to_mesh(rme); bm.free()
rme.use_fake_user = True               # the purge after the furniture import must not drop it

# keep the random sequence of the first cut of this film, so every later shot renders exactly as before
for i in range(170):
    a, r = rng.random() * 2 * math.pi, 1 + 30 * rng.random() ** 0.8
    if minx < EPI[0] + math.cos(a) * r * 1.15 < maxx and miny < EPI[1] + math.sin(a) * r * 0.7 < maxy:
        [rng.random() for _ in range(5)]
        rng.randrange(4)
        [rng.random() for _ in range(3)]

# ---------------------------------------------------------------------------------------------
# furniture (generated by the web app): settles in gently once the walls around it stand
# ---------------------------------------------------------------------------------------------
bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, "assets", "furniture.glb"))
imported = list(bpy.context.selected_objects)
for ob in imported:
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    C_FURN.objects.link(ob)
for m in bpy.data.materials:
    b = m.node_tree.nodes.get("Principled BSDF") if m.use_nodes else None
    if b and m.name.startswith("glow_"):
        b.inputs["Emission Strength"].default_value = 1.7 if "d8261e" in m.name else 2.2
        if "d8261e" in m.name:
            b.inputs["Emission Color"].default_value = (*hex_rgb("#ff2408"), 1)
items = [ob for ob in imported if ob.name.startswith("F_") and ob.type == "EMPTY"]
FLAT = [o for o in imported if o.name.split(".")[0] in ("signs", "murals")]
MOUNTED = {"whiteboard", "projector_screen", "wall_screen", "mirror", "sign", "hanging_sign", "call_panel", "lantern",
           "elevator_door", "door_leaf", "door_frame", "mural"}
JOINED = {}                            # one mesh per item, shared by identical items: less memory, faster sync
for ob in items:
    kids = [c for c in ob.children if c.type == "MESH"]
    if len(kids) < 2:
        continue
    sig = tuple((c.data.name, tuple(round(v, 4) for r in c.matrix_basis for v in r)) for c in kids)
    if sig in JOINED:
        src = JOINED[sig]
        kids[0].data = src.data
        kids[0].matrix_basis = src.matrix_basis
        for c in kids[1:]:
            bpy.data.objects.remove(c)
        continue
    for c in kids:
        c.data = c.data.copy()
    with bpy.context.temp_override(active_object=kids[0], selected_editable_objects=kids, selected_objects=kids):
        bpy.ops.object.join()
    JOINED[sig] = kids[0]
print("furniture meshes:", len(JOINED), "for", len(items), "items")
bpy.data.orphans_purge()
for ob in items:
    typ = ob.name.split("_", 2)[2].split(".")[0]
    base = ob.location.copy()
    # mounted things unfold on their wall; the rest sinks the last bit to the floor while it fades up in size
    t = wave_time(base) + rng.random() * 0.3 + (GROW - 0.1 if typ in MOUNTED else GROW - 0.45)
    if typ not in MOUNTED:
        t += rng.random() * 0.25
        key(ob, "location", sec(t), base + Vector((0, 0, 0.9)), interp="CUBIC", easing="EASE_OUT")
        key(ob, "location", sec(t + 0.95), base)
    key(ob, "scale", sec(t), (0.001,) * 3, interp="CUBIC", easing="EASE_OUT")
    key(ob, "scale", sec(t + 0.6), (1, 1, 1))
for ob in FLAT:                        # one mesh for the whole floor: unrolls upward
    key(ob, "scale", sec(7.2), (1, 1, 0.001), interp="CUBIC", easing="EASE_OUT")
    key(ob, "scale", sec(8.2), (1, 1, 1))

# the projector in the lecture hall shows the plaque the building came from
scr = next(f for f in DATA["furniture"] if f["type"] == "projector_screen")
sx, sy, sz = scr["pos"][0] + 0.06, scr["pos"][1], scr["z"]
sw, sh = 2.7, 2.7 * 675 / 1000
sme = bpy.data.meshes.new("projection")
zc = sz + scr["size"][2] / 2
sme.from_pydata([P(sx, sy + sw / 2, zc - sh / 2), P(sx, sy - sw / 2, zc - sh / 2), P(sx, sy - sw / 2, zc + sh / 2), P(sx, sy + sw / 2, zc + sh / 2)],
                [], [(3, 2, 1, 0)])
uvl = sme.uv_layers.new(name="UVMap")
# seen from the seats (looking west) north is on the right: start of the image at the south end
for li, vi in enumerate((3, 2, 1, 0)):
    uvl.data[li].uv = {0: (1, 0), 1: (0, 0), 2: (0, 1), 3: (1, 1)}[vi]
pm = mat_basic("projection", "#000000", 0.6)
ti = pm.node_tree.nodes.new("ShaderNodeTexImage"); ti.image = img
b = pm.node_tree.nodes["Principled BSDF"]
pm.node_tree.links.new(ti.outputs["Color"], b.inputs["Emission Color"])
b.inputs["Emission Strength"].default_value = 1.6
sme.materials.append(pm)
proj = bpy.data.objects.new("projection", sme)
C_FX.objects.link(proj)
visible(proj, HF0, HF1)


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
            t.box((sx_, -0.01, 0.462), (0.045, 0.23, 0.02), MS["pocket"], 0.008, 2)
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


def hero_pos(t):
    return HERO_X0 - HERO_V * (t - HERO_T0), HERO_Y


HERO_T0, HERO_X0, HERO_Y, HERO_V = 9.0, 30.6, 16.05, 1.22
HERO_ARGS = ("#a8192e", "#c99a76", "#1d1a18")
HERO = make_person("hero_", *HERO_ARGS)
walk(HERO, (HERO_X0, HERO_Y), (0, HERO_Y), HERO_T0, 19.0 - 1 / FPS, HERO_V,
     look=[(14.6, 0, 0), (15.3, 0, 0.32), (16.2, 0.05, 0.3), (16.9, -0.55, 0.05), (17.7, -0.2, 0.04), (18.4, 0, 0.06)])
for i, (args, kw, a, b, t0, t1, v, ph) in enumerate((
        (("#2f6fb6", "#e0b48f", "#3a2417"), {"legs": "jeans", "long_hair": True}, (23.0, 15.15), (60, 15.15), 9.0, 19.0, 1.25, 0.3),
        (("#3f8f5a", "#8d5f41", "#14110f"), {"legs": "jeans"}, (47.0, 17.65), (0, 17.65), 9.0, 19.0, 1.2, 0.1),
        (("#e8e2d6", "#d2a47c", "#5a3a22"), {"bag": False, "long_hair": True}, (36.0, 17.3), (0, 17.3), 9.0, 19.0, 1.15, 0.7),
        (("#d08a2e", "#c08a63", "#1d1a18"), {}, (38.5, 15.1), (60, 15.1), 9.0, 19.0, 1.3, 0.5))):
    walk(make_person(f"ex{i}_", *args, **kw), a, b, t0, t1 - 1 / FPS, v, phase=ph)
# the student who follows the route in shots 6 and 7
walk(make_person("route_", *HERO_ARGS), (23.04, 31.6), (23.04, 0), 23.0, 30.0, 1.22)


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
          seated("sit2", "#e8e2d6", "#d2a47c", "#5a3a22", long_hair=True), seated("sit3", "#d08a2e", "#c08a63", "#1d1a18", legs="jeans"),
          seated("sit4", "#6a4c93", "#c99a76", "#1d1a18")]
hall_seats = [f for f in DATA["furniture"] if f["type"] == "hall_seat"]
rng.shuffle(hall_seats)
for i, f in enumerate(hall_seats[:44]):
    ob = bpy.data.objects.new(f"sit_{i}", SEATED[i % 5])
    ob.location = P(*f["pos"], f["z"] + 0.05)
    ob.rotation_euler = (0, 0, f["rot"])
    C_PEOPLE.objects.link(ob)
    visible(ob, HF0, HF1)

# ---------------------------------------------------------------------------------------------
# shot 6: the route to the nearest way out (Dijkstra on the exported network, as in the notebook)
# ---------------------------------------------------------------------------------------------
ADJ = {}
for e in DATA["network"]["edges"]:
    ADJ.setdefault(e["a"], []).append((e["b"], e["length"]))
    ADJ.setdefault(e["b"], []).append((e["a"], e["length"]))


def dijkstra(sources):
    dist, prev, pq = {s: 0.0 for s in sources}, {}, [(0.0, s) for s in sources]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, 1e18):
            continue
        for v, w in ADJ[u]:
            if d + w < dist.get(v, 1e18):
                dist[v] = d + w; prev[v] = u
                heapq.heappush(pq, (d + w, v))
    return dist, prev


dist, prev = dijkstra(DATA["waysOut"])
ids = ["D-A104"]
while ids[-1] in prev:
    ids.append(prev[ids[-1]])
route = [nodes[n]["pos"] for n in ids]
print("ROUTE", ids[0], "->", ids[-1], round(dist["D-A104"], 1), "m")
cum = [0.0]
for a, b in zip(route[:-1], route[1:]):
    cum.append(cum[-1] + math.dist(a, b))


def on_route(s_):
    s_ = max(0.0, min(cum[-1], s_))
    i = min(max(j for j in range(len(cum)) if cum[j] <= s_), len(route) - 2)
    k = (s_ - cum[i]) / max(1e-6, cum[i + 1] - cum[i])
    return lerp(route[i][0], route[i + 1][0], k), lerp(route[i][1], route[i + 1][1], k)


RT0, RT1 = 23.1, 25.3
RF0 = sec(23.0)
prog = [smooth(((f - 1) / FPS - RT0) / (RT1 - RT0)) for f in range(RF0, sec(RT1) + 1)]
M_ROUTE = mat_basic("route", "#000000", emit="#18ff74", strength=7)
M_HALO = glow_mat("route_halo", "#18ff74", 1.6, 0.32, blended=True)
for nm, m, dep, z in (("route_core", M_ROUTE, 0.11, 0.13), ("route_halo", M_HALO, 0.42, 0.075)):
    ob = curve_obj(nm, [(route, False)], m, dep, 0)
    ob.scale = (1, 1, 0.12 if nm == "route_halo" else 0.5)
    ob.location.z = z
    C_FX.objects.link(ob)
    bake(ob.data, "bevel_factor_end", RF0, [max(0.0005, v) for v in prog])
    visible(ob, RF0, END)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=0.24)
sph = bpy.data.meshes.new("spark"); bm.to_mesh(sph); bm.free()
sph.materials.append(mat_basic("spark", "#000000", emit="#c8ffe0", strength=22))
spark = bpy.data.objects.new("route_spark", sph)
C_FX.objects.link(spark)
bake(spark, "location", RF0, [P(*on_route(v * cum[-1]), 0.3) for v in prog])
visible(spark, RF0, sec(RT1))
gl = bpy.data.lights.new("route_light", "POINT"); gl.color = hex_rgb("#30ff88"); gl.energy = 55; gl.shadow_soft_size = 0.4; gl.use_shadow = False
glo = bpy.data.objects.new("route_light", gl)
C_FX.objects.link(glo)
bake(glo, "location", RF0, [P(*on_route(v * cum[-1]), 1.0) for v in prog])
visible(glo, RF0, END)
# the way out answers: a pillar of light and two rings
goal = route[-1]
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=0.6, radius2=0.6, depth=1.0)
pil = bpy.data.meshes.new("pillar"); bm.to_mesh(pil); bm.free()
M_PIL = bpy.data.materials.new("pillar"); M_PIL.use_nodes = True
nt = M_PIL.node_tree
nt.nodes.remove(nt.nodes["Principled BSDF"])
tc = nt.nodes.new("ShaderNodeTexCoord"); xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tc.outputs["Generated"], xyz.inputs[0])
em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (*hex_rgb("#18ff74"), 1); em.inputs["Strength"].default_value = 3.0
tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
fall = math_node(nt, "SUBTRACT", 1.0, xyz.outputs["Z"], clamp=True)
nt.links.new(math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", fall, fall), 0.55), mx.inputs[0])
nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
M_PIL.surface_render_method = "BLENDED"
pil.materials.append(M_PIL)
pillar = bpy.data.objects.new("goal_pillar", pil)
C_FX.objects.link(pillar)
pf0 = sec(RT1 - 0.05)
hs = [7 * (1 - math.exp(-5 * i / FPS)) * (1 + 0.05 * math.sin(i / FPS * 5)) for i in range(END - pf0 + 1)]
bake(pillar, "scale", pf0, [(1, 1, max(0.01, h)) for h in hs])
bake(pillar, "location", pf0, [P(*goal, h / 2 + 0.06) for h in hs])
visible(pillar, pf0, END)
gme2 = rme.copy(); gme2.materials.append(M_ROUTE)
for k in range(2):
    ob = bpy.data.objects.new(f"goal_ring_{k}", gme2)
    ob.location = P(*goal, 0.32 + 0.02 * k)
    C_FX.objects.link(ob)
    rows = []
    for i in range(END - pf0 + 1):
        u = ((i / FPS) / 1.4 + k * 0.5) % 1.0
        rows.append((0.8 + 2.6 * u, 0.8 + 2.6 * u, 1))
    bake(ob, "scale", pf0, rows)
    visible(ob, pf0, END)

# ---------------------------------------------------------------------------------------------
# camera: every frame computed, then baked (one unbroken move from the map to the student)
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


# shots 1-2: orbit (t, target x, y, z, distance, azimuth, elevation, lens)
PUSH = [(0.0, 35.5, 15.6, 0, 79, -93.5, 90, 28), (3.45, 36.5, 18.0, 0, 60, -90.4, 90, 28), (4.0, 36.5, 17.2, 0, 50, -90, 90, 28)]
# from 3.45 s the push melts into a slow crane: down and round to a three-quarter view
CRANE = [PUSH[1], (4.5, 36.8, 17.4, 0, 54, -86.5, 76, 27.5), (5.7, 37.2, 16.6, 0.6, 50, -73, 49, 26), (7.3, 38.4, 16.6, 0.8, 48.5, -52, 31, 25),
         (9.0, 41, 17, 0.5, 52, -32, 30, 24)]


def orbit_vals(t):
    if t <= PUSH[1][0]:
        return spline(PUSH, t)
    h = 1e-3
    v0 = [(b - a) / h for a, b in zip(spline(PUSH, PUSH[1][0] - h), PUSH[1][1:])]
    return spline(CRANE, t, v0, V9)


def orbit_eye(v):
    x_, y_, z_, d, az, el, _ = v
    az, el = math.radians(az), math.radians(el)
    return P(x_, y_, z_) + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * d


def orbit_pose(t):
    v = orbit_vals(t)
    # exact at 90 degrees too: the picture never flips when the camera tips over
    q = Euler((math.pi / 2 - math.radians(v[5]), 0, math.radians(v[4]) + math.pi / 2)).to_quaternion()
    u = (t - 8.0)                                                  # lean into the bank that opens shot 3
    if u > 0:
        q = q @ Euler((0, 0, math.radians(-7.0 * (u ** 3 - u ** 2)))).to_quaternion()
    return orbit_eye(v), q, v[6]


def look(eye, at, roll=0.0):
    q = (Vector(at) - Vector(eye)).to_track_quat("-Z", "Y")
    return q @ Euler((0, 0, roll)).to_quaternion()


eye9 = orbit_eye(CRANE[-1][1:])
e9 = (eye9.x + CX, eye9.y + CY, eye9.z)
hx146 = hero_pos(14.6)[0]
# shot 3: the dive. (t, eye x, y, z, target x, y, z, roll deg, lens)
FLY = [(9.0, *e9, 41, 17, 0.5, 0, 24), (10.0, 82.5, 1.5, 17.5, 52, 16.5, 0.5, -7, 22), (10.9, 75.5, 13.2, 8.2, 50, 16.4, 0.8, -9, 20),
       (11.5, 66.0, 16.0, 4.7, 47, 16.4, 1.2, -3, 19), (11.75, 61.5, 16.8, 3.95, 43, 16.4, 1.3, 0, 18), (11.95, 57.6, 16.95, 2.2, 41, 16.4, 1.45, 0, 18), (12.15, 54.4, 16.8, 1.5, 38, 16.35, 1.5, 0, 18),
       (13.3, 34.8, 16.05, 1.4, 24, 16.2, 1.55, 0, 20), (14.0, 29.0, 16.6, 1.7, 20, 16.1, 1.5, 0, 24), (14.6, hx146 + 3.3, 16.75, 1.85, 18, 16.1, 1.5, 0, 26)]
# the crane arrives with exactly the speed the dive starts with
f9 = spline(FLY, 9.0 + 1e-3)
rel = P(*f9[:3]) - P(*f9[3:6])
at_ = (*f9[3:6], rel.length, math.degrees(math.atan2(rel.y, rel.x)), math.degrees(math.asin(rel.z / rel.length)), f9[7])
V9 = [(b - a) / 1e-3 for a, b in zip(CRANE[-1][1:], at_)]
print("join 9.0 s, velocities", [round(v, 2) for v in V9])
# shot 4: around the student. (t, angle from behind (deg, over the north side), distance, height, look height, lens)
ARC = [(14.6, 12, 3.38, 1.8, 1.45, 26), (15.7, 16, 3.0, 1.6, 1.5, 28), (16.6, 80, 2.75, 1.45, 1.35, 28), (17.6, 150, 3.15, 1.3, 1.08, 29),
       (19.0, 166, 2.55, 1.45, 1.2, 31)]


def arc_pose(t):
    a, d, h, lh, ln = spline(ARC, t)
    x_, y_ = hero_pos(t)
    a = math.radians(a)
    eye = P(x_ + math.cos(a) * d, y_ + math.sin(a) * d, h)
    ahead = 2.8 * (1 - smooth((t - 15.2) / 1.4))                    # from "where he goes" to "him"
    side = 0.42 * smooth((t - 16.4) / 1.2)                          # leave room for the corridor behind him
    return eye, look(eye, P(x_ - ahead, y_ + side, lh)), ln


# shot 5: up from behind the back row, over the heads, down toward the board
HALL = [(19.0, 19.7, 26.4, 2.45, 5.4, 26.4, 2.3, 0, 19), (19.7, 19.1, 26.4, 2.65, 5.4, 26.4, 2.2, 0, 20), (20.7, 16.8, 26.4, 3.35, 5.4, 26.4, 1.85, 0, 21),
        (22.0, 13.9, 26.4, 2.95, 5.4, 26.4, 2.2, 0, 22), (23.0, 12.5, 26.4, 2.55, 5.4, 26.4, 2.4, 0, 22)]
# shot 6-7: the line rushes at the camera, the camera pulls back and up over the whole floor
RISE = [(23.0, 23.05, 22.8, 1.0, 23.1, 33, 1.0, 0, 20), (23.7, 23.0, 20.4, 2.2, 23.2, 31, 0.4, 0, 20), (24.3, 23.0, 15.4, 6.6, 23.2, 26, 0, 0, 21),
        (25.2, 23.8, 6.0, 17.5, 23.0, 22.5, 0, 2, 24), (26.2, 26.0, -6.0, 26.5, 25.5, 20, 0, 1, 26), (27.2, 30.5, -17, 30, 31.5, 18.5, 1.5, 0, 26),
        (28.3, 37.0, -43, 29, 37.8, 19, 8.2, 0, 26), (30.0, 38.0, -47, 28.5, 38, 19, 8.8, 0, 26)]


def key_pose(keys, t):
    ex_, ey, ez, ax, ay, az, roll, ln = spline(keys, t)
    eye = P(ex_, ey, ez)
    return eye, look(eye, P(ax, ay, az), math.radians(roll)), ln


def cam_pose(t):
    if t < 9.0:
        e, q, ln = orbit_pose(t)
    elif t < 14.6:
        e, q, ln = key_pose(FLY, t)
    elif t < 19.0 - 0.001:
        e, q, ln = arc_pose(t)
    elif t < 23.0 - 0.001:
        e, q, ln = key_pose(HALL, t)
    else:
        e, q, ln = key_pose(RISE, t)
    # a breath of hand-held in the walking shot
    if 14.0 < t < 19.0:
        h = 0.0035 * smooth((t - 14.0) / 0.8)
        q = q @ Euler((h * math.sin(t * 5.1), h * math.sin(t * 3.7 + 1), 0)).to_quaternion()
    return e, q, ln


poses = [cam_pose((f - 1) / FPS) for f in range(1, END + 1)]
quats = [p[1].normalized() for p in poses]
for i in range(1, END):
    if quats[i].dot(quats[i - 1]) < 0:
        quats[i].negate()
bake(CAM, "location", 1, [p[0] for p in poses])
bake(CAM, "rotation_quaternion", 1, quats)
bake(cam_data, "lens", 1, [p[2] for p in poses])

# ---------------------------------------------------------------------------------------------
# end title: 3D letters hanging in the dusk, square to the final camera
# ---------------------------------------------------------------------------------------------
def font_file(name):
    p = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", name)
    return bpy.data.fonts.load(p) if os.path.exists(p) else None


F3D = font_file("segoeuib.ttf") or font_file("arialbd.ttf")
M_GOLD = mat_basic("gold_title", "#e0b65a", 0.25, 0.9, emit="#ffc65a", strength=1.5)
M_CREAM = mat_basic("cream_title", "#f1e6cc", 0.4, 0.0, emit="#fff1cf", strength=1.3)
fe, fq = poses[-1][0], quats[-1]


def title(name, s_, size, up, mat, extrude, t0, side=-9.5, depth=46.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body, cu.size, cu.extrude = s_, size, extrude
    if F3D:
        cu.font = F3D
    cu.bevel_depth, cu.bevel_resolution = extrude * 0.15, 2
    cu.space_character = 1.08
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = fq
    home = fe + fq @ Vector((side, up, -depth))
    C_FX.objects.link(ob)
    rows, sc_ = [], []
    f0 = sec(t0)
    for f in range(f0, END + 1):
        u = min(1.0, (f - f0) / 20)
        e_ = 1 + 2.4 * (u - 1) ** 3 + 1.4 * (u - 1) ** 2               # ease out with a small overshoot
        rows.append(home + fq @ Vector((0, -5 * (1 - e_), 0)))
        sc_.append((max(0.001, e_),) * 3)
    bake(ob, "location", f0, rows)
    bake(ob, "scale", f0, sc_)
    visible(ob, f0, END)


title("end_title", "ECU BUILDING A", 6.6, 11.4, M_GOLD, 0.4, 28.0)
title("end_sub", "1ST FLOOR   ·   FROM A WALL PLAQUE TO 3D", 1.62, 6.7, M_CREAM, 0.05, 28.35)

# ---------------------------------------------------------------------------------------------
# light: night over the map, sunrise while the walls grow, dusk with the lights on at the end
# ---------------------------------------------------------------------------------------------
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.angle = math.radians(1.2)
SUN = bpy.data.objects.new("sun", sun_d)
C_FX.objects.link(SUN)
# (t, sun azimuth (math deg, where it stands), elevation, energy, colour, horizon, zenith, sky strength)
LIGHT = [(0, 200, 16, 0.0, "#ffb070", "#0b0d18", "#04050c", 0.35), (3.97, 200, 16, 0.0, "#ffb070", "#0b0d18", "#04050c", 0.35),
         (4.6, 198, 9, 2.0, "#ff9a58", "#8a5a5a", "#1c2650", 0.45), (5.6, 199, 11, 9.0, "#ffa566", "#f2a878", "#4467a6", 1.0),
         (7.4, 201, 18, 12.0, "#ffbe84", "#ffc896", "#4a7cc0", 1.15),
         (9.0, 205, 32, 10.0, "#ffd6a4", "#ffdcb4", "#3f86d8", 1.15), (13.0, 198, 26, 10.0, "#ffcc94", "#ffd3a4", "#3f84d4", 1.15),
         (18.98, 195, 24, 10.0, "#ffc88c", "#ffcd9a", "#3f80cc", 1.1),
         (19.0, 122, 30, 9.0, "#ffd9a8", "#ffd2a0", "#6d90bd", 0.38), (22.98, 122, 30, 9.0, "#ffd9a8", "#ffd2a0", "#6d90bd", 0.38),
         (23.0, 205, 36, 9.5, "#ffd9a8", "#ffdcb4", "#3f86d8", 1.0), (26.0, 202, 27, 8.0, "#ffc890", "#ffc088", "#4a70b4", 0.85),
         (28.0, 200, 9, 2.4, "#ff9a5c", "#d08068", "#2c3a80", 0.75), (30.0, 200, 5, 0.6, "#ff9a60", "#6a5a94", "#1a2868", 0.75)]
for t, az, el, en, c, hz_, zn, sk in LIGHT:
    f = sec(t) if t not in (18.98, 22.98) else sec(t + 0.02) - 1
    a, e_ = math.radians(az), math.radians(el)
    to_sun = Vector((math.cos(e_) * math.cos(a), math.cos(e_) * math.sin(a), math.sin(e_)))
    key(SUN, "rotation_euler", f, to_sun.to_track_quat("Z", "Y").to_euler())
    key(sun_d, "energy", f, en)
    key(sun_d, "color", f, hex_rgb(c))
    for nm, v in (("horizon", (*hex_rgb(hz_), 1)), ("zenith", (*hex_rgb(zn), 1)), ("sky", sk)):
        SV[nm].outputs[0].default_value = v
        SV[nm].outputs[0].keyframe_insert("default_value", frame=f)
for act in [a for a in bpy.data.actions if a.name.startswith(("sun",)) or a.name.startswith("Film30State")]:
    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

world = bpy.data.worlds.new("world30")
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


def lamp(name, pos, energy_keys, color, size=0.2, kind="POINT", shadow=False, cut=9.0):
    d = bpy.data.lights.new(name, kind)
    d.color = hex_rgb(color)
    d.use_shadow = shadow
    d.use_custom_distance = True
    d.cutoff_distance = cut
    if kind == "AREA":
        d.shape = "RECTANGLE"; d.size, d.size_y = 1.6, 1.0
    else:
        d.shadow_soft_size = size
    ob = bpy.data.objects.new(name, d)
    ob.location = P(*pos)
    C_FX.objects.link(ob)
    if len(energy_keys) == 1:
        d.energy = energy_keys[0][1]
    for t, e_ in energy_keys if len(energy_keys) > 1 else ():
        key(d, "energy", sec(t), e_)
    return ob


for i, f in enumerate(f for f in DATA["furniture"] if f["type"] == "lantern"):
    lamp(f"lantern_{i}", (*f["pos"], 2.0), [(7.0, 0), (8.0, 45), (26.5, 45), (28.5, 220)], "#ff7a3a", 0.25, cut=8)
# rooms glow at dusk
for s in DATA["spaces"]:
    if s["kind"] in ("classroom", "meeting", "lobby", "lecture_hall") or s["id"] in ("west-corridor", "east-corridor"):
        o = lamp("room_" + s["id"], (*s["label"], 2.4 if s["kind"] != "lecture_hall" else 3.6),
                 [(26.6, 0), (28.6, 60 + 3.2 * s["area_m2"])], "#ffbe74", 0.5, cut=11)
        visible(o, sec(26.6), END)
for i, (x, y) in enumerate(((8.0, 24.4), (8.0, 28.4), (12.2, 22.6), (12.2, 30.2), (15.6, 26.4), (19.0, 26.4))):
    o = lamp(f"hall_area_{i}", (x, y, 4.42), [(0, 210)], "#ffdfae", kind="AREA", shadow=i in (1, 5), cut=16)      # two shadow casters are enough
    visible(o, HF0, HF1)

# ---------------------------------------------------------------------------------------------
# render settings and compositing
# ---------------------------------------------------------------------------------------------
S.render.engine = "BLENDER_EEVEE_NEXT"
S.render.resolution_x, S.render.resolution_y = 1920, 1080
E = S.eevee
E.taa_render_samples = 12
E.use_raytracing = True
E.ray_tracing_method = "SCREEN"
E.use_shadows = True
E.shadow_ray_count = 1
E.shadow_step_count = 4
E.use_fast_gi = True
E.fast_gi_method = "GLOBAL_ILLUMINATION"
S.render.use_motion_blur = False           # true motion blur doubles the time; vector blur below is nearly free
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
cuts = {SHOTS[4][1], SHOTS[5][0], SHOTS[5][1], SHOTS[6][0]}
for f in sorted({1} | cuts | {c + 1 for c in cuts}):      # no blur on the frames around a cut
    vb.factor = 0.0 if f in cuts else 0.35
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

for n, (a, b, s_) in SHOTS.items():
    S.timeline_markers.new(f"shot{n}", frame=a)
S.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=BLEND, compress=True)
print("SAVED", BLEND, "objects:", len(bpy.data.objects), flush=True)
