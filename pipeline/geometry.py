"""Layers A, B, C and the navigation graph.

The logic is copied from notebook sections 3, 4, 5 and 11, with the printing,
plotting and Colab parts left out. `build_layers()` returns everything the
export needs; the notebook's assertions are kept as checks.
"""
from dataclasses import dataclass
from itertools import combinations

import geopandas as gpd
import networkx as nx
import pandas as pd
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from building_data import (
    BUILDING_OUTLINE, CENTRAL_CORR_TOP_Y, CENTRAL_CORR_X, CIRCULATION_ZONES, DOORS,
    EAST_CORR_TOP_Y, EAST_CORR_X, EAST_LOBBY_Y, OVERLAP_TOL_M2, PASSAGE1_X, PASSAGE2_X,
    SLIVER_TOL_M, SPINE_X_START, SPINE_Y, TOL, UNITS, VALID_CATEGORIES, WEST_CORR_TOP_Y,
    WEST_CORR_X, px_to_m,
)


# --- helpers (notebook §2/§5) ----------------------------------------------
def to_m(coords):
    """List of (x, y) pixel vertices -> list of (x, y) vertices in meters."""
    return [px_to_m(x, y) for x, y in coords]


def box_m(x0, y0, x1, y1):
    """Pixel box (x0, y0, x1, y1) -> shapely box in meters (handles the Y flip)."""
    (ax_, ay), (bx, by) = px_to_m(x0, y0), px_to_m(x1, y1)
    return box(min(ax_, bx), min(ay, by), max(ax_, bx), max(ay, by))


def hline(y, x0, x1):
    return LineString([px_to_m(x0, y), px_to_m(x1, y)])


def vline(x, y0, y1):
    return LineString([px_to_m(x, y0), px_to_m(x, y1)])


def xy(p):
    """Point -> rounded (x, y) tuple, used as a key for de-duplicating nodes."""
    return (round(p.x, 2), round(p.y, 2))


def meeting_points(a, b):
    inter = a.intersection(b)
    return [p for p in getattr(inter, "geoms", [inter]) if p.geom_type == "Point" and not p.is_empty]


def with_vertices(line, nodes):
    inner = {xy(n): n for n in nodes
             if line.distance(n) < TOL and xy(n) not in {xy(Point(line.coords[0])), xy(Point(line.coords[-1]))}}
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


# --- §3 Layer A -------------------------------------------------------------
def build_polygons(outline):
    unit_rows = [{"name": name, "category": cat, "geometry": Polygon(to_m(verts))}
                 for name, (cat, verts) in UNITS.items()]
    raw_circulation = outline.difference(unary_union([r["geometry"] for r in unit_rows]))
    circulation = (raw_circulation
                   .buffer(-SLIVER_TOL_M, join_style="mitre")
                   .buffer(SLIVER_TOL_M, join_style="mitre")
                   .intersection(raw_circulation))
    remaining, zones = circulation, {}
    for name, bounds in CIRCULATION_ZONES.items():
        zones[name] = remaining.intersection(box_m(*bounds))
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
def build_network(polygons, outline):
    points = gpd.GeoDataFrame(
        [{"name": n, "type": t, "connects_to": c, "geometry": Point(px_to_m(*p))}
         for n, (t, p, c) in DOORS.items()], geometry="geometry")

    meeting_door_x = max(DOORS[d][1][0] for d in ("D-MTG-N", "D-MTG-S"))
    centerlines = {
        "Main Corridor Spine":         ("Main Spine", hline(SPINE_Y, SPINE_X_START, EAST_CORR_X)),
        "West Corridor Branch":        ("Branch Corridor", vline(WEST_CORR_X, SPINE_Y, WEST_CORR_TOP_Y)),
        "Central Corridor Branch":     ("Branch Corridor", vline(CENTRAL_CORR_X, SPINE_Y, CENTRAL_CORR_TOP_Y)),
        "East Corridor Branch":        ("Branch Corridor", vline(EAST_CORR_X, EAST_CORR_TOP_Y, DOORS["SE-SE"][1][1])),
        "North-East Lobby Branch":     ("Branch Corridor", LineString([px_to_m(EAST_CORR_X, EAST_CORR_TOP_Y),
                                                                       px_to_m(*DOORS["EXIT-NE"][1])])),
        "East Lobby Branch":           ("Branch Corridor", hline(EAST_LOBBY_Y, EAST_CORR_X, meeting_door_x)),
        "South Exit Passage 1 Branch": ("Branch Corridor", vline(PASSAGE1_X, SPINE_Y, DOORS["EXIT-S1"][1][1])),
        "South Exit Passage 2 Branch": ("Branch Corridor", vline(PASSAGE2_X, SPINE_Y, DOORS["EXIT-S2"][1][1])),
    }

    access_rows = []
    for _, p in points.iterrows():
        line_name = min(centerlines, key=lambda n: centerlines[n][1].distance(p.geometry))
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

    junction_rows = [{"name": f"J{i:02d}", "type": "Junction",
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


# --- §11 walking distance to the nearest way out ----------------------------
STEP_FREE_WAYS_OUT = ("Exit",)      # building exits are at grade; stairs are not step-free


def evacuation(points, G, way_types=("Exit", "Stair Entry")):
    """Notebook §11. With way_types=STEP_FREE_WAYS_OUT: the step-free variant (exits only).
    Stair-entry nodes can still be walked through (they are the flat landings)."""
    ways_out = points[points["type"].isin(list(way_types))]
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
             ("Lobby", "lobby"), ("Corridor", "corridor"), ("Passage", "corridor"), ("Room A", "classroom")]
    return next(k for key, k in rules if key in name)


def build_layers():
    outline = Polygon(to_m(BUILDING_OUTLINE))
    polygons = build_polygons(outline)
    lines, points, G = build_network(polygons, outline)
    evac, way_out_of = evacuation(points, G)
    evac_sf, _ = evacuation(points, G, STEP_FREE_WAYS_OUT)
    return Layers(outline, polygons, lines, points, G, evac, way_out_of, evac_sf)


if __name__ == "__main__":
    L = build_layers()
    print(len(L.polygons), "polygons;", len(L.lines), "lines", L.lines["type"].value_counts().to_dict())
    print(len(L.points), "points", L.points["type"].value_counts().to_dict())
    print(L.G.number_of_nodes(), "nodes,", L.G.number_of_edges(), "edges")
    print("network length", round(L.lines["length_m"].sum(), 1))
    print("outline", L.outline.bounds, round(L.outline.area))
    print("evac mean", round(L.evac["walk_m"].mean(), 1), "\n", L.evac.head(3))
    print(L.polygons.geom_type.value_counts().to_dict())
