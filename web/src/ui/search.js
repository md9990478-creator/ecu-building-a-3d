// "Take me to ..." search: fuzzy match on room names and numbers ("a109", "hall", "wc").
const SYNONYMS = {
  wc: ['w.c', 'toilet', 'restroom', 'bathroom', 'washroom'],
  'lecture hall': ['hall', 'auditorium', 'a1'],
  elevator: ['lift'],
  stairwell: ['stairs', 'stair', 'staircase'],
  'meeting room': ['meeting', 'conference'],
  'data room': ['server', 'data'],
  electrical: ['electric', 'power'],
  courtyard: ['garden', 'yard'],
};

const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
const compact = (s) => norm(s).replace(/ /g, '');

function subsequence(q, s) {
  let i = 0;
  for (const ch of s) if (ch === q[i]) i++;
  return i === q.length;
}

export function scoreSpace(space, query) {
  const q = compact(query);
  if (!q) return 0;
  const name = compact(space.name);
  const words = norm(space.name).split(' ');
  let best = 0;
  if (name === q) best = 100;
  else if (words.includes(q)) best = Math.max(best, 90);
  else if (name.startsWith(q)) best = Math.max(best, 80);
  else if (words.some((w) => w.startsWith(q))) best = Math.max(best, 70);
  else if (name.includes(q)) best = Math.max(best, 60);
  for (const [key, list] of Object.entries(SYNONYMS)) {
    if (!norm(space.name).includes(key.replace('.', ' ').trim()) && !compact(space.name).includes(compact(key))) continue;
    if (list.some((w) => compact(w) === q)) best = Math.max(best, 75);
    else if (list.some((w) => compact(w).startsWith(q))) best = Math.max(best, 55);
  }
  if (!best && q.length >= 2 && subsequence(q, name)) best = 30;
  if (best && space.category === 'Service' && /corridor|lobby|passage/i.test(space.name)) best -= 15;
  return best;
}

export function searchSpaces(spaces, query, limit = 6) {
  return spaces
    .map((s) => ({ s, score: scoreSpace(s, query) }))
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score || a.s.name.localeCompare(b.s.name, 'en', { numeric: true }))
    .slice(0, limit)
    .map((r) => r.s);
}

export function createSearch(spaces, onPick) {
  const input = document.getElementById('search-input');
  const list = document.getElementById('search-results');
  let results = [];
  let active = 0;
  const render = () => {
    list.innerHTML = '';
    results.forEach((s, i) => {
      const li = document.createElement('li');
      li.textContent = s.name;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', String(i === active));
      li.addEventListener('mousedown', (e) => { e.preventDefault(); pick(i); });
      list.appendChild(li);
    });
    list.hidden = !results.length;
  };
  const pick = (i) => {
    const s = results[i];
    if (!s) return;
    input.value = s.name;
    results = [];
    render();
    input.blur();
    onPick(s);
  };
  input.addEventListener('input', () => { results = searchSpaces(spaces, input.value); active = 0; render(); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { active = Math.min(results.length - 1, active + 1); render(); e.preventDefault(); }
    if (e.key === 'ArrowUp') { active = Math.max(0, active - 1); render(); e.preventDefault(); }
    if (e.key === 'Enter') pick(active);
    if (e.key === 'Escape') { results = []; render(); input.blur(); }
    e.stopPropagation();          // typing here never moves the player
  });
  input.addEventListener('blur', () => setTimeout(() => { results = []; render(); }, 100));
  return { focus: () => input.focus(), input };
}
