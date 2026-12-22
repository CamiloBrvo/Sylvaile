// Builds the forest from the Blender level (layout.json + field.bin + GLBs).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { gameMaterial, patch, U } from './materials.js';

const CELL = 30;
const DIST = { lupine: 62, whiteflower: 48, broadleaf: 42, fern: 70, mushroom: 40, bush: 95, rock_small: 60, sapling: 95 };   // hide distances
export const KINDS = [
  [/^terrain/, 'Sol de la forêt'], [/^tree_giant/, 'Arbre ancien'], [/^tree_mid/, 'Jeune chêne'], [/^sapling/, 'Arbrisseau'], [/^pine/, 'Grand pin'],
  [/^stump/, 'Vieille souche'], [/^log/, 'Tronc couché'], [/^root_arch/, 'Arche de racines'], [/^rock_boulder/, 'Rocher'], [/^rock_slab/, 'Dalle de pierre'],
  [/^rock_small/, 'Caillou'], [/^cairn/, 'Cairn'], [/^stele/, 'Stèle gravée'], [/^lantern/, 'Lanterne de pierre'], [/^cliff/, 'Falaise'], [/^coneflower/, 'Échinacée'], [/^mushroom/, 'Champignon']];
const kindOf = n => KINDS.findIndex(([r]) => r.test(n));

