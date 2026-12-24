// ECU Campus, 1st floor — renderer, scene, loop. Default: Buildings A and B with their links
// (campus.json); ?building=a shows Building A alone (scene.json), as in the first release.
import * as THREE from 'three';
import { CONFIG } from './config.js';
import { makeFrame, inPolygon } from './build/geo.js';
import { buildFloors } from './build/floors.js';
import { buildWalls } from './build/walls.js';
import { buildPlans } from './build/plan.js';
import { buildSurroundings } from './build/surroundings.js';
import { describeSite, wantsCampus } from './site.js';
import { buildTiers } from './build/tiers.js';
import { buildSigns } from './build/signs.js';
import { buildMurals, paintMural } from './build/mural.js';
import { buildFurniture } from './furniture/index.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { shapeOf } from './build/geo.js';
import { createOverview } from './controls/overview.js';
import { buildCollider } from './controls/collision.js';
import { createWalk } from './controls/walk.js';
import { createAvatar } from './controls/avatar.js';
import { createTouch, isTouch } from './controls/touch.js';
import { createFly } from './controls/fly.js';
import { buildHallCeilings } from './build/ceiling.js';
import { createRoomCard } from './ui/roomcard.js';
import { createGraph, wayOutLabel, walkTime, round1 } from './nav/graph.js';
import { createRouteView } from './nav/route.js';
import { createSearch } from './ui/search.js';
import { createMinimap } from './ui/minimap.js';
import { createSim } from './nav/sim.js';
import { createLabels } from './build/labels.js';
import { buildVectors } from './build/vectors.js';
import { createIntro } from './ui/intro.js';
import { createBuildFx } from './build/buildfx.js';
import { initUI } from './ui/ui.js';
import { loadJSON } from './ui/loading.js';

const BASE = import.meta.env.BASE_URL;

