// Evacuation simulation: people start at the seats of every room (plus a few in rooms without
// seats), walk to the room's best door and then along the shortest network path to the nearest
// OPEN way out. Free flow at ~1.3 m/s: no congestion or queuing is modelled (stated in the UI).
import * as THREE from 'three';
import { CONFIG } from '../config.js';
import { inPolygon } from '../build/geo.js';

function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

export function createSim(scene, frame, graph, floorAt, site) {
  const S = CONFIG.sim;
  const group = new THREE.Group();
  group.name = 'sim';
  let mesh = null;
  let agents = [];
  let t = 0;
  let running = false;
  let listeners = [];
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const one = new THREE.Vector3(1, 1, 1);
  const zero = new THREE.Vector3(0, 0, 0);
  const color = new THREE.Color();

  function plan() {
    const rand = rng(7);
    const { dist, prev } = graph.fromWaysOut();
    const seats = new Map();
    for (const f of scene.furniture) {
      if (!['desk_chair', 'hall_seat', 'office_chair'].includes(f.type)) continue;
      if (!seats.has(f.space)) seats.set(f.space, []);
      seats.get(f.space).push(f.pos);
    }
    const out = [];
    for (const s of scene.spaces) {
      const doors = graph.doorsOf(s.name).filter((id) => dist.has(id));
      if (!doors.length || s.kind === 'courtyard' || site.isCirculation(s)) continue;
      const list = seats.get(s.name) || [];
      let starts;
      if (list.length) {
        const n = Math.max(1, Math.round(list.length * S.occupancy));
        starts = [...list].sort(() => rand() - 0.5).slice(0, n);
      } else {
        const n = s.kind === 'wc' ? 2 : 1;
        const xs = s.outer.map((p) => p[0]); const ys = s.outer.map((p) => p[1]);
        starts = [];
        for (let tries = 0; starts.length < n && tries < 200; tries++) {
          const p = [Math.min(...xs) + rand() * (Math.max(...xs) - Math.min(...xs)), Math.min(...ys) + rand() * (Math.max(...ys) - Math.min(...ys))];
          if (inPolygon(p, s) && inPolygon(p, { outer: s.outer.map(([x, y]) => [x, y]), holes: [] })) starts.push(p);
        }
      }
      for (const p of starts) {
        // best door for this person: straight walk to the door + network walk from it
        let best = null;
        for (const id of doors) {
          const dp = graph.nodes.get(id).pos;
          const d = Math.hypot(p[0] - dp[0], p[1] - dp[1]) + dist.get(id);
          if (!best || d < best.d) best = { id, d };
        }
        const ids = graph.pathTo(prev, best.id).reverse();          // door -> way out
        const pts = [p, ...ids.map((id) => graph.nodes.get(id).pos)];
        const cum = [0];
        for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
        out.push({
          space: s.name, pts, cum, length: cum.at(-1), wayOut: ids.at(-1),
          speed: S.speed * (1 + (rand() - 0.5) * 2 * S.speedJitter), delay: rand() * S.reaction, done: false, t: 0,
        });
      }
    }
    return out;
  }

  function at(a, s) {
    let i = 1;
    while (i < a.cum.length - 1 && a.cum[i] < s) i++;
    const s0 = a.cum[i - 1]; const L = a.cum[i] - s0 || 1;
    const k = Math.min(1, Math.max(0, (s - s0) / L));
    const p = a.pts[i - 1]; const r = a.pts[i];
    return [p[0] + (r[0] - p[0]) * k, p[1] + (r[1] - p[1]) * k];
  }

  function stats() {
    const out = agents.filter((a) => a.done).length;
    const last = agents.reduce((b, a) => (!b || a.length / a.speed + a.delay > b.length / b.speed + b.delay ? a : b), null);
    const perExit = {};
    for (const a of agents) perExit[a.wayOut] = (perExit[a.wayOut] || 0) + 1;
    return { t, total: agents.length, out, running, last, perExit,
      predicted: last ? last.length / last.speed + last.delay : 0 };
  }

  return {
    group,
    get running() { return running; },
    on(f) { listeners.push(f); },
    start() {
      this.stop();
      agents = plan();
      const geo = new THREE.CapsuleGeometry(S.radius, S.height - 2 * S.radius, 4, 10);
      geo.translate(0, S.height / 2, 0);
      mesh = new THREE.InstancedMesh(geo, new THREE.MeshStandardMaterial({ roughness: 0.6 }), agents.length);
      mesh.castShadow = false;
      agents.forEach((a, i) => mesh.setColorAt(i, color.set(S.colors[i % S.colors.length])));
      group.add(mesh);
      t = 0;
      running = true;
      this.update(0);
      return stats();
    },
    stop() {
      running = false;
      if (mesh) { group.remove(mesh); mesh.geometry.dispose(); mesh.material.dispose(); mesh = null; }
      agents = [];
      t = 0;
      for (const f of listeners) f(stats());
    },
    update(dt) {
      if (!running) return;
      t += dt * S.speedup;
      agents.forEach((a, i) => {
        const s = Math.max(0, (t - a.delay) * a.speed);
        if (s >= a.length) {
          if (!a.done) { a.done = true; a.t = a.delay + a.length / a.speed; }
          m.compose(zero, q, zero);
        } else {
          const [x, y] = at(a, s);
          m.compose(frame.toThree(x, y, floorAt(x, y) + CONFIG.floorThickness), q, one);
        }
        mesh.setMatrixAt(i, m);
      });
      mesh.instanceMatrix.needsUpdate = true;
      if (agents.every((a) => a.done)) running = false;
      for (const f of listeners) f(stats());
    },
    stats,
  };
}
