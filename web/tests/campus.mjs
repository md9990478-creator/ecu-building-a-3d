// Campus checks (Buildings A and B, campus.json, the default page): load and counts, the browser's
// tables against the Python ones, routes between the buildings, search, step-free to an elevator,
// blocking a way out, the simulation, walking through all three links, focus, intro, film link.
// Usage: node tests/campus.mjs [url] [outDir]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const url = process.argv[2] || 'http://127.0.0.1:5199/';
const out = process.argv[3] || 'screenshots';
mkdirSync(out, { recursive: true });
const results = {};
let failed = false;
const check = (name, ok, info = {}) => { results[name] = { ok: !!ok, ...info }; if (!ok) failed = true; };

// GPU=1 uses the real graphics card (much faster than the software renderer)
const browser = await chromium.launch({ args: process.env.GPU ? ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 880 } });
page.setDefaultTimeout(120000);
const errors = [];
const watch = (p) => {
  p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.text()); });
  p.on('pageerror', (e) => errors.push(String(e)));
};
watch(page);
await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 120000 });

// ---- 1. load and counts, against the file itself ---------------------------------------------------
const load = await page.evaluate(async () => {
  const a = window.__app;
  const d = await (await fetch('campus.json')).json();
  return {
    campus: a.site.campus, title: document.title, counts: a.site.counts,
    spaces: d.spaces.length, doors: d.doors.length, ways: d.waysOut.length,
    labels: a.labels.group.children.length, buildings: d.meta.buildings.length,
    about: document.querySelector('[data-n="polygons"]').textContent,
    waysButtons: [...document.querySelectorAll('#ways-list .group')].map((g) => [g.querySelector('.sub').textContent, g.querySelectorAll('button').length]),
    waysByBuilding: d.meta.buildings.map((b) => [b.name, d.waysOut.filter((id) => d.doors.find((x) => x.name === id).building === b.id).length]),
  };
});
check('campus loads by default, counts come from the data', load.campus && load.title.includes('Buildings A and B')
  && load.counts.polygons === load.spaces && load.counts.doors === load.doors && load.labels === load.spaces + load.buildings
  && load.about === String(load.spaces) && JSON.stringify(load.waysButtons) === JSON.stringify(load.waysByBuilding), load);

// ---- 2. tables: browser Dijkstra == Python ------------------------------------------------------------
const tab = await page.evaluate(() => {
  const a = window.__app;
  const cmp = (rows, ref) => {
    const m = new Map(rows.map((r) => [r.space, r]));
    return { rows: rows.length, ref: ref.length, bad: ref.filter((r) => !m.get(r.space) || Math.abs(m.get(r.space).exact - r.walk_m) > 0.051 || m.get(r.space).way_out !== r.way_out) };
  };
  const mean = (rows) => rows.reduce((s, r) => s + r.walk_m, 0) / rows.length;
  const C = a.data.checks;
  const e = a.graph.evacTable();
  const evac = { ...cmp(e, C.evac), mean: mean(e), refMean: C.evacMean };
  a.setStepFree(true);
  const s = a.graph.evacTable();
  const lift = { ...cmp(s, C.evacStepFree), mean: mean(s), refMean: C.evacStepFreeMean, impact: document.getElementById('evac-impact').textContent, simOff: document.getElementById('sim-start').disabled };
  const r = a.routeToExit(a.data.spaces.find((x) => x.name === 'Room B113'));
  const route = { target: r.target, isLift: a.data.elevators.includes(r.target), title: document.getElementById('route-title').textContent, meta: document.getElementById('route-meta').textContent };
  const stair = a.takeMeTo(a.data.spaces.find((x) => x.name === 'Stairwell (E) B'));
  a.setStepFree(false); a.clearRoute();
  return { evac, lift, route, stair };
});
check('ways out: table matches Python', tab.evac.rows === tab.evac.ref && !tab.evac.bad.length && Math.abs(tab.evac.mean - tab.evac.refMean) < 0.06, tab.evac);
check('step-free: nearest elevator, table matches Python, honest wording', tab.lift.rows === tab.lift.ref && !tab.lift.bad.length
  && Math.abs(tab.lift.mean - tab.lift.refMean) < 0.06 && tab.route.isLift && tab.route.meta.includes('not a fire route')
  && tab.lift.impact.includes('not a fire route') && tab.lift.simOff && tab.stair === null, { ...tab.lift, ...tab.route });

