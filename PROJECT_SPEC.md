# ECU Building A — 1st Floor: Walkable 3D Indoor Map

**Project spec for Claude Code.** Read this whole file before writing any code.

The user is Mohamed Soliman Dawood, a Data Science student at ECU. He finished a 2D indoor vector-mapping assignment in Python (GeoPandas + Shapely). He now wants to turn it into a **walkable 3D model in the browser** to enter in a competition. The assignment zip is attached together with this file.

---

## 0. How to work with the user

- **Language.** Talk to the user in **Egyptian Arabic**. Keep technical terms in English. Code, comments, UI text and the README are in **English**.
- **Phases.** Work one phase at a time (section 7). At the end of each phase:
  - run its checks;
  - take screenshots;
  - show the user what changed in a few lines;
  - wait for his OK before the next phase.
- **The original assignment is read-only.** Never modify the original zip, notebook, CSV or PNG. Copy what you need into the new project.
- **Ask before** any `git push`, any deployment, or anything that publishes the project.
- **Tuning values live in one config file** (`config.js` / `config.py`). This covers wall height, door width, colors, speeds and similar numbers, so the user can change them in one place.
- **If a decision in this spec turns out to be wrong** once you see it rendered, propose the change to the user rather than silently deviating.

---

## 1. The idea in one paragraph

The 3D building is **generated from the assignment's vector data**, not modelled by hand. The story for the judges is a single pipeline:

> photo of a wall plaque → perspective-corrected image → digitized vectors → GeoDataFrames → `scene.json` → walkable 3D building

Inside the 3D building you can:
- orbit around it (overview / dollhouse view);
- walk through it in first person with mouse + keyboard;
- enter any room, which is furnished like a university;
- search for a room and get an **animated route** to it, or to the **nearest exit**, computed on the same navigation graph as the notebook.

The wayfinding/evacuation part is what separates this from a pretty 3D scene. Treat it as a core feature.

---

## 2. Inputs (the attached zip)

`692300119_Mohamed_Dawood_Assignment1.zip` contains:

| File | What it is |
|---|---|
| `692300119_Mohamed_Dawood_Assignment1.ipynb` | Colab notebook with all data and logic. The source of truth. |
| `ECU_BuildingA_Floor1_Points.csv` | 69 points: `name, type, connects_to, x_coord, y_coord` (meters) |
| `ECU_BuildingA_Floor1_Map.png` | Final 2D map, 300 dpi. A good visual reference for the layout. |

### Where things are in the notebook (by section heading)

| Section | Content |
|---|---|
| **§2 Grid definition and digitized data** | Code cell with every constant, all in pixels of a 1200 × 810 rectified image: `METERS_PER_PIXEL`, `ORIGIN_PX`, `px_to_m()`, `BUILDING_OUTLINE`, `UNITS` (29 spaces), `CIRCULATION_ZONES` (8 corridors/lobbies), `DOORS` (35 doors / stair entries / exits), the centerline constants, and the tolerances. |
| **§3 Layer A — Polygons** | Builds the 29 unit polygons. Derives the circulation as `outline − union(units)`, applies a morphological opening, and cuts it into the 8 named zones. |
| **§4 Layer C — Points** | Builds the doors / stair entries / exits. |
| **§5 Layer B — LineStrings** | Builds the corridor centerlines, door access lines and automatic junctions. Contains the topology checks and the `networkx` graph `G`. |
| **§11 Bonus** | Multi-source Dijkstra from every door to the nearest exit or stair entry. |
| **§8** | Cell `PLAN_JPEG_B64`: the rectified photo of the plaque, base64 JPEG. Useful as a ground texture or for a "source plan" toggle. |

**Reuse the notebook code.** Copy it into Python modules (`building_data.py` for the constants, `geometry.py` for the polygon/network logic). Do not re-digitize anything. Do not import the `.ipynb` at runtime.

### Numbers your Python export must reproduce

Use these as a regression test.

