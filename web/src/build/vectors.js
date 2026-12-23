// The assignment's three GIS layers drawn in 3D: polygon outlines (Layer A), the navigation
// network (Layer B) and the points (Layer C). Used by the intro and by the "Network" toggle.
// setProgress(t in 0..1) reveals them progressively (polygons first, then lines, then points).
import * as THREE from 'three';
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { CONFIG } from '../config.js';

const EDGE = { Room: '#256abf', Hall: '#c4501f', Facility: '#b8436f', Service: '#8a8984', Stair: '#b83232', Courtyard: '#2e7d32' };
const POINT = { Door: '#eb6834', 'Stair Entry': '#e34948', Junction: '#ffffff', Exit: '#0ca30c', Link: '#d98a00', Vertex: '#ffffff' };

function fatLines(segments, colors, width, h, frame) {
  const pos = []; const col = [];
  const c = new THREE.Color();
  segments.forEach(([a, b], i) => {
    const p = frame.toThree(a[0], a[1], h); const q = frame.toThree(b[0], b[1], h);
    pos.push(p.x, p.y, p.z, q.x, q.y, q.z);
    c.set(colors[i]);
    col.push(c.r, c.g, c.b, c.r, c.g, c.b);
  });
  const g = new LineSegmentsGeometry();
  g.setPositions(pos);
  g.setColors(col);
  const m = new LineMaterial({ linewidth: width, vertexColors: true, transparent: true, depthWrite: false });
  const mesh = new LineSegments2(g, m);
  mesh.renderOrder = 8;
  return { mesh, total: segments.length };
}

export function buildVectors(scene, frame, site) {
  const spines = new Set(site.buildings.map((b) => b.spine));
  const linkLines = new Set(['West Link', 'Central Link', 'East Link']);
  const h = CONFIG.floorThickness + 0.06;
  const group = new THREE.Group();
  group.name = 'vectors';

  // Layer A: polygon outlines, west -> east so the drawing sweeps across the plan
  const polySegs = []; const polyCols = [];
  const spaces = [...scene.spaces].sort((a, b) => a.centroid[0] - b.centroid[0]);
  for (const s of spaces) {
    const col = EDGE[s.kind === 'courtyard' ? 'Courtyard' : s.category];
    for (const ring of [s.outer, ...(s.holes || [])]) {
      ring.forEach((p, i) => { polySegs.push([p, ring[(i + 1) % ring.length]]); polyCols.push(col); });
    }
  }
  // Layer B: network edges, spine first
  const nodes = new Map(scene.network.nodes.map((n) => [n.id, n]));
  const edges = [...scene.network.edges].sort((a, b) => (spines.has(a.line) ? -1 : 0) - (spines.has(b.line) ? -1 : 0));
  const netSegs = edges.map((e) => [nodes.get(e.a).pos, nodes.get(e.b).pos]);
  const netCols = edges.map((e) => (spines.has(e.line) ? '#0d366b' : linkLines.has(e.line) ? '#d98a00' : e.line.startsWith('Access') ? '#3d3d3a' : '#6250d6'));

  const A = fatLines(polySegs, polyCols, 2.2, h, frame);
  const B = fatLines(netSegs, netCols, 3.2, h + 0.01, frame);
  group.add(A.mesh, B.mesh);

  // Layer C: points as small discs
  const disc = new THREE.CylinderGeometry(0.22, 0.22, 0.05, 16);
  const pts = scene.network.nodes;
  const P = new THREE.InstancedMesh(disc, new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false }), pts.length);
  const m = new THREE.Matrix4();
  const col = new THREE.Color();
  pts.forEach((n, i) => {
    const big = n.type === 'Exit' || n.type === 'Stair Entry' ? 1.6 : n.type === 'Door' ? 1.15 : 0.85;
    m.compose(frame.toThree(n.pos[0], n.pos[1], h + 0.03), new THREE.Quaternion(), new THREE.Vector3(big, 1, big));
    P.setMatrixAt(i, m);
    P.setColorAt(i, col.set(POINT[n.type] || '#ffffff'));
  });
  P.renderOrder = 9;
  group.add(P);

  let opacity = 1;
  const setOpacity = (o) => {
    opacity = o;
    A.mesh.material.opacity = o; B.mesh.material.opacity = o; P.material.opacity = o;
    group.visible = o > 0.001;
  };

  return {
    group,
    counts: { polygons: scene.spaces.length, edges: edges.length, nodes: pts.length },
    setResolution(w, hh) { A.mesh.material.resolution.set(w, hh); B.mesh.material.resolution.set(w, hh); },
    // 0..0.45 polygons, 0.45..0.8 network, 0.8..1 points
    setProgress(t) {
      const k = (a, b) => Math.max(0, Math.min(1, (t - a) / (b - a)));
      A.mesh.geometry.instanceCount = Math.round(A.total * k(0, 0.45));
      B.mesh.geometry.instanceCount = Math.round(B.total * k(0.45, 0.8));
      P.count = Math.round(pts.length * k(0.8, 1));
    },
    setOpacity,
    get opacity() { return opacity; },
  };
}
