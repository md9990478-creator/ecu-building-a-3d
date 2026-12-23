// Building A by default (pass a url without ?building=a for the campus). Saves video/assets/furniture.glb (generated furniture, signs, murals) for the Blender film.
import { chromium } from 'playwright';
import { writeFileSync } from 'node:fs';
const url = process.argv[2] || 'http://127.0.0.1:5199/?building=a&intro=0';
const out = process.argv[3] || '../video/assets/furniture.glb';
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage();
await page.goto(url);
await page.waitForFunction(() => window.__app?.ready, null, { timeout: 60000 });
const bytes = await page.evaluate(async () => Array.from(await window.__app.exportFurnitureGLB()));
writeFileSync(out, Buffer.from(bytes));
console.log(`${out}: ${(bytes.length / 1e6).toFixed(1)} MB`);
await browser.close();