async function start() {
  const wantCampus = wantsCampus();
  document.body.classList.toggle('campus', wantCampus);
  if (!wantCampus) applyBuildingAText();
  const data = await loadJSON(`${BASE}${wantCampus ? 'campus' : 'scene'}.json`);
  const site = describeSite(data);
  const campus = site.campus;
  const K = CONFIG.campus;
  fillCounts(data, site);
  const frame = makeFrame(data);

  // --- renderer / scene / camera -----------------------------------------
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, campus ? K.pixelRatioMax : CONFIG.pixelRatioMax));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;        // the building is static: re-render shadows only on change
  renderer.shadowMap.needsUpdate = true;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.0;
  document.getElementById('app').appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(CONFIG.colors.background);
  const camera = new THREE.PerspectiveCamera(CONFIG.overview.fov, window.innerWidth / window.innerHeight, campus ? K.near : 0.1, campus ? K.far : 600);

  // --- lights: soft daylight, one shadow-casting sun fitted to the building --
  const L = CONFIG.light;
  scene.add(new THREE.HemisphereLight(L.hemiSky, L.hemiGround, L.hemiIntensity));
  const sun = new THREE.DirectionalLight(L.sunColor, L.sunIntensity);
  const [w, d] = frame.size;
  const radius = Math.hypot(w, d) / 2 + (campus ? 8 : 2);
  sun.position.set(...L.sunDir).normalize().multiplyScalar(radius * 2);
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(campus ? K.shadowMapSize : L.shadowMapSize);
  Object.assign(sun.shadow.camera, { left: -radius, right: radius, top: radius, bottom: -radius, near: 1, far: radius * 4 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.05;
  sun.shadow.radius = 3;                         // soft shadow edges
  scene.add(sun, sun.target);

  // soft image-based light so metal and glass read well
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = CONFIG.light.envIntensity;

  // --- ground (with holes where stair pits go below it) -----------------------
  // On the campus the ground lies one floor lower, with the plaza and the bases of the buildings on it.
  const stage = campus ? buildSurroundings(data, site, frame, renderer) : null;
  let ground;
  if (campus) {
    ground = stage.ground;
    scene.add(stage.group, stage.links);
  } else {
    const groundShape = new THREE.Shape().absarc(0, 0, 220, 0, Math.PI * 2);
    for (const pit of data.pits) groundShape.holes.push(new THREE.Path(shapeOf(pit, frame).getPoints()));
    ground = new THREE.Mesh(
      new THREE.ShapeGeometry(groundShape, 48),
      new THREE.MeshStandardMaterial({ color: CONFIG.colors.ground, roughness: 1 }),
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.13;
    ground.receiveShadow = true;
    scene.add(ground);
  }

  // --- building(s), generated from the data ------------------------------------
  const { floors, walls } = campus ? buildCampusParts(data, site, frame, renderer, stage)
    : { floors: buildFloors(data, frame, renderer), walls: buildWalls(data, frame) };
  const plan = buildPlans(site, frame, BASE);
  const tiers = buildTiers(data, frame, renderer);
  const furniture = buildFurniture(data, frame);
  const signs = buildSigns(data, frame);
  const murals = buildMurals(data, frame);
  signs.add(murals);                            // shown / hidden with the signs (Cutaway, intro)
  const lift = CONFIG.floorThickness;           // furniture stands on the floor slab
  furniture.group.position.y = lift;
  signs.position.y = lift;
  scene.add(floors.group, walls.group, tiers, furniture.group, signs, plan.group);

  // --- overview controls + hover ----------------------------------------------
  // on the campus the camera is placed so that a building, a route or everything fits the free part of the screen
  const cornersOf = ([x0, y0, x1, y1], low = 0) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    .flatMap(([x, y]) => [frame.toThree(x, y, low), frame.toThree(x, y, 3.2)]);
  const campusPoints = cornersOf(data.meta.outlineBounds, campus ? data.surroundings.groundLevel : 0);
  const narrow = () => window.innerWidth <= 560;
  const inset = (panel = false) => (narrow() ? { top: (panel ? 300 : 190) / window.innerHeight, bottom: 110 / window.innerHeight }
    : { top: (panel ? 140 : 60) / window.innerHeight, bottom: 70 / window.innerHeight, left: panel ? 300 / window.innerWidth : 0 });
  const overview = createOverview(camera, renderer.domElement, campus ? { maxDistance: K.maxDistance, home: campusPoints } : {});
  const homeView = () => overview.fit(campusPoints, CONFIG.overview.startDir, { inset: inset(), margin: narrow() ? 0.88 : K.fitMargin });
  if (campus) overview.jumpTo(homeView());
  const raycaster = new THREE.Raycaster();
  const floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -CONFIG.floorThickness);
  const pointer = new THREE.Vector2();
  const hit = new THREE.Vector3();
  function spaceAt(clientX, clientY) {
    pointer.set((clientX / window.innerWidth) * 2 - 1, -(clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    if (!raycaster.ray.intersectPlane(floorPlane, hit)) return null;
    const p = frame.toData(hit);
    return data.spaces.find((s) => inPolygon(p, s)) || null;
  }

  let floorLook = 'realistic';
  let evacOn = false;
  let evacCut = false;             // the evacuation view switched Cutaway on
  const ui = initUI({
    onCutaway: (on) => {
      walls.setCutaway(on);
      renderer.shadowMap.needsUpdate = true;
      furniture.setMountedVisible(!on);
      signs.visible = !on;
    },
    onFloorLook: (look) => { floorLook = look; if (!evacOn) floors.setLook(look); },
    onPlan: (on) => { plan.visible = on; },
  });

  // --- walk mode ------------------------------------------------------------------
  const W = CONFIG.walk;
  // the campus exits lead to steps that are only decoration, so walking stops at the exit doors
  const exitDoors = data.doors.filter((x) => x.type === 'Exit');
  const barriers = campus ? exitDoors.map((x) => [-1, 1].map((s) => [x.pos[0] + s * x.dir[0] * (x.width / 2 + 0.1), x.pos[1] + s * x.dir[1] * (x.width / 2 + 0.1)])) : [];
  const collider = buildCollider(data, W.radius, barriers);
  const ceiling = buildHallCeilings(data, frame);
  scene.add(ceiling.group);
  const touch = createTouch(renderer.domElement, (dx, dy, s) => walk.look(dx, dy, s));
  const walk = createWalk({ camera, dom: renderer.domElement, frame, collider, touch });
  const fly = createFly(camera);
  const avatar = createAvatar();
  scene.add(avatar.root);
  const $ = (id) => document.getElementById(id);
  const hud = $('hud');
  const overlay = $('walk-overlay');
  let mode = 'overview';           // overview | flying | walk
  let lockFailed = false;
  let hudSpace = null;             // name shown at the top of the screen while walking
  let cutawayWasOn = false;

  const setModeButtons = (m) => {
    $('btn-overview').setAttribute('aria-pressed', String(m !== 'walk'));
    $('btn-walk').setAttribute('aria-pressed', String(m === 'walk'));
  };

  // where "Enter" puts you: just inside the room's main door, looking toward its board (or its middle)
  function entryFor(space) {
    const doors = data.doors.filter((d) => d.connects_to === space.name);
    const board = data.furniture.find((f) => f.space === space.name && (f.type === 'whiteboard' || f.type === 'wall_screen'));
    const look = board ? board.pos : space.label;
    if (!doors.length) return { pos: space.label, look: [space.label[0] + 1, space.label[1]] };
    const dist = (d) => Math.hypot(d.pos[0] - look[0], d.pos[1] - look[1]);
    const door = board ? doors.reduce((a, b) => (dist(b) > dist(a) ? b : a)) : doors[0];
    let n = [-door.dir[1], door.dir[0]];
    if (!inPolygon([door.pos[0] + n[0] * 0.5, door.pos[1] + n[1] * 0.5], space)) n = [-n[0], -n[1]];
    const pos = [door.pos[0] + n[0] * W.entryInset, door.pos[1] + n[1] * W.entryInset];
    return { pos, look: board ? look : [pos[0] + n[0] * 3, pos[1] + n[1] * 3] };
  }
  function spawn() {
    const d = data.doors.find((x) => x.name === W.spawn.from);
    let n = [-d.dir[1], d.dir[0]];
    const { inside } = site;
    const inset = campus ? K.spawnInset : W.spawn.inset;     // room for the camera behind the student
    if (!inside([d.pos[0] + n[0] * 0.5, d.pos[1] + n[1] * 0.5])) n = [-n[0], -n[1]];
    const pos = [d.pos[0] + n[0] * inset, d.pos[1] + n[1] * inset];
    return { pos, look: [pos[0] + n[0] * 5, pos[1] + n[1] * 5] };
  }

  async function enterWalk({ pos, look }, { instant = false } = {}) {
    if (mode !== 'overview') return;
    card.hide();
    floors.setHover(null); ui.tooltip(null);
    cutawayWasOn = $('btn-cutaway').getAttribute('aria-pressed') === 'true';
    if (cutawayWasOn) $('btn-cutaway').click();          // full-height walls while walking
    overview.controls.enabled = false;
    mode = 'flying';
    const floorZ = collider.floorAt(pos[0], pos[1]) + CONFIG.floorThickness + W.eyeHeight;
    const eye = frame.toThree(pos[0], pos[1], floorZ);
    const tgt = frame.toThree(look[0], look[1], floorZ - 0.15);
    overview.stop();
    routeView.setOverview(false);
    camera.fov = W.fov; camera.near = 0.1; camera.updateProjectionMatrix();
    if (!instant) await fly.to(eye, tgt, W.flySeconds);
    walk.start(pos, look);
    avatar.reset();
    avatar.root.visible = walk.thirdPerson;
    avatar.setHeading(Math.atan2(-(look[0] - pos[0]), (look[1] - pos[1])));
    mode = 'walk';
    document.body.classList.add('walking');
    if (isTouch()) document.body.classList.add('touch');
    $('btn-cutaway').disabled = true;
    setModeButtons('walk');
    hud.hidden = false;
    if (isTouch()) {
      touch.setEnabled(true);
      $('hud-help').textContent = 'Left: move · Right: look';
    } else {
      overlay.hidden = lockFailed;                       // after a lock failure, drag-to-look is used
      $('hud-help').textContent = lockFailed ? 'WASD move · Shift run · drag to look · Esc exit'
        : 'WASD move · Shift run · V view · Esc exit';
    }
  }

  async function exitWalk({ instant = false } = {}) {
    if (mode !== 'walk') return;
    walk.stop();
    avatar.root.visible = false;
    touch.setEnabled(false);
    overlay.hidden = true;
    hud.hidden = true;
    ceiling.setInside(null);
    hudSpace = null;
    minimap.setPlayer(null);
    document.body.classList.remove('walking');
    $('btn-cutaway').disabled = false;
    setModeButtons('overview');
    mode = 'flying';
    const [x, y] = walk.pos;
    const target = frame.toThree(x, y, 0);
    const dir = new THREE.Vector3(...CONFIG.overview.startDir).normalize();
    const to = target.clone().add(dir.multiplyScalar(38));
    camera.fov = CONFIG.overview.fov; camera.updateProjectionMatrix();
    if (!instant) await fly.to(to, target, W.flySeconds);
    else { camera.position.copy(to); camera.lookAt(target); }
    overview.controls.target.copy(target);
    if (campus) { camera.near = K.near; camera.updateProjectionMatrix(); }
    routeView.setOverview(true);
    overview.controls.enabled = true;
    overview.controls.update();
    if (cutawayWasOn) $('btn-cutaway').click();
    mode = 'overview';
  }

  $('walk-start').addEventListener('click', () => walk.controls.lock());
  walk.controls.addEventListener('lock', () => { overlay.hidden = true; });
  let keepWalking = false;     // set when we release the pointer ourselves (to type in the search box)
  walk.controls.addEventListener('unlock', () => {
    if (keepWalking) { keepWalking = false; return; }
    if (mode === 'walk') exitWalk();                                                    // Esc
  });
  document.addEventListener('pointerlockerror', () => {
    lockFailed = true;
    overlay.hidden = true;
    $('hud-help').textContent = 'Pointer lock unavailable: drag to look · WASD move · Esc exit';
  });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && mode === 'walk' && !walk.controls.isLocked) exitWalk(); });
  $('btn-walk').addEventListener('click', () => { if (mode === 'overview') enterWalk(spawn()); });
  $('btn-overview').addEventListener('click', () => { if (mode === 'walk') exitWalk(); });

  const card = createRoomCard(data, site, {
    onEnter: (space) => enterWalk(entryFor(space)),
    wayOutName: (id) => wayOutLabel(data, id),
    evacOf: (name) => {                            // live: follows blocked exits
      const row = evacLive.get(name);
      const s = !row && campus && data.spaces.find((x) => x.name === name);
      const ids = s ? graph.nodesOf(s) : [];
      if (!ids.length) return row;
      const r = graph.toNearestExit({ nodeIds: ids });
      return { way_out: r.target, walk_m: round1(r.length) };
    },
  });

  // --- wayfinding -------------------------------------------------------------------
  const R = CONFIG.route;
  const graph = createGraph(data, site);
  const routeView = createRouteView(frame, collider.floorAt, { through: campus });
  scene.add(routeView.group);
  const minimap = createMinimap(data, site, { onClick: minimapClick });
  let query = null;                 // { kind: 'exit' | 'to', space?, fromSpace? } -> re-routed while walking
  const unitAt = (p) => data.spaces.find((s) => !site.isCirculation(s) && inPolygon(p, s));
  // where routes start in the overview: null = Building A's main entrance (chosen in the "From" field)
  let startSpace = null;
  const ENTRANCE = `Main entrance (${wayOutLabel(data, R.startNode)})`;
  const outWord = () => (campus && graph.stepFree ? 'elevator' : 'way out');

  function from(fromSpace) {
    if (mode === 'walk') {
      const p = [...walk.pos];
      const inside = unitAt(p);
      return inside && graph.doorsOf(inside.name).length ? { point: p, insideSpace: inside.name } : { point: p };
    }
    if (fromSpace) {
      const ids = graph.nodesOf(fromSpace);
      return ids.length ? { nodeIds: ids } : { point: fromSpace.label };
    }
    return { node: R.startNode };
  }

  function showRoute(route, kind, title, meta) {
    const panel = $('route-panel');
    if (!route) {
      routeView.clear(); minimap.setRoute(null); labels.pin([]);
      panel.hidden = false;
      $('route-via').hidden = true;
      $('route-title').textContent = title;
      $('route-meta').textContent = meta || '';
      return;
    }
    routeView.show(route, kind);
    minimap.setRoute(route.points, R.colors[kind]);
    panel.style.setProperty('--route', R.colors[kind]);
    $('route-title').textContent = title;
    $('route-meta').textContent = meta;
    const via = $('route-via');                       // the link(s) between the buildings on this route
    via.hidden = !route.links.length;
    via.textContent = route.links.length ? `Crosses the ${route.links.map((l) => l.name).join(' and the ')}` : '';
    panel.hidden = false;
  }
  // campus overview: fly to a view that shows the whole route
  function frameRoute() {
    const r = routeView.route;
    if (!campus || mode !== 'overview' || !r) return;
    setFocusButton(null);
    overview.flyTo(overview.fit(r.points.flatMap((p) => [frame.toThree(p[0], p[1], 0), frame.toThree(p[0], p[1], 6)]), K.routeDir, { margin: 0.84, minDistance: 42, inset: inset(true) }));
  }

  let autoRoute = false;            // the route the Step-free button showed by itself
  function routeToExit(fromSpace) {
    if (fromSpace) autoRoute = false;
    query = { kind: 'exit', fromSpace };
    const r = graph.toNearestExit(from(fromSpace));
    const start = mode === 'walk' ? 'from here' : `from ${fromSpace ? fromSpace.name : 'the main entrance'}`;
    if (campus && mode !== 'walk') labels.pin([fromSpace?.name, data.doors.find((x) => x.name === r.target)?.connects_to].filter(Boolean));
    showRoute(r, 'exit', `${graph.stepFree ? '♿ ' : ''}${round1(r.length).toFixed(1)} m to ${wayOutLabel(data, r.target)}`,
      `≈ ${walkTime(r.length, R.walkingSpeed)} walk at ${R.walkingSpeed} m/s · ${start}${stepNote(r)}${campus && graph.stepFree ? ' · everyday access, not a fire route' : ''}`);
    return r;
  }
  const stepNote = (r) => (graph.stepFree ? ` · step-free, narrowest door ${r.narrowest?.toFixed(1) ?? '—'} m` : '');
  function takeMeTo(space) {
    autoRoute = false;
    query = { kind: 'to', space };
    if (graph.stepFree && (space.kind === 'stair' || space.kind === 'external_stair')) {
      showRoute(null, 'to', `♿ ${space.name}`, campus ? 'Not step-free: this is a stair. Use an elevator instead.' : 'Not step-free: this is a stair. Use an exit or an elevator instead.');
      return null;
    }
    const origin = mode === 'walk' ? null : startSpace;
    if (origin && origin.name === space.name) {
      showRoute(null, 'to', space.name, 'The start and the destination are the same place');
      return null;
    }
    const r = origin?.kind === 'courtyard' ? null : graph.toSpace(from(origin), campus ? space : space.name);
    if (!r) {
      showRoute(null, 'to', space.name, (origin?.kind === 'courtyard' || space.kind === 'courtyard')
        ? 'Open-air courtyard: seen through the glazing, not on the walking network' : 'No door on the walking network');
      return null;
    }
    const start = mode === 'walk' ? 'from here' : origin ? `from ${origin.name}` : 'from the main entrance (Exit S1)';
    if (campus && mode !== 'walk') labels.pin([origin?.name, space.name].filter(Boolean));
    showRoute(r, 'to', `${graph.stepFree ? '♿ ' : ''}${round1(r.length).toFixed(1)} m to ${space.name}`, `≈ ${walkTime(r.length, R.walkingSpeed)} walk · ${start}${stepNote(r)}`);
    return r;
  }
  function clearRoute() { autoRoute = false; query = null; routeView.clear(); minimap.setRoute(null); labels.pin([]); $('route-panel').hidden = true; if (campus) search.input.value = ''; }
  $('route-clear').addEventListener('click', clearRoute);
  $('card-exit-route').addEventListener('click', () => { if (card.space) { routeToExit(card.space); frameRoute(); } });
  $('card-take').addEventListener('click', () => { if (card.space) { takeMeTo(card.space); frameRoute(); } });

  const tagOf = campus ? (s) => (s.building ? (site.isLink(s) ? 'Link A–B' : site.buildingName(s.building)) : '') : null;
  const search = createSearch(data.spaces, (space) => {
    if (mode === 'overview' && !(campus && narrow())) card.show(space);
    takeMeTo(space);
    frameRoute();
  }, { tagOf, limit: campus ? 8 : 6 });
  // campus: the start of the route can be chosen too, and a few ready examples are one click away
  const fromInput = $('from-input');
  const entrance = { name: ENTRANCE, entrance: true };
  function setStart(space) {
    startSpace = space && !space.entrance ? space : null;
    fromInput.value = startSpace ? startSpace.name : '';
    if (query?.kind === 'to' && mode === 'overview') { takeMeTo(query.space); frameRoute(); }
  }
  function routeBetween(a, b) {                       // names; a = null: the main entrance
    const byName = (n) => data.spaces.find((s) => s.name === n);
    query = null;
    setStart(a ? byName(a) : null);
    search.input.value = b;
    const r = takeMeTo(byName(b));
    frameRoute();
    return r;
  }
  if (campus) {
    createSearch(data.spaces, (s) => { setStart(s); if (!query) search.focus(); }, { inputId: 'from-input', listId: 'from-results', tagOf, limit: 8, extra: [entrance] });
    fromInput.placeholder = ENTRANCE;
    // left empty (or with a half-typed name): back to what is really used as the start
    fromInput.addEventListener('blur', () => setTimeout(() => {
      if (document.activeElement === fromInput) return;
      if (!fromInput.value.trim() && startSpace) setStart(null);
      else fromInput.value = startSpace ? startSpace.name : '';
    }, 150));
    $('swap').addEventListener('click', () => {
      if (query?.kind !== 'to' || !startSpace) return;
      const [a, b] = [startSpace.name, query.space.name];
      routeBetween(b, a);
    });
    $('card-start').addEventListener('click', () => {
      if (!card.space) return;
      setStart(card.space);
      if (query?.kind !== 'to') search.focus();
    });
    for (const [a, b] of K.examples) {
      if (![a, b].every((n) => data.spaces.some((s) => s.name === n))) continue;
      const btn = document.createElement('button');
      const short = (n) => n.replace(/^(Room|Lecture) /, '').replace(/^Meeting Room/, 'Meeting').replace(/^Office \((.*)\)$/, '$1');
      btn.textContent = `${short(a)} → ${short(b)}`;
      btn.title = `Route from ${a} to ${b}`;
      btn.addEventListener('click', () => { card.hide(); routeBetween(a, b); });
      $('examples').appendChild(btn);
    }
  }
  function find() {
    if (mode === 'walk' && walk.controls.isLocked) { keepWalking = true; walk.controls.unlock(); }
    search.focus();
  }
  search.input.addEventListener('blur', () => {
    if (mode === 'walk' && !isTouch() && !lockFailed) overlay.hidden = false;       // click to keep walking
  });
  function toggleView() {
    walk.setThirdPerson(!walk.thirdPerson);
    avatar.root.visible = walk.thirdPerson;
    $('hud-view').textContent = walk.thirdPerson ? 'First person' : 'Third person';
  }
  $('hud-view').addEventListener('click', toggleView);
  $('hud-exit').addEventListener('click', () => routeToExit());
  $('hud-find').addEventListener('click', find);
  window.addEventListener('keydown', (e) => {
    if (mode !== 'walk' || document.activeElement === search.input) return;
    if (e.code === 'KeyE') routeToExit();
    if (e.code === 'KeyV') toggleView();
    if (e.code === 'KeyF') { e.preventDefault(); find(); }
  });

  // evacuation view: every room floor coloured by its walk to the nearest way out (computed here),
  // ways out that can be blocked ("what if?"), and a free-flow evacuation simulation
  const baseline = new Map(graph.evacTable().map((r) => [r.space, r]));
  let evacRows = [];
  let evacLive = new Map();
  const cmap = CONFIG.evac.colormap.map((c) => new THREE.Color(c));
  function refreshEvac() {
    evacRows = graph.evacTable();
    evacLive = new Map(evacRows.map((r) => [r.space, r]));
    const vals = evacRows.map((r) => r.walk_m).filter(Number.isFinite);
    const evMin = Math.min(...vals); const evMax = Math.max(...vals);
    const colorAt = (v) => {
      const t = Math.max(0, Math.min(1, (v - evMin) / Math.max(1e-6, evMax - evMin))) * (cmap.length - 1);
      const i = Math.min(cmap.length - 2, Math.floor(t));
      return `#${cmap[i].clone().lerp(cmap[i + 1], t - i).getHexString()}`;
    };
    floors.setEvacColors((s) => (Number.isFinite(evacLive.get(s.name)?.walk_m) ? colorAt(evacLive.get(s.name).walk_m) : CONFIG.evac.other));
    $('evac-min').textContent = `${evMin.toFixed(1)} m`;
    $('evac-max').textContent = `${evMax.toFixed(1)} m`;
    // impact of the blocked ways out, against the notebook's baseline
    const worse = evacRows.map((r) => ({ r, d: r.walk_m - baseline.get(r.space).walk_m })).filter((x) => x.d > 0.05)
      .sort((a, b) => b.d - a.d);
    const mean = (rows) => rows.reduce((s, r) => s + r.walk_m, 0) / rows.length;
    const blockedNames = [...graph.blocked].map((id) => wayOutLabel(data, id));
    const why = [graph.stepFree ? '<b>♿ Step-free</b> (exits at ground level only, no stairs)' : '',
      graph.blocked.size ? `Blocked: <b>${blockedNames.join(', ')}</b>` : ''].filter(Boolean).join(' · ');
    $('evac-impact').innerHTML = !why ? ''
      : `${why}. ${worse.length} room${worse.length === 1 ? '' : 's'} now walk farther`
        + (worse.length ? `; worst <b>${worse[0].r.space}</b> ${baseline.get(worse[0].r.space).walk_m.toFixed(1)} → ${worse[0].r.walk_m.toFixed(1)} m (+${worse[0].d.toFixed(1)} m)` : '')
        + `. Average ${mean([...baseline.values()]).toFixed(1)} → ${mean(evacRows).toFixed(1)} m.`;
    if (campus && graph.stepFree) {
      $('evac-impact').innerHTML = `<b>♿ Nearest elevator</b>, average ${mean(evacRows).toFixed(1)} m. Everyday access, not a fire route: in a fire, elevators are not used.`;
    }
    if (query && mode === 'overview') (query.kind === 'exit' ? routeToExit(query.fromSpace) : takeMeTo(query.space));
    if (card.space) card.show(card.space);
    markers.refresh();
  }

  // way-out markers (shown in the evacuation view), clickable to block / unblock
  const markers = (() => {
    const grp = new THREE.Group();
    grp.name = 'way-out-markers';
    grp.visible = false;
    const geo = new THREE.CylinderGeometry(0.32, 0.32, 2.6, 20, 1, true);
    const list = [...graph.allWaysOut, ...site.elevators].map((id) => {
      const mat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.75, side: THREE.DoubleSide, toneMapped: false, depthWrite: false });
      const mk = new THREE.Mesh(geo, mat);
      const p = graph.nodes.get(id).pos;
      mk.position.copy(frame.toThree(p[0], p[1], 1.3 + CONFIG.floorThickness));
      mk.userData.wayOut = id;
      grp.add(mk);
      return mk;
    });
    scene.add(grp);
    return {
      group: grp, list,
      refresh() {
        for (const mk of list) {
          const id = mk.userData.wayOut;
          const isLift = site.elevators.includes(id);
          if (campus) mk.visible = isLift === graph.stepFree;       // elevators in step-free mode, ways out otherwise
          if (isLift) { mk.material.color.set('#2f7bf6'); continue; }
          const notStepFree = graph.stepFree && graph.nodes.get(id).type !== 'Exit';
          mk.material.color.set(graph.blocked.has(id) ? '#d0322b' : notStepFree ? '#9aa1a8' : '#16b45a');
        }
      },
    };
  })();

  function setBlocked(id, on) {
    if (campus && graph.stepFree) return;             // elevators are shown then, not ways out
    if (on && graph.openWaysOut().filter((x) => x !== id).length === 0) return;   // keep at least one way out
    graph.setBlocked(id, on);
    sim.stop();
    for (const b of document.querySelectorAll('#ways-list button')) b.setAttribute('aria-pressed', String(graph.blocked.has(b.dataset.id)));
    refreshEvac();
  }
  const groupOf = new Map();                      // campus: the list is grouped by building
  if (campus) {
    for (const bd of site.buildings) {
      const box = document.createElement('div');
      box.className = 'group';
      const h = document.createElement('span');
      h.className = 'sub'; h.textContent = bd.name;
      box.append(h);
      $('ways-list').append(box);
      groupOf.set(bd.id, box);
    }
  }
  for (const id of graph.allWaysOut) {
    const b = document.createElement('button');
    b.dataset.id = id;
    b.textContent = wayOutLabel(data, id);
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', () => setBlocked(id, !graph.blocked.has(id)));
    (groupOf.get(data.doors.find((x) => x.name === id)?.building) || $('ways-list')).appendChild(b);
  }

  const sim = createSim(data, frame, graph, collider.floorAt, site);
  scene.add(sim.group);
  sim.on((st) => {
    const el = $('sim-status');
    $('sim-start').textContent = st.running ? '■ Stop simulation' : '▶ Simulate evacuation';
    if (!st.total) { el.textContent = ''; return; }
    const per = Object.entries(st.perExit).sort((a, b) => b[1] - a[1]).map(([id, n]) => `${wayOutLabel(data, id)} ${n}`).join(' · ');
    el.innerHTML = st.running
      ? `${st.speedup || CONFIG.sim.speedup}× speed · <b>${Math.round(st.t)} s</b> · ${st.out} / ${st.total} people out`
      : `All <b>${st.total}</b> people out in <b>${Math.round(st.predicted)} s</b>; last from ${st.last.space}.<br><span class="sub">${per}<br>Free flow at ~1.3 m/s, no congestion modelled.</span>`;
  });
  $('sim-start').addEventListener('click', () => {
    if (campus && graph.stepFree) return;
    if (sim.running) { sim.stop(); return; }
    if ($('btn-cutaway').getAttribute('aria-pressed') !== 'true') $('btn-cutaway').click();
    sim.start();
  });

  function setStepFree(on) {
    graph.setStepFree(on);
    // step-free needs at least one open building exit
    if (campus) {                                   // nearest elevator: no blocking, no simulation
      if (on) for (const id of [...graph.blocked]) graph.setBlocked(id, false);
      $('sim-start').disabled = on;
      $('evac-title').textContent = on ? 'Walk to the nearest elevator' : 'Walk to the nearest way out';
      $('ways-hint').textContent = on ? 'Everyday access, not a fire route' : 'Ways out: click one to block it (fire, works…)';
      $('ways-list').hidden = on;
      $('card-exit-label').textContent = on ? 'Nearest elevator' : 'Nearest way out';
      $('card-exit-route').textContent = on ? 'Route to nearest elevator' : 'Route to nearest exit';
      $('hud-exit').firstChild.textContent = on ? 'Nearest elevator ' : 'Nearest exit ';
    }
    if (on && !graph.openWaysOut().length) for (const id of graph.allWaysOut) if (graph.nodes.get(id).type === 'Exit') graph.setBlocked(id, false);
    for (const b of document.querySelectorAll('#ways-list button')) {
      b.setAttribute('aria-pressed', String(graph.blocked.has(b.dataset.id)));
      b.disabled = on && graph.nodes.get(b.dataset.id).type !== 'Exit';
    }
    $('btn-stepfree').setAttribute('aria-pressed', String(on));
    sim.stop();
    refreshEvac();
    // campus: with no route on screen the button would change nothing visible, so show the way to
    // the nearest elevator, and take it away again when the button is switched off
    if (campus && on && !query) { routeToExit(startSpace); autoRoute = true; frameRoute(); }
    else if (campus && !on && autoRoute) clearRoute();
    else if (query) (query.kind === 'exit' ? routeToExit(query.fromSpace) : takeMeTo(query.space));
  }
  $('btn-stepfree').addEventListener('click', () => setStepFree(!graph.stepFree));

  refreshEvac();
  $('btn-evac').addEventListener('click', () => {
    evacOn = !evacOn;
    document.body.classList.toggle('evac', evacOn);
    // campus: low walls, so that the colours of the floors can be seen; back to full height afterwards
    const cut = $('btn-cutaway').getAttribute('aria-pressed') === 'true';
    if (campus && mode === 'overview' && evacOn && !cut) { $('btn-cutaway').click(); evacCut = true; }
    if (!evacOn) { if (evacCut && cut && mode === 'overview') $('btn-cutaway').click(); evacCut = false; }
    $('btn-evac').setAttribute('aria-pressed', String(evacOn));
    floors.setLook(evacOn ? 'evac' : floorLook);
    $('evac-legend').hidden = !evacOn;
    markers.group.visible = evacOn;
    if (!evacOn) {                                  // leaving the view re-opens every way out
      sim.stop();
      for (const id of [...graph.blocked]) graph.setBlocked(id, false);
      for (const b of document.querySelectorAll('#ways-list button')) b.setAttribute('aria-pressed', 'false');
      refreshEvac();
    }
  });

  // labels + About
  const labels = createLabels(data, frame, document.body, site);
  scene.add(labels.group);
  $('btn-labels').addEventListener('click', () => {
    const on = !labels.enabled;
    labels.setEnabled(on);
    $('btn-labels').setAttribute('aria-pressed', String(on));
  });
  const about = $('about');
  $('btn-about').addEventListener('click', () => { about.hidden = false; });
  $('about-close').addEventListener('click', () => { about.hidden = true; });
  about.addEventListener('click', (e) => { if (e.target === about) about.hidden = true; });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape') about.hidden = true; });

  // the GIS layers in 3D: intro + "Network" toggle
  const vectors = buildVectors(data, frame, site);
  vectors.group.visible = false;
  vectors.setResolution(window.innerWidth, window.innerHeight);
  scene.add(vectors.group);
  $('btn-network').addEventListener('click', () => {
    const on = !vectors.group.visible;
    vectors.setProgress(1); vectors.setOpacity(1);
    vectors.group.visible = on;
    $('btn-network').setAttribute('aria-pressed', String(on));
  });
  // shader build effect for the intro (identity when finished)
  const fx = createBuildFx(frame);
  const meshesOf = (g) => { const out = []; g.traverse((o) => { if (o.isMesh) out.push(o); }); return out; };
  fx.rise([...meshesOf(walls.group), ...meshesOf(tiers)]);
  fx.drop(meshesOf(furniture.group).filter((o) => o.isInstancedMesh));
  const intro = createIntro({
    camera, overview, vectors, floors, plan, renderer, data, site, fx, scene, ground, stage, home: homeView,
    objects: { walls: walls.group, tiers, furniture: furniture.group, signs },
    onDone: () => { $('btn-network').setAttribute('aria-pressed', 'false'); if (campus) { $('btn-plan').setAttribute('aria-pressed', 'false'); floors.setLook(evacOn ? 'evac' : floorLook); setFocusButton('campus'); } },
  });
  function replayIntro() {
    if (mode !== 'overview') return;
    card.hide(); clearRoute();
    if ($('btn-cutaway').getAttribute('aria-pressed') === 'true') $('btn-cutaway').click();
    intro.play();
  }
  // Campus / Building A / Building B: flies the camera
  const setFocusButton = (id) => { for (const b of document.querySelectorAll('#focus button')) b.setAttribute('aria-pressed', String(b.dataset.focus === id)); };
  function focusOn(id, seconds) {
    if (mode !== 'overview' || intro.playing) return;
    const b = site.buildings.find((x) => x.id === id);
    const view = b ? overview.fit(cornersOf(b.bounds), K.buildingDir, { inset: inset(true) }) : homeView();
    setFocusButton(b ? id : 'campus');
    overview.flyTo(view, seconds);
  }
  for (const b of document.querySelectorAll('#focus button')) b.addEventListener('click', () => focusOn(b.dataset.focus));

  // "how it's built": the Blender film (loaded only when opened). If this copy of the site has no
  // film file, the link plays the live 3D intro instead (see vite.config.js).
  const FILM = campus ? { src: 'film/ecu-campus-film.mp4', poster: __CAMPUS_POSTER__ && 'film/ecu-campus-poster.jpg', here: __CAMPUS_FILM__ }
    : { src: 'film/ecu-building-a-film.mp4', poster: 'film/poster.jpg', here: true };
  const film = $('film');
  const video = $('film-video');
  function openFilm() {
    if (!FILM.here) { if (mode === 'walk') exitWalk({ instant: true }); replayIntro(); return; }
    if (mode === 'walk') exitWalk();
    if (!video.src) {
      if (FILM.poster) video.poster = `${BASE}${FILM.poster}`;
      video.src = `${BASE}${FILM.src}`;
    }
    film.hidden = false;
    video.currentTime = 0;
    video.play().catch(() => {});       // autoplay may be refused: the controls are there
  }
  video.addEventListener('error', () => { $('film-missing').hidden = false; video.hidden = true; });
  function closeFilm() { video.pause(); film.hidden = true; }
  $('intro-replay').addEventListener('click', openFilm);
  $('film-close').addEventListener('click', closeFilm);
  $('film-intro').addEventListener('click', () => { closeFilm(); replayIntro(); });
  film.addEventListener('click', (e) => { if (e.target === film) closeFilm(); });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !film.hidden) closeFilm(); });

  function minimapClick(p) {
    if (mode === 'walk') {
      if (collider.insideSolid(...p) || collider.clearance(...p) < W.radius) return;
      walk.start(p, null);                        // teleport, keep the view direction
      return;
    }
    if (mode === 'overview') {
      const t = frame.toThree(p[0], p[1], 0);
      const off = camera.position.clone().sub(overview.controls.target);
      overview.controls.target.copy(t);
      camera.position.copy(t).add(off);
      overview.controls.update();
    }
  }

  // overview hover + click (a click is a press without much drag)
  let down = null;
  renderer.domElement.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener('pointerup', (e) => {
    if (mode !== 'overview' || !down || intro.playing) return;
    if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
    if (markers.group.visible) {
      pointer.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
      raycaster.setFromCamera(pointer, camera);
      const hitM = raycaster.intersectObjects(markers.list.filter((x) => x.visible))[0];
      if (hitM) {
        const id = hitM.object.userData.wayOut;
        if (!site.elevators.includes(id) && !(graph.stepFree && graph.nodes.get(id).type !== 'Exit')) setBlocked(id, !graph.blocked.has(id));
        return;
      }
    }
    const s = spaceAt(e.clientX, e.clientY);
    if (s) card.show(s); else card.hide();
  });
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (mode !== 'overview' || e.buttons || intro.playing) return;
    const s = spaceAt(e.clientX, e.clientY);
    floors.setHover(s);
    ui.tooltip(s, e.clientX, e.clientY);
  });
  renderer.domElement.addEventListener('pointerleave', () => { floors.setHover(null); ui.tooltip(null); });

  walk.on('step', ([x, y]) => {
    const s = data.spaces.find((sp) => inPolygon([x, y], sp));
    const exit = campus && exitDoors.find((d) => Math.hypot(d.pos[0] - x, d.pos[1] - y) < 1.3);
    const name = exit ? `${wayOutLabel(data, exit.name)}: way out`
      : !s ? 'Outside' : !campus ? s.name
        : site.isLink(s) ? `${s.name} · link A–B` : `${s.name.replace(/ B$/, '')} · ${site.buildingName(s.building)}`;
    if (name !== hudSpace) {
      hudSpace = name;
      $('hud-space').textContent = name;
      ceiling.setInside(s?.name);
    }
  });

  window.addEventListener('resize', () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
    labels.resize();
    vectors.setResolution(window.innerWidth, window.innerHeight);
  });

  // --- loop ---------------------------------------------------------------------
  // Adaptive resolution: start at min(devicePixelRatio, 2); if the frame rate stays low, step the
  // pixel ratio down (never below 1) so weak integrated GPUs on high-DPI screens stay smooth.
  const maxPR = Math.min(window.devicePixelRatio, campus ? K.pixelRatioMax : CONFIG.pixelRatioMax);
  let pr = maxPR; let frames = 0; let acc = 0; let good = 0;
  function adapt(dt) {
    frames++; acc += dt;
    if (acc < 1) return;
    const fps = frames / acc; frames = 0; acc = 0;
    good = fps > CONFIG.adaptive.upFps ? good + 1 : 0;
    if (fps < CONFIG.adaptive.minFps && pr > 1) pr = fps < 25 ? 1 : Math.max(1, pr - 0.25);
    else if (good >= 5 && pr < maxPR) { pr = Math.min(maxPR, pr + 0.25); good = 0; }   // go back up slowly
    else return;
    renderer.setPixelRatio(pr);
    renderer.setSize(window.innerWidth, window.innerHeight);
  }
  let lastT = performance.now();
  const viewDir = new THREE.Vector3();
  let rerouteT = 0;
  renderer.setAnimationLoop(() => {
    const now = performance.now();
    const raw = (now - lastT) / 1000;
    lastT = now;
    const dt = Math.min(raw, 0.1);
    if (CONFIG.adaptive.enabled && !document.hidden) adapt(raw);
    intro.update(dt);
    if (mode === 'overview' && !intro.playing) overview.update(dt);
    fly.update(dt);
    walk.update(dt);
    if (mode === 'walk') {
      avatar.root.visible = walk.thirdPerson;
      avatar.update(walk.pos, walk.floor + CONFIG.floorThickness, frame, dt);
    }
    routeView.update(dt);
    sim.update(dt);
    if (mode === 'walk') {
      camera.getWorldDirection(viewDir);
      minimap.setPlayer({ pos: walk.pos, heading: Math.atan2(-viewDir.z, viewDir.x) });
      rerouteT += dt;
      if (query && rerouteT > 0.5) {                // the route follows you as you walk
        rerouteT = 0;
        if (query.kind === 'exit') routeToExit(); else takeMeTo(query.space);
      }
    }
    if (walls.update(dt)) renderer.shadowMap.needsUpdate = true;   // walls moving in Cutaway
    furniture.update(dt);
    renderer.render(scene, camera);
    labels.render(scene, camera, dt, mode === 'overview' && !intro.playing);
  });

  // handle for automated tests and screenshots
  window.__app = {
    THREE, renderer, scene, camera, data, frame, overview, walls, floors, furniture, spaceAt, collider, walk,
    enterWalk, exitWalk, entryFor, avatar, spawn, card, graph, routeView, routeToExit, takeMeTo, clearRoute, search, minimap,
    // for the Blender film: furniture/signs/murals as a GLB (code-split, loaded only when asked)
    exportFurnitureGLB: async () => (await import('./tools/export-glb.js')).exportFurnitureGLB(window.__app),
    pointIn: inPolygon, openFilm, closeFilm, site, stage, focusOn, routeBetween, setStart, homeView, ceiling,
    get evacRows() { return evacRows; }, setBlocked, setStepFree, sim, markers, labels, intro, vectors, get pixelRatio() { return pr; }, get mode() { return mode; }, ready: true,
  };
  ui.hideLoading();
  // Start screen on a normal visit: "Start" goes full screen and plays the cinematic intro.
  // (Not for automated tests, not with ?intro=0, not for reduced motion; ?intro=1 plays it directly.)
  const q = new URLSearchParams(location.search).get('intro');
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const goFull = () => document.documentElement.requestFullscreen?.().catch(() => {});
  if (q === '1') intro.play();
  else if (q !== '0' && !navigator.webdriver && !reduce) {
    $('start').hidden = false;
    document.body.classList.add('starting');
    $('start').querySelector('.ink').style.backgroundImage = `url(${paintMural(1600, 900, 21).toDataURL('image/jpeg', 0.82)})`;
    const close = () => { $('start').hidden = true; document.body.classList.remove('starting'); };
    $('start-go').addEventListener('click', () => { close(); goFull(); intro.play(); });
    $('start-skip').addEventListener('click', close);
  }
  $('btn-full').addEventListener('click', () => {
    if (document.fullscreenElement) document.exitFullscreen?.(); else goFull();
  });
  if (!document.documentElement.requestFullscreen) $('btn-full').hidden = true;   // e.g. iPhone Safari
}

