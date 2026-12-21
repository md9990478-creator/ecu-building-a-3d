// Exports the generated furniture, signs and murals as a GLB for the Blender film (video/).
// One node per furniture item ("F_<index>_<type>"), so Blender can animate each piece.
// Loaded on demand only (window.__app.exportFurnitureGLB()), never part of the normal page load.
import * as THREE from 'three';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { CATALOG } from '../furniture/catalog.js';

const GEO = {
  box: new THREE.BoxGeometry(1, 1, 1),
  cyl: new THREE.CylinderGeometry(1, 1, 1, 24),
  rod: new THREE.CylinderGeometry(1, 1, 1, 12),
  sph: new THREE.IcosahedronGeometry(1, 3),
  cone: new THREE.ConeGeometry(1, 1, 24),
};
const UP = new THREE.Vector3(0, 1, 0);

export async function exportFurnitureGLB(app) {
  const { data, frame, scene } = app;
  const root = new THREE.Group();
  root.name = 'export';
  const mats = new Map();
  const mat = (color, kind) => {
    const key = `${color}|${kind}`;
    if (!mats.has(key)) {
      const m = new THREE.MeshStandardMaterial({ color, roughness: kind === 'metal' ? 0.3 : 0.7, metalness: kind === 'metal' ? 0.7 : 0 });
      if (kind === 'glow') { m.emissive = new THREE.Color(color); m.emissiveIntensity = 3; }
      m.name = `${kind}_${color.replace('#', '')}`;
      mats.set(key, m);
    }
    return mats.get(key);
  };
  const furniture = new THREE.Group();
  furniture.name = 'furniture';
  root.add(furniture);
  data.furniture.forEach((it, i) => {
    const build = CATALOG[it.type];
    if (!build) return;
    const t = data.furnitureTypes[it.type];
    const size = it.size || [t.w, t.d, t.h];
    const g = new THREE.Group();
    g.name = `F_${i}_${it.type}`;
    g.position.copy(frame.toThree(it.pos[0], it.pos[1], it.z + 0.05));
    g.quaternion.setFromAxisAngle(UP, it.rot);
    g.userData = { type: it.type, space: it.space, x: it.pos[0], y: it.pos[1] };
    for (const part of build(size, it, data.meta.wallHeight)) {
      let mesh;
      if (part.rod) {
        const a = new THREE.Vector3(...part.rod[0]); const b = new THREE.Vector3(...part.rod[1]);
        const dir = b.clone().sub(a); const len = dir.length();
        if (len < 1e-4) continue;
        mesh = new THREE.Mesh(GEO.rod, mat(part.c, part.m));
        mesh.position.copy(a).add(b).multiplyScalar(0.5);
        mesh.quaternion.setFromUnitVectors(UP, dir.normalize());
        mesh.scale.set(part.rad, len, part.rad);
      } else {
        mesh = new THREE.Mesh(GEO[part.s], mat(part.c, part.m));
        mesh.position.set(...part.p);
        if (part.r) mesh.rotation.set(...part.r);
        mesh.scale.set(...part.d);
      }
      g.add(mesh);
    }
    furniture.add(g);
  });
  // text signs (one atlas mesh) and the ink-wash mural(s)
  const signs = scene.getObjectByName('signs');
  if (signs) {
    const s = new THREE.Group();
    s.name = 'signs';
    for (const c of signs.children) if (c.isMesh) s.add(c.clone());
    const atlas = new THREE.Mesh(signs.geometry, signs.material);
    atlas.name = 'sign_atlas';
    atlas.position.copy(signs.position);
    s.add(atlas);
    root.add(s);
  }
  const murals = scene.getObjectByName('murals');
  if (murals) { const m = murals.clone(); m.position.y += 0.05; root.add(m); }

  const exporter = new GLTFExporter();
  const glb = await exporter.parseAsync(root, { binary: true, onlyVisible: false, maxTextureSize: 2048 });
  return new Uint8Array(glb);
}
