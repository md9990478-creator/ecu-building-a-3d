// Phase 3 checks for walk mode.
//  1. Keyboard: walk into walls from inside rooms with real key presses -> never leave the room.
//  2. Fuzz: hundreds of scripted walks with random starts and headings -> the player's centre
//     never crosses a wall segment and never ends up closer to a wall than the collision radius.
//  3. Tiers: walk up a radial aisle of Lecture Hall A1 -> eye height rises smoothly to the back.
//  4. 400 px touch phone: Enter a room, drag the virtual joystick -> the player moves.
// Building A alone (?building=a). Usage: node tests/walk.mjs [url] [outDir]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const url = process.argv[2] || 'http://127.0.0.1:5199/?building=a';
const out = process.argv[3] || 'screenshots';
mkdirSync(out, { recursive: true });
const results = {};
let failed = false;
const check = (name, ok, info) => { results[name] = { ok, ...info }; if (!ok) failed = true; };

// GPU=1 uses the real graphics card (much faster than the software renderer)
const browser = await chromium.launch({ args: process.env.GPU ? ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
const page = await ctx.newPage();
page.setDefaultTimeout(120000);
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 120000 });

// ---- 1. keyboard walks into walls --------------------------------------------------------
// The player may leave a room only through one of its doors: every point where the track
// crosses the room outline must lie inside a door opening.
const rooms = ['Room A106', 'Room A109', 'W.C (North-East)', 'Room A104', 'Data Room 1'];
const kb = [];
for (const name of rooms) {
  await page.evaluate(async (n) => {
    const a = window.__app;
    const s = a.data.spaces.find((x) => x.name === n);
    await a.enterWalk({ pos: s.label, look: [s.label[0] - 10, s.label[1]] }, { instant: true });
    document.getElementById('walk-overlay').hidden = true;      // headless: no pointer lock
  }, name);
  const headings = [[-10, 0], [10, 0], [0, 10], [0, -10]];
  let left = false;
  for (const [hx, hy] of headings) {
    await page.evaluate(([n, hx, hy]) => {
      const a = window.__app;
      const s = a.data.spaces.find((x) => x.name === n);
      a.walk.start(s.label, [s.label[0] + hx, s.label[1] + hy]);
      window.__track = [];
      if (!window.__hooked) { a.walk.on('step', (p) => window.__track?.push([...p])); window.__hooked = true; }
    }, [name, hx, hy]);
    await page.keyboard.down('Shift');
    await page.keyboard.down('KeyW');
    await page.waitForTimeout(4000);
    await page.keyboard.up('KeyW');
    await page.keyboard.up('Shift');
    const r = await page.evaluate((n) => {
      const a = window.__app;
      const s = a.data.spaces.find((x) => x.name === n);
      const inPoly = (p, poly) => {
        let inside = false; const ring = poly.outer;
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
          const [xi, yi] = ring[i]; const [xj, yj] = ring[j];
          if ((yi > p[1]) !== (yj > p[1]) && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
        }
        return inside;
      };
      const t = window.__track;
      const doors = a.data.doors.filter((d) => d.connects_to === n);
      let viaWall = 0;
      for (let i = 1; i < t.length; i++) {
        if (inPoly(t[i - 1], s) && !inPoly(t[i], s)) {
          const m = [(t[i - 1][0] + t[i][0]) / 2, (t[i - 1][1] + t[i][1]) / 2];
          if (!doors.some((d) => Math.hypot(m[0] - d.pos[0], m[1] - d.pos[1]) < d.width / 2 + 0.25)) viaWall++;
        }
      }
      const moved = t.length ? Math.hypot(t.at(-1)[0] - s.label[0], t.at(-1)[1] - s.label[1]) : 0;
      return { steps: t.length, moved, viaWall, leftByDoor: !inPoly(t.at(-1) || s.label, s), clearance: a.collider.clearance(...a.walk.pos) };
    }, name);
    kb.push({ room: name, heading: [hx, hy], ...r });
    if (r.viaWall) left = true;
  }
  await page.evaluate(() => window.__app.exitWalk({ instant: true }));
  check(`keyboard: ${name}`, !left, {});
}
// every walk keeps the collision radius; most end pressed against a wall (some start next to furniture
// or leave through the door, which is allowed)
const atWall = kb.filter((k) => k.clearance < 0.35).length;
check('keyboard walks stop at walls', kb.every((k) => k.steps > 0 && k.clearance > 0.29) && atWall >= 0.7 * kb.length,
  { samples: kb.map((k) => `${k.room} ${k.heading}: moved ${k.moved.toFixed(2)} m, clearance ${k.clearance.toFixed(3)}`) });

