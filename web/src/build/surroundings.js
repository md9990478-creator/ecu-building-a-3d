// What stands around and under the campus: sky, lowered ground, plaza, plain bases under the buildings,
// decks and columns of the links, the rotunda's floor medallion and light ring, trees, and steps at
// Building A's exits. All of it is decoration (labelled "estimated" in the About box): no rooms are
// drawn on the ground floor because it was not surveyed. Few merged meshes, so few draw calls.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { CONFIG } from '../config.js';
import { prism, flat, inPolygon } from './geo.js';

function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

// The large plain surfaces use a cheap material (no reflections) and are drawn after the buildings, so the hidden parts cost nothing.
const matte = (p) => new THREE.MeshLambertMaterial(p);

function canvasTexture(w, h, draw, renderer) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  return t;
}

// large stone panels, a dark plinth and a red band at floor level. u: meters along the wall / panel
function facadeTexture(renderer, H) {
  const B = CONFIG.campus.base;
  const t = canvasTexture(256, 512, (g, w, h) => {
    const r = rng(41);
    const m = h / H;                                  // pixels per meter of height
    g.fillStyle = B.wall; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 2; i++) for (let j = 0; j < 3; j++) {
      g.fillStyle = `rgba(${r() > 0.5 ? '255,250,238' : '120,100,70'},${0.05 + r() * 0.08})`;
      g.fillRect((i * w) / 2, 0.3 * m + (j * (h - 0.3 * m)) / 3, w / 2, h / 3);
    }
    g.fillStyle = B.joint;
    for (let j = 1; j < 3; j++) g.fillRect(0, 0.3 * m + (j * (h - 0.9 * m)) / 3, w, 3);
    g.fillRect(0, 0, 3, h); g.fillRect(w / 2, 0, 2, h);
    g.fillStyle = B.band; g.fillRect(0, 0, w, 0.16 * m);
    g.fillStyle = CONFIG.campus.gold; g.fillRect(0, 0.16 * m, w, 0.05 * m);
    g.fillStyle = B.plinth; g.fillRect(0, h - 0.5 * m, w, 0.5 * m);
  }, renderer);
  t.wrapS = THREE.RepeatWrapping;
  return t;
}

// an eight-pointed star in rings; used on the rotunda floor and, larger and calmer, on the plaza
function medallionTexture(renderer, { base, rings, star, star2, line }) {
  return canvasTexture(1024, 1024, (g, w) => {
    const c = w / 2;
    const disc = (r, color) => { g.fillStyle = color; g.beginPath(); g.arc(c, c, r * c, 0, Math.PI * 2); g.fill(); };
    const ring = (r, width, color) => { g.strokeStyle = color; g.lineWidth = width; g.beginPath(); g.arc(c, c, r * c, 0, Math.PI * 2); g.stroke(); };
    disc(1, base);
    rings.forEach(([r, color]) => disc(r, color));
    g.strokeStyle = line; g.lineWidth = 2;
    for (let i = 0; i < 48; i++) {
      const a = (i / 48) * Math.PI * 2;
      g.beginPath(); g.moveTo(c + Math.cos(a) * c * 0.64, c + Math.sin(a) * c * 0.64);
      g.lineTo(c + Math.cos(a) * c * 0.9, c + Math.sin(a) * c * 0.9); g.stroke();
    }
    const point = (a, R, half, color, dark) => {
      const tip = [c + Math.cos(a) * R * c, c + Math.sin(a) * R * c];
      for (const s of [-1, 1]) {
        g.fillStyle = s < 0 ? color : dark;
        g.beginPath(); g.moveTo(c, c); g.lineTo(...tip);
        g.lineTo(c + Math.cos(a + s * half) * R * c * 0.36, c + Math.sin(a + s * half) * R * c * 0.36);
        g.closePath(); g.fill();
      }
    };
    for (let i = 0; i < 4; i++) point(Math.PI / 4 + (i * Math.PI) / 2, 0.5, Math.PI / 4, star2[0], star2[1]);
    for (let i = 0; i < 4; i++) point((i * Math.PI) / 2, 0.62, Math.PI / 4, star[0], star[1]);
    disc(0.075, star2[0]);
    ring(0.64, 7, star2[0]); ring(0.9, 9, star2[0]); ring(0.955, 3, line);
  }, renderer);
}

