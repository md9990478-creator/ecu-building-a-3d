"""60-second presentation film, built in Blender entirely from the project's data.

    blender -b --factory-startup --python video/film.py -- [--preview]

Builds the 3D scene from web/public/scene.json (walls, floors, tiers, glass, network ...),
imports the generated furniture (video/assets/furniture.glb), adds an articulated mannequin
that walks the real corridor network, keys every shot, and saves video/film.blend.
Rendering is done by video/render.py (PNG frames, resumable) and video/edit.py (titles + MP4).
"""
import heapq
import json
import math
import os
import random
import sys

import bpy
from mathutils import Euler, Vector
from mathutils.geometry import tessellate_polygon

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = json.load(open(os.path.join(ROOT, "web", "public", "scene.json"), encoding="utf-8"))
FPS = 30
END = 60 * FPS
rng = random.Random(7)

minx, miny, maxx, maxy = DATA["meta"]["outlineBounds"]
CX, CY = (minx + maxx) / 2, (miny + maxy) / 2
W = maxx - minx


def P(x, y, z=0.0):
    """data meters -> Blender (Z up), same frame as the web app and the glTF export"""
    return Vector((x - CX, y - CY, z))


def sec(s):
    return int(round(s * FPS)) + 1


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------------------------
# reset
# ---------------------------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.name = "Film3D"
S.render.fps = FPS
S.frame_start, S.frame_end = 1, END
S.unit_settings.system = "METRIC"


def col(name):
    c = bpy.data.collections.new(name)
    S.collection.children.link(c)
    return c


C_BUILD, C_GIS, C_FURN, C_PEOPLE, C_FX = (col(n) for n in ("Building", "GIS", "Furniture", "People", "FX"))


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
        try:
            m.surface_render_method = "DITHERED"
        except AttributeError:
            m.blend_method = "BLEND"
    return m


def hex_rgb(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


M_WALL = mat_basic("wall", "#f3f1ec", 0.62)
M_TOP = mat_basic("wall_top", "#4b4a47", 0.9)
M_FRAME = mat_basic("frame", "#5d6268", 0.35, 0.6)
M_GLASS = mat_basic("glass", "#bfe3f6", 0.03, 0.0, alpha=0.18)
M_SLAB = mat_basic("slab", "#c9c6bf", 0.95)
M_STAGE = mat_basic("stage", "#b98a5a", 0.45)

# one node group holds the animated "state" of every floor: realism (data colours -> materials)
# and evac (evacuation-distance colours on top)
STATE = bpy.data.node_groups.new("FloorState", "ShaderNodeTree")
STATE.interface.new_socket("realism", in_out="OUTPUT", socket_type="NodeSocketFloat")
STATE.interface.new_socket("evac", in_out="OUTPUT", socket_type="NodeSocketFloat")
_go = STATE.nodes.new("NodeGroupOutput")
V_REAL = STATE.nodes.new("ShaderNodeValue"); V_REAL.name = "realism"; V_REAL.outputs[0].default_value = 0.0
V_EVAC = STATE.nodes.new("ShaderNodeValue"); V_EVAC.name = "evac"; V_EVAC.outputs[0].default_value = 0.0
STATE.links.new(V_REAL.outputs[0], _go.inputs["realism"])
STATE.links.new(V_EVAC.outputs[0], _go.inputs["evac"])


def key_state(node, frame, value):
    node.outputs[0].default_value = value
    node.outputs[0].keyframe_insert("default_value", frame=frame)


def real_floor_nodes(nt, kind):
    """procedural floor shader for a space kind -> returns a BSDF node"""
    n, l = nt.nodes, nt.links
    tex = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    l.new(tex.outputs["Object"], mp.inputs["Vector"])
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    if kind in ("classroom", "meeting", "lecture_hall"):
        brick = n.new("ShaderNodeTexBrick")
        brick.inputs["Color1"].default_value = (*hex_rgb("#d6b48a"), 1)
        brick.inputs["Color2"].default_value = (*hex_rgb("#c39a6b"), 1)
        brick.inputs["Mortar"].default_value = (*hex_rgb("#8a6a48"), 1)
        brick.inputs["Scale"].default_value = 1.2
        brick.inputs["Mortar Size"].default_value = 0.004
        brick.inputs["Brick Width"].default_value = 1.6
        brick.inputs["Row Height"].default_value = 0.18
        l.new(mp.outputs["Vector"], brick.inputs["Vector"])
        l.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.42
    elif kind in ("corridor", "lobby", "wc"):
        brick = n.new("ShaderNodeTexBrick")
        light = "#f2f1ee" if kind == "wc" else "#e7e4de"
        brick.inputs["Color1"].default_value = (*hex_rgb(light), 1)
        brick.inputs["Color2"].default_value = (*hex_rgb("#dcd8d0"), 1)
        brick.inputs["Mortar"].default_value = (*hex_rgb("#b5afa5"), 1)
        brick.inputs["Scale"].default_value = 1.0 if kind != "wc" else 2.4
        brick.inputs["Mortar Size"].default_value = 0.006
        brick.inputs["Brick Width"].default_value = 0.6
        brick.inputs["Row Height"].default_value = 0.6
        brick.offset = 0.0
        l.new(mp.outputs["Vector"], brick.inputs["Vector"])
        l.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.16          # polished stone: reflections
    elif kind == "courtyard":
        noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 6
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*hex_rgb("#5e8f3c"), 1)
        ramp.color_ramp.elements[1].color = (*hex_rgb("#8dbd5a"), 1)
        l.new(mp.outputs["Vector"], noise.inputs["Vector"])
        l.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.9
    else:
        noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 3
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*hex_rgb("#c3c1bb"), 1)
        ramp.color_ramp.elements[1].color = (*hex_rgb("#d4d2cc"), 1)
        l.new(mp.outputs["Vector"], noise.inputs["Vector"])
        l.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.7
    return bsdf


DATA_COL = {"Room": "#b7d3f6", "Hall": "#f7c4a8", "Facility": "#f3c6da", "Service": "#e4e2dc", "Stair": "#f2b0ae",
            "Courtyard": "#bfe3bf"}
EVAC_MAP = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
EVAC = {r["space"]: r["walk_m"] for r in DATA["checks"]["evacStepFree"]}     # step-free distances
EVMIN, EVMAX = min(EVAC.values()), max(EVAC.values())


def evac_color(v):
    t = (v - EVMIN) / (EVMAX - EVMIN) * (len(EVAC_MAP) - 1)
    i = min(len(EVAC_MAP) - 2, int(t))
    a, b = hex_rgb(EVAC_MAP[i]), hex_rgb(EVAC_MAP[i + 1])
    k = t - i
    return tuple(a[j] + (b[j] - a[j]) * k for j in range(3))


