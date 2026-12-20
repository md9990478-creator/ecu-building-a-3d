// Builds all furniture as a handful of InstancedMeshes (one per shape x material),
// so ~700 items cost only a few draw calls.
import * as THREE from 'three';
import { CATALOG } from './catalog.js';
import { CONFIG } from '../config.js';

const GEOMS = {
  box: () => new THREE.BoxGeometry(1, 1, 1),
  cyl: () => new THREE.CylinderGeometry(1, 1, 1, 14),
  rod: () => new THREE.CylinderGeometry(1, 1, 1, 8),
  sph: () => new THREE.IcosahedronGeometry(1, 1),
  cone: () => new THREE.ConeGeometry(1, 1, 10),
};

function material(kind) {
  if (kind === 'glow') return new THREE.MeshBasicMaterial({ toneMapped: false });
  if (kind === 'metal') return new THREE.MeshStandardMaterial({ roughness: 0.32, metalness: 0.7 });
  return new THREE.MeshStandardMaterial({ roughness: 0.78, metalness: 0 });
}

const UP = new THREE.Vector3(0, 1, 0);

export function buildFurniture(scene, frame) {
  const buckets = new Map();          // "shape|mat" -> { matrices: [], colors: [], leds: [] }
  const bucket = (shape, mat, mounted) => {
    const key = `${shape}|${mat}|${mounted}`;
    if (!buckets.has(key)) buckets.set(key, { shape, mat, mounted, matrices: [], colors: [], leds: [] });
    return buckets.get(key);
  };

  const mItem = new THREE.Matrix4();
  const mPart = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const e = new THREE.Euler();
  const v = new THREE.Vector3();
  const s = new THREE.Vector3();
  const color = new THREE.Color();
  const wallH = scene.meta.wallHeight;
  let missing = new Set();

  for (const it of scene.furniture) {
    const build = CATALOG[it.type];
    if (!build) { missing.add(it.type); continue; }
    const t = scene.furnitureTypes[it.type];
    // wall-mounted items (boards, signs, panels, elevator doors) hide in Cutaway
    const mounted = ['wall', 'hang', 'door'].includes(t.mount);
    const size = it.size || [t.w, t.d, t.h];
    const pos = frame.toThree(it.pos[0], it.pos[1], it.z);
    mItem.compose(pos, q.setFromAxisAngle(UP, it.rot), s.set(1, 1, 1));

    for (const part of build(size, it, wallH)) {
      if (part.rod) {
        const a = new THREE.Vector3(...part.rod[0]);
        const b = new THREE.Vector3(...part.rod[1]);
        const dir = b.clone().sub(a);
        const len = dir.length();
        if (len < 1e-4) continue;
        q.setFromUnitVectors(UP, dir.normalize());
        mPart.compose(v.copy(a).add(b).multiplyScalar(0.5), q, s.set(part.rad, len, part.rad));
        const bk = bucket('rod', part.m, mounted);
        bk.matrices.push(mItem.clone().multiply(mPart));
        bk.colors.push(color.set(part.c).clone());
        continue;
      }
      q.setFromEuler(e.set(...(part.r || [0, 0, 0])));
      const d = part.d;
      // cylinders / spheres take a radius, boxes a full size
      mPart.compose(v.set(...part.p), q, s.set(d[0], d[1], d[2]));
      const bk = bucket(part.s, part.m, mounted);
      if (part.led) bk.leds.push(bk.matrices.length);
      bk.matrices.push(mItem.clone().multiply(mPart));
      bk.colors.push(color.set(part.c).clone());
    }
  }
  if (missing.size) console.warn('No furniture builder for', [...missing]);

  const group = new THREE.Group();
  group.name = 'furniture';
  const blinkers = [];
  const mountedMeshes = [];
  for (const bk of buckets.values()) {
    const mesh = new THREE.InstancedMesh(GEOMS[bk.shape](), material(bk.mat), bk.matrices.length);
    bk.matrices.forEach((m, i) => { mesh.setMatrixAt(i, m); mesh.setColorAt(i, bk.colors[i]); });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.instanceColor.needsUpdate = true;
    mesh.castShadow = bk.mat !== 'glow';
    mesh.receiveShadow = bk.mat !== 'glow';
    mesh.name = `furniture-${bk.shape}-${bk.mat}`;
    mesh.computeBoundingSphere();
    group.add(mesh);
    if (bk.mounted) mountedMeshes.push(mesh);
    if (bk.leds.length) blinkers.push({ mesh, leds: bk.leds });
  }

  // Server rack LEDs: cheap blink by recolouring a few instances a few times per second.
  const on = new THREE.Color(CONFIG.furnitureColors.ledOn);
  const amber = new THREE.Color(CONFIG.furnitureColors.ledAmber);
  const off = new THREE.Color(CONFIG.furnitureColors.ledOff);
  let acc = 0;
  return {
    group,
    setMountedVisible(on) { for (const m of mountedMeshes) m.visible = on; },
    update(dt) {
      acc += dt;
      if (acc < 0.15) return;
      acc = 0;
      for (const { mesh, leds } of blinkers) {
        for (let k = 0; k < 12; k++) {
          const i = leds[Math.floor(Math.random() * leds.length)];
          const r = Math.random();
          mesh.setColorAt(i, r < 0.55 ? on : r < 0.7 ? amber : off);
        }
        mesh.instanceColor.needsUpdate = true;
      }
    },
  };
}
