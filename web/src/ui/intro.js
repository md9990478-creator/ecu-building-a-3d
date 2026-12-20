// Cinematic "how it's built" intro (~16 s, skippable):
//   the plaque photo -> the digitized GIS layers drawn on it -> walls rising out of the polygons
//   in a west-to-east wave -> every piece of furniture dropping into place -> the finished building,
// filmed by a crane camera on a spline, in letterbox. The build effect runs in shaders (buildfx.js).
import * as THREE from 'three';
import { CONFIG } from '../config.js';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const clamp01 = (t) => Math.max(0, Math.min(1, t));
const span = (t, a, b) => clamp01((t - a) / (b - a));

export function createIntro({ camera, overview, objects, vectors, floors, plan, renderer, data, fx, scene, ground, onDone }) {
  // dusk palette during the film, back to daylight for the reveal
  const dayBg = scene.background.clone();
  const dayGround = ground.material.color.clone();
  const duskBg = new THREE.Color(CONFIG.intro.duskBackground);
  const duskGround = new THREE.Color(CONFIG.intro.duskGround);
  const $ = (id) => document.getElementById(id);
  const caption = $('intro-caption');
  const skip = $('intro-skip');
  const titleCard = $('intro-title');
  const seats = data.spaces.reduce((s, x) => s + (x.seats || 0), 0);
  const STEPS = [
    [0.0, '01', 'The source', 'A photo of the wall plaque, perspective-corrected'],
    [2.6, '02', 'The data', `Digitized into GIS layers: ${data.spaces.length} polygons · 39 lines · 69 points`],
    [7.0, '03', 'The walls', `Generated from the polygons: ${data.doors.length} door openings · ${(data.windows || []).length} windows`],
    [10.4, '04', 'The rooms', `Every space fitted out by rules: ${seats} seats`],
  ];
  const END = 16.5;
  const dataFloor = floors.group.getObjectByName('floors-data');
  let t = -1;
  let curve = null;
  let targets = null;
  const tgt = new THREE.Vector3();

  // crane path (three.js axes: +x east, -z north), scaled out on portrait screens
  function buildPath() {
    const s = Math.max(1, 1.45 / camera.aspect);
    const end = new THREE.Vector3(...CONFIG.overview.startDir).normalize()
      .multiplyScalar(Math.min(CONFIG.overview.maxDistance, CONFIG.overview.startDistance * s));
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
  function apply(time) {
    cameraAt(time);
    const day = span(time, 13.2, 15.6);
    scene.background.copy(duskBg).lerp(dayBg, day);
    ground.material.color.copy(duskGround).lerp(dayGround, day);

    plan.visible = time < 7.2;
    plan.material.opacity = 0.95 * (1 - span(time, 5.8, 7.0));
    vectors.group.visible = true;
    vectors.setProgress(span(time, 2.6, 5.8));
    vectors.setOpacity(1 - span(time, 12.8, 14.0));

    const realistic = time > 13.4;
    floors.setLook(realistic ? 'realistic' : 'data');
    dataFloor.material.transparent = !realistic;
    dataFloor.material.opacity = realistic ? 1 : span(time, 5.8, 7.0);
    dataFloor.visible = !realistic && time > 5.8;

    fx.set(ease(span(time, 7.0, 11.0)), span(time, 10.4, 13.8));
    for (const g of [objects.walls, objects.tiers, objects.furniture]) g.visible = true;
    objects.signs.visible = time > 13.6;

    const step = time < 14.2 ? STEPS.filter((s) => time >= s[0]).at(-1) : null;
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
    renderer.shadowMap.needsUpdate = true;
  }

  function finish() {
    if (t < 0) return;
    t = -1;
    shownStep = null;
    fx.set(1, 1);
    scene.background.copy(dayBg);
    ground.material.color.copy(dayGround);
    for (const g of [objects.walls, objects.tiers, objects.furniture, objects.signs]) g.visible = true;
    plan.visible = false;
    plan.material.opacity = 0.85;
    vectors.setProgress(1);
    vectors.setOpacity(1);
    vectors.group.visible = false;
    dataFloor.material.transparent = false;
    dataFloor.material.opacity = 1;
    floors.setLook('realistic');
    cameraAt(END);
    overview.controls.target.set(0, 0, 0);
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
      t = 0;
      shownStep = null;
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
