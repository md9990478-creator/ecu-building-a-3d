// Captures the frames of docs/demo.gif (assembled by pipeline/tools/make_gif.py).
// Camera moves are scripted frame by frame, so the result does not depend on frame rate.
// Usage: node tests/gif-frames.mjs [url] [outDir]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const url = process.argv[2] || 'http://127.0.0.1:5199/';
const out = process.argv[3] || '../docs/frames';
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 960, height: 540 } });
await page.goto(`${url}?building=a&intro=0`);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 60000 });
await page.addStyleTag({ content: '#search, #minimap { display: none !important; }' });

let n = 0;
const snap = async () => {
  await page.waitForTimeout(250);
  await page.screenshot({ path: `${out}/f${String(n++).padStart(3, '0')}.png` });
};
const cam = (eye, tgt) => page.evaluate(([e, t]) => {
  const a = window.__app;
  a.overview.controls.target.copy(a.frame.toThree(...t));
  a.camera.position.copy(a.frame.toThree(...e));
  a.camera.lookAt(a.overview.controls.target);
  a.overview.controls.update();
}, [eye, tgt]);

// 0. the intro: plaque -> GIS layers -> walls -> furniture
for (let tt = 0.6; tt <= 16.2; tt += 0.7) {
  await page.evaluate((x) => window.__app.intro.seek(x), tt);
  await snap();
}
await page.evaluate(() => window.__app.intro.skip());
// 1. orbit around the building
const C = [38, 19, 0];
for (let i = 0; i < 3; i++) {
  const ang = -0.6 + (i / 3) * 0.5;
  await cam([C[0] + 62 * Math.cos(ang), C[1] + 62 * Math.sin(ang), 46], C);
  await snap();
}
// 2. cutaway
await page.click('#btn-cutaway');
for (let i = 0; i < 3; i++) await snap();
// 3. A104 -> nearest exit
await page.evaluate(() => {
  const a = window.__app;
  const s = a.data.spaces.find((x) => x.name === 'Room A104');
  a.card.show(s);
  document.getElementById('card-exit-route').click();
});
for (let i = 0; i < 7; i++) {
  const k = i / 6;
  await cam([24 + 6 * k, -2 + 2 * k, 30 - 6 * k], [26, 22, 0]);
  await snap();
}
// 4. evacuation view, block Stairwell (W), simulate the evacuation
await page.evaluate(() => { const a = window.__app; a.clearRoute(); a.card.hide(); document.getElementById('btn-evac').click(); });
await cam([C[0] + 34, C[1] - 46, 44], C);
await snap(); await snap();
await page.evaluate(() => window.__app.setBlocked('SE-W', true));
await snap(); await snap();
await page.evaluate(() => { const a = window.__app; a.sim.start(); });
for (let i = 0; i < 9; i++) {
  await page.evaluate(() => window.__app.sim.update(1.3));
  await snap();
}
await page.evaluate(() => { const a = window.__app; a.sim.stop(); document.getElementById('btn-evac').click(); document.getElementById('btn-cutaway').click(); });
// 5. walk into Lecture Hall A1 and climb the tiers toward the board, then turn around
await page.evaluate(async () => {
  const a = window.__app;
  const [cx, cy] = a.data.meta.hallBoard;
  await a.enterWalk({ pos: [cx + 3.2, cy + 1.3], look: [cx, cy] }, { instant: true });
  document.getElementById('walk-overlay').hidden = true;
  a.walk.start([cx + 12.2 * Math.cos(0.42), cy + 12.2 * Math.sin(0.42)], [cx, cy]);
});
for (let i = 0; i < 8; i++) {
  await page.evaluate(() => { const a = window.__app; for (let k = 0; k < 16; k++) { a.walk.step(1 / 60, { forward: 1, strafe: 0 }); a.avatar.update(a.walk.pos, a.walk.floor + 0.05, a.frame, 1 / 60); } });
  await snap();
}
// 6. the student walks out along the main corridor, under the lanterns, past the mural
await page.evaluate(() => { const a = window.__app; a.walk.start([24, 16.0], [8, 17.2]); });
for (let i = 0; i < 12; i++) {
  await page.evaluate(() => { const a = window.__app; for (let k = 0; k < 8; k++) { a.walk.step(1 / 60, { forward: 1, strafe: 0 }); a.avatar.update(a.walk.pos, a.walk.floor + 0.05, a.frame, 1 / 60); } });
  await snap();
}
console.log(`${n} frames`);
await browser.close();
