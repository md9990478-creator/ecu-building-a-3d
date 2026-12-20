// Original ink-wash mural (procedural, no image files): misty mountain ridges, a wall winding over
// them, a red sun, pines, flying birds and a red seal. Drawn once into a canvas texture.
import * as THREE from 'three';

function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

function ridge(r, W, H, base, amp, rough) {
  const pts = [];
  let y = base;
  for (let x = 0; x <= W; x += W / 160) {
    y = base + Math.sin(x / W * Math.PI * (1.2 + r())) * amp * 0.5 + (r() - 0.5) * rough;
    pts.push([x, Math.min(H, y)]);
  }
  // smooth
  for (let k = 0; k < 3; k++) for (let i = 1; i < pts.length - 1; i++) pts[i][1] = (pts[i - 1][1] + pts[i][1] * 2 + pts[i + 1][1]) / 4;
  return pts;
}

export function paintMural(W = 2048, H = 580, seed = 8) {
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const g = c.getContext('2d');
  const r = rng(seed);
  // rice paper
  const paper = g.createLinearGradient(0, 0, 0, H);
  paper.addColorStop(0, '#f3ead6'); paper.addColorStop(1, '#e8dcc2');
  g.fillStyle = paper; g.fillRect(0, 0, W, H);
  for (let i = 0; i < 9000; i++) { g.fillStyle = `rgba(120,100,70,${r() * 0.05})`; g.fillRect(r() * W, r() * H, 1.5, 1.5); }
  // red sun
  g.fillStyle = 'rgba(196,22,28,0.85)';
  g.beginPath(); g.arc(W * 0.72, H * 0.27, H * 0.11, 0, Math.PI * 2); g.fill();
  // mountain layers, far (light) to near (dark), with mist between them
  const layers = [[0.42, 0.18, '#b9b8b0', 0.55], [0.55, 0.22, '#8f8f88', 0.7], [0.7, 0.2, '#5c5d58', 0.82], [0.86, 0.14, '#2b2c2a', 0.95]];
  let wallRidge = null;
  layers.forEach(([base, amp, col, alpha], li) => {
    const pts = ridge(r, W, H, H * base, H * amp, H * 0.05);
    if (li === 2) wallRidge = pts;
    const grad = g.createLinearGradient(0, H * (base - amp), 0, H);
    grad.addColorStop(0, col); grad.addColorStop(1, 'rgba(243,234,214,0)');
    g.globalAlpha = alpha;
    g.fillStyle = grad;
    g.beginPath(); g.moveTo(0, H);
    for (const [x, y] of pts) g.lineTo(x, y);
    g.lineTo(W, H); g.closePath(); g.fill();
    g.globalAlpha = 1;
    // mist band
    const mist = g.createLinearGradient(0, H * base, 0, H * (base + 0.12));
    mist.addColorStop(0, 'rgba(243,234,214,0)'); mist.addColorStop(0.5, 'rgba(243,234,214,0.55)'); mist.addColorStop(1, 'rgba(243,234,214,0)');
    g.fillStyle = mist; g.fillRect(0, H * base, W, H * 0.12);
  });
  // a wall winding over the third ridge, with crenellations and watchtowers
  g.strokeStyle = '#2a2420'; g.fillStyle = '#2a2420'; g.lineWidth = 5;
  g.beginPath();
  wallRidge.forEach(([x, y], i) => { const yy = y - 6; if (i) g.lineTo(x, yy); else g.moveTo(x, yy); });
  g.stroke();
  for (let i = 0; i < wallRidge.length; i += 2) { const [x, y] = wallRidge[i]; g.fillRect(x - 3, y - 16, 6, 9); }
  for (const f of [0.12, 0.38, 0.6, 0.88]) {
    const [x, y] = wallRidge[Math.floor(f * (wallRidge.length - 1))];
    g.fillRect(x - 14, y - 40, 28, 34);
    g.beginPath(); g.moveTo(x - 20, y - 40); g.lineTo(x, y - 54); g.lineTo(x + 20, y - 40); g.fill();
  }
  // pine branch from the left edge
  g.strokeStyle = '#1e1a16'; g.lineWidth = 9; g.lineCap = 'round';
  g.beginPath(); g.moveTo(0, H * 0.18); g.bezierCurveTo(W * 0.08, H * 0.12, W * 0.14, H * 0.22, W * 0.2, H * 0.17); g.stroke();
  for (let i = 0; i < 70; i++) {
    const t = r(); const x = t * W * 0.2; const y = H * (0.18 - 0.03 * Math.sin(t * Math.PI)) + (r() - 0.5) * 20;
    g.strokeStyle = `rgba(30,60,40,${0.5 + r() * 0.4})`; g.lineWidth = 2;
    for (let k = 0; k < 7; k++) { const a = (k / 7) * Math.PI * 2; g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * 18, y + Math.sin(a) * 12); g.stroke(); }
  }
  // birds
  g.strokeStyle = '#2a2420'; g.lineWidth = 3;
  for (let i = 0; i < 7; i++) {
    const x = W * (0.45 + r() * 0.2); const y = H * (0.12 + r() * 0.15); const s = 10 + r() * 8;
    g.beginPath(); g.moveTo(x - s, y); g.quadraticCurveTo(x - s / 2, y - s / 2, x, y); g.quadraticCurveTo(x + s / 2, y - s / 2, x + s, y); g.stroke();
  }
  // red seal (abstract, no text)
  const sx = W * 0.93; const sy = H * 0.72;
  g.fillStyle = '#b3122e'; g.fillRect(sx, sy, 56, 56);
  g.strokeStyle = '#f3ead6'; g.lineWidth = 4; g.strokeRect(sx + 7, sy + 7, 42, 42);
  g.fillStyle = '#f3ead6'; g.fillRect(sx + 16, sy + 16, 10, 24); g.fillRect(sx + 30, sy + 16, 10, 10); g.fillRect(sx + 30, sy + 30, 10, 10);
  return c;
}

export function buildMurals(scene, frame) {
  const group = new THREE.Group();
  group.name = 'murals';
  const up = new THREE.Vector3(0, 1, 0);
  for (const it of scene.furniture.filter((f) => f.type === 'mural')) {
    const [w, d, h] = it.size;
    const tex = new THREE.CanvasTexture(paintMural());
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    const g = new THREE.PlaneGeometry(w, h);
    g.rotateY(Math.PI);                         // face local -z (the item's front)
    g.translate(0, h / 2, -d / 2 - 0.004);
    const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: tex, roughness: 0.9 }));
    mesh.position.copy(frame.toThree(it.pos[0], it.pos[1], it.z));
    mesh.quaternion.setFromAxisAngle(up, it.rot);
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  return group;
}
