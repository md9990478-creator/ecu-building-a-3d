// "Source plan" toggle: the rectified plaque photo (notebook §8) laid over the floor,
// placed with the same px_to_m() as the data, so it reprises the digitizing check.
import * as THREE from 'three';

export function buildPlan(scene, frame, url) {
  const [minX, minY, maxX, maxY] = scene.meta.plan.extent;
  const w = maxX - minX;
  const h = maxY - minY;
  const tex = new THREE.TextureLoader().load(url);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(w, h),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.85, depthWrite: false }),
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.copy(frame.toThree((minX + maxX) / 2, (minY + maxY) / 2, 0.08));
  mesh.renderOrder = 1;
  mesh.visible = false;
  mesh.name = 'source-plan';
  return mesh;
}
