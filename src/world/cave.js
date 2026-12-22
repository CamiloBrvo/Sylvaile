// The secret of the stele: its runes wake up, the waterfall opens, and a sanctuary full of butterflies waits behind it.
import * as THREE from 'three';
import { patch, U, LITE } from './materials.js';
import { Collision } from './collision.js';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), { clamp, damp, lerp, smoothstep } = THREE.MathUtils;
const SWARM = { minimal: 220, low: 380, medium: 700, high: 1000 }, LEAVES = { minimal: 500, low: 900, medium: 1700, high: 2600 };
const TREE = V(-1, -4.2, -80.2), POND = V(-1, -5.05, -73.6), GIANT = V(-1, -.75, -75.2), CENTRE = V(-1, -1, -75.5), SILL = V(2, .572, -55.6), SINK = 3.35;
const TUNNEL = [[2, 1.5, -51.5], [2, 1.45, -55.2], [2, 1.35, -57.5], [3, .5, -60.2], [3.1, -.9, -62.6], [1.2, -2.3, -65], [-.8, -2.6, -68]].map(a => V(...a));

const NOISE = /* glsl */`
float h21(vec2 p){ p = fract(p*vec2(123.34,345.45)); p += dot(p,p+34.345); return fract(p.x*p.y); }
float vnoise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h21(i),h21(i+vec2(1,0)),f.x), mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x), f.y); }
uniform float uTime, uWarm, uCool, uGrow, uDay; uniform vec3 uPlayer;`;

/** The butterfly carved on the stele, as two polygons (one side), about .42 wide. */
const FORE = [[.035, .06], [.12, .22], [.30, .36], [.415, .33], [.40, .20], [.33, .07], [.20, 0], [.06, -.01]], HIND = [[.04, -.01], [.20, -.03], [.32, -.06], [.33, -.17], [.25, -.28], [.17, -.36], [.13, -.27], [.06, -.16]];
const within = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c; return c; };

export class Cave {
  /** Cuts the ground open behind the waterfall: must run before the terrain collision is built. */
  static openGround(geo) {
    const p = geo.attributes.position, ix = geo.index, keep = []; for (let i = 0; i < ix.count; i += 3) { const a = ix.getX(i), b = ix.getX(i + 1), c = ix.getX(i + 2), x = (p.getX(a) + p.getX(b) + p.getX(c)) / 3, y = (p.getY(a) + p.getY(b) + p.getY(c)) / 3, z = (p.getZ(a) + p.getZ(b) + p.getZ(c)) / 3; if (!(x > .1 && x < 3.9 && z > -57.05 && z < -54.95 && y < 5.4)) keep.push(a, b, c); }
    geo.setIndex(keep);
  }

