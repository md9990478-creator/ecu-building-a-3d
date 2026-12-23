"""Shared by campus_film.py, campus_audio.py and campus_edit.py: the timeline and every number
shown in the campus film. Plain Python, no packages. Numbers come from web/public/campus.json only.

The film is cut on a musical grid: 100 beats a minute, one bar = 2.4 s = 72 frames.
"""
import heapq
import json
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FPS, BPM = 30, 100
BEAT = 60 / BPM
BAR = 4 * BEAT
END_T = 30 * BAR                       # 72 s
END = int(round(END_T * FPS))          # 2160 frames

# chapter starts (s), all on bar lines
T = {"plaques": 0.0, "data": 2 * BAR, "dock": 4 * BAR, "build": 5 * BAR, "connect": 9 * BAR, "network": 12 * BAR,
     "route": 13 * BAR, "evac": 15 * BAR, "blocked": 17 * BAR, "walk": 19 * BAR, "rotunda": 21 * BAR, "enter": 23 * BAR,
     "hero": 24 * BAR, "end": 27 * BAR}
T_BUILD_A, T_BUILD_B = T["build"] + 0.3, T["build"] + 3.0
T_LIFT = T["connect"] + 0.1            # the floors rise above the ground
T_ROTUNDA, T_BRIDGES = T["connect"] + 1.5, T["connect"] + 2.4
T_WEST, T_EAST = T["connect"] + 3.6, T["connect"] + 4.8
T_BLOCK = T["blocked"] + 1.2           # the stair closes
CUTS = [T["walk"], T["rotunda"], T["enter"]]

DATA = json.load(open(os.path.join(ROOT, "web", "public", "campus.json"), encoding="utf-8"))
NODES = {n["id"]: n for n in DATA["network"]["nodes"]}
ADJ = {}
for e in DATA["network"]["edges"]:
    ADJ.setdefault(e["a"], []).append((e["b"], e["length"]))
    ADJ.setdefault(e["b"], []).append((e["a"], e["length"]))
DOOR = {d["name"]: d for d in DATA["doors"]}
SPACE = {s["name"]: s for s in DATA["spaces"]}


def dijkstra(sources, closed=()):
    dist = {s: 0.0 for s in sources if s not in closed}
    prev, pq = {}, [(0.0, s) for s in dist]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, w in ADJ[u]:
            if v not in closed and d + w < dist.get(v, 1e18):
                dist[v], prev[v] = d + w, u
                heapq.heappush(pq, (d + w, v))
    return dist, prev


def chain(prev, start):
    ids = [start]
    while ids[-1] in prev:
        ids.append(prev[ids[-1]])
    return ids


# the route from a room in A to a room in B ---------------------------------------------------
ROUTE_FROM, ROUTE_TO = "Room A110", "Room B106"
_a = [d["name"] for d in DATA["doors"] if d["connects_to"] == ROUTE_FROM]
_b = [d["name"] for d in DATA["doors"] if d["connects_to"] == ROUTE_TO]
_dist, _prev = dijkstra(_b)
_start = min(_a, key=lambda n: _dist[n])
ROUTE_IDS = chain(_prev, _start)
ROUTE_M = _dist[_start]
ROUTE = [NODES[n]["pos"] for n in ROUTE_IDS]
assert "L-J02" in ROUTE_IDS, "the route must cross the rotunda"

# evacuation: every room walks to its nearest way out -----------------------------------------
EVAC = DATA["checks"]["evac"]
WAYS = DATA["waysOut"]
D0, P0 = dijkstra(WAYS)
CLOSED = "SE-E-B"
CLOSED_NAME = DOOR[CLOSED]["connects_to"]
D1, P1 = dijkstra([w for w in WAYS if w != CLOSED], (CLOSED,))
AFFECTED = [r for r in EVAC if r["way_out"] == CLOSED]


def doors_of(space):
    return [d["name"] for d in DATA["doors"] if d["connects_to"] == space and d["type"] == "Door" and d["name"] in NODES]


def rerouted(space):
    """best door of the room once the stair is closed -> (metres, door); same result as the website"""
    return min((D1[n], n) for n in doors_of(space))


for r in EVAC:                                            # our Dijkstra agrees with the exported table
    assert abs(D0[r["door"]] - r["walk_m"]) < 0.11, r
EXAMPLE = max(AFFECTED, key=lambda r: rerouted(r["space"])[0] - r["walk_m"] if r["space"].startswith("Room") else -1)
EXAMPLE_M = (EXAMPLE["walk_m"], rerouted(EXAMPLE["space"])[0])

# counts: the same definitions as the website (web/src/site.js, `counts`), links included. E_OWN and
# P_OWN are only what is drawn on the two flat maps, before the links exist --------------------------------------------------------------------------------------
link_nodes = {n for n, v in NODES.items() if v["building"] == "link" or v["type"] == "Link" or n.startswith("L-J")}
E_OWN = [e for e in DATA["network"]["edges"] if e["a"] not in link_nodes and e["b"] not in link_nodes]
P_OWN = [v for n, v in NODES.items() if n not in link_nodes]
N_POLY = len(DATA["spaces"])
N_LINE = len({e["line"] for e in DATA["network"]["edges"]})
N_POINT = sum(n["type"] != "Vertex" for n in DATA["network"]["nodes"])
N_DOOR = len(DATA["doors"])
N_WIN = len(DATA["windows"])


def m(v):
    return f"{v:.1f} m"


