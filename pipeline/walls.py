"""Wall footprints with door gaps, lintels, glazing and the external-stair railing.

The digitized data has no walls: rooms touch the corridors with zero gap.
Walls are built from linework (unit boundaries + building outline), buffered
to WALL_T, with a box cut out at every door / stair entry / exit (and, on the campus,
at every opening toward a link between the buildings).
"""
import math

import numpy as np
from dataclasses import dataclass, field

from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import linemerge, unary_union

import config as C
from geometry import kind_of

@dataclass
class Walls:
    pieces: list = field(default_factory=list)     # dicts: geom, base, height, material
    windows: list = field(default_factory=list)    # dicts: space, box (cut box), center, dir, width
    glass: list = field(default_factory=list)      # dicts: geom, height
    doors: list = field(default_factory=list)      # dicts: name, type, connects_to, pos, dir, width
    wall_lines: object = None                      # linework of solid walls (before gaps)
    glass_lines: object = None                     # linework of glazed walls
    solid: object = None                           # union of every full-height wall footprint after gaps
    gap_boxes: dict = field(default_factory=dict)
    open_doors: set = field(default_factory=set)   # entries on an open edge (no wall there, so no gap)


def segments(geom):
    """Explode (Multi)LineString into 2-point LineStrings."""
    out = []
    for g in getattr(geom, "geoms", [geom]):
        cs = list(g.coords)
        out += [LineString([a, b]) for a, b in zip(cs[:-1], cs[1:]) if a != b]
    return out


def covered(seg, zone, frac=0.9):
    return seg.intersection(zone).length >= frac * seg.length


def as_lines(segs):
    if not segs:
        return MultiLineString()
    m = linemerge(segs)
    return m if m.geom_type == "MultiLineString" else MultiLineString([m])


def thick(lines, width, cap="square"):
    return unary_union([g.buffer(width / 2, cap_style=cap, join_style="mitre")
                        for g in getattr(lines, "geoms", [lines])])


def door_width(plan, name, ptype, target):
    if name in plan.door_width:
        return plan.door_width[name]
    if ptype == "Exit":
        return C.DOOR_WIDTH["exit"]
    if ptype == "Stair Entry":
        return C.DOOR_WIDTH["stair"]
    if target == plan.hall:
        return C.DOOR_WIDTH["hall"]
    return C.DOOR_WIDTH["default"]


def polys(geom):
    return [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and g.area > 1e-4]


def oriented_box(p, d, w, depth=C.DOOR_CUT_DEPTH):
    """Box of width w along direction d (and `depth` across it), centred on p."""
    g = box(-w / 2, -depth / 2, w / 2, depth / 2)
    g = affinity.rotate(g, math.atan2(d[1], d[0]), origin=(0, 0), use_radians=True)
    return affinity.translate(g, *p)


def add_glazing(W, lines, keep_out, gaps=None):
    """Glazed walls along `lines`: panes, top/bottom rails and mullions every ~1.5 m.
    `gaps` (door openings) are cut out; a panel fills the wall above them (material lintel, because the
    web app's collision ignores raised walls but not raised glass)."""
    cut = lambda g: g.difference(gaps) if gaps is not None and g.intersects(gaps) else g
    panes = thick(lines, C.GLASS_T, cap="flat").difference(keep_out)
    for g in polys(cut(panes)):
        W.glass.append({"geom": g, "base": 0.0, "height": C.GLASS_HEIGHT, "kind": "glazing"})
    rails = thick(lines, C.MULLION_SIZE, cap="flat").difference(keep_out)
    for g in polys(rails):
        for low in polys(cut(g)):
            W.pieces.append({"geom": low, "base": 0.0, "height": C.GLASS_RAIL_H, "material": "frame"})
        if gaps is not None and g.intersects(gaps):
            for over in polys(g.intersection(gaps)):
                W.pieces.append({"geom": over, "base": C.DOOR_HEIGHT, "height": C.GLASS_HEIGHT - C.GLASS_RAIL_H,
                                 "material": "lintel"})
        W.pieces.append({"geom": g, "base": C.GLASS_HEIGHT - C.GLASS_RAIL_H,
                         "height": C.GLASS_HEIGHT, "material": "frame"})
    for line in lines.geoms:
        n = max(1, round(line.length / C.MULLION_SPACING))
        for i in range(1, n):
            q = line.interpolate(i / n, normalized=True)
            if gaps is not None and gaps.intersects(q):
                continue
            W.pieces.append({"geom": q.buffer(C.MULLION_SIZE / 2, cap_style="square"), "base": 0.0,
                             "height": C.GLASS_HEIGHT, "material": "frame"})