  constructor({ W, scene, gltf, trees, rocks, runes, tier, kinds }) {
    this.W = W; this.scene = scene; this.kinds = kinds; this.open = false; this.woken = false; this.k = 0; this.cine = null; this.on = {}; this.wake = -1; this.parts = [];
    const u = this.u = { uTime: U.uTime, uPlayer: U.uPlayer, uWarm: { value: 0 }, uCool: { value: 1 }, uGrow: { value: 0 }, uDay: { value: 0 }, uTree: { value: TREE.clone().setY(-.4) } };
    const find = (g, n) => { let m = null; g.scene.traverse(o => { if (o.isMesh && o.material.name === n) m ??= o.material; }); return m; }, get = n => gltf.scene.getObjectByName(n);
    const stone = find(rocks, 'rock_stone'), bark = find(trees, 'bark_giant');
    const add = (geo, mat, o = {}) => { const m = new THREE.Mesh(geo, mat); m.castShadow = m.receiveShadow = false; scene.add(m); this.parts.push(m); return Object.assign(m, o); };

    // ---- rock and tree: light is baked per vertex in Blender, once for the crystals, once for the woken tree
    const lit = (src, tree) => new THREE.ShaderMaterial({ vertexColors: true, uniforms: { ...u, map: { value: src.map }, nmap: { value: src.normalMap } }, defines: { TREE: tree ? 1 : 0, BUMP: LITE.on || !src.normalMap ? 0 : 1 },
      vertexShader: `attribute vec3 _cool, _warm; varying vec3 vC, vH, vP, vN; varying vec2 vT; void main(){ vC = color.rgb; float dummy = 0.; vH = _warm; vP = position; vN = normal; vT = uv; vCool = _cool; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`.replace('varying vec2 vT;', 'varying vec2 vT; varying vec3 vCool;').replace(' float dummy = 0.;', ''),
      fragmentShader: `${NOISE} uniform sampler2D map, nmap; uniform vec3 uTree; varying vec3 vC, vH, vP, vN, vCool; varying vec2 vT;
        void main(){ vec3 N = normalize(vN), M = N;
          #if BUMP
          { vec3 q0 = dFdx(vP), q1 = dFdy(vP); vec2 a = dFdx(vT), b = dFdy(vT); vec3 T = cross(q1,N)*a.x + cross(N,q0)*b.x, B = cross(q1,N)*a.y + cross(N,q0)*b.y; float s = inversesqrt(max(max(dot(T,T),dot(B,B)),1e-12)); vec3 n = texture2D(nmap,vT).xyz*2.-1.; M = normalize(T*s*n.x*1.3 + B*s*n.y*1.3 + N*n.z); }
          #endif
          vec3 al = texture2D(map,vT).rgb*vC*${tree ? 'vec3(1.25,1.12,1.)' : 'vec3(1.15)'}, d = M-N, L = normalize(uTree-vP);
          vec3 li = vCool*uCool*max(.25, 1.+1.1*dot(d, vec3(.35,.8,.3))) + vH*uWarm*max(.2, 1.+1.2*dot(d,L));
          vec3 pv = uPlayer-vP; float pd = dot(pv,pv); li += mix(vec3(.16,.30,.34), vec3(.55,.38,.18), uWarm)*max(dot(M,normalize(pv))*.6+.4,0.)/(.7+pd)*.9;
          li += vec3(.42,.62,.56)*uDay*smoothstep(-66.,-56.5,vP.z)*(.35+.65*max(N.z,0.));
          // light moving on the vault above the pond
          float ca = pow(1.-abs(vnoise(vP.xz*.9+uTime*vec2(.10,.07)+vP.y*.5)-vnoise(vP.xz*1.2-uTime*vec2(.08,.11)+7.)),9.); li += mix(vec3(.05,.20,.24), vec3(.30,.22,.10), uWarm)*ca*smoothstep(11.,3.,length(vP.xz-vec2(-1.,-73.6)))*(.3+.7*step(-4.6,vP.y));
          vec3 c = al*li*1.5;
          #if TREE
          float h = (vP.y+4.8)/7.4 - .06*vnoise(vP.xz*3.), an = atan(vP.x+1., vP.z+80.2); float vein = smoothstep(.055,.0,abs(vnoise(vec2(an*3.2+vP.y*.8, vP.y*1.6)+vnoise(vP.xy*2.)*.8)-.5));
          float on = smoothstep(0.,-.10,h-uGrow*1.15), edge = exp(-abs(h-uGrow*1.15)*18.)*step(.001,uGrow)*step(uGrow,.999);
          c += vec3(1.,.58,.18)*(vein*on*(.55+.45*sin(vP.y*4.-uTime*2.2)) + edge*2.4); c += vec3(.03,.16,.17)*vein*(1.-on);
          #endif
          gl_FragColor = vec4(min(c,vec3(20.)),1.); }` });
    this.rock = add(get('cave_rock').geometry, lit(stone, false)); this.tree = add(get('cave_tree').geometry, lit(bark, true));
    const glow = body => new THREE.ShaderMaterial({ vertexColors: true, uniforms: u, vertexShader: 'varying vec3 vC, vP, vN; void main(){ vC = color.rgb; vP = position; vN = normal; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }', fragmentShader: `${NOISE} varying vec3 vC, vP, vN; void main(){ vec3 N = normalize(vN), D = normalize(cameraPosition-vP); float f = pow(1.-abs(dot(N,D)),2.); ${body} }` });
    add(get('cave_crystals').geometry, glow('float pu = .8+.2*sin(uTime*.9+vP.x*1.7+vP.z*1.3), ed = pow(max(dot(reflect(-D,N),normalize(vec3(.3,.9,.4))),0.),12.); vec3 c = vC*(.30+.95*pu*(.45+.55*uCool)) + vC*vC*f*1.5 + vec3(.8,.95,1.)*ed*.5; gl_FragColor = vec4(c,1.);'));
    add(get('cave_shrooms').geometry, glow('float near = smoothstep(3.2,.4,distance(uPlayer,vP)); vec3 c = vC*(.42+.16*sin(uTime*1.3+vP.x*3.)+near*1.2) + vC*f*.35; gl_FragColor = vec4(c,1.);'));

    // ---- pond
    const pg = new THREE.CircleGeometry(6.6, 48).rotateX(-Math.PI / 2); pg.translate(POND.x, POND.y, POND.z);
    add(pg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: u, vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: `${NOISE} varying vec3 vP; void main(){ vec3 D = normalize(vP-cameraPosition); vec2 p = vP.xz; vec2 g = vec2(vnoise(p*1.8+uTime*.25)-vnoise(p*1.8+uTime*.25+.4), vnoise(p*1.8-uTime*.2+9.)-vnoise(p*1.8-uTime*.2+9.4))*.22;
        vec2 dp = p-uPlayer.xz; float r = length(dp), nr = smoothstep(2.4,.2,uPlayer.y-vP.y)*exp(-r*.9)*sin(r*9.-uTime*7.); g += dp/max(r,.05)*nr*.18;
        vec3 N = normalize(vec3(g.x,1.,g.y)), R = reflect(D,N); vec3 T = normalize(vec3(-1.,.2,-80.2)-vP); float w = pow(max(dot(R,T),0.),10.), w2 = pow(max(dot(R,T),0.),70.);
        float fr = .06+.94*pow(1.-max(dot(-D,N),0.),4.); vec3 sky = mix(vec3(.02,.09,.11), vec3(.05,.24,.27), vnoise(R.xz/(R.y+.3)*2.))*(.4+.6*uCool) + vec3(1.,.62,.26)*(w*.9+w2*1.6)*uWarm;
        gl_FragColor = vec4(mix(vec3(.006,.035,.045)+vec3(.05,.03,.01)*uWarm, sky, fr), mix(.72,.96,fr)*smoothstep(6.6,6.,length(p-vec2(-1.,-73.6)))); }` }));

    // ---- leaves of light, asleep as faint buds
    const tier01 = LEAVES[tier], tp = this.tree.geometry.attributes.position, tn = this.tree.geometry.attributes.normal, lp = new Float32Array(tier01 * 4), ln = new Float32Array(tier01 * 3); let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0, g = 0; i < tier01 && g < tier01 * 60; g++) { const k = Math.floor(rnd() * tp.count), x = tp.getX(k), y = tp.getY(k), z = tp.getZ(k), d = Math.hypot(x - TREE.x, z - TREE.z); if (y < -.7 || d < 1.3 + rnd() * 1.6) continue; const q = .05 + rnd() * .22; lp.set([x + tn.getX(k) * q, y + tn.getY(k) * q + rnd() * .1, z + tn.getZ(k) * q, rnd()], i * 4); ln.set([rnd(), rnd(), rnd()], i * 3); i++; }
    const quad = new THREE.PlaneGeometry(2, 2), inst = (n, attrs, base = quad) => { const g = new THREE.InstancedBufferGeometry(); g.index = base.index; for (const k in base.attributes) g.setAttribute(k, base.attributes[k]); for (const k in attrs) g.setAttribute(k, new THREE.InstancedBufferAttribute(attrs[k], attrs[k].length / n)); g.instanceCount = n; return g; };
    add(inst(tier01, { at: lp, r: ln }), new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: u, vertexShader: `${NOISE} attribute vec4 at; attribute vec3 r; varying vec2 q; varying vec3 vC; void main(){ q = position.xy; float d = length(at.xz-vec2(-1.,-80.2)); float o = smoothstep(0.,.16, uGrow - .45 - d*.075 - r.x*.08); float S = mix(.022,.105+.07*r.y,o)*(1.+.25*sin(o*3.14159));
        float a = r.x*6.283, b = r.z*2.2+.35+.18*sin(uTime*(1.+r.y)+at.w*30.); vec3 X = vec3(cos(a),0.,sin(a)), Y = vec3(-sin(a)*cos(b),sin(b),cos(a)*cos(b)); vec3 p = at.xyz + (X*position.x*.62 + Y*(position.y+1.))*S; p.y += abs(position.x)*S*.25;
        vC = mix(vec3(.05,.20,.19), mix(vec3(.95,.34,.05), mix(vec3(.95,.55,.10), vec3(.95,.20,.22), step(.62,r.z)), r.y)*(.46+.25*sin(uTime*1.4+at.w*40.)), o); gl_Position = projectionMatrix*viewMatrix*vec4(p,1.); }`,
      fragmentShader: 'varying vec2 q; varying vec3 vC; void main(){ if (abs(q.x) > (1.-q.y*q.y)*.85) discard; gl_FragColor = vec4(vC*(.75+.45*(1.-abs(q.x)*2.)*step(abs(q.x),.5)),1.); }' })).frustumCulled = false;

    // ---- rising sparks and drifting spores
    const sn = tier === 'minimal' ? 120 : 420; add(inst(sn, { s: Float32Array.from({ length: sn * 4 }, rnd) }), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: u, vertexShader: `${NOISE} attribute vec4 s; varying vec2 q; varying vec4 vC; void main(){ q = position.xy; float t = fract(s.x+uTime*(.02+.03*s.w)), a = s.y*6.283+uTime*.12*(s.z-.3)+t*3., R = mix(1.2,9.,sqrt(s.z)); vec3 p = vec3(-1.+cos(a)*R, mix(-4.8,3.4,t), -76.2+sin(a)*R*.86); vec4 mv = viewMatrix*vec4(p,1.); float S = (.018+.03*s.w)*(1.+uWarm*.5); mv.xy += position.xy*S; float al = smoothstep(0.,.12,t)*smoothstep(1.,.8,t)*(.35+.65*pow(.5+.5*sin(uTime*(1.+s.w*2.)+s.x*60.),2.)); vC = vec4(mix(vec3(.25,.85,.9), vec3(1.,.66,.26), uWarm*step(.25,s.y)), al*smoothstep(.4,1.4,-mv.z)); gl_Position = projectionMatrix*mv; }`,
      fragmentShader: 'varying vec2 q; varying vec4 vC; void main(){ float r = length(q); if(r>1.) discard; gl_FragColor = vec4(vC.rgb*vC.a*pow(1.-r,1.7)*1.8,1.); }' })).frustumCulled = false;
    // halo around the crown
    add(quad, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, depthTest: true, blending: THREE.AdditiveBlending, uniforms: u, vertexShader: 'varying vec2 q; void main(){ q = position.xy; vec4 mv = viewMatrix*vec4(-1.,.6,-79.4,1.); mv.xy += position.xy*vec2(6.5,4.6); gl_Position = projectionMatrix*mv; }', fragmentShader: `${NOISE} varying vec2 q; void main(){ float r = length(q); if(r>1.) discard; gl_FragColor = vec4(vec3(1.,.55,.20)*pow(1.-r,2.2)*uWarm*.34,1.); }` })).frustumCulled = false;

    // ---- the swarm
    this.rnd = rnd; this.count = SWARM[tier]; this.inst = inst; this.fx = W.water.fx;

    // ---- the stone that closes the passage: the very piece missing from the cliff, in the cliff's own material, moss included
    this.uDoor = { uR: { value: 0 }, uDrop: { value: 0 } }; const dg = get('cave_plug').geometry, sm = patch(W.lib.cliff_b[0].material.clone(), { moss: .14, key: 'caveplug', uniforms: this.uDoor, vertexPars: 'attribute float _seam; varying float vSeam;', vertex: 'vSeam = _seam;', pars: 'varying float vSeam; uniform float uR, uDrop;', color: 'if (uDrop > .001 && vWPos.y < .03) discard;',   // it sinks into the ledge, never in front of it
      emissive: '{ vec3 rp = vWPos+vec3(0.,uDrop,0.); float cr = pow(1.-abs(vnoise(rp.xy*1.7+rp.z)*.65+vnoise(rp.xy*4.3+rp.z*2.)*.35-.5)*2., 26.); float up = smoothstep(-.6,1.4,uR*3.4-rp.y*.55); outgoingLight += up*(vec3(1.5,.80,.28)*pow(vSeam,2.2)*1.25 + vec3(1.2,.58,.18)*cr*.9*smoothstep(1.,.25,length(rp.xy-vec2(2.,1.6))*.55))*uR*(.85+.15*sin(uTime*5.+rp.y*3.)); }' }), base = sm.onBeforeCompile;
    sm.onBeforeCompile = (sh, r) => { base(sh, r); sh.fragmentShader = sh.fragmentShader.replace('vec3 wn = normalize(vWN); vec3 bw', 'vec3 vR = vWPos+vec3(0.,uDrop,0.); vec3 wn = normalize(vWN); vec3 bw').replace('vWPos*.62', 'vR*.62').replace('vnoise(vWPos.xz*1.3+vWPos.y*.9)*.6 + vnoise(vWPos.zy*4.1+vWPos.x*2.)', 'vnoise(vR.xz*1.3+vR.y*.9)*.6 + vnoise(vR.zy*4.1+vR.x*2.)'); };   // moss travels with the stone
    this.door = add(dg, sm); this.door.receiveShadow = true; this.door.position.copy(SILL); this.door.updateMatrixWorld(); this.doorShape = Collision.shape([dg]); this.doorItem = W.col.add(this.doorShape, this.door.matrixWorld, kinds.cliff);
    // the stone that rises at the brink and splits the fall
    { const rg = W.lib.rock_small_a[0].geometry; rg.computeBoundingBox(); const s = rg.boundingBox.getSize(V()); this.wedge = add(rg, W.lib.rock_small_a[0].material); this.wedge.receiveShadow = true; this.wedge.scale.set(1.05 / s.x, 1.25 / s.y, 1.0 / s.z); this.wedge.rotation.y = .5; this.wedgeShape = Collision.shape([rg]); }
    // light pouring out of the passage: slices of a beam, cut by the top of the sinking stone
    this.uBeam = { uTime: U.uTime, uOn: { value: 0 }, uTop: { value: 3 } }; const bn = tier === 'minimal' ? 6 : 14, bg = this.inst(bn, { k: Float32Array.from({ length: bn }, (_, i) => (i + .5) / bn) }, new THREE.PlaneGeometry(2, 2));
    this.beam = add(bg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: this.uBeam, defines: { N: bn + '.' }, vertexShader: 'attribute float k; varying vec3 vP; varying float vK; void main(){ vK = k; vP = vec3(2.+position.x*3.4, 1.7+position.y*3.2, -54.9+k*4.2); vec4 mv = viewMatrix*vec4(vP,1.); gl_Position = projectionMatrix*mv; }',
      fragmentShader: `${NOISE} uniform float uOn, uTop; varying vec3 vP; varying float vK; void main(){ vec3 src = vec3(2.2,1.9,-60.); float s = (-55.2-src.z)/(vP.z-src.z); vec2 p = mix(src.xy, vP.xy, s)-vec2(2.,.57); float A = p.y > 1.35 ? length(p-vec2(0.,1.35))-1.1 : abs(p.x)-1.1; float m = smoothstep(-.3,.7,p.y)*smoothstep(.10,-.22,A)*smoothstep(uTop-.05,uTop+.22,p.y+.57);
        float an = atan(p.x,p.y+.9), ry = .35+.65*vnoise(vec2(an*7., uTime*.25))*vnoise(vec2(an*17.+3., uTime*.4+2.))*2.2; float cam = smoothstep(.5,2.5,distance(cameraPosition,vP)); vec3 c = mix(vec3(1.,.62,.26), vec3(.30,.90,.82), smoothstep(.2,.9,vK)*.6); gl_FragColor = vec4(c*m*ry*pow(1.-vK,2.)*uOn*cam*.6/N, 1.); }` })); this.beam.frustumCulled = false; this.beam.renderOrder = 4;
    W.col.add(Collision.shape([this.rock.geometry]), new THREE.Matrix4(), kinds.cave); this.treeItem = W.col.add(Collision.shape([this.tree.geometry]), new THREE.Matrix4(), kinds.tree);

    // ---- stele: a second skin that only draws the light in its grooves
    const so = W.layout.objects.stele_a[0], sM = new THREE.Matrix4().compose(V(so[0], so[1], so[2]), new THREE.Quaternion().setFromEuler(new THREE.Euler(so[5], so[3], so[6], 'YXZ')), V(so[4], so[4], so[4])); this.steleM = sM;
    this.uStele = { ...u, uR: { value: 0 }, uFade: { value: 0 }, uRunes: { value: runes } };
    this.runes = add(W.lib.stele_a[0].geometry, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -6, uniforms: this.uStele, vertexShader: 'varying vec3 vO, vN; void main(){ vO = position; vN = normal; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: `${NOISE} uniform float uR, uFade; uniform sampler2D uRunes; varying vec3 vO, vN; void main(){ if (vO.z < .0) discard; float m = texture2D(uRunes, vec2(clamp((vO.x+1.25)/2.5,.0,.995)*.5, vO.y/5.25)).r; float d = distance(vO.xy, vec2(-.02,4.12)), f = d-uR*5.2, on = smoothstep(.5,0.,f), ed = exp(-abs(f)*4.5)*step(.001,uR)*step(uR,.999); float fl = .72+.28*sin(uTime*2.6-d*5.)+.25*vnoise(vO.xy*7.+uTime);
        vec3 c = mix(vec3(.08,1.05,1.), vec3(1.35,.68,.20), smoothstep(1.3,.1,d+.5*sin(uTime*.8))); gl_FragColor = vec4((c*m*on*fl*1.5 + c*ed*(.10+.9*m))*uFade, 1.); }` })); this.runes.applyMatrix4(sM); this.runes.updateMatrixWorld(); this.runes.visible = false;

    // ---- the comet that carries the light to the waterfall
    const top = V(0, 4.3, .5).applyMatrix4(sM), path = this.path = new THREE.CatmullRomCurve3([top, V(17, 8.2, -4), V(12.5, 9.6, -18), V(6, 8.4, -36), V(2.6, 5.4, -47), V(2, 2.2, -52)]);
    this.uComet = { uTime: U.uTime, uHead: { value: -1 } }; const cg = new THREE.TubeGeometry(path, 160, .05, 6);
    this.comet = add(cg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: this.uComet, vertexShader: 'uniform float uHead; varying float vK; void main(){ vK = uHead-uv.x; float w = exp(-max(vK,0.)*7.); gl_Position = projectionMatrix*modelViewMatrix*vec4(position+normal*(w*.09-.04),1.); }', fragmentShader: 'uniform float uTime; varying float vK; void main(){ if (vK<0.) discard; float a = exp(-vK*6.5); gl_FragColor = vec4(mix(vec3(.10,.75,.8), vec3(1.6,1.15,.55), exp(-vK*22.))*a*1.6,1.); }' })); this.comet.visible = false;
    this.fall = W.water.fx.uPart; this.lower(0); this.split(0); this.vis(false); this.bakeSwarm = null;
  }

  /** Renders every species once from above into a small atlas, then lets a thousand cheap wings wear it. */
  makeSwarm(renderer, species) {
    const S = 256, rt = this.atlas = new THREE.WebGLRenderTarget(S * 4, S * 2, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, anisotropy: 4 }), list = Object.values(species).filter(Boolean).slice(0, 8), names = Object.keys(species).filter(k => species[k]), sc = new THREE.Scene(), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 20); cam.position.y = 8; cam.up.set(0, 0, -1); cam.lookAt(0, 0, 0);
    const cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), au = renderer.autoClear; renderer.setClearColor(0, 0); renderer.setRenderTarget(rt); renderer.clear(); renderer.autoClear = false; const mats = [];
    list.forEach((g, i) => { const m = (g.scene.getObjectByName('butterfly') ?? g.scene).clone(true); m.position.set(0, 0, 0); m.traverse(o => { if (o.isMesh) { if (/leg|antenna/.test(o.name)) o.visible = false; const t = new THREE.MeshBasicMaterial({ map: o.material.map, color: o.material.color, vertexColors: o.material.vertexColors, side: THREE.DoubleSide }); mats.push(t); o.material = t; } });
      const box = new THREE.Box3().setFromObject(m), c = box.getCenter(V()), r = Math.max(box.max.x - box.min.x, box.max.z - box.min.z) / 2 * 1.02; m.position.set(-c.x / r, 0, -c.z / r); m.scale.multiplyScalar(1 / r); sc.add(m); rt.viewport.set((i % 4) * S, Math.floor(i / 4) * S, S, S); renderer.setRenderTarget(rt); renderer.render(sc, cam); sc.remove(m); });
    rt.viewport.set(0, 0, S * 4, S * 2); renderer.setRenderTarget(null); renderer.setClearColor(cc, ca); renderer.autoClear = au; mats.forEach(m => m.dispose());

    const n = this.count, { rnd } = this, s = Float32Array.from({ length: n * 4 }, rnd), at = new Float32Array(n * 4), pn = new Float32Array(n * 3), gw = new Float32Array(n * 2), kd = new Float32Array(n), o = V(), d = V();
    const cast = far => { const it = this.W.col.items; this.W.col.items = far; const h = this.W.col.raycast(o, d, 14); this.W.col.items = it; return h; }, tree = [this.treeItem], all = this.W.col.items.filter(i => i.kind === this.kinds.cave || i === this.treeItem);
    for (let i = 0; i < n; i++) { let h = null; const onTree = i % 10 < 7; for (let k = 0; k < 12 && !h; k++) { const a = rnd() * 6.283; if (onTree) { const y = lerp(-3.8, 2.6, Math.sqrt(rnd())); o.set(TREE.x + Math.cos(a) * 5, y, TREE.z + Math.sin(a) * 5); d.set(TREE.x + (rnd() - .5) * (y > -1 ? 5 : .8), y + (rnd() - .5), TREE.z + (rnd() - .5) * (y > -1 ? 5 : .8)).sub(o).normalize(); h = cast(tree); } else { o.copy(CENTRE).setY(-1.5); d.set(Math.cos(a), (rnd() - .55) * 1.1, Math.sin(a)).normalize(); h = cast(all); if (h && h.point.z > -67) h = null; } }
      const p = h?.point ?? V(-1, 1, -78), m = h?.normal ?? V(0, 1, 0); at.set([p.x + m.x * .03, p.y + m.y * .03, p.z + m.z * .03, rnd() * 6.283], i * 4); pn.set([m.x, m.y, m.z], i * 3);
      let x = 0, y = 0, look = 'admiral'; if (i % 24 === 0) { y = lerp(-.24, .16, rnd()); x = (rnd() - .5) * .03; } else if (i % 40 === 1) { const t = rnd(); x = (.02 + .17 * t) * (rnd() < .5 ? -1 : 1); y = .17 + .23 * Math.sqrt(t); } else { const P = rnd() < .58 ? FORE : HIND; if (rnd() < .46) { look = P === FORE ? 'apollo' : 'machaon'; const e = Math.floor(rnd() * P.length), q = P[(e + 1) % P.length], t = rnd(); x = lerp(P[e][0], q[0], t); y = lerp(P[e][1], q[1], t); } else { do { x = rnd() * .45; y = lerp(-.38, .38, rnd()); } while (!within(P, x, y)); look = P === HIND ? 'morpho' : Math.hypot(x - .33, y - .25) < .055 ? 'peacock' : 'monarch'; } if (i % 2) x = -x; } if (Math.abs(x) > .03) y += y > -.005 ? .03 : -.03; const id = names.indexOf(rnd() < .9 ? look : names[Math.floor(rnd() * names.length)]); kd[i] = id < 0 ? Math.floor(rnd() * list.length) : id; gw.set([x / .415, y / .415], i * 2); }
    const base = new THREE.PlaneGeometry(2, 2, 4, 2).rotateX(-Math.PI / 2); this.uSwarm = { ...this.u, uAtlas: { value: rt.texture }, uWake: { value: -1 }, uGiant: { value: 0 }, uGC: { value: GIANT }, uRange: { value: 0 } };
    const m = new THREE.Mesh(this.inst(n, { s, at, pn, gw, kd }, base), new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: this.uSwarm, vertexShader: `${NOISE} attribute vec4 s, at; attribute vec3 pn; attribute vec2 gw; attribute float kd; uniform float uWake, uGiant; uniform vec3 uGC; varying vec2 vU; varying vec3 vL; varying float vD;
        float flight(float w){ float k = smoothstep(s.y*2.6, s.y*2.6+2.2, w); return s.z < .28 ? k*(1.-smoothstep(17.+s.x*6., 21.+s.x*6., w)) : k; }
        vec3 way(float t){ float inner = step(s.x,.38), dir = s.w<.82 ? 1. : -1., a = s.y*6.283 + dir*t*mix(.22,.55,s.z)*(1.+.5*inner) + .3*sin(t*.4+s.w*20.);
          vec2 R = mix(vec2(4.6+3.2*s.z, 4.2+2.6*s.z), vec2(1.7+1.9*s.z), inner), c = mix(vec2(-1.,-75.6), vec2(-1.,-79.9), inner); float y = mix(-3.3,2.2,fract(s.x*7.3+s.w*3.1+t*.012)) + .35*sin(t*1.1+s.y*30.);
          return vec3(c.x+cos(a)*R.x+.3*sin(t*2.1+s.z*40.), y+.12*sin(t*3.3+s.w*50.), c.y+sin(a)*R.y+.3*cos(t*1.8+s.x*40.)); }
        vec3 giant(float t, out vec3 up){ float f = .42+.40*sin(t*2.3); float x = gw.x*4.3; up = normalize(vec3(-sign(x)*sin(f),.0,cos(f))); return uGC + vec3(x*cos(f), gw.y*3.5+.18*sin(t*2.3+1.), abs(x)*sin(f)) + .05*vec3(sin(t*3.+s.x*40.),cos(t*2.7+s.y*40.),0.); }
        vec3 place(float t, float w, float g){ vec3 u; vec3 p = mix(at.xyz, way(t), flight(w)); return mix(p, giant(t,u), g); }
        void main(){ float k = flight(uWake), g = smoothstep(s.x*.45, s.x*.45+.55, uGiant); vec3 gu; giant(uTime,gu); vec3 p = place(uTime,uWake,g), q = place(uTime+.06,uWake+.06*step(0.,uWake),g), v = q-p; float sp = length(v)/.06;
          vec3 rest = normalize(cross(pn, vec3(cos(at.w),sin(at.w)*.6,sin(at.w)))+1e-4), F = mix(rest, v/max(length(v),1e-4), smoothstep(.02,.35,k)); F = normalize(mix(F, vec3(0.,1.,.12), g)); vec3 Up = normalize(mix(mix(pn, vec3(0.,1.,0.), smoothstep(.02,.35,k)), gu, g)); vec3 X = normalize(cross(Up,F)+1e-5), Y = cross(F,X);
          float fly = clamp(k*(1.-g),0.,1.), ph = uTime*mix(15.,22.,s.w)+s.x*60., rs = uWake<0. ? 1.30+.05*sin(uTime*1.3+s.y*20.) : .75+.5*sin(uTime*(.7+s.w)+s.y*30.); float an = mix(mix(rs, .28+.85*sin(ph), fly), .22+.16*sin(ph*.35), g);
          float S = mix(.15,.27,s.w*s.w)*mix(1.,.80,g), ax = abs(position.x); vec3 l = vec3(sign(position.x)*ax*cos(an), ax*sin(an)+ax*ax*.12*fly*cos(ph), -position.z)*S; vec3 w = p + X*l.x + Y*l.y + F*l.z;
          vU = (vec2(uv.x,uv.y)+vec2(mod(kd,4.),floor(kd/4.)))/vec2(4.,2.); vec3 n = normalize(Y*cos(an)-X*sign(position.x)*sin(an)); vec3 T = normalize(vec3(-1.,.4,-79.6)-p); float dl = 1./(1.+.03*dot(p-vec3(-1.,.4,-79.6),p-vec3(-1.,.4,-79.6)));
          vL = vec3(.16,.36,.40)*mix(.45,1.,uCool)*(1.-.35*uWarm) + vec3(1.35,.90,.46)*uWarm*(.35+.65*abs(dot(n,T)))*dl*1.5 ; vL = mix(vL, vec3(1.0,.92,.80)*(.62+.22*sin(uTime*2.3)), g); vec4 mv = viewMatrix*vec4(w,1.); vD = -mv.z; gl_Position = projectionMatrix*mv; if (distance(p,cameraPosition) < .7) gl_Position = vec4(2.,2.,2.,1.); }`,
      fragmentShader: 'uniform sampler2D uAtlas; varying vec2 vU; varying vec3 vL; varying float vD; void main(){ vec4 t = texture2D(uAtlas,vU); if (t.a < .45) discard; vec3 c = t.rgb/max(t.a,.01); gl_FragColor = vec4(c*vL*1.25 + c*c*.12, 1.); }' })); m.frustumCulled = false; this.scene.add(m); this.parts.push(m); this.swarm = m; m.visible = this.shown;
  }

  vis(v) { this.shown = v; for (const m of this.parts) if (m !== this.runes && m !== this.comet && m !== this.door && m !== this.wedge) m.visible = v; this.door.visible = this.door.position.y > SILL.y - SINK + .02; }
  /** Lowers the stone, s = 0 closed, 1 gone. */
  lower(s, jx = 0, jy = 0) { this.door.position.set(SILL.x + jx, SILL.y - SINK * s + jy, SILL.z); this.uDoor.uDrop.value = SINK * s; this.uBeam.uTop.value = 3.05 - SINK * s; this.door.visible = s < .995; }
  split(k) { this.fall.value = smoothstep(k, .35, 1); this.wedge.visible = k > 0; this.wedge.position.set(2, 5.35 + .75 * smoothstep(k, 0, .7), -54.25); }
  /** Below the plateau, behind the waterfall. */
  inside(p) { return p.z < -55.9 && p.z > -89 && p.x > -16 && p.x < 14 && p.y < 4.7; }
  pond(p) { return Math.hypot(p.x - POND.x, p.z - POND.z) < 5.6 ? POND.y : -99; }
  /** Way through the tunnel, for the scent trail. */
  wayOut(from) { let i = 0, b = 1e9; TUNNEL.forEach((t, k) => { const d = t.distanceTo(from); if (d < b) { b = d; i = k; } }); return TUNNEL.slice(0, i + 1).reverse().map(t => t.clone()); }

  reset() {
    this.cine = null; this.open = this.woken = false; this.wake = -1; this.opening = 0; this.split(0); if (this.wedgeItem) { this.W.col.remove([this.wedgeItem]); this.wedgeItem = null; } this.uDoor.uR.value = this.uStele.uR.value = this.uStele.uFade.value = 0; this.uComet.uHead.value = -1; this.comet.visible = this.runes.visible = false; this.u.uWarm.value = this.u.uGrow.value = this.u.uDay.value = 0; if (this.uSwarm) { this.uSwarm.uWake.value = -1; this.uSwarm.uGiant.value = 0; }
    this.lower(0); this.fx.uGlow.value = this.uBeam.uOn.value = 0; this.fx.uDust.value = -1; this.door.updateMatrixWorld(); if (!this.doorItem) this.doorItem = this.W.col.add(this.doorShape, this.door.matrixWorld, this.kinds.cliff); this.vis(false);
  }
  /** The butterfly has landed on the stele. */
  trigger() { if (this.open || this.cine) return false; this.cine = { id: 'open', t: 0, T: 15.6, at: 0 }; this.runes.visible = true; this.on.start?.('open'); this.on.sound?.('runes'); return true; }
  skip() { if (this.cine) this.cine.t = Math.max(this.cine.t, this.cine.T - .35); }
  finishOpen() { this.open = true; if (this.doorItem) { this.W.col.remove([this.doorItem]); this.doorItem = null; } this.split(1); this.wedge.updateMatrixWorld(); this.wedgeItem ??= this.W.col.add(this.wedgeShape, this.wedge.matrixWorld, this.kinds.cliff); this.uDoor.uR.value = 1; this.uStele.uR.value = 1; this.lower(1); this.fx.uDust.value = -1; this.comet.visible = false; this.u.uDay.value = 1; this.vis(true); }

  /** @returns opacity of the black dip between two shots */
  update(dt, fly, cam, playing) {
    const u = this.u, c = this.cine; let dip = 0; this.k = damp(this.k, this.inside(cam.position) ? 1 : 0, 3.5, dt); if (this.inside(cam.position) && this.k > .995) this.k = 1;
    if (c && playing) { c.t += dt; dip = c.id === 'open' ? this.playOpen(c, dt, fly, cam) : this.playWake(c, dt, fly, cam); if (c.t >= c.T) { this.cine = null; if (c.id === 'open') this.finishOpen(); else fly.snapCam = true; this.on.end?.(c.id); } }
    if (!this.open && !c && playing && fly.pos.z < -56 && this.inside(fly.pos) && fly.pos.y < this.W.sample(fly.pos.x, fly.pos.z) - .3) { fly.pos.set(2, 1.6, -52.2); fly.vel.set(0, 0, 0); fly.snapCam = true; }   // never behind the scenery while the way is shut
    if (this.open && !c) { this.uBeam.uOn.value = damp(this.uBeam.uOn.value, .38 * smoothstep(cam.position.z, -55, -52), 1.5, dt); this.fx.uGlow.value = damp(this.fx.uGlow.value, .22, 1.5, dt); }
    if (this.open && !c) this.uStele.uFade.value = damp(this.uStele.uFade.value, .45, 1, dt); this.runes.visible = this.uStele.uFade.value > .01 && cam.position.distanceTo(this.runes.position) < 60;
    if (this.open && !this.woken && !c && playing && fly.mode === 'fly' && this.inside(fly.pos) && fly.pos.z < -66.2) { this.woken = true; this.cine = { id: 'wake', t: 0, T: 15.5, p0: fly.pos.clone(), y0: fly.bodyYaw }; this.on.start?.('wake'); this.on.sound?.('sanctuary'); }
    if (this.wake >= 0) { this.wake += dt; const w = this.wake; this.uSwarm.uWake.value = w; u.uGrow.value = clamp(w / 4.2, 0, 1); this.uSwarm.uGiant.value = smoothstep(w, 5.6, 8.4) * (1 - smoothstep(w, 12.6, 14)); u.uWarm.value = damp(u.uWarm.value, smoothstep(w, .6, 5) * (1 - .68 * this.uSwarm.uGiant.value), 3, dt); u.uCool.value = 1 - .45 * u.uWarm.value; }
    if (this.shown || this.open) { const near = this.open && (cam.position.z < -20 && cam.position.y < 14 || this.k > .01); if (near !== this.shown && !c) this.vis(near); }
    return dip;
  }
  shot(cam, a, b, k, look, fov) { cam.position.lerpVectors(a, b, k); cam.lookAt(look); if (cam.fov !== fov) { cam.fov = fov; cam.updateProjectionMatrix(); } }
  playOpen(c, dt, fly, cam) {
    const t = c.t, A = 3.3, B = 6.1, cut = x => Math.max(0, 1 - Math.abs(t - x) / .28); this.uStele.uFade.value = 1; this.uStele.uR.value = smoothstep(t, .35, 2.9); const S = v => v.clone().applyMatrix4(this.steleM); fly.butterfly.root.visible = true;
    const h = clamp((t - 2.7) / 3.7, 0, 1), head = h * h * (3 - 2 * h); this.uComet.uHead.value = h >= 1 ? 1 + (t - 6.4) * .8 : head; this.comet.visible = t > 2.7 && t < 8.4; if (h > 0 && h < 1) this.W.motes.burst(this.path.getPointAt(head), 3, .5, 1.1, Math.random() < .5 ? [1, .75, .35] : [.3, .95, 1]);
    if (t > 2.6 && !c.burst) { c.burst = true; this.W.motes.burst(S(V(0, 4.1, .6)), 90, 2.4, 1.6, [.4, 1, 1]); }
    if (t < A) this.shot(cam, S(V(-1.5, 3.1, 5.6)), S(V(1.1, 3.5, 4.5)), smoothstep(t, 0, A + .5), S(V(0, 3.25, 0)), 50);
    else if (t < B) { const p = this.path.getPointAt(Math.min(1, head * .85 + .15)), b = smoothstep(t, A, B); this.shot(cam, V(15.5, 9.8, 1), V(6.5, 7.6, -28), b, p, 60); }
    else { const a = smoothstep(t, 7.6, 9.8), b = smoothstep(t, 9.2, c.T), q = V(4.4, 3.6, -42.4).lerp(V(2.7, 1.9, -46.4), a).lerp(V(2.1, 1.65, -49.4), b), j = c.shake || 0; q.x += Math.sin(t * 47) * j; q.y += Math.sin(t * 61 + 1) * j; this.shot(cam, q, q, 0, V(2, 3.5 - 1.8 * a, -54.4), 50 - 4 * b); }
    // the light reaches the water, seeps round the stone, the flow is drawn aside, the stone jolts loose and grinds down
    this.fx.uGlow.value = smoothstep(t, 6.1, 7.2) * (1.15 - .75 * smoothstep(t, 13, c.T)); this.uDoor.uR.value = smoothstep(t, 6.3, 8.8); this.split(clamp((t - 6.8) / 2.5, 0, 1)); if (t > 6 && !this.shown) this.vis(true);
    const e = clamp((t - 10.1) / 3.9, 0, 1), s = t < 9.5 ? 0 : .035 * smoothstep(t, 9.5, 9.58) + .965 * Math.pow(e, 1.35) * (1 - .06 * Math.sin(e * 21) * (1 - e)), going = t > 9.5 && e < 1, rub = going ? (t < 9.8 ? 1 : t < 10.1 ? .15 : .55 + .25 * Math.sin(t * 13)) : 0; c.shake = damp(c.shake || 0, rub * .012, 14, dt);
    if (t > 9.5) { if (!c.rum) { c.rum = true; this.on.sound?.('rumble'); } this.fx.uDust.value = t - 9.5; } this.lower(s, Math.sin(t * 61) * .006 * rub, Math.sin(t * 83) * .004 * rub); this.u.uDay.value = smoothstep(s, .1, .9); this.uBeam.uOn.value = smoothstep(s, .03, .5);
    return Math.max(cut(A), cut(B), smoothstep(t, c.T - .35, c.T));
  }
  playWake(c, dt, fly, cam) {
    const t = c.t; if (this.wake < 0) this.wake = 0; const e = smoothstep(t, 0, 2.2); fly.vel.set(0, 0, 0); fly.pos.lerpVectors(c.p0, V(-1, -2.75, -69.4), e); fly.pos.y += Math.sin(t * 2.1) * .07 * e; fly.yaw = c.y0 + Math.atan2(Math.sin(Math.PI - c.y0), Math.cos(Math.PI - c.y0)) * e; fly.bodyYaw = fly.yaw; fly.pitch = .12 * e; fly.bank = 0; fly.quat.setFromEuler(new THREE.Euler(-.08, fly.yaw, 0, 'YXZ')); fly.sync(0); fly.butterfly.root.visible = true;
    c.from ??= cam.position.clone(); c.fov ??= cam.fov; const k = smoothstep(t, 0, 2.6), out = smoothstep(t, 2.6, c.T), p = c.from.clone().lerp(V(-.9 + .4 * out, -1.95 + .1 * out, -66.6 + .5 * out), k); c.look ??= c.from.clone().add(cam.getWorldDirection(V()).multiplyScalar(8)); const l = c.look.clone().lerp(V(-1, -.9, -76), k);
    cam.position.copy(p); cam.lookAt(l); cam.fov = lerp(c.fov, 64, k); cam.updateProjectionMatrix(); return 0;
  }
}
