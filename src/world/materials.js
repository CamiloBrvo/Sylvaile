// Turns the raw glTF materials into the game's look: wind, translucent leaves, moss, near-camera fade.
import * as THREE from 'three';

export const U = {                      // uniforms shared by every material
  uTime: { value: 0 }, uPlayer: { value: new THREE.Vector3(0, -99, 0) },
  uWave: { value: new THREE.Vector4(0, 0, 0, -1) },            // xyz centre, w radius of the bloom wave
  uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uWind: { value: 1 },
  uField: { value: null }, uFieldSize: { value: 220 },
  uGrass: { value: null }, uGrassN: { value: null }, uSoil: { value: null }, uSoilN: { value: null }, uLitter: { value: null }, uLitterN: { value: null }, uMoss: { value: null }, uMossN: { value: null },
  uWet: { value: 0 }, uSnow: { value: 0 }, uRain: { value: 0 }, uCloud: { value: 0 }, uFlash: { value: 0 }, uFogCol: { value: new THREE.Color(.16, .22, .24) },
  uCab: { value: new THREE.Vector4(0, 0, 1, 0) }, uCabY: { value: -999 },   // the cabin: position, rotation and floor height, always dry inside
  uOcc: { value: null },                                      // height of the first surface seen from the sky (rain and snow shelter)
};
export const OCC = 220;
export const LITE = { on: false };                           // cheap shading for small graphics chips, chosen before loading