function pavingTexture(renderer) {
  const t = canvasTexture(512, 512, (g, w) => {
    const r = rng(9);
    const n = 4; const s = w / n;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      g.fillStyle = `hsl(${36 + r() * 5}, ${26 + r() * 8}%, ${74 + r() * 8}%)`;
      g.fillRect(i * s, j * s, s, s);
    }
    g.strokeStyle = 'rgba(120,98,66,0.4)'; g.lineWidth = 3;
    for (let i = 0; i <= n; i++) {
      g.beginPath(); g.moveTo(i * s, 0); g.lineTo(i * s, w); g.stroke();
      g.beginPath(); g.moveTo(0, i * s); g.lineTo(w, i * s); g.stroke();
    }
  }, renderer);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(1 / 6, 1 / 6);
  return t;
}

// uv from the position in a disc (radius R around the data point c)
function discUV(geom, frame, c, R) {
  const p = geom.attributes.position; const uv = geom.attributes.uv;
  const o = frame.toThree(c[0], c[1], 0);
  for (let i = 0; i < p.count; i++) uv.setXY(i, 0.5 + (p.getX(i) - o.x) / (2 * R), 0.5 - (p.getZ(i) - o.z) / (2 * R));
  return geom;
}

function buildSky() {
  const S = CONFIG.campus.sky;
  const uniforms = {
    uTop: { value: new THREE.Color(S.top) }, uMid: { value: new THREE.Color(S.middle) }, uLow: { value: new THREE.Color(S.bottom) },
    uDusk: { value: new THREE.Color(S.dusk) }, uDuskLow: { value: new THREE.Color(S.duskLow) }, uK: { value: 0 },
  };
  const mat = new THREE.ShaderMaterial({
    uniforms, side: THREE.BackSide, depthWrite: false, toneMapped: false,
    vertexShader: 'varying vec3 vDir; void main() { vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform vec3 uTop, uMid, uLow, uDusk, uDuskLow; uniform float uK; varying vec3 vDir;
      void main() {
        float h = normalize(vDir).y;
        vec3 day = mix(uLow, uMid, smoothstep(-0.02, 0.18, h));
        day = mix(day, uTop, smoothstep(0.12, 0.75, h));
        vec3 dusk = mix(uDuskLow, uDusk, smoothstep(-0.05, 0.35, h));
        gl_FragColor = vec4(mix(day, dusk, uK), 1.0);
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(S.radius, 24, 16), mat);
  mesh.renderOrder = 2;
  mesh.frustumCulled = false;
  mesh.name = 'sky';
  mesh.onBeforeRender = (r, s, camera) => { mesh.position.copy(camera.position); mesh.updateMatrixWorld(); };
  return { mesh, uniforms };
}

// the ground disc: colour fades into the horizon colour of the sky, so no edge is visible
function buildGround(y, renderer) {
  const C = CONFIG.campus;
  const uniforms = { uHorizon: { value: new THREE.Color(C.sky.bottom) }, uR: { value: C.groundRadius } };
  const lawn = canvasTexture(512, 512, (g, w) => {
    const r = rng(31);
    g.fillStyle = '#ffffff'; g.fillRect(0, 0, w, w);
    for (let i = 0; i < 260; i++) {                       // soft patches, wrapped at the edges
      const x = r() * w; const y = r() * w; const s = 20 + r() * 70; const a = 0.015 + r() * 0.03;
      for (const [dx, dy] of [[0, 0], [w, 0], [-w, 0], [0, w], [0, -w]]) {
        const k = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, s);
        const c = r() > 0.4 ? '70,95,45' : '255,255,225';
        k.addColorStop(0, `rgba(${c},${a})`); k.addColorStop(1, `rgba(${c},0)`);
        g.fillStyle = k; g.fillRect(x + dx - s, y + dy - s, 2 * s, 2 * s);
      }
    }
  }, renderer);
  lawn.wrapS = lawn.wrapT = THREE.RepeatWrapping;
  lawn.repeat.set((2 * C.groundRadius) / 38, (2 * C.groundRadius) / 38);
  const mat = matte({ color: C.ground, map: lawn });
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = `varying vec2 vGr;\n${sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vGr = position.xy;')}`;
    sh.fragmentShader = `varying vec2 vGr; uniform vec3 uHorizon; uniform float uR;\n${sh.fragmentShader.replace('#include <tonemapping_fragment>',
      '#include <tonemapping_fragment>\n gl_FragColor.rgb = mix(gl_FragColor.rgb, uHorizon, smoothstep(0.2, 0.95, length(vGr) / uR));')}`;
  };
  const mesh = new THREE.Mesh(new THREE.CircleGeometry(C.groundRadius, 72), mat);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = y;
  mesh.receiveShadow = true;
  mesh.renderOrder = 1;
  mesh.name = 'ground';
  return { mesh, uniforms };
}