// ---- 2. fuzz -------------------------------------------------------------------------------
const fuzz = await page.evaluate(() => {
  const a = window.__app;
  const C = a.collider;
  const segs = C.segs;
  let seed = 12345;
  const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const walkable = a.data.spaces.filter((s) => s.kind !== 'courtyard');
  const crossesAny = (x0, y0, x1, y1) => C.crosses(x0, y0, x1, y1);
  let runs = 0; let steps = 0; let crossings = 0; let tooClose = 0; let minClear = Infinity;
  a.walk.start(walkable[0].label);
  while (runs < 400) {
    const s = walkable[Math.floor(rnd() * walkable.length)];
    const xs = s.outer.map((p) => p[0]); const ys = s.outer.map((p) => p[1]);
    const p = [Math.min(...xs) + rnd() * (Math.max(...xs) - Math.min(...xs)), Math.min(...ys) + rnd() * (Math.max(...ys) - Math.min(...ys))];
    if (C.insideSolid(...p) || C.clearance(...p) < C.radius) continue;
    const ang = rnd() * Math.PI * 2;
    a.walk.start(p, [p[0] + Math.cos(ang), p[1] + Math.sin(ang)]);
    runs++;
    const turn = (rnd() - 0.5) * 0.04;
    for (let k = 0; k < 240; k++) {
      const before = [...a.walk.pos];
      if (k % 20 === 0) a.walk.look(turn * 400, 0, 0.01);
      a.walk.step(1 / 30, { forward: 1, strafe: k % 60 < 30 ? 0.4 : -0.4, run: rnd() > 0.5 });
      const after = a.walk.pos;
      steps++;
      if (crossesAny(before[0], before[1], after[0], after[1])) crossings++;
      const c = C.clearance(...after);
      minClear = Math.min(minClear, c);
      if (c < C.radius - 0.01 || C.insideSolid(...after)) tooClose++;
    }
  }
  a.walk.stop();
  return { runs, steps, crossings, tooClose, minClear, segments: segs.length / 4 };
});
check('fuzz: never through or into a wall', fuzz.crossings === 0 && fuzz.tooClose === 0, fuzz);

// ---- 3. lecture hall tiers ---------------------------------------------------------------------
const tiers = await page.evaluate(async () => {
  const a = window.__app;
  const [cx, cy] = a.data.meta.hallBoard;
  const phi = 0.42;                                   // one of the radial aisles
  const p0 = [cx + 3.0 * Math.cos(phi), cy + 3.0 * Math.sin(phi)];
  const p1 = [cx + 20 * Math.cos(phi), cy + 20 * Math.sin(phi)];
  await a.enterWalk({ pos: p0, look: p1 }, { instant: true });
  a.walk.start(p0, p1);
  const ys = [];
  const rs = [];
  for (let k = 0; k < 60 * 6; k++) {
    a.walk.step(1 / 60, { forward: 1, strafe: 0, run: false });
    ys.push(a.walk.eyeY);
    rs.push(Math.hypot(a.walk.pos[0] - cx, a.walk.pos[1] - cy));
  }
  let maxJump = 0;
  for (let i = 1; i < ys.length; i++) maxJump = Math.max(maxJump, Math.abs(ys[i] - ys[i - 1]));
  // monotonic while climbing the rows (until the last row, before the back cross-aisle)
  // the aisle ends at the NE door landing (floor level), so check the climb up to the last row
  let drops = 0;
  for (let i = 1; i < ys.length; i++) if (rs[i] < 11 && ys[i] < ys[i - 1] - 1e-6) drops++;
  return { start: ys[0], top: Math.max(...ys), end: ys.at(-1), maxR: Math.max(...rs), maxJumpPerFrame: maxJump, drops, inHall: document.getElementById('hud-space').textContent };
});
// screenshot from the top rows, looking down the tiers at the board
await page.evaluate(() => {
  const a = window.__app;
  const [cx, cy] = a.data.meta.hallBoard;
  document.getElementById('walk-overlay').hidden = true;
  a.walk.start([cx + 10.6, cy + 0.9], [cx, cy]);
  for (let k = 0; k < 120; k++) a.walk.step(1 / 60, { forward: 0, strafe: 0 });
});
await page.waitForTimeout(800);
await page.screenshot({ path: `${out}/walk-hall-tiers.png` });
check('tiers: smooth climb', tiers.top - tiers.start > 1.0 && tiers.maxJumpPerFrame < 0.03 && tiers.drops === 0, tiers);
await page.evaluate(() => window.__app.exitWalk({ instant: true }));

