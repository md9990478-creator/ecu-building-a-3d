// Animated route: a ribbon a few cm above the floor with chevrons flowing toward the destination,
// plus a pulsing ring at the end. Follows the tiers of the lecture hall.
import * as THREE from 'three';
import { CONFIG } from '../config.js';

function chevronTexture() {
  const c = document.createElement('canvas');
  c.width = 128; c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = '#000000';                 // alphaMap: black = transparent
  g.fillRect(0, 0, 128, 64);
  g.fillStyle = '#ffffff';
  g.beginPath();                         // a chevron pointing toward +u
  g.moveTo(34, 8); g.lineTo(78, 32); g.lineTo(34, 56); g.lineTo(52, 56); g.lineTo(96, 32); g.lineTo(52, 8);
  g.closePath();
  g.fill();
  const t = new THREE.CanvasTexture(c);
  t.wrapS = THREE.RepeatWrapping;
  return t;
}

function resample(points, step) {
  const out = [points[0]];
  for (let i = 1; i < points.length; i++) {
    const [ax, ay] = points[i - 1]; const [bx, by] = points[i];
    const L = Math.hypot(bx - ax, by - ay);
    const n = Math.max(1, Math.ceil(L / step));
    for (let k = 1; k <= n; k++) out.push([ax + ((bx - ax) * k) / n, ay + ((by - ay) * k) / n]);
  }
  return out;
}

export function createRouteView(frame, floorAt) {
  const R = CONFIG.route;
  const group = new THREE.Group();
  group.name = 'route';
  const tex = chevronTexture();
  const mat = new THREE.MeshBasicMaterial({
    color: R.colors.exit, alphaMap: tex, transparent: true, opacity: 0.95, depthWrite: false,
    side: THREE.DoubleSide, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2,
  });
  const band = new THREE.MeshBasicMaterial({
    color: R.colors.exit, transparent: true, opacity: 0.28, depthWrite: false, side: THREE.DoubleSide, toneMapped: false,
  });
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.35, 0.55, 40),
    new THREE.MeshBasicMaterial({ color: R.colors.exit, transparent: true, depthWrite: false, side: THREE.DoubleSide, toneMapped: false }));
  ring.rotation.x = -Math.PI / 2;
  const startDot = new THREE.Mesh(new THREE.CircleGeometry(0.22, 24), ring.material);
  startDot.rotation.x = -Math.PI / 2;
  let ribbon = null;
  let glow = null;
  let t = 0;
  let current = null;

  const y = (x, yy, lift) => floorAt(x, yy) + CONFIG.floorThickness + lift;

  function strip(pts, width, lift) {
    const pos = []; const uv = []; const idx = [];
    let u = 0;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      const a = pts[Math.max(0, i - 1)]; const b = pts[Math.min(pts.length - 1, i + 1)];
      let tx = b[0] - a[0]; let ty = b[1] - a[1];
      const tl = Math.hypot(tx, ty) || 1; tx /= tl; ty /= tl;
      const nx = -ty; const ny = tx;
      if (i > 0) u += Math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]);
      const h = y(p[0], p[1], lift);
      for (const s of [1, -1]) {
        const v = frame.toThree(p[0] + nx * s * width / 2, p[1] + ny * s * width / 2, h);
        pos.push(v.x, v.y, v.z);
        uv.push(u / R.chevronSpacing, s > 0 ? 1 : 0);
      }
      if (i > 0) { const k = i * 2; idx.push(k - 2, k - 1, k, k - 1, k + 1, k); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    return g;
  }

  return {
    group,
    get route() { return current; },
    show(route, kind = 'exit') {
      this.clear();
      current = route;
      const color = R.colors[kind] || R.colors.exit;
      mat.color.set(color); band.color.set(color); ring.material.color.set(color);
      const pts = resample(route.points, 0.25);
      ribbon = new THREE.Mesh(strip(pts, R.width, R.lift + 0.01), mat);
      glow = new THREE.Mesh(strip(pts, R.width * 1.9, R.lift), band);
      ribbon.renderOrder = 6; glow.renderOrder = 5;
      const end = route.points.at(-1); const st = route.points[0];
      ring.position.copy(frame.toThree(end[0], end[1], y(end[0], end[1], R.lift + 0.02)));
      startDot.position.copy(frame.toThree(st[0], st[1], y(st[0], st[1], R.lift + 0.02)));
      group.add(glow, ribbon, ring, startDot);
    },
    clear() {
      for (const m of [ribbon, glow]) if (m) { m.geometry.dispose(); group.remove(m); }
      group.remove(ring, startDot);
      ribbon = glow = null;
      current = null;
    },
    update(dt) {
      if (!ribbon) return;
      t += dt;
      tex.offset.x = -t * R.flowSpeed / R.chevronSpacing;
      const s = 1 + 0.25 * Math.sin(t * 4);
      ring.scale.set(s, s, s);
    },
  };
}
