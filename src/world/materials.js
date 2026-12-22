// Turns the raw glTF materials into the game's look: wind, translucent leaves, moss, near-camera fade.
import * as THREE from 'three';

export const U = {                      // uniforms shared by every material
  uTime: { value: 0 }, uPlayer: { value: new THREE.Vector3(0, -99, 0) },
  uWave: { value: new THREE.Vector4(0, 0, 0, -1) },            // xyz centre, w radius of the bloom wave
  uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uWind: { value: 1 },
  uField: { value: null }, uFieldSize: { value: 220 },
  uGrass: { value: null }, uGrassN: { value: null }, uSoil: { value: null }, uSoilN: { value: null }, uLitter: { value: null }, uLitterN: { value: null },
};

const COMMON = /* glsl */`
uniform float uTime, uWind, uFieldSize; uniform vec3 uPlayer, uSunDir; uniform vec4 uWave;
float h21(vec2 p){ p = fract(p*vec2(123.34, 345.45)); p += dot(p, p+34.345); return fract(p.x*p.y); }
float vnoise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x), mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x), f.y); }
`;
const WIND = /* glsl */`
vec3 windOffset(vec3 w, float k){
  float gust = .35 + .9*vnoise(w.xz*.045 + uTime*vec2(.22,.13));
  float a = uTime*1.35 + w.x*.22 + w.z*.17;
  vec3 o = vec3(sin(a)+.45*sin(a*2.3+w.y), .25*sin(a*1.7+w.x), cos(a*.83)+.4*sin(a*2.9+w.y*1.3)) * .11 * gust;
  o += vec3(sin(uTime*6.+w.x*9.+w.y*7.), sin(uTime*7.1+w.z*8.), cos(uTime*5.3+w.z*9.)) * .012 * gust;
  vec3 d = w - uPlayer; float r = length(d);
  o += normalize(d+vec3(0,.001,0)) * .32 * smoothstep(1.3, .1, r);       // the butterfly brushes plants aside
  float ring = abs(length(w-uWave.xyz) - uWave.w);
  o += vec3(d.x,0,d.z)/max(length(d.xz),.1) * .25 * smoothstep(3., 0., ring) * step(0., uWave.w);
  return o * k * uWind;
}
`;
const WORLDPOS = /* glsl */`
vec4 wPos4 = vec4(transformed, 1.);
#ifdef USE_INSTANCING
  wPos4 = instanceMatrix * wPos4;
#endif
wPos4 = modelMatrix * wPos4;
`;
const WAVE_GLOW = /* glsl */`
if (uWave.w > 0.) { float q = length(vWPos-uWave.xyz)-uWave.w;
  outgoingLight += vec3(1.,.62,.32) * diffuseColor.rgb * 5. * smoothstep(-4.,0.,q)*smoothstep(.6,0.,q) * exp(-uWave.w*.045); }
`;

