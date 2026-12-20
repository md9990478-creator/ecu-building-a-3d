// Touch walk controls: a virtual joystick on the left half moves, dragging on the right half looks.
import { CONFIG } from '../config.js';

export const isTouch = () => window.matchMedia('(pointer: coarse)').matches || navigator.maxTouchPoints > 0;

export function createTouch(dom, onLook) {
  const base = document.getElementById('joystick');
  const knob = base.querySelector('.knob');
  const R = CONFIG.walk.joystickRadius;
  let enabled = false;
  let stick = null;          // { id, x0, y0, dx, dy }
  let lookPtr = null;        // { id, x, y }

  dom.addEventListener('pointerdown', (e) => {
    if (!enabled || e.pointerType === 'mouse') return;
    if (e.clientX < window.innerWidth / 2 && !stick) {
      stick = { id: e.pointerId, x0: e.clientX, y0: e.clientY, dx: 0, dy: 0 };
      base.style.left = `${e.clientX - R}px`;
      base.style.top = `${e.clientY - R}px`;
      base.classList.add('on');
    } else if (!lookPtr) {
      lookPtr = { id: e.pointerId, x: e.clientX, y: e.clientY };
    }
    try { dom.setPointerCapture(e.pointerId); } catch { /* synthetic or already released pointer */ }
  });
  dom.addEventListener('pointermove', (e) => {
    if (stick && e.pointerId === stick.id) {
      let dx = e.clientX - stick.x0;
      let dy = e.clientY - stick.y0;
      const l = Math.hypot(dx, dy);
      if (l > R) { dx *= R / l; dy *= R / l; }
      stick.dx = dx; stick.dy = dy;
      knob.style.transform = `translate(${dx}px, ${dy}px)`;
    } else if (lookPtr && e.pointerId === lookPtr.id) {
      onLook(e.clientX - lookPtr.x, e.clientY - lookPtr.y, CONFIG.walk.touchLookSpeed);
      lookPtr.x = e.clientX; lookPtr.y = e.clientY;
    }
  });
  const end = (e) => {
    if (stick && e.pointerId === stick.id) {
      stick = null;
      knob.style.transform = '';
      base.classList.remove('on');
      base.style.left = ''; base.style.top = '';
    }
    if (lookPtr && e.pointerId === lookPtr.id) lookPtr = null;
  };
  dom.addEventListener('pointerup', end);
  dom.addEventListener('pointercancel', end);

  return {
    setEnabled(on) {
      enabled = on;
      base.hidden = !on;
      if (!on) { stick = null; lookPtr = null; }
    },
    input() {
      if (!stick) return null;
      const m = Math.hypot(stick.dx, stick.dy) / R;
      return { forward: -stick.dy / R, strafe: stick.dx / R, run: m > 0.95 };
    },
  };
}
