"""The campus: Building A, Building B and the links between them, in Building A's metre frame.

* Building A is built exactly as for scene.json, plus the openings toward the links.
* Building B comes from building_b_data.py (its px_to_m already places it north of A).
* The links are ESTIMATED from the student's description, not from a plaque:
    west     B's narrow corridor (drawn on plaque B) continued to the top of A's West Corridor
    centre   a round rotunda halfway between the two central corridors, with a bridge to each
    east     from the slanted south end of B's East Corridor to A's North-East Lobby
"""
import math
from dataclasses import dataclass, field

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union

import building_b_data as B
import building_data as A
import config as C
from furniture import build_furniture, rot_of, unit
from geometry import Layers, build_layers, evacuation, node_ids, plan_a, plan_b
from walls import Walls, add_glazing, as_lines, build_walls, polys, segments, thick


@dataclass
class Interior:
    """Same fields as furniture.Layout, for spaces that are laid out by hand (the links)."""
    items: list = field(default_factory=list)
    tiers: list = field(default_factory=list)
    pits: list = field(default_factory=list)


@dataclass
class Block:
    key: str                     # 'A' | 'B' | 'link'
    polygons: gpd.GeoDataFrame
    W: Walls
    F: object
    L: Layers = None
    outline: Polygon = None


@dataclass
class Campus:
    a: Block
    b: Block
    links: Block
    points: gpd.GeoDataFrame
    G: nx.Graph
    node_id: dict                # (x, y) -> id
    node_building: dict          # id -> building
    ways_out: list
    elevators: list              # elevator doors: what "step-free" means on the campus
    evac: pd.DataFrame
    evac_elevator: pd.DataFrame
    footprint: Polygon           # outline of everything (the voids between the links are holes)
    link_info: list
    placement: dict
    plaza: list
    columns: list
    openings: list
    paths: dict                  # link name -> LineString
    units: set = field(default_factory=set)
    link_spaces: tuple = ("West Link", "Central Bridge (South)", "Rotunda", "Central Bridge (North)", "East Link")

    def source_of(self, name):
        if name == "West Link":
            return "plaque B, last metres estimated"
        if name in self.link_spaces:
            return "estimated"
        return "plaque A" if name in set(self.a.polygons["name"]) else "plaque B"

    def stats(self, building_of):
        out = {}
        for key in ("A", "B"):
            ev, el = (t[[building_of[s] == key for s in t["space"]]] for t in (self.evac, self.evac_elevator))
            far = ev.iloc[0]
            out[key] = {"evacMean": round(float(ev["walk_m"].mean()), 1),
                        "longest": {"space": far["space"], "way_out": far["nearest_way_out"], "walk_m": float(far["walk_m"])},
                        "elevatorMean": round(float(el["walk_m"].mean()), 1)}
        return out


