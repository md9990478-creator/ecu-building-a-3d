// What the rest of the app needs to know about the place it shows. There are two data files with the
// same structure: campus.json (Buildings A and B with the links, the default) and scene.json
// (Building A only, ?building=a). Everything that differs between them is answered here.
import { inPolygon } from './build/geo.js';

export const wantsCampus = () =>
  (new URLSearchParams(window.location.search).get('building') || '').toLowerCase() !== 'a';

export function describeSite(data) {
  const campus = !!data.meta.campus;
  const M = data.meta;
  const buildings = M.buildings || [{
    id: 'A', name: 'Building A', outline: M.outline, outlineBounds: M.outlineBounds, bounds: M.bounds,
    hall: 'Lecture Hall A1', hallBoard: M.hallBoard, mainCorridor: 'Main Corridor', spine: 'Main Corridor Spine', plan: M.plan,
  }];
  const isCirculation = (s) => (s.circulation !== undefined ? !!s.circulation
    : s.category === 'Service' && /Corridor|Lobby|Passage/.test(s.name));
  const buildingName = (id) => (id === 'link' ? 'Link between the buildings' : buildings.find((b) => b.id === id)?.name || '');
  const types = data.network.nodes.reduce((m, n) => ({ ...m, [n.type]: (m[n.type] || 0) + 1 }), {});
  return {
    campus,
    buildings,
    links: data.links || [],
    elevators: data.elevators || [],
    plans: M.plans || [{ building: 'A', ...M.plan }],
    isCirculation,
    buildingName,
    isLink: (s) => s.building === 'link',
    // inside the outline, but not in an open area between the links
    inside: (p) => inPolygon(p, { outer: M.outline, holes: M.outlineHoles || [] }),
    counts: {
      polygons: data.spaces.length,
      lines: new Set(data.network.edges.map((e) => e.line)).size,
      points: data.network.nodes.length - (types.Vertex || 0),
      nodes: data.network.nodes.length,
      edges: data.network.edges.length,
      doors: data.doors.length,
      windows: (data.windows || []).length,
      seats: data.spaces.reduce((s, x) => s + (x.seats || 0), 0),
      waysOut: data.waysOut.length,
      elevators: (data.elevators || []).length,
      links: (data.links || []).length,
      buildings: buildings.length,
    },
  };
}
