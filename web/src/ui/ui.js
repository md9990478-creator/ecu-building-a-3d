// Title block, toolbar and hover tooltip.
export function initUI({ onCutaway, onFloorLook, onPlan }) {
  const $ = (id) => document.getElementById(id);

  const toggle = (id, cb) => {
    const b = $(id);
    b.addEventListener('click', () => {
      const on = b.getAttribute('aria-pressed') !== 'true';
      b.setAttribute('aria-pressed', String(on));
      cb(on, b);
    });
  };
  toggle('btn-cutaway', (on) => onCutaway(on));
  toggle('btn-floors', (on, b) => {
    b.textContent = on ? 'Floors: Data colors' : 'Floors: Realistic';
    onFloorLook(on ? 'data' : 'realistic');
  });
  toggle('btn-plan', (on) => onPlan(on));

  const tip = $('tooltip');
  return {
    tooltip(space, x, y) {
      if (!space) { tip.hidden = true; return; }
      tip.hidden = false;
      tip.textContent = space.name;
      tip.style.transform = `translate(${x + 14}px, ${y + 14}px)`;
    },
    hideLoading() {
      const l = $('loading');
      l.classList.add('done');
      setTimeout(() => l.remove(), 500);
    },
  };
}