export async function loadWorld(scene, renderer, onProgress) {
  const mgr = new THREE.LoadingManager(); mgr.onProgress = (_, a, b) => onProgress(.7 * a / Math.max(b, 24));
  const gl = new GLTFLoader(mgr), tl = new THREE.TextureLoader(mgr);
  const base = import.meta.env.BASE_URL;
  const model = n => gl.loadAsync(`${base}models/${n}.glb`).catch(e => (console.warn('[assets] missing', n, e.message), null));
  const tex = async (n, srgb) => { const t = await tl.loadAsync(`${base}textures/${n}.jpg`); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
  const [layout, field, terrain, trees, rocks, plants, monarch, admiral, skipper, ...T] = await Promise.all([
    fetch(`${base}layout.json`).then(r => r.json()), fetch(`${base}field.bin`).then(r => r.arrayBuffer()).then(b => new Float32Array(b)),
    model('terrain'), model('trees'), model('rocks'), model('plants'), model('monarch'), model('admiral'), model('skipper'),
    tex('grass', 1), tex('grass_n'), tex('soil', 1), tex('soil_n'), tex('litter', 1), tex('litter_n')]);
  ['uGrass', 'uGrassN', 'uSoil', 'uSoilN', 'uLitter', 'uLitterN'].forEach((k, i) => U[k].value = T[i]);
  const N = layout.n, S = layout.size;
  const ft = new THREE.DataTexture(field, N, N, THREE.RGBAFormat, THREE.FloatType); ft.minFilter = ft.magFilter = THREE.LinearFilter; ft.needsUpdate = true;
  U.uField.value = ft; U.uFieldSize.value = S;
  const sample = (x, z, c = 0) => { const u = THREE.MathUtils.clamp((x / S + .5) * (N - 1), 0, N - 1.001), v = THREE.MathUtils.clamp((z / S + .5) * (N - 1), 0, N - 1.001), i = u | 0, j = v | 0, a = u - i, b = v - j, f = (p, q) => field[(q * N + p) * 4 + c];
    return (f(i, j) * (1 - a) + f(i + 1, j) * a) * (1 - b) + (f(i, j + 1) * (1 - a) + f(i + 1, j + 1) * a) * b; };
  const W = { layout, sample, butterflies: { monarch, admiral, skipper }, chunks: [], collider: null, plants };
  onProgress(.75); await tick();

  // ---- asset library: name -> [{geometry, material, solid}]
  const lib = {};
  for (const g of [trees, rocks, plants]) g?.scene.children.forEach(root => {
    root.updateMatrixWorld(true); const parts = lib[root.name] = [];
    root.traverse(o => { if (!o.isMesh) return;
      const geo = o.geometry.clone().applyMatrix4(o.matrixWorld), hasWind = !!geo.attributes._wind;
      const rigid = /^(bark_|rock_|glow_)/.test(o.material.name);
      parts.push({ geometry: geo, material: gameMaterial(o.material, hasWind && !rigid), solid: rigid, leaf: o.material.name.startsWith('leaf_') }); });
  });
  W.lib = lib;

  // ---- collision soup
  const soup = [], m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), s3 = new THREE.Vector3();
  const matrix = ([x, y, z, ry, s, tx, tz], out = new THREE.Matrix4()) => out.compose(p.set(x, y, z), q.setFromEuler(e.set(tx, ry, tz, 'YXZ')), s3.setScalar(s));
  const addSolid = (geo, m, kind) => {
    const pos = geo.attributes.position, P = new Float32Array(pos.count * 3), v = new THREE.Vector3();
    for (let i = 0; i < pos.count; i++) v.fromBufferAttribute(pos, i).applyMatrix4(m).toArray(P, i * 3);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('kind', new THREE.BufferAttribute(new Uint8Array(pos.count).fill(kind + 1), 1));
    g.setIndex(geo.index ? Array.from(geo.index.array) : [...Array(pos.count).keys()]); soup.push(g);
  };

  if (terrain) { const t = terrain.scene.getObjectByProperty('isMesh', true); t.geometry.computeVertexNormals();
    t.material = patch(new THREE.MeshStandardMaterial({ vertexColors: false, roughness: .95 }), { terrain: true, vertexPars: 'attribute vec4 color; varying vec4 vTC;', vertex: 'vTC = color;', pars: 'varying vec4 vTC;\n#define vColor vTC' });
    t.receiveShadow = t.castShadow = true; scene.add(t); W.terrain = t; addSolid(t.geometry, new THREE.Matrix4(), 0); }

  // ---- instancing in spatial chunks so frustum + distance culling both work
  const instance = (name, list) => {
    const parts = lib[name]; if (!parts) return console.warn('[assets] no node', name);
    const cells = new Map(); list.forEach(o => { const k = Math.floor(o[0] / CELL) + ',' + Math.floor(o[2] / CELL); (cells.get(k) || cells.set(k, []).get(k)).push(o); });
    const far = Object.entries(DIST).find(([k]) => name.startsWith(k))?.[1] ?? 1e9, kind = kindOf(name);
    for (const items of cells.values()) for (const part of parts) {
      const im = new THREE.InstancedMesh(part.geometry, part.material, items.length);
      items.forEach((o, i) => { im.setMatrixAt(i, matrix(o, m4)); const v = .86 + .28 * ((i * 7919 + name.length * 31) % 97) / 97; im.setColorAt(i, new THREE.Color(v * (part.leaf ? .92 + .2 * ((i * 31) % 17) / 17 : 1), v, v * .97)); });
      im.computeBoundingSphere(); im.castShadow = !/^(grass|whiteflower|broadleaf|rock_small|mushroom)/.test(name); im.receiveShadow = true;
      im.userData = { far, c: im.boundingSphere.center.clone(), r: im.boundingSphere.radius }; scene.add(im); W.chunks.push(im);
    }
    if (kind >= 0) for (const o of list) if (Math.hypot(o[0], o[2]) < 74) for (const part of parts) if (part.solid) addSolid(part.geometry, matrix(o, m4), kind);
  };
  for (const [n, l] of Object.entries(layout.objects)) instance(n, l);
  onProgress(.85); await tick();

  const build = () => { const g = mergeGeometries(soup.map(x => x)); g.computeBoundingBox(); W.colliderGeo = g; W.collider = new MeshBVH(g, { maxLeafSize: 8, maxLeafTris: 8 }); };
  build(); await tick();

  // ---- things that need the collider: ivy and shelf mushrooms cling to real bark
  const ray = new THREE.Ray(), hitN = new THREE.Vector3();
  W.raycast = (o, d, far = Infinity) => { ray.origin.copy(o); ray.direction.copy(d); const h = W.collider.raycastFirst(ray, THREE.DoubleSide, 0, far); if (!h) return null;
    const n = h.face.normal.clone(); if (n.dot(d) > 0) n.negate(); return { point: h.point, normal: n, distance: h.distance, kind: kindAt(h.faceIndex) }; };
  const kindAt = f => W.colliderGeo.attributes.kind.getX(W.colliderGeo.index.getX(f * 3)) - 1;
  const cpT = {}, A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3();
  W.closest = (pt, max = Infinity) => { const h = W.collider.closestPointToPoint(pt, cpT, 0, max); if (!h) return null;
    const g = W.colliderGeo, ix = g.index, ps = g.attributes.position, f = h.faceIndex * 3; A.fromBufferAttribute(ps, ix.getX(f)); B.fromBufferAttribute(ps, ix.getX(f + 1)); C.fromBufferAttribute(ps, ix.getX(f + 2));
    hitN.subVectors(B, A).cross(C.sub(A)).normalize(); const n = hitN.clone(); if (n.dot(B.subVectors(pt, h.point)) < 0) n.negate();
    return { point: h.point.clone(), normal: n, distance: h.distance, kind: kindAt(h.faceIndex) }; };
  let seed = 5; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const ivy = [], shelf = [], o = new THREE.Vector3(), d = new THREE.Vector3();
  for (const n of ['tree_giant_a', 'tree_giant_b', 'tree_giant_c', 'tree_mid_a', 'tree_mid_b']) for (const t of layout.objects[n] || []) {
    const giant = n.includes('giant');
    for (let i = 0; i < (giant ? 26 : 5); i++) { const a = rnd() * 6.283, r = 1.5 + rnd() * 6; o.set(t[0] + Math.cos(a) * r, t[1] + 3.8, t[2] + Math.sin(a) * r); const h = W.raycast(o, d.set(0, 1, 0), 11); if (h && h.normal.y < -.35 && h.kind > 0) ivy.push([h.point.x, h.point.y + .06, h.point.z, rnd() * 6.28, .45 + rnd() * .65, 0, 0]); }
    if (giant && rnd() < .75) for (let k = 0, a = rnd() * 6.283; k < 3; k++) { const y = 1.6 + k * .75 + rnd() * .3, aa = a + (rnd() - .5) * .5; o.set(t[0] + Math.cos(aa) * 7, t[1] + y, t[2] + Math.sin(aa) * 7); const h = W.raycast(o, d.set(-Math.cos(aa), 0, -Math.sin(aa)), 8); if (h && h.kind === 1) shelf.push([h.point.x, h.point.y, h.point.z, Math.atan2(h.normal.x, h.normal.z), .7 + rnd() * .6, 0, 0]); }
  }
  if (ivy.length) instance('ivy_a', ivy); if (shelf.length) instance('mushroom_shelf_a', shelf);

  // ---- objective flowers
  const src = plants?.scene.getObjectByName('coneflower'); W.flowers = [];
  const makeFlower = (x, z, lift, label, open) => {
    let y = sample(x, z), n = new THREE.Vector3(0, 1, 0);
    const h = W.raycast(o.set(x, y + (lift ? 9 : 1.2), z), d.set(0, -1, 0), 12); if (h) { y = h.point.y; if (lift) n.lerp(h.normal, .3).normalize(); }
    const g = src ? src.clone(true) : new THREE.Group(); g.position.set(x, y - .05, z); g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), n); g.rotateY(rnd() * 6); g.scale.setScalar(1.12);
    const mats = [], petals = [];
    g.traverse(c => { if (!c.isMesh) return; const nm = c.material.name; c.castShadow = c.receiveShadow = true;
      const glow = { value: 0 };
      c.material = patch(new THREE.MeshLambertMaterial({ map: c.material.map, vertexColors: !!c.geometry.attributes.color, side: THREE.DoubleSide, color: c.material.color }), { leaf: nm.startsWith('glow') ? 0 : .8, pars: 'uniform float uGlowF;', emissive: `outgoingLight += diffuseColor.rgb*uGlowF*${nm.startsWith('glow') ? '1.6' : '.28'};`, uniforms: { uGlowF: glow }, key: 'cf' + nm });
      mats.push(glow); if (c.morphTargetInfluences) petals.push(c); });
    g.updateMatrixWorld(true); scene.add(g);
    let top = y + 1.7; const box = new THREE.Box3(); const cone = g.getObjectByName('cone'); if (cone) top = box.setFromObject(cone).max.y;
    const f = { group: g, label, open: open ? 1 : 0, bloomed: open, top: new THREE.Vector3(x, top, z).add(n.clone().sub(new THREE.Vector3(0, 1, 0)).multiplyScalar(1.6)), set(k, glow) { petals.forEach(c => { const a = 1 - k, d = c.morphTargetDictionary; c.morphTargetInfluences[d.closed ?? 0] = a; if (d.mid !== undefined) c.morphTargetInfluences[d.mid] = 4 * a * (1 - a); }); mats.forEach(m => m.value = glow); } };
    f.set(open ? 1 : 0, open ? .15 : .1);
    g.traverse(c => { if (c.isMesh && /cone|stem/.test(c.name + c.parent.name)) addSolid(c.geometry, c.matrixWorld, kindOf('coneflower')); });
    return f;
  };
  layout.flowers.forEach(f => W.flowers.push(makeFlower(...f, false)));
  W.menuFlower = makeFlower(layout.menu[0], layout.menu[1], 0, '', true);
  build(); onProgress(.92); await tick();

  W.grass = makeGrass(scene, sample); W.water = makeWater(scene, layout, sample); W.motes = makeMotes(scene); W.leaves = makeLeaves(scene);
  W.sky = makeSky(scene, layout);
  const v = new THREE.Vector3();
  W.cull = (cam, k = 1) => { for (const c of W.chunks) c.visible = c.userData.far > 1e8 || v.copy(cam.position).sub(c.userData.c).length() - c.userData.r < c.userData.far * k; };
  W.showAll = () => W.chunks.forEach(c => c.visible = true);
  return W;
}
const tick = () => new Promise(r => setTimeout(r));

