"""Furniture layout for every space (PROJECT_SPEC §6.3), computed with shapely so it is testable.

Conventions
-----------
* An item has a local frame: x across its width `w`, y along its depth `d`.
  Local +y is the item's FRONT (where a seated person looks, where a board faces).
* `rot` rotates local -> data by `rot` radians (counter-clockwise), so the front
  vector in data meters is (-sin rot, cos rot). In three.js this is rotation.y = rot.
* `z` is the height the item stands on (tier, stage, wall mounting height).

Mount kinds (CATALOG[type]["mount"])
* floor      free-standing: footprint inside space.buffer(-FREE_INSET)
* wall_floor stands on the floor against a wall: inside space.buffer(-WALL_FACE)
* wall       hangs on a wall above the floor (boards, signs): inside space.buffer(-WALL_FACE)
* hang       hangs from the ceiling (wayfinding signs): inside the space
* door       sits in a door opening (elevator doors)
Floor and wall_floor items must not touch any door clear zone.
"""
import math

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

import config as C
from geometry import kind_of

CATALOG = {
    # type:            w,    d,    h,   mount,        collide
    "desk_chair":      (0.60, 0.90, 0.80, "floor", False),
    "teacher_desk":    (1.40, 0.70, 0.76, "floor", True),
    "teacher_chair":   (0.55, 0.55, 1.00, "floor", False),
    "whiteboard":      (2.40, 0.04, 1.20, "wall", False),
    "hall_seat":       (0.55, 0.60, 0.90, "floor", False),
    "projector_screen": (3.60, 0.06, 1.90, "wall", False),
    "lectern":         (0.60, 0.50, 1.10, "floor", True),
    "meeting_table":   (1.10, 3.00, 0.75, "floor", True),
    "office_chair":    (0.55, 0.55, 1.00, "floor", False),
    "wall_screen":     (1.60, 0.06, 0.95, "wall", False),
    "wc_stall":        (0.95, 1.50, 2.00, "wall_floor", True),
    "sink_counter":    (1.80, 0.55, 0.90, "wall_floor", True),
    "mirror":          (1.80, 0.02, 0.80, "wall", False),
    "stair_flight":    (1.20, 3.00, 1.70, "wall_floor", True),
    "elevator_door":   (1.00, 0.10, 2.20, "door", True),
    "door_frame":      (1.80, 0.30, 2.30, "door", False),
    "door_leaf":       (0.96, 0.04, 2.15, "door", False),
    "lantern":         (0.50, 0.50, 0.75, "hang", False),
    "lantern_post":    (0.45, 0.45, 2.40, "floor", True),
    "mural":           (6.00, 0.03, 1.80, "wall", False),
    "call_panel":      (0.14, 0.03, 0.30, "wall", False),
    "cabinet":         (0.80, 0.45, 2.00, "wall_floor", True),
    "server_rack":     (0.60, 1.00, 2.00, "wall_floor", True),
    "tree":            (0.60, 0.60, 4.50, "floor", True),
    "bench":           (1.60, 0.50, 0.45, "floor", True),
    "planter":         (0.90, 0.90, 0.80, "floor", True),
    "paving":          (2.40, 1.80, 0.03, "flat", False),
    "plant":           (0.50, 0.50, 1.30, "floor", True),
    "extinguisher":    (0.25, 0.20, 0.60, "wall_floor", False),
    "sign":            (0.30, 0.02, 0.15, "wall", False),
    "hanging_sign":    (1.40, 0.04, 0.32, "hang", False),
}
SEAT_TYPES = {"desk_chair", "hall_seat", "office_chair"}


# --- small vector helpers -----------------------------------------------------
def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def perp(v):
    return np.array([-v[1], v[0]])


def rot_of(front):
    """rot such that the item's front points along `front` (data meters)."""
    return math.atan2(-front[0], front[1])


def size_of(item):
    w, d, h, _, _ = CATALOG[item["type"]]
    return item.get("size") or [w, d, h]


def mount_of(item):
    return CATALOG[item["type"]][3]


def footprint(item):
    w, d, _ = size_of(item)
    g = box(-w / 2, -d / 2, w / 2, d / 2)
    g = affinity.rotate(g, item["rot"], origin=(0, 0), use_radians=True)
    return affinity.translate(g, *item["pos"])


def mrr_axes(poly):
    """Centre, long axis u, short axis v, long and short side of the minimum rotated rectangle."""
    r = poly.minimum_rotated_rectangle
    c = np.array(r.exterior.coords[:4])
    e0, e1 = c[1] - c[0], c[2] - c[1]
    if np.linalg.norm(e0) < np.linalg.norm(e1):
        e0, e1 = e1, e0
    u = unit(e0)
    return np.array(r.centroid.coords[0]), u, perp(u), float(np.linalg.norm(e0)), float(np.linalg.norm(e1))


def wall_point(poly, ctr, f):
    """Where the ray from ctr along f leaves the polygon."""
    far = ctr + f * 200
    inter = LineString([ctr, far]).intersection(poly.exterior)
    pts = [np.array(c) for g in getattr(inter, "geoms", [inter]) if not g.is_empty for c in g.coords]
    return min(pts, key=lambda p: np.linalg.norm(p - ctr))


