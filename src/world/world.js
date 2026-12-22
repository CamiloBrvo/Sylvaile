// Builds the forest from the Blender level (layout.json + field.bin + GLBs).
import * as THREE from 'three';
import { pickSites } from './scatter.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { Pool, cullPools } from './instances.js';
import { Collision } from './collision.js';
import { Cave } from './cave.js';
import { gameMaterial, patch, U, LITE } from './materials.js';
import { capTexture } from '../game/quality.js';

export const KINDS = [
  [/^terrain/, 'Sol de la forêt'], [/^tree_giant/, 'Arbre ancien'], [/^tree_mid/, 'Jeune chêne'], [/^sapling/, 'Arbrisseau'], [/^pine/, 'Grand pin'],
  [/^stump/, 'Vieille souche'], [/^log/, 'Tronc couché'], [/^root_arch/, 'Arche de racines'], [/^rock_boulder/, 'Rocher'], [/^rock_slab/, 'Dalle de pierre'],
  [/^rock_small/, 'Caillou'], [/^cairn/, 'Cairn'], [/^stele/, 'Stèle gravée'], [/^lantern/, 'Lanterne de pierre'], [/^cliff/, 'Falaise'], [/^coneflower/, 'Échinacée'], [/^mushroom/, 'Champignon'], [/^cabin/, 'Cabane du garde'],
  [/^lupine/, 'Lupin'], [/^whiteflower/, 'Achillée'], [/^bluebell/, 'Jacinthe des bois'], [/^foxglove/, 'Digitale'], [/^daisy/, 'Marguerite'], [/^poppywild/, 'Coquelicot'], [/^lilypad/, 'Feuille de nénuphar'], [/^bush/, 'Buisson'], [/^fern/, 'Fougère'],
  [/^(poppy|sunflower|waterlily)/, 'Grande fleur'], [/^cave_rock/, 'Sanctuaire'], [/^cave_tree/, 'Arbre-mère']];
const kindOf = n => KINDS.findIndex(([r]) => r.test(n));