**Layers**
- Layer A: **37 polygons** = 29 units + 8 circulation spaces. All valid, with no overlaps.
- Layer B: **39 lines** = 1 Main Spine + 7 Branch Corridors + 31 Door Access lines.
- Layer C: **69 points** = 28 Door + 4 Stair Entry + 3 Exit + 34 Junction.

**Graph**
- 71 nodes, 70 edges, 1 connected component.

**Building**
- Outline ≈ 65.5 m (E–W) × 38.1 m (N–S).
- Footprint ≈ 1,875 m².
- Grid extent X 0 … 70.74 m, Y 0 … 38.10 m.

**Walking distances**
- Total network length ≈ 218.5 m.
- Average walk from a door to the nearest way out ≈ **9.8 m**.
- Longest: **Room A104 → SE-W ≈ 23.4 m**.

---

## 3. Coordinate system & assumptions

### Data grid (unchanged from the assignment)
- Local planar grid in meters, with origin (0, 0) at the SW corner of the building's bounding box.
- +X is east and +Y is north. The top of the plaque is taken as north.
- `px_to_m(x, y) = ((x − 8) · 0.06, (665 − y) · 0.06)`

### Three.js mapping
- `three.x = X − cx`, `three.z = −(Y − cy)`, `three.y = height`.
- `(cx, cy)` is the centre of the outline bounds.
- 1 unit = 1 meter.

### Assumptions
State these in the README and in an "About this model" panel in the UI.

**Scale**
- `METERS_PER_PIXEL = 0.06` is approximate (the plaque has no scale bar).
- Lengths scale linearly with it, areas with its square.

**Heights (assumed, nothing measured)**

| Element | Height |
|---|---|
| Wall height | 3.2 m |
| Lecture Hall A1 walls | 4.5 m |
| Door opening | 2.2 m high |
| Door width: single room door | 1.0 m |
| Door width: Lecture Hall doors | 1.6 m (double) |
| Door width: building exits | 1.8 m |
| Wall thickness | 0.15–0.2 m |
| Floor slab | 0 m (this is floor 1; other floors are out of scope) |

**Other**
- **Interiors are generic.** No real room layouts were surveyed; furniture is a plausible university fit-out. The user is fine with this.
- **Courtyards (West, East) are open-air.** They have no roof, are not part of the walking network, and are seen through glazing.

---

## 4. Tech stack

**Export**
- Python 3.11+ with `shapely>=2`, `geopandas`, `networkx`, `numpy`.

**Front end**
- **Vite + vanilla JS (or TS) + three.js**, pinned to an exact version (no `latest`).
- Use the three.js addons:
  - `OrbitControls` and `PointerLockControls`;
  - `CSS2DRenderer` for labels;
  - `BufferGeometryUtils.mergeGeometries`;
  - `GLTFLoader`, only if external models are used.
- No heavy frameworks; this is a single-page 3D app.

**Optional 3D assets**
- Furniture is generated procedurally from boxes and cylinders by default. That keeps the whole thing light and fully "from data".
- The user may later swap in CC0 glTF models (Kenney, Poly Pizza) or AI-generated props (Meshy / Tripo) for a few hero objects: lecture chairs, lectern, whiteboard, plants.
- Keep a single `furniture/` module so the swap touches one place.

**Testing**
- `pytest` for the export.
- Playwright (Chromium) for screenshots and a basic FPS / no-console-error check.

### Suggested layout

```
building-a-3d/
├── PROJECT_SPEC.md            ← this file
├── README.md
├── source/                    ← copy of the assignment files (read-only)
├── pipeline/
│   ├── building_data.py       ← constants copied from notebook §2
│   ├── geometry.py            ← polygons, circulation, network (from §3–§5)
│   ├── walls.py               ← wall footprints with door gaps
│   ├── furniture.py           ← furniture layout per space
│   ├── export_scene.py        ← writes web/public/scene.json
│   └── tests/test_export.py
└── web/
    ├── index.html
    ├── public/scene.json
    └── src/
        ├── main.js            ← renderer, scene, loop
        ├── config.js
        ├── build/             ← floors.js, walls.js, furniture.js, labels.js
        ├── controls/          ← overview.js, walk.js, collision.js, touch.js
        ├── nav/               ← graph.js (Dijkstra), route.js (animated path)
        └── ui/                ← search, room card, HUD, minimap, help
```