export function patch(mat, { wind = false, leaf = 0, moss = 0, terrain = false, vertex = '', vertexPars = '', color = '', emissive = '', pars = '', uniforms = {}, key = '' } = {}) {
  mat.onBeforeCompile = s => {
    Object.assign(s.uniforms, U, uniforms);
    s.vertexShader = s.vertexShader
      .replace('#include <common>', `#include <common>\n${COMMON}${wind ? WIND + 'attribute float _wind;' : ''}\nvarying vec3 vWPos; varying vec3 vWN;\n${vertexPars}`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>\n${vertex}`)
      .replace('#include <project_vertex>', `${WORLDPOS}
        ${wind ? 'wPos4.xyz += windOffset(wPos4.xyz, _wind);' : ''}
        vWPos = wPos4.xyz; vWN = inverseTransformDirection(transformedNormal, viewMatrix);
        vec4 mvPosition = viewMatrix * wPos4; gl_Position = projectionMatrix * mvPosition;`);
    let f = s.fragmentShader.replace('#include <common>', `#include <common>\n${COMMON}\nvarying vec3 vWPos; varying vec3 vWN;
      uniform sampler2D uField, uGrass, uGrassN, uSoil, uSoilN, uLitter, uLitterN;\n${pars}`);
    if (leaf) {
      f = f.replace('#include <lights_lambert_pars_fragment>', THREE.ShaderChunk.lights_lambert_pars_fragment.replace(
        'vec3 irradiance = dotNL * directLight.color;', /* glsl */`
        float wrapNL = saturate((dot(geometryNormal, directLight.direction)+.35)/1.35);
        float back = pow(saturate(dot(-geometryViewDir, directLight.direction)*.55+.45), 3.);
        vec3 irradiance = wrapNL * directLight.color + directLight.color * vec3(1.05,1.15,.45) * back * ${leaf.toFixed(2)};`))
        .replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal); vec3 nonPerturbedNormal = normal;')
        .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
          { float cd = length(vViewPosition); float ign = fract(52.9829189*fract(dot(gl_FragCoord.xy, vec2(.06711056,.00583715)))); ${/^(cf|wing)/.test(key) ? '' : 'if (cd < 1.7 && ign > (cd-1.)/.7) discard;'} }`);
    }
    if (key === 'treeleaf') f = f.replace('#include <color_fragment>', 'diffuseColor.rgb *= mix(vColor.rgb, vec3(1.), .22) * 1.12;');
    if (moss) f = f.replace('#include <color_fragment>', /* glsl */`#include <color_fragment>
      vec3 wn = normalize(vWN);
      float mn = vnoise(vWPos.xz*1.7+vWPos.y)*.55 + vnoise(vWPos.xz*6.+vWPos.y*3.)*.45;
      float mossAmt = smoothstep(.42,.72, wn.y*.75 + (mn-.5)*.9 + ${moss.toFixed(2)} - smoothstep(1.,9.,vWPos.y)*.12);
      vec3 mossC = texture2D(uGrass, vWPos.xz*.34 + vWPos.y*.17).rgb * vec3(.92,1.12,.62) * (.55+.75*mn);
      diffuseColor.rgb = mix(diffuseColor.rgb, mossC*(.45+.55*vColor.r), mossAmt);
      float groundDirt = smoothstep(.9, 0., vWPos.y - texture2D(uField, vWPos.xz/uFieldSize+.5).r);
      diffuseColor.rgb *= 1. - .38*groundDirt;`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 1., mossAmt);')
      .replace('#include <normal_fragment_maps>', `vec3 smoothN = normal;\n#include <normal_fragment_maps>\nnormal = normalize(mix(normal, smoothN + (mn-.5)*.5, mossAmt*.8));`);
    if (terrain) f = f.replace('#include <color_fragment>', /* glsl */`
      vec2 uvg = vWPos.xz*.23; float big = vnoise(vWPos.xz*.16)*.6 + vnoise(vWPos.xz*.6)*.4;
      vec3 grassC = mix(texture2D(uGrass, uvg).rgb, texture2D(uGrass, uvg*.37+.3).rgb, .45);
      vec3 litterC = texture2D(uLitter, uvg*.9).rgb, soilC = texture2D(uSoil, uvg*.8).rgb;
      float soilM = smoothstep(.35,.65, vColor.r + (soilC.g-.35)*.6), litM = smoothstep(.5,.68, big+(1.-vColor.b)*.6+(litterC.r-.3)*.3)*(1.-soilM);
      float slope = 1.-normalize(vWN).y; soilM = max(soilM, smoothstep(.3,.5,slope+(big-.5)*.3));
      vec3 c = mix(mix(grassC*vec3(.95,1.05,.8), litterC, litM), soilC, soilM);
      float wet = smoothstep(.35,.95, vColor.g); c *= mix(1.,.5,wet);
      float puddle = soilM*smoothstep(.62,.72, vnoise(vWPos.xz*.42+7.))*smoothstep(.12,.02,slope);
      c *= mix(1.,.45,puddle);
      float dU = -.65 - vWPos.y; c *= mix(vec3(1.), vec3(.35,.62,.6), smoothstep(0.,1.1,dU)*step(${'-3.'},vWPos.y)*wet);
      diffuseColor.rgb = c * mix(.35,1.,vColor.b) * (.8+.4*big);`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mix(mix(.95,.42,wet*soilM), .07, puddle);')
      .replace('#include <normal_fragment_maps>', /* glsl */`
      vec3 nt = mix(mix(texture2D(uGrassN,uvg).xyz, texture2D(uLitterN,uvg*.9).xyz, litM), texture2D(uSoilN,uvg*.8).xyz, soilM)*2.-1.;
      nt.xy *= 1.-puddle; vec3 wN = normalize(normalize(vWN) + vec3(nt.x, 0., -nt.y)*.85);
      normal = normalize((viewMatrix*vec4(wN,0.)).xyz);`);
    if (color) f = f.replace('#include <alphatest_fragment>', `${color}\n#include <alphatest_fragment>`);
    f = f.replace('#include <opaque_fragment>', `${WAVE_GLOW}${emissive}\n#include <opaque_fragment>`);
    s.fragmentShader = f;
    mat.userData.shader = s;
  };
  mat.customProgramCacheKey = () => JSON.stringify([wind, leaf, moss, terrain, key]);
  return mat;
}

const cache = new Map();
/** glTF material -> game material, chosen by name prefix (see docs/CONTRACT.md). */
export function gameMaterial(src, hasWind) {
  const id = src.uuid + hasWind; if (cache.has(id)) return cache.get(id);
  const n = src.name; let m;
  const base = { map: src.map, vertexColors: true, color: src.color?.clone() };
  if (src.map) src.map.anisotropy = 8;
  if (n.startsWith('leaf_')) m = patch(new THREE.MeshLambertMaterial({ ...base, side: THREE.DoubleSide, alphaTest: .42, alphaToCoverage: false }), { wind: hasWind, leaf: 1.0, key: n === 'leaf_plants' ? '' : 'treeleaf' });
  else if (n.startsWith('plant_')) m = patch(new THREE.MeshLambertMaterial({ ...base, side: THREE.DoubleSide }), { wind: hasWind, leaf: .7 });
  else if (n.startsWith('bark_') || n.startsWith('rock_')) m = patch(new THREE.MeshStandardMaterial({ ...base, normalMap: src.normalMap, roughness: .88, color: n[0] === 'b' ? new THREE.Color(1.5, 1.42, 1.32) : new THREE.Color(1.3, 1.3, 1.28) }), { wind: hasWind, moss: n[0] === 'r' ? .14 : /rings|wood/.test(n) ? -.3 : .02 });
  else if (n.startsWith('glow_')) m = patch(new THREE.MeshStandardMaterial({ ...base, emissive: 0xffb45e, emissiveIntensity: 2.2, roughness: 1 }), { wind: hasWind });
  else m = patch(new THREE.MeshLambertMaterial({ ...base, side: THREE.DoubleSide }), { wind: hasWind });
  m.name = n; cache.set(id, m); return m;
}