export async function loadWorld(scene, renderer, onProgress, quality) {
  LITE.on = quality.lite;
  const mgr = new THREE.LoadingManager(); mgr.onProgress = (_, a, b) => onProgress(.7 * a / Math.max(b, 36));
  const gl = new GLTFLoader(mgr).setMeshoptDecoder(MeshoptDecoder), tl = new THREE.TextureLoader(mgr);
  const base = import.meta.env.BASE_URL;
  const model = n => gl.loadAsync(`${base}models/${n}.glb`).catch(e => (console.warn('[assets] missing', n, e.message), null));
  const tex = async (n, srgb) => { const t = await tl.loadAsync(`${base}textures/${n}.jpg`); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
  const kinds = ['monarch', 'admiral', 'skipper', 'peacock', 'machaon', 'morpho', 'brimstone', 'apollo'], flying = Promise.all(kinds.map(model)), beasts = ['deer', 'fox', 'rabbit', 'jay'], living = Promise.all(beasts.map(model));
  const [layout, field, terrain, trees, rocks, plants, flowersG, cabinG, caveG, runes, ...T] = await Promise.all([
    fetch(`${base}layout.json`).then(r => r.json()), fetch(`${base}field.bin`).then(r => r.arrayBuffer()).then(b => new Float32Array(b)),
    model('terrain'), model('trees'), model('rocks'), model('plants'), model('flowers'), model('cabin'), model('cave'), tex('runes'),
    tex('grass', 1), tex('grass_n'), tex('soil', 1), tex('soil_n'), tex('litter', 1), tex('litter_n'), tex('moss', 1), tex('moss_n')]);
  ['uGrass', 'uGrassN', 'uSoil', 'uSoilN', 'uLitter', 'uLitterN', 'uMoss', 'uMossN'].forEach((k, i) => U[k].value = T[i]);
  const N = layout.n, S = layout.size;
  const ft = new THREE.DataTexture(Uint16Array.from(field, THREE.DataUtils.toHalfFloat), N, N, THREE.RGBAFormat, THREE.HalfFloatType);   // half floats filter on every GPU
  ft.minFilter = ft.magFilter = THREE.LinearFilter; ft.needsUpdate = true;
  U.uField.value = ft; U.uFieldSize.value = S;
  const sample = (x, z, c = 0) => { const u = THREE.MathUtils.clamp((x / S + .5) * (N - 1), 0, N - 1.001), v = THREE.MathUtils.clamp((z / S + .5) * (N - 1), 0, N - 1.001), i = u | 0, j = v | 0, a = u - i, b = v - j, f = (p, q) => field[(q * N + p) * 4 + c];
    return (f(i, j) * (1 - a) + f(i + 1, j) * a) * (1 - b) + (f(i, j + 1) * (1 - a) + f(i + 1, j + 1) * a) * b; };
  const W = { layout, sample, butterflies: Object.fromEntries((await flying).map((g, i) => [kinds[i], g])), pools: [], plants, beasts: Object.fromEntries((await living).map((g, i) => [beasts[i], g])) }; Object.values(W.beasts).forEach(g => g?.scene.traverse(o => o.isMesh && capTexture(o.material.map, quality.tex)));
  onProgress(.75); await tick();

  // ---- asset library: name -> [{geometry, material, solid}]
  const lib = {};
  for (const g of [trees, rocks, plants, flowersG, cabinG]) g?.scene.traverse(o => { if (o.isMesh) for (const k of ['map', 'normalMap', 'roughnessMap', 'aoMap', 'metalnessMap']) capTexture(o.material[k], LITE.on && k !== 'map' ? 4 : quality.tex); });
  for (const g of [trees, rocks, plants, flowersG, cabinG]) g?.scene.children.forEach(root => {
    root.updateMatrixWorld(true); const parts = lib[root.name] = [];
    root.traverse(o => { if (!o.isMesh) return;
      const geo = o.geometry.clone().applyMatrix4(o.matrixWorld), hasWind = !!geo.attributes._wind;
      const rigid = /^(bark_|rock_|glow_|wood_|fabric_|metal_|glass_)/.test(o.material.name);
      parts.push({ geometry: geo, material: gameMaterial(o.material, hasWind && !rigid), solid: rigid, leaf: o.material.name.startsWith('leaf_') }); });
  });
  if (lib.cabin_shell) { lib.cabin = [...lib.cabin_shell, ...(lib.cabin_props ?? []), ...(lib.cabin_glow ?? [])]; if (lib.cabin_shell_lod1) lib.cabin_lod1 = [...lib.cabin_shell_lod1, ...(lib.cabin_props_lod1 ?? []), ...(lib.cabin_glow ?? [])]; }
  // the waterfall cliff of the cave file has a doorway: it replaces the plain one
  if (caveG) for (const n of ['cliff_b', 'cliff_b_lod1']) { const o = caveG.scene.getObjectByName(n); if (o && lib[n]) lib[n] = [{ ...lib[n][0], geometry: o.geometry }]; }
  W.lib = lib;

  // ---- collisions
  const col = W.col = new Collision(), shapes = {}, m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), s3 = new THREE.Vector3();
  const matrix = ([x, y, z, ry, s, tx, tz], out = new THREE.Matrix4()) => out.compose(p.set(x, y, z), q.setFromEuler(e.set(tx, ry, tz, 'YXZ')), s3.setScalar(s));
  if (terrain) { const t = terrain.scene.getObjectByProperty('isMesh', true); t.geometry.computeVertexNormals(); if (caveG) Cave.openGround(t.geometry);
    t.material = patch(new (LITE.on ? THREE.MeshLambertMaterial : THREE.MeshStandardMaterial)({ vertexColors: false, ...(LITE.on ? {} : { roughness: .95 }) }), { terrain: true, vertexPars: 'attribute vec4 color; varying vec4 vTC;', vertex: 'vTC = color;', pars: 'varying vec4 vTC;\n#define vColor vTC' });
    t.receiveShadow = t.castShadow = true; scene.add(t); W.terrain = t; col.add(Collision.shape([t.geometry]), new THREE.Matrix4(), 0); }

  // ---- instanced objects, each with up to three levels of detail
  const instance = (name, list) => {
    const lods = [lib[name], lib[name + '_lod1'], lib[name + '_lod2']].filter(Boolean); if (!lods.length) return console.warn('[assets] no node', name);
    W.pools.push(new Pool(name, lods, list, matrix, scene)); const kind = kindOf(name), solid = lib[name].filter(p => p.solid).map(p => p.geometry);
    if (kind >= 0 && solid.length) { shapes[name] ??= Collision.shape(solid); for (const o of list) if (Math.hypot(o[0], o[2]) < 106) col.add(shapes[name], matrix(o, m4), kind); }
  };
  for (const [n, l] of Object.entries(layout.objects)) instance(n, l);
  // ---- the cabin: anchors in world space, inside test, waypoint in front of its door
  if (lib.cabin) { const [cx, cz, cr] = layout.cabin, cy = layout.objects.cabin[0][1], M = new THREE.Matrix4().makeRotationY(cr).setPosition(cx, cy, cz), I = M.clone().invert(), t = new THREE.Vector3(), push = new THREE.Vector3(), A = n => { const a = cabinG.scene.getObjectByName(n); return a ? a.getWorldPosition(new THREE.Vector3()).applyMatrix4(M) : null; };
    W.anchor = { fire: A('anchor_fire'), lamp: A('anchor_lamp'), smoke: A('anchor_smoke'), flower: A('anchor_flower') }; W.door = new THREE.Vector3(1, 2.2, 8.2).applyMatrix4(M);
    // sideways push that keeps a butterfly heading through the doorway (local x -.22 .. 2.22) off its frame
    const sx = new THREE.Vector3(Math.cos(cr), 0, -Math.sin(cr)), sz = new THREE.Vector3(Math.sin(cr), 0, Math.cos(cr)); W.doorAssist = (p, dir) => { t.copy(p).applyMatrix4(I); const off = 1 - t.x; if (t.z < 3.2 || t.z > 6.4 || Math.abs(off) > 1.9 || t.y > 3.4 || t.y < -.2 || Math.abs(dir.dot(sz)) < .7) return null; return push.copy(sx).multiplyScalar(Math.sign(off) * Math.max(0, Math.abs(off) - .35) * 3.2); }; U.uCab.value.set(cx, cz, Math.cos(cr), Math.sin(cr)); U.uCabY.value = cy; W.inside = p => { t.copy(p).applyMatrix4(I); return Math.abs(t.x) < 5.2 && Math.abs(t.z) < 4 && t.y > -.3 && t.y < 6.6; }; }
  else { W.inside = () => false; W.anchor = {}; }
  // ---- soft perches: the highest point of flowers, ferns, bushes, caps and lily pads (landable, never in the way)
  const PC = 3, perch = new Map(); W.perches = perch; const vt = new THREE.Vector3();
  for (const [n, l] of Object.entries(layout.objects)) { if (!/^(lupine|whiteflower|bluebell|foxglove|daisy|poppywild|lilypad|bush|fern|mushroom_a)/.test(n) || !lib[n]) continue; let best = -1e9; const top = new THREE.Vector3();
    for (const part of lib[n]) { const a = part.geometry.attributes.position; for (let i = 0; i < a.count; i++) if (a.getY(i) > best) { best = a.getY(i); top.fromBufferAttribute(a, i); } } if (n[0] === 'l' && n[1] === 'i') top.set(top.x * .5, .02, top.z * .5); const kind = kindOf(n);
    for (const o of l) { if (Math.hypot(o[0], o[2]) > 104) continue; const P = vt.copy(top).applyMatrix4(matrix(o, m4)).clone(), k = Math.floor(P.x / PC) + ',' + Math.floor(P.z / PC); (perch.get(k) ?? perch.set(k, []).get(k)).push({ p: P, kind }); } }
  W.perchNear = (pos, R, out) => { out.length = 0; const k = Math.ceil(R / PC), i0 = Math.floor(pos.x / PC), j0 = Math.floor(pos.z / PC); for (let i = -k; i <= k; i++) for (let j = -k; j <= k; j++) { const c = perch.get((i0 + i) + ',' + (j0 + j)); if (c) for (const q of c) if (q.p.distanceToSquared(pos) < R * R) out.push(q); } return out; };
  onProgress(.85); await tick();

  // ---- ivy and shelf mushrooms cling to real bark
  W.raycast = (o, d, far) => col.raycast(o, d, far); W.closest = (pt, max) => col.closest(pt, max);
  let seed = 5; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const ivy = [], shelf = [], o = new THREE.Vector3(), d = new THREE.Vector3();
  for (const n of ['tree_giant_a', 'tree_giant_b', 'tree_giant_c', 'tree_mid_a', 'tree_mid_b']) for (const t of layout.objects[n] || []) {
    const giant = n.includes('giant');
    for (let i = 0; i < (giant ? 26 : 5); i++) { const a = rnd() * 6.283, r = 1.5 + rnd() * 6; o.set(t[0] + Math.cos(a) * r, t[1] + 3.8, t[2] + Math.sin(a) * r); const h = W.raycast(o, d.set(0, 1, 0), 11); if (h && h.normal.y < -.35 && h.kind > 0) ivy.push([h.point.x, h.point.y + .06, h.point.z, rnd() * 6.28, .45 + rnd() * .65, 0, 0]); }
    if (giant && rnd() < .75) for (let k = 0, a = rnd() * 6.283; k < 3; k++) { const y = 1.6 + k * .75 + rnd() * .3, aa = a + (rnd() - .5) * .5; o.set(t[0] + Math.cos(aa) * 7, t[1] + y, t[2] + Math.sin(aa) * 7); const h = W.raycast(o, d.set(-Math.cos(aa), 0, -Math.sin(aa)), 8); if (h && h.kind === 1) shelf.push([h.point.x, h.point.y, h.point.z, Math.atan2(h.normal.x, h.normal.z), .7 + rnd() * .6, 0, 0]); }
  }
  if (ivy.length) instance('ivy_a', ivy); if (shelf.length) instance('mushroom_shelf_a', shelf);

  // ---- objective flowers
  W.flowers = [];
  const cfs = new Map(), cfShape = c => cfs.get(c.geometry) ?? cfs.set(c.geometry, Collision.shape([c.geometry])).get(c.geometry);
  const makeFlower = ({ x, z, y, normal: n, kind, label = '', species }, open = false) => {
    const src = flowersG?.scene.getObjectByName(species) ?? plants?.scene.getObjectByName('coneflower'), pot = kind === 'pot', float = kind === 'water'; n = n.clone(); if (kind === 'rock') n.lerp(new THREE.Vector3(0, 1, 0), .7).normalize(); else n.set(0, 1, 0);
    const g = src ? src.clone(true) : new THREE.Group(), solids = []; g.position.set(x, pot || float ? y : y - .05, z); g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), n); g.rotateY(rnd() * 6); g.scale.setScalar(pot ? .62 : 1.12);
    const mats = [], petals = [];
    g.traverse(c => { if (!c.isMesh) return; const nm = c.material.name; c.castShadow = c.receiveShadow = true;
      const glow = { value: 0 };
      c.material = patch(new THREE.MeshLambertMaterial({ map: c.material.map, vertexColors: !!c.geometry.attributes.color, side: THREE.DoubleSide, color: c.material.color }), { leaf: nm.startsWith('glow') ? 0 : .8, snow: .3, pars: 'uniform float uGlowF;', emissive: `outgoingLight += diffuseColor.rgb*uGlowF*${nm.startsWith('glow') ? '1.6' : '.16'};`, uniforms: { uGlowF: glow }, key: 'cf' + nm });
      mats.push(glow); if (c.morphTargetInfluences) petals.push(c); });
    g.updateMatrixWorld(true); scene.add(g);
    let cone = null; g.traverse(c => { if (!cone && /^cone(_\d+)?$/.test(c.name)) cone = c; });   // the loader renames duplicates to cone_1, cone_2...
    let hit = null; if (cone) for (const [dx, dz] of [[.013, .007], [-.05, .03], [.04, -.06], [.09, .05]]) if (hit = new THREE.Raycaster(g.position.clone().addScaledVector(n, 6).add(new THREE.Vector3(dx, 0, dz)), n.clone().negate()).intersectObject(cone, true)[0]) break;   // off-centre: a ray on the exact axis can slip between triangles
    if (!hit) console.warn('[flower] no landing pad on', species);
    const topP = hit ? hit.point.clone() : new THREE.Vector3(x, y + 1.7, z);
    const f = { group: g, label, species, inside: pot, solids, seen: false, open: open ? 1 : 0, bloomed: open, top: topP, pad: !!hit, set(k, glow) { petals.forEach(c => { const a = 1 - k, d = c.morphTargetDictionary; c.morphTargetInfluences[d.closed ?? 0] = a; if (d.mid !== undefined) c.morphTargetInfluences[d.mid] = 4 * a * (1 - a); }); mats.forEach(m => m.value = glow); } };
    f.set(open ? 1 : 0, open ? .15 : .1);
    g.traverse(c => { if (c.isMesh && /cone|stem/.test(c.name + c.parent.name)) solids.push(col.add(cfShape(c), c.matrixWorld, kindOf(species))); });
    return f;
  };
  W.rockKind = kindOf('rock_boulder_a'); { const [x, z] = layout.menu; W.menuFlower = makeFlower({ x, z, y: sample(x, z), normal: new THREE.Vector3(0, 1, 0), species: 'coneflower' }, true); }
  /** Draws a new set of flowers and replaces the old one. */
  W.scatter = seed => {
    for (const f of W.flowers) { scene.remove(f.group); col.remove(f.solids); f.group.traverse(c => c.isMesh && c.material.dispose()); }
    W.flowers = []; W.flowers = pickSites(W, layout, seed).map(s => makeFlower(s)); W.seed = seed; };
  onProgress(.92); await tick();

  W.grass = makeGrass(scene, sample); W.water = makeWater(scene, layout, sample); if (W.anchor.smoke) W.smoke = makeSmoke(scene, W.anchor.smoke); W.motes = makeMotes(scene); W.leaves = makeLeaves(scene);
  W.inCave = () => false; if (caveG && trees && rocks) { W.cave = new Cave({ W, scene, gltf: caveG, trees, rocks, runes, tier: quality.name, kinds: { cave: kindOf('cave_rock'), tree: kindOf('cave_tree') } }); W.inCave = p => W.cave.inside(p); }
  const sk = makeSky(scene); W.sky = sk.material; W.skyMesh = sk; W.fx = [...W.motes.meshes, W.leaves.mesh]; if (W.smoke) W.fx.push(W.smoke); if (W.anchor.fire) W.fx.push(makeFire(scene, W.anchor.fire));
  W.cull = (cam, k = 1) => cullPools(W.pools, cam, k); W.showAll = () => W.pools.forEach(p => p.all(0));
  return W;
}
const tick = () => new Promise(r => setTimeout(r));