def floor_material(space):
    m = bpy.data.materials.new("floor_" + space["id"])
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        if nd.type == "BSDF_PRINCIPLED":
            nt.nodes.remove(nd)
    out = nt.nodes["Material Output"]
    real = real_floor_nodes(nt, space["kind"])
    data = nt.nodes.new("ShaderNodeBsdfPrincipled")
    dc = DATA_COL["Courtyard" if space["kind"] == "courtyard" else space["category"]]
    data.inputs["Base Color"].default_value = (*hex_rgb(dc), 1)
    data.inputs["Roughness"].default_value = 0.8
    ev = nt.nodes.new("ShaderNodeBsdfPrincipled")
    ecol = evac_color(EVAC[space["name"]]) if space["name"] in EVAC else hex_rgb("#e9e7e2")
    ev.inputs["Base Color"].default_value = (*ecol, 1)
    ev.inputs["Roughness"].default_value = 0.6
    st = nt.nodes.new("ShaderNodeGroup"); st.node_tree = STATE
    mix1 = nt.nodes.new("ShaderNodeMixShader")
    mix2 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(st.outputs["realism"], mix1.inputs[0])
    nt.links.new(data.outputs[0], mix1.inputs[1])
    nt.links.new(real.outputs[0], mix1.inputs[2])
    nt.links.new(st.outputs["evac"], mix2.inputs[0])
    nt.links.new(mix1.outputs[0], mix2.inputs[1])
    nt.links.new(ev.outputs[0], mix2.inputs[2])
    nt.links.new(mix2.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------------------------
def prism(name, outer, holes, z0, z1, mats, collection, origin=None, top_index=0):
    """extrude a polygon with holes from z0 to z1 (data meters); origin at (origin, 0)"""
    rings = [outer] + list(holes or [])
    ox, oy = origin if origin else (sum(p[0] for p in outer) / len(outer), sum(p[1] for p in outer) / len(outer))
    o = P(ox, oy)
    verts, faces, mat_idx = [], [], []
    flat = []
    for ring in rings:
        flat.append([P(x, y) - o for x, y in ring])
    tris = tessellate_polygon([[v.to_3d() for v in r] for r in flat])
    allpts = [v for r in flat for v in r]
    n = len(allpts)
    for v in allpts:
        verts.append((v.x, v.y, z0))
    for v in allpts:
        verts.append((v.x, v.y, z1))
    for a, b, c in tris:
        faces.append((c, b, a)); mat_idx.append(0)                 # bottom
        faces.append((a + n, b + n, c + n)); mat_idx.append(top_index)   # top
    base = 0
    for r in flat:
        k = len(r)
        for i in range(k):
            j = (i + 1) % k
            faces.append((base + i, base + j, base + j + n, base + i + n)); mat_idx.append(0)
        base += k
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    for m in mats:
        me.materials.append(m)
    for f, mi in zip(me.polygons, mat_idx):
        f.material_index = mi
    me.update()
    # consistent outward normals
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = o
    collection.objects.link(ob)
    return ob


def key(ob, path, frame, value, index=-1):
    if index >= 0:
        getattr(ob, path)[index] = value
        ob.keyframe_insert(path, index=index, frame=frame)
    else:
        setattr(ob, path, value)
        ob.keyframe_insert(path, frame=frame)


def key_hide(ob, frame, hidden):
    ob.hide_render = hidden
    ob.hide_viewport = hidden
    ob.keyframe_insert("hide_render", frame=frame)
    ob.keyframe_insert("hide_viewport", frame=frame)


# ---------------------------------------------------------------------------------------------
# TIMELINE (seconds)
# ---------------------------------------------------------------------------------------------
T = {
    "title": 0.0, "plaque": 4.3, "gis": 5.4, "gis_end": 11.0, "rise": 11.5, "rise_end": 19.0, "drop": 18.4, "drop_end": 24.6,
    "real": 23.4, "real_end": 26.0, "walk": 27.4, "walk_end": 41.0, "cut": 41.5, "route": 42.3,
    "block": 45.8, "people": 46.3, "people_end": 50.3, "stepfree": 50.6, "final": 54.6, "end": 60.0,
}

# ---------------------------------------------------------------------------------------------
# building from scene.json
# ---------------------------------------------------------------------------------------------
ground_me = bpy.data.meshes.new("ground")
ground_me.from_pydata([(-400, -400, -0.13), (400, -400, -0.13), (400, 400, -0.13), (-400, 400, -0.13)], [], [(0, 1, 2, 3)])
ground = bpy.data.objects.new("ground", ground_me)
ground_me.materials.append(mat_basic("ground", "#c9c4b9", 0.95))
C_BUILD.objects.link(ground)

for i, sl in enumerate(DATA["meta"]["slab"]):
    prism(f"slab_{i}", sl["outer"], sl["holes"], -0.12, 0.01, [M_SLAB], C_BUILD)

floors = []
for s in DATA["spaces"]:
    m = floor_material(s)
    for k, part in enumerate(s.get("floor") or [s]):
        floors.append(prism(f"floor_{s['id']}_{k}", part["outer"], part["holes"], 0.0, 0.05, [m], C_BUILD))

M_CARPET = mat_basic("carpet", "#5a6577", 0.95)
tiers = []
for i, t in enumerate(DATA["tiers"]):
    mats = [M_STAGE] if t["kind"] == "stage" else [M_CARPET]
    tiers.append(prism(f"tier_{i}", t["outer"], t["holes"], 0.025, t["z"] + 0.05, mats, C_BUILD))

walls, lintels, mounted_walls = [], [], []
for i, w in enumerate(DATA["walls"]):
    mat = {"wall": [M_WALL, M_TOP], "lintel": [M_WALL, M_TOP], "sill": [M_WALL, M_WALL],
           "frame": [M_FRAME, M_FRAME], "railing": [M_FRAME, M_FRAME]}[w["material"]]
    cx = sum(p[0] for p in w["outer"]) / len(w["outer"]); cy = sum(p[1] for p in w["outer"]) / len(w["outer"])
    ob = prism(f"wall_{w['material']}_{i}", w["outer"], w["holes"], w["base"], w["height"], mat, C_BUILD,
               origin=(cx, cy), top_index=1)
    if w["material"] in ("wall", "lintel", "sill"):
        bev = ob.modifiers.new("bevel", "BEVEL"); bev.width = 0.012; bev.segments = 2; bev.limit_method = "ANGLE"
    (lintels if w["material"] == "lintel" or w["base"] > 1.5 else walls).append(ob)
glass = []
for i, g in enumerate(DATA["glass"]):
    cx = sum(p[0] for p in g["outer"]) / len(g["outer"]); cy = sum(p[1] for p in g["outer"]) / len(g["outer"])
    glass.append(prism(f"glass_{i}", g["outer"], g["holes"], g.get("base", 0), g["height"], [M_GLASS], C_BUILD, origin=(cx, cy)))

# rise: every wall piece grows out of the floor, in a wave sweeping west -> east
def rise_keys(objs, t0, t1, wave=0.65):
    for ob in objs:
        u = (ob.location.x + W / 2) / W
        start = t0 + (t1 - t0) * wave * max(0.0, min(1.0, u))
        dur = (t1 - t0) * (1 - wave)
        key(ob, "scale", sec(T["plaque"]), 0.001, 2)
        key(ob, "scale", sec(start), 0.001, 2)
        key(ob, "scale", sec(start + dur), 1.0, 2)


rise_keys(walls + glass + lintels + tiers, T["rise"], T["rise_end"])

# cutaway for the wayfinding shots: walls down to 1 m, lintels and glass out, then back up
for ob in walls:
    h = max(v.co.z for v in ob.data.vertices) or 1
    k = min(1.0, 1.0 / h) if h > 1 else 1.0
    key(ob, "scale", sec(T["cut"]), 1.0, 2)
    key(ob, "scale", sec(T["cut"] + 0.8), k, 2)
    key(ob, "scale", sec(T["final"]), k, 2)
    key(ob, "scale", sec(T["final"] + 1.2), 1.0, 2)
for ob in lintels + glass:
    key_hide(ob, sec(T["cut"] + 0.4), True)
    key_hide(ob, sec(T["final"] + 1.0), False)
    key_hide(ob, 1, False)

# ---------------------------------------------------------------------------------------------
# the source plan (plaque photo) and the GIS layers
# ---------------------------------------------------------------------------------------------
ex = DATA["meta"]["plan"]["extent"]
img = bpy.data.images.load(os.path.join(ROOT, "web", "public", "plan.jpg"))
pm = bpy.data.materials.new("plan")
pm.use_nodes = True
nt = pm.node_tree
for nd in list(nt.nodes):
    if nd.type == "BSDF_PRINCIPLED":
        nt.nodes.remove(nd)
ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = img
em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.15
tr = nt.nodes.new("ShaderNodeBsdfTransparent")
mx = nt.nodes.new("ShaderNodeMixShader"); mx.name = "fade"
nt.links.new(ti.outputs["Color"], em.inputs["Color"])
nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
try:
    pm.surface_render_method = "DITHERED"
except AttributeError:
    pm.blend_method = "BLEND"
pme = bpy.data.meshes.new("plan")
pme.from_pydata([P(ex[0], ex[1], 0.09), P(ex[2], ex[1], 0.09), P(ex[2], ex[3], 0.09), P(ex[0], ex[3], 0.09)], [], [(0, 1, 2, 3)])
pme.uv_layers.new(name="UVMap")
for li, uv in zip(pme.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
    pme.uv_layers[0].data[li.index].uv = uv
pme.materials.append(pm)
plan = bpy.data.objects.new("plan", pme)
C_GIS.objects.link(plan)
fade = mx.inputs[0]
for f, v in ((1, 1.0), (sec(T["rise"] - 1.0), 1.0), (sec(T["rise"] + 1.2), 0.0)):
    fade.default_value = v
    fade.keyframe_insert("default_value", frame=f)
key_hide(plan, sec(T["rise"] + 1.3), True)
key_hide(plan, 1, False)


def curve_obj(name, splines, color, depth, z, strength):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = depth
    cu.bevel_resolution = 2
    cu.bevel_factor_mapping_end = "SPLINE"
    for pts, closed in splines:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, (x, y) in zip(sp.points, pts):
            p.co = (*P(x, y, z), 1)
        sp.use_cyclic_u = closed
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(mat_basic("m_" + name, color, 0.4, emit=color, strength=strength))
    C_GIS.objects.link(ob)
    return ob


EDGE = {"Room": "#3d86e8", "Hall": "#ff7a3d", "Facility": "#e8528a", "Service": "#b8b6ae", "Stair": "#ff4a4a", "Courtyard": "#49c15a"}
gis = []
by_cat = {}
for s in DATA["spaces"]:
    cat = "Courtyard" if s["kind"] == "courtyard" else s["category"]
    by_cat.setdefault(cat, []).append((s["outer"], True))
for i, (cat, spl) in enumerate(by_cat.items()):
    gis.append((curve_obj(f"gis_{cat}", spl, EDGE[cat], 0.07, 0.14, 4.0), T["gis"] + i * 0.35, T["gis"] + 2.6 + i * 0.35))
nodes = {n["id"]: n for n in DATA["network"]["nodes"]}
net_spl = [((nodes[e["a"]]["pos"], nodes[e["b"]]["pos"]), False) for e in DATA["network"]["edges"]]
gis.append((curve_obj("gis_network", net_spl, "#8a6cff", 0.09, 0.16, 6.0), T["gis"] + 3.0, T["gis"] + 6.0))
for ob, t0, t1 in gis:
    cu = ob.data
    cu.bevel_factor_end = 0.0; cu.keyframe_insert("bevel_factor_end", frame=sec(t0))
    cu.bevel_factor_end = 1.0; cu.keyframe_insert("bevel_factor_end", frame=sec(t1))
    key_hide(ob, 1, False)
    key_hide(ob, sec(T["real_end"]), True)
# points (Layer C)
PCOL = {"Door": "#ff8a3d", "Stair Entry": "#ff3b3b", "Exit": "#34e05c", "Junction": "#ffffff", "Vertex": "#ffffff"}
pt_mats = {k: mat_basic("pt_" + k, v, 0.3, emit=v, strength=6) for k, v in PCOL.items()}
bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.24, depth=0.06)
disc = bpy.context.active_object; disc_me = disc.data; bpy.data.objects.remove(disc)
for n in DATA["network"]["nodes"]:
    ob = bpy.data.objects.new("pt_" + n["id"], disc_me.copy())
    ob.data.materials.append(pt_mats.get(n["type"], pt_mats["Junction"]))
    ob.location = P(*n["pos"], 0.18)
    s0 = 1.5 if n["type"] in ("Exit", "Stair Entry") else 1.0
    C_GIS.objects.link(ob)
    u = (ob.location.x + W / 2) / W
    t = T["gis"] + 5.6 + u * 1.2
    key(ob, "scale", 1, (0.001, 0.001, 0.001)); key(ob, "scale", sec(t), (0.001, 0.001, 0.001))
    key(ob, "scale", sec(t + 0.4), (s0, s0, 1)); key_hide(ob, 1, False); key_hide(ob, sec(T["real_end"]), True)

# floors: data colours under the plaque, then the real materials
key_state(V_REAL, 1, 0.0); key_state(V_REAL, sec(T["real"]), 0.0); key_state(V_REAL, sec(T["real_end"]), 1.0)
key_state(V_EVAC, 1, 0.0); key_state(V_EVAC, sec(T["stepfree"]), 0.0); key_state(V_EVAC, sec(T["stepfree"] + 1.0), 1.0)
key_state(V_EVAC, sec(T["final"]), 1.0); key_state(V_EVAC, sec(T["final"] + 1.0), 0.0)
for f in floors:
    key(f, "scale", 1, 0.001, 2); key(f, "scale", sec(T["rise"] - 1.5), 0.001, 2); key(f, "scale", sec(T["rise"] - 0.6), 1.0, 2)

# ---------------------------------------------------------------------------------------------
# furniture (generated by the web app): each item drops into place with a little bounce
# ---------------------------------------------------------------------------------------------
bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, "assets", "furniture.glb"))
imported = list(bpy.context.selected_objects)
for ob in imported:
    for c in ob.users_collection:
        c.objects.unlink(ob)
    C_FURN.objects.link(ob)
