"""Layers A, B, C and the navigation graph.

The logic is copied from notebook sections 3, 4, 5 and 11, with the printing,
plotting and Colab parts left out. `build_layers()` returns everything the
export needs; the notebook's assertions are kept as checks.

A `Plan` holds everything that differs between the buildings (digitized data and names), so the
same code builds Building A (`plan_a`, the default everywhere) and Building B (`plan_b`).
"""
from dataclasses import dataclass, field
from itertools import combinations

import geopandas as gpd
import networkx as nx
import pandas as pd
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import config as C
import building_b_data as B
import building_data as A
from building_data import OVERLAP_TOL_M2, SLIVER_TOL_M, TOL, VALID_CATEGORIES


# --- what differs between the buildings ---------------------------------------
@dataclass
class Plan:
    key: str                     # 'A' | 'B'
    prefix: str                  # for generated node ids, so that they stay unique on the campus
    to_m: object                 # (x, y) px -> (x, y) m
    outline_px: list
    units: dict
    zones: dict
    doors: dict
    centerlines_px: dict         # name -> (type, [px points]); the first one is the main spine
    hall: str
    outside: tuple               # stairs outside the outline (railing instead of walls)
    main_corridor: str
    lobbies: tuple = ()          # (space, benches, plants)
    mural_side: str = "south"    # the hall wall that faces the main corridor
    glazed_px: tuple = ()        # wall edges that are glazed
    open_px: tuple = ()          # room edges without a wall
    stubs_px: tuple = ()         # extra pieces of wall
    windows_px: tuple = None     # drawn windows; None = placed by rule (walls.windows_for)
    flights_px: dict = field(default_factory=dict)      # drawn stair flights; others are placed by rule
    door_width: dict = field(default_factory=dict)      # drawn door widths (m)
    access_to: dict = field(default_factory=dict)       # door -> centerline, where it is not the nearest one
    hall_row_rmax: float = None  # last seat row of the hall (None = config.HALL_ROW_RMAX)

    @property
    def spine(self):
        return next(iter(self.centerlines_px))

    def line(self, pts):
        return LineString([self.to_m(*p) for p in pts])


def plan_a():
    exit_ne = A.DOORS["EXIT-NE"][1]
    meeting_door_x = max(A.DOORS[d][1][0] for d in ("D-MTG-N", "D-MTG-S"))
    branch = "Branch Corridor"
    return Plan(
        key="A", prefix="", to_m=A.px_to_m, outline_px=A.BUILDING_OUTLINE, units=A.UNITS,
        zones=A.CIRCULATION_ZONES, doors=A.DOORS,
        centerlines_px={
            "Main Corridor Spine":     ("Main Spine", [(A.SPINE_X_START, A.SPINE_Y), (A.EAST_CORR_X, A.SPINE_Y)]),
            "West Corridor Branch":    (branch, [(A.WEST_CORR_X, A.SPINE_Y), (A.WEST_CORR_X, A.WEST_CORR_TOP_Y)]),
            "Central Corridor Branch": (branch, [(A.CENTRAL_CORR_X, A.SPINE_Y),
                                                 (A.CENTRAL_CORR_X, A.CENTRAL_CORR_TOP_Y)]),
            "East Corridor Branch":    (branch, [(A.EAST_CORR_X, A.EAST_CORR_TOP_Y),
                                                 (A.EAST_CORR_X, A.DOORS["SE-SE"][1][1])]),
            "North-East Lobby Branch": (branch, [(A.EAST_CORR_X, A.EAST_CORR_TOP_Y), exit_ne]),
            "East Lobby Branch":       (branch, [(A.EAST_CORR_X, A.EAST_LOBBY_Y), (meeting_door_x, A.EAST_LOBBY_Y)]),
            "South Exit Passage 1 Branch": (branch, [(A.PASSAGE1_X, A.SPINE_Y),
                                                     (A.PASSAGE1_X, A.DOORS["EXIT-S1"][1][1])]),
            "South Exit Passage 2 Branch": (branch, [(A.PASSAGE2_X, A.SPINE_Y),
                                                     (A.PASSAGE2_X, A.DOORS["EXIT-S2"][1][1])]),
        },
        hall="Lecture Hall A1", outside=("External Stair (W)",), main_corridor="Main Corridor",
        lobbies=(("North-East Lobby", 2, 2), ("East Lobby", 1, 1)),
        glazed_px=(((660, 262), (760, 262)),),               # glazed end of the Central Corridor
    )


