// "Source plan" toggle: the rectified plaque photo (notebook §8) laid over the floor,
// placed with the same px_to_m() as the data, so it reprises the digitizing check.
import * as THREE from 'three';
import { CONFIG } from '../config.js';

// One image per building. On the campus the two photos overlap (each has an empty margin), so each
// shows only the part given by CONFIG.campus.planParts.

export function buildPlans(site, frame, base) {
  const group = new THREE.Group();
  group.name = 'source-plans';
  group.visible = false;
  const parts = site.plans.map((p) => {
    const mesh = buildPlan(p.extent, frame, `${base}${p.image}`, site.campus ? CONFIG.campus.planParts[p.building] : null);
    mesh.userData.building = p.building;
    group.add(mesh);
    return mesh;
  });
  return {
    group,
    parts,
    get visible() { return group.visible; },
    set visible(on) { group.visible = on; },
    setOpacity(o) { for (const m of parts) m.material.opacity = o; },
  };
}

function cropped([minX, minY, maxX, maxY], rects) {
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const pos = []; const uv = []; const idx = [];
  for (const [ax, ay, bx, by] of rects) {
    const x0 = clamp(ax, minX, maxX); const x1 = clamp(bx, minX, maxX);
    const y0 = clamp(ay, minY, maxY); const y1 = clamp(by, minY, maxY);
    if (x1 <= x0 || y1 <= y0) continue;
    const k = pos.length / 3;
    for (const [x, y] of [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) {
      pos.push(x - (minX + maxX) / 2, y - (minY + maxY) / 2, 0);
      uv.push((x - minX) / (maxX - minX), (y - minY) / (maxY - minY));
    }
    idx.push(k, k + 1, k + 2, k, k + 2, k + 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  return g;
}

function buildPlan(extent, frame, url, rects) {
  const [minX, minY, maxX, maxY] = extent;
  const w = maxX - minX;
  const h = maxY - minY;
  const tex = new THREE.TextureLoader().load(url);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mesh = new THREE.Mesh(
    rects ? cropped(extent, rects) : new THREE.PlaneGeometry(w, h),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.85, depthWrite: false }),
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.copy(frame.toThree((minX + maxX) / 2, (minY + maxY) / 2, 0.08));
  mesh.renderOrder = 1;
  mesh.name = 'source-plan';
  return mesh;
}
