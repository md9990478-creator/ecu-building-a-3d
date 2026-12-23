"""Building B and the campus: geometry, network, interiors and the campus.json contract."""
import json
import math
import re
import sys
from itertools import combinations
from pathlib import Path

import networkx as nx
import numpy as np
import pytest
from PIL import Image
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

import building_b_data as B                                  # noqa: E402
import building_data as A                                    # noqa: E402
import config as C                                           # noqa: E402
import rectify_plaque_b as R                                 # noqa: E402
from campus import build_campus                              # noqa: E402
from export_scene import build_campus_scene, build_scene     # noqa: E402
from furniture import CATALOG, footprint, mount_of           # noqa: E402
from walls import check_gaps                                 # noqa: E402


@pytest.fixture(scope="module")
def K():
    return build_campus()


@pytest.fixture(scope="module")
def scene(K):
    return json.loads(json.dumps(build_campus_scene(K)))


def shape(p):
    return Polygon(p["outer"], p.get("holes") or [])


# --- source image ------------------------------------------------------------
def test_rectified_plaque_is_reproducible():
    with Image.open(R.RECTIFIED) as img:
        assert img.size == R.RECTIFIED_SIZE == B.RECTIFIED_SIZE_PX
        saved = np.asarray(img.convert("L"), float)
    assert np.abs(saved - np.asarray(R.rectify().convert("L"), float)).mean() < 2     # JPEG noise only