for m in bpy.data.materials:
    if m.name.startswith("glow_") and m.use_nodes:
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Emission Strength"].default_value = 2.2
MOUNTED = {"whiteboard", "projector_screen", "wall_screen", "mirror", "sign", "hanging_sign", "call_panel", "lantern",
           "elevator_door", "door_leaf", "door_frame", "mural"}
items = [ob for ob in imported if ob.name.startswith("F_") and ob.type == "EMPTY"]
vl = bpy.context.view_layer
SIGN_GROUPS = [o for o in imported if o.name.split(".")[0] in ("signs", "murals")]   # before the joins remove objects
# speed: merge the parts of every item into one mesh (EEVEE re-syncs every object each frame).
# glTF shares mesh data between items, so each part gets its own copy before the join.
for ob in items:
    kids = [c for c in ob.children if c.type == "MESH"]
    if len(kids) < 2:
        continue
    for c in kids:
        c.data = c.data.copy()
    with bpy.context.temp_override(active_object=kids[0], selected_editable_objects=kids, selected_objects=kids):
        bpy.ops.object.join()
for ob in items:
    typ = ob.name.split("_", 2)[2]
    base = ob.location.copy()
    u = (base.x + W / 2) / W
    t = T["drop"] + u * 3.8 + rng.random() * 0.7
    up = Vector((0, 0, 10))
    key(ob, "location", 1, base + up)
    key(ob, "scale", 1, (0.001, 0.001, 0.001))
    key(ob, "scale", sec(t), (0.001, 0.001, 0.001))
    key(ob, "location", sec(t), base + up)
    key(ob, "scale", sec(t) + 1, (1, 1, 1))
    key(ob, "location", sec(t + 0.42), base)                       # impact
    key(ob, "location", sec(t + 0.52), base + Vector((0, 0, 0.14)))  # bounce
    key(ob, "location", sec(t + 0.62), base)
    if typ in MOUNTED:                      # these would float above cut walls
        key(ob, "scale", sec(T["cut"] + 0.2), (1, 1, 1))
        key(ob, "scale", sec(T["cut"] + 0.5), (0.001, 0.001, 0.001))
        key(ob, "scale", sec(T["final"] + 0.8), (0.001, 0.001, 0.001))
        key(ob, "scale", sec(T["final"] + 1.2), (1, 1, 1))