# --- geometry of the links ---------------------------------------------------
def link_geometry():
    """Polygons (name -> Polygon), centre paths, openings in the facades and the rotunda's centre."""
    south_y = A.px_to_m(0, B.A_NORTH_FACADE_Y)[1]            # A's northern facade

    # west: B's narrow corridor, continued to A's facade with a small shift onto the West Corridor
    (xl, yb), (xr, _) = B.px_to_m(641, B.WEST_CORR_END_Y), B.px_to_m(692, B.WEST_CORR_END_Y)
    ar = A.px_to_m(430, 0)[0] - C.WEST_LINK_INSET
    al = ar - (xr - xl)
    west_tail = Polygon([(xl, yb), (xr, yb), (ar, south_y), (al, south_y)])
    west_open = (round((al + ar) / 2, 2), south_y)
    west_b = B.px_to_m(B.WEST_CORR_X, B.WEST_CORR_END_Y)
    west_a = A.px_to_m(A.WEST_CORR_X, A.WEST_CORR_TOP_Y)

    # centre: rotunda halfway between the ends of the two central corridors
    a_end = A.px_to_m(A.CENTRAL_CORR_X, 262)
    b_end = B.px_to_m(1104, 627)                              # middle of the corridor's end wall
    centre = (round((a_end[0] + b_end[0]) / 2, 2), round((a_end[1] + b_end[1]) / 2, 2))
    rotunda = Point(centre).buffer(C.ROTUNDA_R, quad_segs=16)
    h = C.BRIDGE_W / 2
    bridge_s = box(a_end[0] - h, a_end[1], a_end[0] + h, centre[1]).difference(rotunda)
    bridge_n = box(b_end[0] - h, centre[1], b_end[0] + h, b_end[1]).difference(rotunda)
    rim = lambda x, sign: round(centre[1] + sign * math.sqrt(C.ROTUNDA_R ** 2 - (x - centre[0]) ** 2), 2)

    # east: from the slanted end wall of B's East Corridor to the north wall of A's North-East Lobby
    p, q = np.array(B.px_to_m(1495, 855)), np.array(B.px_to_m(1575, 816))
    mid, along = (p + q) / 2, unit(q - p)
    lobby_y = A.px_to_m(0, 30)[1]
    end = np.array((C.EAST_LINK_A_X, lobby_y))
    axis = unit(end - mid)
    half_b = C.EAST_LINK_W / 2 / abs(axis[0] * along[1] - axis[1] * along[0])       # keep the width across the axis
    half_a = C.EAST_LINK_W / 2 / abs(axis[1])
    east = Polygon([mid - along * half_b, mid + along * half_b, end + (half_a, 0), end - (half_a, 0)])
    mid = tuple(np.round(mid, 2).tolist())
    b_east = B.px_to_m(B.EAST_CORR_X, B.EAST_CORR_END_Y)
    lobby_node = (C.EAST_LINK_A_X, A.px_to_m(0, A.EAST_CORR_TOP_Y)[1])

    polygons = {"West Link": west_tail, "Central Bridge (South)": bridge_s, "Rotunda": rotunda,
                "Central Bridge (North)": bridge_n, "East Link": east}
    paths = {
        "West Link": [west_b, west_open, west_a],
        "Central Link": [B.px_to_m(B.CENTRAL_CORR_X, B.CENTRAL_CORR_END_Y), b_end, (b_end[0], rim(b_end[0], 1)), centre,
                         (a_end[0], rim(a_end[0], -1)), a_end, A.px_to_m(A.CENTRAL_CORR_X, A.CENTRAL_CORR_TOP_Y)],
        "East Link": [b_east, mid, (C.EAST_LINK_A_X, lobby_y), lobby_node],
    }
    openings = [
        dict(name="LINK-W-A", building="A", pos=west_open, connects_to="West Link", width=C.WEST_OPENING),
        dict(name="LINK-C-A", building="A", pos=a_end, connects_to="Central Bridge (South)", width=C.BRIDGE_OPENING),
        dict(name="LINK-E-A", building="A", pos=(C.EAST_LINK_A_X, lobby_y), connects_to="East Link", width=C.EAST_OPENING),
        dict(name="LINK-C-B", building="B", pos=b_end, connects_to="Central Bridge (North)", width=C.BRIDGE_OPENING),
        dict(name="LINK-E-B", building="B", pos=mid, connects_to="East Link", width=C.EAST_OPENING),
    ]
    return polygons, paths, openings, centre


def add_balustrade(W, lines, keep_out):
    """Open bridges: curb, glass pane, handrail and posts."""
    ring = lambda t: polys(thick(lines, t, cap="flat").difference(keep_out))
    for g in ring(C.MULLION_SIZE):
        W.pieces.append({"geom": g, "base": 0.0, "height": C.BALUSTRADE_CURB, "material": "frame"})
    for g in ring(C.GLASS_T / 2):
        W.glass.append({"geom": g, "base": C.BALUSTRADE_CURB, "height": C.BALUSTRADE_H - C.HANDRAIL_T, "kind": "balustrade"})
    for g in ring(C.HANDRAIL_T):
        W.pieces.append({"geom": g, "base": C.BALUSTRADE_H - C.HANDRAIL_T, "height": C.BALUSTRADE_H, "material": "railing"})
    for line in lines.geoms:
        n = max(1, round(line.length / C.POST_SPACING))
        for i in range(n + 1):
            q = line.interpolate(i / n, normalized=True)
            if keep_out.distance(q) > C.HANDRAIL_T:
                W.pieces.append({"geom": q.buffer(C.HANDRAIL_T / 2, cap_style="square"), "base": 0.0,
                                 "height": C.BALUSTRADE_H - C.HANDRAIL_T, "material": "railing"})


