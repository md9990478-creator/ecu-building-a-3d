"""Write web/public/scene.json (and plan.jpg) from the vector layers.

Run:  python pipeline/export_scene.py
"""
import base64
import json
from pathlib import Path

from shapely.ops import polylabel, unary_union

import config as C
from building_data import METERS_PER_PIXEL, px_to_m
from geometry import build_layers, kind_of, xy
from walls import build_walls
from furniture import CATALOG, SEAT_TYPES, build_furniture

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "public"
NOTEBOOK = ROOT / "source" / "692300119_Mohamed_Dawood_Assignment1.ipynb"
PLAN_SIZE_PX = (1200, 810)


def r(v):
    return round(float(v), C.ROUND)


def ring(coords):
    cs = [[r(x), r(y)] for x, y in coords]
    return cs[:-1] if cs and cs[0] == cs[-1] else cs


def poly_json(g):
    return {"outer": ring(g.exterior.coords), "holes": [ring(i.coords) for i in g.interiors]}


def parts(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 1e-4]


def item_json(it):
    out = {"type": it["type"], "pos": [r(v) for v in it["pos"]], "rot": r(it["rot"]), "z": r(it.get("z", 0)),
           "space": it["space"]}
    for k in ("size", "text", "style", "dir", "steps", "double", "row"):
        if k in it:
            out[k] = [r(v) for v in it[k]] if k == "size" else it[k]
    return out


def slug(name):
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-").replace("--", "-")