# --- Building A is untouched -----------------------------------------------------
def test_scene_json_is_building_a_only_and_current():
    saved = json.loads((ROOT / "web" / "public" / "scene.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(build_scene()))
    assert not any("B1" in s["name"] or "Link" in s["name"] for s in saved["spaces"])


def test_building_a_data_is_the_same_on_the_campus(scene):
    alone = json.loads(json.dumps(build_scene()))
    on_campus = {s["name"]: s for s in scene["spaces"] if s["building"] == "A"}
    assert len(on_campus) == 37
    for s in alone["spaces"]:
        assert on_campus[s["name"]]["outer"] == s["outer"]
    doors = {d["name"]: d for d in scene["doors"]}
    assert all(doors[d["name"]]["pos"] == d["pos"] for d in alone["doors"])
    nodes = {n["id"]: n["pos"] for n in scene["network"]["nodes"]}
    assert all(nodes[n["id"]] == n["pos"] for n in alone["network"]["nodes"])


# --- Building B ------------------------------------------------------------------
def test_b_spaces(K):
    names = set(B.UNITS)
    assert {f"Room B{n}" for n in range(101, 114)} | {"Room B113 (annex)", "Lecture Hall B1"} <= names
    assert {"Office (Dr. Rasha)", "Office (Dr. Essam)"} <= names
    count = lambda text: sum(text in n for n in names)
    assert (count("W.C"), count("Elevator"), count("Electrical"), count("Stairwell"), count("External Stair")) == (3, 2, 2, 3, 1)
    assert not any(t == "Exit" for t, _, _ in B.DOORS.values())             # the north passages have no exit door


def test_every_b_unit_has_a_door():
    targets = {c for _, _, c in B.DOORS.values()}
    assert set(B.UNITS) <= targets
    assert targets - set(B.UNITS) == {"East Lobby B"}


def test_b_doors_sit_on_the_wall_of_their_room(K):
    P = K.b.L.polygons.set_index("name").geometry
    for name, (_, p, target) in B.DOORS.items():
        assert P[target].exterior.distance(Point(B.px_to_m(*p))) < 0.12, name


def test_b_walls_have_one_gap_per_door(K):
    per_door, stray, n = check_gaps(K.b.W)
    links = {o["name"] for o in K.openings}
    missing = [d for d, k in per_door.items() if k == 0 and d not in K.b.W.open_doors]
    assert missing == [] and stray == []
    assert {"SE-W-B", "SE-E-B", "SE-NE-B"} == K.b.W.open_doors
    assert links & set(per_door) == {"LINK-C-B", "LINK-E-B"}


# --- Placement --------------------------------------------------------------------
def test_placement(K):
    a, b = K.a.outline.bounds, K.b.outline.bounds
    width = lambda span, f: f(span[1], 0)[0] - f(span[0], 0)[0]
    assert width(B.WIDTH_SPAN_PX, B.px_to_m) == pytest.approx(width(B.A_WIDTH_SPAN_PX, A.px_to_m), abs=0.02)
    assert abs(K.placement["centralCorridorOffset"]) < 1.5
    assert B.px_to_m(0, B.SOUTH_FACADE_Y)[1] - A.px_to_m(0, B.A_NORTH_FACADE_Y)[1] == pytest.approx(C.LINK_GAP_M)
    assert not K.a.outline.intersects(K.b.outline)
    assert b[3] > a[3]


# --- Campus polygons ----------------------------------------------------------------
def all_spaces(K):
    return [(n, g) for blk in (K.a, K.b, K.links) for n, g in zip(blk.polygons["name"], blk.polygons.geometry)]


def test_campus_polygons(K):
    spaces = all_spaces(K)
    names = [n for n, _ in spaces]
    assert len(names) == len(set(names)) == 78
    assert all(g.is_valid and g.geom_type == "Polygon" for _, g in spaces)
    bad = [(m, n, round(g.intersection(h).area, 3)) for (m, g), (n, h) in combinations(spaces, 2)
           if g.intersection(h).area > A.OVERLAP_TOL_M2]
    assert bad == []


def test_links_touch_what_they_connect(K):
    P = dict(all_spaces(K))
    for a, b in (("West Link", "West Corridor"), ("West Link", "West Corridor B"),
                 ("Central Bridge (South)", "Central Corridor"), ("Central Bridge (South)", "Rotunda"),
                 ("Central Bridge (North)", "Central Corridor B"), ("Central Bridge (North)", "Rotunda"),
                 ("East Link", "North-East Lobby"), ("East Link", "East Corridor B")):
        assert P[a].buffer(0.03).intersection(P[b]).area > 0.03, (a, b)


# --- Network -------------------------------------------------------------------------
def test_one_connected_network(K):
    assert nx.number_connected_components(K.G) == 1
    ids = list(K.node_id.values())
    assert len(ids) == len(set(ids)) == K.G.number_of_nodes()
    for blk in (K.a, K.b):
        assert {d["name"] for d in blk.W.doors} <= set(ids)


def test_each_link_joins_the_buildings_on_its_own(K):
    by_id = {v: k for k, v in K.node_id.items()}
    for keep in K.paths:
        G = nx.Graph((a, b, d) for a, b, d in K.G.edges(data=True) if d["line"] not in K.paths or d["line"] == keep)
        assert nx.has_path(G, by_id["D-A104"], by_id["D-B104-S"]), keep


def solids(scene, furniture=True):
    """What the web app's collision uses: walls up to 1 m, all glass, colliding furniture."""
    out = [shape(w) for w in scene["walls"] if w["base"] <= 1.0] + [shape(g) for g in scene["glass"]]
    if furniture:
        t = scene["furnitureTypes"]
        out += [footprint(i) for i in scene["furniture"] if t[i["type"]]["collide"]]
    return unary_union(out)


def test_centerlines_are_walkable(scene):
    """The player is a circle of 0.3 m: every corridor and link line of B and the links keeps that distance
    from anything solid (except the last step onto an open stair, where the flights begin)."""
    nodes = {n["id"]: n for n in scene["network"]["nodes"]}
    in_a = {(e["a"], e["b"]) for e in build_scene()["network"]["edges"]}
    S = solids(scene)
    bad = {}
    for e in scene["network"]["edges"]:
        if e["line"].startswith("Access") or (e["a"], e["b"]) in in_a:
            continue
        line = LineString([nodes[e["a"]]["pos"], nodes[e["b"]]["pos"]])
        for k in "ab":
            if nodes[e[k]]["type"] == "Stair Entry":
                line = line.difference(Point(nodes[e[k]]["pos"]).buffer(0.5))
        if line.distance(S) < 0.3:
            bad[(e["line"], e["a"], e["b"])] = round(line.distance(S), 3)
    assert bad == {}


def test_access_lines_do_not_cross_walls(scene):
    nodes = {n["id"]: n["pos"] for n in scene["network"]["nodes"]}
    S = solids(scene, furniture=False)
    door = {d["name"]: d for d in scene["doors"]}
    for e in scene["network"]["edges"]:
        if e["line"].startswith("Access") and e["line"].endswith("-B"):
            hit = LineString([nodes[e["a"]], nodes[e["b"]]]).intersection(S)
            d = door[e["line"].removeprefix("Access ")]
            assert hit.is_empty or hit.hausdorff_distance(Point(d["pos"])) < d["width"] / 2 + 0.3, e["line"]


def test_walking_distances(K, scene):
    evac = scene["checks"]["evac"]
    assert len(evac) == len({d["connects_to"] for d in scene["doors"] if d["type"] == "Door"})
    assert all(0 <= e["walk_m"] < 40 for e in evac)
    a_alone = {e["space"]: e["walk_m"] for e in build_scene()["checks"]["evac"]}
    here = {e["space"]: e["walk_m"] for e in evac}
    assert all(here[s] <= d + 1e-9 for s, d in a_alone.items())            # links can only shorten a walk
    assert set(scene["elevators"]) == {"D-ELEV-W", "D-ELEV-E", "D-ELEV-W-B", "D-ELEV-E-B"}
    assert {e["way_out"] for e in scene["checks"]["evacStepFree"]} <= set(scene["elevators"])


# --- Interiors ---------------------------------------------------------------------------
def test_b_fit_out(K):
    items = K.b.F.items
    have = {}
    for i in items:
        have.setdefault(i["space"], set()).add(i["type"])
    for name in B.UNITS:
        assert have.get(name), name
        if name.startswith("Room B"):
            assert {"whiteboard", "desk_chair"} <= have[name], name
        if name.startswith("Office"):
            assert {"teacher_desk", "office_chair", "meeting_table", "cabinet"} <= have[name], name
    hall = [i for i in items if i["space"] == "Lecture Hall B1"]
    assert sum(i["type"] == "hall_seat" for i in hall) >= 100
    assert sum(i["type"] == "mural" for i in items) == 1


def test_b_classrooms_face_their_board(K):
    for name in [n for n in B.UNITS if n.startswith("Room B")]:
        mine = [i for i in K.b.F.items if i["space"] == name]
        board = [i for i in mine if i["type"] == "whiteboard"]
        assert len(board) == 1, name
        for d in (i for i in mine if i["type"] == "desk_chair"):
            to = np.subtract(board[0]["pos"], d["pos"])
            assert -math.sin(d["rot"]) * to[0] + math.cos(d["rot"]) * to[1] > 0, name


def test_campus_items_stand_free(K):
    """Inside their space, not in each other, not in front of a door (drawn stair flights may start at the entry)."""
    P = dict(all_spaces(K))
    clear = {**K.a.F.clear, **K.b.F.clear}
    by_space, bad = {}, []
    for blk in (K.a, K.b, K.links):
        for it in blk.F.items:
            fp, mount = footprint(it), mount_of(it)
            if mount in ("floor", "wall_floor", "flat"):
                if fp.difference(P[it["space"]].buffer(1e-6)).area > (0.02 if it["type"] == "stair_flight" else 1e-6):
                    bad.append(("outside", it["type"], it["space"]))
                if it["type"] != "stair_flight":
                    bad += [("door", it["type"], it["space"], d) for d, z in clear.items() if fp.intersects(z)]
            if mount in ("floor", "wall_floor"):
                by_space.setdefault(it["space"], []).append(fp)
    bad += [("overlap", s) for s, f in by_space.items() for a, b in combinations(f, 2) if a.intersection(b).area > 1e-3]
    assert bad == []


# --- campus.json contract --------------------------------------------------------------------
def test_campus_contract(scene):
    base = build_scene()
    assert set(base) <= set(scene) and set(base["meta"]) <= set(scene["meta"])
    for key in ("spaces", "walls", "glass", "doors", "furniture"):
        assert set(base[key][0]) - {"text", "size"} <= set(scene[key][0])
    for key in ("spaces", "doors", "walls", "glass", "windows"):
        assert {x["building"] for x in scene[key]} <= {"A", "B", "link"}
    assert {n["building"] for n in scene["network"]["nodes"]} == {"A", "B", "link"}
    assert {w["material"] for w in scene["walls"]} == {w["material"] for w in base["walls"]}     # no new materials
    assert {i["type"] for i in scene["furniture"]} <= set(CATALOG)
    names = {s["name"] for s in scene["spaces"]}
    assert {i["space"] for i in scene["furniture"]} <= names
    assert {d["connects_to"] for d in scene["doors"]} - names == {"Outside"}
    node_ids = {n["id"] for n in scene["network"]["nodes"]}
    assert {e[k] for e in scene["network"]["edges"] for k in "ab"} == node_ids
    ids = [s["id"] for s in scene["spaces"]]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids)
    assert len(scene["waysOut"]) == 12 and [b["id"] for b in scene["meta"]["buildings"]] == ["A", "B"]


def test_plan_b_image_lies_on_the_data(scene):
    x0, y0, x1, y1 = next(p["extent"] for p in scene["meta"]["plans"] if p["building"] == "B")
    w, h = B.RECTIFIED_SIZE_PX
    X, Y = B.px_to_m(1351, 858)                                     # B101's south-west corner
    assert x0 + 1351 / w * (x1 - x0) == pytest.approx(X, abs=0.02)
    assert y1 - 858 / h * (y1 - y0) == pytest.approx(Y, abs=0.02)


def test_exported_campus_is_current(scene):
    path = ROOT / "web" / "public" / "campus.json"
    assert json.loads(path.read_text(encoding="utf-8")) == scene
    assert path.stat().st_size < 1_000_000
