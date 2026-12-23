// Overview (dollhouse) mode: OrbitControls around the building or the campus.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { CONFIG } from '../config.js';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

// home: points (three.js coordinates) that the start view must show; without it the distances of
// CONFIG.overview are used (Building A alone)
export function createOverview(camera, dom, { maxDistance = CONFIG.overview.maxDistance, home = null } = {}) {
  const o = CONFIG.overview;
  const controls = new OrbitControls(camera, dom);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.minDistance = o.minDistance;
  controls.maxDistance = maxDistance;
  controls.maxPolarAngle = o.maxPolarAngle;
  controls.screenSpacePanning = false;
  controls.target.set(0, 0, 0);

  // Named views for screenshots and the start view. Directions in three.js axes (+x east, -z north).
  const views = {
    start: o.startDir,
    SE: [0.6, 0.75, 0.8],
    NW: [-0.6, 0.75, -0.8],
    top: [0, 1, 0.0001],
  };
  function setView(name, distance = o.startDistance) {
    const d = new THREE.Vector3(...views[name]).normalize().multiplyScalar(distance);
    camera.position.copy(controls.target).add(d);
    camera.lookAt(controls.target);
    controls.update();
  }

  // Camera position and target that show all the points from direction dir. inset: share of the screen
  // covered by panels, { left, right, top, bottom } in 0..1
  const probe = new THREE.PerspectiveCamera();
  const v = new THREE.Vector3();
  function fit(points, dir = o.startDir, { margin = CONFIG.campus.fitMargin, minDistance = 26, inset = {} } = {}) {
    const box = new THREE.Box3().setFromPoints(points);
    const target = box.getCenter(new THREE.Vector3());
    const d = new THREE.Vector3(...dir).normalize();
    const L = { left: 0, right: 0, top: 0, bottom: 0, ...inset };
    probe.fov = o.fov; probe.aspect = camera.aspect; probe.updateProjectionMatrix();
    const extent = (dist) => {
      probe.position.copy(target).addScaledVector(d, dist);
      probe.lookAt(target);
      probe.updateMatrixWorld();
      const e = [Infinity, -Infinity, Infinity, -Infinity];
      for (const p of points) {
        v.copy(p).applyMatrix4(probe.matrixWorldInverse);
        if (v.z > -0.5) return null;
        v.applyMatrix4(probe.projectionMatrix);
        e[0] = Math.min(e[0], v.x); e[1] = Math.max(e[1], v.x); e[2] = Math.min(e[2], v.y); e[3] = Math.max(e[3], v.y);
      }
      return e;
    };
    const wantW = 2 * margin * (1 - L.left - L.right); const wantH = 2 * margin * (1 - L.top - L.bottom);
    let distance = maxDistance;
    // two passes: size first, then centre the points in the free part of the screen
    for (let pass = 0; pass < 3; pass++) {
      let lo = minDistance; let hi = maxDistance;
      for (let i = 0; i < 24; i++) {
        const m = (lo + hi) / 2; const e = extent(m);
        if (e && e[1] - e[0] <= wantW && e[3] - e[2] <= wantH) hi = m; else lo = m;
      }
      distance = hi;
      const e = extent(distance);
      if (!e) break;
      const halfH = Math.tan(THREE.MathUtils.degToRad(o.fov / 2)) * distance;
      const sx = ((e[0] + e[1]) / 2 - (L.left - L.right)) * halfH * camera.aspect;
      const sy = ((e[2] + e[3]) / 2 - (L.bottom - L.top)) * halfH;
      const right = new THREE.Vector3(1, 0, 0).applyQuaternion(probe.quaternion);
      const ahead = new THREE.Vector3(-d.x, 0, -d.z).normalize();
      if (ahead.lengthSq() < 0.5) ahead.set(0, 0, -1);
      target.addScaledVector(right, sx).addScaledVector(ahead, sy / Math.max(0.35, d.y));
      target.y = 0;
    }
    return { target, position: target.clone().addScaledVector(d, distance) };
  }

  // smooth flight; the user can take over at any moment by dragging or zooming
  let job = null;
  function flyTo({ target, position }, seconds = CONFIG.campus.flySeconds) {
    job = { t: 0, T: Math.max(0.01, seconds), t0: controls.target.clone(), t1: target.clone(), p0: camera.position.clone(), p1: position.clone() };
  }
  function jumpTo({ target, position }) {
    job = null;
    controls.target.copy(target); camera.position.copy(position); camera.lookAt(target); controls.update();
  }
  const stop = () => { job = null; };
  dom.addEventListener('pointerdown', stop);
  dom.addEventListener('wheel', stop, { passive: true });

  // portrait screens need the camera farther away to fit the (wide) building
  if (home) jumpTo(fit(home));
  else setView('start', Math.min(o.maxDistance, o.startDistance * Math.max(1, 1.5 / camera.aspect)));
  return {
    controls, setView, fit, flyTo, jumpTo, stop,
    get flying() { return !!job; },
    update(dt) {
      if (job) {
        job.t = Math.min(job.T, job.t + dt);
        const k = ease(job.t / job.T);
        controls.target.lerpVectors(job.t0, job.t1, k);
        camera.position.lerpVectors(job.p0, job.p1, k);
        if (job.t >= job.T) job = null;
      }
      controls.update();
    },
  };
}
