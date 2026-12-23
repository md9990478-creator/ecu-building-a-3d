// Room-name labels (CSS2DRenderer). Labels that would overlap are hidden, most important first,
// so zooming in reveals more of them.
import * as THREE from 'three';
import { CONFIG } from '../config.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';

const PRIORITY = { building: 9, rotunda: 7, lecture_hall: 6, office: 5, link: 2, classroom: 5, meeting: 5, courtyard: 4, wc: 3, stair: 3, external_stair: 2,
  data: 2, electrical: 2, elevator: 2, lobby: 1, corridor: 0 };

export function createLabels(scene, frame, container, site) {
  const renderer = new CSS2DRenderer();
  renderer.setSize(window.innerWidth, window.innerHeight);
  Object.assign(renderer.domElement.style, { position: 'fixed', inset: '0', pointerEvents: 'none' });
  renderer.domElement.id = 'labels';
  // right after the canvas, so every UI panel stays on top of the labels
  container.insertBefore(renderer.domElement, document.getElementById('app').nextSibling);

  const group = new THREE.Group();
  group.name = 'labels';
  const items = scene.spaces.map((s) => {
    const el = document.createElement('div');
    el.className = `label label-${s.kind}`;
    el.textContent = s.name;
    const obj = new CSS2DObject(el);
    obj.position.copy(frame.toThree(s.label[0], s.label[1] + (s.kind === 'rotunda' ? 5.5 : 0), s.kind === 'rotunda' ? 4 : 1.4));
    group.add(obj);
    return { s, el, obj, prio: PRIORITY[s.kind] ?? 1, w: 0, h: 0 };
  });
  // the names of the buildings, only from far away
  if (site.campus) {
    for (const b of site.buildings) {
      const el = document.createElement('div');
      el.className = 'label label-building';
      el.textContent = b.name;
      const obj = new CSS2DObject(el);
      const [x0, y0, x1, y1] = b.outlineBounds;
      const y = b.id === 'A' ? y0 + (y1 - y0) * 0.12 : y1 - (y1 - y0) * 0.02;
      obj.position.copy(frame.toThree((x0 + x1) / 2, y, 6));
      group.add(obj);
      items.push({ s: { name: b.name, area_m2: 1e4 }, el, obj, prio: PRIORITY.building, w: 0, h: 0, far: true });
    }
  }
  let pinned = new Set();
  const order = () => items.sort((a, b) => pinned.has(b.s.name) - pinned.has(a.s.name) || b.prio - a.prio || b.s.area_m2 - a.s.area_m2);
  items.sort((a, b) => b.prio - a.prio || b.s.area_m2 - a.s.area_m2);

  let enabled = true;
  let t = 0;
  const v = new THREE.Vector3();

  function declutter(camera) {
    const isFar = camera.position.length() > CONFIG.campus.buildingLabelDistance;
    const W = window.innerWidth; const H = window.innerHeight;
    const shown = [];
    for (const it of items) {
      v.copy(it.obj.position).project(camera);
      const visibleSide = v.z < 1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1 && (!it.far || isFar) && !(site.campus && isFar && it.prio < 2 && !pinned.has(it.s.name));
      if (!it.w) { it.w = it.el.offsetWidth || it.s.name.length * 7; it.h = it.el.offsetHeight || 18; }
      const x = (v.x * 0.5 + 0.5) * W; const y = (-v.y * 0.5 + 0.5) * H;
      const r = [x - it.w / 2 - 3, y - it.h / 2 - 2, x + it.w / 2 + 3, y + it.h / 2 + 2];
      const free = visibleSide && !shown.some((o) => r[0] < o[2] && r[2] > o[0] && r[1] < o[3] && r[3] > o[1]);
      it.el.classList.toggle('hidden', !free);
      if (free) shown.push(r);
    }
    return shown.length;
  }

  return {
    group,
    get enabled() { return enabled; },
    // the start and the destination of the current route always keep their label
    pin(names) {
      pinned = new Set(names);
      for (const it of items) it.el.classList.toggle('pinned', pinned.has(it.s.name));
      for (const it of items) it.w = 0;
      order();
    },
    setEnabled(on) { enabled = on; group.visible = on; renderer.domElement.style.display = on ? '' : 'none'; },
    resize() { renderer.setSize(window.innerWidth, window.innerHeight); },
    render(sceneObj, camera, dt, active) {
      const on = enabled && active;
      renderer.domElement.style.display = on ? '' : 'none';
      if (!on) return;
      t += dt;
      if (t > 0.1) { t = 0; this.count = declutter(camera); }
      renderer.render(sceneObj, camera);
    },
    count: 0,
  };
}