function makeGrass(scene, sample) {
  // one 8x8 patch of blades, repeated on visible cells; blades read height and masks from the level field in the shader
  const CS = 8, NB = 2600, pos = [], nor = [], aux = [], idx = []; let sd = 3; const r = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < NB; i++) { const x = r() * CS, z = r() * CS, id = i / NB, a = r() * 6.283, b = i * 5;
    for (const [sx, t] of [[-1, 0], [1, 0], [-.72, .5], [.72, .5], [0, 1]]) { pos.push(x, t, z); aux.push(sx, a, id, r() * 0 + (Math.sin(i * 12.9898) * 43758.5453 % 1 + 1) % 1); nor.push(0, 1, 0); }
    idx.push(b, b + 1, b + 2, b + 1, b + 3, b + 2, b + 2, b + 3, b + 4); }
  const g = new THREE.InstancedBufferGeometry(); g.setIndex(idx);
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('aux', new THREE.Float32BufferAttribute(aux, 4));
  const cells = new THREE.InstancedBufferAttribute(new Float32Array(600 * 2), 2); cells.setUsage(THREE.DynamicDrawUsage); g.setAttribute('cell', cells);
  const uR = { value: 36 }, uCamP = { value: new THREE.Vector3() };
  const m = patch(new THREE.MeshLambertMaterial({ side: THREE.DoubleSide }), { leaf: .8, uniforms: { uR, uCamP }, key: 'grass',
    vertexPars: `${''}attribute vec4 aux; attribute vec2 cell; uniform sampler2D uField; uniform float uR; uniform vec3 uCamP; varying vec3 vG;`,
    vertex: /* glsl */`
      vec2 gp = cell + position.xz; vec4 fd = texture2D(uField, (gp/uFieldSize)*(256./257.)+.5); float dist = distance(gp, uCamP.xz);
      float keep = 1. - smoothstep(.25,.7, fd.g + (aux.w-.5)*.35); keep *= step(aux.z, 1.02 - dist/uR); keep *= smoothstep(.15,.45, fd.a + aux.w*.2);
      float clump = vnoise(gp*.55); keep *= smoothstep(.12,.4, clump+aux.w*.35);
      float hgt = (.16 + .30*aux.w*clump + .16*clump) * keep; float wid = (.011+.008*aux.w)*(1.+dist*.06)*step(.01,keep);
      float ca = cos(aux.y), sa = sin(aux.y), tt = position.y; vec2 bendD = vec2(-sa,ca)*(.35+.5*aux.w)*hgt*tt*tt;
      vec3 bw = vec3(gp.x + ca*aux.x*wid + bendD.x, fd.r - .02 + hgt*tt*(1.-.18*tt), gp.y + sa*aux.x*wid + bendD.y);
      float gust = vnoise(gp*.09+uTime*vec2(.5,.3)); vec2 wv = vec2(sin(uTime*1.9+gp.x*.5+gust*4.), cos(uTime*1.6+gp.y*.5))*.07*(.4+gust*1.4)*tt*tt;
      vec3 dp = bw-uPlayer; float pr = length(dp); wv += dp.xz/max(pr,.05)*.22*smoothstep(1.1,.1,pr)*tt; float ring = abs(length(bw-uWave.xyz)-uWave.w); wv += normalize(gp-uWave.xz+.001)*.3*smoothstep(2.5,0.,ring)*step(0.,uWave.w)*tt;
      bw.xz += wv; transformed = bw;
      float hue = vnoise(gp*.21+9.); vG = mix(vec3(.040,.085,.018), mix(vec3(.17,.29,.055), vec3(.29,.34,.085), hue*.7+aux.w*.3), tt*.85+.1) * mix(.4,1.,fd.a);`,
    pars: 'varying vec3 vG;', color: 'diffuseColor.rgb = vG;' });
  const orig = m.onBeforeCompile; m.onBeforeCompile = s => { orig(s); s.fragmentShader = s.fragmentShader.replace(/if \(cd < 1\.7[^;]*discard;/, ''); };
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.receiveShadow = true; scene.add(mesh);
  const fr = new THREE.Frustum(), M = new THREE.Matrix4(), sp = new THREE.Sphere(new THREE.Vector3(), 6.5);
  return { mesh, uR, update(cam) { uCamP.value.copy(cam.position); fr.setFromProjectionMatrix(M.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); const R = uR.value; let n = 0; const cx = Math.floor(cam.position.x / CS), cz = Math.floor(cam.position.z / CS), k = Math.ceil(R / CS);
    for (let i = -k; i <= k; i++) for (let j = -k; j <= k; j++) { const x = (cx + i) * CS, z = (cz + j) * CS; sp.center.set(x + 4, sample(x + 4, z + 4), z + 4); if (Math.hypot(sp.center.x - cam.position.x, sp.center.z - cam.position.z) > R + 6 || !fr.intersectsSphere(sp) || n >= 600) continue; cells.setXY(n++, x, z); }
    g.instanceCount = n; cells.needsUpdate = true; } };
}

