// Fetch JSON with real download progress shown on the loading screen.
export async function loadJSON(url) {
  const bar = document.getElementById('loading-bar');
  const text = document.getElementById('loading-text');
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  const total = Number(res.headers.get('content-length')) || 0;
  if (!res.body || !total) {
    bar.style.width = '100%';
    return res.json();
  }
  const reader = res.body.getReader();
  const chunks = [];
  let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    got += value.length;
    const pct = Math.min(100, Math.round((got / total) * 100));
    bar.style.width = `${pct}%`;
    text.textContent = `Loading building data… ${pct}%`;
  }
  text.textContent = 'Building the 3D model…';
  return JSON.parse(new TextDecoder().decode(await new Blob(chunks).arrayBuffer()));
}
