# ECU Building A · 1st Floor: a walkable 3D indoor map

**▶ Live: [md9990478-creator.github.io/ecu-building-a-3d](https://md9990478-creator.github.io/ecu-building-a-3d/)** (works on a phone, too)

<img src="docs/qr.png" alt="QR code to the live site" width="140" align="right" />

**The building is generated from indoor vector data, not modelled by hand.**
Start from a photo of a wall plaque. Rectify it, digitize it into GIS layers and check their topology. A pipeline then turns
those layers into a 3D building you can walk through in the browser. You can find any room there, and you can see the
shortest route to the nearest exit.

![Demo: the intro (plaque → GIS layers → walls → furniture), route to the nearest exit, a blocked stairwell with an evacuation simulation, walking through Lecture Hall A1](docs/demo.gif)

The app opens on a start screen. **▶ Start** goes full screen and plays a 16-second, letterboxed **cinematic intro**
that replays the pipeline: the plaque photo, then the GIS layers drawn on it, then the walls rising out of the
polygons in a wave, then every piece of furniture dropping into place, and finally the reveal. The build effect runs in
the vertex shaders, so it costs nothing extra. **▶ how it's built** under the title opens a 30-second film made in Blender from the same data, with a button to replay the intro.

## The pipeline

```mermaid
flowchart LR
    A[Photo of the<br/>wall plaque] --> B[Perspective-corrected<br/>image 1200×810 px]
    B --> C[Digitized vectors<br/>px → meters]
    C --> D[GeoDataFrames<br/>37 polygons · 39 lines · 69 points]
    D --> E[pipeline/<br/>walls · doors · glazing<br/>furniture · tiers]
    E --> F[scene.json<br/>123 KB]
    F --> G[Walkable 3D building<br/>three.js]
```

| Step | Where |
|---|---|
| Digitized data and px → m conversion, copied from the assignment notebook (§2) | `pipeline/building_data.py` |
| Layer A polygons, Layer B network, Layer C points, the `networkx` graph, §11 walking distances | `pipeline/geometry.py` |
| Walls from the linework, door gaps, lintels, glazing with mullions, external-stair railing | `pipeline/walls.py` |
| Furniture layout for every space, lecture-hall tiers, stair flights (shapely, so it is testable) | `pipeline/furniture.py` |
| Writes `web/public/scene.json` (the contract between Python and the web app) | `pipeline/export_scene.py` |
| Extrudes and renders; walk mode, wayfinding, UI | `web/src/` |

## What you can do

- **Overview.** This is a dollhouse view with soft shadows. Room labels hide when they would overlap. Hover a room to see its name, and click it to open its card. The card shows the area, the number of seats and the nearest way out.
- **Cutaway.** The walls drop to 1 m, so you can see into every room.
- **Floors.** There are two looks: *Realistic*, and *Data colors* (the assignment map's palette). **Source plan** lays the rectified plaque photo under the model at its true scale.
- **Walk as a student.** By default you walk in third person, as a student with a face, hoodie, backpack and a jointed walk cycle, seen over the shoulder. The camera pulls in by itself, so it never ends up behind a wall. Press **V** for first person. Use WASD or the arrow keys, Shift to run, and the mouse to look. You collide with walls and large furniture, and you slide along them. The camera follows the raked tiers of Lecture Hall A1. On a phone, the left thumb moves with a joystick and the right thumb looks.
- **Enter.** This flies the camera into a room through its main door, facing the board. **Esc** flies you back out.
- **Route to nearest exit.** This draws an animated route to the nearest way out (one of 3 exits or 4 stair entries). It shows the distance and the walking time at 1.3 m/s. In walk mode, press **E**; the route starts where you stand and follows you as you walk.
- **Take me to…** Fuzzy search finds rooms by name or number (`a109`, `hall`, `wc`, `lift`). The route starts from you in walk mode, or from the main entrance in overview.
- **Evacuation view.** Every room is coloured by its walk to the nearest way out. It uses the notebook's blue colormap, from 2.8 m to 23.4 m.
- **What if a way out is blocked?** In the evacuation view, click a way out (in the list or on its 3D marker) to block it, for example because of a fire or works. Distances, colours and routes update at once, together with an impact summary. One example: *Stairwell (W) blocked: 4 rooms walk farther; worst Room A104 23.4 → 35.1 m (+11.7 m); average 9.8 → 11.4 m*.
- **Evacuation simulation.** About 200 people start at the room seats and walk to their nearest **open** way out. The simulation reports the total time, the last room to empty and how many people each exit takes. With Stairwell (W) blocked, the External Stair (W) takes 75 of 206 people. The flow is free (about 1.3 m/s) with no congestion model, and the UI says so.
- **Network.** This shows the notebook's navigation graph (71 nodes, 70 edges) inside the 3D building.
- **♿ Step-free routes.** These avoid the stairs and use the building exits at ground level only. With stairs, the average walk to a way out is 9.8 m; step-free, it is **22.1 m**. From Room A113 it rises from 4.8 m to **39.2 m**. Python computes this table and the browser reproduces it. The exits are assumed to be at ground level.
- **A touch of China.** A red seal emblem, a red-and-gold palette, a row of red lanterns down the main corridor, lantern posts in the courtyards, and an ink-wash mural (mountains, a winding wall, a red sun) on the lecture hall's corridor wall. All of it is original artwork drawn in code. No university logo is used.
- **Look.** A dark skirting board, a warm dado and a gold rail on the walls, terrazzo and grained wood floors, and warm sunlight with soft shadows. The textures, wall finish and student are all made in code, so there are no model or image downloads for them.
- **Windows and doors.** Windows are generated on every outer wall of a room: 34 of them, on long walls only, so the boards stay free. Every room door has a leaf standing open into the room.
- **Minimap.** A 2D plan that shows the active route, your position and your view cone. Click it to teleport.

| | |
|---|---|
| ![Overview with labels](docs/screenshots/overview.png) | ![Cutaway](docs/screenshots/cutaway.png) |
| ![Route from Room A104 to the nearest exit](docs/screenshots/route-a104-exit.png) | ![Evacuation view](docs/screenshots/evacuation-view.png) |
| ![Walking in Lecture Hall A1](docs/screenshots/lecture-hall.png) | ![Entering a classroom](docs/screenshots/classroom.png) |
| ![The source plan under the model](docs/screenshots/source-plan.png) | ![Walking on a phone](docs/screenshots/phone.png) |
| ![Stairwell (W) blocked, evacuation simulation running](docs/screenshots/whatif-simulation.png) | ![The navigation graph in 3D](docs/screenshots/network.png) |
| ![Intro: the GIS layers drawn on the plaque](docs/screenshots/intro-layers.png) | ![Windows generated on the outer walls](docs/screenshots/classroom-windows.png) |
| ![Start screen](docs/screenshots/start-screen.png) | ![Intro: the furniture dropping into place](docs/screenshots/intro-furniture-drop.png) |
| ![Walking as a student under the lanterns, past the mural](docs/screenshots/third-person-lanterns.png) | ![The student in Lecture Hall A1](docs/screenshots/third-person-hall.png) |

## The numbers are the notebook's numbers

The export reproduces every figure of the original assignment. The browser computes the wayfinding with its own
Dijkstra, and the tests compare the results with the notebook.

| Check | Value |
|---|---|
| Layer A | 37 polygons (29 units + 8 circulation spaces), all valid, no overlaps |
| Layer B | 39 lines (1 main spine + 7 branch corridors + 31 door access lines) |
| Layer C | 69 points (28 doors + 4 stair entries + 3 exits + 34 junctions) |
| Graph | 71 nodes, 70 edges, 1 connected component, 218.5 m of network |
| Building | 65.5 m × 38.1 m, footprint ≈ 1,875 m² |
| Average walk from a door to the nearest way out | **9.8 m** (step-free, exits only: **22.1 m**) |
| Longest | **Room A104 → SE-W (Stairwell W), 23.4 m** |
| Door gaps in the 3D walls | 35, one at every door / stair entry / exit, no others |
| Windows | 34, on the outer walls of rooms only, never under a board or screen |
| Seats in the furniture layout | 546 (126 in Lecture Hall A1) |

## Run it

On Windows, with Node installed, double-click `start.bat`: it starts the site and opens it in your browser.

Requirements: Python 3.11+ and Node 20+. Every push to `main` rebuilds the site and publishes it to GitHub Pages
(`.github/workflows/pages.yml`).

```bash
# 1. Python export (writes web/public/scene.json and plan.jpg)
python -m venv .venv
.venv/Scripts/pip install "shapely>=2" geopandas networkx numpy pytest pillow   # Windows; use .venv/bin on macOS/Linux
.venv/Scripts/python pipeline/export_scene.py

# 2. Web app
cd web
npm install
npm run dev        # http://127.0.0.1:5199
npm run build      # static site in web/dist (about 1.1 MB)
```

Every tuning value lives in one place. Wall heights, door widths, furniture spacing and tier steps are in
`pipeline/config.py`. Colours, speeds, eye height and the route style are in `web/src/config.js`.

## Tests

```bash
.venv/Scripts/python -m pytest pipeline/tests        # 23 tests: regression numbers, door gaps, walls vs network, furniture
cd web
npx playwright install chromium
node tests/smoke.mjs        # no console errors, draw calls, screenshots
node tests/walk.mjs         # walking into walls (keyboard + 400 fuzzed walks), hall tiers, 400 px phone
node tests/wayfinding.mjs   # browser Dijkstra == notebook §11, routes, search, evacuation view, minimap
node tests/whatif.mjs       # blocked ways out, simulation, step-free == Python, third-person camera, intro, decor
node tests/perf.mjs         # frame rate on this machine's GPU
```

Results at the time of writing:

- **pytest:** 23 passed.
- **Walk tests:** 96,000 fuzzed steps produced 0 wall crossings.
- **Wayfinding:** all 23 evacuation rows match the notebook to 0.1 m.
- **Frame rate:** 85–125 fps on an Intel UHD integrated GPU at 1600×900 with a pixel ratio of 1, and 60–100 fps on a high-DPI screen (the pixel ratio adapts). Draw calls stay at 25–85.
- **Third person:** in 7,200 fuzzed steps, the camera never ended up behind a wall.
- **Lighthouse (desktop):** Accessibility 100, Best Practices 100, SEO 100, Performance ≈ 80.

## Assumptions (stated honestly)

- **Scale.** `METERS_PER_PIXEL = 0.06` is approximate, because the plaque has no scale bar. Lengths scale linearly with it, and areas scale with its square.
- **Orientation.** North is the top of the plaque. The grid is a local planar grid in meters, with its origin at the SW corner of the building's bounding box.
- **Heights.** These are assumed; nothing was measured:

  | Element | Value |
  |---|---|
  | Walls | 3.2 m |
  | Lecture Hall A1 walls | 4.5 m |
  | Door openings | 2.2 m high |
  | Room doors | 1.0 m wide |
  | Lecture hall doors | 1.6 m wide |
  | Exits | 1.8 m wide |
  | Stair entries | 1.2 m wide |
  | Walls | 0.2 m thick |

- **Interiors.** These are generic: a plausible university fit-out, laid out by rules (board on the short wall farthest from the door, desk rows facing it, door clear zones of 1.2 m). The real rooms were not surveyed.
- **Courtyards.** They are open-air, seen through glazing, and not part of the walking network.
- **One floor only.** Stairwells and elevators are end points of the network. The stair flights are visual only.
- **Evacuation simulation.** The flow is free at about 1.3 m/s, with a short reaction time and 35 % seat occupancy. There is no congestion or door-capacity model, so the times are lower bounds.

## Project layout

```
building-a-3d/
├── PROJECT_SPEC.md
├── source/            copy of the assignment (notebook, CSV, map). Never modified.
├── pipeline/          building_data · geometry · walls · furniture · export_scene · config · tests/
├── web/
│   ├── public/        scene.json, plan.jpg
│   ├── src/           main.js, config.js
│   │   ├── build/     floors, walls, tiers, signs, labels, ceiling, plan
│   │   ├── furniture/ catalog.js (procedural furniture, the one place to swap in glTF models)
│   │   ├── controls/  overview, walk, collision, touch, fly
│   │   ├── nav/       graph.js (Dijkstra), route.js (animated route)
│   │   └── ui/        room card, search, minimap, loading
│   └── tests/         Playwright scripts
└── docs/              demo.gif, screenshots
```

## Future work

- **Other floors.** Add the other floors and connect them through stair and elevator nodes, to make a multi-level network.
- **Scale.** Measure one real dimension on site, or georeference the plan, and update the scale.
- **Accessibility.** Add door widths and step-free attributes for wheelchair-accessible routing.
- **Congestion.** Add a congestion model to the evacuation simulation (door and corridor capacity, queuing).
- **Furniture.** Swap a few hero props (lecture chairs, lectern, plants) for CC0 glTF models.

## Credits

*Student project: not an official university website.*


**Mohamed Soliman Dawood**, Data Science, ECU.
This project builds on Assignment 1, *Vector Spatial Indoor Mapping* (Python · GeoPandas · Shapely · NetworkX).
The source plan is the "1st Floor Building A" wall plaque. The 3D is built with [three.js](https://threejs.org).
The seal emblem, the ink-wash mural and the lanterns are original artwork made for this project.