// ---- 3. search in both buildings, with the building shown --------------------------------------------------
const found = {};
for (const q of ['b105', 'b1', 'a1', 'a104', 'office', 'rasha', 'rotunda', 'bridge', 'wc', 'lift']) {
  await page.fill('#search-input', q);
  found[q] = await page.$$eval('#search-results li', (li) => li.map((x) => [x.firstChild.textContent, x.querySelector('.tag')?.textContent]));
}
const first = (q) => found[q][0]?.join('|');
check('search finds both buildings and names the building', first('b105') === 'Room B105|Building B' && first('b1') === 'Lecture Hall B1|Building B'
  && first('a1') === 'Lecture Hall A1|Building A' && first('a104') === 'Room A104|Building A' && found.office.length === 2 && first('rasha') === 'Office (Dr. Rasha)|Building B'
  && first('rotunda') === 'Rotunda|Link A–B' && found.bridge.length >= 2
  && ['wc', 'lift'].every((q) => new Set(found[q].map((x) => x[1])).size === 2), found);

// ---- 4. a route between the buildings, typed by hand: From A104, To B108 ---------------------------------------
await page.fill('#from-input', 'a104'); await page.keyboard.press('Enter');
await page.fill('#search-input', 'b108'); await page.keyboard.press('Enter');
const readRoute = () => page.evaluate(() => {
  const r = window.__app.routeView.route;
  return r && { from: r.ids[0], to: r.target, length: r.length, links: r.links.map((l) => l.name), title: document.getElementById('route-title').textContent,
    meta: document.getElementById('route-meta').textContent, via: document.getElementById('route-via').textContent, viaShown: !document.getElementById('route-via').hidden };
});
const cross = await readRoute();
check('route A104 -> B108 crosses a link', cross && cross.from.startsWith('D-A104') && cross.to.startsWith('D-B108') && Number.isFinite(cross.length)
  && cross.length > 20 && cross.length < 200 && cross.links.length === 1 && cross.viaShown && cross.via.includes(cross.links[0]) && cross.meta.includes('Room A104'), cross);
await page.waitForTimeout(2500);
await page.screenshot({ path: `${out}/campus-route.png` });
await page.click('#swap');
const swapped = await readRoute();
check('swap start and destination', swapped.from.startsWith('D-B108') && swapped.to.startsWith('D-A104') && Math.abs(swapped.length - cross.length) < 1e-6, swapped);
const viaLinks = [];
for (const b of await page.$$('#examples button')) { await b.click(); viaLinks.push((await readRoute()).links.join()); }
check('the example routes use all three links', viaLinks.length === 3 && new Set(viaLinks).size === 3, { viaLinks });
const all = await page.evaluate(() => {
  const a = window.__app; const S = a.data.spaces.filter((s) => a.graph.nodesOf(s).length);
  let pairs = 0; let bad = 0; let uncrossed = 0;
  for (const s of S) for (const t of S) {
    if (s === t) continue;
    pairs++;
    const r = a.graph.toSpace({ nodeIds: a.graph.nodesOf(s) }, t);
    if (!r || !Number.isFinite(r.length)) bad++;
    else if (new Set([s.building, t.building]).size === 2 && ![s.building, t.building].includes('link') && !r.links.length) uncrossed++;
  }
  a.setStart(null);
  const back = a.takeMeTo(a.data.spaces.find((x) => x.name === 'Rotunda'));
  a.clearRoute();
  return { spaces: S.length, total: a.data.spaces.length, pairs, bad, uncrossed, rotundaFrom: back.ids[0] };
});
check('every pair of places has a route; A <-> B always crosses a link; default start = main entrance', all.spaces === all.total - 2 && all.bad === 0 && all.uncrossed === 0 && all.rotundaFrom === 'EXIT-S1', all);

