// Smoke test + screenshots: no console errors, scene builds, draw calls, fps.
// Building A alone (?building=a). Usage: node tests/smoke.mjs [url] [outDir]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const url = process.argv[2] || 'http://127.0.0.1:5199/?building=a';
const out = process.argv[3] || 'screenshots';
mkdirSync(out, { recursive: true });

// GPU=1 uses the real graphics card (much faster than the software renderer)
const browser = await chromium.launch({ args: process.env.GPU ? ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
page.setDefaultTimeout(120000);
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));

await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 120000 });
await page.waitForTimeout(800);

const shot = async (name, fn) => {
  await page.evaluate(fn);
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${out}/${name}.png` });
};
await shot('overview-SE', () => window.__app.overview.setView('SE', 80));
await shot('overview-NW', () => window.__app.overview.setView('NW', 80));
await shot('overview-top', () => window.__app.overview.setView('top', 75));
await shot('cutaway-SE', () => { document.getElementById('btn-cutaway').click(); window.__app.overview.setView('SE', 70); });
await shot('data-colors', () => { document.getElementById('btn-floors').click(); });
await shot('source-plan', () => {
  document.getElementById('btn-floors').click();
  document.getElementById('btn-plan').click();
  window.__app.overview.setView('top', 75);
});

const stats = await page.evaluate(() => {
  const r = window.__app.renderer;
  r.info.autoReset = false; r.info.reset();
  r.render(window.__app.scene, window.__app.camera);
  const calls = r.info.render.calls;
  r.info.autoReset = true;
  return { drawCalls: calls, triangles: r.info.render.triangles };
});
const fps = await page.evaluate(() => new Promise((res) => {
  let n = 0; const t0 = performance.now();
  const f = () => { n++; if (performance.now() - t0 < 2000) requestAnimationFrame(f); else res(n / 2); };
  requestAnimationFrame(f);
}));

// mobile width
await page.setViewportSize({ width: 400, height: 800 });
await page.evaluate(() => { document.getElementById('btn-plan').click(); window.__app.overview.setView('SE', 110); });
await page.waitForTimeout(1200);
await page.screenshot({ path: `${out}/mobile-400.png` });

console.log(JSON.stringify({ errors, ...stats, fpsHeadlessSoftwareGL: fps }, null, 1));
await browser.close();
process.exit(errors.length ? 1 : 0);