---

## 5. `scene.json` — the contract between Python and the web app

The Python pipeline does all the geometry: polygons, walls, gaps and furniture placement. The web app only extrudes and renders. Keep coordinates in data meters (X, Y). The web app applies the Three.js mapping.

```jsonc
{
  "meta": { "metersPerPixel": 0.06, "wallHeight": 3.2, "bounds": [0, 0, 70.74, 38.1], "source": "..." },
  "spaces": [   // all 37 polygons
    { "id": "room-a104", "name": "Room A104", "category": "Room|Hall|Facility|Service|Stair",
      "kind": "classroom|lecture_hall|meeting|wc|stair|elevator|electrical|data|courtyard|corridor|lobby|external_stair",
      "area_m2": 65.3, "outer": [[x, y], ...], "holes": [], "centroid": [x, y], "label": [x, y] }
  ],
  "walls":  [ { "outer": [[x, y], ...], "holes": [], "height": 3.2, "material": "wall" } ],   // footprints, already gapped
  "glass":  [ { "outer": [[x, y], ...], "height": 3.2 } ],                                    // glazed walls
  "doors":  [ { "name": "D-A104", "type": "Door|Stair Entry|Exit", "connects_to": "Room A104",
                "pos": [x, y], "dir": [dx, dy], "width": 1.0 } ],                             // dir = wall direction at the door
  "network": { "nodes": [ { "id": "J05", "pos": [x, y], "type": "Junction|Door|..." } ],
               "edges": [ { "a": "J05", "b": "D-A106", "length": 1.98, "line": "Access D-A106" } ] },
  "waysOut": ["EXIT-S1", "EXIT-S2", "EXIT-NE", "SE-W", "SE-E", "SE-SE", "SE-EXT"],
  "furniture": [ { "type": "desk_chair|hall_seat|whiteboard|...", "pos": [x, y], "rot": 0.0, "z": 0.0, "space": "Room A104" } ],
  "tiers": [ { "space": "Lecture Hall A1", "outer": [[x, y], ...], "z": 0.45 } ],
  "checks": { "evac": [ { "space": "Room A104", "door": "D-A104", "way_out": "SE-W", "walk_m": 23.4 } ] }
}
```

`checks.evac` is the notebook's §11 table. The web app's Dijkstra must give the same numbers (to 0.1 m).

---

## 6. Feature spec

### 6.1 Walls (Python, `walls.py`)

**Why the walls need to be built.**
- In the data, rooms touch the corridors with **zero gap**, because the corridors were derived as outline minus units.
- So walls are not in the data. Build them.

**How to build them.**
1. Build the wall linework:
   - the boundary of every **unit** polygon (not the corridors);
   - plus the building outline;
   - plus the External Stair (W) boundary, as a low railing (1.0 m).
2. `buffer(WALL_T / 2)` the linework, `unary_union` it, then **subtract door gap boxes**. Each box:
   - is centered on the door point;
   - is aligned with the nearest wall edge;
   - is `width` long and a bit thicker than the wall.
3. Clip to the outline where needed. Export the footprints as polygons. The web app extrudes them.
4. **Lintels.** Over every interior door, add a lintel from 2.2 m up to the wall height, so openings look like doors and not full-height gaps.

**Glazing.** Export these edges to `glass` instead of `walls`, with thin mullions every ~1.5 m:
- the edges shared with the two **courtyards**;
- the **glazed end of the Central Corridor**: the outline edge from px (660, 262) to (760, 262), i.e. Y ≈ 24.18 m, X ≈ 39.1 → 45.1 m.

**Exits.**
- EXIT-S1 (23.88, 0.42), EXIT-S2 (41.76, 0.42) and EXIT-NE (70.74, 33.0) are gaps in the outline.
- Add a door frame and an exit sign above each.

**Checks.**
- Every one of the 35 door / stair-entry / exit points has a gap.
- No gap exists anywhere else.
- No wall crosses a corridor centerline except at a door.

