"""Regression tests: the export must reproduce the notebook's numbers (PROJECT_SPEC §2)."""
import sys
from itertools import combinations
from pathlib import Path

import pytest
from shapely.geometry import Point
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from export_scene import build_scene          # noqa: E402
from geometry import build_layers             # noqa: E402
from walls import build_walls, check_gaps     # noqa: E402


@pytest.fixture(scope="module")
def L():
    return build_layers()


@pytest.fixture(scope="module")
def W(L):
    return build_walls(L)


@pytest.fixture(scope="module")
def scene():
    return build_scene()


# --- Layers -----------------------------------------------------------------
def test_layer_a(L):
    assert len(L.polygons) == 37
    assert (L.polygons.iloc[:29]["name"].tolist()[0], L.polygons.iloc[29:].shape[0]) == ("Lecture Hall A1", 8)
    assert L.polygons.geometry.is_valid.all()
    for (_, a), (_, b) in combinations(L.polygons.iterrows(), 2):
        assert a.geometry.intersection(b.geometry).area <= 0.01, (a["name"], b["name"])


def test_layer_b(L):
    assert len(L.lines) == 39
    assert L.lines["type"].value_counts().to_dict() == {"Door Access": 31, "Branch Corridor": 7, "Main Spine": 1}


def test_layer_c(L):
    assert len(L.points) == 69
    assert L.points["type"].value_counts().to_dict() == {"Junction": 34, "Door": 28, "Stair Entry": 4, "Exit": 3}


def test_graph(L):
    import networkx as nx
    assert L.G.number_of_nodes() == 71
    assert L.G.number_of_edges() == 70
    assert nx.number_connected_components(L.G) == 1


# --- Building ---------------------------------------------------------------
def test_building(L):
    minx, miny, maxx, maxy = L.outline.bounds
    assert maxx - minx == pytest.approx(65.5, abs=0.05)
    assert maxy - miny == pytest.approx(38.1, abs=0.05)
    assert L.outline.area == pytest.approx(1875, abs=1)
    bx = L.polygons.total_bounds
    assert list(map(lambda v: round(v, 2), bx)) == [0.0, 0.0, 70.74, 38.10]


# --- Walking distances ------------------------------------------------------
def test_distances(L):
    assert L.lines["length_m"].sum() == pytest.approx(218.5, abs=0.05)
    assert round(L.evac["walk_m"].mean(), 1) == 9.8
    far = L.evac.iloc[0]
    assert (far["space"], far["nearest_way_out"], far["walk_m"]) == ("Room A104", "SE-W", 23.4)


# --- Walls (PROJECT_SPEC §6.1 checks) ---------------------------------------
def test_every_door_has_one_gap_and_no_stray_gaps(W):
    per_door, stray, n_groups = check_gaps(W)
    assert len(per_door) == 35
    assert [d for d, n in per_door.items() if n == 0] == []
    assert stray == []
    assert n_groups == 35


def test_no_wall_crosses_the_network(L, W):
    """Centerlines never touch a wall. An access line may only clip a wall right at its own door
    (D-A113's access line runs diagonally to SE-SE and grazes the jamb)."""
    solid = unary_union([W.solid] + [g["geom"] for g in W.glass])
    doors = {d["name"]: d for d in W.doors}
    hits = {}
    for _, r in L.lines.iterrows():
        inter = r.geometry.intersection(solid)
        if inter.length < 1e-6:
            continue
        if r["type"] == "Door Access":
            d = doors[r["name"].removeprefix("Access ")]
            if inter.hausdorff_distance(Point(d["pos"])) <= d["width"] / 2 + 0.3:
                continue
        hits[r["name"]] = round(inter.length, 3)
    assert hits == {}


def test_doors_are_open_at_walking_height(W):
    solid = unary_union([W.solid] + [g["geom"] for g in W.glass])
    for d in W.doors:
        assert not solid.contains(Point(d["pos"])), d["name"]


# --- scene.json contract ----------------------------------------------------
def test_scene_contract(scene):
    assert {"meta", "spaces", "walls", "glass", "doors", "network", "waysOut",
            "furniture", "tiers", "checks"} <= set(scene)
    assert len(scene["spaces"]) == 37 and len(scene["doors"]) == 35
    assert len(scene["network"]["nodes"]) == 71 and len(scene["network"]["edges"]) == 70
    assert sorted(scene["waysOut"]) == sorted(["EXIT-S1", "EXIT-S2", "EXIT-NE", "SE-W", "SE-E", "SE-SE", "SE-EXT"])
    a104 = next(e for e in scene["checks"]["evac"] if e["space"] == "Room A104")
    assert a104 == {"space": "Room A104", "door": "D-A104", "way_out": "SE-W", "walk_m": 23.4}


def test_scene_size():
    import json
    assert len(json.dumps(build_scene(), separators=(",", ":"))) < 1_000_000


# --- Interiors (PROJECT_SPEC §6.3, Phase 2 checks) ---------------------------
import config as C                                              # noqa: E402
from furniture import CATALOG, build_furniture, footprint, mount_of   # noqa: E402


@pytest.fixture(scope="module")
def F(L, W):
    return build_furniture(L, W)


def test_every_unit_has_a_fit_out(L, F):
    have = {i["space"] for i in F.items}
    missing = [n for n in L.polygons["name"][:29] if n not in have]
    assert missing == []