// Campus: the floors, walls and railings of the links are separate meshes, so that the intro can lift
// them into place after the buildings. Both halves are used through one object.
function buildCampusParts(data, site, frame, renderer, stage) {
  const part = (keep) => ({
    ...data,
    spaces: data.spaces.filter(keep), walls: data.walls.filter(keep), glass: data.glass.filter(keep),
  });
  const main = part((x) => !site.isLink(x));
  const link = part((x) => site.isLink(x));
  const f = [buildFloors(main, frame, renderer, { slab: false }), buildFloors(link, frame, renderer, { slab: false })];
  const w = [buildWalls(main, frame), buildWalls(link, frame)];
  stage.links.add(f[1].group, w[1].group);
  return {
    floors: {
      group: f[0].group, linkGroup: f[1].group,
      get look() { return f[0].look; },
      setLook(l) { for (const x of f) x.setLook(l); stage.setMedallion(l === 'realistic'); },
      setEvacColors(c) { for (const x of f) x.setEvacColors(c); },
      setHover(s) { f[0].setHover(s); },
    },
    walls: {
      group: w[0].group, linkGroup: w[1].group, meshes: w[0].meshes,
      setCutaway(on) { for (const x of w) x.setCutaway(on); },
      update(dt) { return w.map((x) => x.update(dt)).some(Boolean); },
    },
  };
}