function makeGrass(scene, sample) {
  // one 8x8 patch of blades, repeated on visible cells; blades read height and masks from the level field in the shader
  const CS = 8, NB = 3800, pos = [], nor = [], aux = [], idx = []; let sd = 3; const r = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < NB; i++) { const x = r() * CS, z = r() * CS, id = i / NB, a = r() * 6.283, b = i * 7;
    for (const [sx, t] of [[-1, 0], [1, 0], [-.92, .36], [.92, .36], [-.6, .72], [.6, .72], [0, 1]]) { pos.push(x, t, z); aux.push(sx, a, id, r() * 0 + (Math.sin(i * 12.9898) * 43758.5453 % 1 + 1) % 1); nor.push(0, 1, 0); }
    idx.push(b, b + 1, b + 2, b + 1, b + 3, b + 2, b + 2, b + 3, b + 4, b + 3, b + 5, b + 4, b + 4, b + 5, b + 6); }
  const g = new THREE.InstancedBufferGeometry(); g.setIndex(idx);
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('aux', new THREE.Float32BufferAttribute(aux, 4));
  const cells = new THREE.InstancedBufferAttribute(new Float32Array(600 * 2), 2); cells.setUsage(THREE.DynamicDrawUsage); g.setAttribute('cell', cells);
  const uR = { value: 36 }, uCamP = { value: new THREE.Vector3() };
  const m = patch(new THREE.MeshLambertMaterial({ side: THREE.DoubleSide }), { leaf: .8, uniforms: { uR, uCamP }, key: 'grass',
    vertexPars: `attribute vec4 aux; attribute vec2 cell; uniform sampler2D uField; uniform float uR; uniform vec3 uCamP; varying vec3 vG; varying float vTip;`,
    vertex: /* glsl */`
      vec2 gp = cell + position.xz; vec4 fd = texture2D(uField, (gp/uFieldSize)*(320./321.)+.5); float dist = distance(gp, uCamP.xz);
      float keep = 1. - smoothstep(.25,.7, fd.g + (aux.w-.5)*.35); keep *= step(aux.z, 1.02 - dist/uR); keep *= smoothstep(.15,.45, fd.a + aux.w*.2); keep *= 1.-step(abs(gp.x-2.),2.1)*step(abs(gp.y+56.2),2.1);   // the passage behind the waterfall
     
      float clump = vnoise(gp*.55); keep *= smoothstep(.12,.4, clump+aux.w*.35);
      float hgt = (.16 + .30*aux.w*clump + .16*clump) * keep; float wid = (.0075+.006*aux.w)*(1.+dist*.075)*step(.01,keep);
      float ca = cos(aux.y), sa = sin(aux.y), tt = position.y; vec2 bendD = vec2(-sa,ca)*(.35+.5*aux.w)*hgt*tt*tt;
      vec3 bw = vec3(gp.x + ca*aux.x*wid + bendD.x, fd.r - .02 + hgt*tt*(1.-.18*tt), gp.y + sa*aux.x*wid + bendD.y);
      float gust = vnoise(gp*.09+uTime*vec2(.5,.3)); vec2 wv = vec2(sin(uTime*1.9+gp.x*.5+gust*4.), cos(uTime*1.6+gp.y*.5))*.07*(.4+gust*1.4)*tt*tt;
      vec3 dp = bw-uPlayer; float pr = length(dp); wv += dp.xz/max(pr,.05)*.22*smoothstep(1.1,.1,pr)*tt; float ring = abs(length(bw-uWave.xyz)-uWave.w); wv += normalize(gp-uWave.xz+.001)*.3*smoothstep(2.5,0.,ring)*step(0.,uWave.w)*tt;
      bw.xz += wv*uWind; transformed = bw; transformedNormal = normalize((viewMatrix*vec4(normalize(vec3(ca*aux.x*.55 - bendD.x*1.2, 1., sa*aux.x*.55 - bendD.y*1.2)),0.)).xyz); vNormal = transformedNormal;
      float hue = vnoise(gp*.21+9.); vG = mix(vec3(.040,.085,.018), mix(vec3(.17,.29,.055), vec3(.29,.34,.085), hue*.7+aux.w*.3), smoothstep(-.1,1.,tt)) * mix(.4,1.,fd.a) * (.82+.18*abs(aux.x)); vG = mix(vG, vec3(.36,.33,.13), step(.9,aux.w)*tt*.7); vTip = tt;`,
    pars: 'varying vec3 vG; varying float vTip;', color: 'diffuseColor.rgb = vG;', snow: .55 });
  const orig = m.onBeforeCompile; m.onBeforeCompile = s => { orig(s); s.fragmentShader = s.fragmentShader.replace(/if \(cd < [^;]*discard;/, ''); };
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; mesh.receiveShadow = true; scene.add(mesh);
  const fr = new THREE.Frustum(), M = new THREE.Matrix4(), sp = new THREE.Sphere(new THREE.Vector3(), 6.5);
  return { mesh, uR, update(cam) { uCamP.value.copy(cam.position); fr.setFromProjectionMatrix(M.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); const R = uR.value; let n = 0; const cx = Math.floor(cam.position.x / CS), cz = Math.floor(cam.position.z / CS), k = Math.ceil(R / CS);
    for (let i = -k; i <= k; i++) for (let j = -k; j <= k; j++) { const x = (cx + i) * CS, z = (cz + j) * CS; sp.center.set(x + 4, sample(x + 4, z + 4), z + 4); if (Math.hypot(sp.center.x - cam.position.x, sp.center.z - cam.position.z) > R + 6 || !fr.intersectsSphere(sp) || n >= 600) continue; cells.setXY(n++, x, z); }
    g.instanceCount = n; cells.needsUpdate = true; } };
}