for ob in SIGN_GROUPS:      # signs, murals
        key(ob, "scale", 1, (0.001, 0.001, 0.001)); key(ob, "scale", sec(T["drop_end"] - 0.5), (0.001, 0.001, 0.001))
        key(ob, "scale", sec(T["drop_end"]), (1, 1, 1))
        key(ob, "scale", sec(T["cut"] + 0.2), (1, 1, 1)); key(ob, "scale", sec(T["cut"] + 0.5), (0.001, 0.001, 0.001))
        key(ob, "scale", sec(T["final"] + 0.8), (0.001, 0.001, 0.001)); key(ob, "scale", sec(T["final"] + 1.2), (1, 1, 1))

# ---------------------------------------------------------------------------------------------
# navigation: Dijkstra on the exported network (same graph as the notebook)
# ---------------------------------------------------------------------------------------------
ADJ = {}
for e in DATA["network"]["edges"]:
    ADJ.setdefault(e["a"], []).append((e["b"], e["length"]))
    ADJ.setdefault(e["b"], []).append((e["a"], e["length"]))


def dijkstra(sources):
    dist = {s: 0.0 for s in sources}
    prev = {}
    pq = [(0.0, s) for s in sources]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, 1e18):
            continue
        for v, w in ADJ[u]:
            if d + w < dist.get(v, 1e18):
                dist[v] = d + w; prev[v] = u
                heapq.heappush(pq, (d + w, v))
    return dist, prev


def path_from(prev, node):
    out = [node]
    while out[-1] in prev:
        out.append(prev[out[-1]])
    return out          # node -> source


def tube(name, pts, color, depth, z, strength, t0, t1):
    ob = curve_obj(name, [(pts, False)], color, depth, z, strength)
    ob.data.bevel_factor_mapping_end = "SPLINE"
    cu = ob.data
    cu.bevel_factor_end = 0; cu.keyframe_insert("bevel_factor_end", frame=sec(t0))
    cu.bevel_factor_end = 1; cu.keyframe_insert("bevel_factor_end", frame=sec(t1))
    return ob


WAYS = DATA["waysOut"]
dist, prev = dijkstra(WAYS)
r104 = [nodes[n]["pos"] for n in path_from(prev, "D-A104")]
route = tube("route_A104", r104, "#20e070", 0.16, 0.25, 9.0, T["route"], T["route"] + 2.2)
key_hide(route, 1, True); key_hide(route, sec(T["route"]), False); key_hide(route, sec(T["stepfree"]), True)
# SE-W blocked: red marker + the re-route
mk = bpy.data.objects.new("blocked_SE-W", disc_me.copy())
mk.data.materials.append(mat_basic("blocked", "#ff2a2a", 0.3, emit="#ff2a2a", strength=8))
mk.location = P(*nodes["SE-W"]["pos"], 1.3)
mk.scale = (2.0, 2.0, 40)
C_FX.objects.link(mk)
key_hide(mk, 1, True); key_hide(mk, sec(T["block"]), False); key_hide(mk, sec(T["stepfree"]), True)
dist2, prev2 = dijkstra([w for w in WAYS if w != "SE-W"])
r104b = [nodes[n]["pos"] for n in path_from(prev2, "D-A104")]
route2 = tube("route_A104_blocked", r104b, "#ffb020", 0.16, 0.27, 9.0, T["block"] + 0.2, T["block"] + 2.4)
key_hide(route2, 1, True); key_hide(route2, sec(T["block"] + 0.2), False); key_hide(route2, sec(T["stepfree"]), True)

# evacuation: people walk from seats to the nearest OPEN way out (SE-W blocked)
seats = [f for f in DATA["furniture"] if f["type"] in ("desk_chair", "hall_seat", "office_chair")]
rng.shuffle(seats)
bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.16, location=(0, 0, 1.55))
head = bpy.context.active_object
bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.17, depth=1.3, location=(0, 0, 0.65))
body = bpy.context.active_object
head.select_set(True); body.select_set(True); bpy.context.view_layer.objects.active = body
bpy.ops.object.join()
person_me = body.data
bpy.data.objects.remove(body)
M_PERSON = mat_basic("person", "#ff4d3a", 0.4, emit="#ff4d3a", strength=1.5)
doors_of = {}
for d in DATA["doors"]:
    doors_of.setdefault(d["connects_to"], []).append(d["name"])
for k, seat in enumerate(seats[:90]):
    ds = [d for d in doors_of.get(seat["space"], []) if d in dist2]
    if not ds:
        continue
    door = min(ds, key=lambda d: math.dist(seat["pos"], nodes[d]["pos"]) + dist2[d])
    pts = [seat["pos"]] + [nodes[n]["pos"] for n in path_from(prev2, door)]
    ob = bpy.data.objects.new(f"person_{k}", person_me)
    if not ob.data.materials:
        ob.data.materials.append(M_PERSON)
    C_PEOPLE.objects.link(ob)
    speed = 1.3 * (0.85 + rng.random() * 0.3) * 3.2           # 3.2x speed-up (said in the caption)
    delay = rng.random() * 0.8
    cum = [0.0]
    for a, b in zip(pts[:-1], pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    t_start = T["people"] + delay
    key_hide(ob, 1, True); key_hide(ob, sec(T["people"]), False)
    step = 0.2
    t = 0.0
    while True:
        s = t * speed
        if s >= cum[-1]:
            key(ob, "location", sec(t_start + t), P(*pts[-1], 0.05))
            key_hide(ob, sec(t_start + t) + 1, True)
            break
        i = max(j for j in range(len(cum)) if cum[j] <= s)
        i = min(i, len(pts) - 2)
        k2 = (s - cum[i]) / max(1e-6, cum[i + 1] - cum[i])
        x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k2
        y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k2
        key(ob, "location", sec(t_start + t), P(x, y, 0.05))
        t += step
    key_hide(ob, sec(T["stepfree"]), True)

# ---------------------------------------------------------------------------------------------
# people: articulated, smooth CG students (clothes, hair, backpack) with a procedural walk cycle
# and a head that looks around
# ---------------------------------------------------------------------------------------------
C_CAST = col("Cast")


def ellipsoid(name, parent, size, offset, mat, seg=28, subsurf=True):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=1)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    ob.location = offset
    ob.parent = parent
    for c in ob.users_collection:
        c.objects.unlink(ob)
    C_CAST.objects.link(ob)
    ob.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    if subsurf:
        sub = ob.modifiers.new("sub", "SUBSURF"); sub.levels = 1; sub.render_levels = 1
    return ob


