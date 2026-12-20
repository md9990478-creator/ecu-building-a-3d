// "Generated from data" intro: the plaque photo -> the digitized GIS layers -> walls rising from
// the polygons -> the furniture laid out by rules -> the finished building. About 12 s, skippable.
import * as THREE from 'three';
import { CONFIG } from '../config.js';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const clamp01 = (t) => Math.max(0, Math.min(1, t));

export function createIntro({ scene, camera, overview, objects, vectors, floors, plan, renderer, data, onDone }) {
  const caption = document.getElementById('intro-caption');
  const stepEl = document.getElementById('intro-step');
  const textEl = document.getElementById('intro-text');
  const skip = document.getElementById('intro-skip');
  const seats = data.spaces.reduce((s, x) => s + (x.seats || 0), 0);
  const doors = data.doors.length;
  const windows = (data.windows || []).length;
  const STEPS = [
    [0.0, '1 / 5', 'A photo of the wall plaque, perspective-corrected'],
    [2.2, '2 / 5', `Digitized into GIS layers: ${data.spaces.length} polygons · 39 lines · 69 points`],
    [5.6, '3 / 5', `Walls generated from the polygons: ${doors} door openings, ${windows} windows`],
    [8.2, '4 / 5', `Every room fitted out by rules: ${seats} seats`],
    [10.0, '5 / 5', 'Walk it · find any room · route to the nearest exit'],
  ];
  const END = 12.0;
  const dataFloor = floors.group.getObjectByName('floors-data');
  const grow = [objects.walls, objects.tiers, objects.furniture];
  let t = -1;
  let camFrom = null; let camTo = null;
  const target = new THREE.Vector3();

  function topPose() {
    const d = Math.max(70, 70 * (1.6 / camera.aspect));
    return new THREE.Vector3(0, Math.min(d, CONFIG.overview.maxDistance), 0.001);
  }
  function endPose() {
    const dist = Math.min(CONFIG.overview.maxDistance, CONFIG.overview.startDistance * Math.max(1, 1.5 / camera.aspect));
    return new THREE.Vector3(...CONFIG.overview.startDir).normalize().multiplyScalar(dist);
  }

  function apply(time) {
    // camera: straight down on the plan, then tilting to the usual three-quarter view
    const kc = ease(clamp01((time - 5.4) / 3.2));
    camera.position.lerpVectors(camFrom, camTo, kc);
    camera.lookAt(target);

    // plan photo and the digitized layers
    plan.visible = time < 6.2;
    plan.material.opacity = 0.95 * (1 - clamp01((time - 4.8) / 1.2));
    vectors.setProgress(clamp01((time - 2.2) / 2.6));
    vectors.setOpacity(1 - clamp01((time - 9.6) / 1.2));

    // floors: data colours fade in over the plan, become realistic at the end
    const realistic = time > 10.2;
    floors.setLook(realistic ? 'realistic' : 'data');
    dataFloor.material.transparent = !realistic;
    dataFloor.material.opacity = realistic ? 1 : clamp01((time - 4.6) / 1.2);
    dataFloor.visible = !realistic && time > 4.6;

    // walls rise, then tiers + furniture grow
    const kw = ease(clamp01((time - 5.8) / 2.2));
    objects.walls.scale.y = Math.max(0.001, kw);
    objects.walls.visible = kw > 0.001;
    const kf = ease(clamp01((time - 8.2) / 1.6));
    for (const g of [objects.tiers, objects.furniture]) { g.scale.y = Math.max(0.001, kf); g.visible = kf > 0.001; }
    objects.signs.visible = time > 9.8;

    const step = STEPS.filter((s) => time >= s[0]).at(-1);
    if (stepEl.textContent !== step[1]) { stepEl.textContent = step[1]; textEl.textContent = step[2]; caption.classList.remove('pop'); void caption.offsetWidth; caption.classList.add('pop'); }
    renderer.shadowMap.needsUpdate = true;
  }

  function finish() {
    if (t < 0) return;
    t = -1;
    for (const g of grow) { g.scale.y = 1; g.visible = true; }
    objects.signs.visible = true;
    plan.visible = false;
    plan.material.opacity = 0.85;
    vectors.setProgress(1);
    vectors.setOpacity(1);
    vectors.group.visible = false;
    dataFloor.material.transparent = false;
    dataFloor.material.opacity = 1;
    floors.setLook('realistic');
    camera.position.copy(camTo);
    camera.lookAt(target);
    overview.controls.target.copy(target);
    overview.controls.enabled = true;
    overview.controls.update();
    renderer.shadowMap.needsUpdate = true;
    document.body.classList.remove('intro');
    caption.hidden = true; skip.hidden = true;
    onDone?.();
  }
  skip.addEventListener('click', finish);
  window.addEventListener('keydown', (e) => { if (t >= 0 && (e.key === 'Escape' || e.key === ' ')) finish(); });

  return {
    get playing() { return t >= 0; },
    play() {
      t = 0;
      target.set(0, 0, 0);
      camFrom = topPose(); camTo = endPose();
      overview.controls.enabled = false;
      document.body.classList.add('intro');
      caption.hidden = false; skip.hidden = false;
      apply(0);
    },
    skip: finish,
    update(dt) {
      if (t < 0) return;
      t += dt;
      if (t >= END) { finish(); return; }
      apply(t);
    },
    // for screenshots / GIF: jump to a moment of the intro
    seek(time) { if (t < 0) this.play(); t = time; apply(time); },
  };
}