// ---- screenshots in walk mode ------------------------------------------------------------------
for (const [name, space] of [['walk-enter-A106', 'Room A106'], ['walk-enter-hall', 'Lecture Hall A1'], ['walk-enter-meeting', 'Meeting Room (S)']]) {
  await page.evaluate(async (n) => {
    const a = window.__app;
    const s = a.data.spaces.find((x) => x.name === n);
    await a.enterWalk(a.entryFor(s));
    document.getElementById('walk-overlay').hidden = true;
  }, space);
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${out}/${name}.png` });
  await page.evaluate(() => window.__app.exitWalk({ instant: true }));
}
// the fly-out leaves a nice overview
await page.evaluate(async () => {
  const a = window.__app;
  await a.enterWalk(a.spawn(), { instant: true });
  document.getElementById('walk-overlay').hidden = true;
});
await page.screenshot({ path: `${out}/walk-spawn-entrance.png` });
await page.keyboard.press('Escape');
await page.waitForFunction(() => window.__app.mode === 'overview', null, { timeout: 120000 });
check('Esc flies back to overview', true, {});

// ---- 4. phone, 400 px, touch -----------------------------------------------------------------
const phone = await browser.newContext({ viewport: { width: 400, height: 800 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
const pp = await phone.newPage();
pp.setDefaultTimeout(120000);
pp.on('pageerror', (e) => errors.push(String(e)));
pp.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await pp.goto(url);
await pp.waitForFunction(() => window.__app?.ready, null, { timeout: 120000 });
await pp.screenshot({ path: `${out}/phone-overview.png` });
const mob = await pp.evaluate(async () => {
  const a = window.__app;
  const s = a.data.spaces.find((x) => x.name === 'Main Corridor');
  a.card.show(s);
  return { card: !document.getElementById('room-card').hidden };
});
await pp.screenshot({ path: `${out}/phone-card.png` });
await pp.evaluate(() => document.getElementById('card-enter').click());
await pp.waitForFunction(() => window.__app.mode === 'walk', null, { timeout: 120000 });
const before = await pp.evaluate(() => [...window.__app.walk.pos]);
const canvas = await pp.$('canvas');
const box = await canvas.boundingBox();
// drag the joystick (left half) forward, and look with the right half
await pp.evaluate(async ({ x, y }) => {
  const c = document.querySelector('canvas');
  const fire = (type, id, cx, cy) => c.dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: 'touch', clientX: cx, clientY: cy, bubbles: true, isPrimary: id === 1 }));
  fire('pointerdown', 1, x, y);
  for (let i = 1; i <= 10; i++) fire('pointermove', 1, x, y - i * 6);
  fire('pointerdown', 2, 300, 400);
  for (let i = 1; i <= 10; i++) fire('pointermove', 2, 300 + i * 3, 400);
  fire('pointerup', 2, 330, 400);
  window.__joy = () => fire('pointerup', 1, x, y - 60);
}, { x: box.x + 90, y: box.y + 600 });
await pp.waitForTimeout(1500);
await pp.screenshot({ path: `${out}/phone-walk.png` });
await pp.evaluate(() => window.__joy());
const after = await pp.evaluate(() => ({ pos: [...window.__app.walk.pos], joystick: !document.getElementById('joystick').hidden, hud: document.getElementById('hud-space').textContent }));
check('phone 400px: joystick moves the player', mob.card && after.joystick && Math.hypot(after.pos[0] - before[0], after.pos[1] - before[1]) > 0.3,
  { before, ...after });

check('no console errors', errors.length === 0, { errors });
console.log(JSON.stringify(results, null, 1));
await browser.close();
process.exit(failed ? 1 : 0);
