// Real hair: the skin is drawn several times in one instanced call, each shell a little further out, and every strand
// is cut out of the shells by a noise fixed to the rest pose. Length comes from the `_FUR` attribute painted in Blender.
import * as THREE from 'three';
import { patch } from './materials.js';
const LEN = { fox: .10, deer: .055, rabbit: .06, jay: .03 }, CELL = { fox: .0046, deer: .0044, rabbit: .004, jay: .0038 }, MAX = 24;
const TONE = { deer: [.60, .62, .80], fox: [.90, .84, .86], rabbit: [1, 1, 1], jay: [1, 1, 1] };   // coats under the game's warm sun

const VPARS = 'attribute float shell, _fur; uniform float uLen; varying float vShell, vFur; varying vec3 vRest, vComb;';
const VERT = /* glsl */`vShell = shell; vFur = _fur; vRest = position; vComb = vec3(0.,-.4,-1.);
  if (shell > 0.) { vec3 fN = normalize(normal), fB = vec3(0., -.55, -1.), fC = fB - fN*dot(fB, fN); vComb = fC; fC.x += .10*sin(uTime*1.7 + position.z*5. + position.y*3.); transformed += (fN*(shell*.62 - shell*shell*.18) + fC*pow(shell, 1.35)*.95)*uLen*_fur; }`;
const FPARS = /* glsl */`uniform float uCell, uNear; varying float vShell, vFur; varying vec3 vRest, vComb;
  vec3 fh(vec3 p){ p = fract(p*vec3(.1031,.1030,.0973)); p += dot(p, p.yxz+33.33); return fract((p.xxy+p.yxx)*p.zyx); }
  float strand(vec3 p, float s, out float tone){ vec3 c = normalize(vComb + vec3(0.,0.,-1e-4))*vec3(1.,1.,.4); vec3 i = floor(p), f = fract(p); float best = 1e3; tone = .5;
    vec3 sd = step(.5, f)*2.-1.; for (int k = 0; k < 4; k++) { vec3 o = k == 0 ? vec3(0.) : k == 1 ? vec3(sd.x,0.,0.) : k == 2 ? vec3(0.,sd.y,0.) : vec3(0.,0.,sd.z); vec3 r = fh(i+o+7.), d = o + .5 + (r-.5)*.8 - f; float h = .45+.55*r.x, al = dot(d, normalize(c)), q = length(d - normalize(c)*al*.6) - mix(.60, .13, pow(clamp(s/h, 0., 1.), 1.3)) + step(h, s)*9.; if (q < best) { best = q; tone = r.y; } }
    return best; }`;
const COLOR = /* glsl */`{ float cam = length(vViewPosition), tone = .5, a = 1.;
  if (vShell > 0.) { if (vFur < .03) discard; float d = strand(vRest/(uCell*vec3(1.,1.,2.5)), vShell, tone), w = max(fwidth(d), .02); a = clamp(.5 - d/w, 0., 1.);
    #ifdef ALPHA_TO_COVERAGE
      if (a < .06) discard;
    #else
      if (a < .5) discard;
    #endif
  }
  float depth = mix(1., mix(.50, 1.12, pow(vShell, .7)), clamp(vFur*2.4, 0., 1.)*uNear); diffuseColor.rgb *= depth*mix(1., .84+.32*tone, uNear*step(.001, vShell))*(.93+.14*vnoise(vRest.zy*9.+vRest.x*6.)); diffuseColor.a = a; }`;
const RIM = 'float fV = 1.-abs(dot(normal, normalize(vViewPosition))); outgoingLight += diffuseColor.rgb*(.05 + .55*fV*fV*fV*vShell);';
// wet eyes: a soft window of sky and a small sharp glint, always there even in the shade
const EYE = 'vec3 eR = reflect(-normalize(vViewPosition), normal); outgoingLight += vec3(.75,.85,.95)*smoothstep(.80,.99, dot(eR, normalize(vec3(-.30,.80,.52))))*.35 + vec3(1.,.97,.9)*smoothstep(.975,.99, dot(eR, normalize(vec3(.22,.72,.66))))*1.6;';

/** Replaces the materials of an animal and prepares its shells. Shared by all its copies. */
export function furnish(gltf, name, msaa) {
  gltf.scene.traverse(o => { if (!o.isMesh) return; const s = o.material; if (s.map) s.map.anisotropy = 8; const base = { map: s.map, vertexColors: s.vertexColors, color: s.color };
    if (/^eye/.test(s.name)) { o.material = patch(new THREE.MeshLambertMaterial(base), { snow: 0, key: 'eye', emissive: EYE }); return; }
    const near = { value: 1 }, tone = new THREE.Color(...TONE[name]).multiply(s.color), g = o.geometry; if (!g.attributes._fur) g.setAttribute('_fur', new THREE.BufferAttribute(new Float32Array(g.attributes.position.count), 1));
    o.userData.fur = true; o.material = patch(new THREE.MeshLambertMaterial({ ...base, color: tone, side: name === 'jay' ? THREE.DoubleSide : THREE.FrontSide, alphaToCoverage: msaa > 0 }), { leaf: .28, snow: 0, key: 'fur', vertexPars: VPARS, vertex: VERT, pars: FPARS, color: COLOR, emissive: RIM, uniforms: { uLen: { value: LEN[name] }, uCell: { value: CELL[name] }, uNear: near } }); });
}
/** Gives one copy its own shell count: returns set(n), n = 0 for bare skin. */
export function shells(root) {
  const list = []; root.traverse(o => { if (!o.userData.fur) return; const s = o.geometry, g = new THREE.InstancedBufferGeometry(); g.index = s.index; for (const k in s.attributes) g.setAttribute(k, s.attributes[k]); g.setAttribute('shell', new THREE.InstancedBufferAttribute(new Float32Array(MAX + 1), 1)); g.boundingSphere = s.boundingSphere; o.geometry = g; list.push(g); });
  // outermost shell first: what it covers is then skipped by the depth test
  let now = -1; return n => { n = Math.min(MAX, Math.round(n)); if (n === now) return; now = n; for (const g of list) { const a = g.attributes.shell; for (let i = 0; i <= n; i++) a.array[i] = n ? 1 - i / n : 0; a.needsUpdate = true; g.instanceCount = n + 1; } };
}
