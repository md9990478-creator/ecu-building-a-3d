// ECU Building A · 1st Floor — renderer, scene, loop.
import * as THREE from 'three';
import { CONFIG } from './config.js';
import { makeFrame, inPolygon } from './build/geo.js';
import { buildFloors } from './build/floors.js';
import { buildWalls } from './build/walls.js';
import { buildPlan } from './build/plan.js';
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
import { buildHallCeiling } from './build/ceiling.js';
import { createRoomCard } from './ui/roomcard.js';
import { createGraph, wayOutLabel, walkTime } from './nav/graph.js';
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
  const data = await loadJSON(`${BASE}scene.json`);
  const frame = makeFrame(data);

  // --- renderer / scene / camera -----------------------------------------
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, CONFIG.pixelRatioMax));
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
  const camera = new THREE.PerspectiveCamera(CONFIG.overview.fov, window.innerWidth / window.innerHeight, 0.1, 600);

  // --- lights: soft daylight, one shadow-casting sun fitted to the building --
  const L = CONFIG.light;
  scene.add(new THREE.HemisphereLight(L.hemiSky, L.hemiGround, L.hemiIntensity));
  const sun = new THREE.DirectionalLight(L.sunColor, L.sunIntensity);
  const [w, d] = frame.size;
  const radius = Math.hypot(w, d) / 2 + 2;
  sun.position.set(...L.sunDir).normalize().multiplyScalar(radius * 2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(L.shadowMapSize, L.shadowMapSize);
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
  const groundShape = new THREE.Shape().absarc(0, 0, 220, 0, Math.PI * 2);
  for (const pit of data.pits) groundShape.holes.push(new THREE.Path(shapeOf(pit, frame).getPoints()));
  const ground = new THREE.Mesh(
    new THREE.ShapeGeometry(groundShape, 48),
    new THREE.MeshStandardMaterial({ color: CONFIG.colors.ground, roughness: 1 }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.13;
  ground.receiveShadow = true;
  scene.add(ground);

  // --- building, generated from scene.json ------------------------------------
  const floors = buildFloors(data, frame, renderer);
  const walls = buildWalls(data, frame);
  const plan = buildPlan(data, frame, `${BASE}${data.meta.plan.image}`);
  const tiers = buildTiers(data, frame, renderer);
  const furniture = buildFurniture(data, frame);
  const signs = buildSigns(data, frame);
  const murals = buildMurals(data, frame);
  signs.add(murals);                            // shown / hidden with the signs (Cutaway, intro)
  const lift = CONFIG.floorThickness;           // furniture stands on the floor slab
  furniture.group.position.y = lift;
  signs.position.y = lift;
  scene.add(floors.group, walls.group, tiers, furniture.group, signs, plan);

  // --- overview controls + hover ----------------------------------------------
  const overview = createOverview(camera, renderer.domElement);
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
  const collider = buildCollider(data, W.radius);
  const ceiling = buildHallCeiling(data, frame);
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
    const inside = (p) => inPolygon(p, { outer: data.meta.outline, holes: [] });
    if (!inside([d.pos[0] + n[0] * 0.5, d.pos[1] + n[1] * 0.5])) n = [-n[0], -n[1]];
    const pos = [d.pos[0] + n[0] * W.spawn.inset, d.pos[1] + n[1] * W.spawn.inset];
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
    camera.fov = W.fov; camera.updateProjectionMatrix();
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
    ceiling.group.visible = false;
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

  const card = createRoomCard(data, {
    onEnter: (space) => enterWalk(entryFor(space)),
    evacOf: (name) => evacLive.get(name),          // live: follows blocked exits
  });

  // --- wayfinding -------------------------------------------------------------------
  const R = CONFIG.route;
  const graph = createGraph(data);
  const routeView = createRouteView(frame, collider.floorAt);
  scene.add(routeView.group);
  const minimap = createMinimap(data, { onClick: minimapClick });
  let query = null;                 // { kind: 'exit' | 'to', space?, fromSpace? } -> re-routed while walking
  const unitAt = (p) => data.spaces.find((s) => !/Corridor|Lobby|Passage/.test(s.name) && inPolygon(p, s));

  function from(fromSpace) {
    if (mode === 'walk') {
      const p = [...walk.pos];
      const inside = unitAt(p);
      return inside && graph.doorsOf(inside.name).length ? { point: p, insideSpace: inside.name } : { point: p };
    }
    if (fromSpace) {
      return graph.doorsOf(fromSpace.name).length ? { space: fromSpace.name } : { point: fromSpace.label };
    }
    return { node: R.startNode };
  }

  function showRoute(route, kind, title, meta) {
    const panel = $('route-panel');
    if (!route) {
      routeView.clear(); minimap.setRoute(null);
      panel.hidden = false;
      $('route-title').textContent = title;
      $('route-meta').textContent = meta || '';
      return;
    }
    routeView.show(route, kind);
    minimap.setRoute(route.points, R.colors[kind]);
    panel.style.setProperty('--route', R.colors[kind]);
    $('route-title').textContent = title;
    $('route-meta').textContent = meta;
    panel.hidden = false;
  }

  function routeToExit(fromSpace) {
    query = { kind: 'exit', fromSpace };
    const r = graph.toNearestExit(from(fromSpace));
    const start = mode === 'walk' ? 'from here' : `from ${fromSpace ? fromSpace.name : 'the main entrance'}`;
    showRoute(r, 'exit', `${graph.stepFree ? '♿ ' : ''}${r.length.toFixed(1)} m to ${wayOutLabel(data, r.target)}`,
      `≈ ${walkTime(r.length, R.walkingSpeed)} walk at ${R.walkingSpeed} m/s · ${start}${stepNote(r)}`);
    return r;
  }
  const stepNote = (r) => (graph.stepFree ? ` · step-free, narrowest door ${r.narrowest?.toFixed(1) ?? '—'} m` : '');
  function takeMeTo(space) {
    query = { kind: 'to', space };
    if (graph.stepFree && (space.kind === 'stair' || space.kind === 'external_stair')) {
      showRoute(null, 'to', `♿ ${space.name}`, 'Not step-free: this is a stair. Use an exit or an elevator instead.');
      return null;
    }
    const r = graph.toSpace(from(), space.name);
    if (!r) {
      showRoute(null, 'to', space.name, space.kind === 'courtyard'
        ? 'Open-air courtyard: seen through the glazing, not on the walking network' : 'No door on the walking network');
      return null;
    }
    const start = mode === 'walk' ? 'from here' : 'from the main entrance (Exit S1)';
    showRoute(r, 'to', `${graph.stepFree ? '♿ ' : ''}${r.length.toFixed(1)} m to ${space.name}`, `≈ ${walkTime(r.length, R.walkingSpeed)} walk · ${start}${stepNote(r)}`);
    return r;
  }
  function clearRoute() { query = null; routeView.clear(); minimap.setRoute(null); $('route-panel').hidden = true; }
  $('route-clear').addEventListener('click', clearRoute);
  $('card-exit-route').addEventListener('click', () => card.space && routeToExit(card.space));
  $('card-take').addEventListener('click', () => card.space && takeMeTo(card.space));

  const search = createSearch(data.spaces, (space) => {
    if (mode === 'overview') card.show(space);
    takeMeTo(space);
  });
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
    const list = graph.allWaysOut.map((id) => {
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
          const notStepFree = graph.stepFree && graph.nodes.get(id).type !== 'Exit';
          mk.material.color.set(graph.blocked.has(id) ? '#d0322b' : notStepFree ? '#9aa1a8' : '#16b45a');
        }
      },
    };
  })();

  function setBlocked(id, on) {
    if (on && graph.openWaysOut().filter((x) => x !== id).length === 0) return;   // keep at least one way out
    graph.setBlocked(id, on);
    sim.stop();
    for (const b of document.querySelectorAll('#ways-list button')) b.setAttribute('aria-pressed', String(graph.blocked.has(b.dataset.id)));
    refreshEvac();
  }
  for (const id of graph.allWaysOut) {
    const b = document.createElement('button');
    b.dataset.id = id;
    b.textContent = wayOutLabel(data, id);
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', () => setBlocked(id, !graph.blocked.has(id)));
    $('ways-list').appendChild(b);
  }

  const sim = createSim(data, frame, graph, collider.floorAt);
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
    if (sim.running) { sim.stop(); return; }
    if ($('btn-cutaway').getAttribute('aria-pressed') !== 'true') $('btn-cutaway').click();
    sim.start();
  });

  function setStepFree(on) {
    graph.setStepFree(on);
    // step-free needs at least one open building exit
    if (on && !graph.openWaysOut().length) for (const id of graph.allWaysOut) if (graph.nodes.get(id).type === 'Exit') graph.setBlocked(id, false);
    for (const b of document.querySelectorAll('#ways-list button')) {
      b.setAttribute('aria-pressed', String(graph.blocked.has(b.dataset.id)));
      b.disabled = on && graph.nodes.get(b.dataset.id).type !== 'Exit';
    }
    $('btn-stepfree').setAttribute('aria-pressed', String(on));
    sim.stop();
    refreshEvac();
    if (query) (query.kind === 'exit' ? routeToExit(query.fromSpace) : takeMeTo(query.space));
  }
  $('btn-stepfree').addEventListener('click', () => setStepFree(!graph.stepFree));

  refreshEvac();
  $('btn-evac').addEventListener('click', () => {
    evacOn = !evacOn;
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
  const labels = createLabels(data, frame, document.body);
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
  const vectors = buildVectors(data, frame);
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
    camera, overview, vectors, floors, plan, renderer, data, fx, scene, ground,
    objects: { walls: walls.group, tiers, furniture: furniture.group, signs },
    onDone: () => { $('btn-network').setAttribute('aria-pressed', 'false'); },
  });
  function replayIntro() {
    if (mode !== 'overview') return;
    card.hide(); clearRoute();
    if ($('btn-cutaway').getAttribute('aria-pressed') === 'true') $('btn-cutaway').click();
    intro.play();
  }
  // "how it's built": the 30-second Blender film (loaded only when opened)
  const film = $('film');
  const video = $('film-video');
  function openFilm() {
    if (mode === 'walk') exitWalk();
    if (!video.src) {
      video.poster = `${BASE}film/poster.jpg`;
      video.src = `${BASE}film/ecu-building-a-film.mp4`;
    }
    film.hidden = false;
    video.currentTime = 0;
    video.play().catch(() => {});       // autoplay may be refused: the controls are there
  }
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
      const hitM = raycaster.intersectObjects(markers.list)[0];
      if (hitM) {
        const id = hitM.object.userData.wayOut;
        if (!(graph.stepFree && graph.nodes.get(id).type !== 'Exit')) setBlocked(id, !graph.blocked.has(id));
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

  let hudSpace = null;
  walk.on('step', ([x, y]) => {
    const s = data.spaces.find((sp) => inPolygon([x, y], sp));
    const name = s ? s.name : 'Outside';
    if (name !== hudSpace) {
      hudSpace = name;
      $('hud-space').textContent = name;
      ceiling.group.visible = name === ceiling.hallName;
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
  const maxPR = Math.min(window.devicePixelRatio, CONFIG.pixelRatioMax);
  let pr = maxPR; let frames = 0; let acc = 0; let good = 0;
  function adapt(dt) {
    frames++; acc += dt;
    if (acc < 1) return;
    const fps = frames / acc; frames = 0; acc = 0;
    good = fps > CONFIG.adaptive.upFps ? good + 1 : 0;
    if (fps < CONFIG.adaptive.minFps && pr > 1) pr = Math.max(1, pr - 0.25);
    else if (good >= 5 && pr < maxPR) { pr = Math.min(maxPR, pr + 0.25); good = 0; }   // go back up slowly
    else return;
    renderer.setPixelRatio(pr);
    renderer.setSize(window.innerWidth, window.innerHeight);
  }
  const clock = new THREE.Clock();
  const viewDir = new THREE.Vector3();
  let rerouteT = 0;
  renderer.setAnimationLoop(() => {
    const raw = clock.getDelta();
    const dt = Math.min(raw, 0.1);
    if (CONFIG.adaptive.enabled && !document.hidden) adapt(raw);
    intro.update(dt);
    if (mode === 'overview' && !intro.playing) overview.controls.update();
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
    openFilm, closeFilm,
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

start().catch((err) => {
  console.error(err);
  const el = document.getElementById('loading-text');
  if (el) el.textContent = `Could not load the building: ${err.message}`;
});