function makeWater(scene, layout, sample) {
  const LV = -.65, ribbon = (st, lv, hw, drop) => { const pos = [], uv = [], idx = []; let L = 0;
  st.forEach(([x, z], i) => { const a = st[Math.max(i - 1, 0)], b = st[Math.min(i + 1, st.length - 1)], tx = b[0] - a[0], tz = b[1] - a[1], l = Math.hypot(tx, tz); if (i) L += Math.hypot(x - st[i - 1][0], z - st[i - 1][1]);
    for (const s of [-1, 1]) { pos.push(x - tz / l * hw * s, lv - L * drop, z + tx / l * hw * s); uv.push(s, L); } if (i) { const k = i * 2; idx.push(k - 2, k - 1, k, k - 1, k + 1, k); } });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals(); return g; }, g = ribbon(layout.stream, LV, 4.2, .0012);
  const [px, pz, pr] = layout.pool;
  const mk = pool => patch(new THREE.MeshStandardMaterial({ transparent: true, roughness: .08, metalness: 0, side: THREE.DoubleSide, color: 0x16302c }), { key: 'water' + pool, uniforms: { uFall: { value: new THREE.Vector2(px, layout.objects.cliff_b[0][2] + 2.6) } },
    vertexPars: 'varying vec2 vUvW;', vertex: 'vUvW = uv;', pars: 'varying vec2 vUvW; uniform vec2 uFall; float gW;',
    color: /* glsl */`
      float dep = vWPos.y - texture2D(uField, vWPos.xz/uFieldSize*(320./321.)+.5).r; if (dep < -.02) discard;
      ${pool ? 'float fd = length(vWPos.xz-uFall); vec2 fl = vec2(fd*.9 - uTime*1.6, atan(vWPos.x-uFall.x, vWPos.z-uFall.y)*3.);' : 'float fd = 99.; vec2 fl = vec2(vUvW.x*2.6, vUvW.y*.8 - uTime*1.1);'}
      float n1 = vnoise(fl*vec2(1.6,1.)+vnoise(fl*2.)*1.2), n2 = vnoise(fl*vec2(4.,2.2)+uTime*.3);
      float foam = smoothstep(.22,.05,dep)*smoothstep(.48,.85,n1*.6+n2*.6)*.6 + smoothstep(.70,.9,n1*.55+n2*.5)*.3 + smoothstep(3.6,.4,fd+n1*1.6)*.9;
      gW = clamp(foam,0.,1.); vec3 deep = mix(vec3(.10,.17,.11), vec3(.012,.07,.07), smoothstep(0.,1.,dep));
      diffuseColor.rgb = mix(deep, vec3(.75,.86,.84), gW); diffuseColor.a = mix(mix(.25,.86,smoothstep(0.,.8,dep)), 1., gW) * smoothstep(-.01,.22,dep);`,
    emissive: /* glsl */`
      vec3 Vd = normalize(vWPos-cameraPosition); vec3 Nw = normalize(vec3((vnoise(fl*3.)-vnoise(fl*3.+.35))*.55, 1., (vnoise(fl*3.+7.)-vnoise(fl*3.+7.35))*.55));
      Nw = normalize(Nw + ripples(vWPos.xz*2.2)*uRain); vec3 R = reflect(Vd,Nw); float fr = .03+.97*pow(1.-max(dot(-Vd,Nw),0.),5.); float sky = vnoise(R.xz/(R.y+.25)*2.2+vWPos.xz*.1);
      vec3 refl = mix(vec3(.02,.07,.04), vec3(.42,.62,.56), smoothstep(.45,.8,sky)*smoothstep(-.1,.7,R.y)) + vec3(1.,.8,.5)*pow(max(dot(R,uSunDir),0.),60.)*2.;
      outgoingLight = mix(outgoingLight, refl*mix(vec3(1.), vec3(.62,.68,.72), uCloud) + uFlash*.3, fr*(1.-gW)); diffuseColor.a = max(diffuseColor.a, fr*.9*smoothstep(0.,.2,dep));` });
  const wm = mk(false), a = new THREE.Mesh(g, wm), br = new THREE.Mesh(ribbon(layout.brook, layout.brookY, 3, 0), wm); const pg = new THREE.CircleGeometry(pr + 1.5, 48).rotateX(-Math.PI / 2); const b = new THREE.Mesh(pg, mk(true)); b.position.set(px, LV + .01, pz);
  [a, b, br].forEach(m => { m.receiveShadow = true; scene.add(m); });
  // waterfall sheet
  const cb = layout.objects.cliff_b[0], H = cb[1] + 5.95 - LV, fg = new THREE.PlaneGeometry(2.9, 1, 14, 30), fp = fg.attributes.position;
  for (let i = 0; i < fp.count; i++) { const t = .5 - fp.getY(i), x = fp.getX(i); fp.setXYZ(i, x * (1 + .15 * t), LV + H * (1 - t * t * .8 - t * .2), 1.2 * Math.sqrt(t) - Math.cos(x * .9) * .15); }
  fg.computeVertexNormals();
  const uPart = { value: 0 };   // 1: the curtain is drawn aside in front of the secret door
  const fm = patch(new THREE.MeshLambertMaterial({ transparent: true, side: THREE.DoubleSide }), { key: 'fall', uniforms: { uPart }, vertexPars: 'varying vec2 vUvW;', vertex: 'vUvW = uv;', pars: 'varying vec2 vUvW; uniform float uPart; float lip;',
    color: `float y = 1.-vUvW.y; float t1 = vnoise(vec2(vUvW.x*16., y*3.2-uTime*2.4)), t2 = vnoise(vec2(vUvW.x*38., y*6.-uTime*3.7)); float e = smoothstep(0.,.16,vUvW.x+t1*.08)*smoothstep(1.,.84,vUvW.x-t1*.08);
      diffuseColor = vec4(mix(vec3(.30,.50,.50), vec3(.95,1.,.98), smoothstep(.3,.8,t1*.6+t2*.5)), e*mix(.55,1.,smoothstep(.25,.7,t1*.6+t2*.45)+y*.2)); float gp = uPart*.345*smoothstep(.40,.62,y)+(t1-.5)*.05*uPart*smoothstep(.42,.55,y)-step(uPart,.001)-.02*smoothstep(.46,.42,y), gx = abs(vUvW.x-.5)-gp; lip = uPart*smoothstep(.10,.0,gx)*smoothstep(.40,.55,y); if (diffuseColor.a < .3 || gx < 0.) discard; diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.), lip*.5);`, emissive: 'outgoingLight += diffuseColor.rgb*.10;' });
  fm.userData.uPart = uPart; const fall = new THREE.Mesh(fg, fm); fall.position.set(cb[0], 0, cb[2] + 1.35); scene.add(fall);
  const bk = layout.brook, bl = layout.brookY;
  /** water height at a point, -99 on dry land */
  const at = (x, z) => { const g = sample(x, z); if (z < -56.5) { if (g < bl && g > bl - 1.6) for (const [a, c] of bk) if (Math.hypot(x - a, z - c) < 3.4) return bl; return -99; } return g < LV ? LV : -99; };
  return { level: LV, fall, at };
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
  return { mat: m, meshes: [pts, bpts], burst(at, n, speed, life, col) { for (let i = 0; i < n; i++, head = (head + 1) % bn) { at.toArray(bp, head * 3); const a = Math.random() * 6.283, y = Math.random() * 1.6 - .4, q = speed * (.3 + Math.random()); bv.set([Math.cos(a) * q, y * q, Math.sin(a) * q], head * 3); bt.set([U.uTime.value, life * (.5 + Math.random() * .8)], head * 2); bc.set(col, head * 3); } for (const k in bg.attributes) bg.attributes[k].needsUpdate = true; } };
}
function makeLeaves(scene) {
  const n = 90, g = new THREE.InstancedBufferGeometry(), b = new THREE.PlaneGeometry(.13, .2, 1, 2); g.index = b.index; g.attributes = { ...b.attributes }; const s = new Float32Array(n * 4).map(() => Math.random()); g.setAttribute('s', new THREE.InstancedBufferAttribute(s, 4));
  const uC = { value: new THREE.Vector3() };
  const m = patch(new THREE.MeshLambertMaterial({ side: THREE.DoubleSide }), { leaf: 1, key: 'fallleaf', uniforms: { uC }, vertexPars: 'attribute vec4 s; uniform vec3 uC; varying vec2 vQ; varying float vS;', pars: 'varying vec2 vQ; varying float vS;',
    vertex: `vQ = uv*2.-1.; vS = s.w; float T = uTime*(.5+s.w*.4); float a = T*2.+s.x*40., b2 = T*1.4+s.y*50.; vec3 q = position; q.z += abs(q.x)*.4; q.yz = mat2(cos(a),sin(a),-sin(a),cos(a))*q.yz; q.xz = mat2(cos(b2),sin(b2),-sin(b2),cos(b2))*q.xz;
      vec3 B = vec3(34.,14.,34.); vec3 w = s.xyz*B + vec3(sin(T*1.1+s.x*9.)*1.3+uTime*.35, -uTime*(.45+s.w*.3), cos(T*.9+s.z*9.)*1.3); vec3 wl = mod(w-uC+B*.5,B)-B*.5; transformed = q*smoothstep(1.6,3.2,length(wl)) + wl + uC;`,
    color: `if (abs(vQ.x) > (1.-vQ.y*vQ.y)*.8) discard; diffuseColor.rgb = mix(vec3(.42,.40,.06), vec3(.55,.20,.05), vS);` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; scene.add(mesh); return { uC, mesh };
}
function makeSky(scene) {
  const m = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { uSunDir: U.uSunDir, uGlow: { value: 0 }, uCloud: U.uCloud, uFlash: U.uFlash, uFogCol: U.uFogCol, uTime: U.uTime },
    vertexShader: 'varying vec3 d; void main(){ d = position; vec4 p = projectionMatrix*mat4(mat3(viewMatrix))*vec4(position,1.); gl_Position = p.xyww; }',
    fragmentShader: `varying vec3 d; uniform vec3 uSunDir, uFogCol; uniform float uGlow, uCloud, uFlash, uTime; float h(vec2 p){ p=fract(p*vec2(123.34,345.45)); p+=dot(p,p+34.345); return fract(p.x*p.y);} float n(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);} void main(){ vec3 v = normalize(d); float mu = max(dot(v,uSunDir),0.); vec3 c = mix(vec3(.30,.50,.44), vec3(.10,.27,.33), smoothstep(0.,.75,v.y)); c = mix(c, vec3(1.,.86,.55), pow(mu,5.)*(.65+.2*uGlow)); c += vec3(1.,.8,.5)*pow(mu,90.)*2.5; c *= 1.05+.35*uGlow; vec2 q = v.xz/(max(v.y,.0)+.18)*1.4 + uTime*.02; float cl = n(q)*.5+n(q*2.1+3.)*.28+n(q*4.3+9.)*.15+n(q*9.)*.07; vec3 cc = uFogCol*(1.1+1.5*smoothstep(.3,.8,cl)) + vec3(.5,.42,.3)*pow(mu,6.)*(1.-uCloud*.7); c = mix(c, cc, clamp(uCloud*1.15*mix(smoothstep(.2,.6,cl+uCloud*.5),1.,uCloud*uCloud),0.,1.)); c += uFlash*vec3(.55,.6,.8)*(.4+cl); gl_FragColor = vec4(c,1.); }` });
  const s = new THREE.Mesh(new THREE.SphereGeometry(10, 24, 16), m); s.frustumCulled = false; s.renderOrder = -10; scene.add(s); return s;
}