def plan_b():
    branch = "Branch Corridor"
    vertical = lambda x, y1: (branch, [(x, B.SPINE_Y), (x, y1)])
    return Plan(
        key="B", prefix="B-", to_m=B.px_to_m, outline_px=B.BUILDING_OUTLINE, units=B.UNITS,
        zones=B.CIRCULATION_ZONES, doors=B.DOORS,
        centerlines_px={
            "Main Corridor Spine B":     ("Main Spine", [(B.SPINE_X_START, B.SPINE_Y), (B.EAST_CORR_X, B.SPINE_Y)]),
            "West Corridor Branch B":    vertical(B.WEST_CORR_X, B.WEST_CORR_END_Y),
            "Central Corridor Branch B": vertical(B.CENTRAL_CORR_X, B.CENTRAL_CORR_END_Y),
            "East Corridor Branch B":    (branch, [B.DOORS["SE-NE-B"][1], (B.EAST_CORR_X, B.EAST_CORR_END_Y)]),
            "East Lobby Branch B":       (branch, [(B.EAST_CORR_X, B.EAST_LOBBY_Y), (B.EAST_LOBBY_END_X, B.EAST_LOBBY_Y)]),
            "North Passage 1 Branch":    vertical(B.PASSAGE1_X, B.PASSAGE_TOP_Y),
            "North Passage 2 Branch":    vertical(B.PASSAGE2_X, B.PASSAGE_TOP_Y),
            "Hall B1 Vestibule Branch":  (branch, B.VESTIBULE_PATH),
        },
        hall="Lecture Hall B1", outside=("External Stair (W) B", "Link Stairs (W) B"),
        main_corridor="Main Corridor B", lobbies=(("East Lobby B", 1, 2),), mural_side="north",
        glazed_px=tuple(B.GLAZED_EDGES), open_px=tuple(B.OPEN_EDGES), stubs_px=tuple(B.STUB_WALLS),
        windows_px=tuple(B.WINDOWS), flights_px=B.STAIR_FLIGHTS, door_width=B.DOOR_WIDTH_M,
        access_to=B.ACCESS_TO,
        hall_row_rmax=C.HALL_ROW_RMAX_B,
    )


# --- helpers (notebook §2/§5) ----------------------------------------------
def to_m(coords, px=A.px_to_m):
    """List of (x, y) pixel vertices -> list of (x, y) vertices in meters."""
    return [px(x, y) for x, y in coords]


def box_m(x0, y0, x1, y1, px=A.px_to_m):
    """Pixel box (x0, y0, x1, y1) -> shapely box in meters (handles the Y flip)."""
    (ax_, ay), (bx, by) = px(x0, y0), px(x1, y1)
    return box(min(ax_, bx), min(ay, by), max(ax_, bx), max(ay, by))


def xy(p):
    """Point -> rounded (x, y) tuple, used as a key for de-duplicating nodes."""
    return (round(p.x, 2), round(p.y, 2))


def meeting_points(a, b):
    inter = a.intersection(b)
    return [p for p in getattr(inter, "geoms", [inter]) if p.geom_type == "Point" and not p.is_empty]


def polygonal(g):
    """Keep the polygon parts only (clipping can leave shared edges behind as lines or points)."""
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    return unary_union([p for p in getattr(g, "geoms", []) if p.geom_type in ("Polygon", "MultiPolygon")])


def with_vertices(line, nodes):
    own = [Point(c) for c in line.coords]          # keeps the bends of a centerline with more than two points
    inner = {xy(n): n for n in [*own[1:-1], *nodes]
             if line.distance(n) < TOL and xy(n) not in {xy(own[0]), xy(own[-1])}}
    ordered = sorted(inner.values(), key=line.project)
    return LineString([line.coords[0], *[(n.x, n.y) for n in ordered], line.coords[-1]])


@dataclass
class Layers:
    outline: Polygon
    polygons: gpd.GeoDataFrame   # Layer A
    lines: gpd.GeoDataFrame      # Layer B
    points: gpd.GeoDataFrame     # Layer C
    G: nx.Graph
    evac: pd.DataFrame           # §11 table
    way_out_of: dict             # node xy -> way-out name
    evac_step_free: pd.DataFrame = None   # same table, step-free (exits only)
    plan: Plan = None


