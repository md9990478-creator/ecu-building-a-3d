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
  // wood: planks of slightly different tone, each with its own grain lines
  wood: { meters: 2.4, draw(ctx, s) {
    const r = rng(7);
    const rows = 12;
    const h = s / rows;
    for (let i = 0; i < rows; i++) {
      let x = -r() * s;
      while (x < s) {
        const w = s * (0.35 + r() * 0.3);
        const hue = 29 + r() * 8;
        ctx.fillStyle = `hsl(${hue}, ${42 + r() * 12}%, ${60 + r() * 12}%)`;
        ctx.fillRect(x, i * h, w, h);
        ctx.save();
        ctx.beginPath(); ctx.rect(x, i * h, w, h); ctx.clip();
        for (let g = 0; g < 9; g++) {
          const y = i * h + r() * h;
          ctx.strokeStyle = `hsla(${hue - 6}, 45%, ${28 + r() * 20}%, ${0.12 + r() * 0.18})`;
          ctx.lineWidth = 0.6 + r() * 1.4;
          ctx.beginPath(); ctx.moveTo(x, y);
          ctx.bezierCurveTo(x + w * 0.3, y + (r() - 0.5) * 7, x + w * 0.7, y + (r() - 0.5) * 7, x + w, y + (r() - 0.5) * 4);
          ctx.stroke();
        }
        ctx.restore();
        ctx.fillStyle = 'rgba(70,45,20,0.4)';
        ctx.fillRect(x, i * h, 2.5, h);
        x += w;
      }
      ctx.fillStyle = 'rgba(70,45,20,0.45)';
      ctx.fillRect(0, i * h, s, 2);
    }
    noise(ctx, s, 9, r);
  } },
  // polished terrazzo: warm tiles with small stone chips and thin joints
  stone: { meters: 1.8, draw(ctx, s) {
    const r = rng(3);
    const n = 3;
    const t = s / n;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      ctx.fillStyle = `hsl(36, ${14 + r() * 5}%, ${78 + r() * 5}%)`;
      ctx.fillRect(i * t, j * t, t, t);
    }
    const chips = ['#8c2f2a', '#b08d4a', '#6f6a63', '#f7f2e8', '#9a9286'];
    for (let i = 0; i < 2600; i++) {
      ctx.globalAlpha = 0.25 + r() * 0.4;
      ctx.fillStyle = chips[Math.floor(r() * chips.length)];
      ctx.beginPath(); ctx.ellipse(r() * s, r() * s, 0.8 + r() * 2.6, 0.6 + r() * 1.8, r() * 3.14, 0, 6.29); ctx.fill();
    }
    ctx.globalAlpha = 1;
    noise(ctx, s, 7, r);
    ctx.strokeStyle = 'rgba(110,95,75,0.5)';
    ctx.lineWidth = 3;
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
    ctx.lineWidth = 4;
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
    for (let i = 0; i < 9000; i++) {
      ctx.fillStyle = `hsla(${88 + r() * 20}, 40%, ${38 + r() * 22}%, 0.5)`;
      ctx.fillRect(r() * s, r() * s, 2, 5);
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
    for (let i = 0; i < s; i += 12) { ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(s, i); ctx.stroke(); }
  } },
  vinyl: { meters: 2, draw(ctx, s) {
    const r = rng(17);
    ctx.fillStyle = '#c9ccce'; ctx.fillRect(0, 0, s, s);
    for (let i = 0; i < 2400; i++) {
      ctx.fillStyle = `rgba(${r() > 0.5 ? 255 : 90},${r() > 0.5 ? 255 : 90},${r() > 0.5 ? 255 : 90},0.12)`;
      ctx.fillRect(r() * s, r() * s, 2, 2);
    }
  } },
};

export function floorTexture(name, renderer) {
  const p = painters[name];
  const tex = new THREE.CanvasTexture(canvas(512, p.draw));
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(1 / p.meters, 1 / p.meters);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return tex;
}
