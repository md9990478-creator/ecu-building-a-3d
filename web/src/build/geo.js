// Data meters (X east, Y north) <-> three.js (x, y up, z south).
// three.x = X - cx, three.z = -(Y - cy), three.y = height.
import * as THREE from 'three';

export function makeFrame(scene) {
  const [minX, minY, maxX, maxY] = scene.meta.outlineBounds;
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  return {
    cx, cy,
    toThree: (X, Y, h = 0) => new THREE.Vector3(X - cx, h, -(Y - cy)),
    toData: (v) => [v.x + cx, -v.z + cy],
    size: [maxX - minX, maxY - minY],
  };
}

// Shape in "shape space" (X - cx, Y - cy). After rotateX(-PI/2) shape y maps to -z,
// which is exactly the three.js mapping above.
export function shapeOf(poly, frame) {
  const pts = poly.outer.map(([x, y]) => new THREE.Vector2(x - frame.cx, y - frame.cy));
  const shape = new THREE.Shape(pts);
  for (const hole of poly.holes || []) {
    shape.holes.push(new THREE.Path(hole.map(([x, y]) => new THREE.Vector2(x - frame.cx, y - frame.cy))));
  }
  return shape;
}

// Prism from z0 to z1 (three.js y), footprint = polygon.
export function prism(poly, frame, z0, z1) {
  const g = new THREE.ExtrudeGeometry(shapeOf(poly, frame), { depth: z1 - z0, bevelEnabled: false });
  g.rotateX(-Math.PI / 2);
  g.translate(0, z0, 0);
  return g;
}

// Flat polygon at height h, facing up.
export function flat(poly, frame, h) {
  const g = new THREE.ShapeGeometry(shapeOf(poly, frame));
  g.rotateX(-Math.PI / 2);
  g.translate(0, h, 0);
  return g;
}

// Point-in-polygon (ray casting) in data meters, holes respected.
export function inPolygon([x, y], poly) {
  const inRing = (ring) => {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  };
  return inRing(poly.outer) && !(poly.holes || []).some(inRing);
}