# --- §3 Layer A -------------------------------------------------------------
def build_polygons(outline, plan):
    unit_rows = [{"name": name, "category": cat, "geometry": Polygon(to_m(verts, plan.to_m))}
                 for name, (cat, verts) in plan.units.items()]
    raw_circulation = outline.difference(unary_union([r["geometry"] for r in unit_rows]))
    circulation = (raw_circulation
                   .buffer(-SLIVER_TOL_M, join_style="mitre")
                   .buffer(SLIVER_TOL_M, join_style="mitre")
                   .intersection(raw_circulation))
    remaining, zones = circulation, {}
    for name, bounds in plan.zones.items():
        zones[name] = polygonal(remaining.intersection(box_m(*bounds, px=plan.to_m)))
        remaining = remaining.difference(zones[name])
    leftovers = [g for g in getattr(remaining, "geoms", [remaining])
                 if g.geom_type == "Polygon" and g.area > OVERLAP_TOL_M2]
    for bit in leftovers:
        contact = {n: bit.buffer(0.05).intersection(z).area for n, z in zones.items()}
        best = max(contact, key=contact.get)
        if contact[best] > 0:
            zones[best] = unary_union([zones[best], bit])
    corridor_rows = [{"name": n, "category": "Service", "geometry": g} for n, g in zones.items()]
    polygons = gpd.GeoDataFrame(unit_rows + corridor_rows, geometry="geometry")
    polygons["area_m2"] = polygons.geometry.area.round(1)
    polygons["perimeter_m"] = polygons.geometry.length.round(1)

    # checks (notebook cell after §3)
    assert polygons["name"].is_unique
    assert polygons["category"].isin(VALID_CATEGORIES).all()
    assert polygons.geometry.is_valid.all()
    overlaps = [(a.name, b.name) for (_, a), (_, b) in combinations(polygons.iterrows(), 2)
                if a.geometry.intersection(b.geometry).area > OVERLAP_TOL_M2]
    assert not overlaps, overlaps
    return polygons


# --- §4 + §5 Layers C and B --------------------------------------------------
def build_network(plan):
    points = gpd.GeoDataFrame(
        [{"name": n, "type": t, "connects_to": c, "geometry": Point(plan.to_m(*p))}
         for n, (t, p, c) in plan.doors.items()], geometry="geometry")

    centerlines = {name: (ltype, plan.line(pts)) for name, (ltype, pts) in plan.centerlines_px.items()}

    access_rows = []
    for _, p in points.iterrows():
        line_name = plan.access_to.get(p["name"]) or min(
            centerlines, key=lambda n: centerlines[n][1].distance(p.geometry))
        line = centerlines[line_name][1]
        foot = Point(xy(line.interpolate(line.project(p.geometry))))
        if p.geometry.distance(foot) < TOL:
            continue
        access_rows.append({"name": f"Access {p['name']}", "type": "Door Access",
                            "geometry": LineString([p.geometry, foot])})

    all_lines = {name: geom for name, (_, geom) in centerlines.items()}
    all_lines.update({r["name"]: r["geometry"] for r in access_rows})
    meets = [p for n1, (_, c) in centerlines.items() for n2, other in all_lines.items() if n2 != n1
             for p in meeting_points(c, other)]
    taken = {xy(g) for g in points.geometry}
    junction_xy = sorted({xy(p) for p in meets} - taken, key=lambda c: (c[0], -c[1]))
    junctions = [Point(c) for c in junction_xy]

    all_nodes = junctions + list(points.geometry)
    line_rows = [{"name": name, "type": ltype, "geometry": with_vertices(geom, all_nodes)}
                 for name, (ltype, geom) in centerlines.items()]
    lines = gpd.GeoDataFrame(line_rows + access_rows, geometry="geometry")
    lines["length_m"] = lines.geometry.length.round(2)

    junction_rows = [{"name": f"{plan.prefix}J{i:02d}", "type": "Junction",
                      "connects_to": "; ".join(lines.loc[lines.distance(j) < TOL, "name"]),
                      "geometry": j}
                     for i, j in enumerate(junctions, start=1)]
    points = gpd.GeoDataFrame(pd.concat([points, gpd.GeoDataFrame(junction_rows, geometry="geometry")],
                                        ignore_index=True), geometry="geometry")
    points["x_coord"] = points.geometry.x.round(2)
    points["y_coord"] = points.geometry.y.round(2)

    # graph (notebook topology check 5)
    G = nx.Graph()
    for _, r in lines.iterrows():
        coords = [tuple(round(c, 2) for c in pt) for pt in r.geometry.coords]
        for a, b in zip(coords[:-1], coords[1:]):
            G.add_edge(a, b, length=Point(a).distance(Point(b)), line=r["name"])
    assert all(xy(g) in G for g in points.geometry)
    assert nx.is_connected(G)
    return lines, points, G


