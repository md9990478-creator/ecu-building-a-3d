// First-person walk mode: PointerLockControls for mouse look, WASD / arrows to move,
// Shift to run. If pointer lock is refused, mouse-drag look is used instead.
// The player lives in DATA meters (X east, Y north); the camera follows at eye height
// above the floor (tiers and stage included), with a smooth lerp on steps.
import * as THREE from 'three';
import { PointerLockControls } from 'three/addons/controls/PointerLockControls.js';
import { CONFIG } from '../config.js';

const KEYS = {
  KeyW: 'f', ArrowUp: 'f', KeyS: 'b', ArrowDown: 'b',
  KeyA: 'l', ArrowLeft: 'l', KeyD: 'r', ArrowRight: 'r',
};

export function createWalk({ camera, dom, frame, collider, touch }) {
  const W = CONFIG.walk;
  const controls = new PointerLockControls(camera, dom);
  controls.pointerSpeed = W.mouseSpeed;
  const held = new Set();
  let run = false;
  let active = false;        // walk mode on (moving allowed)
  let pos = [0, 0];
  let floor = 0;
  const euler = new THREE.Euler(0, 0, 0, 'YXZ');
  const listeners = { step: [] };

  // keyboard
  window.addEventListener('keydown', (e) => {
    if (!active) return;
    if (KEYS[e.code]) { held.add(KEYS[e.code]); e.preventDefault(); }
    if (e.key === 'Shift') run = true;
  });
  window.addEventListener('keyup', (e) => {
    if (KEYS[e.code]) held.delete(KEYS[e.code]);
    if (e.key === 'Shift') run = false;
  });
  window.addEventListener('blur', () => { held.clear(); run = false; });

  // mouse-drag look (fallback when pointer lock is not available)
  let drag = null;
  dom.addEventListener('pointerdown', (e) => {
    if (active && !controls.isLocked && e.pointerType === 'mouse') drag = [e.clientX, e.clientY];
  });
  window.addEventListener('pointermove', (e) => {
    if (!drag) return;
    look(e.clientX - drag[0], e.clientY - drag[1], W.dragSpeed);
    drag = [e.clientX, e.clientY];
  });
  window.addEventListener('pointerup', () => { drag = null; });

  function look(dx, dy, speed) {
    euler.setFromQuaternion(camera.quaternion);
    euler.y -= dx * speed;
    euler.x -= dy * speed;
    euler.x = Math.max(-1.45, Math.min(1.45, euler.x));
    camera.quaternion.setFromEuler(euler);
  }

  // First person: the camera is the eye. Third person: the camera floats behind and above the
  // student, pulled in so that it never ends up behind a wall.
  let third = W.thirdPerson;
  const eye = new THREE.Vector3();
  const back = new THREE.Vector3();
  function place() {
    eye.copy(frame.toThree(pos[0], pos[1], floor + CONFIG.floorThickness + W.eyeHeight));
    if (!third) { camera.position.copy(eye); return; }
    camera.getWorldDirection(back);
    const side = new THREE.Vector3(-back.z, 0, back.x).normalize().multiplyScalar(W.shoulder);   // over the right shoulder
    const offset = back.multiplyScalar(-W.followDistance).add(side);
    const head = eye.clone().add(new THREE.Vector3(0, W.followLift - 0.15, 0));
    // shrink the whole offset until the camera is clear of every wall (checked in plan view)
    let k = 1;
    for (; k > 0; k -= 0.05) {
      const [qx, qy] = frame.toData(head.clone().addScaledVector(offset, k));
      if (!collider.crosses(pos[0], pos[1], qx, qy) && !collider.insideSolid(qx, qy) && collider.clearance(qx, qy, 0.2) > 0.12) break;
    }
    camera.position.copy(head).addScaledVector(offset, Math.max(0, k));
    camera.position.y = Math.max(camera.position.y, floor + CONFIG.floorThickness + 0.5);
  }

  // one physics step with an explicit input (used by the loop and by tests)
  const fwd = new THREE.Vector3();
  function step(dt, input) {
    const speed = (input.run ? W.runSpeed : W.walkSpeed);
    camera.getWorldDirection(fwd);
    // three (x, z) -> data (x, -z)
    let fx = fwd.x; let fy = -fwd.z;
    const fl = Math.hypot(fx, fy) || 1;
    fx /= fl; fy /= fl;
    const rx = fy; const ry = -fx;               // right-hand side in data coords
    let mx = fx * input.forward + rx * input.strafe;
    let my = fy * input.forward + ry * input.strafe;
    const ml = Math.hypot(mx, my);
    if (ml > 1) { mx /= ml; my /= ml; }
    if (ml > 1e-6) pos = collider.move(pos, mx * speed * dt, my * speed * dt);
    const target = collider.floorAt(pos[0], pos[1]);
    floor += (target - floor) * Math.min(1, dt * W.stepLerp);
    if (Math.abs(target - floor) < 1e-3) floor = target;
    place();
    for (const f of listeners.step) f(pos, floor);
  }

  return {
    controls,
    get active() { return active; },
    get pos() { return pos; },
    get floor() { return floor; },
    get eyeY() { return floor + CONFIG.floorThickness + W.eyeHeight; },
    get thirdPerson() { return third; },
    setThirdPerson(on) { third = on; if (active) place(); },
    on(name, f) { listeners[name].push(f); },
    look,
    step,
    // start walking at data position p, looking toward data point lookAt
    start(p, lookAt) {
      pos = collider.resolve(p[0], p[1]);
      floor = collider.floorAt(pos[0], pos[1]);
      place();
      if (lookAt) {
        camera.position.copy(frame.toThree(pos[0], pos[1], floor + CONFIG.floorThickness + W.eyeHeight));
        camera.lookAt(frame.toThree(lookAt[0], lookAt[1], floor + CONFIG.floorThickness + W.eyeHeight - 0.15));
      }
      place();
      active = true;
    },
    stop() {
      active = false;
      held.clear();
      if (controls.isLocked) controls.unlock();
    },
    update(dt) {
      if (!active) return;
      const t = touch?.input() || { forward: 0, strafe: 0 };
      const input = {
        forward: (held.has('f') ? 1 : 0) - (held.has('b') ? 1 : 0) + t.forward,
        strafe: (held.has('r') ? 1 : 0) - (held.has('l') ? 1 : 0) + t.strafe,
        run: run || t.run,
      };
      step(dt, input);
    },
  };
}
