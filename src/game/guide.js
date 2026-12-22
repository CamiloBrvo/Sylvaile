// Finding flowers: light columns over sleeping flowers, a pollen trail to follow, "seen" flowers for the map.
import * as THREE from 'three';
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), TINT = { coneflower: [1, .55, .75], poppy: [1, .42, .30], sunflower: [1, .80, .30], waterlily: [.95, .72, .95] };
export const SPECIES_FR = { coneflower: 'Échinacée', poppy: 'Coquelicot', sunflower: 'Tournesol', waterlily: 'Nénuphar' };

export class Guide {
  constructor(world, overlay, wu, U) {
    this.W = world; this.on = {}; this.target = null; this.tick = 0; const n = world.flowers.length;
    // beacons
    const pl = new THREE.PlaneGeometry(1, 1), g = new THREE.InstancedBufferGeometry(); g.index = pl.index; g.setAttribute('position', pl.attributes.position); this.at = new THREE.InstancedBufferAttribute(new Float32Array(n * 4), 4); const col = new Float32Array(n * 3);
    this.col = new THREE.InstancedBufferAttribute(col, 3); g.setAttribute('at', this.at); g.setAttribute('col', this.col); this.place();
    const soft = `uniform sampler2D tDepth; uniform vec2 uNF, uRes; varying float vZ; float soft(){ float d = texture2D(tDepth, gl_FragCoord.xy/uRes).r*2.-1.; float z = 2.*uNF.x*uNF.y/(uNF.y+uNF.x-d*(uNF.y-uNF.x)); return clamp((z-vZ)*1.6+.5, 0., 1.); }`;
    const mk = (geo, vs, fs, uni = {}) => { const m = new THREE.Mesh(geo, new THREE.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { uTime: U.uTime, tDepth: wu.tDepth, uNF: wu.uNF, uRes: wu.uRes, ...uni }, vertexShader: vs, fragmentShader: soft + fs })); m.frustumCulled = false; overlay.add(m); return m; };
    this.beacon = mk(g, `attribute vec4 at; attribute vec3 col; varying vec2 q; varying vec3 vC; varying float vZ, vA; void main(){ q = position.xy*2.; vec3 rt = normalize(vec3(viewMatrix[0][0],0.,viewMatrix[2][0])); float D = distance(at.xyz,cameraPosition); float w = .55 + D*.012; vec3 p = at.xyz + rt*position.x*w*2. + vec3(0.,(position.y+.5)*(7.+D*.05)-.2,0.); vC = col; vA = at.w*smoothstep(3.,14.,D)*smoothstep(125.,80.,D); vec4 mv = viewMatrix*vec4(p,1.); vZ = -mv.z; gl_Position = projectionMatrix*mv; }`,
      `uniform float uTime; varying vec2 q; varying vec3 vC; varying float vA; void main(){ float y = q.y*.5+.5; float b = exp(-q.x*q.x*9.)*pow(1.-y,1.7)*smoothstep(0.,.05,y); float r = exp(-q.x*q.x*60.)*pow(1.-y,3.); b *= .8+.2*sin(uTime*1.3+y*7.); gl_FragColor = vec4(mix(vC,vec3(1.,.93,.78),.35)*(b*.30+r*.35)*vA*soft(), 1.); }`);
    // pollen trail
    const N = this.N = 260, tg = new THREE.InstancedBufferGeometry(); tg.index = pl.index; tg.setAttribute('position', pl.attributes.position); this.tp = new THREE.InstancedBufferAttribute(new Float32Array(N * 4), 4); tg.setAttribute('at', this.tp); const s = new Float32Array(N * 4); for (let i = 0; i < N * 4; i++) s[i] = Math.random(); tg.setAttribute('s', new THREE.InstancedBufferAttribute(s, 4));
    this.tu = { uT0: { value: -99 }, uCol: { value: new THREE.Color(1, .8, .5) } };
    this.trail = mk(tg, `attribute vec4 at, s; uniform float uTime, uT0; varying vec2 q; varying float vZ, vA; void main(){ float T = uTime-uT0, k = at.w; float on = smoothstep(k*2.6, k*2.6+.35, T)*smoothstep(11.,8.,T-k*2.); vec3 p = at.xyz + (s.xyz-.5)*vec3(.55,.45,.55) + vec3(sin(uTime*1.3+s.x*30.),sin(uTime*1.7+s.y*30.),cos(uTime*1.1+s.z*30.))*.12; float run = exp(-pow(fract(k*2.-uTime*.45+s.w*.05)-.5,2.)*60.); vec4 mv = viewMatrix*vec4(p,1.); float D = -mv.z; float S = (.030+.035*s.w)*(1.+run*.9) + D*.0008; mv.xy += position.xy*2.*S; q = position.xy*2.; vZ = D-.15; vA = on*(.35+.9*run)*smoothstep(.5,1.4,D)*smoothstep(70.,40.,D); gl_Position = vA>0. ? projectionMatrix*mv : vec4(2.,2.,2.,1.); }`,
      `uniform vec3 uCol; varying vec2 q; varying float vA; void main(){ float r = length(q); if(r>1.) discard; gl_FragColor = vec4(mix(uCol, vec3(1.,.95,.8), smoothstep(.5,0.,r))*pow(1.-r,1.8)*vA*1.7*soft(), 1.); }`, this.tu); this.trail.visible = false;
  }
  /** Reads the current set of flowers. */
  place() { this.W.flowers.forEach((f, i) => { this.at.array.set([f.top.x, f.top.y, f.top.z, 0], i * 4); this.col.array.set(TINT[f.species] ?? TINT.coneflower, i * 3); }); this.at.needsUpdate = this.col.needsUpdate = true; }
  nearest(pos) { let b = null, d = 1e9; for (const f of this.W.flowers) if (!f.bloomed) { const D = f.top.distanceTo(pos); if (D < d) { d = D; b = f; } } return b; }
  scent(pos, time) {
    if (this.pin?.flower?.bloomed) this.pin = null; const f = this.pin?.flower ?? this.pin ?? this.nearest(pos); if (!f) return null; this.target = f; const way = [pos.clone()]; if (this.W.inCave(pos)) way.push(...this.W.cave.wayOut(pos)); if (this.W.inside(pos) && !f.inside && this.W.door) way.push(this.W.door.clone()); if (f.inside && !this.W.inside(pos) && this.W.door) way.push(this.W.door.clone()); way.push(f.top.clone().add(V(0, .25, 0)));
    const pts = [], L = way.slice(1).reduce((a, p, i) => a + p.distanceTo(way[i]), 0), step = Math.max(.6, L / 70); let last = way[0].clone();
    for (let i = 1; i < way.length; i++) { const a = way[i - 1], b = way[i], n = Math.max(2, Math.ceil(a.distanceTo(b) / step)); for (let k = 0; k < n; k++) { const t = k / n, p = a.clone().lerp(b, t), indoor = this.W.inside(p) || this.W.inCave(p); if (!indoor) { const near = Math.min(k, n - k) * step, g = Math.max(this.W.sample(p.x, p.z), this.W.water.level); p.y = Math.max(p.y, g + Math.min(1.7, .4 + near * .3)); for (let j = 0; j < 3; j++) { const h = this.W.closest(p, 1); if (h && near > 1.5) p.addScaledVector(h.normal, 1.05 - h.distance); } } p.lerp(last, .3); last = p.clone(); pts.push(p); } } pts.push(way.at(-1));
    const curve = new THREE.CatmullRomCurve3(pts), p = V(), span = Math.min(1, 62 / Math.max(L, 1)); for (let i = 0; i < this.N; i++) { const k = i / (this.N - 1); curve.getPoint(k * span, p); this.tp.array.set([p.x, p.y, p.z, k], i * 4); } this.tp.needsUpdate = true;
    this.tu.uT0.value = time; this.tu.uCol.value.setRGB(...(TINT[f.species] ?? TINT.coneflower)); this.until = time + 13; this.trail.visible = true; return f;
  }
  reset() { this.target = this.pin = null; this.place(); this.trail.visible = false; this.W.flowers.forEach(f => f.seen = false); }
  update(dt, pos, time, on) {
    if (this.trail.visible && time > this.until) this.trail.visible = false; this.beacon.visible = on;
    this.W.flowers.forEach((f, i) => { const want = f.bloomed || f.inside ? 0 : f === this.target ? 1.5 : 1, v = this.at.array[i * 4 + 3]; this.at.array[i * 4 + 3] = v + (want - v) * Math.min(1, dt * 1.6); }); this.at.needsUpdate = true;
    if (this.pin && !this.pin.flower && Math.hypot(this.pin.top.x - pos.x, this.pin.top.z - pos.z) < 3.5) { this.pin = null; this.trail.visible = false; this.on.arrived?.(); }
    // one line-of-sight test per frame is enough
    const f = this.W.flowers[this.tick++ % this.W.flowers.length]; if (on && f && !f.seen) { const d = f.top.clone().add(V(0, .3, 0)).sub(pos), D = d.length(); if (D < 26) { const h = this.W.raycast(pos, d.divideScalar(D), D - .7); if (!h) { f.seen = true; if (!f.bloomed) this.on.seen?.(f); } } }
  }
}