def jnt(name, parent, loc):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.05
    e.parent = parent
    e.location = loc
    e.rotation_mode = "XYZ"
    C_CAST.objects.link(e)
    return e


SKIN = mat_basic("skin", "#c8956f", 0.45)
HAIR = mat_basic("hair", "#1b1613", 0.55)
TROUSERS = mat_basic("trousers", "#262a35", 0.7)
SHOES = mat_basic("shoes", "#f2f2f0", 0.4)
BAG = mat_basic("backpack", "#c9a227", 0.5)


def make_person(prefix, shirt_hex, bag=True):
    shirt = mat_basic(prefix + "shirt", shirt_hex, 0.6)
    p = {}
    root = jnt(prefix + "root", None, (0, 0, 0))
    pel = jnt(prefix + "pelvis", root, (0, 0, 0.98))
    ellipsoid(prefix + "hips", pel, (0.165, 0.11, 0.11), (0, 0, 0.0), TROUSERS)
    chest = jnt(prefix + "chest", pel, (0, 0, 0.1))
    ellipsoid(prefix + "waist", chest, (0.145, 0.095, 0.13), (0, 0, 0.12), shirt)
    ellipsoid(prefix + "torso", chest, (0.2, 0.12, 0.21), (0, 0, 0.36), shirt)
    if bag:
        ellipsoid(prefix + "bag", chest, (0.15, 0.08, 0.19), (0, -0.16, 0.34), BAG)
    neck = jnt(prefix + "neck", chest, (0, 0, 0.56))
    ellipsoid(prefix + "neck_m", neck, (0.052, 0.052, 0.07), (0, 0, 0.04), SKIN)
    ellipsoid(prefix + "head", neck, (0.092, 0.108, 0.122), (0, 0.012, 0.2), SKIN)
    ellipsoid(prefix + "hair", neck, (0.098, 0.112, 0.09), (0, -0.006, 0.252), HAIR)
    ellipsoid(prefix + "nose", neck, (0.014, 0.02, 0.022), (0, 0.118, 0.19), SKIN, 12, False)
    for side, sx in (("L", -1), ("R", 1)):
        sh = jnt(prefix + "shoulder" + side, chest, (sx * 0.215, 0, 0.5))
        ellipsoid(prefix + "deltoid" + side, sh, (0.07, 0.07, 0.075), (0, 0, -0.02), shirt)
        ellipsoid(prefix + "upperarm" + side, sh, (0.054, 0.054, 0.17), (0, 0, -0.15), shirt)
        el = jnt(prefix + "elbow" + side, sh, (0, 0, -0.31))
        ellipsoid(prefix + "elbowj" + side, el, (0.046, 0.046, 0.05), (0, 0, 0), shirt)
        ellipsoid(prefix + "forearm" + side, el, (0.043, 0.043, 0.16), (0, 0, -0.14), SKIN)
        ellipsoid(prefix + "wrist" + side, el, (0.032, 0.032, 0.04), (0, 0, -0.29), SKIN)
        ellipsoid(prefix + "hand" + side, el, (0.034, 0.05, 0.075), (0, 0.005, -0.33), SKIN)
        hp = jnt(prefix + "hip" + side, pel, (sx * 0.092, 0, -0.03))
        ellipsoid(prefix + "hipj" + side, hp, (0.085, 0.085, 0.09), (0, 0, -0.02), TROUSERS)
        ellipsoid(prefix + "thigh" + side, hp, (0.082, 0.082, 0.25), (0, 0, -0.21), TROUSERS)
        kn = jnt(prefix + "knee" + side, hp, (0, 0, -0.45))
        ellipsoid(prefix + "kneej" + side, kn, (0.066, 0.066, 0.07), (0, 0, 0), TROUSERS)
        ellipsoid(prefix + "shin" + side, kn, (0.064, 0.064, 0.235), (0, 0, -0.2), TROUSERS)
        ellipsoid(prefix + "anklej" + side, kn, (0.05, 0.05, 0.06), (0, 0, -0.42), TROUSERS)
        an = jnt(prefix + "ankle" + side, kn, (0, 0, -0.44))
        ellipsoid(prefix + "foot" + side, an, (0.052, 0.125, 0.04), (0, 0.05, -0.025), SHOES)
        p[side] = (sh, el, hp, kn, an)
    p.update(root=root, pelvis=pel, chest=chest, neck=neck)
    return p


def pose(p, frame, phase, k, yaw=0.0, pitch=0.0):
    """walk pose; k = stride (0 standing .. 1 walking); yaw/pitch = head looking around"""
    s = math.sin(phase)
    for side, sign in (("L", 1), ("R", -1)):
        sh, el, hp, kn, an = p[side]
        sw = sign * s
        hp.rotation_euler = Euler((0.42 * sw * k, 0, 0))
        knee = max(0.0, math.sin(phase * sign + (0 if sign > 0 else math.pi) + 1.2)) if k > 0 else 0
        kn.rotation_euler = Euler((-0.75 * knee * k - 0.04, 0, 0))
        an.rotation_euler = Euler((0.15 * knee * k, 0, 0))
        sh.rotation_euler = Euler((-0.38 * sw * k, sign * 0.07, 0))
        el.rotation_euler = Euler((0.28 + 0.18 * k * max(0, -sw), 0, 0))
        for j in (hp, kn, an, sh, el):
            j.keyframe_insert("rotation_euler", frame=frame)
    p["pelvis"].location = (0, 0, 0.98 + 0.035 * abs(math.cos(phase)) * k - 0.02 * k)
    p["pelvis"].rotation_euler = Euler((0, 0.04 * s * k, 0.08 * s * k))
    p["chest"].rotation_euler = Euler((0.04 * k, -0.04 * s * k, -0.12 * s * k + yaw * 0.25))
    p["neck"].rotation_euler = Euler((pitch, 0, yaw * 0.75))
    for j, path in ((p["pelvis"], "location"), (p["pelvis"], "rotation_euler"), (p["chest"], "rotation_euler"),
                    (p["neck"], "rotation_euler")):
        j.keyframe_insert(path, frame=frame)


