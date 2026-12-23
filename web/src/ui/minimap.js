// Minimap: the floor plan drawn from scene.spaces on a small canvas, with the player (dot + view
// cone) in walk mode, the active route, and click-to-teleport.
import { CONFIG } from '../config.js';
import { dataColorOf } from '../build/floors.js';

export function createMinimap(scene, site, { onClick }) {
  const canvas = document.getElementById('minimap');
  const ctx = canvas.getContext('2d');
  const [minX, minY, maxX, maxY] = scene.meta.bounds;
  const pad = 0.8;
  const W = maxX - minX + 2 * pad;
  const H = maxY - minY + 2 * pad;
  let scale = 1; let cssW = 0; let cssH = 0;

  function resize() {
    cssW = canvas.clientWidth;
    cssH = Math.round(cssW * (H / W));
    canvas.style.height = `${cssH}px`;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    scale = (cssW / W) * dpr;
  }
  const px = (x, y) => [(x - minX + pad) * scale, (maxY + pad - y) * scale];
  const toData = (cx, cy) => [cx / (cssW / W) + minX - pad, maxY + pad - cy / (cssW / W)];

  function poly(ring) {
    ring.forEach(([x, y], i) => { const [a, b] = px(x, y); if (i) ctx.lineTo(a, b); else ctx.moveTo(a, b); });
    ctx.closePath();
  }

  let base = null;
  function drawBase() {
    const off = document.createElement('canvas');
    off.width = canvas.width; off.height = canvas.height;
    const g = ctx;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (const s of scene.spaces) {
      g.beginPath(); poly(s.outer);
      g.fillStyle = site.isLink(s) ? CONFIG.campus.linkColor : site.isCirculation(s) ? '#f3f2ee' : dataColorOf(s);
      g.fill();
    }
    g.beginPath(); [scene.meta.outline, ...(scene.meta.outlineHoles || [])].forEach(poly);
    g.strokeStyle = '#3d3d3a'; g.lineWidth = 1.2 * (scale / 4); g.stroke();
    for (const s of scene.spaces.filter((x) => !site.isCirculation(x))) {
      g.beginPath(); poly(s.outer);
      g.strokeStyle = 'rgba(60,60,58,0.55)'; g.lineWidth = 0.6 * (scale / 4); g.stroke();
    }
    if (site.campus) {                        // which building is which
      g.textAlign = 'center'; g.textBaseline = 'middle';
      for (const b of site.buildings) {
        const hall = scene.spaces.find((x) => x.name === b.hall);
        const [x, y] = px(...hall.label);
        g.font = `700 ${Math.round(9 * scale)}px system-ui, "Segoe UI", sans-serif`;
        g.fillStyle = 'rgba(31,35,40,0.55)'; g.fillText(b.id, x, y + scale * 0.5);
      }
    }
    off.getContext('2d').drawImage(canvas, 0, 0);
    base = off;
  }

  let routePts = null; let routeColor = CONFIG.route.colors.exit;
  let player = null;
  let pending = null;
  let lastDraw = 0;
  function draw() {
    if (!base) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(base, 0, 0);
    if (routePts) {
      ctx.beginPath();
      routePts.forEach(([x, y], i) => { const [a, b] = px(x, y); if (i) ctx.lineTo(a, b); else ctx.moveTo(a, b); });
      ctx.strokeStyle = routeColor; ctx.lineWidth = 2.2 * (scale / 4); ctx.lineJoin = 'round'; ctx.stroke();
      const [ex, ey] = px(...routePts.at(-1));
      ctx.beginPath(); ctx.arc(ex, ey, 3 * (scale / 4), 0, Math.PI * 2); ctx.fillStyle = routeColor; ctx.fill();
    }
    if (player) {
      const [x, y] = px(...player.pos);
      const r = 14 * (scale / 4);
      ctx.beginPath(); ctx.moveTo(x, y);
      ctx.arc(x, y, r, -player.heading - 0.5, -player.heading + 0.5);
      ctx.closePath();
      ctx.fillStyle = 'rgba(28,92,171,0.28)'; ctx.fill();
      ctx.beginPath(); ctx.arc(x, y, 3.2 * (scale / 4), 0, Math.PI * 2);
      ctx.fillStyle = '#1c5cab'; ctx.fill(); ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.2 * (scale / 4); ctx.stroke();
    }
  }

  canvas.addEventListener('click', (e) => {
    const r = canvas.getBoundingClientRect();
    onClick(toData(e.clientX - r.left, e.clientY - r.top));
  });
  const relayout = () => { resize(); drawBase(); draw(); };
  window.addEventListener('resize', relayout);
  relayout();

  return {
    setRoute(points, color) { routePts = points; routeColor = color || routeColor; draw(); },
    // heading: angle of the view direction in data coords (atan2(dy, dx))
    setPlayer(p) {
      // redraw at most ~15 times a second, and only when the player moved or turned
      const now = performance.now();
      const same = p && player && Math.hypot(p.pos[0] - player.pos[0], p.pos[1] - player.pos[1]) < 0.02
        && Math.abs(p.heading - player.heading) < 0.01;
      if (p && (same || now - lastDraw < 66)) { if (!same) pending = p; return; }
      player = p ? { pos: [...p.pos], heading: p.heading } : null;
      pending = null;
      lastDraw = now;
      draw();
    },
    toData,
    redraw: draw,
  };
}
