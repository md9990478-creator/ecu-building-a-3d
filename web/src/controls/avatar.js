// A low-poly student you walk around with in third person: procedural (no model files), with a
// walk cycle driven by the actual speed, turning smoothly toward the direction of travel.
import * as THREE from 'three';
import { CONFIG } from '../config.js';

function part(geo, color, x, y, z) {
  const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, roughness: 0.7 }));
  m.position.set(x, y, z);
  m.castShadow = true;
  return m;
}

export function createAvatar() {
  const A = CONFIG.avatar;
  const root = new THREE.Group();
  root.name = 'avatar';
  const body = new THREE.Group();          // bobbing while walking
  root.add(body);

  // a limb pivots at its top end
  const limb = (w, h, d, color, x, y) => {
    const pivot = new THREE.Group();
    pivot.position.set(x, y, 0);
    const g = new THREE.BoxGeometry(w, h, d);
    g.translate(0, -h / 2, 0);
    pivot.add(part(g, color, 0, 0, 0));
    body.add(pivot);
    return pivot;
  };
  const legL = limb(0.15, 0.86, 0.17, A.trousers, -0.1, 0.88);
  const legR = limb(0.15, 0.86, 0.17, A.trousers, 0.1, 0.88);
  const shoeG = new THREE.BoxGeometry(0.16, 0.08, 0.27);
  legL.add(part(shoeG, A.shoes, 0, -0.88, -0.04));
  legR.add(part(shoeG, A.shoes, 0, -0.88, -0.04));
  body.add(part(new THREE.BoxGeometry(0.42, 0.56, 0.24), A.shirt, 0, 1.17, 0));             // torso
  body.add(part(new THREE.BoxGeometry(0.34, 0.42, 0.16), A.backpack, 0, 1.2, 0.2));         // backpack
  body.add(part(new THREE.CylinderGeometry(0.06, 0.07, 0.1, 10), A.skin, 0, 1.49, 0));      // neck
  const head = part(new THREE.SphereGeometry(0.135, 18, 14), A.skin, 0, 1.63, 0);
  body.add(head);
  const hair = part(new THREE.SphereGeometry(0.142, 18, 10, 0, Math.PI * 2, 0, Math.PI * 0.55), A.hair, 0, 1.645, 0.01);
  body.add(hair);
  const armL = limb(0.11, 0.6, 0.13, A.shirt, -0.27, 1.43);
  const armR = limb(0.11, 0.6, 0.13, A.shirt, 0.27, 1.43);
  const handG = new THREE.SphereGeometry(0.06, 10, 8);
  armL.add(part(handG, A.skin, 0, -0.63, 0));
  armR.add(part(handG, A.skin, 0, -0.63, 0));

  let heading = 0;         // yaw (three.js), facing -z at 0
  let phase = 0;
  let last = null;
  root.visible = false;

  return {
    root,
    // pos: data meters, y: world height of the floor, frame: coordinate frame, dt seconds
    update(pos, y, frame, dt) {
      const p = frame.toThree(pos[0], pos[1], y);
      const speed = last && dt > 0 ? Math.hypot(p.x - last.x, p.z - last.z) / dt : 0;
      if (last && speed > 0.05) {
        const want = Math.atan2(-(p.x - last.x), -(p.z - last.z));
        let d = want - heading;
        d = Math.atan2(Math.sin(d), Math.cos(d));
        heading += d * Math.min(1, dt * A.turnRate);
      }
      last = p.clone();
      root.position.copy(p);
      root.rotation.y = heading;
      // walk cycle: stride frequency grows with speed; limbs relax back when standing
      const k = Math.min(1, speed / 1.6);
      phase += dt * (3.2 + speed * 3.4) * (k > 0.02 ? 1 : 0);
      const swing = Math.sin(phase) * 0.55 * k;
      legL.rotation.x = swing; legR.rotation.x = -swing;
      armL.rotation.x = -swing * 0.8; armR.rotation.x = swing * 0.8;
      body.position.y = Math.abs(Math.cos(phase)) * 0.035 * k;
    },
    reset() { last = null; },
    get heading() { return heading; },
    setHeading(h) { heading = h; },
  };
}