def link_walls(polygons, openings, solid_ab, outlines):
    """East link and the west link's last metres: full-height glazing. Rotunda and bridges: balustrades."""
    W = Walls()
    facades = unary_union([o.exterior for o in outlines]).buffer(0.03)
    sides = lambda g: as_lines([s for s in segments(g.exterior.difference(facades)) if s.length > 0.02])
    west_end = LineString(polygons["West Link"].exterior.coords[:2]).buffer(0.03)         # open toward the plaque's part
    west = as_lines([s for s in segments(polygons["West Link"].exterior.difference(facades).difference(west_end))
                     if s.length > 0.02])
    glazed = MultiLineString([*west.geoms, *sides(polygons["East Link"]).geoms])
    add_glazing(W, glazed, solid_ab)
    deck = unary_union([polygons[n].buffer(1e-3) for n in ("Central Bridge (South)", "Rotunda", "Central Bridge (North)")])
    open_lines = sides(deck)
    add_balustrade(W, open_lines, solid_ab)
    W.glass_lines = glazed
    W.wall_lines = open_lines
    W.solid = unary_union([p["geom"] for p in W.pieces if p["base"] < 1.0])
    return W


def link_interior(polygons, paths, openings, centre):
    """Benches, planters and lantern posts on the rotunda, lanterns in the glazed links, signs at the openings."""
    F = Interior()
    c = np.array(centre)
    ring = lambda deg, rad: c + rad * np.array((math.cos(math.radians(deg)), math.sin(math.radians(deg))))
    add = lambda typ, space, pos, rot, **kw: F.items.append(
        {"type": typ, "space": space, "pos": [float(pos[0]), float(pos[1])], "rot": float(rot), "z": 0.0, **kw})
    for deg in (0, 26, -26, 180, 154, 206):
        p = ring(deg, C.ROTUNDA_R - 0.9)
        add("bench", "Rotunda", p, rot_of(unit(c - p)))
    for deg in (52, 128, 232, 308):
        p = ring(deg, C.ROTUNDA_R - 1.1)
        add("planter", "Rotunda", p, rot_of(unit(c - p)))
    for deg in (39, 141, 219, 321):
        p = ring(deg, C.ROTUNDA_R - 0.6)
        add("lantern_post", "Rotunda", p, rot_of(unit(c - p)))
    # red lanterns continue A's main-corridor theme through the glazed links
    west_run = LineString([B.px_to_m(B.WEST_CORR_X, 850), paths["West Link"][0]])
    east_run = LineString(paths["East Link"][1:3])
    for space, run in (("West Link", west_run), ("East Link", east_run)):
        n = max(1, int(run.length // C.LINK_LANTERN_SPACING))
        for i in range(n):
            p = run.interpolate((i + 0.5) / n, normalized=True)
            add("lantern", space, (p.x, p.y), 0.0, z=C.LANTERN_Z)
    # "you are entering ..." signs above the openings, on the link side
    for o in openings:
        poly = polygons[o["connects_to"]]
        n = o["normal"] if poly.buffer(0.01).contains(Point(np.array(o["pos"]) + o["normal"] * 0.5)) else -o["normal"]
        add("sign", o["connects_to"], np.array(o["pos"]) + n * (C.WALL_FACE + 0.015), rot_of(n), z=2.28,
            size=[1.5, 0.02, 0.28], text=f"BUILDING {o['building']}", style="way")
    return F


def opening_signs(F, openings, building, outline):
    """Signs on the building side: where the link leads."""
    other = {"A": "B", "B": "A"}[building]
    for o in openings:
        n = o["normal"] if outline.contains(Point(np.array(o["pos"]) + o["normal"] * 0.4)) else -o["normal"]
        pos = np.array(o["pos"]) + n * (C.WALL_FACE + 0.015)
        F.add({"type": "sign", "space": F.space_at(pos + n * 0.3), "pos": pos, "rot": rot_of(n), "z": 2.28,
               "size": [1.7, 0.02, 0.28], "text": f"TO BUILDING {other}", "style": "way"})


# --- network -------------------------------------------------------------------
def split_edge(G, node):
    """Insert `node` into the edge it lies on."""
    p = Point(node)
    a, b, d = min(G.edges(data=True), key=lambda e: LineString([e[0], e[1]]).distance(p))
    assert LineString([a, b]).distance(p) < 0.011, node
    if node in (a, b):
        return
    G.remove_edge(a, b)
    for q in (a, b):
        G.add_edge(q, node, length=Point(q).distance(p), line=d["line"])


def build_campus():
    polygons, paths, openings, centre = link_geometry()
    path_lines = {n: LineString(p) for n, p in paths.items()}

    def block(plan):
        L = build_layers(plan)
        mine = [o for o in openings if o["building"] == plan.key]
        W = build_walls(L, mine)
        direction = {d["name"]: np.array(d["dir"]) for d in W.doors}
        for o in mine:
            o["normal"] = np.array((-direction[o["name"]][1], direction[o["name"]][0]))
        F = build_furniture(L, W, path_lines.values())
        opening_signs(F, mine, plan.key, L.outline)
        return Block(plan.key, L.polygons, W, F, L, L.outline)

    a, b = block(plan_a()), block(plan_b())
    tail = polygons["West Link"]

    # B's part of the west link and its estimated last metres are one space
    gb = b.polygons.copy()
    i = gb.index[gb["name"] == "West Link"][0]
    whole = unary_union([gb.geometry[i].buffer(0.005, join_style="mitre"), tail]).buffer(-0.005, join_style="mitre")
    whole = unary_union([gb.geometry[i], tail, whole.intersection(tail.buffer(0.02))])
    assert whole.geom_type == "Polygon"
    west_row = gb.loc[[i]].copy()
    west_row.loc[i, "geometry"] = whole
    b.polygons = gb.drop(index=i).reset_index(drop=True)

    solid_ab = unary_union([a.W.solid, b.W.solid, *[g["geom"] for k in (a, b) for g in k.W.glass]])
    W = link_walls(polygons, openings, solid_ab, [a.outline, b.outline])
    polygons["West Link"] = whole
    F = link_interior(polygons, paths, openings, centre)
    rows = gpd.GeoDataFrame([{"name": n, "category": "Service", "geometry": g} for n, g in polygons.items()],
                            geometry="geometry")
    rows["area_m2"] = rows.geometry.area.round(1)
    rows["perimeter_m"] = rows.geometry.length.round(1)
    links = Block("link", rows, W, F)

    # network: A + B + the link paths
    # (ids of scene.json's nodes stay the same here)
    ids = {**node_ids(a.L.points, a.L.G), **node_ids(b.L.points, b.L.G, "B-")}
    building = {**{ids[n]: "A" for n in a.L.G.nodes}, **{ids[n]: "B" for n in b.L.G.nodes}}
    G = nx.compose(a.L.G, b.L.G)
    key = lambda p: (round(p[0], 2), round(p[1], 2))
    opening_at = {key(o["pos"]): o for o in openings}
    rows, k = [], 0
    for name, pts in paths.items():
        pts = [key(p) for p in pts]
        for end in (pts[0], pts[-1]):
            if end not in G:
                split_edge(G, end)
        for p in pts:
            if p in ids:
                continue
            o = opening_at.get(p)
            k += 0 if o else 1
            ids[p] = o["name"] if o else f"L-J{k:02d}"
            building[ids[p]] = o["building"] if o else ("A" if p == pts[-1] else "link")
            rows.append({"name": ids[p], "type": "Link" if o else "Junction",
                         "connects_to": o["connects_to"] if o else name, "geometry": Point(p)})
        for p, q in zip(pts[:-1], pts[1:]):
            G.add_edge(p, q, length=Point(p).distance(Point(q)), line=name)
    west_nodes = {ids[key(p)] for p in paths["West Link"][:1]} | {"SE-LINK-B"}      # drawn on plaque B, inside the link
    for n in west_nodes:
        building[n] = "link" if n != "SE-LINK-B" else "B"
    assert nx.is_connected(G) and set(ids) == set(G.nodes)

    points = gpd.GeoDataFrame(pd.concat([a.L.points, b.L.points, gpd.GeoDataFrame(rows, geometry="geometry")],
                                        ignore_index=True), geometry="geometry")
    ways_out = [n for n, t in zip(points["name"], points["type"]) if t in ("Exit", "Stair Entry")]
    elevators = [n for n, t, s in zip(points["name"], points["type"], points["connects_to"])
                 if t == "Door" and s.startswith("Elevator")]
    evac, _ = evacuation(points, G)
    evac_el, _ = evacuation(points, G, way_names=elevators)
    evac_el = evac_el[[not s.startswith("Elevator") for s in evac_el["space"]]].reset_index(drop=True)

    footprint = unary_union([a.outline, b.outline, *[g.buffer(0.002, join_style="mitre") for g in polygons.values()]])
    footprint = footprint.simplify(0.003)
    assert footprint.geom_type == "Polygon"

    # decorative plaza: the area enclosed between the buildings and the links, and columns under the decks
    voids = [Polygon(r) for r in footprint.interiors if Polygon(r).area > 5]
    ground = unary_union(voids + [g.buffer(0.01) for g in polygons.values()]).difference(unary_union([a.outline, b.outline]))
    medallion = Point(centre).buffer(C.PLAZA_MEDALLION_R, quad_segs=24).intersection(ground)
    plaza = [("paving", ground.difference(medallion)), ("medallion", medallion)]
    pits = unary_union([p["geom"] for blk in (a, b) for p in blk.F.pits]).buffer(C.COLUMN_R * 2)
    columns = [tuple(np.array(centre) + (C.ROTUNDA_R - 1.2) * np.array((math.cos(t), math.sin(t))))
               for t in np.arange(8) * math.pi / 4 + math.pi / 8]
    for name, w in (("West Link", 0.75), ("Central Link", 0.8), ("East Link", 0.95)):
        run = path_lines[name].intersection(unary_union([g for g in polygons.values()])
                                            .difference(Point(centre).buffer(C.ROTUNDA_R)))
        for part in getattr(run, "geoms", [run]):
            if part.length < 4:
                continue
            m = max(1, round(part.length / 5.0))
            for j in range(m):
                s = (j + 0.5) / m * part.length
                p, q = part.interpolate(max(0, s - 0.1)), part.interpolate(s + 0.1)
                d = unit((q.x - p.x, q.y - p.y))
                for side in (1, -1):
                    pos = ((p.x + q.x) / 2 - d[1] * w * side, (p.y + q.y) / 2 + d[0] * w * side)
                    if not pits.intersects(Point(pos)):
                        columns.append(pos)

    b_axis = B.px_to_m(B.CENTRAL_CORR_X, 0)[0]
    a_axis = A.px_to_m(A.CENTRAL_CORR_X, 0)[0]
    placement = {"scaleB": round(B.METERS_PER_PIXEL, 6), "originB": list(B.px_to_m(0, 0)), "linkGap": float(C.LINK_GAP_M),
                 "centralCorridorOffset": round(b_axis - a_axis, 2), "rotundaCentre": list(centre),
                 "rotundaRadius": float(C.ROTUNDA_R), "rotationB": 0.0}
    length = lambda n, i, j: round(LineString(paths[n][i:j]).length, 1)
    link_info = [
        {"id": "west", "name": "West Link", "spaces": ["West Link"], "openings": ["LINK-W-A"],
         "from": "West Corridor", "to": "West Corridor B", "style": "glazed",
         "length_m": round(whole.bounds[3] - whole.bounds[1], 1)},
        {"id": "centre", "name": "Rotunda", "openings": ["LINK-C-A", "LINK-C-B"],
         "spaces": ["Central Bridge (South)", "Rotunda", "Central Bridge (North)"],
         "from": "Central Corridor", "to": "Central Corridor B", "style": "open", "length_m": length("Central Link", 1, 6)},
        {"id": "east", "name": "East Link", "spaces": ["East Link"], "openings": ["LINK-E-A", "LINK-E-B"],
         "from": "North-East Lobby", "to": "East Corridor B", "style": "glazed", "length_m": length("East Link", 1, 3)},
    ]
    return Campus(a, b, links, points, G, ids, building, ways_out, elevators, evac, evac_el, footprint, link_info,
                  placement, plaza, columns, openings, path_lines, units=set(A.UNITS) | set(B.UNITS))