const COMMON = /* glsl */`
uniform float uTime, uWind, uFieldSize, uWet, uSnow, uRain, uCloud, uFlash; uniform vec3 uPlayer, uSunDir; uniform vec4 uWave;
float h21(vec2 p){ p = fract(p*vec2(123.34, 345.45)); p += dot(p, p+34.345); return fract(p.x*p.y); }
float vnoise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x), mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x), f.y); }
`;
const WEATHER = /* glsl */`
uniform sampler2D uOcc; uniform vec3 uFogCol; uniform vec4 uCab; uniform float uCabY;
float indoors(vec3 p){ vec2 d = p.xz-uCab.xy; vec3 l = vec3(uCab.z*d.x-uCab.w*d.y, p.y-uCabY, uCab.w*d.x+uCab.z*d.y); return step(abs(l.x),5.24)*step(abs(l.z),3.99)*step(-.5,l.y)*step(l.y, 7.41-.55*abs(l.x)); }
float exposed(vec3 p){ float e = 0.; vec2 u = vec2(p.x,-p.z)/220.+.5; for(int i=0;i<4;i++){ vec2 o = vec2(float(i&1)-.5,float(i>>1)-.5)*.008; e += smoothstep(-1.1,-.25, p.y - texture2D(uOcc,u+o).r); } return e*.25; }
vec3 ripples(vec2 p){ vec2 g = vec2(0.); for(int l=0;l<2;l++){ vec2 q = p*(1.+float(l)*.7)+float(l)*17.3, i = floor(q), f = fract(q)-.5; float r = h21(i+float(l)*7.), t = fract(uTime*(1.1+r*.5)+r*9.); vec2 c = (vec2(h21(i+3.1),h21(i+8.7))-.5)*.4; vec2 d = f-c; float D = length(d); float w = sin((D-t*.42)*46.)*smoothstep(.07,0.,abs(D-t*.42))*(1.-t); g += d/max(D,.01)*w; } return vec3(g.x,0.,g.y)*.55; }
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

export function patch(mat, { wind = false, leaf = 0, snow = 1, moss = 0, terrain = false, vertex = '', vertexPars = '', color = '', emissive = '', pars = '', uniforms = {}, key = '' } = {}) {
  mat.onBeforeCompile = s => {
    Object.assign(s.uniforms, U, uniforms);
    s.vertexShader = s.vertexShader
      .replace('#include <common>', `#include <common>\n${COMMON}${wind ? WIND + 'attribute float _wind;' : ''}\nvarying vec3 vWPos; varying vec3 vWN; varying float vFade;\n#ifdef USE_INSTANCING\nattribute float aFade;\n#endif\n${vertexPars}`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>\nvFade = 1.;\n#ifdef USE_INSTANCING\nvFade = aFade;\n#endif\n${vertex}`)
      .replace('#include <project_vertex>', `${WORLDPOS}
        ${wind ? 'wPos4.xyz += windOffset(wPos4.xyz, _wind);' : ''}
        vWPos = wPos4.xyz; vWN = inverseTransformDirection(transformedNormal, viewMatrix);
        vec4 mvPosition = viewMatrix * wPos4; gl_Position = projectionMatrix * mvPosition;`);
    let f = s.fragmentShader.replace('#include <common>', `#include <common>\n${COMMON}\n${WEATHER}varying vec3 vWPos; varying vec3 vWN; varying float vFade;
      uniform sampler2D uMoss, uMossN, uField, uGrass, uGrassN, uSoil, uSoilN, uLitter, uLitterN;\n${pars}`);
    f = f.replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
      if (vFade < 1.) { float dn = fract(52.9829189*fract(dot(gl_FragCoord.xy, vec2(.06711056,.00583715)))); if (vFade >= 0. ? dn > vFade : dn < -vFade) discard; }`);
    if (leaf) {
      f = f.replace('#include <lights_lambert_pars_fragment>', THREE.ShaderChunk.lights_lambert_pars_fragment.replace(
        'vec3 irradiance = dotNL * directLight.color;', /* glsl */`
        float wrapNL = saturate((dot(geometryNormal, directLight.direction)+.35)/1.35);
        float back = pow(saturate(dot(-geometryViewDir, directLight.direction)*.55+.45), 3.);
        vec3 irradiance = wrapNL * directLight.color + directLight.color * vec3(1.05,1.15,.45) * back * ${leaf.toFixed(2)};`))
        .replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal); vec3 nonPerturbedNormal = normal;')
        .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
          { float cd = length(vViewPosition); float ign = fract(52.9829189*fract(dot(gl_FragCoord.xy, vec2(.06711056,.00583715)))); ${/^(cf|wing|fur)/.test(key) ? '' : 'if (cd < 1.7 && ign > (cd-1.)/.7) discard;'} }`);
    }
    if (key === 'treeleaf') f = f.replace('#include <color_fragment>', 'diffuseColor.rgb *= mix(vColor.rgb, vec3(1.), .22) * 1.12;');
    if (moss) f = f.replace('#include <color_fragment>', /* glsl */`#include <color_fragment>
      vec3 wn = normalize(vWN); vec3 bw = abs(wn); bw = pow(bw, vec3(4.)); bw /= bw.x+bw.y+bw.z;
      vec3 mP = vWPos*.62; vec4 mT = texture2D(uMoss, mP.xz)*bw.y + texture2D(uMoss, mP.xy)*bw.z + texture2D(uMoss, mP.zy)*bw.x;
      float mH = dot(mT.rgb, vec3(.4,.9,.2)), mn = vnoise(vWPos.xz*1.3+vWPos.y*.9)*.6 + vnoise(vWPos.zy*4.1+vWPos.x*2.)*.4;
      float mossAmt = smoothstep(.0,.16, wn.y*.62 + (mn-.5)*.95 + ${moss.toFixed(2)} - .52 - smoothstep(1.,9.,vWPos.y)*.10 + (mH-.25)*.75);
      vec3 mossC = mT.rgb*mix(vec3(.80,.92,.55), vec3(1.15,1.12,.60), mn) * mix(.55, 1.05, smoothstep(.05,.45,mH));
      diffuseColor.rgb = mix(diffuseColor.rgb*(1.-.35*smoothstep(0.,.5,mossAmt)*(1.-mossAmt)*2.), mossC*(.5+.5*vColor.r), mossAmt);
      float groundDirt = smoothstep(.8, 0., vWPos.y - texture2D(uField, vWPos.xz/uFieldSize*(320./321.)+.5).r);
      diffuseColor.rgb *= 1. - .34*groundDirt;`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 1., mossAmt);')
      .replace('#include <normal_fragment_maps>', `vec3 smoothN = normal;\n#include <normal_fragment_maps>
      { vec3 mN = texture2D(uMossN, bw.y > .5 ? mP.xz : bw.z > .5 ? mP.xy : mP.zy).xyz*2.-1.; vec3 vn = (viewMatrix*vec4(mN.x, 0., -mN.y, 0.)).xyz; normal = normalize(mix(normal, smoothN + vn*1.1, mossAmt*.9)); }`);
    if (terrain) f = f.replace('#include <color_fragment>', /* glsl */`
      vec2 uvg = vWPos.xz*.23; float big = vnoise(vWPos.xz*.16)*.6 + vnoise(vWPos.xz*.6)*.4;
      vec3 grassC = mix(texture2D(uGrass, uvg).rgb, texture2D(uGrass, uvg*.37+.3).rgb, .45);
      vec3 litterC = texture2D(uLitter, uvg*.9).rgb, soilC = texture2D(uSoil, uvg*.8).rgb;
      float soilM = smoothstep(.35,.65, vColor.r + (soilC.g-.35)*.6), litM = smoothstep(.5,.68, big+(1.-vColor.b)*.6+(litterC.r-.3)*.3)*(1.-soilM);
      float slope = 1.-normalize(vWN).y; soilM = max(soilM, smoothstep(.3,.5,slope+(big-.5)*.3));
      vec3 c = mix(mix(grassC*vec3(.95,1.05,.8), litterC, litM), soilC, soilM);
      float wet = smoothstep(.35,.95, vColor.g); c *= mix(1.,.5,wet);
      float exT = mix(.45,1.,exposed(vWPos+vec3(0.,.3,0.))); float pn = vnoise(vWPos.xz*.42+7.)*.62 + vnoise(vWPos.xz*1.3+3.)*.28 + vnoise(vWPos.xz*4.1)*.10 - (soilC.g-.35)*.25; float puddle = max(soilM*smoothstep(.98-.44*uWet, 1.05-.44*uWet, pn), smoothstep(.80,.86,pn))*smoothstep(0.,.35,uWet)*(1.-uSnow)*smoothstep(.12,.02,slope);
      c *= mix(1.,.45,puddle); c *= mix(1.,.66,uWet*exT*(1.-puddle));
      float dU = -.65 - vWPos.y; c *= mix(vec3(1.), vec3(.35,.62,.6), smoothstep(0.,1.1,dU)*step(${'-3.'},vWPos.y)*wet);
      diffuseColor.rgb = c * mix(.35,1.,vColor.b) * (.8+.4*big);`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mix(mix(mix(.95,.55,uWet*exT),.42,wet*soilM), .07, puddle);')
      .replace('#include <normal_fragment_maps>', /* glsl */`
      vec3 nt = mix(mix(texture2D(uGrassN,uvg).xyz, texture2D(uLitterN,uvg*.9).xyz, litM), texture2D(uSoilN,uvg*.8).xyz, soilM)*2.-1.;
      nt.xy *= 1.-puddle; vec3 wN = normalize(normalize(vWN) + vec3(nt.x, 0., -nt.y)*.85*(1.-uSnow*.6) + ripples(vWPos.xz*2.6)*puddle*uRain*exT);
      normal = normalize((viewMatrix*vec4(wN,0.)).xyz);`);
    // weather on every surface: rain darkens and polishes, snow settles on what faces the sky
    const std = f.includes('#include <roughnessmap_fragment>') || terrain;
    if (snow) f = f.replace('#include <alphatest_fragment>', `#include <alphatest_fragment>
      { float ex = uWet+uSnow > .001 ? exposed(vWPos + vec3(0.,.25,0.)) : 0., dry = 1.-indoors(vWPos); ${terrain ? '' : `diffuseColor.rgb *= mix(1., ${leaf ? '.84' : '.62'}, uWet*mix(.45,1.,ex)*dry);`}
        float sy = normalize(vWN).y, sn = vnoise(vWPos.xz*2.3+vWPos.y)*.6+vnoise(vWPos.xz*9.)*.4;
        float sw = smoothstep(.0,.34, sy*.75 + sn*.85 - 1.22 + uSnow*mix(.50,.94,ex)) * uSnow * dry * ${snow.toFixed(2)}${terrain ? '*(1.-puddle*.8)*smoothstep(-.75,-.3,vWPos.y)' : ''};
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.60,.67,.76)*(.72+.42*sn), sw); }`);
    if (std && !terrain && snow) f = f.replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\nroughnessFactor *= mix(1., .42, uWet*.9*(1.-uSnow)*(1.-indoors(vWPos)));');
    if (color) f = f.replace('#include <alphatest_fragment>', `${color}\n#include <alphatest_fragment>`);
    f = f.replace('#include <opaque_fragment>', `${WAVE_GLOW} outgoingLight += diffuseColor.rgb*vec3(.55,.62,.85)*uFlash*(.5+.5*normalize(vWN).y);${leaf && snow ? ' outgoingLight += vec3(.10,.13,.14)*uWet*pow(clamp(1.-abs(dot(normalize(vNormal), normalize(vViewPosition))),0.,1.), 3.);' : ''}${terrain ? ' { vec3 pV = normalize(vWPos-cameraPosition), pN = normalize(vec3(0.,1.,0.) + ripples(vWPos.xz*2.6)*uRain*exT*.7); float pf = .05+.95*pow(clamp(1.+dot(pV,pN),0.,1.),4.); vec3 pr = reflect(pV,pN); outgoingLight = mix(outgoingLight, uFogCol*(1.2+1.6*vnoise(pr.xz/(pr.y+.3)*2.)) + uFlash*.4, puddle*pf); }' : ''}${emissive}\noutgoingLight = min(max(outgoingLight, vec3(0.)), vec3(40.));\n#include <opaque_fragment>`);
    s.fragmentShader = f;
    mat.userData.shader = s;
  };
  mat.customProgramCacheKey = () => JSON.stringify([wind, leaf, moss, terrain, snow, key]);
  return mat;
}

