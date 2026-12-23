// Floor slabs: one extruded slab per space, merged per material.
// Two looks: "realistic" (procedural textures) and "data" (assignment palette, vertex colors).
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { CONFIG } from '../config.js';
import { prism, flat } from './geo.js';
import { floorTexture } from './textures.js';

export function dataColorOf(space) {
  return CONFIG.dataColors[space.kind === 'courtyard' ? 'Courtyard' : space.category];
}

function paint(geom, color) {
  const c = new THREE.Color(color);
  const n = geom.attributes.position.count;
  const arr = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) c.toArray(arr, i * 3);
  geom.setAttribute('color', new THREE.BufferAttribute(arr, 3));
  return geom;
}

// slab: false when something else closes the gaps between the floors (the bases of the campus)
export function buildFloors(scene, frame, renderer, { slab: withSlab = true } = {}) {
  const t = CONFIG.floorThickness;
  const realistic = new THREE.Group();
  realistic.name = 'floors-realistic';
  const byTex = {};
  for (const s of scene.spaces) {
    const tex = CONFIG.realisticFloor[s.kind] || 'stone';
    for (const part of s.floor || [s]) (byTex[tex] ||= []).push(prism(part, frame, 0, t));
  }
  for (const [tex, geoms] of Object.entries(byTex)) {
    const mat = new THREE.MeshStandardMaterial({ map: floorTexture(tex, renderer), roughness: tex === 'stone' ? 0.3 : tex === 'wood' ? 0.6 : 0.8 });
    const mesh = new THREE.Mesh(mergeGeometries(geoms), mat);
    mesh.receiveShadow = true;
    mesh.name = `floor-${tex}`;
    realistic.add(mesh);
  }

  const dataGeom = mergeGeometries(scene.spaces.flatMap((s) =>
    (s.floor || [s]).map((part) => paint(prism(part, frame, 0, t), dataColorOf(s)))));
  const data = new THREE.Mesh(dataGeom, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9 }));
  data.name = 'floors-data';
  data.receiveShadow = true;
  data.visible = false;

  // building slab under everything (fills the thin gaps between room floors)
  const slab = new THREE.Mesh(
    withSlab ? mergeGeometries(scene.meta.slab.map((p) => prism(p, frame, -0.12, 0.01))) : new THREE.BufferGeometry(),
    new THREE.MeshStandardMaterial({ color: CONFIG.colors.slab, roughness: 1 }),
  );
  slab.receiveShadow = true;
  slab.name = 'slab';

  // hover highlight: a thin overlay rebuilt for the hovered space
  const hover = new THREE.Mesh(
    new THREE.BufferGeometry(),
    new THREE.MeshBasicMaterial({ color: CONFIG.colors.hover, transparent: true, opacity: 0.45, depthWrite: false }),
  );
  hover.name = 'hover';
  hover.renderOrder = 2;
  let hovered = null;
  const setHover = (space) => {
    if (space === hovered) return;
    hovered = space;
    hover.geometry.dispose();
    hover.geometry = space ? flat(space, frame, t + 0.01) : new THREE.BufferGeometry();
  };

  // evacuation view: floors coloured by walking distance to the nearest way out
  const evac = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9 }));
  evac.name = 'floors-evac';
  evac.receiveShadow = true;
  evac.visible = false;

  const group = new THREE.Group();
  if (withSlab) group.add(slab);
  group.add(realistic, data, evac, hover);
  let look = 'realistic';
  return {
    group,
    get look() { return look; },
    setLook(l) {
      look = l;
      realistic.visible = l === 'realistic'; data.visible = l === 'data'; evac.visible = l === 'evac';
    },
    // colorOf(space) -> css color
    setEvacColors(colorOf) {
      evac.geometry.dispose();
      evac.geometry = mergeGeometries(scene.spaces.flatMap((s) =>
        (s.floor || [s]).map((part) => paint(prism(part, frame, 0, t), colorOf(s)))));
    },
    setHover,
  };
}
