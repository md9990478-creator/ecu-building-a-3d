// Smooth camera flights (ease-in-out) between overview and walk mode.
import * as THREE from 'three';

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export function createFly(camera) {
  let job = null;
  const dummy = new THREE.Object3D();
  return {
    get busy() { return !!job; },
    // fly to position `to` looking at `target` (both THREE.Vector3)
    to(to, target, seconds) {
      dummy.position.copy(to);
      dummy.lookAt(target);
      job?.resolve();                        // a new flight replaces the current one
      return new Promise((resolve) => {
        job = {
          p0: camera.position.clone(), q0: camera.quaternion.clone(),
          p1: to.clone(), q1: dummy.quaternion.clone(),
          t: 0, T: Math.max(0.01, seconds), resolve,
        };
      });
    },
    update(dt) {
      if (!job) return;
      job.t = Math.min(job.T, job.t + dt);
      const k = ease(job.t / job.T);
      camera.position.lerpVectors(job.p0, job.p1, k);
      camera.quaternion.slerpQuaternions(job.q0, job.q1, k);
      if (job.t >= job.T) {
        const { resolve } = job;
        job = null;
        resolve();
      }
    },
  };
}