# captions: (start, end, chapter label, line)
CAPTIONS = [
    (0.5, T["data"] - 0.15, "TWO WALL PLAQUES", "Building A and Building B, 1st floor"),
    (T["data"] + 0.1, T["dock"] - 0.15, "THE DATA", None),                     # counters, see campus_edit.py
    (T["dock"] + 0.1, T["build"] - 0.1, "ONE CAMPUS", "Both maps in one metre frame  ·  scale estimated"),
    (T["build"] + 0.1, T["connect"] - 0.2, "THE BUILD", f"{N_DOOR} door openings  ·  {N_WIN} windows  ·  walls raised from the map data"),
    (T["connect"] + 0.1, T["network"] - 0.2, "THE CONNECTION", "West link  ·  Rotunda  ·  East link  (estimated)"),
    (T["network"] + 0.1, T["route"] - 0.1, "THE NETWORK", f"{len(NODES)} nodes  ·  {len(DATA['network']['edges'])} edges  ·  one connected graph"),
    (T["route"] + 0.0, T["evac"] - 0.15, "WAYFINDING", f"{ROUTE_FROM}  →  {ROUTE_TO}:  {m(ROUTE_M)}"),
    (T["evac"] + 0.1, T["blocked"] - 0.1, "EVACUATION", f"{len(EVAC)} spaces  →  {len(WAYS)} ways out  ·  mean walk {m(DATA['checks']['evacMean'])}"),
    (T["blocked"] + 0.1, T["walk"] - 0.15, "STAIR BLOCKED", f"{len(AFFECTED)} spaces re-routed  ·  {EXAMPLE['space']}:  {m(EXAMPLE_M[0])}  →  {m(EXAMPLE_M[1])}"),
    (T["walk"] + 0.2, T["rotunda"] - 0.1, "WALK IT", "From Building A ..."),
    (T["rotunda"] + 0.1, T["enter"] - 0.1, "THE ROTUNDA", "... across the bridge ..."),
    (T["enter"] + 0.1, T["hero"] + 1.0, "BUILDING B", "... into Building B"),
    (T["hero"] + 1.9, T["end"] - 0.1, "THE CAMPUS", "Two buildings  ·  one walkable map"),
]

# evacuation agents -----------------------------------------------------------------------------
_rng = random.Random(72)


def seg_len(p, q):
    return math.dist(p, q)


def timed(points, t0, v):
    """[(t, x, y)] along points at speed v"""
    out, t = [(t0, *points[0])], t0
    for p, q in zip(points[:-1], points[1:]):
        d = seg_len(p, q)
        if d < 1e-6:
            continue
        t += d / v
        out.append((t, *q))
    return out


def cut_at(track, t):
    """position at time t and the index of the next waypoint"""
    for i in range(1, len(track)):
        if track[i][0] >= t:
            a, b = track[i - 1], track[i]
            k = (t - a[0]) / max(1e-9, b[0] - a[0])
            return (a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k), i
    return None, len(track)


def starts(space, n):
    """places inside the room: next to its door side of the label point"""
    lx, ly = SPACE[space]["label"]
    return [(lx + _rng.uniform(-1.1, 1.1), ly + _rng.uniform(-1.1, 1.1)) for _ in range(n)]


def agents():
    """-> [(track, colour key)], tracks in data metres"""
    out = []
    t0, v = T["evac"] + 0.3, 7.4
    for r in EVAC:
        path = [NODES[n]["pos"] for n in chain(P0, r["door"])]
        for k, s in enumerate(starts(r["space"], 5 if SPACE[r["space"]]["area_m2"] > 100 else 3 if SPACE[r["space"]]["area_m2"] > 26 else 1)):
            out.append((timed([s] + path, t0 + 0.27 * k + _rng.random() * 0.12, v), "go"))
    # second wave: the rooms of the closed stair start toward it, turn when it closes
    v, t0 = 8.6, T["blocked"] + 0.1
    for r in AFFECTED:
        ids = chain(P0, r["door"])
        for k, s in enumerate(starts(r["space"], 3 if SPACE[r["space"]]["area_m2"] > 26 else 1)):
            tr = timed([s] + [NODES[n]["pos"] for n in ids], t0 + 0.22 * k + _rng.random() * 0.1, v)
            pos, i = cut_at(tr, T_BLOCK)
            if pos is None:                                # would be through already: hold it back
                i, pos = len(tr) - 1, tr[-2][1:]
            i = max(1, i)
            here = [ids[j] for j in (i - 2, i - 1) if 0 <= j < len(ids) and ids[j] in D1]
            nxt = min(here, key=lambda n: seg_len(pos, NODES[n]["pos"]) + D1[n])
            t_turn = T_BLOCK + 0.35
            tail = timed([pos] + [NODES[n]["pos"] for n in chain(P1, nxt)], t_turn, v)
            out.append(([p for p in tr if p[0] < T_BLOCK] + [(T_BLOCK, *pos)] + tail, "turn"))
    return out


def edges_of(ids):
    return list(zip(ids[:-1], ids[1:]))


EVAC_EDGES = sorted({tuple(sorted(e)) for r in EVAC for e in edges_of(chain(P0, r["door"]))})
OLD_EDGES = sorted({tuple(sorted(e)) for r in AFFECTED for e in edges_of(chain(P0, r["door"]))})
NEW_PATHS = [chain(P1, rerouted(r["space"])[1]) for r in AFFECTED]

if __name__ == "__main__":
    print(END, "frames,", END_T, "s")
    print("route", round(ROUTE_M, 1), ROUTE_IDS)
    print("affected", [(r["space"], r["walk_m"], round(rerouted(r["space"])[0], 1), chain(P1, rerouted(r["space"])[1])[-1]) for r in AFFECTED])
    for c in CAPTIONS:
        print(*c)
    print(N_POLY, N_LINE, N_POINT)
    ag = agents()
    print(len(ag), "agents; last arrival", max(a[0][-1][0] for a in ag), "first wave", max(a[0][-1][0] for a in ag if a[1] == "go"), T["blocked"])
