// Phase 4 checks: the browser's Dijkstra reproduces the notebook (scene.checks.evac), routes,
// search, evacuation view and minimap. Building A alone (?building=a). Usage: node tests/wayfinding.mjs [url] [outDir]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const url = process.argv[2] || 'http://127.0.0.1:5199/?building=a';
const out = process.argv[3] || 'screenshots';
mkdirSync(out, { recursive: true });
const results = {};
let failed = false;
const check = (name, ok, info = {}) => { results[name] = { ok, ...info }; if (!ok) failed = true; };

// GPU=1 uses the real graphics card (much faster than the software renderer)
const browser = await chromium.launch({ args: process.env.GPU ? ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 880 } });
page.setDefaultTimeout(120000);
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 120000 });

// ---- 1. evac table: browser Dijkstra vs the notebook ---------------------------------------
const evac = await page.evaluate(() => {
  const a = window.__app;
  const mine = new Map(a.graph.evacTable().map((r) => [r.space, r]));
  const ref = a.data.checks.evac;
  const diffs = [];
  for (const r of ref) {
    const m = mine.get(r.space);
    if (!m || Math.abs(m.exact - r.walk_m) > 0.051 || m.way_out !== r.way_out) diffs.push({ ref: r, mine: m });
  }
  const mean = [...mine.values()].reduce((s, r) => s + r.walk_m, 0) / mine.size;
  const far = a.graph.evacTable()[0];
  return { rows: ref.length, mineRows: mine.size, diffs, mean: Math.round(mean * 10) / 10, refMean: a.data.checks.evacMean, far };
});
check('evac table matches the notebook (to 0.1 m, same way out)', evac.diffs.length === 0 && evac.rows === evac.mineRows, evac);
check('A104 -> SE-W = 23.4 m', evac.far.space === 'Room A104' && evac.far.way_out === 'SE-W' && evac.far.walk_m === 23.4, { far: evac.far });
check('average walk = 9.8 m', evac.mean === 9.8 && evac.refMean === 9.8, { mean: evac.mean });

// ---- 2. route A104 -> nearest exit (room card button) ---------------------------------------
const r104 = await page.evaluate(() => {
  const a = window.__app;
  const s = a.data.spaces.find((x) => x.name === 'Room A104');
  a.card.show(s);
  document.getElementById('card-exit-route').click();
  const r = a.routeView.route;
  return { length: r.length, target: r.target, start: r.ids[0], title: document.getElementById('route-title').textContent,
    meta: document.getElementById('route-meta').textContent, points: r.points.length };
});
check('A104 route = 23.4 m to SE-W from D-A104', Math.abs(r104.length - 23.4) < 0.051 && r104.target === 'SE-W' && r104.start === 'D-A104', r104);
// frame the route from above
await page.evaluate(() => {
  const a = window.__app;
  const pts = a.routeView.route.points;
  const xs = pts.map((p) => p[0]); const ys = pts.map((p) => p[1]);
  const c = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
  a.overview.controls.target.copy(a.frame.toThree(c[0], c[1], 0));
  a.camera.position.copy(a.frame.toThree(c[0] + 9, c[1] - 20, 24));
  a.overview.controls.update();
  document.getElementById('btn-cutaway').click();
});
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}/route-A104-exit.png` });

// ---- 3. search + take me to ---------------------------------------------------------------------
const searches = {};
for (const q of ['a109', 'hall', 'wc', 'meeting s', 'lift', 'A113']) {
  await page.fill('#search-input', q);
  searches[q] = await page.$$eval('#search-results li', (li) => li.map((x) => x.textContent));
}
check('search: fuzzy matches', searches.a109[0] === 'Room A109' && searches.hall[0] === 'Lecture Hall A1'
  && searches.wc.slice(0, 3).every((n) => n.startsWith('W.C')) && searches['meeting s'][0] === 'Meeting Room (S)'
  && searches.lift[0].startsWith('Elevator') && searches.A113[0] === 'Room A113', searches);
await page.fill('#search-input', 'a109');
await page.keyboard.press('Enter');
const take = await page.evaluate(() => {
  const r = window.__app.routeView.route;
  return { from: r.ids[0], to: r.target, length: r.length, title: document.getElementById('route-title').textContent };
});
check('take me to A109 from the main entrance', take.from === 'EXIT-S1' && take.to === 'D-A109', take);

// ---- 4. evacuation view ----------------------------------------------------------------------------
await page.evaluate(() => {
  const a = window.__app;
  window.__app.clearRoute();
  document.getElementById('btn-cutaway').click();
  document.getElementById('btn-evac').click();
  a.overview.setView('SE', 78);
});
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}/evacuation-view.png` });
const ev = await page.evaluate(() => ({ look: window.__app.floors.look, legend: !document.getElementById('evac-legend').hidden,
  min: document.getElementById('evac-min').textContent, max: document.getElementById('evac-max').textContent }));