def walk_along(p, pts, t0, t1, look=(), still_tail=0.8):
    """walk p along pts (data meters) between t0 and t1; look = [(t, yaw, pitch)] head targets"""
    cum = [0.0]
    for a, b in zip(pts[:-1], pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    speed = cum[-1] / max(0.5, t1 - t0 - still_tail)
    f0, f1 = sec(t0), sec(t1)
    heading, phase = None, 0.0
    looks = sorted(look)

    def at(s):
        i = min(max(j for j in range(len(cum)) if cum[j] <= s), len(pts) - 2)
        u = (s - cum[i]) / max(1e-6, cum[i + 1] - cum[i])
        return pts[i][0] + (pts[i + 1][0] - pts[i][0]) * u, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * u

    for f in range(f0, f1 + 1):
        t = (f - f0) / FPS
        s = min(cum[-1], t * speed)
        moving = s < cum[-1] - 0.02
        k = min(1.0, t / 0.5) if moving else max(0.0, 1.0 - (t - cum[-1] / speed) / 0.4)
        x, y = at(s)
        x2, y2 = at(min(cum[-1], s + 0.9))
        want = math.atan2(-(x2 - x), (y2 - y)) if (abs(x2 - x) + abs(y2 - y)) > 1e-4 else (heading or 0.0)
        heading = want if heading is None else heading + math.atan2(math.sin(want - heading), math.cos(want - heading)) * 0.14
        p["root"].location = P(x, y, 0.05)
        p["root"].rotation_euler = Euler((0, 0, heading))
        p["root"].keyframe_insert("location", frame=f)
        p["root"].keyframe_insert("rotation_euler", frame=f)
        phase += (1.0 / FPS) * speed * 4.3 * (1 if k > 0.01 else 0)
        # head: ease between look targets
        tt = t0 + t
        yaw = pitch = 0.0
        for (ta, ya, pa), (tb, yb, pb) in zip([(t0, 0, 0)] + looks, looks + [(t1 + 9, 0, 0)]):
            if ta <= tt <= tb:
                w = smooth((tt - ta) / max(0.2, min(1.0, tb - ta)))
                yaw, pitch = ya + (yb - ya) * w, pa + (pb - pa) * w
                break
        pose(p, f, phase, k, yaw, pitch)
    return speed


def show_only(objs_prefix, t0, t1):
    for o in C_CAST.objects:
        if o.name.startswith(objs_prefix) and o.type == "MESH":
            key_hide(o, 1, True); key_hide(o, sec(t0), False); key_hide(o, sec(t1), True)


# the hero: walks west along the main corridor under the lanterns, looks around (signs, lanterns,
# the mural), turns north and enters Lecture Hall A1 through its front (SW) door
spine_y = min((n for n in nodes.values() if n["type"] == "Junction"), key=lambda n: abs(n["pos"][0] - 20))["pos"][1]
d_sw = next(d for d in DATA["doors"] if d["name"] == "D-A1-SW")
HERO_PATH = [(23.5, spine_y), (d_sw["pos"][0], spine_y), (d_sw["pos"][0], d_sw["pos"][1] - 0.3),
             (d_sw["pos"][0] + 0.7, d_sw["pos"][1] + 1.3), (d_sw["pos"][0] + 1.6, d_sw["pos"][1] + 2.4)]
HERO = make_person("hero_", "#a8192e")
tw = T["walk"]
walk_along(HERO, HERO_PATH, tw, T["walk_end"],
           look=[(tw + 0.8, 0.0, 0.0), (tw + 1.5, 0.8, 0.0), (tw + 2.4, 0.75, 0.0),      # left: classroom doors
                 (tw + 3.0, 0.1, -0.38), (tw + 4.0, 0.15, -0.4),                           # up: the lanterns
                 (tw + 4.8, -1.0, -0.05), (tw + 7.0, -0.95, -0.05),                        # right: the mural
                 (tw + 8.0, 0.0, 0.0), (tw + 10.6, 0.3, -0.2), (tw + 12.4, -0.3, -0.3)])   # the hall's tiers
show_only("hero_", tw - 0.3, T["walk_end"] + 0.3)
# other students, so the building feels alive
EXTRAS = [("ex1_", "#2f6fb6", [(20.0, spine_y - 0.9), (34.0, spine_y - 0.9)]),
          ("ex2_", "#3f8f5a", [(23.0, 31.0), (23.0, spine_y + 1.2), (30.0, spine_y + 1.2)]),
          ("ex3_", "#e8e2d6", [(11.5, spine_y + 0.8), (17.0, spine_y + 0.8)])]
for pre, colr, pts in EXTRAS:
    pp = make_person(pre, colr, bag=pre != "ex3_")
    walk_along(pp, pts, tw - 0.2, T["walk_end"], look=[(tw + 3, 0.5, 0), (tw + 6, -0.4, 0), (tw + 9, 0, 0)], still_tail=0.2)
    show_only(pre, tw - 0.3, T["walk_end"] + 0.3)

# ---------------------------------------------------------------------------------------------
# camera: one camera, a tracked target, keyed per shot (dynamic drone / crane / dolly moves)
# ---------------------------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 30
cam_data.clip_start = 0.05
cam_data.clip_end = 900
CAM = bpy.data.objects.new("cam", cam_data)
C_FX.objects.link(CAM)
S.camera = CAM
TGT = bpy.data.objects.new("cam_target", None)
C_FX.objects.link(TGT)
tc = CAM.constraints.new("TRACK_TO"); tc.target = TGT; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
cam_data.dof.use_dof = True
cam_data.dof.focus_object = TGT


def shot(t, eye, at, lens=None, fstop=None):
    f = sec(t)
    CAM.location = eye; CAM.keyframe_insert("location", frame=f)
    TGT.location = at; TGT.keyframe_insert("location", frame=f)
    if lens:
        cam_data.lens = lens; cam_data.keyframe_insert("lens", frame=f)
    if fstop:
        cam_data.dof.aperture_fstop = fstop; cam_data.dof.keyframe_insert("aperture_fstop", frame=f)


V = Vector
TITLE_Z = 46.0
# 0-4.3 s: in the night sky, push in on the 3D title, fly through it, dive onto the plaque
shot(0.0, V((0, -70, TITLE_Z + 2)), V((0, -14, TITLE_Z)), 30, 9)
shot(2.7, V((0, -42, TITLE_Z + 0.6)), V((0, -14, TITLE_Z)), 30, 9)
shot(3.6, V((0, -17, TITLE_Z - 1.5)), V((0, 0, 0)), 28, 16)
shot(4.8, V((0, -4, 60)), V((0, 0, 0)), 30, 16)
# 5.4-11 s: glide over the plaque while the GIS layers draw themselves
shot(5.8, P(4, 8.5, 5.5), P(18, 17, 0), 24, 4)
shot(8.6, P(30, 9.5, 6.0), P(44, 18, 0), 24, 4)
shot(11.0, P(56, 4.0, 13.0), P(40, 18, 0), 24, 8)
# 11.5-19 s: the scan beam sweeps, the walls rise behind it; the camera races along with the beam
shot(12.0, P(-8, -12, 15), P(14, 18, 1.5), 24, 11)
shot(15.4, P(30, -16, 13), P(36, 18, 1.5), 24, 11)
shot(18.8, P(72, -6, 17), P(46, 19, 1.0), 24, 12)
# 19-26 s: furniture rains in; drone sweep around and up, then the reveal
shot(21.4, P(70, 36, 22), P(40, 19, 0), 26, 14)
shot(23.8, P(34, 52, 34), P(36, 19, 0), 28, 16)
shot(26.4, P(2, 44, 40), P(36, 18, 0), 28, 16)
# 27.4-41 s: the student; low dolly at the feet, over the shoulder, from the front, crane in the hall
CAM_FOLLOW = []
for t in [tw + i * 0.5 for i in range(0, 28)]:
    if t > T["walk_end"]:
        break
    bpy.context.scene.frame_set(sec(t))
    loc = HERO["root"].matrix_world.translation.copy()
    fwd = HERO["root"].matrix_world.to_3x3() @ V((0, 1, 0))
    right = HERO["root"].matrix_world.to_3x3() @ V((1, 0, 0))
    dt = t - tw
    if dt < 2.0:                                   # low tracking shot beside the feet
        eye = loc - fwd * 1.4 + right * 1.0 + V((0, 0, 0.4)); at = loc + fwd * 1.0 + V((0, 0, 0.6)); lens, fs = 24, 2.0
    elif dt < 4.6:                                 # over the shoulder, lanterns ahead
        eye = loc - fwd * 3.0 + right * 0.7 + V((0, 0, 2.0)); at = loc + fwd * 3.5 + V((0, 0, 1.5)); lens, fs = 26, 2.8
    elif dt < 7.8:                                 # from the front: he walks toward us, looking at the mural
        eye = loc + fwd * 3.8 + right * 0.5 + V((0, 0, 1.5)); at = loc + V((0, 0, 1.45)); lens, fs = 35, 2.0
    elif dt < 9.6:                                 # wide, from the corridor, as he turns to the hall door
        eye = P(13.5, 15.4, 2.7); at = loc + V((0, 0, 1.2)); lens, fs = 24, 4
    else:                                          # inside the hall: he walks in, the camera cranes up
        k = smooth((dt - 9.6) / 4.0)
        eye = P(13.0 + 2.0 * k, 24.0 + 2.5 * k, 2.6 + 4.5 * k); at = loc + V((0, 0, 1.2 - 0.4 * k)); lens, fs = 22, 4
    shot(t, eye, at, lens, fs)
# 41.5-54.6 s: wayfinding in cutaway, fast drone moves
shot(T["cut"] + 0.5, P(18, -10, 30), P(24, 18, 0), 28, 16)
shot(T["route"] + 2.6, P(36, -4, 26), P(26, 20, 0), 28, 16)
shot(T["block"] + 0.2, P(40, -8, 34), P(25, 18, 0), 28, 16)
shot(T["people_end"], P(56, -14, 44), P(34, 18, 0), 28, 16)
shot(T["stepfree"] + 0.6, P(38, -16, 34), P(38, 20, 6), 28, 16)
shot(T["final"], P(42, -14, 32), P(38, 20, 6), 28, 16)
shot(T["end"], P(38, -30, 40), P(38, 20, 9), 30, 16)
for fc in (CAM.animation_data.action.fcurves if CAM.animation_data else []):
    for kp in fc.keyframe_points:
        kp.interpolation = "BEZIER"; kp.easing = "AUTO"
for fc in (TGT.animation_data.action.fcurves if TGT.animation_data else []):
    for kp in fc.keyframe_points:
        kp.interpolation = "BEZIER"; kp.easing = "AUTO"

# ---------------------------------------------------------------------------------------------
# graphics: 3D titles, the scan beam, floating numbers
# ---------------------------------------------------------------------------------------------
def font_file(name):
    p = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", name)
    return bpy.data.fonts.load(p) if os.path.exists(p) else None


F3D = font_file("segoeuib.ttf") or font_file("arialbd.ttf")
M_GOLD = mat_basic("gold_title", "#e0b65a", 0.18, 1.0, emit="#ffcf6a", strength=2.2)
M_GOLD_SOFT = mat_basic("gold_soft", "#f1e6cc", 0.3, 0.0, emit="#fff1cf", strength=1.2)


def text3d(name, s, loc, size, mat, extrude=0.18, rot=(math.radians(68), 0, 0)):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = s
    if F3D:
        cu.font = F3D
    cu.size = size
    cu.extrude = extrude
    cu.bevel_depth = extrude * 0.18
    cu.bevel_resolution = 3
    cu.align_x = "CENTER"; cu.align_y = "CENTER"
    ob = bpy.data.objects.new(name, cu)
    ob.data.materials.append(mat)
    ob.location = loc
    ob.rotation_euler = rot
    C_FX.objects.link(ob)
    return ob


def letters(name, s, loc, size, mat, t0, stagger=0.06, extrude=0.25):
    """3D title as separate letters that fly in one after another"""
    ob = text3d(name, s, loc, size, mat, extrude)
    bpy.ops.object.select_all(action="DESELECT")
    vl.objects.active = ob; ob.select_set(True)
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
    parts = [o for o in bpy.context.selected_objects]
    for o in parts:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); vl.objects.active = o
        bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    parts.sort(key=lambda o: o.location.x)
    for i, o in enumerate(parts):
        fin = o.location.copy()
        t = t0 + i * stagger
        key(o, "scale", 1, (0.001, 0.001, 0.001)); key(o, "scale", sec(t), (0.001, 0.001, 0.001))
        key(o, "location", sec(t), fin + Vector((0, -6, -2)))
        key(o, "rotation_euler", sec(t), (math.radians(90) - 1.4, 0, 0.6))
        key(o, "scale", sec(t + 0.45), (1, 1, 1))
        key(o, "location", sec(t + 0.55), fin)
        key(o, "rotation_euler", sec(t + 0.55), (math.radians(90), 0, 0))
    return parts


