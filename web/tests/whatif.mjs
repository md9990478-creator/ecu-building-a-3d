// "What if a way out is blocked?" + evacuation simulation + windows/doors/intro smoke checks.
// Building A alone (?building=a). Usage: node tests/whatif.mjs [url] [outDir]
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

// 6. step-free: the browser reproduces the Python step-free table; routes never end at a stair
const sf = await page.evaluate(() => {
  const a = window.__app;
  a.setStepFree(true);
  const ref = a.data.checks.evacStepFree;
  const mine = new Map(a.evacRows.map((r) => [r.space, r]));
  const diffs = ref.filter((r) => { const m = mine.get(r.space); return !m || Math.abs(m.exact - r.walk_m) > 0.051 || m.way_out !== r.way_out; });
  const mean = Math.round((a.evacRows.reduce((s, r) => s + r.walk_m, 0) / a.evacRows.length) * 10) / 10;
  const allExits = a.evacRows.every((r) => r.way_out.startsWith('EXIT'));
  const r113 = a.graph.toNearestExit({ space: 'Room A113' });
  const stair = a.takeMeTo(a.data.spaces.find((s) => s.name === 'Stairwell (W)'));
  const panel = document.getElementById('route-meta').textContent;
  const hall = a.takeMeTo(a.data.spaces.find((s) => s.name === 'Lecture Hall A1'));
  const meta = document.getElementById('route-meta').textContent;
  a.setStepFree(false);
  const back = Math.round((a.evacRows.reduce((s, r) => s + r.walk_m, 0) / a.evacRows.length) * 10) / 10;
  a.clearRoute();
  return { diffs, rows: ref.length, mean, refMean: a.data.checks.evacStepFreeMean, allExits,
    a113: [r113.target, Math.round(r113.length * 10) / 10], stairRoute: stair, panel, hallTarget: hall && hall.target,
    narrowest: hall && hall.narrowest, meta, back };
});
check('step-free table matches Python (to 0.1 m, same exit)', sf.diffs.length === 0 && sf.rows === 23 && sf.mean === sf.refMean && sf.mean === 22.1, sf);
check('step-free: only exits, A113 -> EXIT-NE 39.2 m, no route to a stair', sf.allExits && sf.a113.join() === 'EXIT-NE,39.2'
  && sf.stairRoute === null && sf.panel.includes('Not step-free') && sf.narrowest >= 1.0 && sf.meta.includes('narrowest door'), sf);
check('step-free off restores 9.8 m', sf.back === 9.8, { back: sf.back });

// 7. third-person student: visible, V switches view, and the camera never ends up behind a wall
const tp = await page.evaluate(async () => {
  const a = window.__app;
  const C = a.collider;
  await a.enterWalk(a.spawn(), { instant: true });
  document.getElementById('walk-overlay').hidden = true;
  let seed = 99;
  const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const spaces = a.data.spaces.filter((s) => s.kind !== 'courtyard');
  let runs = 0; let bad = 0; let steps = 0;
  while (runs < 120) {
    const s = spaces[Math.floor(rnd() * spaces.length)];
    const xs = s.outer.map((p) => p[0]); const ys = s.outer.map((p) => p[1]);
    const p = [Math.min(...xs) + rnd() * (Math.max(...xs) - Math.min(...xs)), Math.min(...ys) + rnd() * (Math.max(...ys) - Math.min(...ys))];
    if (C.insideSolid(...p) || C.clearance(...p) < C.radius) continue;
    const ang = rnd() * Math.PI * 2;
    a.walk.start(p, [p[0] + Math.cos(ang), p[1] + Math.sin(ang)]);
    runs++;
    for (let k = 0; k < 60; k++) {
      if (k % 15 === 0) a.walk.look((rnd() - 0.5) * 300, (rnd() - 0.5) * 80, 0.01);
      a.walk.step(1 / 30, { forward: 1, strafe: rnd() - 0.5 });
      const cam = a.frame.toData(a.camera.position);
      const pl = a.walk.pos;
      steps++;
      if (C.crosses(pl[0], pl[1], cam[0], cam[1]) || C.insideSolid(cam[0], cam[1])) bad++;
    }
  }
  const visible = a.avatar.root.visible;
  window.dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyV', key: 'v' }));
  const first = !a.walk.thirdPerson;
  const camAtEye = Math.abs(a.camera.position.y - a.walk.eyeY) < 1e-6;
  window.dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyV', key: 'v' }));
  await a.exitWalk({ instant: true });
  return { runs, steps, bad, visible, first, camAtEye, back: a.walk.thirdPerson };
});
await page.waitForTimeout(300);
check('third person: student visible, V toggles, camera never behind a wall',
  tp.visible && tp.first && tp.camAtEye && tp.back && tp.bad === 0 && tp.steps > 5000, tp);

// 8. decor and the cinematic build effect end in the normal building
const deco = await page.evaluate(() => {
  const a = window.__app;
  const types = a.data.furniture.map((f) => f.type);
  a.intro.seek(11.5);
  const mid = { ...a.intro };
  a.intro.skip();
  return { lanterns: types.filter((x) => x === 'lantern').length, posts: types.filter((x) => x === 'lantern_post').length,
    murals: a.scene.getObjectByName('murals').children.length, mode: a.mode };
});
check('lanterns, lantern posts and the mural are in the scene', deco.lanterns >= 6 && deco.posts === 4 && deco.murals === 1 && deco.mode === 'overview', deco);

check('no console errors', errors.length === 0, { errors });
console.log(JSON.stringify(results, null, 1));
await browser.close();
process.exit(failed ? 1 : 0);