def test_no_item_outside_its_space(L, F, W):
    """Floor items: inside space.buffer(-0.3) (free-standing) or the wall face (against a wall).
    Wall-mounted items (boards, signs, panels): centre inside the space and not sunk into any wall."""
    P = L.polygons.set_index("name").geometry
    bad = []
    for it in F.items:
        mount, fp = mount_of(it), footprint(it)
        if mount == "door":
            continue                                   # elevator doors sit in their door opening
        if mount in ("wall", "hang"):
            if not P[it["space"]].contains(Point(it["pos"])) or fp.intersection(W.solid).area > 1e-4:
                bad.append((it["type"], it["space"], it.get("text")))
            continue
        inset = C.FREE_INSET if mount in ("floor", "flat") else C.WALL_FACE - 0.006
        if it["type"] == "hall_seat":
            inset = 0.5                                # spec: seats inside polygon.buffer(-0.5)
        if not P[it["space"]].buffer(-inset, join_style="mitre").contains(fp):
            bad.append((it["type"], it["space"]))
    assert bad == []


def test_no_door_is_blocked(F):
    """Nothing that stands on the floor enters any door's 1.2 m clear zone."""
    bad = [(it["type"], it["space"], d) for it in F.items if mount_of(it) in ("floor", "wall_floor", "flat")
           for d, z in F.clear.items() if footprint(it).intersects(z)]
    assert bad == []


def test_no_wall_item_covers_a_door_opening(F):
    bad = [(it["type"], it["space"]) for it in F.items
           if mount_of(it) == "wall" and it.get("z", 0) < C.DOOR_HEIGHT and footprint(it).intersects(F.gaps)]
    assert bad == []


def test_floor_items_do_not_overlap(F):
    by_space = {}
    for it in F.items:
        if mount_of(it) in ("floor", "wall_floor"):
            by_space.setdefault(it["space"], []).append(footprint(it))
    bad = [s for s, fps in by_space.items() for a, b in combinations(fps, 2) if a.intersection(b).area > 1e-3]
    assert bad == []


def test_lecture_hall(F):
    hall = [i for i in F.items if i["space"] == "Lecture Hall A1"]
    types = {i["type"] for i in hall}
    assert {"hall_seat", "whiteboard", "projector_screen", "lectern", "teacher_desk"} <= types
    seats = [i for i in hall if i["type"] == "hall_seat"]
    assert len(seats) >= 100
    zs = [t["z"] for t in F.tiers if t["kind"] == "tier"]
    assert max(zs) == pytest.approx(C.TIER_MAX) and min(zs) == pytest.approx(C.TIER_STEP)
    # steps between neighbouring tiers are never more than one TIER_STEP
    assert all(b - a <= C.TIER_STEP + 1e-6 for a, b in zip(sorted(set(zs))[:-1], sorted(set(zs))[1:]))
    # door landings are at floor level: no tier covers a hall door
    for d in F.doors_of("Lecture Hall A1"):
        assert not any(t["geom"].buffer(0.05).contains(Point(d["pos"])) for t in F.tiers), d["name"]
    # every seat stands on the tier of its row
    for s in seats:
        p = Point(s["pos"])
        under = [t["z"] for t in F.tiers if t["geom"].buffer(1e-3).contains(p)]
        assert (under[0] if under else 0.0) == pytest.approx(s["z"])


def test_classrooms_face_their_board(L, F):
    import math
    for name in [n for n in L.polygons["name"] if n.startswith("Room A")]:
        board = [i for i in F.items if i["space"] == name and i["type"] == "whiteboard"]
        desks = [i for i in F.items if i["space"] == name and i["type"] == "desk_chair"]
        assert len(board) == 1 and desks, name
        b = board[0]
        for dsk in desks:
            front = (-math.sin(dsk["rot"]), math.cos(dsk["rot"]))
            to_board = (b["pos"][0] - dsk["pos"][0], b["pos"][1] - dsk["pos"][1])
            assert front[0] * to_board[0] + front[1] * to_board[1] > 0, name


def test_stairs_have_flights(F):
    for s in ("Stairwell (W)", "Stairwell (E)", "Stairwell (SE)"):
        dirs = sorted(i["dir"] for i in F.items if i["space"] == s and i["type"] == "stair_flight")
        assert dirs == ["down", "up"], s
    assert [i["dir"] for i in F.items if i["space"] == "External Stair (W)" and i["type"] == "stair_flight"] == ["down"]


# --- Windows and door leaves -------------------------------------------------
def test_windows_on_outer_walls_only(L, W):
    assert len(W.windows) >= 20
    ring = L.outline.exterior
    for w in W.windows:
        assert ring.distance(Point(w["center"])) < 0.05, w["space"]
        assert not w["box"].intersects(unary_union(list(W.gap_boxes.values()))), w["space"]


def test_nothing_hangs_on_a_window(F, W):
    boxes = unary_union([w["box"] for w in W.windows])
    bad = [(i["type"], i["space"]) for i in F.items if mount_of(i) in ("wall", "wall_floor")
           and i.get("z", 0) < C.WINDOW_TOP and footprint(i).intersects(boxes)]
    assert bad == []


def test_every_room_door_has_a_leaf(F):
    leaves = [i for i in F.items if i["type"] == "door_leaf"]
    room_doors = [d for d in F.doors if d["type"] == "Door" and not d["connects_to"].startswith("Elevator")]
    assert len(leaves) == len(room_doors) + 3          # A1 has three double doors (2 leaves each)


def test_decor(F):
    types = [i["type"] for i in F.items]
    assert types.count("lantern") >= 6
    assert types.count("lantern_post") == 4
    mural = [i for i in F.items if i["type"] == "mural"]
    assert len(mural) == 1 and mural[0]["space"] == "Main Corridor"