def build_walls(layers, links=()):
    """`links`: extra openings toward the links of the campus, as dicts name, pos (m), connects_to, width."""
    plan = layers.plan
    outline = layers.outline
    P = layers.polygons.set_index("name")
    unit_names = list(plan.units)
    courtyards = [n for n in unit_names if n.startswith("Courtyard")]
    others = [n for n in unit_names if n not in courtyards and n not in plan.outside]

    # 1) linework, noded at every intersection
    linework = unary_union([P.geometry[n].boundary for n in unit_names if n not in plan.outside] + [outline.boundary])
    court_b = unary_union([P.geometry[n].boundary for n in courtyards])
    other_b = unary_union([P.geometry[n].boundary for n in others])
    hall_zone = P.geometry[plan.hall].boundary.buffer(0.02)
    glazed_zone = unary_union([plan.line(e).buffer(0.02) for e in plan.glazed_px])
    open_segs = [plan.line(e) for e in plan.open_px]
    open_zone = unary_union([e.buffer(0.02) for e in open_segs])
    near_court, on_court = court_b.buffer(0.25), court_b.buffer(0.02)
    near_other = other_b.buffer(0.25)

    glass_segs, hall_segs, wall_segs = [], [], []
    for s in segments(linework):
        if covered(s, open_zone):
            continue
        if covered(s, glazed_zone):
            glass_segs.append(s)
        elif covered(s, near_court) and covered(s, near_other):
            # an edge shared by a courtyard and a room: one glass pane on the courtyard edge
            if covered(s, on_court):
                glass_segs.append(s)
        elif covered(s, hall_zone):
            hall_segs.append(s)
        else:
            wall_segs.append(s)
    wall_segs += [plan.line(e) for e in plan.stubs_px]

    W = Walls()
    W.glass_lines = as_lines(glass_segs)
    W.wall_lines = as_lines(hall_segs + wall_segs)

    clip = outline.buffer(C.WALL_T / 2, join_style="mitre")
    if plan.stubs_px:
        clip = clip.union(thick(MultiLineString([plan.line(e) for e in plan.stubs_px]), C.WALL_T))

    def solidify(segs):
        g = thick(as_lines(segs), C.WALL_T)
        g = g.buffer(0.04, join_style="mitre").buffer(-0.04, join_style="mitre")   # close slivers
        return g.intersection(clip)

    hall_w = solidify(hall_segs)
    norm_w = solidify(wall_segs).difference(hall_w)

    # 2) door gap boxes, aligned with the nearest wall edge
    all_segs = segments(unary_union([W.wall_lines, W.glass_lines])) + open_segs
    openings = [(name, ptype, plan.to_m(*pxy), target, door_width(plan, name, ptype, target))
                for name, (ptype, pxy, target) in plan.doors.items()]
    openings += [(k["name"], "Link", k["pos"], k["connects_to"], k["width"]) for k in links]
    gaps = []
    for name, ptype, pos, target, w in openings:
        p = Point(pos)
        seg = min(all_segs, key=p.distance)
        (x0, y0), (x1, y1) = seg.coords
        L = math.hypot(x1 - x0, y1 - y0)
        d = ((x1 - x0) / L, (y1 - y0) / L)
        g = oriented_box((p.x, p.y), d, w)
        if any(seg is e for e in open_segs):
            W.open_doors.add(name)
        gaps.append(g)
        W.gap_boxes[name] = g
        W.doors.append({"name": name, "type": ptype, "connects_to": target,
                        "pos": [p.x, p.y], "dir": list(d), "width": w})
    gap_u = unary_union(gaps)

    # 3) windows: on the outer walls of rooms (long walls only, so boards on short walls stay free)
    W.windows = windows_for(P, outline, gap_u) if plan.windows_px is None else drawn_windows(plan)
    win_u = unary_union([w["box"] for w in W.windows]) if W.windows else Polygon()

    # 4) footprints after gaps and windows, plus lintels over every door and sill + header at windows
    for geom, h in ((hall_w, C.HALL_WALL_HEIGHT), (norm_w, C.WALL_HEIGHT)):
        for g in polys(geom.difference(gap_u).difference(win_u)):
            W.pieces.append({"geom": g, "base": 0.0, "height": h, "material": "wall"})
        for g in polys(geom.intersection(gap_u)):
            W.pieces.append({"geom": g, "base": C.DOOR_HEIGHT, "height": h, "material": "lintel"})
        for g in polys(geom.difference(gap_u).intersection(win_u)):
            W.pieces.append({"geom": g, "base": 0.0, "height": C.WINDOW_SILL, "material": "sill"})
            W.pieces.append({"geom": g, "base": C.WINDOW_TOP, "height": h, "material": "lintel"})
    for w in W.windows:
        a = np.array(w["center"]) - np.array(w["dir"]) * w["width"] / 2
        b = np.array(w["center"]) + np.array(w["dir"]) * w["width"] / 2
        pane = LineString([a, b]).buffer(C.GLASS_T / 2, cap_style="flat")
        W.glass.append({"geom": pane, "base": C.WINDOW_SILL, "height": C.WINDOW_TOP, "kind": "window"})
    W.solid = unary_union([hall_w, norm_w]).difference(gap_u)      # windows keep a sill: still solid in 2D

    # 5) glazing
    add_glazing(W, W.glass_lines, unary_union([hall_w, norm_w]), gap_u)

    # 6) outside stairs: low railing on the part outside the building
    rail_lines = unary_union([P.geometry[n].boundary.difference(outline.buffer(0.02) if plan.key != "A" else outline)
                              for n in plan.outside])
    for g in polys(thick(rail_lines, C.RAILING_T, cap="flat").difference(clip)):
        W.pieces.append({"geom": g, "base": 0.0, "height": C.RAILING_HEIGHT, "material": "railing"})
    return W