### 6.2 Floors
- Every space polygon gets an extruded floor slab (0.05 m), colored by category. Use the same palette as the assignment map:

  | Category | Color |
  |---|---|
  | Room | `#b7d3f6` |
  | Hall | `#f7c4a8` |
  | Facility | `#f3c6da` |
  | Service | `#e4e2dc` |
  | Stair | `#f2b0ae` |
  | Courtyard | `#bfe3bf` |

- **Two looks for the floors:**
  - **"Data colors"**: the palette above. Matches the 2D map and makes the data story obvious.
  - **"Realistic"**: light wood or vinyl in rooms, polished stone in corridors, tiles in the WCs, grass and paving in the courtyards. Default to Realistic; add a toggle.
- **Optional:** a toggle that shows the rectified plaque photo (`PLAN_JPEG_B64`) under the building at the correct scale. It reprises the notebook's §8 "digitizing check".

### 6.3 Interiors (Python layout in `furniture.py`, web app renders)

The layout is computed in Python with shapely, so it is testable. For every furniture item, its footprint must lie inside `space.buffer(−0.3)` and must not block a door. Each door needs a 1.2 m clear zone.

| Space kind | Spaces | Fit-out |
|---|---|---|
| **lecture_hall** | Lecture Hall A1 (204 m², octagon) | Raked tiers, curved seat rows, board, screen, lectern. Details below. |
| **classroom** | A101–A113 | Whiteboard on the short wall **farthest from the door(s)**. Teacher desk + chair in front of it. Rows of student desk+chair pairs facing it: 0.6 × 0.5 m desks, 0.9 m row pitch, a 1.0 m centre or side aisle, 1.5 m clear in front of the board. Use the polygon's minimum rotated rectangle to find the room's axis. Clip seats to the real polygon (several rooms have cut corners). |
| **meeting** | Meeting Room (N), (S) | One long table centered on the long axis, chairs on both sides plus the ends, a wall screen on one short wall. |
| **wc** | the 3 W.C | Row of toilet stalls (partitions + doors) along the longest wall, a sink counter with a mirror on the opposite side. |
| **stair** | Stairwell (W), (E), (SE) | A landing at floor level by the stair entry. Two flights (up and down) with handrails, rendered visually only; the player cannot climb. |
| **external_stair** | External Stair (W) | Outdoor stair steps going down, with a railing. |
| **elevator** | Elevator (W), (E) | Brushed-metal sliding doors on the corridor side, a call-button panel, and a floor indicator showing "1". |
| **electrical** | Electrical Control | Grey electrical cabinets along the walls, plus a "Danger" sign on the door. |
| **data** | Data Room 1 | 2–3 server racks with small blinking LEDs (emissive, cheap animation). |
| **courtyard** | Courtyard (West), (East) | Open air. Grass patch, paving, 1–2 low-poly trees, benches, planters. |
| **corridor / lobby** | the 8 circulation spaces | Mostly empty, so walking stays clear. Add room number signs beside each door on the corridor side (e.g. "A104"), wayfinding signs at junctions, a few benches and plants in the North-East Lobby and East Lobby, a fire extinguisher near each stairwell, and "EXIT" signs (green, emissive) above exits and stair entries. |

#### Lecture Hall A1 in detail

This is the hero space.

**Board end**
- Board and projector screen go on the **west wall**: the vertical edge at X ≈ 5.28 m, Y ≈ 22.8 → 30.0 m.
- This side has no doors: the hall's doors are on the NE, SE and SW diagonal walls.
- Add a lectern and a teacher desk on a small stage, 0.2 m high, in front of the board.

**Seating**
- Concentric **curved rows** centered on the board's midpoint, from about r = 3.5 m to the back of the hall, with a 1.0 m row pitch.
- Seats every 0.6 m along each arc.
- Keep only seats inside `polygon.buffer(−0.5)`.
- Leave 2 radial aisles (≈ 1.0 m wide) plus side aisles.