// ---- 5. blocking a way out, simulation -------------------------------------------------------------------------
const blocked = await page.evaluate(() => {
  const a = window.__app;
  document.getElementById('btn-evac').click();
  const row = (n) => a.evacRows.find((r) => r.space === n);
  const before = row('Room B101');
  [...document.querySelectorAll('#ways-list button')].find((b) => b.dataset.id === before.way_out).click();
  const after = row('Room B101');
  return { before, after, used: a.evacRows.some((r) => r.way_out === before.way_out), impact: document.getElementById('evac-impact').textContent };
});
check('blocking a way out in B re-routes the rooms', !blocked.used && blocked.after.walk_m > blocked.before.walk_m && blocked.impact.includes('Blocked'), blocked);
await page.click('#sim-start');
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}/campus-simulation.png` });
const sim = await page.evaluate((closed) => {
  const a = window.__app;
  for (let k = 0; k < 600 && a.sim.running; k++) a.sim.update(0.5);
  const s = a.sim.stats();
  const res = { total: s.total, out: s.out, running: s.running, predicted: s.predicted, perExit: s.perExit, usedClosed: closed in s.perExit, status: document.getElementById('sim-status').textContent };
  document.getElementById('btn-evac').click();
  return { ...res, blockedAfter: a.graph.blocked.size, cutaway: document.getElementById('btn-cutaway').getAttribute('aria-pressed') };
}, blocked.before.way_out);
check('the simulation finishes: everyone out, both buildings, not through the blocked stair', sim.total > 300 && sim.out === sim.total && !sim.running && !sim.usedClosed
  && Object.keys(sim.perExit).some((k) => k.endsWith('-B')) && Object.keys(sim.perExit).some((k) => !k.endsWith('-B')) && sim.blockedAfter === 0 && sim.cutaway === 'false', sim);

// ---- 6. walking from one building to the other through each link (real steps with collisions) ---------------------
const walks = await page.evaluate(async () => {
  const a = window.__app;
  await a.enterWalk(a.spawn(), { instant: true });
  document.getElementById('walk-overlay').hidden = true;
  const spaceAt = (p) => a.data.spaces.find((s) => a.pointIn(p, s));
  const res = [];
  for (const l of a.data.links) {
    for (const dir of [1, -1]) {
      const [s, t] = dir > 0 ? [l.from, l.to] : [l.to, l.from];
      const S = a.data.spaces.find((x) => x.name === s); const T = a.data.spaces.find((x) => x.name === t);
      const r = a.graph.toSpace({ nodeIds: a.graph.nodesOf(S) }, T);
      const pts = r.points.map((p) => [...p]);
      a.walk.start(pts[0], pts[1]);
      const seen = new Set(); let steps = 0; let crossed = 0;
      for (const goal of pts.slice(1)) {
        for (let k = 0; k < 1500; k++) {
          const p = a.walk.pos;
          if (Math.hypot(goal[0] - p[0], goal[1] - p[1]) < 0.35) break;
          a.camera.lookAt(a.frame.toThree(p[0] + (goal[0] - p[0]) * 50, p[1] + (goal[1] - p[1]) * 50, 1.6));
          // the camera sits beside the student, so aim with the camera's own direction
          const b = [...p];
          a.camera.quaternion.setFromAxisAngle(new a.THREE.Vector3(0, 1, 0), Math.atan2(-(goal[0] - p[0]), goal[1] - p[1]));
          a.walk.step(1 / 30, { forward: 1, strafe: 0, run: true });
          if (a.collider.crosses(b[0], b[1], ...a.walk.pos)) crossed++;
          seen.add(spaceAt(a.walk.pos)?.name); steps++;
        }
      }
      const end = pts.at(-1); const p = a.walk.pos;
      res.push({ link: l.name, dir: `${s} -> ${t}`, arrived: Math.hypot(end[0] - p[0], end[1] - p[1]) < 0.5, throughLink: l.spaces.every((x) => seen.has(x)), viaRoute: r.links.map((x) => x.name).join(), steps, crossed });
    }
  }
  return res;
});
check('walk mode: through all three links, both directions', walks.length === 6 && walks.every((w) => w.arrived && w.throughLink && w.crossed === 0 && w.viaRoute === w.link), { walks });

const fuzz = await page.evaluate(() => {
  const a = window.__app; const C = a.collider;
  let seed = 4242; const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const S = a.data.spaces.filter((s) => s.kind !== 'courtyard');
  let runs = 0; let steps = 0; let crossings = 0; let outside = 0; const where = {};
  const links = S.filter((s) => s.building === 'link');
  while (runs < 400) {
    const s = runs % 3 ? S[Math.floor(rnd() * S.length)] : links[Math.floor(rnd() * links.length)];
    const xs = s.outer.map((p) => p[0]); const ys = s.outer.map((p) => p[1]);
    const p = [Math.min(...xs) + rnd() * (Math.max(...xs) - Math.min(...xs)), Math.min(...ys) + rnd() * (Math.max(...ys) - Math.min(...ys))];
    if (!a.pointIn(p, s) || C.insideSolid(...p) || C.clearance(...p) < C.radius) continue;
    const ang = rnd() * Math.PI * 2;
    a.walk.start(p, [p[0] + Math.cos(ang), p[1] + Math.sin(ang)]);
    runs++;
    for (let k = 0; k < 240; k++) {
      const b = [...a.walk.pos];
      if (k % 20 === 0) a.walk.look((rnd() - 0.5) * 60, 0, 0.01);
      a.walk.step(1 / 30, { forward: 1, strafe: k % 60 < 30 ? 0.4 : -0.4, run: rnd() > 0.5 });
      steps++;
      const q = a.walk.pos;
      if (C.crosses(b[0], b[1], q[0], q[1])) crossings++;
      // never out in the open one floor above the ground (0.35 m: wall thickness and door sills)
      const on = [[0, 0], [0.35, 0], [-0.35, 0], [0, 0.35], [0, -0.35]].some(([x, y]) => a.data.spaces.some((t) => a.pointIn([q[0] + x, q[1] + y], t)));
      if (!on) { outside++; where[s.name] = q.map((v) => +v.toFixed(2)); }
    }
  }
  return { runs, steps, crossings, outside, where };
});
check('fuzz: never through a wall, never off the floor of the campus', fuzz.crossings === 0 && fuzz.outside === 0, fuzz);

const cam = await page.evaluate(async () => {
  const a = window.__app;
  a.walk.start([42.3, 33.5], [42.6, 60]);
  for (let k = 0; k < 40; k++) a.walk.step(1 / 60, { forward: 0, strafe: 0 });
  const hud = document.getElementById('hud-space').textContent;
  const hall = a.data.spaces.find((s) => s.name === 'Lecture Hall B1');
  a.walk.start(hall.label, a.data.meta.buildings[1].hallBoard);
  a.walk.step(1 / 60, { forward: 0, strafe: 0 });
  const ceilings = a.ceiling.group.children.map((g) => [g.name, g.visible]);
  await a.exitWalk({ instant: true });
  return { hud, ceilings, after: a.ceiling.group.children.some((g) => g.visible), mode: a.mode };
});
check('walk: the header names link or building, the ceiling shows in Hall B1 only', cam.hud.includes('Rotunda') && cam.ceilings.length === 2
  && cam.ceilings.find((c) => c[0].includes('B1'))[1] && !cam.ceilings.find((c) => c[0].includes('A1'))[1] && !cam.after && cam.mode === 'overview', cam);

// ---- 7. focus control ------------------------------------------------------------------------------------------------
const focus = {};
for (const id of ['A', 'B', 'campus']) {
  await page.click(`#focus button[data-focus="${id}"]`);
  await page.waitForFunction(() => !window.__app.overview.flying, null, { timeout: 120000 });
  focus[id] = await page.evaluate((x) => {
    const a = window.__app;
    const b = a.data.meta.buildings.find((q) => q.id === x);
    const [x0, y0, x1, y1] = b ? b.bounds : a.data.meta.outlineBounds;
    a.camera.updateMatrixWorld();
    const c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([p, q]) => a.frame.toThree(p, q, 0).project(a.camera));
    return { visible: c.every((v) => Math.abs(v.x) <= 1 && Math.abs(v.y) <= 1), size: Math.max(...c.map((v) => v.x)) - Math.min(...c.map((v) => v.x)),
      pressed: document.querySelector('#focus [aria-pressed="true"]').dataset.focus };
  }, id);
}
check('focus: Building A, Building B and the campus each fit the screen', ['A', 'B', 'campus'].every((k) => focus[k].visible && focus[k].pressed === k && focus[k].size > 0.8), focus);

