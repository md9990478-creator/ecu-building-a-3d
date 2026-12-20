// Overview (dollhouse) mode: OrbitControls around the building.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { CONFIG } from '../config.js';

export function createOverview(camera, dom) {
  const o = CONFIG.overview;
  const controls = new OrbitControls(camera, dom);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.minDistance = o.minDistance;
  controls.maxDistance = o.maxDistance;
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
  // portrait screens need the camera farther away to fit the (wide) building
  setView('start', Math.min(o.maxDistance, o.startDistance * Math.max(1, 1.5 / camera.aspect)));
  return { controls, setView };
}
