// Wall finish painted in the fragment shader (no extra geometry): a dark skirting board, a warm
// lower dado and a thin gold rail, matching the red-and-gold theme. Heights are in meters.
import { CONFIG } from '../config.js';
import * as THREE from 'three';

export function addWallTrim(material) {
  const T = CONFIG.wallTrim;
  material.defines = { ...material.defines, WALL_TRIM: '' };   // separate shader program
  const prev = material.onBeforeCompile;
  material.onBeforeCompile = (shader, r) => {
    prev?.call(material, shader, r);
    Object.assign(shader.uniforms, {
      uSkirt: { value: new THREE.Color(T.skirting) },
      uDado: { value: new THREE.Color(T.dado) },
      uRail: { value: new THREE.Color(T.rail) },
    });
    shader.vertexShader = `varying float vTrimH; varying float vTrimUp;\n${shader.vertexShader.replace(
      '#include <begin_vertex>', '#include <begin_vertex>\n vTrimH = position.y; vTrimUp = abs(normal.y);')}`;
    shader.fragmentShader = `uniform vec3 uSkirt; uniform vec3 uDado; uniform vec3 uRail;
      varying float vTrimH; varying float vTrimUp;\n${shader.fragmentShader.replace('#include <color_fragment>', `
      #include <color_fragment>
      if (vTrimUp < 0.5) {
        if (vTrimH < ${T.skirtingTop.toFixed(3)}) diffuseColor.rgb = uSkirt;
        else if (vTrimH < ${T.dadoTop.toFixed(3)}) diffuseColor.rgb = uDado;
        else if (vTrimH < ${(T.dadoTop + T.railHeight).toFixed(3)}) diffuseColor.rgb = uRail;
      }`)}`;
  };
}