def node_ids(points, G, prefix=""):
    """Point name, or V00, V01 ... for bends without a point."""
    name_of = {xy(g): n for n, g in zip(points["name"], points.geometry)}
    return {n: name_of.get(n, f"{prefix}V{i:02d}") for i, n in enumerate(sorted(G.nodes))}


# --- §11 walking distance to the nearest way out ----------------------------
STEP_FREE_WAYS_OUT = ("Exit",)      # building exits are at grade; stairs are not step-free


def evacuation(points, G, way_types=("Exit", "Stair Entry"), way_names=None):
    """Notebook §11. With way_types=STEP_FREE_WAYS_OUT: the step-free variant (exits only).
    Stair-entry nodes can still be walked through (they are the flat landings).
    `way_names` (campus: the elevator doors) replaces the selection by type."""
    ways_out = points[points["name"].isin(list(way_names))] if way_names else points[points["type"].isin(list(way_types))]
    way_out_of = {xy(g): name for name, g in zip(ways_out["name"], ways_out.geometry)}
    dist, path = nx.multi_source_dijkstra(G, set(way_out_of), weight="length")
    doors = points[points["type"] == "Door"].copy()
    doors["nearest_way_out"] = [way_out_of[path[xy(g)][0]] for g in doors.geometry]
    doors["walk_m"] = [round(dist[xy(g)], 1) for g in doors.geometry]
    evac = (pd.DataFrame(doors.drop(columns="geometry"))
            .sort_values("walk_m").groupby("connects_to", as_index=False).first()
            .sort_values("walk_m", ascending=False)
            .rename(columns={"connects_to": "space", "name": "door"})
            [["space", "door", "nearest_way_out", "walk_m"]].reset_index(drop=True))
    return evac, way_out_of


def kind_of(name):
    rules = [("Lecture Hall", "lecture_hall"), ("Meeting Room", "meeting"), ("W.C", "wc"),
             ("External Stair", "external_stair"), ("Stairwell", "stair"), ("Elevator", "elevator"),
             ("Electrical", "electrical"), ("Data Room", "data"), ("Courtyard", "courtyard"),
             ("Lobby", "lobby"), ("Corridor", "corridor"), ("Passage", "corridor"), ("Room A", "classroom"),
             ("Room B", "classroom"), ("Office", "office"), ("Link Stairs", "external_stair"),
             ("Rotunda", "rotunda"), ("Link", "link"), ("Bridge", "link")]
    return next(k for key, k in rules if key in name)


def build_layers(plan=None):
    plan = plan or plan_a()
    outline = Polygon(to_m(plan.outline_px, plan.to_m))
    polygons = build_polygons(outline, plan)
    lines, points, G = build_network(plan)
    evac, way_out_of = evacuation(points, G)
    evac_sf = evacuation(points, G, STEP_FREE_WAYS_OUT)[0] if (points["type"] == "Exit").any() else None
    return Layers(outline, polygons, lines, points, G, evac, way_out_of, evac_sf, plan)


if __name__ == "__main__":
    import sys
    L = build_layers(plan_b() if "B" in sys.argv[1:] else plan_a())
    print(len(L.polygons), "polygons;", len(L.lines), "lines", L.lines["type"].value_counts().to_dict())
    print(len(L.points), "points", L.points["type"].value_counts().to_dict())
    print(L.G.number_of_nodes(), "nodes,", L.G.number_of_edges(), "edges")
    print("network length", round(L.lines["length_m"].sum(), 1))
    print("outline", L.outline.bounds, round(L.outline.area))
    print("evac mean", round(L.evac["walk_m"].mean(), 1), "\n", L.evac.head(3))
    print(L.polygons.geom_type.value_counts().to_dict())