function treeGeometry() {
  const paint = (g, color, jitter = 0, seed = 1) => {
    const c = new THREE.Color(color); const r = rng(seed); const n = g.attributes.position.count;
    const arr = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const k = 1 + (r() - 0.5) * jitter;
      arr.set([c.r * k, c.g * k, c.b * k], i * 3);
    }
    g.setAttribute('color', new THREE.BufferAttribute(arr, 3));
    return g.index ? g.toNonIndexed() : g;
  };
  const trunk = new THREE.CylinderGeometry(0.09, 0.14, 1.5, 6); trunk.translate(0, 0.75, 0);
  const parts = [paint(trunk, '#7a5a3a')];
  for (const [x, y, z, r, col] of [[0, 2.3, 0, 1.05, '#6b9a52'], [0.5, 2.0, 0.3, 0.7, '#5c8b47'], [-0.45, 2.1, -0.25, 0.75, '#7aa95e'], [0.05, 3.0, -0.05, 0.7, '#82b266']]) {
    const g = new THREE.IcosahedronGeometry(r, 1); g.translate(x, y, z);
    parts.push(paint(g, col, 0.14, r * 100));
  }
  return mergeGeometries(parts);
}

const distToRing = ([x, y], ring) => ring.reduce((best, a, i) => {
  const b = ring[(i + 1) % ring.length];
  const dx = b[0] - a[0]; const dy = b[1] - a[1];
  const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1e-9)));
  return Math.min(best, Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy));
}, Infinity);