def edges_of(poly):
    """(p0, p1, tangent, inward normal, length) of every exterior edge."""
    cs = np.array(poly.exterior.coords)
    out = []
    for a, b in zip(cs[:-1], cs[1:]):
        L = float(np.linalg.norm(b - a))
        if L < 0.3:
            continue
        t = (b - a) / L
        n = perp(t)
        mid = (a + b) / 2
        if not poly.contains(Point(mid + n * 0.05)):
            n = -n
        out.append((a, b, t, n, L))
    return out


def polys_only(g, min_area=1e-3):
    """Drop slivers, lines and points that boolean operations leave behind."""
    parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > min_area]
    parts = [q for p in parts for q in getattr(p, "geoms", [p])]
    return parts[0] if len(parts) == 1 else MultiPolygon(parts)


def annulus(c, r0, r1):
    return Point(c).buffer(r1, 256).difference(Point(c).buffer(max(r0, 0.001), 256))


def short_name(name):
    if name.startswith("Room "):
        return name[5:]
    if name.startswith("Electrical Control"):
        return "Electrical"
    if name.startswith("Office ("):
        return name[len("Office ("):-1]
    if name.startswith("W.C"):
        return "WC"
    if name.startswith("Meeting Room"):
        return "Meeting " + name[-2]
    if name.startswith("Elevator"):
        return "Elevator"
    if name.endswith(" B"):                    # duplicate names carry a " B" marker on the campus
        return name[:-2]
    return name