check('evacuation view on, with legend', ev.look === 'evac' && ev.legend && ev.max === '23.4 m', ev);
await page.evaluate(() => document.getElementById('btn-evac').click());

// ---- 5. walk mode: nearest exit from where you stand, the route follows you, minimap teleport -----
const w = await page.evaluate(async () => {
  const a = window.__app;
  const s = a.data.spaces.find((x) => x.name === 'Room A105');
  await a.enterWalk(a.entryFor(s), { instant: true });
  document.getElementById('walk-overlay').hidden = true;
  window.dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyE', key: 'e' }));
  const r1 = a.routeView.route;
  const first = { start: r1.points[0], player: [...a.walk.pos], target: r1.target, length: r1.length };
  for (let k = 0; k < 90; k++) a.walk.step(1 / 30, { forward: 1, strafe: 0 });
  return first;
});
// the re-route runs every 0.5 s of app time (slow in headless software GL): wait for it
await page.waitForFunction(() => {
  const a = window.__app; const s = a.routeView.route.points[0];
  return Math.hypot(s[0] - a.walk.pos[0], s[1] - a.walk.pos[1]) < 0.3;
}, null, { timeout: 120000 }).catch(() => {});
const w2 = await page.evaluate(() => ({ start: window.__app.routeView.route.points[0], player: [...window.__app.walk.pos] }));
check('walk: E routes from the player to the nearest way out',
  Math.hypot(w.start[0] - w.player[0], w.start[1] - w.player[1]) < 1e-6 && ['SE-EXT', 'SE-W', 'EXIT-S1'].includes(w.target), w);
check('walk: the route follows the player', Math.hypot(w2.start[0] - w2.player[0], w2.start[1] - w2.player[1]) < 0.3, w2);
await page.screenshot({ path: `${out}/walk-route-exit.png` });

const tp = await page.evaluate(() => {
  const a = window.__app;
  const c = document.getElementById('minimap');
  const r = c.getBoundingClientRect();
  // click on the middle of the Main Corridor in the minimap
  const target = [30, 16.3];
  const [minX, , , maxY] = a.data.meta.bounds;
  const pad = 0.8; const W = a.data.meta.bounds[2] - minX + 2 * pad;
  const k = r.width / W;
  const cx = r.left + (target[0] - minX + pad) * k; const cy = r.top + (maxY + pad - target[1]) * k;
  c.dispatchEvent(new MouseEvent('click', { clientX: cx, clientY: cy, bubbles: true }));
  return { pos: [...a.walk.pos], space: document.getElementById('hud-space').textContent };
});
await page.waitForTimeout(300);
const tpSpace = await page.evaluate(() => { const a = window.__app; a.walk.step(1 / 60, { forward: 0, strafe: 0 }); return document.getElementById('hud-space').textContent; });
check('minimap click teleports in walk mode', Math.hypot(tp.pos[0] - 30, tp.pos[1] - 16.3) < 0.5 && tpSpace === 'Main Corridor', { ...tp, tpSpace });
await page.screenshot({ path: `${out}/walk-minimap.png` });

check('no console errors', errors.length === 0, { errors });
console.log(JSON.stringify(results, null, 1));
await browser.close();
process.exit(failed ? 1 : 0);
