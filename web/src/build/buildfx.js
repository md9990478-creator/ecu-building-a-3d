// Cinematic "build" effect done in the vertex shader, so it costs nothing extra per frame:
//  - walls (and glass) rise out of the floor in a wave that sweeps from west to east;
//  - furniture pieces drop into place one after another, following the same sweep.
// uBuild / uDrop go from 0 to 1. At 1 the geometry is exactly the normal building.
import * as THREE from 'three';

export function createBuildFx(frame) {
  const [w] = frame.size;
  const uniforms = {
    uBuild: { value: 1 },
    uDrop: { value: 1 },
    uMinX: { value: -w / 2 - 6 },
    uWidth: { value: w + 12 },
  };

  const header = `
    uniform float uBuild; uniform float uDrop; uniform float uMinX; uniform float uWidth;
    float bfxHash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
  `;

  // walls: scale every vertex height by the local progress of the wave
  function patchRise(material) {
    const prev = material.onBeforeCompile;
    material.onBeforeCompile = (shader, r) => {
      prev?.(shader, r);
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = header + shader.vertexShader.replace('#include <begin_vertex>', `
        #include <begin_vertex>
        {
          vec4 bfxW = modelMatrix * vec4(transformed, 1.0);
          float d = clamp((bfxW.x - uMinX) / uWidth, 0.0, 1.0) * 0.7;
          float k = smoothstep(d, d + 0.3, uBuild);
          transformed.y *= max(k, 0.0005);
        }`);
    };
    material.customProgramCacheKey = () => 'bfx-rise';
    material.needsUpdate = true;
  }

  // instanced furniture: each piece pops in high above its place and falls down
  function patchDrop(material) {
    const prev = material.onBeforeCompile;
    material.onBeforeCompile = (shader, r) => {
      prev?.(shader, r);
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = header + shader.vertexShader.replace('#include <project_vertex>', `
        vec4 mvPosition = vec4(transformed, 1.0);
        #ifdef USE_INSTANCING
          vec3 bfxO = (modelMatrix * vec4(instanceMatrix[3].xyz, 1.0)).xyz;
          float d = clamp((bfxO.x - uMinX) / uWidth, 0.0, 1.0) * 0.75 + bfxHash(floor(bfxO.xz * 1.7)) * 0.1;
          float k = smoothstep(d, d + 0.18, uDrop);
          float shown = step(0.0001, k);
          mvPosition = instanceMatrix * vec4(mvPosition.xyz * shown, 1.0);
          mvPosition.y += (1.0 - k) * (1.0 - k) * 9.0;
        #endif
        mvPosition = modelViewMatrix * mvPosition;
        gl_Position = projectionMatrix * mvPosition;`);
    };
    material.customProgramCacheKey = () => 'bfx-drop';
    material.needsUpdate = true;
  }

  // the same displacement for the shadow pass
  function depthFor(mesh, patch) {
    const dm = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
    patch(dm);
    mesh.customDepthMaterial = dm;
  }

  return {
    uniforms,
    rise(meshes) {
      for (const m of meshes) {
        for (const mat of [m.material].flat()) patchRise(mat);
        if (m.castShadow) depthFor(m, patchRise);
      }
    },
    drop(meshes) {
      for (const m of meshes) {
        patchDrop(m.material);
        if (m.castShadow) depthFor(m, patchDrop);
      }
    },
    set(build, drop) { uniforms.uBuild.value = build; uniforms.uDrop.value = drop; },
  };
}
