// Hand-written pipeline: MSAA scene -> half-res sun shafts + AO -> fog composite -> bloom -> DoF, grade, tonemap.
import * as THREE from 'three';

const VS = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }`;
const RECON = /* glsl */`
uniform sampler2D tDepth; uniform mat4 uInvVP; uniform vec3 uCam; uniform vec2 uNF;
float linZ(float d){ float z = d*2.-1.; return 2.*uNF.x*uNF.y/(uNF.y+uNF.x-z*(uNF.y-uNF.x)); }
vec3 worldAt(vec2 uv, float d){ vec4 p = uInvVP*vec4(uv*2.-1., d*2.-1., 1.); return p.xyz/p.w; }
float ign(vec2 p){ return fract(52.9829189*fract(dot(p, vec2(.06711056,.00583715)))); }
`;
const HALF = { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false };

export class Post {
  constructor(renderer, scene, camera, sun, U) {
    this.overlay = new THREE.Scene();   // rain and snow: drawn after the fog so they stay crisp
    Object.assign(this, { renderer, scene, camera, sun });
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)); this.quad.frustumCulled = false;
    this.cam2 = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    this.steps = 24; this.life = Array.from({ length: 12 }, () => new THREE.Vector4(0, 0, 0, 0));
    const shared = this.shared = { tDepth: { value: null }, uInvVP: { value: new THREE.Matrix4() }, uCam: { value: new THREE.Vector3() }, uNF: { value: new THREE.Vector2() }, uSunDir: U.uSunDir, uTime: U.uTime };
    const mk = (fragmentShader, uniforms = {}, defines = {}) => new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader, uniforms: { ...shared, ...uniforms }, defines, depthTest: false, depthWrite: false });
    this.mMarch = mk(/* glsl */`varying vec2 vUv; ${RECON}
      uniform highp sampler2DShadow tShadow; uniform mat4 uShadowM; uniform vec3 uSunDir; uniform vec2 uRes; uniform float uTime, uProj;
      float sh(vec3 p){ vec4 c = uShadowM*vec4(p,1.); c.xyz/=c.w; if(any(lessThan(c.xy,vec2(0.)))||any(greaterThan(c.xy,vec2(1.)))||c.z>1.) return .35; return texture(tShadow, vec3(c.xy, c.z-.001)); }
      void main(){
        float d = texture2D(tDepth, vUv).r; vec3 P = worldAt(vUv, d), V = P-uCam; float L = length(V); V /= L;
        float z = linZ(d), n = ign(gl_FragCoord.xy), T = min(L, 75.), s = 0.;
        for(int i=0;i<STEPS;i++){ float t = (float(i)+n)/float(STEPS); t = t*t; float w = 2.*sqrt(t)/float(STEPS); vec3 p = uCam+V*t*T;
          s += sh(p)*w*(.55+.45*smoothstep(14.,0.,p.y))*exp(-t*T*.012); }
        s *= T/75.;
        // horizon-free AO from depth-derived normals
        float ao = 0.;
        #if AO
        if (L < 60.) {
          vec2 px = 1./uRes; vec3 N = normalize(cross(dFdx(P), dFdy(P))); if (dot(N,V)>0.) N=-N;
          float R = .75, sr = clamp(R*uProj/z, .004, .11), a = n*6.283;
          for(int i=0;i<10;i++){ float r = (float(i)+.5)/10.; a += 2.4; vec2 u = vUv+vec2(cos(a),sin(a)*uRes.x/uRes.y)*sr*sqrt(r);
            vec3 q = worldAt(u, texture2D(tDepth,u).r)-P; float l = length(q);
            ao += max(0., dot(q/l,N)-.12)*smoothstep(R*2., R*.3, l); }
          ao = min(ao*.2, 1.)*smoothstep(60.,35.,L);
        }
        #endif
        gl_FragColor = vec4(s, 1.-ao, z, 1.);
      }`, { tShadow: { value: null }, uShadowM: { value: null }, uRes: { value: new THREE.Vector2() }, uProj: { value: 1 } }, { STEPS: 24, AO: 1 });
    this.ao = 1; this.mNone = mk('void main(){ gl_FragColor = vec4(0.,1.,1.,1.); }');
    this.mBlur = mk(/* glsl */`varying vec2 vUv; uniform sampler2D tA; uniform vec2 uDir;
      void main(){ vec3 c = texture2D(tA,vUv).rgb; vec2 s = c.rg; float w = 1.;
        for(int i=-4;i<=4;i++){ if(i==0) continue; vec3 q = texture2D(tA, vUv+uDir*float(i)).rgb;
          float k = exp(-float(i*i)*.09)/(1.+abs(q.b-c.b)*4./(.15+c.b*.12)); s += q.rg*k; w += k; }
        gl_FragColor = vec4(s/w, c.b, 1.); }`, { tA: { value: null }, uDir: { value: new THREE.Vector2() } });
    this.mComp = mk(/* glsl */`varying vec2 vUv; ${RECON} uniform sampler2D tScene, tV; uniform vec2 uHalf; uniform vec3 uSunDir; uniform vec4 uLife[12]; uniform float uGlow, uAll, uCave, uFogK, uShaftK, uCloud, uFlash; uniform vec3 uPlayer, uFogCol;
      void main(){
        vec3 col = texture2D(tScene, vUv).rgb; float d = texture2D(tDepth, vUv).r; vec3 P = worldAt(vUv,d), V = P-uCam; float L = length(V); V/=L; float z = linZ(d);
        // depth-aware upsample
        vec2 acc = vec2(0.); float w = 1e-4;
        for(int i=0;i<4;i++){ vec2 o = vec2(float(i&1)-.5, float(i>>1)-.5)*uHalf; vec3 q = texture2D(tV, vUv+o).rgb; float k = 1./(.02+abs(q.b-z)/z); acc += q.rg*k; w += k; }
        acc /= w; bool sky = d >= .99999;
        float life = max(uAll, uCave); for(int i=0;i<12;i++) life = max(life, smoothstep(uLife[i].w, uLife[i].w*.72, length(P-uLife[i].xyz))*step(.1,uLife[i].w));
        life = max(life, smoothstep(.85,.45,length(P-uPlayer)));
        if(!sky){
          col *= mix(vec3(.16,.23,.24), vec3(1.), acc.g);
          float g = dot(col, vec3(.3,.6,.1)); col = mix(mix(vec3(g), col, .70)*vec3(.78,.93,1.03), col*vec3(1.08,1.03,.95), life);
        }
        float mu = max(dot(V,uSunDir),0.);
        vec3 fogC = mix(vec3(.070,.165,.165), vec3(.17,.29,.27), smoothstep(-.12,.5,V.y));
        fogC = mix(fogC, vec3(.95,.83,.52), pow(mu,9.)*(.30+.25*uGlow)) * (.80+.3*uGlow);
        fogC = mix(fogC, uFogCol*(.85+.5*smoothstep(-.1,.6,V.y)) + vec3(.35,.30,.20)*pow(mu,6.)*(1.-uCloud)*uShaftK, min(uCloud*1.05,1.)) + uFlash*vec3(.16,.19,.26);
        fogC = mix(fogC, vec3(.020,.060,.072), uCave);
        float hf = exp(-max(mix(uCam.y,P.y,.6),0.)*.045);
        float f = 1.-exp(-pow(L*.0150, 1.6)*(.45+.75*hf)*uFogK); if(sky) f = .0; f *= 1.-.45*uCave;
        col = mix(col, fogC, clamp(f,0.,.97));
        float phase = .12 + .50*pow(mu,3.) + .55*pow(mu,18.); acc.r = acc.r*mix(.55,1.25,smoothstep(.10,.55,acc.r));
        col += vec3(1.,.86,.58)*acc.r*phase*(1.05+.55*uGlow)*uShaftK;
        gl_FragColor = vec4(col, 1.);
      }`, { tScene: { value: null }, tV: { value: null }, uHalf: { value: new THREE.Vector2() }, uLife: { value: this.life }, uGlow: { value: 0 }, uAll: { value: 0 }, uCave: { value: 0 }, uPlayer: U.uPlayer, uFogK: { value: 1 }, uShaftK: { value: 1 }, uCloud: U.uCloud, uFlash: U.uFlash, uFogCol: U.uFogCol });
    this.mDown = mk(/* glsl */`varying vec2 vUv; uniform sampler2D tA; uniform vec2 uPx; uniform float uFirst;
      void main(){ vec3 c = texture2D(tA,vUv).rgb*4.; c += texture2D(tA,vUv+uPx).rgb+texture2D(tA,vUv-uPx).rgb+texture2D(tA,vUv+vec2(uPx.x,-uPx.y)).rgb+texture2D(tA,vUv+vec2(-uPx.x,uPx.y)).rgb; c/=8.;
        if(uFirst>.5){ c = min(c, vec3(8.)); float l = max(c.r,max(c.g,c.b)); c *= smoothstep(.55,1.6,l); } gl_FragColor = vec4(c,1.); }`, { tA: { value: null }, uPx: { value: new THREE.Vector2() }, uFirst: { value: 0 } });
    this.mUp = mk(/* glsl */`varying vec2 vUv; uniform sampler2D tA; uniform vec2 uPx;
      void main(){ vec3 c = vec3(0.); for(int x=-1;x<=1;x++) for(int y=-1;y<=1;y++) c += texture2D(tA, vUv+vec2(x,y)*uPx).rgb*(x==0?2.:1.)*(y==0?2.:1.); gl_FragColor = vec4(c/16.*.85,1.); }`, { tA: { value: null }, uPx: { value: new THREE.Vector2() } });
    this.mUp.blending = THREE.AdditiveBlending; this.mUp.transparent = true;
    this.mFinal = mk(/* glsl */`varying vec2 vUv; ${RECON} uniform sampler2D tA, tBloom; uniform vec2 uPx; uniform float uDof, uFocus, uTime, uGlow, uFade; 
      float coc(vec2 u){ float z = linZ(texture2D(tDepth,u).r); return clamp((abs(z-uFocus)-uFocus*.16)/z, 0., 1.)*uDof; }
      vec3 aces(vec3 x){ return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.); }
      void main(){
        vec3 c = texture2D(tA,vUv).rgb; 
        if(uDof>.01){ float k = coc(vUv), zc = linZ(texture2D(tDepth,vUv).r), w = 1.; float a = ign(gl_FragCoord.xy)*6.283;
          for(int i=0;i<28;i++){ float r = sqrt((float(i)+.5)/28.); a += 2.39996; vec2 u = vUv+vec2(cos(a),sin(a))*r*uPx*15.*uDof;
            float kk = coc(u); float zz = linZ(texture2D(tDepth,u).r); float m = zz<zc ? kk : min(kk,k); m = smoothstep(r-.25, r+.05, m); vec3 q = min(texture2D(tA,u).rgb,vec3(6.)); m *= 1.+dot(q,vec3(.4)); c += q*m; w += m; } c /= w; }
        c += texture2D(tBloom,vUv).rgb*(.16+.05*uGlow);
        vec2 q = vUv-.5; c *= 1.-dot(q,q)*.85;
        c = aces(c*1.12);
        c = pow(c, vec3(1./2.2));
        float l = dot(c, vec3(.3,.59,.11));
        c = mix(c, c*vec3(.90,1.0,1.03), (1.-smoothstep(0.,.45,l))*.6); c = mix(c, c*vec3(1.05,1.01,.93), smoothstep(.45,1.,l));
        c = mix(vec3(l), c, 1.1); c = mix(c, c*c*(3.-2.*c), .28);
        c += (ign(gl_FragCoord.xy+fract(uTime)*61.)-.5)*.018;
        gl_FragColor = vec4(c*(1.-uFade),1.);
      }`, { tA: { value: null }, tBloom: { value: null }, uPx: { value: new THREE.Vector2() }, uDof: { value: 0 }, uFocus: { value: 3 }, uGlow: { value: 0 }, uFade: { value: 0 } });
  }
  setSize(w, h, samples = 4) {
    [this.rtScene, this.rtA, this.rtB, this.rtC, ...(this.mips || [])].forEach(r => r?.dispose());
    this.rtScene = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, samples, depthTexture: new THREE.DepthTexture(w, h, THREE.UnsignedIntType) });
    const hw = Math.ceil(w / 2), hh = Math.ceil(h / 2);
    this.rtA = new THREE.WebGLRenderTarget(hw, hh, { ...HALF, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }); this.rtB = this.rtA.clone();
    this.rtC = new THREE.WebGLRenderTarget(w, h, HALF);
    this.mips = []; for (let i = 0, a = hw, b = hh; i < 6 && b > 4; i++, a >>= 1, b >>= 1) this.mips.push(new THREE.WebGLRenderTarget(a, b, HALF));
    this.w = w; this.h = h;
    this.mMarch.uniforms.uRes.value.set(hw, hh); this.mComp.uniforms.uHalf.value.set(1 / hw, 1 / hh); this.mFinal.uniforms.uPx.value.set(1 / h * h / w * (h / 900), 1 / h * (h / 900));
  }
  pass(mat, target, clear = true) { this.quad.material = mat; this.renderer.autoClear = clear; this.renderer.setRenderTarget(target); this.renderer.render(this.quad, this.cam2); }
  render() {
    const { renderer: r, camera: c } = this; r.autoClear = true;
    r.setRenderTarget(this.rtScene); r.render(this.scene, c);
    const S = this.shared; S.tDepth.value = this.rtScene.depthTexture; S.uCam.value.setFromMatrixPosition(c.matrixWorld); S.uNF.value.set(c.near, c.far);
    S.uInvVP.value.multiplyMatrices(c.matrixWorld, c.projectionMatrixInverse);
    const m = this.mMarch; m.uniforms.tShadow.value = this.sun.shadow.map.depthTexture; m.uniforms.uShadowM.value = this.sun.shadow.matrix; m.uniforms.uProj.value = c.projectionMatrix.elements[0] * .5;
    if (this.steps && (m.defines.STEPS !== this.steps || m.defines.AO !== (this.ao ? 1 : 0))) { m.defines.STEPS = this.steps; m.defines.AO = this.ao ? 1 : 0; m.needsUpdate = true; }
    if (!this.steps) this.pass(this.mNone, this.rtA); else {
    this.pass(m, this.rtA);
    const b = this.mBlur.uniforms; b.tA.value = this.rtA.texture; b.uDir.value.set(2 / this.w, 0); this.pass(this.mBlur, this.rtB);
    b.tA.value = this.rtB.texture; b.uDir.value.set(0, 2 / this.h); this.pass(this.mBlur, this.rtA); }
    this.mComp.uniforms.tScene.value = this.rtScene.texture; this.mComp.uniforms.tV.value = this.rtA.texture; this.pass(this.mComp, this.rtC);
    if (this.weather) { const wu = this.weather.u; wu.tDepth.value = S.tDepth.value; wu.uRes.value.set(this.w, this.h); r.autoClear = false; r.setRenderTarget(this.rtC); r.render(this.overlay, c); }
    const d = this.mDown.uniforms; let src = this.rtC;
    this.mips.forEach((t, i) => { d.tA.value = src.texture; d.uPx.value.set(1 / src.width, 1 / src.height); d.uFirst.value = i ? 0 : 1; this.pass(this.mDown, t); src = t; });
    for (let i = this.mips.length - 1; i > 0; i--) { const s = this.mips[i]; this.mUp.uniforms.tA.value = s.texture; this.mUp.uniforms.uPx.value.set(1 / s.width, 1 / s.height); this.pass(this.mUp, this.mips[i - 1], false); }
    this.mFinal.uniforms.tA.value = this.rtC.texture; this.mFinal.uniforms.tBloom.value = this.mips[0].texture; this.pass(this.mFinal, null); r.autoClear = true;
  }
  set glow(v) { this.mComp.uniforms.uGlow.value = this.mFinal.uniforms.uGlow.value = v; }
}
