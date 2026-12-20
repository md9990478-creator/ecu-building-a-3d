// Small procedural floor textures (canvas), so the app needs no image files.
// Each texture covers `meters` x `meters` of floor; UVs of floors are in meters.
import * as THREE from 'three';

function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

function canvas(size, draw) {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  draw(c.getContext('2d'), size);
  return c;
}

function noise(ctx, size, amount, rand) {
  const img = ctx.getImageData(0, 0, size, size);
  for (let i = 0; i < img.data.length; i += 4) {
    const n = (rand() - 0.5) * amount;
    img.data[i] += n; img.data[i + 1] += n; img.data[i + 2] += n;
  }
  ctx.putImageData(img, 0, 0);
}

const painters = {
  wood: { meters: 2.4, draw(ctx, s) {
    const r = rng(7);
    const rows = 12;
    const h = s / rows;
    for (let i = 0; i < rows; i++) {
      let x = -r() * s;
      while (x < s) {
        const w = s * (0.35 + r() * 0.3);
        const l = 70 + r() * 8;
        ctx.fillStyle = `hsl(${32 + r() * 6}, ${38 + r() * 10}%, ${l}%)`;
        ctx.fillRect(x, i * h, w, h);
        ctx.fillStyle = 'rgba(90,60,30,0.25)';
        ctx.fillRect(x, i * h, 1.5, h);
        x += w;
      }
      ctx.fillStyle = 'rgba(90,60,30,0.3)';
      ctx.fillRect(0, i * h, s, 1.2);
    }
    noise(ctx, s, 10, r);
  } },
  stone: { meters: 1.8, draw(ctx, s) {
    const r = rng(3);
    const n = 3;
    const t = s / n;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      ctx.fillStyle = `hsl(40, 6%, ${86 + r() * 5}%)`;
      ctx.fillRect(i * t, j * t, t, t);
    }
    noise(ctx, s, 9, r);
    ctx.strokeStyle = 'rgba(120,115,105,0.35)';
    ctx.lineWidth = 1.5;
    for (let i = 0; i <= n; i++) {
      ctx.beginPath(); ctx.moveTo(i * t, 0); ctx.lineTo(i * t, s); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, i * t); ctx.lineTo(s, i * t); ctx.stroke();
    }
  } },
  tiles: { meters: 1.2, draw(ctx, s) {
    const r = rng(5);
    ctx.fillStyle = '#eef0f0'; ctx.fillRect(0, 0, s, s);
    noise(ctx, s, 6, r);
    ctx.strokeStyle = 'rgba(150,160,165,0.7)';
    ctx.lineWidth = 2;
    const n = 4;
    for (let i = 0; i <= n; i++) {
      const p = (i * s) / n;
      ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, s); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(s, p); ctx.stroke();
    }
  } },
  grass: { meters: 3, draw(ctx, s) {
    const r = rng(11);
    ctx.fillStyle = '#8fbf6a'; ctx.fillRect(0, 0, s, s);
    for (let i = 0; i < 2500; i++) {
      ctx.fillStyle = `hsla(${88 + r() * 20}, 40%, ${38 + r() * 22}%, 0.5)`;
      ctx.fillRect(r() * s, r() * s, 1.5, 3);
    }
  } },
  concrete: { meters: 2, draw(ctx, s) {
    const r = rng(13);
    ctx.fillStyle = '#c8c6c1'; ctx.fillRect(0, 0, s, s);
    noise(ctx, s, 14, r);
  } },
  carpet: { meters: 1.5, draw(ctx, s) {
    const r = rng(23);
    ctx.fillStyle = '#5a6577'; ctx.fillRect(0, 0, s, s);
    noise(ctx, s, 22, r);
    ctx.strokeStyle = 'rgba(30,36,46,0.25)';
    for (let i = 0; i < s; i += 8) { ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(s, i); ctx.stroke(); }
  } },
  vinyl: { meters: 2, draw(ctx, s) {
    const r = rng(17);
    ctx.fillStyle = '#c9ccce'; ctx.fillRect(0, 0, s, s);
    for (let i = 0; i < 600; i++) {
      ctx.fillStyle = `rgba(${r() > 0.5 ? 255 : 90},${r() > 0.5 ? 255 : 90},${r() > 0.5 ? 255 : 90},0.12)`;
      ctx.fillRect(r() * s, r() * s, 2, 2);
    }
  } },
};

export function floorTexture(name, renderer) {
  const p = painters[name];
  const tex = new THREE.CanvasTexture(canvas(256, p.draw));
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(1 / p.meters, 1 / p.meters);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return tex;
}
