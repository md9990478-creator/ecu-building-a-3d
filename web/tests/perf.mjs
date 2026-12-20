// Frame-rate check on this machine's real GPU (not the software renderer the other tests use).
// Usage: node tests/perf.mjs [url]
import { chromium } from 'playwright';
const url = process.argv[2] || 'http://127.0.0.1:5199/';
const browser = await chromium.launch({
  headless: true,
  args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11', '--enable-unsafe-webgpu', '--disable-frame-rate-limit'],
});
const out = {};
for (const [name, vp, dpr] of [['laptop 1600x900 @1x', { width: 1600, height: 900 }, 1], ['laptop 1600x900 @2x', { width: 1600, height: 900 }, 2]]) {
  const page = await browser.newPage({ viewport: vp, deviceScaleFactor: dpr });
  await page.goto(url);
  await page.waitForFunction(() => window.__app?.ready, null, { timeout: 60000 });
  const gpu = await page.evaluate(() => {
    const gl = window.__app.renderer.getContext();
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  });
  const measure = (setup) => page.evaluate(async (s) => {
    const a = window.__app;
    // eslint-disable-next-line no-new-func
    await new Function('a', `return (async () => { ${s} })()`)(a);
    await new Promise((r) => setTimeout(r, 4000));   // let adaptive resolution settle
    const info = a.renderer.info;
    let n = 0; const t0 = performance.now();
    await new Promise((res) => { const f = () => { n++; if (performance.now() - t0 < 3000) requestAnimationFrame(f); else res(); }; requestAnimationFrame(f); });
    return { fps: Math.round(n / ((performance.now() - t0) / 1000)), calls: info.render.calls, tris: info.render.triangles, pixelRatio: a.pixelRatio };
  }, setup);
  out[name] = {
    gpu,
    overview: await measure("a.overview.setView('SE', 80); a.overview.controls.autoRotate = true; a.overview.controls.autoRotateSpeed = 6;"),
    cutaway: await measure("document.getElementById('btn-cutaway').click();"),
    walkHall: await measure("document.getElementById('btn-cutaway').click(); a.overview.controls.autoRotate = false; const s = a.data.spaces.find((x) => x.name === 'Lecture Hall A1'); await a.enterWalk(a.entryFor(s), { instant: true }); document.getElementById('walk-overlay').hidden = true;"),
    walkCorridor: await measure("await a.exitWalk({ instant: true }); await a.enterWalk(a.spawn(), { instant: true }); a.walk.start([30, 16.3], [10, 16.3]);"),
  };
  await page.close();
}
console.log(JSON.stringify(out, null, 1));
await browser.close();