function makeWater(scene, layout, sample) {
  const LV = -.65, st = layout.stream, pos = [], uv = [], idx = []; let L = 0;
  st.forEach(([x, z], i) => { const a = st[Math.max(i - 1, 0)], b = st[Math.min(i + 1, st.length - 1)], tx = b[0] - a[0], tz = b[1] - a[1], l = Math.hypot(tx, tz); if (i) L += Math.hypot(x - st[i - 1][0], z - st[i - 1][1]);
    for (const s of [-1, 1]) { pos.push(x - tz / l * 4.2 * s, LV - L * .0012, z + tx / l * 4.2 * s); uv.push(s, L); } if (i) { const k = i * 2; idx.push(k - 2, k - 1, k, k - 1, k + 1, k); } });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  const [px, pz, pr] = layout.pool;
  const mk = pool => patch(new THREE.MeshStandardMaterial({ transparent: true, roughness: .08, metalness: 0, side: THREE.DoubleSide, color: 0x16302c }), { key: 'water' + pool, uniforms: { uFall: { value: new THREE.Vector2(px, layout.objects.cliff_b[0][2] + 2.6) } },
    vertexPars: 'varying vec2 vUvW;', vertex: 'vUvW = uv;', pars: 'varying vec2 vUvW; uniform vec2 uFall; float gW;',
    color: /* glsl */`
      float dep = vWPos.y - texture2D(uField, vWPos.xz/uFieldSize*(256./257.)+.5).r; if (dep < -.02) discard;
      ${pool ? 'float fd = length(vWPos.xz-uFall); vec2 fl = vec2(fd*.9 - uTime*1.6, atan(vWPos.x-uFall.x, vWPos.z-uFall.y)*3.);' : 'float fd = 99.; vec2 fl = vec2(vUvW.x*2.6, vUvW.y*.8 - uTime*1.1);'}
      float n1 = vnoise(fl*vec2(1.6,1.)+vnoise(fl*2.)*1.2), n2 = vnoise(fl*vec2(4.,2.2)+uTime*.3);
      float foam = smoothstep(.22,.05,dep)*smoothstep(.48,.85,n1*.6+n2*.6)*.6 + smoothstep(.70,.9,n1*.55+n2*.5)*.3 + smoothstep(3.6,.4,fd+n1*1.6)*.9;
      gW = clamp(foam,0.,1.); vec3 deep = mix(vec3(.10,.17,.11), vec3(.012,.07,.07), smoothstep(0.,1.,dep));
      diffuseColor.rgb = mix(deep, vec3(.75,.86,.84), gW); diffuseColor.a = mix(mix(.25,.86,smoothstep(0.,.8,dep)), 1., gW) * smoothstep(-.01,.22,dep);`,
    emissive: /* glsl */`
      vec3 Vd = normalize(vWPos-cameraPosition); vec3 Nw = normalize(vec3((vnoise(fl*3.)-vnoise(fl*3.+.35))*.55, 1., (vnoise(fl*3.+7.)-vnoise(fl*3.+7.35))*.55));
      vec3 R = reflect(Vd,Nw); float fr = .03+.97*pow(1.-max(dot(-Vd,Nw),0.),5.); float sky = vnoise(R.xz/(R.y+.25)*2.2+vWPos.xz*.1);
      vec3 refl = mix(vec3(.02,.07,.04), vec3(.42,.62,.56), smoothstep(.45,.8,sky)*smoothstep(-.1,.7,R.y)) + vec3(1.,.8,.5)*pow(max(dot(R,uSunDir),0.),60.)*2.;
      outgoingLight = mix(outgoingLight, refl, fr*(1.-gW)); diffuseColor.a = max(diffuseColor.a, fr*.9*smoothstep(0.,.2,dep));` });
  const a = new THREE.Mesh(g, mk(false)); const pg = new THREE.CircleGeometry(pr + 1.5, 48).rotateX(-Math.PI / 2); const b = new THREE.Mesh(pg, mk(true)); b.position.set(px, LV + .01, pz);
  [a, b].forEach(m => { m.receiveShadow = true; scene.add(m); });
  // waterfall sheet
  const cb = layout.objects.cliff_b[0], H = cb[1] + 5.95 - LV, fg = new THREE.PlaneGeometry(2.9, 1, 14, 30), fp = fg.attributes.position;
  for (let i = 0; i < fp.count; i++) { const t = .5 - fp.getY(i), x = fp.getX(i); fp.setXYZ(i, x * (1 + .15 * t), LV + H * (1 - t * t * .8 - t * .2), 1.2 * Math.sqrt(t) - Math.cos(x * .9) * .15); }
  fg.computeVertexNormals();
  const fm = patch(new THREE.MeshLambertMaterial({ transparent: true, side: THREE.DoubleSide }), { key: 'fall', vertexPars: 'varying vec2 vUvW;', vertex: 'vUvW = uv;', pars: 'varying vec2 vUvW;',
    color: `float y = 1.-vUvW.y; float t1 = vnoise(vec2(vUvW.x*16., y*3.2-uTime*2.4)), t2 = vnoise(vec2(vUvW.x*38., y*6.-uTime*3.7)); float e = smoothstep(0.,.16,vUvW.x+t1*.08)*smoothstep(1.,.84,vUvW.x-t1*.08);
      diffuseColor = vec4(mix(vec3(.30,.50,.50), vec3(.95,1.,.98), smoothstep(.3,.8,t1*.6+t2*.5)), e*mix(.55,1.,smoothstep(.25,.7,t1*.6+t2*.45)+y*.2)); if (diffuseColor.a < .3) discard;`, emissive: 'outgoingLight += diffuseColor.rgb*.10;' });
  const fall = new THREE.Mesh(fg, fm); fall.position.set(cb[0], 0, cb[2] + 1.35); scene.add(fall);
  return { level: LV, fall };
}