function makeSmoke(scene, at) {   // slow wood smoke above the chimney
  const n = 26, g = new THREE.InstancedBufferGeometry(), b = new THREE.PlaneGeometry(2, 2); g.index = b.index; g.setAttribute('position', b.attributes.position); g.setAttribute('s', new THREE.InstancedBufferAttribute(Float32Array.from({ length: n * 2 }, (_, i) => i % 2 ? Math.random() : (i / 2) / n), 2));
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { uTime: U.uTime, uWind: U.uWind, uFogCol: U.uFogCol, uAt: { value: at } }, vertexShader: `attribute vec2 s; uniform float uTime, uWind; uniform vec3 uAt; varying vec2 q; varying float vA; void main(){ float k = fract(s.x+uTime*.045); vec3 p = uAt + vec3(k*k*2.6*uWind+sin(k*9.+s.y*6.)*.25, k*7., k*k*1.5*uWind); vec4 mv = viewMatrix*vec4(p,1.); float a = s.y*6.283+k*2.; mv.xy += mat2(cos(a),sin(a),-sin(a),cos(a))*position.xy*(.22+k*1.3); q = position.xy; vA = smoothstep(0.,.08,k)*(1.-k)*(1.-k); gl_Position = projectionMatrix*mv; }`,
    fragmentShader: `uniform vec3 uFogCol; varying vec2 q; varying float vA; void main(){ float r = length(q); if(r>1.) discard; gl_FragColor = vec4(mix(vec3(.42,.45,.46), uFogCol*1.6, .35), pow(1.-r,1.5)*vA*.30); }` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; scene.add(mesh); return mesh;
}