title_a = letters("title_main", "ECU BUILDING A", V((0, -14, TITLE_Z + 1.6)), 5.0, M_GOLD, 0.1, 0.045, 0.45)
title_b = letters("title_sub", "1ST FLOOR  ·  FROM DATA TO 3D", V((0, -14, TITLE_Z - 3.4)), 1.5, M_GOLD_SOFT, 1.1, 0.02, 0.1)
for o in title_a + title_b:
    key_hide(o, 1, False); key_hide(o, sec(3.75), True)
# a warm key light on the title in the night sky
tl = bpy.data.lights.new("title_light", "AREA"); tl.energy = 9000; tl.size = 12; tl.color = hex_rgb("#ffd9a0")
tlo = bpy.data.objects.new("title_light", tl); tlo.location = V((0, -40, TITLE_Z + 14)); C_FX.objects.link(tlo)
tlo.rotation_euler = (math.radians(58), 0, 0)
key_hide(tlo, 1, False); key_hide(tlo, sec(3.8), True)

# the scan beam: a sheet of light sweeping west -> east; the walls rise right behind it
beam_me = bpy.data.meshes.new("beam")
D = maxy - miny + 12
beam_me.from_pydata([(0, -D / 2, 0), (0, D / 2, 0), (0, D / 2, 7), (0, -D / 2, 7)], [], [(0, 1, 2, 3)])
beam = bpy.data.objects.new("scan_beam", beam_me)
mb = bpy.data.materials.new("beam")
mb.use_nodes = True
bn = mb.node_tree
for nd in list(bn.nodes):
    if nd.type == "BSDF_PRINCIPLED":
        bn.nodes.remove(nd)
grad = bn.nodes.new("ShaderNodeTexGradient")
tco = bn.nodes.new("ShaderNodeTexCoord")
sep = bn.nodes.new("ShaderNodeSeparateXYZ")
bn.links.new(tco.outputs["Generated"], sep.inputs[0])
ramp = bn.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (1, 1, 1, 1)
ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = (0, 0, 0, 1)
bn.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
emb = bn.nodes.new("ShaderNodeEmission"); emb.inputs["Color"].default_value = (*hex_rgb("#7fe6ff"), 1)
emb.inputs["Strength"].default_value = 6.0
trb = bn.nodes.new("ShaderNodeBsdfTransparent")
mxb = bn.nodes.new("ShaderNodeMixShader")
bn.links.new(ramp.outputs["Color"], mxb.inputs[0])
bn.links.new(trb.outputs[0], mxb.inputs[1]); bn.links.new(emb.outputs[0], mxb.inputs[2])
bn.links.new(mxb.outputs[0], bn.nodes["Material Output"].inputs["Surface"])
try:
    mb.surface_render_method = "BLENDED"
except AttributeError:
    mb.blend_method = "BLEND"
beam_me.materials.append(mb)
C_FX.objects.link(beam)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.06, depth=D)
line = bpy.context.active_object; line.name = "scan_line"; line.rotation_euler = (math.radians(90), 0, 0)
line.parent = beam; line.location = (0, 0, 0.12)
line.data.materials.append(mat_basic("scan_line", "#bff4ff", 0.2, emit="#bff4ff", strength=25))
wave_end = T["rise"] + (T["rise_end"] - T["rise"]) * 0.65
key(beam, "location", sec(T["rise"] - 0.3), V((-W / 2 - 4, 0, 0)))
key(beam, "location", sec(wave_end + 0.6), V((W / 2 + 4, 0, 0)))
for fc in beam.animation_data.action.fcurves:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"
for o in (beam, line):
    key_hide(o, 1, True); key_hide(o, sec(T["rise"] - 0.3), False); key_hide(o, sec(wave_end + 0.7), True)