const softPoint = `float r = length(gl_PointCoord-.5); if (r>.5) discard; float a = pow(1.-r*2., 1.6);`;
function makeMotes(scene) {
  const n = 1400, p = new Float32Array(n * 3), s = new Float32Array(n); for (let i = 0; i < n; i++) { p[i * 3] = Math.random() * 40; p[i * 3 + 1] = Math.random() * 16; p[i * 3 + 2] = Math.random() * 40; s[i] = Math.random(); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('s', new THREE.BufferAttribute(s, 1));
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: U.uTime, uSunDir: U.uSunDir, uC: { value: new THREE.Vector3() }, uPx: { value: 900 }, uGlow: { value: 0 } },
    vertexShader: `attribute float s; uniform float uTime,uPx,uGlow; uniform vec3 uC,uSunDir; varying vec4 vC; void main(){ vec3 B = vec3(40.,16.,40.); vec3 w = position + vec3(sin(uTime*.31+s*40.)*1.2+uTime*.25, sin(uTime*.23+s*70.)*.8-uTime*.05, cos(uTime*.27+s*90.)*1.2);
      w = mod(w-uC+B*.5, B)+uC-B*.5; vec4 mv = viewMatrix*vec4(w,1.); gl_Position = projectionMatrix*mv; float d = -mv.z; float fly = step(.88 - uGlow*.2, s); gl_PointSize = uPx*mix(.018,.05,fly)*(.5+s)/d;
      vec3 V = normalize(w-cameraPosition); float b = .12+.9*pow(max(dot(V,uSunDir),0.),4.); float tw = fly*(.35+.65*pow(.5+.5*sin(uTime*(1.+s*2.)+s*99.),3.)); vC = mix(vec4(1.,.92,.7,b*.5), vec4(1.,.85,.35,tw), fly); vC.a *= smoothstep(.5,1.6,d)*smoothstep(20.,11.,d); }`,
    fragmentShader: `varying vec4 vC; void main(){ ${softPoint} gl_FragColor = vec4(vC.rgb*vC.a*a*1.3, 1.); }` });
  const pts = new THREE.Points(g, m); pts.frustumCulled = false; scene.add(pts);
  // bursts (bloom / landing / take-off dust)
  const bn = 420, bp = new Float32Array(bn * 3), bv = new Float32Array(bn * 3), bt = new Float32Array(bn * 2).fill(-9), bc = new Float32Array(bn * 3), bg = new THREE.BufferGeometry();
  bg.setAttribute('position', new THREE.BufferAttribute(bp, 3)); bg.setAttribute('v', new THREE.BufferAttribute(bv, 3)); bg.setAttribute('t', new THREE.BufferAttribute(bt, 2)); bg.setAttribute('c', new THREE.BufferAttribute(bc, 3));
  const bm = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: U.uTime, uPx: m.uniforms.uPx },
    vertexShader: `attribute vec3 v,c; attribute vec2 t; uniform float uTime,uPx; varying vec4 vC; void main(){ float k = (uTime-t.x)/max(t.y,.01); float a = k<0.||k>1. ? 0. : (1.-k)*smoothstep(0.,.06,k); float s = uTime-t.x; vec3 w = position + v*(1.-exp(-s*1.8))/1.8 + vec3(sin(s*2.+v.x*9.),s*.25,cos(s*1.7+v.z*9.))*.12*s; vec4 mv = viewMatrix*vec4(w,1.); gl_Position = a>0.? projectionMatrix*mv : vec4(2.,2.,2.,1.); gl_PointSize = uPx*.045*(.4+a)/-mv.z; vC = vec4(c,a); }`,
    fragmentShader: `varying vec4 vC; void main(){ ${softPoint} gl_FragColor = vec4(vC.rgb*vC.a*a*2., 1.); }` });
  const bpts = new THREE.Points(bg, bm); bpts.frustumCulled = false; scene.add(bpts); let head = 0;
  return { mat: m, burst(at, n, speed, life, col) { for (let i = 0; i < n; i++, head = (head + 1) % bn) { at.toArray(bp, head * 3); const a = Math.random() * 6.283, y = Math.random() * 1.6 - .4, q = speed * (.3 + Math.random()); bv.set([Math.cos(a) * q, y * q, Math.sin(a) * q], head * 3); bt.set([U.uTime.value, life * (.5 + Math.random() * .8)], head * 2); bc.set(col, head * 3); } for (const k in bg.attributes) bg.attributes[k].needsUpdate = true; } };
}
function makeLeaves(scene) {
  const n = 90, g = new THREE.InstancedBufferGeometry(), b = new THREE.PlaneGeometry(.13, .2, 1, 2); g.index = b.index; g.attributes = { ...b.attributes }; const s = new Float32Array(n * 4).map(() => Math.random()); g.setAttribute('s', new THREE.InstancedBufferAttribute(s, 4));
  const uC = { value: new THREE.Vector3() };
  const m = patch(new THREE.MeshLambertMaterial({ side: THREE.DoubleSide }), { leaf: 1, key: 'fallleaf', uniforms: { uC }, vertexPars: 'attribute vec4 s; uniform vec3 uC; varying vec2 vQ; varying float vS;', pars: 'varying vec2 vQ; varying float vS;',
    vertex: `vQ = uv*2.-1.; vS = s.w; float T = uTime*(.5+s.w*.4); float a = T*2.+s.x*40., b2 = T*1.4+s.y*50.; vec3 q = position; q.z += abs(q.x)*.4; q.yz = mat2(cos(a),sin(a),-sin(a),cos(a))*q.yz; q.xz = mat2(cos(b2),sin(b2),-sin(b2),cos(b2))*q.xz;
      vec3 B = vec3(34.,14.,34.); vec3 w = s.xyz*B + vec3(sin(T*1.1+s.x*9.)*1.3+uTime*.35, -uTime*(.45+s.w*.3), cos(T*.9+s.z*9.)*1.3); vec3 wl = mod(w-uC+B*.5,B)-B*.5; transformed = q*smoothstep(1.6,3.2,length(wl)) + wl + uC;`,
    color: `if (abs(vQ.x) > (1.-vQ.y*vQ.y)*.8) discard; diffuseColor.rgb = mix(vec3(.42,.40,.06), vec3(.55,.20,.05), vS);` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; scene.add(mesh); return { uC };
}
function makeSky(scene) {
  const m = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { uSunDir: U.uSunDir, uGlow: { value: 0 } },
    vertexShader: 'varying vec3 d; void main(){ d = position; vec4 p = projectionMatrix*mat4(mat3(viewMatrix))*vec4(position,1.); gl_Position = p.xyww; }',
    fragmentShader: `varying vec3 d; uniform vec3 uSunDir; uniform float uGlow; void main(){ vec3 v = normalize(d); float mu = max(dot(v,uSunDir),0.); vec3 c = mix(vec3(.30,.50,.44), vec3(.10,.27,.33), smoothstep(0.,.75,v.y)); c = mix(c, vec3(1.,.86,.55), pow(mu,5.)*(.65+.2*uGlow)); c += vec3(1.,.8,.5)*pow(mu,90.)*2.5; gl_FragColor = vec4(c*(1.05+.35*uGlow),1.); }` });
  const s = new THREE.Mesh(new THREE.SphereGeometry(10, 24, 16), m); s.frustumCulled = false; s.renderOrder = -10; scene.add(s); return m;
}