function makeFire(scene, at) {   // flames in the hearth: upright cards that turn toward the camera
  const n = 5, g = new THREE.InstancedBufferGeometry(), b = new THREE.PlaneGeometry(1, 1); g.index = b.index; g.setAttribute('position', b.attributes.position); g.setAttribute('uv', b.attributes.uv); g.setAttribute('s', new THREE.InstancedBufferAttribute(new Float32Array([0, 0, .52, .82, -.17, .05, .36, .58, .18, .04, .38, .62, -.08, -.09, .34, .46, .1, .1, .3, .42]), 4));
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { uTime: U.uTime, uAt: { value: at } },
    vertexShader: `attribute vec4 s; uniform vec3 uAt; varying vec2 q; varying float vS; void main(){ q = vec2(uv.x*2.-1., uv.y); vS = s.x*17.+s.w*9.; vec3 r = normalize(vec3(viewMatrix[0][0], 0., viewMatrix[2][0])); vec3 p = uAt + vec3(s.x, -.12, s.y) + r*position.x*s.z + vec3(0., uv.y*s.w, 0.); gl_Position = projectionMatrix*viewMatrix*vec4(p,1.); }`,
    fragmentShader: `uniform float uTime; varying vec2 q; varying float vS;
      float h(vec2 p){ p = fract(p*vec2(123.34,345.45)); p += dot(p,p+34.345); return fract(p.x*p.y); } float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y); }
      void main(){ float t = uTime*1.9+vS, y = q.y, w = n(vec2(q.x*2.2+vS, y*2.6-t))*.65 + n(vec2(q.x*5.+vS, y*6.-t*1.7))*.35; float x = q.x + (w-.5)*.9*y; float body = 1. - abs(x)/max(.04, .78*(1.-y)*smoothstep(-.12,.22,y)); float f = smoothstep(.0,.75, body - y*.35*w); float a = f*smoothstep(1.,.6,y)*smoothstep(0.,.06,y);
        gl_FragColor = vec4(mix(vec3(1.1,.20,.01), vec3(1.7,.78,.10), smoothstep(.3,1.,f)*(1.-y*.6))*a, a); }` });
  const mesh = new THREE.Mesh(g, m); mesh.frustumCulled = false; scene.add(mesh); return mesh;
}
