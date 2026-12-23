"""Write web/public/scene.json (Building A), campus.json (A + B + links) and plan.jpg from the vector layers.

Run:  python pipeline/export_scene.py
"""
import base64
import json
from pathlib import Path

from shapely.ops import polylabel, unary_union

import building_b_data as B
import config as C
from building_data import METERS_PER_PIXEL, px_to_m
from campus import build_campus
from geometry import build_layers, kind_of, node_ids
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


def space_json(row, seats, pits):
    g = row.geometry
    lab = polylabel(g, tolerance=0.05)
    out = {"id": slug(row["name"]), "name": row["name"], "category": row["category"],
           "kind": kind_of(row["name"]), "area_m2": float(row["area_m2"]),
           **poly_json(g), "centroid": [r(g.centroid.x), r(g.centroid.y)],
           "label": [r(lab.x), r(lab.y)], "seats": seats.get(row["name"], 0)}
    if pits is not None and g.intersects(pits):          # stair wells: floor with the down flight cut out
        out["floor"] = [poly_json(p) for p in parts(g.difference(pits))]
    return out


def network_json(points, G, id_of):
    """Nodes and edges of a graph; id_of: node (x, y) -> id."""
    type_of = dict(zip(points["name"], points["type"]))
    nodes = [{"id": id_of[n], "pos": [r(n[0]), r(n[1])], "type": type_of.get(id_of[n], "Vertex")}
             for n in sorted(G.nodes)]
    edges = [{"a": id_of[a], "b": id_of[b], "length": r(d["length"]), "line": d["line"]}
             for a, b, d in G.edges(data=True)]
    return nodes, edges


def evac_json(table):
    return [{"space": e.space, "door": e.door, "way_out": e.nearest_way_out, "walk_m": float(e.walk_m)}
            for e in table.itertuples()]


def seat_counts(items):
    seats = {}
    for it in items:
        if it["type"] in SEAT_TYPES:
            seats[it["space"]] = seats.get(it["space"], 0) + 1
    return seats


def walls_json(W):
    walls = [{**poly_json(p["geom"]), "base": r(p["base"]), "height": r(p["height"]), "material": p["material"]}
             for p in W.pieces]
    glass = [{**poly_json(g["geom"]), "base": r(g.get("base", 0)), "height": r(g["height"]), "kind": g.get("kind", "glazing")}
             for g in W.glass]
    doors = [{**d, "pos": [r(v) for v in d["pos"]], "dir": [r(v) for v in d["dir"]]} for d in W.doors]
    windows = [{"space": w["space"], "center": [r(v) for v in w["center"]], "dir": [r(v) for v in w["dir"]],
                "width": r(w["width"]), "sill": C.WINDOW_SILL, "top": C.WINDOW_TOP} for w in W.windows]
    return walls, glass, doors, windows


def interior_json(F):
    tiers = [{"space": t["space"], "kind": t["kind"], "z": r(t["z"]), **poly_json(p)}
             for t in F.tiers for p in parts(t["geom"])]
    pits = [{"space": p["space"], "depth": r(p["depth"]), **poly_json(p["geom"])} for p in F.pits]
    return [item_json(i) for i in F.items], tiers, pits


def furniture_types():
    return {k: {"w": v[0], "d": v[1], "h": v[2], "mount": v[3], "collide": v[4]} for k, v in CATALOG.items()}


def plan_extent(px_to_m_fn, size_px):
    x0, y0 = px_to_m_fn(0, 0)
    x1, y1 = px_to_m_fn(*size_px)
    return [r(x0), r(y1), r(x1), r(y0)]                      # minX, minY, maxX, maxY


def build_scene():
    L = build_layers()
    W = build_walls(L)
    F = build_furniture(L, W)
    pits = unary_union([p["geom"] for p in F.pits]) if F.pits else None
    seats = seat_counts(F.items)
    spaces = [space_json(row, seats, pits) for _, row in L.polygons.iterrows()]
    walls, glass, doors, windows = walls_json(W)
    nodes, edges = network_json(L.points, L.G, node_ids(L.points, L.G))
    furniture, tiers, pits_out = interior_json(F)
    ways_out = [n for n, t in zip(L.points["name"], L.points["type"]) if t in ("Exit", "Stair Entry")]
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
            "plan": {"image": "plan.jpg", "extent": plan_extent(px_to_m, PLAN_SIZE_PX)},
            "source": "ECU Building A, 1st floor wall plaque -> 692300119_Mohamed_Dawood_Assignment1.ipynb",
        },
        "spaces": spaces, "walls": walls, "glass": glass, "doors": doors, "windows": windows,
        "network": {"nodes": nodes, "edges": edges},
        "waysOut": ways_out,
        "furniture": furniture,
        "furnitureTypes": furniture_types(),
        "tiers": tiers,
        "pits": pits_out,
        "checks": {"evac": evac_json(L.evac), "evacMean": round(float(L.evac["walk_m"].mean()), 1),
                   "evacStepFree": evac_json(L.evac_step_free),
                   "evacStepFreeMean": round(float(L.evac_step_free["walk_m"].mean()), 1),
                   "minDoorWidth": float(min(d["width"] for d in W.doors if d["type"] != "Stair Entry")),
                   "networkLength": round(float(L.lines["length_m"].sum()), 1)},
    }