class Layout:
    def __init__(self, layers, walls, extra_paths=()):
        self.L = layers
        self.plan = layers.plan
        self.W = walls
        self.P = layers.polygons.set_index("name").geometry
        self.items, self.tiers, self.pits = [], [], []
        self.doors = walls.doors
        self.clear = {d["name"]: self.clear_zone(d) for d in self.doors}
        self.clear_all = unary_union(list(self.clear.values()))
        self.gaps = unary_union(list(walls.gap_boxes.values()))
        self.window_boxes = unary_union([w["box"] for w in walls.windows]) if walls.windows else Polygon()
        self.net_buf = unary_union([*layers.lines.geometry, *extra_paths]).buffer(C.CORRIDOR_PATH)
        self.blockers = {}          # space -> list of footprints of placed floor items

    # --- geometry of doors ---------------------------------------------------
    def clear_zone(self, d):
        w = d["width"] / 2 + C.DOOR_CLEAR_EXTRA
        y0 = -C.DOOR_CLEAR_DEPTH
        if d["name"] in self.W.open_doors:         # open stair: the flights start at the entry, keep the corridor side
            n = perp(unit(d["dir"]))
            inside = self.P[d["connects_to"]].contains(Point(np.array(d["pos"]) + n * 0.2))
            y0 = 0.0
            if inside:
                d = {**d, "dir": [-d["dir"][0], -d["dir"][1]]}
        g = box(-w, y0, w, C.DOOR_CLEAR_DEPTH)
        g = affinity.rotate(g, math.atan2(d["dir"][1], d["dir"][0]), origin=(0, 0), use_radians=True)
        return affinity.translate(g, *d["pos"])

    def doors_of(self, space):
        return [d for d in self.doors if d["connects_to"] == space]

    def door_normal_out(self, d, away_from):
        """Unit normal at the door pointing away from polygon `away_from`."""
        n = perp(unit(d["dir"]))
        p = np.array(d["pos"])
        return n if not away_from.contains(Point(p + n * 0.4)) else -n

    def wall_face(self, p, along, nout, off):
        """Distance from the door line to the wall face on the `nout` side, measured next to the door."""
        sample = np.asarray(p) + along * off
        for t in np.arange(0.0, 0.8, 0.005):
            if not self.W.solid.contains(Point(sample + nout * t)):
                if t == 0.0 and self.W.glass_lines.distance(Point(sample)) < 0.01:
                    return C.MULLION_SIZE / 2                # a door in a glazed wall
                return t
        return C.WALL_FACE

    def on_wall(self, d, nout, off, item):
        """Mount `item` on the wall face beside (off != 0) or above (off == 0) door d."""
        p, along = np.array(d["pos"]), unit(d["dir"])
        t = self.wall_face(p, along, nout, off if off else d["width"] / 2 + 0.15)
        item["pos"] = p + along * off + nout * (t + 0.011)
        item["rot"] = rot_of(nout)
        item["space"] = self.space_at(item["pos"] + nout * 0.05) or self.space_at(p + nout * 0.5)
        if footprint(item).intersection(self.W.solid).area > 1e-4 or item["space"] is None:
            return None                     # would sink into a wall (e.g. past a corner)
        return self.add(item)

    def space_at(self, xy):
        p = Point(xy)
        for name, g in self.P.items():
            if g.contains(p):
                return name
        return None

    # --- placement -------------------------------------------------------------
    def ok(self, item, extra=None, net=False, inset=None):
        poly = self.P[item["space"]]
        fp = footprint(item)
        mount = mount_of(item)
        if inset is None:
            inset = {"floor": C.FREE_INSET, "flat": C.FREE_INSET}.get(mount, C.WALL_FACE - 0.005)
        if not poly.buffer(-inset, join_style="mitre").contains(fp):
            return False
        if mount in ("floor", "wall_floor", "flat"):
            if fp.intersects(self.clear_all):
                return False
            if net and fp.intersects(self.net_buf):
                return False
        if mount in ("floor", "wall_floor"):
            if any(fp.intersection(b).area > 1e-4 for b in self.blockers.get(item["space"], [])):
                return False
        if mount == "wall" and item.get("z", 0) < C.DOOR_HEIGHT and fp.intersects(self.gaps):
            return False
        if mount in ("wall", "wall_floor") and item.get("z", 0) < C.WINDOW_TOP and fp.intersects(self.window_boxes):
            return False                       # nothing hangs on, or stands against, a window
        if extra is not None and fp.intersects(extra):
            return False
        return True

    def add(self, item):
        item.setdefault("z", 0.0)
        item["pos"] = [float(item["pos"][0]), float(item["pos"][1])]
        item["rot"] = float(item["rot"])
        if mount_of(item) in ("floor", "wall_floor"):
            self.blockers.setdefault(item["space"], []).append(footprint(item))
        self.items.append(item)
        return item

    def try_add(self, item, **kw):
        if self.ok(item, **kw):
            return self.add(item)
        return None

    def along_walls(self, space, typ, n, size=None, offset=None, net=False, extra=None, spread=(), z=0.0, step=0.4):
        """Place up to n items against the walls of `space`, spread out, facing into the room."""
        poly = self.P[space]
        w, d, h = size or CATALOG[typ][:3]
        if offset is None:
            offset = (C.FREE_INSET + 0.02) if CATALOG[typ][3] == "floor" else C.WALL_FACE
        cands = []
        for a, b, t, nrm, L in edges_of(poly):
            for s in np.arange(w / 2 + 0.15, L - w / 2 - 0.15 + 1e-9, step):
                it = {"type": typ, "space": space, "pos": a + t * s + nrm * (offset + d / 2),
                      "rot": rot_of(nrm), "z": z}
                if size:
                    it["size"] = list(size)
                cands.append(it)
        placed = []
        anchors = [np.asarray(p) for p in spread]
        for _ in range(n):
            best, best_score = None, -1
            for it in cands:
                if not self.ok(it, extra=extra, net=net):
                    continue
                pts = anchors + [np.asarray(p["pos"]) for p in placed]
                score = min((np.linalg.norm(np.asarray(it["pos"]) - p) for p in pts), default=1e9)
                if score > best_score:
                    best, best_score = it, score
            if best is None:
                break
            placed.append(self.add(dict(best)))
        return placed

    # =========================================================================
    # Space kinds
    # =========================================================================
    def classroom(self, space):
        poly = self.P[space]
        doors = self.doors_of(space)
        ctr, u, v, L, W = mrr_axes(poly)
        dpos = [np.array(d["pos"]) for d in doors]
        # whiteboard on the short wall farthest from the door(s)
        sg = max((1, -1), key=lambda s: min(np.linalg.norm(ctr + s * u * L / 2 - p) for p in dpos))
        f = sg * u                         # toward the board
        v0, L0, W0 = v, L, W
        # first choice above; the others only matter where windows or doors leave no room for a board
        for f, v, L, W in ((f, v0, L0, W0), (-f, v0, L0, W0), (v0, u, W0, L0), (-v0, u, W0, L0)):
            g = -f                             # into the room
            B = wall_point(poly, ctr, f)
            if np.dot(v, np.mean(dpos, axis=0) - B) > 0:
                v = -v                         # +v = side away from the doors
            at = lambda s, t, B=B, g=g, v=v: B + g * s + v * t

            bw0 = float(min(3.6, max(1.2, W - 1.6)))
            done = False
            for bw in (bw0, bw0 - 0.6, bw0 - 1.2, 1.2):
                for t in (0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9):
                    if not done and bw >= 1.2:
                        done = bool(self.try_add({"type": "whiteboard", "space": space, "pos": at(C.WALL_FACE + 0.02, t),
                                                  "rot": rot_of(g), "z": 0.9, "size": [bw, 0.04, 1.2]}))
            if done:
                break
        # teacher desk + chair beside the board's clear zone, on the side away from the doors
        t_desk = max(0.0, W / 2 - C.FREE_INSET - 0.75)
        for t in (t_desk, -t_desk, 0.0):
            desk = {"type": "teacher_desk", "space": space, "pos": at(1.9, t), "rot": rot_of(g)}
            chair = {"type": "teacher_chair", "space": space, "pos": at(1.15, t), "rot": rot_of(g)}
            if self.ok(desk) and self.ok(chair):
                self.add(desk)
                self.add(chair)
                break
        # student rows facing the board
        p = C.DESK_COL_PITCH
        avail = W - 2 * C.FREE_INSET
        n = int((avail - C.CLASS_AISLE) // p)
        if n >= 4:                                   # centre aisle, same number of desks on both sides
            n -= n % 2
            nl = n // 2
            left = [-(C.CLASS_AISLE / 2) - p / 2 - i * p for i in range(nl)]
            right = [(C.CLASS_AISLE / 2) + p / 2 + i * p for i in range(n - nl)]
            cols = left + right
            shift = (sum(cols) / len(cols)) if len(cols) else 0
            cols = [c - shift for c in cols]
        else:                                        # side aisle on the door side (-v)
            start = W / 2 - C.FREE_INSET - p / 2
            cols = [start - i * p for i in range(n)]
        s = C.CLASS_FIRST_ROW + C.DESK_ROW_PITCH / 2
        rows = 0
        while s + C.DESK_ROW_PITCH / 2 <= L:
            for t in cols:
                self.try_add({"type": "desk_chair", "space": space, "pos": at(s, t), "rot": rot_of(f)})
            s += C.DESK_ROW_PITCH
            rows += 1

    def office(self, space):
        """Private office: desk at the end away from the door, visitor chairs, cabinets, a small meeting table."""
        poly = self.P[space]
        ctr, u, v, L, W = mrr_axes(poly)
        dpos = [np.array(d["pos"]) for d in self.doors_of(space)]
        sg = max((1, -1), key=lambda s: min(np.linalg.norm(ctr + s * u * L / 2 - p) for p in dpos))
        g = -sg * u                                             # from the desk into the room
        B = wall_point(poly, ctr, -g)
        at = lambda s, t: B + g * s + v * t
        for t in (-1.0, 0.0, 1.0):                              # cabinets behind the desk
            self.try_add({"type": "cabinet", "space": space, "pos": at(C.WALL_FACE + 0.225, t * 0.82), "rot": rot_of(g)})
        self.try_add({"type": "teacher_desk", "space": space, "pos": at(2.6, 0), "rot": rot_of(g), "size": [2.0, 0.85, 0.76]})
        self.try_add({"type": "teacher_chair", "space": space, "pos": at(1.7, 0), "rot": rot_of(g)})
        for t in (-0.55, 0.55):
            self.try_add({"type": "office_chair", "space": space, "pos": at(3.65, t), "rot": rot_of(-g)})
        # meeting table in the rest of the room
        Lt = float(np.clip(L - 9.5, 1.6, 3.2))
        mid = 4.6 + (L - 4.6 - 1.8) / 2
        table = {"type": "meeting_table", "space": space, "pos": at(mid, 0), "rot": rot_of(u), "size": [1.1, Lt, 0.75]}
        if self.try_add(table):
            k = int((Lt - 0.6) // 0.75) + 1
            for side in (1, -1):
                for i in range(k):
                    a = -(k - 1) * 0.75 / 2 + i * 0.75
                    self.try_add({"type": "office_chair", "space": space, "pos": at(mid + a, side * 0.9),
                                  "rot": rot_of(-v * side)})
        for typ, n in (("cabinet", 2), ("plant", 2)):
            self.along_walls(space, typ, n, spread=[i["pos"] for i in self.items if i["space"] == space])

    def meeting(self, space):
        poly = self.P[space]
        doors = self.doors_of(space)
        ctr, u, v, L, W = mrr_axes(poly)
        dpos = [np.array(d["pos"]) for d in doors]
        Lt = max(1.6, L - 3.4)
        self.add({"type": "meeting_table", "space": space, "pos": ctr, "rot": rot_of(u), "size": [1.1, Lt, 0.75]})
        k = int((Lt - 0.6) // 0.75) + 1
        for side in (1, -1):
            for i in range(k):
                a = -(k - 1) * 0.75 / 2 + i * 0.75
                self.try_add({"type": "office_chair", "space": space, "pos": ctr + u * a + v * side * 0.9,
                              "rot": rot_of(-v * side)})
        for side in (1, -1):
            self.try_add({"type": "office_chair", "space": space, "pos": ctr + u * side * (Lt / 2 + 0.45),
                          "rot": rot_of(-u * side)})
        sg = max((1, -1), key=lambda s: min(np.linalg.norm(ctr + s * u * L / 2 - p) for p in dpos))
        B = wall_point(poly, ctr, sg * u)
        self.try_add({"type": "wall_screen", "space": space, "pos": B - sg * u * (C.WALL_FACE + 0.03),
                      "rot": rot_of(-sg * u), "z": 1.0})

    def wc(self, space):
        poly = self.P[space]
        doors = self.doors_of(space)
        edges = edges_of(poly)
        door_edge = lambda e: any(LineString([e[0], e[1]]).distance(Point(d["pos"])) < 0.05 for d in doors)
        a, b, t, n, L = max((e for e in edges if not door_edge(e)), key=lambda e: e[4])
        w, d, _ = CATALOG["wc_stall"][:3]
        stalls = []
        s = C.WALL_FACE + w / 2
        while s + w / 2 <= L - C.WALL_FACE + 1e-9 and len(stalls) < 4:
            it = self.try_add({"type": "wc_stall", "space": space, "pos": a + t * s + n * (C.WALL_FACE + d / 2),
                               "rot": rot_of(n)})
            if it:
                stalls.append(footprint(it))
                s += w
            else:
                s += 0.1
        keep_out = unary_union(stalls).buffer(1.0) if stalls else None
        # sink counter + mirror on the most opposite wall that has room
        for e in sorted((e for e in edges if e[0] is not a), key=lambda e: (np.dot(e[3], n), -e[4])):
            ea, eb, et, en, eL = e
            placed = False
            for length in (2.4, 1.8, 1.2, 0.9):
                for s in np.arange(C.WALL_FACE + length / 2, eL - C.WALL_FACE - length / 2 + 1e-9, 0.1):
                    it = {"type": "sink_counter", "space": space, "size": [length, 0.55, 0.9],
                          "pos": ea + et * s + en * (C.WALL_FACE + 0.275), "rot": rot_of(en)}
                    if self.ok(it, extra=keep_out):
                        self.add(it)
                        self.add({"type": "mirror", "space": space, "size": [length, 0.02, 0.8], "z": 1.15,
                                  "pos": ea + et * s + en * (C.WALL_FACE + 0.011), "rot": rot_of(en)})
                        placed = True
                        break
                if placed:
                    break
            if placed:
                break

    def stair(self, space, external=False):
        poly = self.P[space]
        doors = self.doors_of(space)
        ctr, u, v, L, W = mrr_axes(poly)
        best = None
        for a_vec, Ha, b_vec, Hb in ((u, L / 2, v, W / 2), (v, W / 2, u, L / 2)):
            for sg in (1, -1):
                R = min(C.STAIR_RUN_MAX, 2 * Ha - 2 * C.WALL_FACE - C.STAIR_LANDING)
                if R < 2.0:
                    continue
                far = sg * (Ha - C.WALL_FACE)
                near = far - sg * R
                corners = [ctr + a_vec * aa + b_vec * bb for aa in (near, far)
                           for bb in (-Hb + C.WALL_FACE, Hb - C.WALL_FACE)]
                rect = Polygon([corners[0], corners[1], corners[3], corners[2]])
                score = min(rect.distance(Point(d["pos"])) for d in doors)
                key = (round(score, 1), R)
                if best is None or key > best[0]:
                    best = (key, a_vec, b_vec, sg, R, Ha, Hb, far, near)
        _, a_vec, b_vec, sg, R, Ha, Hb, far, near = best
        front = sg * a_vec
        inner = 2 * Hb - 2 * C.WALL_FACE
        for delta in np.arange(0.0, 0.81, 0.1):         # pull the far end in until the flights fit the real polygon
            far2, R2 = far - sg * delta, R - delta
            n = max(3, round(R2 / C.STAIR_TREAD))
            mid_a = far2 - sg * R2 / 2
            if external:
                width = min(2.0, inner - 2 * delta)
                db = np.mean([np.dot(np.array(d["pos"]) - ctr, b_vec) for d in doors])
                lim = Hb - C.WALL_FACE - delta - width / 2
                flights = [("down", float(np.clip(db, -lim, lim)), width)]
            else:
                width = (inner - 0.1) / 2
                flights = [("up", -Hb + C.WALL_FACE + width / 2, width),
                           ("down", Hb - C.WALL_FACE - width / 2, width)]
            its = [{"type": "stair_flight", "space": space, "pos": ctr + a_vec * mid_a + b_vec * bc,
                    "rot": rot_of(front), "size": [w, R2, n * C.STAIR_RISE], "dir": direction, "steps": n}
                   for direction, bc, w in flights]
            if all(self.ok(it) for it in its):
                for it in its:
                    self.add(it)
                    if it["dir"] == "down":
                        self.pits.append({"space": space, "geom": footprint(it), "depth": n * C.STAIR_RISE + 0.15})
                return

    def drawn_stair(self, space):
        """Flights digitized from the plaque (Building B)."""
        for direction, a, b, width in self.plan.flights_px[space]:
            a, b = np.array(self.plan.to_m(*a)), np.array(self.plan.to_m(*b))
            run = float(np.linalg.norm(b - a))
            w = float(np.linalg.norm(np.array(self.plan.to_m(width, 0)) - np.array(self.plan.to_m(0, 0))))
            n = max(3, round(run / C.STAIR_TREAD))
            it = self.add({"type": "stair_flight", "space": space, "pos": (a + b) / 2, "rot": rot_of(b - a),
                           "size": [w, run, n * C.STAIR_RISE], "dir": direction, "steps": n})
            if direction == "down":
                self.pits.append({"space": space, "geom": footprint(it), "depth": n * C.STAIR_RISE + 0.15})

    def elevator(self, space):
        for d in self.doors_of(space):
            nout = self.door_normal_out(d, self.P[space])
            along = unit(d["dir"])
            p = np.array(d["pos"])
            self.add({"type": "elevator_door", "space": space, "pos": p, "rot": rot_of(nout),
                      "size": [d["width"], 0.1, C.DOOR_HEIGHT]})
            for off in (0.62, 0.75, 0.9):
                if any(self.on_wall(d, nout, sgn * (d["width"] / 2 + off - 0.5), {"type": "call_panel", "z": 1.0})
                       for sgn in (1, -1)):
                    break
            self.on_wall(d, nout, 0, {"type": "sign", "z": 2.3, "size": [0.32, 0.02, 0.26], "text": "1",
                                      "style": "floor"})

    def electrical(self, space):
        self.along_walls(space, "cabinet", 8, step=0.8)
        d = self.doors_of(space)[0]
        nout = self.door_normal_out(d, self.P[space])
        self.on_wall(d, nout, 0, {"type": "sign", "z": 2.28, "size": [0.6, 0.02, 0.3], "text": "DANGER",
                                  "style": "danger"})

    def data(self, space):
        poly = self.P[space]
        ctr, u, v, L, W = mrr_axes(poly)
        dpos = np.mean([d["pos"] for d in self.doors_of(space)], axis=0)
        # a row of racks against the long wall farthest from the door, spread along it
        for side in sorted((1, -1), key=lambda s: -np.linalg.norm(ctr + v * s * W / 2 - dpos)):
            B = ctr + v * side * (W / 2 - C.WALL_FACE - 0.5)
            got = 0
            for a in np.arange(L / 2 - 0.4, -L / 2 + 0.3, -0.1):
                it = {"type": "server_rack", "space": space, "pos": B + u * a, "rot": rot_of(-v * side)}
                if got < 3 and self.ok(it):
                    self.add(it)
                    got += 1
            if got:
                break

    def courtyard(self, space):
        poly = self.P[space]
        inner = poly.buffer(-1.6)
        grid = [np.array((x, y)) for x in np.arange(*poly.bounds[0::2], 0.5) for y in np.arange(*poly.bounds[1::2], 0.5)
                if inner.contains(Point(x, y))]
        trees = []
        for _ in range(2):
            best = max(grid, key=lambda p: min([poly.exterior.distance(Point(p))] +
                                               [np.linalg.norm(p - q) * 0.7 for q in trees]))
            it = self.try_add({"type": "tree", "space": space, "pos": best, "rot": 0.0})
            if it:
                trees.append(best)
        tree_zone = unary_union([Point(t).buffer(1.2) for t in trees])
        for bench in self.along_walls(space, "bench", 2, extra=tree_zone, spread=trees):
            f = np.array([-math.sin(bench["rot"]), math.cos(bench["rot"])])
            self.try_add({"type": "paving", "space": space, "pos": np.array(bench["pos"]) + f * 0.55,
                          "rot": bench["rot"], "size": [2.2, 1.5, 0.03]})
        self.along_walls(space, "planter", 2, extra=tree_zone, spread=trees + [i["pos"] for i in self.items
                                                                             if i["space"] == space])

    def lecture_hall(self, space):
        poly = self.P[space]
        inner = poly.buffer(-C.WALL_FACE, join_style="mitre")
        minx = poly.bounds[0]
        west = [(a, b) for a, b in zip(poly.exterior.coords[:-1], poly.exterior.coords[1:])
                if abs(a[0] - minx) < 1e-6 and abs(b[0] - minx) < 1e-6][0]
        c = np.array(((west[0][0] + west[1][0]) / 2, (west[0][1] + west[1][1]) / 2))
        east = np.array((1.0, 0.0))
        self.hall_board_center = c

        # stage, board, screen, lectern, teacher desk
        stage = box(c[0], c[1] - C.STAGE_HALF_W, c[0] + C.STAGE_DEPTH, c[1] + C.STAGE_HALF_W).intersection(inner)
        self.tiers.append({"space": space, "geom": polys_only(stage), "z": C.STAGE_Z, "kind": "stage"})
        wall_x = c[0] + C.WALL_FACE
        self.add({"type": "whiteboard", "space": space, "pos": (wall_x + 0.02, c[1]), "rot": rot_of(east),
                  "z": C.STAGE_Z + 0.85, "size": [3.6, 0.04, 1.2]})
        self.add({"type": "projector_screen", "space": space, "pos": (wall_x + 0.03, c[1]), "rot": rot_of(east),
                  "z": C.STAGE_Z + 2.25, "size": [3.6, 0.06, 1.9]})
        self.add({"type": "lectern", "space": space, "pos": (c[0] + 1.4, c[1] - 1.9), "rot": rot_of(east),
                  "z": C.STAGE_Z})
        self.add({"type": "teacher_desk", "space": space, "pos": (c[0] + 1.5, c[1] + 1.7), "rot": rot_of(east),
                  "z": C.STAGE_Z})
        self.add({"type": "teacher_chair", "space": space, "pos": (c[0] + 0.75, c[1] + 1.7), "rot": rot_of(east),
                  "z": C.STAGE_Z})

        # raked tiers: one per row, plus rings of steps around each door landing
        radii = list(np.arange(C.HALL_ROW_R0, (self.plan.hall_row_rmax or C.HALL_ROW_RMAX) + 1e-9, C.HALL_ROW_PITCH))
        zk = [min(C.TIER_MAX, C.TIER_STEP * k) for k in range(len(radii))]
        half = C.HALL_ROW_PITCH / 2
        bands = [annulus(c, r - half, (r + half) if k < len(radii) - 1 else 200) for k, r in enumerate(radii)]
        clear = unary_union([self.clear[d["name"]] for d in self.doors_of(space)]).intersection(inner)
        nring = int(round(C.TIER_MAX / C.TIER_STEP))
        rings = [clear] + [clear.buffer(C.DOOR_STEP_TREAD * j).difference(clear.buffer(C.DOOR_STEP_TREAD * (j - 1)))
                           for j in range(1, nring)]
        rings.append(inner.difference(clear.buffer(C.DOOR_STEP_TREAD * (nring - 1))))
        by_z = {}
        for k, band in enumerate(bands):
            for j, ring in enumerate(rings):
                piece = band.intersection(ring).intersection(inner).difference(stage)
                if piece.area > 1e-3:
                    z = round(min(zk[k], C.TIER_STEP * j), 3)
                    by_z.setdefault(z, []).append(piece)
        for z, pieces in sorted(by_z.items()):
            if z > 0:
                self.tiers.append({"space": space, "geom": polys_only(unary_union(pieces).simplify(0.01)), "z": z, "kind": "tier"})
        lowered = [unary_union([rings[j] for j in range(len(rings)) if C.TIER_STEP * j < zk[k] - 1e-9])
                   for k in range(len(radii))]

        # curved rows of seats facing the board midpoint
        seat_zone = poly.buffer(-C.HALL_SEAT_INSET, join_style="mitre")
        avoid = stage.buffer(0.6)
        for k, r in enumerate(radii):
            dphi = C.HALL_SEAT_PITCH / r
            m = int((math.pi / 2) // dphi)
            for i in range(-m, m + 1):
                phi = i * dphi
                if any(abs(r * math.sin(phi - a)) < C.HALL_AISLE_W / 2 + 0.28 for a in C.HALL_AISLE_ANGLES):
                    continue
                pos = c + r * np.array((math.cos(phi), math.sin(phi)))
                it = {"type": "hall_seat", "space": space, "pos": pos, "rot": phi + math.pi / 2, "z": zk[k], "row": k}
                fp = footprint(it)
                if not seat_zone.contains(fp) or fp.intersects(avoid) or fp.intersects(lowered[k]):
                    continue
                self.try_add(it, inset=C.HALL_SEAT_INSET)

    def corridors(self):
        """Signs, extinguishers, benches and plants in the circulation spaces."""
        outline = self.L.outline
        for d in self.doors:
            p = np.array(d["pos"])
            along = unit(d["dir"])
            if d["type"] in ("Exit", "Link") or outline.exterior.distance(Point(p)) < 0.05:
                # doors in the outer wall: signs go on the inside of the building
                nout = perp(along) if outline.contains(Point(p + perp(along) * 0.4)) else -perp(along)
            else:
                nout = self.door_normal_out(d, self.P[d["connects_to"]])
            side_space = self.space_at(p + nout * 0.5)
            if side_space is None:
                continue
            if d["type"] == "Exit":                  # a door frame around each building exit
                self.add({"type": "door_frame", "space": side_space, "pos": p, "rot": rot_of(nout),
                          "size": [d["width"], 0.3, C.DOOR_HEIGHT]})
            if d["name"] in self.W.open_doors:       # no wall above an open stair: the sign hangs
                self.add({"type": "hanging_sign", "space": side_space, "pos": p + nout * 0.1, "rot": rot_of(nout),
                          "z": 2.35, "size": [0.8, 0.04, 0.28], "text": "EXIT", "style": "exit", "double": True})
            elif d["type"] in ("Exit", "Stair Entry"):
                self.on_wall(d, nout, 0, {"type": "sign", "z": 2.28, "size": [0.8, 0.02, 0.28], "text": "EXIT",
                                          "style": "exit"})
            if d["type"] == "Door":
                text = short_name(d["connects_to"])
                w = max(0.32, 0.075 * len(text) + 0.12)
                for sgn in (1, -1):
                    off = d["width"] / 2 + 0.12 + w / 2
                    if self.W.solid.contains(Point(p + along * sgn * off)) and \
                            self.W.solid.contains(Point(p + along * sgn * (off + w / 2))):
                        self.on_wall(d, nout, sgn * off, {"type": "sign", "z": 1.42, "size": [w, 0.02, 0.16],
                                                          "text": text, "style": "room"})
                        break
            if d["type"] == "Stair Entry" and d["connects_to"] not in self.plan.outside:
                for sgn in (1, -1):
                    off = d["width"] / 2 + 0.6
                    it = {"type": "extinguisher", "space": side_space, "rot": rot_of(nout),
                          "pos": p + along * sgn * off + nout * (C.WALL_FACE + 0.1)}
                    if self.W.solid.contains(Point(p + along * sgn * off)) and self.try_add(it):
                        break

        # wayfinding signs over each branch corridor that leaves the main spine
        lines = self.L.lines
        spine = lines.set_index("name").geometry[self.plan.spine]
        access = lines[lines["type"] == "Door Access"]
        for _, row in lines[lines["type"] == "Branch Corridor"].iterrows():
            br = row.geometry
            hit = br.intersection(spine)
            if hit.is_empty or hit.geom_type != "Point":
                continue
            j = np.array(hit.coords[0])
            for end in (np.array(br.coords[0]), np.array(br.coords[-1])):
                if np.linalg.norm(end - j) < 3.0:
                    continue
                dirv = unit(end - j)
                seg = LineString([j, end])
                names = []
                for _, a in access.iterrows():
                    foot = Point(a.geometry.coords[-1])
                    if seg.distance(foot) < 1e-3:
                        dn = a["name"].removeprefix("Access ")
                        target = next(x["connects_to"] for x in self.doors if x["name"] == dn)
                        names.append((seg.project(foot), short_name(target)))
                way = [n for n, (t, pp, _) in self.L.points.set_index("name")[["type", "geometry", "connects_to"]]
                       .iterrows() if t in ("Exit", "Stair Entry") and seg.distance(pp) < 1e-3]
                labels = list(dict.fromkeys(n for _, n in sorted(names)))
                exit_here = any(w.startswith("EXIT") for w in way)
                text = " · ".join(labels[:3]) + ("  →  EXIT" if exit_here else "")
                if not text.strip():
                    continue
                pos = j + dirv * 1.3
                space = self.space_at(pos)
                self.add({"type": "hanging_sign", "space": space, "pos": pos, "rot": rot_of(-dirv), "z": 2.35,
                          "size": [max(1.2, 0.09 * len(text) + 0.2), 0.04, 0.32], "text": text,
                          "style": "exit" if exit_here and not labels else "way", "double": True})

        for space, nb, npl in self.plan.lobbies:
            benches = self.along_walls(space, "bench", nb, net=True)
            self.along_walls(space, "plant", npl, net=True, spread=[b["pos"] for b in benches])

    def door_leaves(self):
        """A leaf standing open (DOOR_LEAF_ANGLE) into the room at every room door; double leaves at the hall."""
        ang = math.radians(C.DOOR_LEAF_ANGLE)
        for d in self.doors:
            if d["type"] != "Door" or kind_of(d["connects_to"]) == "elevator":
                continue
            room = self.P[d["connects_to"]]
            along = unit(d["dir"])
            n_in = -self.door_normal_out(d, room)
            p = np.array(d["pos"])
            w = d["width"]
            hinges = [(-1, w)] if w < 1.3 else [(-1, w / 2), (1, w / 2)]
            for side, lw in hinges:
                hinge = p + along * side * (w / 2 - 0.02)
                e = -side * along * math.cos(ang) + n_in * math.sin(ang)
                ctr = hinge + e * (lw - 0.04) / 2
                self.add({"type": "door_leaf", "space": d["connects_to"], "pos": ctr,
                          "rot": math.atan2(e[1], e[0]), "size": [lw - 0.04, 0.04, 2.15]})

    def decor(self):
        """A touch of China: a row of red lanterns down the main corridor, lantern posts in the
        courtyards and an ink-wash mural on the lecture hall's corridor wall (original artwork)."""
        spine = self.L.lines.set_index("name").geometry[self.plan.spine]
        y = spine.coords[0][1]
        x0, x1 = spine.bounds[0], spine.bounds[2]
        for x in np.arange(x0 + 3.0, x1 - 2.0, C.LANTERN_SPACING):
            space = self.space_at((x, y))
            if space:
                self.add({"type": "lantern", "space": space, "pos": (x, y), "rot": 0.0, "z": C.LANTERN_Z})
        for court in [n for n in self.plan.units if kind_of(n) == "courtyard"]:
            self.along_walls(court, "lantern_post", 2, spread=[i["pos"] for i in self.items if i["space"] == court])
        # mural: centred on the corridor face of the lecture hall's wall
        hall = self.P[self.plan.hall]
        cs = list(hall.exterior.coords)
        n = np.array((0.0, -1.0 if self.plan.mural_side == "south" else 1.0))
        wy = hall.bounds[1] if n[1] < 0 else hall.bounds[3]
        a, b = next((p, q) for p, q in zip(cs[:-1], cs[1:]) if abs(p[1] - wy) < 1e-6 and abs(q[1] - wy) < 1e-6)
        mid = np.array(((a[0] + b[0]) / 2, wy))
        width = min(C.MURAL_W, abs(b[0] - a[0]) - 0.6)
        t = self.wall_face(mid, np.array((1.0, 0.0)), n, 0.0)
        self.try_add({"type": "mural", "space": self.plan.main_corridor, "pos": mid + n * (t + 0.016),
                      "rot": rot_of(n), "z": C.MURAL_Z, "size": [width, 0.03, C.MURAL_H]})

    # =========================================================================
    def build(self):
        kind_fn = {"classroom": self.classroom, "meeting": self.meeting, "wc": self.wc, "elevator": self.elevator,
                   "electrical": self.electrical, "data": self.data, "courtyard": self.courtyard,
                   "lecture_hall": self.lecture_hall, "office": self.office}
        for name in self.plan.units:
            k = kind_of(name)
            if name in self.plan.flights_px:
                self.drawn_stair(name)
            elif k == "stair":
                self.stair(name)
            elif k == "external_stair":
                self.stair(name, external=True)
            else:
                kind_fn[k](name)
        self.corridors()
        self.door_leaves()
        self.decor()
        return self


def build_furniture(layers, walls, extra_paths=()):
    return Layout(layers, walls, extra_paths).build()
