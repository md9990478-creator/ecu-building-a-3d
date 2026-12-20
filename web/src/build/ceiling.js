// Ceiling with light panels for Lecture Hall A1 — shown only when you are inside it in walk mode.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { flat, inPolygon } from './geo.js';

export function buildHallCeiling(scene, frame) {
  const hall = scene.spaces.find((s) => s.kind === 'lecture_hall');
  const h = scene.meta.hallWallHeight;
  const group = new THREE.Group();
  group.name = 'hall-ceiling';
  const ceil = new THREE.Mesh(flat(hall, frame, h - 0.02),
    new THREE.MeshStandardMaterial({ color: '#eceae4', roughness: 0.95, side: THREE.DoubleSide }));
  group.add(ceil);

  const panels = [];
  const xs = hall.outer.map((p) => p[0]); const ys = hall.outer.map((p) => p[1]);
  for (let x = Math.min(...xs) + 1.6; x < Math.max(...xs) - 1; x += 2.6) {
    for (let y = Math.min(...ys) + 1.6; y < Math.max(...ys) - 1; y += 2.4) {
      const corners = [[x - 0.7, y - 0.35], [x + 0.7, y - 0.35], [x + 0.7, y + 0.35], [x - 0.7, y + 0.35]];
      if (!corners.every((c) => inPolygon(c, hall))) continue;
      const g = new THREE.PlaneGeometry(1.2, 0.6);
      g.rotateX(Math.PI / 2);                       // facing down
      const p = frame.toThree(x, y, h - 0.04);
      g.translate(p.x, p.y, p.z);
      panels.push(g);
    }
  }
  if (panels.length) {
    group.add(new THREE.Mesh(mergeGeometries(panels), new THREE.MeshBasicMaterial({ color: '#fffaf0', toneMapped: false })));
  }
  group.visible = false;
  return { group, hallName: hall.name };
}