# floating numbers above the building
M_NUM_G = mat_basic("num_green", "#3ff58a", 0.3, emit="#3ff58a", strength=5)
M_NUM_O = mat_basic("num_orange", "#ffb020", 0.3, emit="#ffb020", strength=5)
M_NUM_B = mat_basic("num_blue", "#7fb8ff", 0.3, emit="#9cc8ff", strength=4)


def pop(ob, t0, t1, s=1.0):
    key(ob, "scale", 1, (0.001,) * 3); key(ob, "scale", sec(t0), (0.001,) * 3)
    key(ob, "scale", sec(t0 + 0.35), (s * 1.15,) * 3); key(ob, "scale", sec(t0 + 0.5), (s,) * 3)
    key(ob, "scale", sec(t1 - 0.3), (s,) * 3); key(ob, "scale", sec(t1), (0.001,) * 3)


sew = nodes["SE-W"]["pos"]
n1 = text3d("num_route", "23.4 m", P(sew[0] + 2, sew[1] + 3.0, 5.5), 3.2, M_NUM_G)
pop(n1, T["route"] + 2.0, T["block"] + 0.1)
n2 = text3d("num_block", "STAIRWELL BLOCKED:  35.1 m  (+11.7 m)", P(sew[0] + 8, sew[1] + 2.0, 8.0), 2.6, M_NUM_O, 0.25, (math.radians(62), 0, 0))
pop(n2, T["block"] + 0.6, T["stepfree"])
n3 = text3d("num_stepfree_a", "9.8 m", P(24, 24, 11), 5.2, M_NUM_G, 0.35)
n4 = text3d("num_stepfree_arrow", "→", P(38, 24, 11), 5.2, M_GOLD_SOFT, 0.35)
n5 = text3d("num_stepfree_b", "22.1 m", P(53, 24, 11), 5.2, M_NUM_B, 0.35)
n6 = text3d("num_stepfree_lbl", "AVERAGE WALK TO SAFETY:  WITH STAIRS  vs  STEP-FREE", P(38, 24, 7.0), 1.5, M_GOLD_SOFT, 0.08)
for i, o in enumerate((n3, n4, n5, n6)):
    pop(o, T["stepfree"] + 0.3 + i * 0.35, T["final"] + 0.2)
# the title returns at the end, floating above the building
e_title = text3d("end_title3d", "ECU BUILDING A", P(38, 26, 14), 6.0, M_GOLD, 0.4)
pop(e_title, T["final"] + 0.6, T["end"] + 1)

# ---------------------------------------------------------------------------------------------
# light: a sunrise over the build, soft daylight after
# ---------------------------------------------------------------------------------------------
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.angle = math.radians(2.0)
SUN = bpy.data.objects.new("sun", sun_d)
C_FX.objects.link(SUN)
world = bpy.data.worlds.new("world")
S.world = world
world.use_nodes = True
wn = world.node_tree
bg = wn.nodes["Background"]
try:
    sky = wn.nodes.new("ShaderNodeTexSky"); sky.sky_type = "NISHITA"
    wn.links.new(sky.outputs["Color"], bg.inputs["Color"])
except Exception:
    sky = None
for t, elev, az, energy, strength, warm in ((0, -3.0, 200, 0.0, 0.02, "#ff9a5a"), (4.5, 0.5, 200, 0.35, 0.06, "#ff9a5a"),
                                           (11.5, 4.0, 205, 1.6, 0.16, "#ffb070"),
                                           (22.0, 26.0, 222, 4.5, 0.32, "#fff0d8"), (60.0, 36.0, 232, 4.8, 0.34, "#fff4e6")):
    f = sec(t)
    SUN.rotation_euler = Euler((math.radians(90 - elev), 0, math.radians(az)))
    SUN.keyframe_insert("rotation_euler", frame=f)
    sun_d.energy = energy; sun_d.keyframe_insert("energy", frame=f)
    sun_d.color = hex_rgb(warm); sun_d.keyframe_insert("color", frame=f)
    bg.inputs["Strength"].default_value = strength; bg.inputs["Strength"].keyframe_insert("default_value", frame=f)
    if sky:
        sky.sun_elevation = math.radians(elev); sky.keyframe_insert("sun_elevation", frame=f)
        sky.sun_rotation = math.radians(az); sky.keyframe_insert("sun_rotation", frame=f)

# ---------------------------------------------------------------------------------------------
# render settings: EEVEE, ray-traced reflections, soft shadows, motion blur, bloom, AgX
# ---------------------------------------------------------------------------------------------
def tryset(obj, attr, val):
    try:
        setattr(obj, attr, val)
    except Exception as e:  # noqa: BLE001 - settings differ between Blender versions
        print("skip", attr, e)


S.render.engine = "BLENDER_EEVEE_NEXT"
S.render.resolution_x, S.render.resolution_y = 1920, 1080
E = S.eevee
tryset(E, "taa_render_samples", 24)
tryset(E, "use_raytracing", True)
tryset(E, "ray_tracing_method", "SCREEN")
tryset(E, "use_shadows", True)
tryset(E, "shadow_ray_count", 2)
tryset(E, "use_gtao", True)
tryset(E, "fast_gi_method", "GLOBAL_ILLUMINATION")
tryset(S.render, "use_motion_blur", True)
tryset(S.render, "motion_blur_shutter", 0.4)
tryset(S.view_settings, "view_transform", "AgX")
tryset(S.view_settings, "look", "AgX - Punchy")
tryset(S.view_settings, "exposure", -0.15)
S.use_nodes = True
cn = S.node_tree
rl = cn.nodes["Render Layers"]
comp = cn.nodes["Composite"]
glare = cn.nodes.new("CompositorNodeGlare")
tryset(glare, "glare_type", "BLOOM")
tryset(glare, "quality", "MEDIUM")
tryset(glare, "threshold", 0.9)
tryset(glare, "mix", -0.6)
lens = cn.nodes.new("CompositorNodeLensdist")
for sock in lens.inputs:                       # names differ between versions
    if sock.name.lower().startswith("disp"):
        sock.default_value = 0.012
    elif sock.name.lower().startswith("dist"):
        sock.default_value = -0.008
ell = cn.nodes.new("CompositorNodeEllipseMask"); ell.width, ell.height = 0.95, 0.85
blur = cn.nodes.new("CompositorNodeBlur"); blur.size_x = blur.size_y = 220; blur.use_relative = False
vig = cn.nodes.new("CompositorNodeMixRGB"); vig.blend_type = "MULTIPLY"
vig.inputs[0].default_value = 0.5
cn.links.new(rl.outputs["Image"], glare.inputs["Image"])
cn.links.new(glare.outputs["Image"], lens.inputs["Image"])
cn.links.new(ell.outputs["Mask"], blur.inputs["Image"])
cn.links.new(lens.outputs["Image"], vig.inputs[1])
cn.links.new(blur.outputs["Image"], vig.inputs[2])
cn.links.new(vig.outputs["Image"], comp.inputs["Image"])

# timeline markers = shots (used by edit.py for captions)
for name, t in T.items():
    S.timeline_markers.new(name, frame=sec(t))

out = os.path.join(HERE, "film.blend")
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print("SAVED", out, "objects:", len(bpy.data.objects))
