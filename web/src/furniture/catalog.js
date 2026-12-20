// Procedural furniture: every type is a list of simple parts (boxes, cylinders, spheres, cones).
// This is the ONE place to change how furniture looks. To swap in glTF models later, replace a
// type's builder here (or skip it and load a model in furniture/index.js) — layout stays in Python.
//
// Local frame of an item (three.js): x across its width, y up, FRONT = -z.
// Part: { s: 'box'|'cyl'|'sph'|'cone', m: 'matte'|'metal'|'glow', c: color, p: [x,y,z], d: [sx,sy,sz], r?: [rx,ry,rz] }
// Rod:  { rod: [[x,y,z],[x,y,z]], rad, m, c }   (a cylinder between two points)
import { CONFIG } from '../config.js';

const K = CONFIG.furnitureColors;
const box = (p, d, c, m = 'matte', r) => ({ s: 'box', p, d, c, m, r });
const cyl = (p, radius, h, c, m = 'matte') => ({ s: 'cyl', p, d: [radius, h, radius], c, m });
const sph = (p, radius, c, sy = 1) => ({ s: 'sph', p, d: [radius, radius * sy, radius], c, m: 'matte' });
const rod = (a, b, rad, c = K.metal, m = 'metal') => ({ rod: [a, b], rad, c, m });

function chair(z0, seat = K.chairSeat) {
  return [
    box([0, 0.47, z0], [0.48, 0.07, 0.46], seat),
    box([0, 0.8, z0 + 0.22], [0.46, 0.5, 0.05], seat),
    cyl([0, 0.23, z0], 0.03, 0.42, K.metal, 'metal'),
    cyl([0, 0.03, z0], 0.27, 0.04, K.dark),
  ];
}