const cache = new Map();
/** glTF material -> game material, chosen by name prefix (see docs/CONTRACT.md). */
export function gameMaterial(src, hasWind) {
  const id = src.uuid + hasWind; if (cache.has(id)) return cache.get(id);
  const n = src.name; let m;
  const rep = LITE.on ? THREE.MeshLambertMaterial : THREE.MeshStandardMaterial, full = LITE.on ? {} : { normalMap: src.normalMap, roughnessMap: src.roughnessMap, aoMap: src.aoMap, roughness: src.roughnessMap ? 1 : .88, metalness: 0 };
  const base = { map: src.map, vertexColors: true, color: src.color?.clone() };
  for (const t of [src.map, src.normalMap, src.roughnessMap, src.aoMap]) if (t) t.anisotropy = 8;
  if (n.startsWith('leaf_')) m = patch(new THREE.MeshLambertMaterial({ ...base, side: THREE.DoubleSide, alphaTest: .42, alphaToCoverage: false }), { wind: hasWind, leaf: 1.0, key: n === 'leaf_plants' ? '' : 'treeleaf' });
  else if (n.startsWith('plant_')) m = patch(new THREE.MeshLambertMaterial({ ...base, side: THREE.DoubleSide }), { wind: hasWind, leaf: .7 });
  else if (n.startsWith('bark_') || n.startsWith('rock_')) m = patch(new rep({ ...base, ...full, color: new THREE.Color(1.25, 1.24, 1.22) }), { wind: hasWind, moss: n === 'rock_hearth' ? -.6 : n[0] === 'r' ? .14 : /rings|wood/.test(n) ? -.3 : .02 });
  else if (/^(wood_|fabric_|metal_)/.test(n)) m = patch(new rep({ ...base, ...full, side: src.side }), { wind: false, moss: /shingle|roof/.test(n) ? .06 : 0, key: 'cabin' });
  else if (n.startsWith('glass_')) m = patch(new THREE.MeshLambertMaterial({ ...base, transparent: true, opacity: Math.min(src.opacity ?? .3, .45), depthWrite: false, side: THREE.DoubleSide }), { key: 'glass' });
  else if (n.startsWith('glow_')) m = patch(new THREE.MeshStandardMaterial({ ...base, ...(n === 'glow_fire' ? { emissive: 0xffc890, emissiveMap: src.map, emissiveIntensity: 1.5 } : { emissive: 0xffb45e, emissiveIntensity: 2.2 }), roughness: 1 }), { wind: hasWind });
  else m = patch(new THREE.MeshLambertMaterial({ ...base, side: THREE.DoubleSide }), { wind: hasWind });
  m.name = n; cache.set(id, m); return m;
}