**Tiers**
- Every row (or every 2 rows) sits on a tier 0.15 m higher than the one in front, up to about 1.2 m at the back.
- Export the tiers as polygons with a `z` value (`scene.tiers`). The web app extrudes them and the walk mode uses them for floor height.

**Doors and landings**
- D-A1-SW (7.26, 20.82) is near the front, at floor level.
- D-A1-NE (18.78, 32.10) and D-A1-SE (18.72, 20.88) are at the back. Give each a small level landing at 0, with steps up to the back cross-aisle.

**Ceiling**
- The hall is the one space that gets a ceiling with light panels when you are inside it in walk mode.

### 6.4 Controls

**Overview mode (default)**
- `OrbitControls` on a dollhouse view with no roof and soft shadows.
- Limit the polar angle so the user cannot go under the floor.
- **"Cutaway" toggle:** walls animate down to 1.0 m so you can see into every room from an angle.
- **Hover** over a space: highlight its floor and show its name.
- **Click** a space: open the room card (6.6).
- **Labels:** CSS2D room names. Hide labels that would overlap; show more as you zoom in.

**Walk mode**
- `PointerLockControls`, eye height 1.65 m, WASD/arrows to move, Shift to run, mouse to look.
- Pointer lock needs a click, so show a "Click to walk" overlay and handle a lock failure gracefully.
- **Collision:** 2D circle (r = 0.3 m) against the wall footprints, plus furniture bounding boxes for big items (tables, stalls, racks). Slide along walls; never stop dead.
- **Floor height:** sample `scene.tiers` / stage at the player position and lerp the camera height, so walking up the hall tiers feels smooth.
- **HUD:** the name of the space you are in (point-in-polygon), plus a small help line (`WASD move · Shift run · Esc exit`).
- **Esc:** back to overview, with a smooth camera fly-out.

**Transitions**
- "Enter" on a room card flies the camera to just inside the room's main door, facing into the room (toward the board for classrooms and the hall), then switches to walk mode.
- The flight lasts about 1.2 s with ease-in-out.

**Mobile / touch**
- Overview works with touch through OrbitControls.
- Walk mode on touch: a left virtual joystick to move, drag on the right half to look.
- Test at 400 px wide.

### 6.5 Wayfinding (the differentiator)

**Graph**
- Built in the browser from `scene.network`. Implement Dijkstra (or multi-source Dijkstra for "nearest way out") in `nav/graph.js`.
- It must reproduce `checks.evac` exactly; add an automated test.

**Route to nearest exit**
- Available on every room card and as a button in walk mode.
- Starts from the room's best door.
- Draws an animated path: a glowing tube or arrow chevrons a few cm above the floor, flowing toward the exit.
- Shows the distance ("23.4 m to Stairwell (W)") and an estimated walking time at 1.3 m/s.

**"Take me to …"**
- A search box (fuzzy match on room names and numbers, e.g. "a109", "hall", "wc").
- Gives the route from:
  - the player's current position, snapped to the nearest point on the network, in walk mode;
  - the main entrance (EXIT-S1), in overview.

**Evacuation view (overview)**
- A toggle that colors every room floor by walking distance to the nearest way out.
- Use the same blue colormap idea as the notebook's §11 chart, with a small legend.
- This reprises the notebook analysis in 3D.

**Ways out**
- The 3 exits + 4 stair entries, exactly as in the notebook.

### 6.6 UI (English)

**Title block (top-left)**
- "ECU Building A · 1st Floor", with a subtitle "Generated from indoor vector data".

**Toolbar**
- Overview / Walk
- Cutaway
- Floors: Realistic / Data colors
- Evacuation view
- Labels on/off
- Source plan on/off
- About

**Room card**
- Name, category, area (m²), number of seats (from the furniture layout), nearest way out + walking distance.
- Buttons: **Enter**, **Route to nearest exit**, **Take me here**.

**Minimap (bottom-right)**
- A 2D floor plan drawn from `scene.spaces` on a small canvas.
- Shows a player dot + view cone in walk mode, and the active route.
- Click on the minimap to teleport (walk mode).