export const CATALOG = {
  desk_chair: () => [
    box([0, 0.735, -0.2], [0.6, 0.03, 0.5], K.deskTop),
    box([-0.28, 0.36, -0.2], [0.03, 0.72, 0.46], K.frame),
    box([0.28, 0.36, -0.2], [0.03, 0.72, 0.46], K.frame),
    box([0, 0.55, -0.43], [0.54, 0.3, 0.02], K.frame),
    box([0, 0.45, 0.25], [0.42, 0.04, 0.4], K.studentSeat),
    box([0, 0.68, 0.44], [0.42, 0.34, 0.03], K.studentSeat),
    box([-0.19, 0.22, 0.25], [0.025, 0.44, 0.36], K.metal, 'metal'),
    box([0.19, 0.22, 0.25], [0.025, 0.44, 0.36], K.metal, 'metal'),
  ],
  teacher_desk: ([w, d]) => [
    box([0, 0.74, 0], [w, 0.04, d], K.deskTop),
    box([-w / 2 + 0.03, 0.36, 0], [0.04, 0.72, d - 0.04], K.frame),
    box([w / 2 - 0.03, 0.36, 0], [0.04, 0.72, d - 0.04], K.frame),
    box([0, 0.47, -d / 2 + 0.04], [w - 0.08, 0.5, 0.02], K.frame),
  ],
  teacher_chair: () => chair(0, K.chairSeat),
  office_chair: () => chair(0, K.officeSeat),
  whiteboard: ([w, , h]) => [
    box([0, h / 2, 0], [w, h, 0.04], K.metal, 'metal'),
    box([0, h / 2, -0.021], [w - 0.05, h - 0.05, 0.005], K.board),
    box([0, 0.02, -0.05], [w * 0.6, 0.025, 0.06], K.metal, 'metal'),
  ],
  projector_screen: ([w, , h]) => [
    box([0, h + 0.05, 0.01], [w + 0.2, 0.12, 0.12], K.dark),
    box([0, h / 2 + 0.05, -0.01], [w, h, 0.01], K.screen),
  ],
  hall_seat: () => [
    box([0, 0.45, 0.05], [0.5, 0.08, 0.45], K.hallSeat),
    box([0, 0.76, 0.27], [0.5, 0.52, 0.06], K.hallSeat, 'matte', [-0.12, 0, 0]),
    box([-0.26, 0.3, 0.05], [0.04, 0.6, 0.5], K.frame),
    box([0.26, 0.3, 0.05], [0.04, 0.6, 0.5], K.frame),
    box([0.12, 0.7, -0.17], [0.3, 0.02, 0.24], K.deskTop),
  ],
  lectern: () => [
    box([0, 0.5, 0], [0.6, 1.0, 0.5], K.woodDark),
    box([0, 1.04, -0.02], [0.64, 0.04, 0.52], K.woodDark, 'matte', [0.25, 0, 0]),
  ],
  meeting_table: ([w, d]) => [
    box([0, 0.73, 0], [w, 0.05, d], K.deskTop),
    box([0, 0.36, d / 2 - 0.6], [0.5, 0.7, 0.4], K.frame),
    box([0, 0.36, -d / 2 + 0.6], [0.5, 0.7, 0.4], K.frame),
  ],
  wall_screen: ([w, , h]) => [
    box([0, h / 2, 0], [w, h, 0.05], K.dark),
    box([0, h / 2, -0.026], [w - 0.06, h - 0.06, 0.002], K.screenOn),
  ],
  wc_stall: ([w, d]) => [
    box([-w / 2 + 0.015, 1.07, 0], [0.03, 1.85, d], K.partition),
    box([w / 2 - 0.015, 1.07, 0], [0.03, 1.85, d], K.partition),
    box([-0.08, 1.05, -d / 2 + 0.02], [0.62, 1.8, 0.03], K.partitionDoor),
    box([w / 2 - 0.13, 1.07, -d / 2 + 0.02], [0.22, 1.85, 0.03], K.partition),
    cyl([0, 0.2, d / 2 - 0.45], 0.19, 0.4, K.porcelain),
    box([0, 0.55, d / 2 - 0.12], [0.4, 0.35, 0.18], K.porcelain),
  ],
  sink_counter: ([w, d]) => {
    const parts = [
      box([0, 0.85, 0], [w, 0.05, d], K.counter),
      box([0, 0.42, 0.02], [w - 0.05, 0.8, d - 0.06], K.cabinetLight),
    ];
    const n = Math.max(1, Math.round(w / 0.8));
    for (let i = 0; i < n; i++) {
      const x = -w / 2 + (w / n) * (i + 0.5);
      parts.push(cyl([x, 0.875, -0.02], 0.18, 0.03, K.porcelain));
      parts.push(cyl([x, 0.95, d / 2 - 0.1], 0.015, 0.16, K.metal, 'metal'));
    }
    return parts;
  },
  mirror: ([w, , h]) => [box([0, h / 2, 0], [w, h, 0.01], K.mirror, 'metal')],
  elevator_door: ([w]) => [
    box([-w / 4, 1.09, 0], [w / 2 - 0.01, 2.18, 0.04], K.brushed, 'metal'),
    box([w / 4, 1.09, 0], [w / 2 - 0.01, 2.18, 0.04], K.brushed, 'metal'),
    box([0, 2.22, 0], [w + 0.1, 0.08, 0.14], K.metal, 'metal'),
  ],
  door_frame: ([w, d, h]) => [
    box([-w / 2 - 0.04, (h + 0.1) / 2, 0], [0.08, h + 0.1, d], K.frameDark),
    box([w / 2 + 0.04, (h + 0.1) / 2, 0], [0.08, h + 0.1, d], K.frameDark),
    box([0, h + 0.06, 0], [w + 0.16, 0.12, d], K.frameDark),
  ],
  door_leaf: ([w, d, h]) => [
    box([0, h / 2, 0], [w, h, d], K.doorLeaf),
    box([w / 2 - 0.1, 1.0, -d / 2 - 0.02], [0.12, 0.025, 0.03], K.metal, 'metal'),
    box([w / 2 - 0.1, 1.0, d / 2 + 0.02], [0.12, 0.025, 0.03], K.metal, 'metal'),
  ],
  // red paper lantern: glowing body, gold caps, tassel, cord up to the ceiling
  lantern: (s, it, wallH) => [
    { s: 'sph', p: [0, 0.42, 0], d: [0.26, 0.33, 0.26], c: K.lantern, m: 'glow' },     // lit from inside
    cyl([0, 0.76, 0], 0.13, 0.06, K.gold, 'metal'),
    cyl([0, 0.08, 0], 0.11, 0.06, K.gold, 'metal'),
    cyl([0, -0.06, 0], 0.025, 0.22, K.tassel),
    rod([0, 0.79, 0], [0, wallH - it.z, 0], 0.008, K.dark, 'matte'),
  ],
  lantern_post: () => [
    cyl([0, 0.06, 0], 0.22, 0.12, K.concrete),
    cyl([0, 1.0, 0], 0.045, 1.9, K.dark, 'metal'),
    box([0, 1.98, 0], [0.5, 0.04, 0.04], K.dark, 'metal'),
    { s: 'sph', p: [0.2, 1.7, 0], d: [0.17, 0.21, 0.17], c: K.lantern, m: 'glow' },
    cyl([0.2, 1.93, 0], 0.08, 0.04, K.gold, 'metal'),
  ],
  mural: ([w, d, h]) => [
    box([0, h / 2, 0.01], [w + 0.16, h + 0.16, d], K.muralFrame),
  ],
  call_panel: () => [
    box([0, 0.15, 0], [0.12, 0.3, 0.02], K.brushed, 'metal'),
    box([0, 0.2, -0.012], [0.035, 0.035, 0.01], K.ledOn, 'glow'),
    box([0, 0.1, -0.012], [0.035, 0.035, 0.01], K.ledWhite, 'glow'),
  ],
  cabinet: ([w, d, h]) => [
    box([0, h / 2, 0], [w - 0.02, h, d - 0.02], K.cabinet),
    box([0, h / 2, -d / 2 + 0.005], [0.01, h - 0.1, 0.004], K.dark),
    box([0.08, h * 0.55, -d / 2 - 0.01], [0.02, 0.18, 0.02], K.metal, 'metal'),
  ],
  server_rack: ([w, d, h]) => {
    const parts = [
      box([0, h / 2, 0], [w, h, d], K.rack),
      box([0, h / 2, -d / 2 - 0.005], [w - 0.06, h - 0.1, 0.01], K.rackDoor, 'metal'),
    ];
    for (let y = 0.25; y < h - 0.15; y += 0.11) {
      for (const x of [-0.2, -0.14, 0.14, 0.2]) parts.push({ ...box([x, y, -d / 2 - 0.012], [0.025, 0.018, 0.006], K.ledOn, 'glow'), led: true });
    }
    return parts;
  },
  tree: () => [
    cyl([0, 1.1, 0], 0.13, 2.2, K.trunk),
    sph([0, 2.9, 0], 1.45, K.leaf, 0.9),
    sph([0.4, 3.8, 0.2], 1.0, K.leafLight, 0.9),
  ],
  bench: ([w, d]) => [
    box([0, 0.43, 0], [w, 0.06, d], K.wood),
    box([-w / 2 + 0.2, 0.2, 0], [0.08, 0.4, d - 0.05], K.concrete),
    box([w / 2 - 0.2, 0.2, 0], [0.08, 0.4, d - 0.05], K.concrete),
  ],
  planter: ([w, d]) => [
    box([0, 0.25, 0], [w, 0.5, d], K.concrete),
    sph([0, 0.7, 0], w * 0.48, K.leaf, 0.7),
  ],
  paving: ([w, d, h]) => [box([0, h / 2, 0], [w, h, d], K.paving)],
  plant: () => [
    cyl([0, 0.2, 0], 0.2, 0.4, K.pot),
    sph([0, 0.85, 0], 0.38, K.leaf, 1.2),
  ],
  extinguisher: () => [
    cyl([0, 0.45, 0], 0.085, 0.52, K.red),
    cyl([0, 0.75, 0], 0.03, 0.08, K.dark),
    box([0, 0.5, 0.09], [0.14, 0.6, 0.02], K.dark),
  ],
  sign: ([w, d, h]) => [box([0, h / 2, 0.003], [w + 0.02, h + 0.02, d], K.signBack)],
  hanging_sign: ([w, d, h], it, wallH) => [
    box([0, h / 2, 0], [w, h, d], K.signBack),
    rod([-w / 2 + 0.1, h, 0], [-w / 2 + 0.1, wallH - it.z, 0], 0.01),
    rod([w / 2 - 0.1, h, 0], [w / 2 - 0.1, wallH - it.z, 0], 0.01),
  ],

  // Stairs: visual only (the player cannot climb). The flight starts at its back edge (+z, landing side)
  // and runs toward the front (-z). "down" flights sit in a pit cut out of the floor.
  stair_flight: ([w, R], it) => {
    const n = it.steps;
    const rise = (it.size[2]) / n;
    const t = R / n;
    const parts = [];
    const sw = w - 0.2;
    if (it.dir === 'up') {
      for (let i = 0; i < n; i++) {
        const h = (i + 1) * rise;
        parts.push(box([0, h / 2, R / 2 - (i + 0.5) * t], [sw, h, t], K.step));
        parts.push(box([0, h - 0.005, R / 2 - i * t - 0.02], [sw, 0.012, 0.04], K.nosing));
      }
      for (const sx of [-1, 1]) {
        const x = sx * (w / 2 - 0.08);
        parts.push(rod([x, rise + 0.9, R / 2 - 0.15], [x, n * rise + 0.9, -R / 2 + 0.15], 0.025));
        for (const k of [0, Math.floor(n / 2), n - 1]) {
          const z = R / 2 - (k + 0.5) * t;
          parts.push(rod([x, (k + 1) * rise, z], [x, (k + 1) * rise + 0.9 + (0.5 * rise), z], 0.018));
        }
      }
      // side walls of the flight (visible stringers)
      for (const sx of [-1, 1]) parts.push(box([sx * (w / 2 - 0.05), n * rise / 2, 0], [0.1, n * rise, R], K.stringer));
    } else {
      const D = n * rise + 0.15;
      for (let i = 0; i < n; i++) {
        const top = -(i + 1) * rise;
        parts.push(box([0, (top - D) / 2, R / 2 - (i + 0.5) * t], [sw, D + top, t], K.step));
      }
      parts.push(box([0, -D / 2 + 0.025, -R / 2 + 0.05], [w, D + 0.05, 0.1], K.pitWall));
      for (const sx of [-1, 1]) {
        const x = sx * (w / 2 - 0.05);
        parts.push(box([x, -D / 2 + 0.025, 0], [0.1, D + 0.05, R], K.pitWall));
        parts.push(rod([x, 1.0, R / 2 - 0.05], [x, 1.0, -R / 2 + 0.05], 0.025));
        for (const z of [R / 2 - 0.05, 0, -R / 2 + 0.05]) parts.push(rod([x, 0.05, z], [x, 1.0, z], 0.018));
      }
    }
    return parts;
  },
};
