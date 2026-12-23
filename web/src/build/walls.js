// Walls, lintels, glass frames, railing and glazing. Footprints come gapped from
// Python; here they are only extruded and merged per material.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { CONFIG } from '../config.js';
import { prism, flat } from './geo.js';
import { addWallTrim } from './trim.js';

export function buildWalls(scene, frame) {
  const C = CONFIG.colors;
  const mats = {
    wall: new THREE.MeshStandardMaterial({ color: C.wall, roughness: 0.92 }),
    lintel: new THREE.MeshStandardMaterial({ color: C.lintel, roughness: 0.92 }),
    sill: new THREE.MeshStandardMaterial({ color: C.wall, roughness: 0.92 }),
    frame: new THREE.MeshStandardMaterial({ color: C.frame, roughness: 0.5, metalness: 0 }),
    railing: new THREE.MeshStandardMaterial({ color: C.railing, roughness: 0.5, metalness: 0 }),
    top: new THREE.MeshStandardMaterial({ color: C.wallTop, roughness: 1 }),
    lintelTop: new THREE.MeshStandardMaterial({ color: C.wallTop, roughness: 1 }),
    glass: new THREE.MeshStandardMaterial({
      color: C.glass, transparent: true, opacity: CONFIG.glassOpacity, roughness: 0.05, metalness: 0.1,
      depthWrite: false, side: THREE.DoubleSide,
    }),
  };

  addWallTrim(mats.wall);
  addWallTrim(mats.sill);

  const geoms = { wall: [], lintel: [], sill: [], frame: [], railing: [], top: [], lintelTop: [] };
  for (const w of scene.walls) {
    geoms[w.material].push(prism(w, frame, w.base, w.height));
    // dark "section cut" cap on top of full walls: the architectural-model look from above
    if (w.material === 'wall') geoms.top.push(flat(w, frame, w.height + 0.002));
    if (w.material === 'lintel') geoms.lintelTop.push(flat(w, frame, w.height + 0.002));
  }

  const group = new THREE.Group();
  group.name = 'walls';
  const meshes = {};
  for (const [name, list] of Object.entries(geoms)) {
    if (!list.length) continue;
    const mesh = new THREE.Mesh(mergeGeometries(list), mats[name]);
    mesh.name = `walls-${name}`;
    mesh.castShadow = !name.endsWith('op');
    mesh.receiveShadow = true;
    group.add(mesh);
    meshes[name] = mesh;
  }
  // the glass balustrades of the links are only 1 m high, so they keep their height in Cutaway
  const isRail = (g) => g.kind === 'balustrade';
  for (const [name, list] of [['glass', scene.glass.filter((g) => !isRail(g))], ['balustrade', scene.glass.filter(isRail)]]) {
    if (!list.length) continue;
    const mesh = new THREE.Mesh(mergeGeometries(list.map((g) => prism(g, frame, g.base || 0, g.height))), mats.glass);
    mesh.name = name;
    mesh.renderOrder = 3;
    group.add(mesh);
    meshes[name] = mesh;
  }

  // Cutaway: walls scale down to CONFIG.cutawayHeight (lintels and the top band hide)
  let current = 1;
  let target = 1;
  const low = CONFIG.cutawayHeight / scene.meta.wallHeight;
  return {
    group,
    meshes,
    setCutaway(on) { target = on ? low : 1; },
    update(dt) {
      if (current === target) return false;
      const step = dt / CONFIG.cutawaySeconds;
      current = target < current ? Math.max(target, current - step) : Math.min(target, current + step);
      for (const [name, m] of Object.entries(meshes)) {
        if (name === 'railing' || name === 'balustrade') continue;
        m.scale.y = current;
      }
      for (const n of ['lintel', 'lintelTop']) if (meshes[n]) meshes[n].visible = current > 0.99;
      return true;
    },
  };
}
