// Cinematic "how it's built" intro (skippable; ~16 s for Building A, ~21 s for the campus, where a
// second plaque slides in and the links rise after both buildings):
//   the plaque photo -> the digitized GIS layers drawn on it -> walls rising out of the polygons
//   in a west-to-east wave -> every piece of furniture dropping into place -> the finished building,
// filmed by a crane camera on a spline, in letterbox. The build effect runs in shaders (buildfx.js).
import * as THREE from 'three';
import { CONFIG } from '../config.js';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const clamp01 = (t) => Math.max(0, Math.min(1, t));
const span = (t, a, b) => clamp01((t - a) / (b - a));

export function createIntro({ camera, overview, objects, vectors, floors, plan, renderer, data, site, fx, scene, ground, stage, home, onDone }) {
  const campus = site.campus;
  const n = site.counts;
  // dusk palette during the film, back to daylight for the reveal
  const dayBg = scene.background.clone();
  const dayGround = ground.material.color.clone();
  const duskBg = new THREE.Color(CONFIG.intro.duskBackground);
  const duskGround = new THREE.Color(CONFIG.intro.duskGround);
  const $ = (id) => document.getElementById(id);
  const caption = $('intro-caption');
  const skip = $('intro-skip');
  const titleCard = $('intro-title');
  // moments of the film in seconds; the campus takes longer because the links come last
  const T = campus
    ? { data: 3.4, planOut: [6.8, 8.0], vec: [3.4, 6.8], walls: [8.0, 12.0], links: [11.6, 14.2], rooms: [13.6, 17.0], roomsStep: 14.4, day: [16.0, 18.6], looks: 16.4, vecOut: [15.6, 16.8], title: 18.0, end: 21 }
    : { data: 2.6, planOut: [5.8, 7.0], vec: [2.6, 5.8], walls: [7.0, 11.0], links: null, rooms: [10.4, 13.8], roomsStep: 10.4, day: [13.2, 15.6], looks: 13.4, vecOut: [12.8, 14.0], title: 14.2, end: 16.5 };
  const linkNames = site.links.map((l) => l.name).join(' · ');
  const STEPS = campus ? [
    [0.0, '01', 'The source', `Photos of ${n.buildings} wall plaques, perspective-corrected and placed in one grid`],
    [T.data, '02', 'The data', `Digitized into GIS layers: ${n.polygons} polygons · ${n.lines} lines · ${n.points} points`],
    [T.walls[0], '03', 'The buildings', `Generated from the polygons: ${n.doors} door openings · ${n.windows} windows`],
    [T.links[0], '04', 'The links', `${n.links} ways across: ${linkNames} (estimated)`],
    [T.roomsStep, '05', 'The rooms', `Every space fitted out by rules: ${n.seats.toLocaleString('en')} seats`],
  ] : [
    [0.0, '01', 'The source', 'A photo of the wall plaque, perspective-corrected'],
    [2.6, '02', 'The data', `Digitized into GIS layers: ${n.polygons} polygons · ${n.lines} lines · ${n.points} points`],
    [7.0, '03', 'The walls', `Generated from the polygons: ${n.doors} door openings · ${n.windows} windows`],
    [10.4, '04', 'The rooms', `Every space fitted out by rules: ${n.seats} seats`],
  ];
  const END = T.end;
  const dataFloors = [];
  floors.group.traverse((o) => { if (o.name === 'floors-data') dataFloors.push(o); });
  floors.linkGroup?.traverse((o) => { if (o.name === 'floors-data') dataFloors.push(o); });
  let t = -1;
  let curve = null;
  let targets = null;
  const tgt = new THREE.Vector3();

  // crane path (three.js axes: +x east, -z north), scaled out on portrait screens
  function buildPath() {
    const s = Math.max(1, 1.45 / camera.aspect);
    const end = new THREE.Vector3(...CONFIG.overview.startDir).normalize()
      .multiplyScalar(Math.min(CONFIG.overview.maxDistance, CONFIG.overview.startDistance * s));
    if (campus) {
      // both plaques from above, low past the rising buildings, along the links to the rotunda, then up
      const hm = home();
      const p = Math.max(1, 1.25 / camera.aspect);
      const g = Math.min(p, 1.8);
      const c = stage.centre;
      targets = [
        [0.0, [0, 170 * p, 20], [0, 0, 9]],
        [5.0, [0, 156 * p, 18], [0, 0, 8]],
        [8.2, [-30 * g, 58 * g, 62 * g], [0, 0, 4]],
        [11.4, [-64 * g, 27 * g, 40 * g], [-6, 0, 4]],
        [14.0, [c.x + 6, 27 * g, c.z + 33 * g], [c.x, 0, c.z]],
        [16.6, [c.x + 42 * g, 32 * g, c.z + 34 * g], [c.x, 0, c.z]],
        [END, hm.position.toArray(), hm.target.toArray()],
      ];
      curve = new THREE.CatmullRomCurve3(targets.map((k) => new THREE.Vector3(...k[1])), false, 'centripetal');
      return;
    }
    const keys = [
      [0.0, [0, 66 * s, 7], [0, 0, 0]],
      [4.5, [0, 54 * s, 5], [0, 0, 0]],
      [7.0, [-8 * s, 40 * s, 30 * s], [0, 0, 0]],
      [9.6, [-44 * s, 13, 30 * s], [-8, 1, 0]],
      [12.2, [8 * s, 11, 40 * s], [6, 1, 0]],
      [14.3, [44 * s, 27 * s, 36 * s], [0, 0, 0]],
      [16.5, end.toArray(), [0, 0, 0]],
    ];
    curve = new THREE.CatmullRomCurve3(keys.map((k) => new THREE.Vector3(...k[1])), false, 'centripetal');
    targets = keys;
  }
  // map time -> curve parameter through the key times (piecewise, eased inside each leg)
  function cameraAt(time) {
    const n = targets.length - 1;
    let i = 0;
    while (i < n - 1 && time > targets[i + 1][0]) i++;
    const [t0, , a] = targets[i]; const [t1, , b] = targets[i + 1];
    const k = ease(span(time, t0, t1));
    camera.position.copy(curve.getPoint((i + k) / n));
    tgt.set(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k);
    camera.lookAt(tgt);
  }

  let shownStep = null;
  let frameNo = 0;
  let wasMoving = true;
  function apply(time) {
    cameraAt(time);
    const day = span(time, ...T.day);
    if (campus) stage.setDusk(1 - day);
    else {
      scene.background.copy(duskBg).lerp(dayBg, day);
      ground.material.color.copy(duskGround).lerp(dayGround, day);
    }

    plan.visible = time < T.planOut[1] + 0.2;
    plan.setOpacity(0.95 * (1 - span(time, ...T.planOut)));
    if (campus) {                               // Building B's plaque slides in to its place north of A
      const slide = 1 - ease(span(time, 0.5, 2.7));
      for (const m of plan.parts) if (m.userData.building === 'B') m.position.z = m.userData.z0 - 46 * slide;
      stage.setLinks(ease(span(time, ...T.links)));
      stage.links.visible = time > T.links[0];
    }
    vectors.group.visible = true;
    vectors.setProgress(span(time, ...T.vec));
    vectors.setOpacity(1 - span(time, ...T.vecOut));

    const realistic = time > T.looks;
    floors.setLook(realistic ? 'realistic' : 'data');
    for (const f of dataFloors) {
      f.material.transparent = !realistic;
      f.material.opacity = realistic ? 1 : span(time, ...T.planOut);
      f.visible = !realistic && time > T.planOut[0];
    }

    fx.set(ease(span(time, ...T.walls)), span(time, ...T.rooms));
    for (const g of [objects.walls, objects.tiers, objects.furniture]) g.visible = true;
    objects.signs.visible = time > T.looks + 0.2;

    const step = time < T.title ? STEPS.filter((s) => time >= s[0]).at(-1) : null;
    const key = step ? step[1] : 'title';
    if (key !== shownStep) {
      shownStep = key;
      caption.hidden = !step;
      titleCard.hidden = !!step;
      if (step) {
        $('intro-step').textContent = step[1];
        $('intro-head').textContent = step[2];
        $('intro-text').textContent = step[3];
        caption.classList.remove('pop'); void caption.offsetWidth; caption.classList.add('pop');
      }
    }
    // the campus is heavy: shadows only while something moves, and then every 4th frame
    const moving = time > T.planOut[0] && time < T.rooms[1] + 0.3;
    if (!campus || (moving && frameNo++ % 4 === 0) || (!moving && wasMoving)) renderer.shadowMap.needsUpdate = true;
    wasMoving = moving;
  }

  function finish() {
    if (t < 0) return;
    t = -1;
    shownStep = null;
    fx.set(1, 1);
    if (campus) {
      stage.setDusk(0); stage.setLinks(1); stage.links.visible = true;
      for (const m of plan.parts) m.position.z = m.userData.z0;
    } else {
      scene.background.copy(dayBg);
      ground.material.color.copy(dayGround);
    }
    for (const g of [objects.walls, objects.tiers, objects.furniture, objects.signs]) g.visible = true;
    plan.visible = false;
    plan.setOpacity(0.85);
    vectors.setProgress(1);
    vectors.setOpacity(1);
    vectors.group.visible = false;
    for (const f of dataFloors) { f.material.transparent = false; f.material.opacity = 1; }
    floors.setLook('realistic');
    cameraAt(END);
    overview.controls.target.copy(campus ? home().target : new THREE.Vector3());
    overview.controls.enabled = true;
    overview.controls.update();
    renderer.shadowMap.needsUpdate = true;
    document.body.classList.remove('intro');
    caption.hidden = true; skip.hidden = true; titleCard.hidden = true;
    onDone?.();
  }
  skip.addEventListener('click', finish);
  window.addEventListener('keydown', (e) => { if (t >= 0 && (e.key === 'Escape' || e.key === ' ')) finish(); });

  return {
    get playing() { return t >= 0; },
    play() {
      buildPath();
      overview.stop();
      for (const m of plan.parts) m.userData.z0 ??= m.position.z;
      t = 0;
      shownStep = null;
      wasMoving = true;
      overview.controls.enabled = false;
      document.body.classList.add('intro');
      skip.hidden = false;
      apply(0);
    },
    skip: finish,
    update(dt) {
      if (t < 0) return;
      t += dt;
      if (t >= END) { finish(); return; }
      apply(t);
    },
    // for screenshots / the GIF: jump to a moment of the intro
    seek(time) { if (t < 0) this.play(); t = time; apply(time); },
    duration: END,
  };
}
