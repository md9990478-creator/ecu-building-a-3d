// Close-up screenshots. Views are given in DATA meters: [name, [X, Y, h] eye, [X, Y, h] target].
// Usage: node tests/closeup.mjs '<json views>' outDir [url]
import { chromium } from 'playwright';
const views = JSON.parse(process.argv[2]);
const out = process.argv[3] || 'screenshots';
const url = process.argv[4] || 'http://127.0.0.1:5199/?building=a';
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1400, height: 860 } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 60000 });
for (const [name, eye, tgt, fov] of views) {
  await page.evaluate(([e, t, f]) => {
    const { camera, overview, frame } = window.__app;
    camera.fov = f || 40; camera.updateProjectionMatrix();
    overview.controls.minDistance = 0.1;
    overview.controls.target.copy(frame.toThree(...t));
    camera.position.copy(frame.toThree(...e));
    overview.controls.update();
  }, [eye, tgt, fov]);
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${out}/${name}.png` });
}
console.log(JSON.stringify({ errors }));
await browser.close();
