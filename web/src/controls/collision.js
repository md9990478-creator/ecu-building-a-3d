// 2D collision in DATA meters: a circle (the player) against wall footprints, glazing,
// railings and the footprints of big furniture (tables, stalls, racks, stair flights...).
// Movement is sub-stepped and resolved by pushing the circle out of every segment, which
// makes the player slide along walls instead of stopping dead. A final crossing test
// guarantees the centre can never jump through a wall.
import { inPolygon } from '../build/geo.js';

const CELL = 2.0;

function cross(ax, ay, bx, by, cx, cy, dx, dy) {
  // proper intersection of segments AB and CD
  const d1 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx);
  const d2 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx);
  const d3 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
  const d4 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax);
  return ((d1 > 0) !== (d2 > 0)) && ((d3 > 0) !== (d4 > 0));
}

export function footprintCorners(it, t) {
  const [w, d] = it.size || [t.w, t.d];
  const c = Math.cos(it.rot);
  const s = Math.sin(it.rot);
  return [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]]
    .map(([x, y]) => [it.pos[0] + x * c - y * s, it.pos[1] + x * s + y * c]);
}

// barriers: extra line segments [[x, y], [x, y]] nobody can cross (the campus closes the exits: the
// ground outside is one floor below)
export function buildCollider(scene, radius, barriers = []) {
  const segs = [];               // flat: ax, ay, bx, by
  const addRing = (ring) => {
    for (let i = 0; i < ring.length; i++) {
      const a = ring[i];
      const b = ring[(i + 1) % ring.length];
      segs.push(a[0], a[1], b[0], b[1]);
    }
  };
  for (const [a, b] of barriers) segs.push(a[0], a[1], b[0], b[1]);
  for (const w of scene.walls) {
    if (w.base > 1.0) continue;                 // lintels are above head height... of the collision circle
    addRing(w.outer);
    (w.holes || []).forEach(addRing);
  }
  for (const g of scene.glass) { addRing(g.outer); (g.holes || []).forEach(addRing); }
  const blockers = [];
  for (const it of scene.furniture) {
    const t = scene.furnitureTypes[it.type];
    if (!t.collide) continue;
    const ring = footprintCorners(it, t);
    blockers.push(ring);
    addRing(ring);
  }

  // uniform grid of segment indices
  const grid = new Map();
  const n = segs.length / 4;
  for (let i = 0; i < n; i++) {
    const ax = segs[i * 4]; const ay = segs[i * 4 + 1]; const bx = segs[i * 4 + 2]; const by = segs[i * 4 + 3];
    const x0 = Math.floor(Math.min(ax, bx) / CELL); const x1 = Math.floor(Math.max(ax, bx) / CELL);
    const y0 = Math.floor(Math.min(ay, by) / CELL); const y1 = Math.floor(Math.max(ay, by) / CELL);
    for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
      const k = `${x},${y}`;
      if (!grid.has(k)) grid.set(k, []);
      grid.get(k).push(i);
    }
  }
  const near = (x, y, r) => {
    const out = new Set();
    for (let gx = Math.floor((x - r) / CELL); gx <= Math.floor((x + r) / CELL); gx++) {
      for (let gy = Math.floor((y - r) / CELL); gy <= Math.floor((y + r) / CELL); gy++) {
        const list = grid.get(`${gx},${gy}`);
        if (list) for (const i of list) out.add(i);
      }
    }
    return out;
  };

  // solid regions (wall footprints + blockers): the centre must never be inside one
  const solids = scene.walls.filter((w) => w.base <= 1.0).concat(scene.glass).concat(blockers.map((r) => ({ outer: r, holes: [] })));
  const insideSolid = (x, y) => solids.some((p) => inPolygon([x, y], p));

  function clearance(x, y, r = radius) {
    let best = Infinity;
    for (const i of near(x, y, r + 0.5)) {
      const ax = segs[i * 4]; const ay = segs[i * 4 + 1];
      const dx = segs[i * 4 + 2] - ax; const dy = segs[i * 4 + 3] - ay;
      const L2 = dx * dx + dy * dy || 1e-12;
      const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / L2));
      best = Math.min(best, Math.hypot(x - ax - t * dx, y - ay - t * dy));
    }
    return best;
  }

  function resolve(x, y, r = radius) {
    for (let iter = 0; iter < 4; iter++) {
      let moved = false;
      for (const i of near(x, y, r)) {
        const ax = segs[i * 4]; const ay = segs[i * 4 + 1];
        const dx = segs[i * 4 + 2] - ax; const dy = segs[i * 4 + 3] - ay;
        const L2 = dx * dx + dy * dy || 1e-12;
        const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / L2));
        const qx = ax + t * dx; const qy = ay + t * dy;
        const ex = x - qx; const ey = y - qy;
        const dist = Math.hypot(ex, ey);
        if (dist < r && dist > 1e-9) {
          const push = (r - dist) + 1e-4;
          x += (ex / dist) * push;
          y += (ey / dist) * push;
          moved = true;
        }
      }
      if (!moved) break;
    }
    return [x, y];
  }

  function crosses(x0, y0, x1, y1) {
    const r = Math.hypot(x1 - x0, y1 - y0) / 2 + 0.01;
    for (const i of near((x0 + x1) / 2, (y0 + y1) / 2, r)) {
      if (cross(x0, y0, x1, y1, segs[i * 4], segs[i * 4 + 1], segs[i * 4 + 2], segs[i * 4 + 3])) return true;
    }
    return false;
  }

  // Move from p by (dx, dy). Sub-steps of at most 0.1 m (a third of the radius).
  function move(p, dx, dy, r = radius) {
    const len = Math.hypot(dx, dy);
    const n = Math.max(1, Math.ceil(len / 0.1));
    let [x, y] = p;
    for (let k = 0; k < n; k++) {
      const [nx, ny] = resolve(x + dx / n, y + dy / n, r);
      if (crosses(x, y, nx, ny) || insideSolid(nx, ny)) break;   // never through a wall
      x = nx; y = ny;
    }
    return [x, y];
  }

  // floor height under a point: tiers / stage of the lecture hall, else the floor
  const tiers = scene.tiers.map((t) => {
    const xs = t.outer.map((p) => p[0]); const ys = t.outer.map((p) => p[1]);
    return { t, bb: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
  });
  function floorAt(x, y) {
    let z = 0;
    for (const { t, bb } of tiers) {
      if (x < bb[0] || x > bb[2] || y < bb[1] || y > bb[3]) continue;
      if (t.z > z && inPolygon([x, y], t)) z = t.z;
    }
    return z;
  }

  return { segs, move, resolve, crosses, clearance, insideSolid, floorAt, radius };
}