// ---- 8. intro: two plaques, buildings before links, skip restores everything ---------------------------------------------
const intro = await page.evaluate(() => {
  const a = window.__app;
  const plan = a.scene.getObjectByName('source-plans');
  a.intro.seek(1.0);
  const start = { plans: plan.children.length, visible: plan.visible, links: a.stage.links.visible, text: document.getElementById('intro-text').textContent };
  a.intro.seek(5); const data = document.getElementById('intro-text').textContent;
  a.intro.seek(11); const linksBefore = a.stage.links.visible;
  a.intro.seek(15); const linksAfter = a.stage.links.visible && Math.abs(a.stage.links.position.y) < 1e-6;
  a.intro.seek(12.5);
  a.intro.skip();
  return { start, data, linksBefore, linksAfter, end: { playing: a.intro.playing, plan: plan.visible, y: a.stage.links.position.y, look: a.floors.look, vectors: a.vectors.group.visible, col: a.stage.columns.scale.y } };
});
check('intro: two plaques, data counts, links after the buildings, skip restores the campus', intro.start.plans === 2 && intro.start.visible && !intro.start.links
  && intro.data.includes(`${load.counts.polygons} polygons`) && intro.data.includes(`${load.counts.lines} lines`) && !intro.linksBefore && intro.linksAfter
  && !intro.end.playing && !intro.end.plan && Math.abs(intro.end.y) < 1e-6 && intro.end.look === 'realistic' && !intro.end.vectors && intro.end.col === 1, intro);