def build_campus_scene(campus=None):
    """campus.json: the scene.json schema plus the campus additions (see pipeline/campus.py)."""
    K = campus or build_campus()
    blocks = [K.a, K.b, K.links]                             # each: key, polygons, walls, interiors
    all_pits = [p for b in blocks for p in b.F.pits]
    pits = unary_union([p["geom"] for p in all_pits])
    seats = seat_counts([i for b in blocks for i in b.F.items])
    out = {k: [] for k in ("spaces", "walls", "glass", "doors", "windows", "furniture", "tiers", "pits")}
    building_of = {}
    for b in blocks:
        for _, row in b.polygons.iterrows():
            key = "link" if row["name"] in K.link_spaces else b.key
            building_of[row["name"]] = key
            out["spaces"].append({**space_json(row, seats, pits), "building": key,
                                  "circulation": row["name"] not in K.units, "source": K.source_of(row["name"])})
        walls, glass, doors, windows = walls_json(b.W)
        furniture, tiers, pits_out = interior_json(b.F)
        tag = lambda rows, k=b.key: [{**x, "building": k} for x in rows]
        out["walls"] += tag(walls)
        out["glass"] += tag(glass)
        out["doors"] += tag(doors)
        out["windows"] += tag(windows)
        out["furniture"] += furniture
        out["tiers"] += tiers
        out["pits"] += pits_out
    nodes, edges = network_json(K.points, K.G, K.node_id)
    for n in nodes:
        n["building"] = K.node_building[n["id"]]

    def building_json(b, name, board, plan):
        stairs = b.polygons[b.polygons["name"].isin(b.L.plan.outside)].geometry
        bounds = unary_union([b.outline, *stairs]).bounds
        return {"id": b.key, "name": name, "outline": ring(b.outline.exterior.coords),
                "outlineBounds": [r(v) for v in b.outline.bounds], "bounds": [r(v) for v in bounds],
                "hall": b.L.plan.hall, "hallBoard": [r(v) for v in board], "mainCorridor": b.L.plan.main_corridor,
                "spine": b.L.plan.spine, "plan": plan}

    plan_a = {"image": "plan.jpg", "extent": plan_extent(px_to_m, PLAN_SIZE_PX)}
    plan_b = {"image": "plan_b.jpg", "extent": plan_extent(B.px_to_m, B.RECTIFIED_SIZE_PX)}
    bounds = unary_union([g for b in blocks for g in b.polygons.geometry]).bounds
    slab = unary_union([K.footprint, *[g for b in blocks for g, n in zip(b.polygons.geometry, b.polygons["name"])
                                       if b.L is not None and n in b.L.plan.outside]]).difference(pits)
    named = {n["id"] for n in nodes}
    assert set(K.ways_out) <= named and set(K.elevators) <= named
    return {
        "meta": {
            "campus": True,
            "metersPerPixel": METERS_PER_PIXEL, "wallHeight": C.WALL_HEIGHT,
            "hallWallHeight": C.HALL_WALL_HEIGHT, "doorHeight": C.DOOR_HEIGHT, "wallThickness": C.WALL_T,
            "bounds": [r(v) for v in bounds],
            "outline": ring(K.footprint.exterior.coords), "outlineHoles": [ring(i.coords) for i in K.footprint.interiors],
            "outlineBounds": [r(v) for v in K.footprint.bounds],
            "slab": [poly_json(p) for p in parts(slab)],
            "hallBoard": [r(v) for v in K.a.F.hall_board_center],
            "plan": plan_a, "plans": [{"building": "A", **plan_a}, {"building": "B", **plan_b}],
            "buildings": [building_json(K.a, "Building A", K.a.F.hall_board_center, plan_a),
                          building_json(K.b, "Building B", K.b.F.hall_board_center, plan_b)],
            "placement": K.placement,
            "estimated": ["scale of both plans", "position of B relative to A", "links between the buildings",
                          "heights", "interiors", "plaza"],
            "source": "ECU Buildings A and B, 1st floor wall plaques (Faculty of Humanities Surveying Project)",
        },
        **out,
        "network": {"nodes": nodes, "edges": edges},
        "waysOut": K.ways_out,
        "elevators": K.elevators,
        "links": K.link_info,
        "surroundings": {
            "estimated": True, "groundLevel": C.GROUND_LEVEL, "deckThickness": C.DECK_T,
            "plaza": [{"kind": k, **poly_json(p)} for k, g in K.plaza for p in parts(g)],
            "columns": [{"pos": [r(x), r(y)], "radius": C.COLUMN_R, "base": C.GROUND_LEVEL, "top": -C.DECK_T}
                        for x, y in K.columns],
        },
        "furnitureTypes": furniture_types(),
        "checks": {"evac": evac_json(K.evac), "evacMean": round(float(K.evac["walk_m"].mean()), 1),
                   "evacStepFree": evac_json(K.evac_elevator),
                   "evacStepFreeMean": round(float(K.evac_elevator["walk_m"].mean()), 1),
                   "stepFreeMeans": "nearest elevator",
                   "minDoorWidth": float(min(d["width"] for d in out["doors"] if d["type"] != "Stair Entry")),
                   "networkLength": round(sum(e["length"] for e in edges), 1),
                   "byBuilding": K.stats(building_of)},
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
    campus = build_campus_scene()
    campus_path = OUT / "campus.json"
    campus_path.write_text(json.dumps(campus, separators=(",", ":")), encoding="utf-8")
    plan = export_plan_image()
    print(f"scene.json: {path.stat().st_size / 1024:.0f} KB · {len(scene['spaces'])} spaces · "
          f"{len(scene['walls'])} wall pieces · {len(scene['glass'])} glass · {len(scene['doors'])} doors · "
          f"plan.jpg {'ok' if plan else 'missing'}")
    print(f"campus.json: {campus_path.stat().st_size / 1024:.0f} KB · {len(campus['spaces'])} spaces · "
          f"{len(campus['doors'])} doors · {len(campus['network']['nodes'])} nodes · "
          f"{len(campus['furniture'])} furniture items")


if __name__ == "__main__":
    main()
