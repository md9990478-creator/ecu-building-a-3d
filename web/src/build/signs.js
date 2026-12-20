// Text signs (room numbers, EXIT, wayfinding, DANGER, floor "1"): one texture atlas and
// one merged mesh, so all signs cost a single draw call.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { CONFIG } from '../config.js';

const CELL_W = 512;
const CELL_H = 128;
const COLS = 4;

function drawCell(ctx, x0, y0, wPx, text, style) {
  const st = CONFIG.signStyles[style] || CONFIG.signStyles.room;
  ctx.fillStyle = st.bg;
  ctx.fillRect(x0, y0, wPx, CELL_H);
  ctx.fillStyle = st.fg;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  let size = style === 'floor' ? 104 : 72;
  const font = (s) => `${style === 'room' ? 600 : 700} ${s}px system-ui, "Segoe UI", Roboto, sans-serif`;
  ctx.font = font(size);
  while (ctx.measureText(text).width > wPx - 24 && size > 18) ctx.font = font((size -= 4));
  ctx.fillText(text, x0 + wPx / 2, y0 + CELL_H / 2 + 4);
}

export function buildSigns(scene, frame) {
  const signs = scene.furniture.filter((f) => f.text);
  const rows = Math.ceil(signs.length / COLS);
  const canvas = document.createElement('canvas');
  canvas.width = CELL_W * COLS;
  canvas.height = THREE.MathUtils.ceilPowerOfTwo(Math.max(1, rows) * CELL_H);
  const ctx = canvas.getContext('2d');

  const geoms = [];
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const UP = new THREE.Vector3(0, 1, 0);
  signs.forEach((it, i) => {
    const [w, d, h] = it.size;
    const col = i % COLS;
    const row = Math.floor(i / COLS);
    const wPx = Math.min(CELL_W, Math.round(CELL_H * (w / h)));
    const x0 = col * CELL_W;
    const y0 = row * CELL_H;
    drawCell(ctx, x0, y0, wPx, it.text, it.style);
    const u0 = x0 / canvas.width;
    const u1 = (x0 + wPx) / canvas.width;
    const v1 = 1 - y0 / canvas.height;
    const v0 = 1 - (y0 + CELL_H) / canvas.height;

    m.compose(frame.toThree(it.pos[0], it.pos[1], it.z), q.setFromAxisAngle(UP, it.rot), new THREE.Vector3(1, 1, 1));
    const faces = [{ ry: Math.PI, z: -d / 2 - 0.002 }];            // front faces local -z
    if (it.double) faces.push({ ry: 0, z: d / 2 + 0.002 });
    for (const f of faces) {
      const g = new THREE.PlaneGeometry(w, h);
      const uv = g.attributes.uv;
      for (let k = 0; k < uv.count; k++) {
        uv.setXY(k, uv.getX(k) ? u1 : u0, uv.getY(k) ? v1 : v0);
      }
      g.rotateY(f.ry);
      g.translate(0, h / 2, f.z);
      g.applyMatrix4(m);
      geoms.push(g);
    }
  });

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  const mesh = new THREE.Mesh(
    geoms.length ? mergeGeometries(geoms) : new THREE.BufferGeometry(),
    new THREE.MeshBasicMaterial({ map: tex, toneMapped: false }),
  );
  mesh.name = 'signs';
  return mesh;
}