**About panel**
- The pipeline (photo → vectors → 3D), the assumptions from section 3, and credits: student name, ECU, the assignment.

**Loading screen**
- Shows real progress while `scene.json` and any models load.

**Style**
- Clean architectural-model look: soft daylight (hemisphere + one directional light with shadows), light-grey or white walls, subtle ambient occlusion if affordable.
- **Not** photorealistic. Clean and consistent beats half-realistic.

---

## 7. Phases (with acceptance checks)

Stop after each phase, show the user screenshots, and wait for OK.

**Phase 1 — Pipeline + shell**
- Copy the notebook logic into `pipeline/`. Reproduce the regression numbers in section 2 with pytest.
- Build walls, gaps and glass. Write `scene.json`.
- Vite app: floors + extruded walls + glass + lighting + overview controls.
- ✅ All regression numbers pass.
- ✅ 35 door gaps, and no stray gaps.
- ✅ Screenshot of the overview from SE and NW.
- ✅ No console errors.

**Phase 2 — Interiors**
- `furniture.py` layouts for every space kind. Instanced rendering in the web app.
- Lecture Hall A1 with tiers, curved rows, board, screen, lectern, stage.
- ✅ Every one of the 29 units has a fit-out.
- ✅ No item outside its space; no door blocked (test it).
- ✅ Screenshot inside A1 from the back row, and inside one classroom.

**Phase 3 — Walk mode**
- Pointer lock, collision, tier heights, HUD, Enter-room fly-in, Esc fly-out, touch joystick.
- ✅ The player cannot pass through any wall, in a scripted Playwright test that walks into walls.
- ✅ Walks up the hall tiers smoothly.
- ✅ Works at 400 px.

**Phase 4 — Wayfinding**
- Browser Dijkstra, route animation, search, "Take me to", evacuation view, minimap.
- ✅ The browser reproduces `checks.evac` (A104 → SE-W = 23.4 m; average 9.8 m).
- ✅ Screenshot of the A104 → exit route.

**Phase 5 — Polish + ship**
- Labels, signs, loading screen, About panel, performance pass.
- README with the pipeline diagram, screenshots and a short GIF or video.
- Deploy to GitHub Pages (or Vercel) **only after the user approves**.
- ✅ 60 fps on a normal laptop.
- ✅ Lighthouse has no major errors.
- ✅ The deployed link works on a phone.

---

## 8. Performance budget

**Draw calls**
- Under 150. To get there:
  - merge all static walls per material;
  - merge floors per material;
  - use an `InstancedMesh` per furniture part.

**Shadows**
- One shadow-casting directional light.
- Shadow map ≤ 2048, with its camera fitted tightly to the building bounds.

**Download size**
- Under 5 MB excluding optional glTF models.
- `scene.json` should be well under 1 MB; round coordinates to 2–3 decimals.

**Frame rate**
- 60 fps on a mid-range laptop iGPU; 30+ fps on a recent phone.

**Pixel ratio**
- Use `renderer.setPixelRatio(Math.min(devicePixelRatio, 2))`.

---

## 9. Out of scope (for now)

- Other floors, and a multi-level network between floors (mention it as future work).
- Photorealistic rendering or baked lighting.
- Exact real furniture layouts. These are generic, unless the user later sends photos of specific rooms.
- VR / AR.
- Any backend. It is a static site.

---

## 10. Competition story (for the README and the About panel)

1. **Problem:** indoor spaces like a university building have no usable maps. Finding a room or the nearest exit is guesswork.
2. **Data:** a wall plaque photo, perspective-corrected and digitized into GIS layers:
   - 37 polygons;
   - a 39-line navigation network;
   - 69 points.
   Everything is checked for validity and topology.
3. **3D:** the building is generated automatically from those layers. No hand modelling, so another floor or building means new data, not new 3D work.
4. **Use:** walk through it, find any room, and see the shortest route to the nearest exit. An evacuation-distance view shows which rooms are farthest from safety.
5. **Honesty:** the scale is approximate and the heights and interiors are assumed. The pipeline is ready for a real measurement or a georeferenced plan.
