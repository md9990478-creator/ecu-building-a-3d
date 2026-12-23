"""Top view of the whole campus from web/public/campus.json.

Run:  python pipeline/tools/campus_map.py [out.png] [--detail]
Default: docs/campus/campus_map.png (polygons, network, labels).
--detail adds wall footprints, glazing and furniture, to check a layout by eye.
"""
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                 # noqa: E402
from matplotlib.collections import LineCollection, PatchCollection   # noqa: E402
from matplotlib.lines import Line2D                             # noqa: E402
from matplotlib.patches import PathPatch, Polygon as Patch      # noqa: E402
from matplotlib.path import Path as MPath                       # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FILL = {"Room": "#b7d3f6", "Hall": "#f7c4a8", "Facility": "#f3c6da", "Service": "#efede7", "Stair": "#f2b0ae",
        "courtyard": "#bfe3bf", "link": "#ffe3a3"}
NODE = {"Door": "#eb6834", "Stair Entry": "#e34948", "Exit": "#0ca30c", "Link": "#8a5a00"}


def ring_path(g):
    verts, codes = [], []
    for ring in [g["outer"], *g.get("holes", [])]:
        verts += [*ring, ring[0]]
        codes += [MPath.MOVETO, *[MPath.LINETO] * (len(ring) - 1), MPath.CLOSEPOLY]
    return MPath(verts, codes)


def short(name):
    for a, b in (("Room ", ""), ("Lecture Hall ", ""), ("Electrical Control", "Elec."), ("Elevator", "Lift"),
                 ("Stairwell", "Stair"), ("External Stair", "Ext. stair"), ("Corridor", "Corr."), ("Office (Dr. Rasha)", "Dr. Rasha"), ("Office (Dr. Essam)", "Dr. Essam"),
                 ("South Exit Passage", "S. Passage"), ("North Passage", "N. Passage")):
        name = name.replace(a, b)
    return name


def draw(scene, out, detail=False, region=None, dpi=170):
    minx, miny, maxx, maxy = region or scene["meta"]["bounds"]
    fig, ax = plt.subplots(figsize=((maxx - minx + 4) / 5.2, (maxy - miny + 8) / 5.2))
    for p in scene["surroundings"]["plaza"]:
        ax.add_patch(PathPatch(ring_path(p), fc="#f6f3ec" if p["kind"] == "paving" else "#ece5d6", ec="none"))
    for s in scene["spaces"]:
        fc = FILL["courtyard"] if s["kind"] == "courtyard" else FILL["link"] if s["building"] == "link" else FILL[s["category"]]
        ax.add_patch(PathPatch(ring_path(s), fc=fc, ec="#55534e", lw=0.7))
    if detail:
        for w in scene["walls"]:
            if w["base"] < 1:
                ax.add_patch(PathPatch(ring_path(w), fc="#333" if w["material"] != "railing" else "#a33", ec="none"))
        for w in scene["glass"]:
            if w["base"] < 1:
                ax.add_patch(PathPatch(ring_path(w), fc="#19a7e0", ec="none"))
        quads = []
        for it in scene["furniture"]:
            t = scene["furnitureTypes"][it["type"]]
            w, d = (it.get("size") or [t["w"], t["d"]])[:2]
            c, s = math.cos(it["rot"]), math.sin(it["rot"])
            quads.append(Patch([(it["pos"][0] + x * c - y * s, it["pos"][1] + x * s + y * c)
                                for x, y in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (0, d / 2 + 0.1), (-w / 2, d / 2))]))
        ax.add_collection(PatchCollection(quads, fc="#9a7bd055", ec="#5b3fa0", lw=0.4))
        for c in scene["surroundings"]["columns"]:
            ax.add_patch(plt.Circle(c["pos"], c["radius"], fc="none", ec="#777", lw=0.8))
    nodes = {n["id"]: n for n in scene["network"]["nodes"]}
    col = lambda e: "#b36b00" if e["line"].endswith("Link") else "#8a8984" if e["line"].startswith("Access") else "#1c5cab"
    ax.add_collection(LineCollection([[nodes[e["a"]]["pos"], nodes[e["b"]]["pos"]] for e in scene["network"]["edges"]],
                                     colors=[col(e) for e in scene["network"]["edges"]], linewidths=1.3, zorder=5))
    for kind, c in NODE.items():
        pts = [n["pos"] for n in nodes.values() if n["type"] == kind]
        ax.scatter(*zip(*pts), s=16 if kind == "Door" else 38, c=c, zorder=6, linewidths=0.5, edgecolors="white")
    lifts = [nodes[i]["pos"] for i in scene["elevators"]]
    ax.scatter(*zip(*lifts), s=60, marker="s", facecolors="none", edgecolors="#6250d6", linewidths=1.6, zorder=7)
    for s in scene["spaces"]:
        w = max(p[0] for p in s["outer"]) - min(p[0] for p in s["outer"])
        h = max(p[1] for p in s["outer"]) - min(p[1] for p in s["outer"])
        ax.text(*s["label"], short(s["name"]), ha="center", va="center", fontsize=6.4 if s["category"] in ("Room", "Hall") else 5.2,
                rotation=90 if h > 1.6 * w and w < 5 else 0, color="#222", zorder=8, clip_on=True,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.6))
    ax.set_xlim(minx - 2, maxx + 2); ax.set_ylim(miny - 2, maxy + 2)
    ax.set_aspect("equal")
    ax.set_xlabel("X (m), Building A's grid"); ax.set_ylabel("Y (m), north up")
    ax.grid(color="#ddd", lw=0.4, zorder=0); ax.set_axisbelow(True)
    ax.set_title("ECU Buildings A and B, 1st floor: spaces and walking network\n"
                 "links, scale and the position of B are estimated", fontsize=11)
    handles = [Line2D([], [], marker="o", ls="", color=c, label=k) for k, c in NODE.items()]
    handles += [Line2D([], [], marker="s", ls="", mfc="none", mec="#6250d6", label="Elevator (step-free)"),
                Line2D([], [], color="#1c5cab", label="Corridor centreline"),
                Line2D([], [], color="#b36b00", label="Link between the buildings")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=7, fontsize=7.5, frameon=False)
    fig.savefig(out, dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--detail"]
    campus = json.loads((ROOT / "web" / "public" / "campus.json").read_text(encoding="utf-8"))
    out = Path(args[0]) if args else ROOT / "docs" / "campus" / "campus_map.png"
    region = tuple(map(float, args[1:5])) if len(args) >= 5 else None
    draw(campus, out, "--detail" in sys.argv, region)