export function buildSurroundings(data, site, frame, renderer) {
  const C = CONFIG.campus;
  const S = data.surroundings;
  const G = S.groundLevel;
  const group = new THREE.Group(); group.name = 'surroundings';
  const links = new THREE.Group(); links.name = 'links-structure';        // moves with the links in the intro
  const add = (parent, geoms, mat, name, { cast = true, receive = true, order = 0 } = {}) => {
    const mesh = new THREE.Mesh(Array.isArray(geoms) ? mergeGeometries(geoms) : geoms, mat);
    mesh.castShadow = cast; mesh.receiveShadow = receive; mesh.name = name; mesh.renderOrder = order;
    parent.add(mesh);
    return mesh;
  };
  const M = data.meta.placement;
  const centre = M.rotundaCentre; const R = M.rotundaRadius;

  const sky = buildSky();
  const ground = buildGround(G - 0.03, renderer);
  group.add(sky.mesh, ground.mesh);

  // plain bases: the outline of each building (and of the outside stairs) from the ground to the floor,
  // open where a flight of stairs goes down
  const bases = [
    ...site.buildings.map((b) => b.outline),
    ...data.spaces.filter((s) => s.kind === 'external_stair').map((s) => s.outer),
    ...data.spaces.filter((s) => s.name === 'West Link').map((s) => s.outer),        // B's plaque draws it as part of B
  ];
  const mid = (ring) => ring.reduce((m, p) => [m[0] + p[0] / ring.length, m[1] + p[1] / ring.length], [0, 0]);
  const facade = facadeTexture(renderer, -G);
  const baseGeoms = bases.map((outer) => {
    const holes = data.pits.filter((p) => inPolygon(mid(p.outer), { outer, holes: [] })).map((p) => p.outer);
    const g = prism({ outer, holes }, frame, G, 0.01);
    const uv = g.attributes.uv; const n = g.attributes.normal; const pos = g.attributes.position;
    for (let i = 0; i < uv.count; i++) {
      const top = Math.abs(n.getY(i)) > 0.5;
      const along = pos.getX(i) * -n.getZ(i) + pos.getZ(i) * n.getX(i);
      uv.setXY(i, top ? 0.3 : along / C.base.panel, top ? 0.55 : (pos.getY(i) - G) / -G);
    }
    return g;
  });
  add(group, baseGeoms, matte({ map: facade }), 'bases');

  const paveTex = pavingTexture(renderer);
  // a light paved apron around everything
  const [ax, ay, bx, by] = data.meta.bounds;
  const pad = 7; const cut = 9;
  const apron = { outer: [[ax - pad + cut, ay - pad - 4], [bx + pad + 6 - cut, ay - pad - 4], [bx + pad + 6, ay - pad - 4 + cut], [bx + pad + 6, by + pad - cut], [bx + pad + 6 - cut, by + pad], [ax - pad + cut, by + pad], [ax - pad, by + pad - cut], [ax - pad, ay - pad - 4 + cut]], holes: [] };
  add(group, flat(apron, frame, G - 0.015), matte({ color: C.apron, map: paveTex }), 'apron', { cast: false, order: 1 });

  // plaza between the buildings
  const paving = S.plaza.filter((p) => p.kind === 'paving');
  const medallion = S.plaza.filter((p) => p.kind === 'medallion');
  add(group, paving.map((p) => flat(p, frame, G)), matte({ map: paveTex }), 'plaza', { cast: false, order: 1 });
  if (medallion.length) {
    const rM = Math.max(...medallion[0].outer.map((p) => Math.hypot(p[0] - centre[0], p[1] - centre[1])));
    add(group, medallion.map((p) => discUV(flat(p, frame, G + 0.005), frame, centre, rM)), new THREE.MeshStandardMaterial({
      map: medallionTexture(renderer, { base: '#b9a27a', rings: [[0.93, '#e6d9bd'], [0.87, '#b9a27a'], [0.84, '#e6d9bd']], star: ['#a8192e', '#7d1020'], star2: ['#c9a227', '#94751a'], line: 'rgba(110,84,40,0.5)' }),
      roughness: 0.8 }), 'plaza-medallion', { cast: false });
  }

  // decks of the links and their columns
  const linkSpaces = data.spaces.filter((s) => site.isLink(s));
  const concrete = matte({ color: C.deck });
  add(links, linkSpaces.map((s) => prism(s, frame, -S.deckThickness, 0.004)), concrete, 'decks');
  const columns = add(group, S.columns.map((c) => {
    const g = new THREE.CylinderGeometry(c.radius, c.radius * 1.15, c.top - c.base, 18);
    const cap = new THREE.CylinderGeometry(c.radius * 1.9, c.radius, 0.35, 18); cap.translate(0, (c.top - c.base) / 2 - 0.17, 0);
    const m = mergeGeometries([g, cap]);
    const p = frame.toThree(c.pos[0], c.pos[1], (c.top + c.base) / 2);
    return m.translate(p.x, p.y, p.z);
  }), new THREE.MeshStandardMaterial({ color: C.column, roughness: 0.6 }), 'columns');

  // rotunda: medallion on the floor, gold edge, light ring on slim posts outside the railing
  const o = frame.toThree(centre[0], centre[1], 0);
  const disc = new THREE.CircleGeometry(R - 0.12, 72); disc.rotateX(-Math.PI / 2); disc.translate(o.x, CONFIG.floorThickness + 0.012, o.z);
  const floorMedallion = add(links, disc, new THREE.MeshStandardMaterial({
    map: medallionTexture(renderer, { base: '#8c2f2a', rings: [[0.97, '#f1e6cd'], [0.9, '#a8192e'], [0.88, '#f1e6cd'], [0.64, '#f7efdc']], star: ['#a8192e', '#74101f'], star2: ['#d3a62c', '#9c7a1c'], line: 'rgba(140,104,40,0.55)' }),
    roughness: 0.35, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 }), 'rotunda-medallion', { cast: false });
  const torus = (radius, tube, y) => { const g = new THREE.TorusGeometry(radius, tube, 10, 96); g.rotateX(Math.PI / 2); return g.translate(o.x, y, o.z); };
  const H = C.halo;
  const gold = new THREE.MeshStandardMaterial({ color: C.gold, roughness: 0.32, metalness: 0.75 });
  const goldParts = [torus(H.radius, 0.065, H.height), torus(R + 0.04, 0.07, -0.02)];
  for (let i = 0; i < H.posts; i++) {
    const a = ((i + 0.5) / H.posts) * Math.PI * 2;
    const g = new THREE.CylinderGeometry(0.05, 0.05, H.height + S.deckThickness, 10);
    goldParts.push(g.translate(o.x + Math.cos(a) * H.radius, (H.height - S.deckThickness) / 2, o.z + Math.sin(a) * H.radius));
  }
  add(links, goldParts, gold, 'rotunda-gold');
  add(links, [torus(H.radius - 0.08, 0.04, H.height - 0.03), torus(R - 0.02, 0.05, -S.deckThickness - 0.03)],
    new THREE.MeshBasicMaterial({ color: C.glow, toneMapped: false }), 'rotunda-light', { cast: false, receive: false });

  // steps from Building A's exits to the ground (assumed: the exits need a way down)
  const stepGeoms = [];
  const T = C.steps;
  for (const d of data.doors.filter((x) => x.type === 'Exit')) {
    let n = [-d.dir[1], d.dir[0]];
    if (site.inside([d.pos[0] + n[0] * 0.5, d.pos[1] + n[1] * 0.5])) n = [-n[0], -n[1]];
    const p = frame.toThree(d.pos[0], d.pos[1], 0);
    const count = Math.round(-G / T.rise); const rise = -G / count;
    const rot = Math.atan2(n[0], -n[1]);                    // local +z points away from the building
    const place = (g) => stepGeoms.push(g.rotateY(rot).translate(p.x, 0, p.z));
    const box = (w, h, l, x, y, z) => place(new THREE.BoxGeometry(w, h, l).translate(x, y, z));
    box(T.width, -G, T.landing, 0, G / 2 - 0.005, 0.1 + T.landing / 2);
    for (let i = 1; i < count; i++) {
      const h = -G - i * rise;
      box(T.width, h, T.going, 0, G + h / 2, 0.1 + T.landing + (i - 0.5) * T.going);
    }
    const run = (count - 1) * T.going;
    for (const s of [-1, 1]) {                              // low solid side walls that follow the slope
      const sh = new THREE.Shape([[0.1, G], [0.1, 0.9], [0.1 + T.landing, 0.9], [0.1 + T.landing + run, G + 0.9 + rise], [0.1 + T.landing + run, G]].map(([z, y]) => new THREE.Vector2(z, y)));
      const g = new THREE.ExtrudeGeometry(sh, { depth: 0.16, bevelEnabled: false });
      g.rotateY(-Math.PI / 2);                              // shape x -> +z, extrusion -> -x
      place(g.translate(s * (T.width / 2 + 0.08) + 0.08, 0, 0));
    }
  }
  const boxes = stepGeoms.map((g) => { const k = g.index ? g.toNonIndexed() : g; k.computeVertexNormals(); return k; });
  if (boxes.length) add(group, boxes, matte({ color: C.column }), 'exit-steps');

  // trees: a few on the plaza, the rest in a loose belt around the campus
  const rand = rng(21);
  const spots = [];
  const farFrom = (p, d) => spots.every((q) => Math.hypot(p[0] - q[0], p[1] - q[1]) > d);
  for (let i = 0; i < 1500 && spots.length < C.treesPlaza; i++) {
    const [x0, y0, x1, y1] = data.meta.outlineBounds;
    const p = [x0 + rand() * (x1 - x0), y0 + rand() * (y1 - y0)];
    if (!paving.some((q) => inPolygon(p, q) && distToRing(p, q.outer) > 1.9)) continue;
    if (Math.hypot(p[0] - centre[0], p[1] - centre[1]) < 9 || linkSpaces.some((s) => distToRing(p, s.outer) < 2.2) || !farFrom(p, 3.6)) continue;
    spots.push([...p, 0.85 + rand() * 0.25]);
  }
  const [bx0, by0, bx1, by1] = data.meta.bounds;
  const plazaCount = spots.length;
  const exits = data.doors.filter((x) => x.type === 'Exit');
  for (let i = 0; i < 4000 && spots.length < plazaCount + C.treesOutside; i++) {
    const p = [bx0 - 42 + rand() * (bx1 - bx0 + 84), by0 - 42 + rand() * (by1 - by0 + 84)];
    const out = Math.max(bx0 - p[0], p[0] - bx1, by0 - p[1], p[1] - by1);
    if (out < 13 || rand() < (out - 13) / 30 || !farFrom(p, 4)) continue;
    if (exits.some((e) => Math.abs(p[0] - e.pos[0]) < 5 && p[1] < by0) || (p[0] > bx1 && Math.abs(p[1] - 33) < 5)) continue;    // keep the way to the exits clear
    spots.push([...p, 1.1 + rand() * 0.9]);
  }
  const trees = new THREE.InstancedMesh(treeGeometry(), matte({ vertexColors: true, flatShading: true }), spots.length);
  const m = new THREE.Matrix4(); const q = new THREE.Quaternion(); const up = new THREE.Vector3(0, 1, 0);
  spots.forEach(([x, y, k], i) => trees.setMatrixAt(i, m.compose(frame.toThree(x, y, G), q.setFromAxisAngle(up, rand() * 6.28), new THREE.Vector3(k, k * (0.9 + rand() * 0.3), k))));
  trees.castShadow = true; trees.receiveShadow = true; trees.name = 'trees';
  group.add(trees);

  const horizon = new THREE.Color();
  // the surroundings are dimmed at dusk so that the buildings stand out: [name, share of light left]
  const dimmed = [];
  for (const [name, k] of [['apron', 0.16], ['trees', 0.2], ['plaza', 0.45], ['plaza-medallion', 0.5], ['bases', 0.6], ['exit-steps', 0.4]]) {
    const mat = group.getObjectByName(name)?.material;
    if (mat) dimmed.push([mat, mat.color.clone(), k]);
  }
  return {
    group,
    links,
    centre: o,
    ground: ground.mesh,
    columns,
    // decoration that would hide the evacuation or data colours of the floor
    setMedallion(on) { floorMedallion.visible = on; },
    // 0 = day, 1 = dusk (intro)
    setDusk(k) {
      for (const [mat, color, left] of dimmed) mat.color.copy(color).multiplyScalar(1 - (1 - left) * k);
      sky.uniforms.uK.value = k;
      ground.uniforms.uHorizon.value.set(C.sky.bottom).lerp(horizon.set(C.sky.duskLow), k);
      ground.mesh.material.color.set(C.ground).lerp(horizon.set(CONFIG.intro.duskGround), k);
    },
    // intro: 0 = the links lie on the plaza, 1 = in place; the columns grow with them
    setLinks(k) {
      links.position.y = (1 - k) * (G + S.deckThickness);
      columns.scale.y = Math.max(0.001, k); columns.position.y = G * (1 - Math.max(0.001, k));
    },
  };
}
