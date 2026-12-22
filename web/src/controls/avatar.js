// The student you walk around with in third person: built from rounded shapes (no model files),
// with jointed legs and arms, a face, a hoodie and a backpack. The walk cycle is driven by the
// actual speed, and the body turns smoothly toward the direction of travel. Faces -z at yaw 0.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { CONFIG } from '../config.js';

export function createAvatar() {
  const A = CONFIG.avatar;
  const mats = new Map();
  const mat = (color, roughness = 0.75) => {
    if (!mats.has(color)) mats.set(color, new THREE.MeshStandardMaterial({ color, roughness }));
    return mats.get(color);
  };
  const add = (parent, geo, color, x, y, z, roughness) => {
    const m = new THREE.Mesh(geo, mat(color, roughness));
    m.position.set(x, y, z);
    m.castShadow = true;
    parent.add(m);
    return m;
  };
  const group = (parent, x, y, z) => {
    const g = new THREE.Group();
    g.position.set(x, y, z);
    parent.add(g);
    return g;
  };
  // a tapered limb segment hanging from its joint, with a rounded joint at each end
  const segment = (parent, rTop, rBottom, length, color) => {
    add(parent, new THREE.CylinderGeometry(rTop, rBottom, length, 16, 1, true), color, 0, -length / 2, 0);
    add(parent, new THREE.SphereGeometry(rTop, 16, 10), color, 0, 0, 0);
    add(parent, new THREE.SphereGeometry(rBottom, 16, 10), color, 0, -length, 0);
  };

  const root = new THREE.Group();
  root.name = 'avatar';
  const body = group(root, 0, 0, 0);          // bobbing while walking

  const leg = (x) => {
    const hip = group(body, x, 0.9, 0);
    segment(hip, 0.088, 0.066, 0.42, A.trousers);
    const knee = group(hip, 0, -0.42, 0);
    segment(knee, 0.066, 0.05, 0.4, A.trousers);
    add(knee, new RoundedBoxGeometry(0.13, 0.09, 0.27, 3, 0.04), A.shoes, 0, -0.43, -0.045, 0.5);
    add(knee, new RoundedBoxGeometry(0.14, 0.035, 0.28, 2, 0.012), A.sole, 0, -0.462, -0.045);
    return { hip, knee };
  };
  const legs = [leg(-0.105), leg(0.105)];

  // hips, torso (a capsule, flattened front to back), shoulders, hood and zip
  add(body, new THREE.CapsuleGeometry(0.135, 0.07, 6, 20), A.trousers, 0, 0.93, 0).scale.set(1.2, 1, 0.82);
  add(body, new THREE.CapsuleGeometry(0.18, 0.26, 8, 24), A.shirt, 0, 1.19, 0).scale.set(1.08, 1, 0.72);
  add(body, new THREE.CapsuleGeometry(0.085, 0.3, 6, 16), A.shirt, 0, 1.37, 0).rotation.z = Math.PI / 2;
  add(body, new THREE.TorusGeometry(0.085, 0.035, 10, 24), A.shirt, 0, 1.47, 0.012).rotation.x = Math.PI / 2;
  add(body, new THREE.BoxGeometry(0.012, 0.36, 0.01), A.backpack, 0, 1.2, -0.131);

  // backpack with a front pocket and two straps
  add(body, new RoundedBoxGeometry(0.3, 0.38, 0.14, 4, 0.06), A.backpack, 0, 1.2, 0.18);
  add(body, new RoundedBoxGeometry(0.22, 0.16, 0.06, 3, 0.028), A.pocket, 0, 1.11, 0.25);
  for (const x of [-0.11, 0.11]) add(body, new RoundedBoxGeometry(0.045, 0.34, 0.02, 2, 0.008), A.pocket, x, 1.26, -0.128);

  const arm = (side) => {
    const shoulder = group(body, side * 0.245, 1.37, 0);
    shoulder.rotation.z = side * 0.07;
    segment(shoulder, 0.07, 0.052, 0.29, A.shirt);
    const elbow = group(shoulder, 0, -0.29, 0);
    segment(elbow, 0.052, 0.038, 0.26, A.shirt);
    add(elbow, new THREE.SphereGeometry(0.046, 14, 10), A.skin, 0, -0.31, 0).scale.set(0.8, 1.2, 1);
    return { shoulder, elbow };
  };
  const arms = [arm(-1), arm(1)];

  // head: neck, face, ears, hair
  add(body, new THREE.CylinderGeometry(0.052, 0.06, 0.1, 16), A.skin, 0, 1.5, 0);
  const head = group(body, 0, 1.64, 0);
  add(head, new THREE.SphereGeometry(0.128, 28, 22), A.skin, 0, 0, 0).scale.set(0.95, 1.1, 1);
  for (const x of [-0.043, 0.043]) {
    add(head, new THREE.SphereGeometry(0.015, 10, 8), A.eyes, x, 0.008, -0.12, 0.25);
    add(head, new RoundedBoxGeometry(0.044, 0.01, 0.012, 2, 0.004), A.hair, x, 0.042, -0.122);
  }
  add(head, new THREE.SphereGeometry(0.02, 10, 8), A.skin, 0, -0.022, -0.126);
  add(head, new RoundedBoxGeometry(0.042, 0.01, 0.01, 2, 0.004), A.lips, 0, -0.064, -0.112);
  for (const x of [-0.123, 0.123]) add(head, new THREE.SphereGeometry(0.028, 10, 8), A.skin, x, -0.005, 0).scale.set(0.55, 1, 0.75);
  const cap = add(head, new THREE.SphereGeometry(0.138, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.5), A.hair, 0, 0.022, 0.008);
  cap.scale.set(0.97, 1.06, 1.02);
  cap.rotation.x = 0.28;                       // higher at the forehead, lower at the nape
  add(head, new THREE.SphereGeometry(0.075, 14, 10), A.hair, 0.01, 0.118, -0.055).scale.set(1.5, 0.6, 1);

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
      const swing = Math.sin(phase) * 0.5 * k;
      legs.forEach((l, i) => {
        const s = i ? -1 : 1;
        l.hip.rotation.x = swing * s;
        l.knee.rotation.x = -Math.max(0, Math.cos(phase) * s) * 0.9 * k;   // bend while swinging forward
      });
      arms.forEach((a, i) => {
        const s = i ? 1 : -1;
        a.shoulder.rotation.x = swing * 0.75 * s;
        a.elbow.rotation.x = 0.12 + 0.35 * k;
      });
      body.position.y = Math.abs(Math.cos(phase)) * 0.03 * k;
    },
    reset() { last = null; },
    get heading() { return heading; },
    setHeading(h) { heading = h; },
  };
}