// ---- 9. the film link does something useful with and without the film file ---------------------------------------------------
await page.click('#intro-replay');
await page.waitForTimeout(700);
const film = await page.evaluate(() => {
  const a = window.__app;
  const r = { player: !document.getElementById('film').hidden, intro: a.intro.playing, label: document.getElementById('intro-replay').textContent };
  a.closeFilm(); a.intro.skip();
  return r;
});
check('film link opens the film, or the live intro if the file is missing; no duration promised', film.player !== film.intro && !/\d+\s*s/.test(film.label), film);
await page.close();

// ---- 10. phone, 390 px ------------------------------------------------------------------------------------------------------
const phone = await (await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 })).newPage();
watch(phone);
await phone.goto(url);
await phone.waitForFunction(() => window.__app?.ready, null, { timeout: 120000 });
await phone.tap('#examples button');
const ph = await phone.evaluate(() => {
  const box = (id) => { const r = document.getElementById(id).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  return { scroll: document.documentElement.scrollWidth, route: window.__app.routeView.route?.links.length,
    boxes: Object.fromEntries(['title', 'search', 'route-panel', 'focus', 'toolbar', 'minimap'].map((id) => [id, box(id)])) };
});
const names = Object.keys(ph.boxes);
const overlaps = names.flatMap((m, i) => names.slice(i + 1).filter((n) => {
  const [p, q] = [ph.boxes[m], ph.boxes[n]];
  return p[0] < q[2] - 1 && p[2] > q[0] + 1 && p[1] < q[3] - 1 && p[3] > q[1] + 1;
}).map((n) => `${m}/${n}`));
check('phone 390 px: route in one tap, panels do not overlap or run off the screen', ph.route === 1 && ph.scroll <= 390 && !overlaps.length
  && names.every((n) => ph.boxes[n][0] >= -1 && ph.boxes[n][2] <= 391), { ...ph, overlaps });
await phone.screenshot({ path: `${out}/campus-phone.png` });

check('no console errors or warnings', errors.length === 0, { errors });
console.log(JSON.stringify(results, null, 1));
await browser.close();
process.exit(failed ? 1 : 0);