// index.html is written for the campus; these are the texts of Building A alone
function applyBuildingAText() {
  document.title = 'ECU Building A · 1st Floor — 3D';
  document.querySelector('meta[name="description"]').content = 'Walkable 3D model of ECU Building A, 1st floor, generated from indoor vector data.';
  for (const el of document.querySelectorAll('[data-a]')) el.textContent = el.dataset.a;
  for (const [attr, key] of [['placeholder', 'aPlaceholder'], ['title', 'aTitle'], ['aria-label', 'aLabel']]) {
    for (const el of document.querySelectorAll('*')) if (el.dataset[key]) el.setAttribute(attr, el.dataset[key]);
  }
}

// numbers in the texts come from the data: <span data-n="polygons">
function fillCounts(data, site) {
  const c = data.checks;
  const values = {
    ...site.counts, evacMean: c.evacMean?.toFixed(1), elevatorMean: c.evacStepFreeMean?.toFixed(1),
    longest: c.evac?.[0] && `${c.evac[0].space} → ${wayOutLabel(data, c.evac[0].way_out)}, ${c.evac[0].walk_m.toFixed(1)} m`,
    linkNames: site.links.map((l) => l.name).join(', '),
  };
  for (const el of document.querySelectorAll('[data-n]')) {
    const v = values[el.dataset.n];
    if (v !== undefined) el.textContent = typeof v === 'number' ? v.toLocaleString('en') : v;
  }
}

start().catch((err) => {
  console.error(err);
  const el = document.getElementById('loading-text');
  if (el) el.textContent = `Could not load the building: ${err.message}`;
});
