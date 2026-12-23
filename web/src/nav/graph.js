// Navigation graph built from scene.network (the notebook's networkx graph G, exported as is):
// nodes = doors, junctions, stair entries, exits; edges = corridor segments weighted by length.
// Dijkstra (single- or multi-source) answers "nearest way out" and "take me to ...".

import { inPolygon } from '../build/geo.js';

// `site` (site.js) decides what "step-free" means: Building A alone uses its ground-level exits, the
// campus uses the nearest elevator (the 1st floor is above the ground floor).
export function createGraph(scene, site) {
  const nodes = new Map(scene.network.nodes.map((n) => [n.id, n]));
  const adj = new Map([...nodes.keys()].map((id) => [id, []]));
  const edges = scene.network.edges;
  for (const e of edges) {
    adj.get(e.a).push({ to: e.b, len: e.length });
    adj.get(e.b).push({ to: e.a, len: e.length });
  }
  const allWaysOut = [...scene.waysOut];
  // Ways out closed in the "what if" view. A blocked way out is no longer a destination, but its node
  // can still be walked through (e.g. Room A113's door opens onto the landing of the SE stairwell).
  const blocked = new Set();
  // Step-free mode: only the building exits (at grade) count as ways out; stairs do not.
  // Stair-entry nodes stay walkable: they are the flat landings in front of the flights.
  let stepFree = false;
  const open = () => (stepFree && site.campus ? [...site.elevators]
    : allWaysOut.filter((id) => !blocked.has(id) && (!stepFree || nodes.get(id).type === 'Exit')));
  const doorWidth = new Map(scene.doors.map((d) => [d.name, d.width]));
  const doorsOf = (space) => scene.doors.filter((d) => d.connects_to === space).map((d) => d.name);

  // where a route to (or from) a space ends: its doors, or for corridors and links on the campus the
  // network node in the middle of it
  const middle = new Map();
  function nodesOf(space) {
    if (!site.campus || !site.isCirculation(space)) return doorsOf(space.name);
    if (!middle.has(space.name)) {
      let best = null;
      for (const n of nodes.values()) {
        if (!['Junction', 'Link', 'Vertex'].includes(n.type) || !inPolygon(n.pos, space)) continue;
        const d = Math.hypot(n.pos[0] - space.label[0], n.pos[1] - space.label[1]);
        if (!best || d < best.d) best = { id: n.id, d };
      }
      middle.set(space.name, best ? [best.id] : doorsOf(space.name));
    }
    return middle.get(space.name);
  }
  // links a route crosses from one building to the other: it passes every opening of the link
  const linksOn = (ids) => site.links.filter((l) => l.openings.every((o) => ids.includes(o)))
    .sort((a, b) => ids.indexOf(a.openings[0]) - ids.indexOf(b.openings[0]));

  // sources: Map(nodeId -> initial distance). Returns dist, prev, and the source each node came from.
  function dijkstra(sources) {
    const dist = new Map();
    const prev = new Map();
    const origin = new Map();
    const done = new Set();
    for (const [id, d] of sources) { dist.set(id, d); origin.set(id, id); }
    for (;;) {
      let u = null;
      let best = Infinity;
      for (const [id, d] of dist) if (!done.has(id) && d < best) { best = d; u = id; }
      if (u === null) break;
      done.add(u);
      for (const { to, len } of adj.get(u)) {
        const nd = best + len;
        if (nd < (dist.get(to) ?? Infinity)) {
          dist.set(to, nd); prev.set(to, u); origin.set(to, origin.get(u));
        }
      }
    }
    return { dist, prev, origin };
  }

  function pathTo(prev, target) {
    const ids = [target];
    while (prev.has(ids[0])) ids.unshift(prev.get(ids[0]));
    return ids;
  }

  // nearest point of the network to (x, y): the edge, the foot point and the distances to both ends
  function snap([x, y]) {
    let best = null;
    for (const e of edges) {
      const a = nodes.get(e.a).pos; const b = nodes.get(e.b).pos;
      const dx = b[0] - a[0]; const dy = b[1] - a[1];
      const L2 = dx * dx + dy * dy || 1e-12;
      const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / L2));
      const fx = a[0] + t * dx; const fy = a[1] + t * dy;
      const d = Math.hypot(x - fx, y - fy);
      if (!best || d < best.d) best = { d, e, foot: [fx, fy], da: t * e.length, db: (1 - t) * e.length };
    }
    return best;
  }

  // A route start: from a room (its doors), from a node, or from a free point (snapped to the network).
  // Returns { sources: Map, prefix(nodeId) -> leading points }.
  function startFrom({ space, point, node, nodeIds, insideSpace }) {
    if (nodeIds) return { sources: new Map(nodeIds.map((id) => [id, 0])), prefix: () => [] };
    if (node) return { sources: new Map([[node, 0]]), prefix: () => [] };
    if (space || insideSpace) {
      const ds = doorsOf(space || insideSpace);
      if (ds.length) {
        const sources = new Map(ds.map((id) => {
          const p = nodes.get(id).pos;
          return [id, point ? Math.hypot(point[0] - p[0], point[1] - p[1]) : 0];
        }));
        return { sources, prefix: () => (point ? [point] : []) };
      }
    }
    const s = snap(point);
    return {
      sources: new Map([[s.e.a, s.d + s.da], [s.e.b, s.d + s.db]]),
      prefix: () => [point, s.foot],
    };
  }

  function build(start, targets) {
    const { dist, prev } = dijkstra(start.sources);
    let target = null;
    for (const t of targets) if (dist.has(t) && (target === null || dist.get(t) < dist.get(target))) target = t;
    if (target === null) return null;
    const ids = pathTo(prev, target);
    const pts = [...start.prefix(ids[0]), ...ids.map((id) => nodes.get(id).pos)];
    // drop duplicate consecutive points
    const clean = pts.filter((p, i) => i === 0 || Math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) > 1e-6);
    // narrowest door on the way (doors the route passes through, plus the start door)
    const widths = ids.filter((id) => doorWidth.has(id) && nodes.get(id).type !== 'Stair Entry').map((id) => doorWidth.get(id));
    return { ids, points: clean, length: dist.get(target), target, links: linksOn(ids), narrowest: widths.length ? Math.min(...widths) : null, stepFree };
  }

  return {
    nodes, edges, doorsOf, nodesOf, dijkstra, snap, pathTo,
    get waysOut() { return new Set(open()); },
    get stepFree() { return stepFree; },
    setStepFree(on) { stepFree = on; },
    openWaysOut: open,
    allWaysOut,
    blocked,
    setBlocked(id, on) { if (on) blocked.add(id); else blocked.delete(id); },
    // nearest open exit or stair entry
    toNearestExit(from) { return build(startFrom(from), open()); },
    // to the closest door of a space
    toSpace(from, space) {
      const ds = typeof space === 'string' ? doorsOf(space) : nodesOf(space);
      if (!ds.length) return null;
      return build(startFrom(from), ds);
    },
    // the notebook's §11 table, recomputed in the browser: one row per space, its closest door
    // distances from every node to its nearest open way out (prev points toward that way out)
    fromWaysOut() { return dijkstra(new Map(open().map((id) => [id, 0]))); },
    evacTable() {
      const { dist, origin } = dijkstra(new Map(open().map((id) => [id, 0])));
      const rows = new Map();
      for (const d of scene.doors) {
        if (d.type !== 'Door') continue;
        if (stepFree && site.elevators.includes(d.name)) continue;      // an elevator is not "near" itself
        const walk = round1(dist.get(d.name));
        const row = { space: d.connects_to, door: d.name, way_out: origin.get(d.name), walk_m: walk, exact: dist.get(d.name) };
        const cur = rows.get(d.connects_to);
        if (!cur || walk < cur.walk_m) rows.set(d.connects_to, row);
      }
      return [...rows.values()].sort((a, b) => b.walk_m - a.walk_m);
    },
  };
}

// one decimal; exact halves go to the even digit like Python's round(), so that the app and the
// exported tables show the same figure
export function round1(v) {
  const t = v * 10; const f = Math.floor(t);
  return (Math.abs(t - f - 0.5) < 1e-6 ? f + (f % 2) : Math.round(t)) / 10;
}

// "Stairwell (W)", "Exit S1" ... for a way-out node
export function wayOutLabel(scene, id) {
  const d = scene.doors.find((x) => x.name === id);
  if (!d) return id;
  if (d.type === 'Exit') return `Exit ${id.replace('EXIT-', '')}`;
  return d.connects_to;
}

export function walkTime(m, speed) {
  const s = Math.round(m / speed);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s`;
}
