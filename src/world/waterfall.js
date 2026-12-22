// The waterfall: three curtains of water in free fall that break into foam, spray at the foot, and a flow that bends around the hidden passage.
import * as THREE from 'three';
import { patch, U } from './materials.js';

const SPRAY = { minimal: .3, low: .5, medium: .8, high: 1 };
export function makeFall(scene, { x: cx, z: cz, top, level, tier }) {
  const H = top - level, T = Math.sqrt(H / 4.9), lite = tier === 'minimal', u = { uPart: { value: 0 }, uGlow: { value: 0 }, uDust: { value: -1 }, uShake: { value: 0 } };
  const G = `const float TT = ${T.toFixed(4)}; uniform float uPart, uGlow, uShake;
    /* a stone splits the flow at the brink; the gap runs down with the water and widens as it falls */
    float parted(float t){ return smoothstep(0., .28, uPart*1.6 - t - .04); }
    float gap(float s, float t, float f){ float n = vnoise(vec2(s*5.1, f*1.9))-.5, m = vnoise(vec2(s*9.7+3., f*4.6))-.5; return max(0., parted(t)*(.34 + .86*smoothstep(0.,.62,t) + (n*.34+m*.16)*smoothstep(.1,.6,t))); }`;
  // ---- curtains: left and right halves, so the middle can open without tearing a triangle
  const NX = lite ? 10 : 20, NY = lite ? 36 : 64, a = [], idx = [], layers = lite ? [1] : [0, 1, 2];
  for (const L of layers) for (const s of [-1, 1]) { const o = a.length / 4; for (let j = 0; j <= NY; j++) for (let i = 0; i <= NX; i++) a.push(s, i / NX, j / NY, L); for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) { const p = o + j * (NX + 1) + i, q = p + NX + 1; s > 0 ? idx.push(p, q, p + 1, p + 1, q, q + 1) : idx.push(p, p + 1, q, p + 1, q + 1, q); } }
  const n = a.length / 4, g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3)); g.setAttribute('normal', new THREE.BufferAttribute(Float32Array.from({ length: n * 3 }, (_, i) => [0, .35, .94][i % 3]), 3)); g.setAttribute('a', new THREE.Float32BufferAttribute(a, 4)); g.setIndex(idx); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, level + H / 2, .5), H * .75);
  const m = patch(new THREE.MeshLambertMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide }), { key: 'fall' + (lite ? 'L' : ''), snow: 0, uniforms: u,
    vertexPars: `attribute vec4 a; varying vec4 vA; varying vec3 vE; ${G}`,
    vertex: /* glsl */`{ float s = a.x, x = a.y, L = a.w, lead = .16; float t = max(0.,(a.z-lead)/(1.-lead))*TT, back = min(0.,a.z/lead-1.);
      float tau = t + back*.9, y = ${top.toFixed(3)} - 4.9*t*t + .035*smoothstep(-.6,0.,back)*(1.-smoothstep(0.,.2,t)), z = back*1.9 + t*.98;
      float f = tau - uTime, op = parted(t), w = back < 0. ? op*.34*smoothstep(-.42,0.,back) : gap(s,t,f);
      float hw = 1.40 + .20*t/TT + (vnoise(vec2(s*3.7+L*7.1, f*2.3))-.5)*.34*smoothstep(.05,.7,t) + (L-1.)*.05;
      float X = w + x*(hw + op*.38*smoothstep(0.,.7,t) - w*.94); z += (vnoise(vec2(s*x*2.1+L*5.3, f*2.1))-.5)*.30*smoothstep(.1,.9,t) + (L-1.)*.13*smoothstep(0.,.5,t) + op*.24*exp(-x*2.5)*smoothstep(0.,.3,t);
      transformed = vec3(s*X, y, z); vA = vec4(s*x*1.45, tau, L, t/TT); vE = vec3(x, X-w, op); }`,
    pars: `varying vec4 vA; varying vec3 vE; ${G} float white;`,
    color: /* glsl */`{ float f = vA.y-uTime, L = vA.z, sx = vA.x + L*13.7, br = smoothstep(.10,.85,vA.w), foot = smoothstep(${(level + 1.3).toFixed(2)},${level.toFixed(2)},vWPos.y);
      float n0 = vnoise(vec2(sx*1.7, f*1.15)), n1 = vnoise(vec2(sx*5.2+n0, f*2.6)), n2 = vnoise(vec2(sx*14.+n1*1.6, f*5.2)), n3 = vnoise(vec2(sx*37.+n2, f*11.));
      float d = n0*.24+n1*.34+n2*.26+n3*.16, side = n2-vnoise(vec2((sx+.035)*14.+n1*1.6, f*5.2));
      float al = L < .5 ? mix(.62, smoothstep(.36,.60,d), br*.85) : L < 1.5 ? mix(.80, smoothstep(.30,.56,d+.05*(1.-br)), br) : smoothstep(.50,.68,d)*smoothstep(.12,.5,vA.w)*.95;
      float outer = smoothstep(1.,.70, vE.x + (n1-.5)*.34*br + (n2-.5)*.14), in0 = vE.y + (n1-.5)*.16 + (n2-.5)*.12, inner = mix(1., smoothstep(.0,.13,in0), vE.z), rim = vE.z*exp(-max(vE.y,0.)*5.5);
      al = max(al, rim*.5*smoothstep(.25,.6,d+.2)); al = max(al, foot*smoothstep(.25,.6,d+.15)*.9); al *= outer*inner*smoothstep(-.9,-.35,vA.y);
      white = clamp(br*.55 + smoothstep(.44,.70,d)*(.35+.5*br) + rim*.5 + foot*.35 - .12, 0., 1.);
      vec3 c = mix(mix(vec3(.045,.135,.135), vec3(.16,.36,.35), smoothstep(.3,.7,d)), vec3(.80,.90,.91), white); c *= .80 + side*1.5*(.35+.65*br) + (d-.5)*.55; diffuseColor = vec4(max(c,vec3(0.)), al); if (al < .015) discard; }`,
    emissive: /* glsl */`{ vec3 Vd = normalize(vWPos-cameraPosition); outgoingLight += diffuseColor.rgb*vec3(.10,.12,.12)*(.4+white) + vec3(.30,.42,.40)*pow(1.-abs(Vd.z*.8),3.)*(1.-white)*.22;
      float gl = exp(-dot((vWPos.xy-vec2(${cx.toFixed(1)},1.5))*vec2(.62,.46),(vWPos.xy-vec2(${cx.toFixed(1)},1.5))*vec2(.62,.46))); outgoingLight += mix(vec3(1.,.50,.15), vec3(.35,.95,.85), .35*uPart)*uGlow*gl*(.25+.6*white)*.55; }` });
  const fall = new THREE.Mesh(g, m); fall.position.set(cx, 0, cz); fall.renderOrder = 2; scene.add(fall); m.userData.uPart = u.uPart;

  // ---- loose water: drops beside the curtain, splashes, drifting mist, and the dust of the moving stone
  const q = SPRAY[tier] ?? 1, N = [Math.round(170 * q), Math.round(230 * q), Math.round(34 * q), 26], tot = N.reduce((x, y) => x + y), sd = new Float32Array(tot * 4), kd = new Float32Array(tot); let k = 0; N.forEach((c, t) => { for (let i = 0; i < c; i++, k++) { kd[k] = t; for (let j = 0; j < 4; j++) sd[k * 4 + j] = Math.random(); } });
  const b = new THREE.PlaneGeometry(2, 2), ig = new THREE.InstancedBufferGeometry(); ig.index = b.index; ig.setAttribute('position', b.attributes.position); ig.setAttribute('s', new THREE.InstancedBufferAttribute(sd, 4)); ig.setAttribute('kd', new THREE.InstancedBufferAttribute(kd, 1)); ig.instanceCount = tot;
  const sm = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { ...u, uTime: U.uTime, uFogCol: U.uFogCol, uWind: U.uWind, uFlash: U.uFlash }, vertexShader: /* glsl */`float h21(vec2 p){ p = fract(p*vec2(123.34,345.45)); p += dot(p,p+34.345); return fract(p.x*p.y); }
      float vnoise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h21(i),h21(i+vec2(1,0)),f.x), mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x), f.y); }
      ${G} attribute vec4 s; attribute float kd; uniform float uTime, uWind, uDust; varying vec2 q; varying float vA, vK, vGl;
      void main(){ q = position.xy; vK = kd; vec3 p; float S = .02, al = 0., st = 1., rot = 0.; float sg = s.x < .5 ? -1. : 1., r = fract(s.x*2.); float open = smoothstep(.75,1.,uPart);
        float foot = sg*mix(r*1.6, 1.22+r*.75, open);
        if (kd < .5) { float t = fract(s.y+uTime*(1./TT)*.94)*TT, y = ${top.toFixed(3)}-4.9*t*t, w = gap(sg,t,t-uTime); float X = mix(r, .90+.30*r*r, step(.5,s.w)); p = vec3(sg*(w+X*(1.62+.4*parted(t)-w*.8)), y, t*(.98+s.z*.30)+.10); S = .005+.009*s.z*s.z; st = 1.5+t*7.; al = .5*smoothstep(.2,.7,t); }
        else if (kd < 1.5) { float L = .55+.35*s.w, c = floor(uTime/L+s.y), t = fract(uTime/L+s.y)*L; float a = fract(s.z+c*.618)*6.283; p = vec3(foot+cos(a)*(.5+s.w)*t, ${level.toFixed(2)}+(1.5+2.0*fract(s.w*7.+c*.37))*t-4.9*t*t, 1.12+sin(a)*(.45+s.w)*t+.1); S = .011+.016*s.w; st = 1.5; al = .8*(1.-t/L)*step(${level.toFixed(2)},p.y); }
        else if (kd < 2.5) { float t = fract(s.y+uTime*(.10+.07*s.w)); p = vec3(foot*(1.+t*.45)+uWind*t*.25, ${(level + .1).toFixed(2)}+t*(.5+1.5*s.z), 1.0+t*(1.1+s.w*.8)); S = .35+t*1.05; rot = s.z*6.283+t*1.5; al = smoothstep(0.,.18,t)*(1.-t)*(1.-t)*.20; }
        else { float t = uDust-s.y*2.7; p = vec3((s.x-.5)*2.7, .06+t*.22*s.z, -1.15+.25*s.w+t*.38); S = .16+t*.42; rot = s.z*6.+t*.6; al = uDust < 0. ? 0. : smoothstep(0.,.25,t)*smoothstep(1.9,.2,t)*.34; }
        vec4 mv = viewMatrix*vec4(p+vec3(${cx.toFixed(2)},0.,${cz.toFixed(2)}),1.); vec2 o = mat2(cos(rot),sin(rot),-sin(rot),cos(rot))*position.xy*vec2(1.,st)*S; mv.xy += o; vGl = exp(-dot(p.xy-vec2(0.,1.2),p.xy-vec2(0.,1.2))*.22)*uGlow; vA = al*smoothstep(.25,.9,-mv.z); gl_Position = al <= 0. ? vec4(2.,2.,2.,1.) : projectionMatrix*mv; }`,
    fragmentShader: `uniform vec3 uFogCol; uniform float uFlash; varying vec2 q; varying float vA, vK, vGl; void main(){ float r = length(q); if (r > 1.) discard; float soft = vK < 1.5 ? smoothstep(1.,.3,r) : pow(1.-r,1.4); vec3 c = vK > 2.5 ? vec3(.30,.28,.23)+uFogCol*.4 : vK > 1.5 ? vec3(.34,.44,.45)+uFogCol*.9 : vec3(.62,.74,.75)+uFogCol*.5; gl_FragColor = vec4(c*(1.+uFlash) + vec3(1.,.60,.24)*vGl*.55, soft*vA); }` });
  const spray = new THREE.Mesh(ig, sm); spray.frustumCulled = false; spray.renderOrder = 3; scene.add(spray);
  spray.onBeforeRender = () => {}; const at = new THREE.Vector3(cx, 2, cz); return { fall, spray, u, cull: cam => { const d = cam.position.distanceTo(at); spray.visible = d < 42 && cam.position.y > -.5; } };
}