def drawn_windows(plan):
    """Windows digitized from the plaque: (space, end, end) in px."""
    out = []
    for space, a, b in plan.windows_px:
        line = plan.line((a, b))
        (x0, y0), (x1, y1) = line.coords
        d = ((x1 - x0) / line.length, (y1 - y0) / line.length)
        ctr = ((x0 + x1) / 2, (y0 + y1) / 2)
        out.append({"space": space, "box": oriented_box(ctr, d, line.length), "center": list(ctr), "dir": list(d),
                    "width": line.length})
    return out


def windows_for(P, outline, gap_u):
    """Window openings on outer walls: room edges that lie on the building outline."""
    on_outline = outline.exterior.buffer(0.05)
    out, taken = [], []
    for name, poly in P.geometry.items():
        kind = kind_of(name)
        if kind not in C.WINDOW_KINDS:
            continue
        r = poly.minimum_rotated_rectangle
        c = np.array(r.exterior.coords[:4])
        e0, e1 = c[1] - c[0], c[2] - c[1]
        long_axis = e0 if np.linalg.norm(e0) >= np.linalg.norm(e1) else e1
        long_axis = long_axis / np.linalg.norm(long_axis)
        minx = poly.bounds[0]
        cs = list(poly.exterior.coords)
        for a, b in zip(cs[:-1], cs[1:]):
            seg = LineString([a, b])
            if seg.length < C.WINDOW_W + 2 * C.WINDOW_MARGIN or not covered(seg, on_outline):
                continue
            d = (np.array(b) - np.array(a)) / seg.length
            if kind in ("classroom", "meeting") and abs(np.dot(d, long_axis)) < 0.95:
                continue                                   # short walls carry the board / screen
            if kind == "lecture_hall" and abs(a[0] - minx) < 1e-6 and abs(b[0] - minx) < 1e-6:
                continue                                   # board wall of the lecture hall
            usable = seg.length - 2 * C.WINDOW_MARGIN
            n = int((usable - C.WINDOW_W) // C.WINDOW_PITCH) + 1
            span = (n - 1) * C.WINDOW_PITCH
            for i in range(n):
                s = seg.length / 2 - span / 2 + i * C.WINDOW_PITCH
                ctr = np.array(a) + d * s
                g = box(-C.WINDOW_W / 2, -C.DOOR_CUT_DEPTH / 2, C.WINDOW_W / 2, C.DOOR_CUT_DEPTH / 2)
                g = affinity.rotate(g, math.atan2(d[1], d[0]), origin=(0, 0), use_radians=True)
                g = affinity.translate(g, *ctr)
                if g.intersects(gap_u.buffer(0.4)) or any(g.intersects(t) for t in taken):
                    continue
                taken.append(g)
                out.append({"space": name, "box": g, "center": [float(ctr[0]), float(ctr[1])],
                            "dir": [float(d[0]), float(d[1])], "width": C.WINDOW_W})
    return out


def check_gaps(W, tol=0.6):
    """Openings in the wall linework. Returns (gaps near each door, stray gaps)."""
    lines = unary_union([W.wall_lines, W.glass_lines])
    blocked = unary_union([W.solid] + [g["geom"] for g in W.glass])
    open_ = lines.difference(blocked.buffer(1e-6))
    parts = [g for g in getattr(open_, "geoms", [open_]) if g.length > 0.05]
    groups = []
    for part in parts:                       # cluster pieces of one opening
        for grp in groups:
            if any(part.distance(o) < C.WALL_T + 0.15 for o in grp):   # parallel walls of one opening
                grp.append(part)
                break
        else:
            groups.append([part])
    per_door = {d["name"]: 0 for d in W.doors}
    stray = []
    for grp in groups:
        u = unary_union(grp)
        near = [d["name"] for d in W.doors if Point(d["pos"]).distance(u) < tol]
        if near:
            for n in near:
                per_door[n] += 1
        else:
            stray.append(u)
    return per_door, stray, len(groups)