def build_scene():
    L = build_layers()
    W = build_walls(L)
    F = build_furniture(L, W)
    pits = unary_union([p["geom"] for p in F.pits]) if F.pits else None
    seats = {}
    for it in F.items:
        if it["type"] in SEAT_TYPES:
            seats[it["space"]] = seats.get(it["space"], 0) + 1

    spaces = []
    for _, row in L.polygons.iterrows():
        g = row.geometry
        lab = polylabel(g, tolerance=0.05)
        spaces.append({"id": slug(row["name"]), "name": row["name"], "category": row["category"],
                       "kind": kind_of(row["name"]), "area_m2": float(row["area_m2"]),
                       **poly_json(g), "centroid": [r(g.centroid.x), r(g.centroid.y)],
                       "label": [r(lab.x), r(lab.y)], "seats": seats.get(row["name"], 0)})
        if pits is not None and g.intersects(pits):          # stair wells: floor with the down flight cut out
            spaces[-1]["floor"] = [poly_json(p) for p in parts(g.difference(pits))]

    walls = [{**poly_json(p["geom"]), "base": r(p["base"]), "height": r(p["height"]), "material": p["material"]}
             for p in W.pieces]
    glass = [{**poly_json(g["geom"]), "base": r(g.get("base", 0)), "height": r(g["height"]), "kind": g.get("kind", "glazing")}
             for g in W.glass]
    doors = [{**d, "pos": [r(v) for v in d["pos"]], "dir": [r(v) for v in d["dir"]]} for d in W.doors]

    name_of = {xy(g): n for n, g in zip(L.points["name"], L.points.geometry)}
    type_of = dict(zip(L.points["name"], L.points["type"]))
    node_id, nodes = {}, []
    for i, n in enumerate(sorted(L.G.nodes)):
        nid = name_of.get(n, f"V{i:02d}")
        node_id[n] = nid
        nodes.append({"id": nid, "pos": [r(n[0]), r(n[1])], "type": type_of.get(nid, "Vertex")})
    edges = [{"a": node_id[a], "b": node_id[b], "length": r(d["length"]), "line": d["line"]}
             for a, b, d in L.G.edges(data=True)]

    ways_out = [n for n, t in zip(L.points["name"], L.points["type"]) if t in ("Exit", "Stair Entry")]
    evac = [{"space": e.space, "door": e.door, "way_out": e.nearest_way_out, "walk_m": float(e.walk_m)}
            for e in L.evac.itertuples()]

    x0, y0 = px_to_m(0, 0)
    x1, y1 = px_to_m(*PLAN_SIZE_PX)
    return {
        "meta": {
            "metersPerPixel": METERS_PER_PIXEL, "wallHeight": C.WALL_HEIGHT,
            "hallWallHeight": C.HALL_WALL_HEIGHT, "doorHeight": C.DOOR_HEIGHT, "wallThickness": C.WALL_T,
            "bounds": [0.0, 0.0, r(L.polygons.total_bounds[2]), r(L.polygons.total_bounds[3])],
            "outline": ring(L.outline.exterior.coords),
            "outlineBounds": [r(v) for v in L.outline.bounds],
            "slab": [poly_json(p) for p in parts(
                unary_union([L.outline, L.polygons.set_index("name").geometry["External Stair (W)"]])
                .difference(pits) if pits is not None else L.outline)],
            "hallBoard": [r(v) for v in F.hall_board_center],
            "plan": {"image": "plan.jpg", "extent": [r(x0), r(y1), r(x1), r(y0)]},   # minX, minY, maxX, maxY
            "source": "ECU Building A, 1st floor wall plaque -> 692300119_Mohamed_Dawood_Assignment1.ipynb",
        },
        "spaces": spaces, "walls": walls, "glass": glass, "doors": doors,
        "windows": [{"space": w["space"], "center": [r(v) for v in w["center"]], "dir": [r(v) for v in w["dir"]],
                     "width": r(w["width"]), "sill": C.WINDOW_SILL, "top": C.WINDOW_TOP} for w in W.windows],
        "network": {"nodes": nodes, "edges": edges},
        "waysOut": ways_out,
        "furniture": [item_json(i) for i in F.items],
        "furnitureTypes": {k: {"w": v[0], "d": v[1], "h": v[2], "mount": v[3], "collide": v[4]}
                           for k, v in CATALOG.items()},
        "tiers": [{"space": t["space"], "kind": t["kind"], "z": r(t["z"]), **poly_json(p)}
                  for t in F.tiers for p in parts(t["geom"])],
        "pits": [{"space": p["space"], "depth": r(p["depth"]), **poly_json(p["geom"])} for p in F.pits],
        "checks": {"evac": evac, "evacMean": round(float(L.evac["walk_m"].mean()), 1),
                   "evacStepFree": [{"space": x.space, "door": x.door, "way_out": x.nearest_way_out, "walk_m": float(x.walk_m)}
                                    for x in L.evac_step_free.itertuples()],
                   "evacStepFreeMean": round(float(L.evac_step_free["walk_m"].mean()), 1),
                   "minDoorWidth": float(min(d["width"] for d in W.doors if d["type"] != "Stair Entry")),
                   "networkLength": round(float(L.lines["length_m"].sum()), 1)},
    }


def export_plan_image():
    """Decode PLAN_JPEG_B64 (notebook §8) to plan.jpg. Reads the notebook, never writes it."""
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for c in nb["cells"]:
        src = "".join(c["source"])
        if src.lstrip().startswith("#@title Embedded source plan") or "PLAN_JPEG_B64 = \"" in src:
            b64 = src.split('PLAN_JPEG_B64 = "', 1)[1].split('"', 1)[0]
            (OUT / "plan.jpg").write_bytes(base64.b64decode(b64))
            return True
    return False


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    scene = build_scene()
    path = OUT / "scene.json"
    path.write_text(json.dumps(scene, separators=(",", ":")), encoding="utf-8")
    plan = export_plan_image()
    print(f"scene.json: {path.stat().st_size / 1024:.0f} KB · {len(scene['spaces'])} spaces · "
          f"{len(scene['walls'])} wall pieces · {len(scene['glass'])} glass · {len(scene['doors'])} doors · "
          f"plan.jpg {'ok' if plan else 'missing'}")


if __name__ == "__main__":
    main()
