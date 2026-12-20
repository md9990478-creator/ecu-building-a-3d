// Raked tiers and the stage of Lecture Hall A1 (scene.tiers): extruded from the floor to their z.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { CONFIG } from '../config.js';
import { prism } from './geo.js';
import { floorTexture } from './textures.js';

export function buildTiers(scene, frame, renderer) {
  const group = new THREE.Group();
  group.name = 'tiers';
  const t = CONFIG.floorThickness;
  const byKind = { tier: [], stage: [] };
  for (const tier of scene.tiers) byKind[tier.kind]?.push(prism(tier, frame, t * 0.5, tier.z + t));
  const mats = {
    tier: new THREE.MeshStandardMaterial({ map: floorTexture('carpet', renderer), roughness: 0.95 }),
    stage: new THREE.MeshStandardMaterial({ map: floorTexture('wood', renderer), color: '#c9a27a', roughness: 0.6 }),
  };
  for (const [kind, list] of Object.entries(byKind)) {
    if (!list.length) continue;
    const mesh = new THREE.Mesh(mergeGeometries(list), mats[kind]);
    mesh.receiveShadow = true;
    mesh.castShadow = true;
    mesh.name = `tiers-${kind}`;
    group.add(mesh);
  }
  return group;
}
