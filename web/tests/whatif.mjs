// "What if a way out is blocked?" + evacuation simulation + windows/doors/intro smoke checks.
// Usage: node tests/whatif.mjs [url] [outDir]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const url = process.argv[2] || 'http://127.0.0.1:5199/';
const out = process.argv[3] || 'screenshots';
mkdirSync(out, { recursive: true });
const results = {};
let failed = false;
const check = (name, ok, info = {}) => { results[name] = { ok, ...info }; if (!ok) failed = true; };

const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 880 } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 60000 });

// 1. blocking Stairwell (W): A104 must switch to another way out and walk farther
const b = await page.evaluate(() => {
  const a = window.__app;
  document.getElementById('btn-evac').click();
  const before = a.evacRows.find((r) => r.space === 'Room A104');
  a.setBlocked('SE-W', true);
  const after = a.evacRows.find((r) => r.space === 'Room A104');
  const usesBlocked = a.evacRows.some((r) => r.way_out === 'SE-W');
  const route = a.graph.toNearestExit({ space: 'Room A104' });
  return { before, after, usesBlocked, routeTarget: route.target, routeLen: route.length,
    impact: document.getElementById('evac-impact').textContent, marker: a.markers.list.find((m) => m.userData.wayOut === 'SE-W').material.color.getHexString() };
});
check('block SE-W: nobody uses it, A104 re-routed and farther',
  !b.usesBlocked && b.after.way_out !== 'SE-W' && b.after.walk_m > b.before.walk_m && b.routeTarget !== 'SE-W'
  && Math.abs(b.routeLen - b.after.exact) < 1e-6 && b.impact.includes('Stairwell (W)') && b.marker === 'd0322b', b);

// 2. simulation with the stair blocked
await page.evaluate(() => { const a = window.__app; a.overview.setView('SE', 74); document.getElementById('sim-start').click(); });
await page.waitForTimeout(2500);
await page.screenshot({ path: `${out}/whatif-sim-running.png` });
const sim = await page.evaluate(async () => {
  const a = window.__app;
  const st0 = a.sim.stats();
  // finish fast: step the simulation with large time steps
  for (let k = 0; k < 400 && a.sim.running; k++) a.sim.update(0.5);
  const st = a.sim.stats();
  return { total: st.total, out: st.out, running: st.running, perExit: st.perExit, predicted: st.predicted, startedOut: st0.out, status: document.getElementById('sim-status').textContent };
});
check('simulation: everyone gets out, nobody through the blocked stair',
  sim.total > 100 && sim.out === sim.total && !sim.running && !('SE-W' in sim.perExit) && sim.predicted > 10 && sim.status.includes('people out'), sim);
await page.waitForTimeout(600);
await page.screenshot({ path: `${out}/whatif-sim-done.png` });

// 3. leaving the evacuation view re-opens every way out and restores the notebook's numbers
const back = await page.evaluate(() => {
  const a = window.__app;
  document.getElementById('btn-evac').click();
  const mean = a.evacRows.reduce((s, r) => s + r.walk_m, 0) / a.evacRows.length;
  const far = a.evacRows[0];
  return { blocked: a.graph.blocked.size, mean: Math.round(mean * 10) / 10, far: [far.space, far.way_out, far.walk_m] };
});
check('unblocked again: 9.8 m average, A104 -> SE-W 23.4 m', back.blocked === 0 && back.mean === 9.8
  && back.far.join() === 'Room A104,SE-W,23.4', back);

// 4. at least one way out always stays open
const keep = await page.evaluate(() => {
  const a = window.__app;
  document.getElementById('btn-evac').click();
  for (const id of a.graph.allWaysOut) a.setBlocked(id, true);
  const n = a.graph.blocked.size;
  document.getElementById('btn-evac').click();
  return { blocked: n, total: a.graph.allWaysOut.length };
});
check('cannot block every way out', keep.blocked === keep.total - 1, keep);

// 5. windows, door leaves, network overlay, intro
const misc = await page.evaluate(() => {
  const a = window.__app;
  const leaves = a.data.furniture.filter((f) => f.type === 'door_leaf').length;
  a.intro.seek(3.5);
  const vecVisible = a.vectors.group.visible;
  a.intro.skip();
  return { windows: a.data.windows.length, windowGlass: a.data.glass.filter((g) => g.kind === 'window').length, leaves,
    vecVisible, afterSkip: { vec: a.vectors.group.visible, wallsScale: a.walls.group.scale.y, mode: a.mode, intro: a.intro.playing } };
});
check('windows + door leaves exported', misc.windows >= 20 && misc.windowGlass === misc.windows && misc.leaves >= 28, misc);
check('intro draws the layers, skip restores the building', misc.vecVisible && !misc.afterSkip.vec
  && misc.afterSkip.wallsScale === 1 && !misc.afterSkip.intro && misc.afterSkip.mode === 'overview', misc.afterSkip);

check('no console errors', errors.length === 0, { errors });
console.log(JSON.stringify(results, null, 1));
await browser.close();
process.exit(failed ? 1 : 0);
