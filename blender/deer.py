"""Doe (biche)  ->  public/models/deer.glb + blender/deer.blend
Run: Blender -b --factory-startup -P blender/deer.py      Previews: blender/deer_preview.py
deer_shape.py = implicit body and parametric parts, deer_paint.py = coat and hair length, deer_anim.py = skeleton, gaits and clips.
"""
import bpy, bmesh, os, sys, time
import numpy as np
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openvdb
import deer_shape as S, deer_paint as K, deer_anim as M
from mathutils import Matrix

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); GLB = os.path.join(ROOT, 'public/models/deer.glb'); BLEND = os.path.join(ROOT, 'blender/deer.blend')
TONE = np.array([.692, .541, .390], np.float32)       # mean albedo of the coat, the game's shader is tuned on it
TRIS = 18900; TEX = 2048; T0 = time.time()
log = lambda *a: print(f'[deer {time.time() - T0:5.1f}s]', *a)
B3 = lambda V: np.stack([V[..., 0], -V[..., 1], V[..., 2]], -1)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene


def newobj(name, V, F):
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(V).tolist(), [], [tuple(map(int, f)) for f in F]); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o


def active(o):
    for x in bpy.context.selected_objects: x.select_set(False)
    bpy.context.view_layer.objects.active = o; o.select_set(True)


def meshdata(me):
    V = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', V); return V.reshape(-1, 3), [tuple(p.vertices) for p in me.polygons]


# ------------------------------------------------------------------ parametric parts first: they set what is left for the body
parts = []                                                                       # V, F, N, part id, ear uv
def part(V, F, N, pid, euv=None):
    if pid == K.LIDS: F = [f[::-1] for f in F] if sum(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]]) @ N[list(f)].sum(0) for f in F) > 0 else F
    else: F = [(f if np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]]) @ N[list(f)].sum(0) < 0 else f[::-1]) for f in F]          # author space is mirrored -> clockwise here
    parts.append((V, F, N, pid, np.zeros((len(V), 3)) if euv is None else euv))


D = S.volume(); log('field', D.shape)
part(*S.eyeball(), K.EYEBALL); part(*S.eyelid()[:3], K.LIDS); part(*S.lidshell(), K.SHELL); e = S.ear(); part(*e[:3], K.EAR, e[3]); part(*S.nosepad(), K.NOSE)
fc, hc = M.FRONT['hoof'], M.HIND['hhoof']
for c in (fc, hc):
    for sx in (1, -1): part(*S.toe(c[:2], sx), K.HOOF)
for c in (np.array([fc[0], fc[1] - .103, .150]), np.array([hc[0], hc[1] - .107, .150])):
    for sx in (-.021, .021): part(*S.dewclaw(S.project((c + [sx, 0, 0])[None], 12, -.003)[0]), K.HOOF)
ntri = sum(len(f) - 2 for p in parts for f in p[1])

# ------------------------------------------------------------------ body: iso surface, left half, weighted decimation, projection
g = openvdb.FloatGrid(1.); g.copyFromArray(D); P, _, Q = g.convertToPolygons(0., 0.); P = P * S.HV + S.LO
o = newobj('half', B3(P), Q); bm = bmesh.new(); bm.from_mesh(o.data)
bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True, dist=1e-4)
bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free(); V, F = meshdata(o.data); log('iso half', len(F), 'tris')
target = (TRIS - 2 * ntri) // 2
A3 = V * [1, -1, 1]; t, v = S.head_uv(A3); w = .30 + .35 * S.sstep(1.35, 1.1, A3[:, 2]) + .6 * S.sstep(-.05, .1, t) * (A3[:, 2] > 2.05); w += .8 * S.sstep(.16, .09, np.linalg.norm(A3 - S.EYE, axis=1)) + .4 * S.sstep(.12, .05, np.linalg.norm(A3 - S.head_pt(.04, .98, 0), axis=1))
vg = o.vertex_groups.new(name='w')
for k in range(21): vg.add(np.flatnonzero(np.round(np.clip(w, 0, 1.6) / 1.6 * 20) == k).tolist(), k / 20, 'REPLACE')
active(o); md = o.modifiers.new('d', 'DECIMATE'); md.ratio = target / len(F); md.vertex_group = 'w'; md.invert_vertex_group = True; md.vertex_group_factor = .9; md.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier='d')
V, F = meshdata(o.data); mid = np.abs(V[:, 0]) < 2e-3; A3 = V * [1, -1, 1]; A3 = S.project(A3, 4); A3[mid, 0] = 0; N = S.grad(A3); N[mid, 0] = 0; N = S.unit(N); bpy.data.objects.remove(o)
hid = S.hidden(A3); F = [q for q in F if not mid[list(q)].all() and not hid[list(q)].all()]; fa = np.array(F); fl = (np.cross(A3[fa[:, 1]] - A3[fa[:, 0]], A3[fa[:, 2]] - A3[fa[:, 0]]) * N[fa].sum(1)).sum(1) > 0; print('  body faces turned:', fl.sum()); F = [q[::-1] if k else q for q, k in zip(F, fl)]
use = np.unique(np.concatenate([np.array(q) for q in F])); re_ = np.zeros(len(A3), int); re_[use] = np.arange(len(use)); F = [tuple(int(re_[i]) for i in q) for q in F]; A3, N, mid = A3[use], N[use], mid[use]      # drop the vertices left alone by the cut
parts.insert(0, (A3, F, N, K.BODY, np.zeros((len(A3), 3)))); log('body', len(F), 'tris, target', target)

off = np.cumsum([0] + [len(p[0]) for p in parts]); V = np.concatenate([p[0] for p in parts]); N = np.concatenate([p[2] for p in parts]); F = [tuple(int(i) + off[k] for i in f) for k, p in enumerate(parts) for f in p[1]]
PID = np.concatenate([np.full(len(p[0]), p[3]) for p in parts]); EUV = np.concatenate([p[4] for p in parts]); FID = np.concatenate([np.full(len(p[1]), p[3]) for p in parts]); PK = np.concatenate([np.full(len(p[1]), k) for k, p in enumerate(parts)])

# ------------------------------------------------------------------ atlas: charts by anatomy
C = np.array([V[list(f)].mean(0) for f in F]); x, f, z = C.T; t, v = S.head_uv(C); lab = PK * 10
b = FID == K.BODY; legax = np.where(f > .3, .150, .160); out = (x > legax).astype(int)
lab[b & (z < 1.22) & (f > .3)] = 1; lab[b & (z < 1.20) & (f < -.2)] = 3; l = np.isin(lab, (1, 3)); lab[l] += out[l]; lab[b & (t > .02) & (z > 2.1) & (np.abs(v) < .3)] = 5
E = {}
for i, q in enumerate(F):
    for a, c in zip(q, q[1:] + q[:1]): E.setdefault((min(a, c), max(a, c)), []).append(i)
nb = [[] for _ in F]
for e in E.values():
    if len(e) == 2: nb[e[0]].append(e[1]); nb[e[1]].append(e[0])
for _ in range(6):                                                               # tidy the chart borders
    L2 = lab.copy()
    for i in np.flatnonzero(b):
        k = [lab[j] for j in nb[i]]
        for u in set(k):
            if u != lab[i] and k.count(u) >= 2: L2[i] = u
    lab = L2
earin = np.array([EUV[list(q), 2].mean() for q in F]); lab[FID == K.EAR] += (earin[FID == K.EAR] > .6)
o = newobj('half', B3(V), F); me = o.data; seam = np.zeros(len(me.edges), bool); ek = {tuple(sorted(e.vertices)): e.index for e in me.edges}
for e, fs in E.items():
    if len(fs) == 2 and lab[fs[0]] != lab[fs[1]]: seam[ek[e]] = True
for k, p in enumerate(parts):                                                    # vertical cut and sole ring on the hooves
    if p[3] == K.HOOF:
        o0 = off[k]
        if len(p[0]) == 61: ring = [(o0 + i * 12 + 6, o0 + (i + 1) * 12 + 6) for i in range(4)] + [(o0 + 48 + j, o0 + 48 + (j + 1) % 12) for j in range(12)]
        else: ring = [(o0, o0 + 1), (o0 + 1, o0 + 9), (o0 + 9, o0 + 17), (o0 + 17, o0 + 25)]
        for a, c in ring: seam[ek[(min(a, c), max(a, c))]] = True
me.edges.foreach_set('use_seam', seam); active(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.002); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode='OBJECT')
def getuv(): r = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get('uv', r); return r.reshape(-1, 2)
UV = getuv(); LF = np.repeat(np.arange(len(F)), [len(q) for q in F])
gain = np.where(lab == 5, 1.9, 1.) * np.where(np.isin(lab, (1, 2, 3, 4)), 1.05, 1.) * np.select([FID == k for k in (K.EYEBALL, K.LIDS, K.SHELL, K.EAR, K.HOOF, K.NOSE)], [3.2, 2.6, 1.2, 1.35, .9, 2.4], 1.); UV *= gain[LF][:, None]
me.uv_layers[0].data.foreach_set('uv', UV.ravel()); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True, scale=True, margin=.0035, margin_method='FRACTION', shape_method='CONCAVE'); bpy.ops.object.mode_set(mode='OBJECT')
UV = getuv(); assert UV.min() >= -1e-3 and UV.max() <= 1.001, (UV.min(), UV.max()); log('uv charts', len(set(lab)))

# ------------------------------------------------------------------ texture: rasterise rest position / normal, evaluate the coat, dilate
pos = np.zeros((TEX, TEX, 3), np.float32); nor = np.zeros_like(pos); euv = np.zeros_like(pos); pid = np.full((TEX, TEX), -1, np.int8); ls = np.r_[0, np.cumsum([len(q) for q in F])]
for i, q in enumerate(F):
    for k in range(1, len(q) - 1):
        ix = [q[0], q[k], q[k + 1]]; p = UV[[ls[i], ls[i] + k, ls[i] + k + 1]] * TEX - .5; lo = np.maximum(np.floor(p.min(0)).astype(int) - 1, 0); hi = np.minimum(np.ceil(p.max(0)).astype(int) + 2, TEX)
        d = (p[1, 0] - p[0, 0]) * (p[2, 1] - p[0, 1]) - (p[2, 0] - p[0, 0]) * (p[1, 1] - p[0, 1])
        if abs(d) < 1e-9: continue
        X, Y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1])); b1 = ((X - p[0, 0]) * (p[2, 1] - p[0, 1]) - (p[2, 0] - p[0, 0]) * (Y - p[0, 1])) / d; b2 = ((p[1, 0] - p[0, 0]) * (Y - p[0, 1]) - (X - p[0, 0]) * (p[1, 1] - p[0, 1])) / d
        eps = 1.0 / max(np.sqrt(abs(d)), 1); m = (b1 > -eps) & (b2 > -eps) & (b1 + b2 < 1 + eps)
        if not m.any(): continue
        W = np.stack([1 - b1 - b2, b1, b2], -1)[m]; yy, xx = Y[m], X[m]; pos[yy, xx] = W @ V[ix]; nor[yy, xx] = W @ N[ix]; euv[yy, xx] = W @ EUV[ix]; pid[yy, xx] = FID[i]
m = pid >= 0; log(f'raster: {m.mean():.0%} of the atlas used'); img = np.zeros((TEX, TEX, 3), np.float32); PP = pos[m]; NN = S.unit(nor[m]); col = np.empty_like(PP); pp = pid[m]; ee = euv[m]
for a in range(0, len(PP), 400000): s = slice(a, a + 400000); col[s] = K.paint(PP[s], NN[s], pp[s], ee[s])

a3 = np.array([np.linalg.norm(np.cross(V[q[1]] - V[q[0]], V[q[-1]] - V[q[0]])) for q in F]) * (FID != K.EYEBALL) * (FID != K.NOSE); uvc = np.array([UV[ls[i]:ls[i + 1]].mean(0) for i in range(len(F))]); ix = np.clip((uvc * TEX).astype(int), 0, TEX - 1); img[m] = col
mean = (img[ix[:, 1], ix[:, 0]] * a3[:, None]).sum(0) / a3.sum(); log('mean albedo', mean.round(3), '->', TONE); col = np.where(np.isin(pp, (K.EYEBALL, K.NOSE))[:, None], col, np.clip(col * TONE / mean, 0, 1)); img[m] = col; log('coat painted')
def fill(I, W):
    """push-pull hole filling"""
    if len(I) <= 4: return np.broadcast_to(I.sum((0, 1)) / max(W.sum(), 1e-6), I.shape)
    h = len(I) // 2; i2 = I.reshape(h, 2, h, 2, 3).sum((1, 3)); w2 = W.reshape(h, 2, h, 2).sum((1, 3)); k = np.minimum(w2, 1) / np.maximum(w2, 1e-9); lowr = fill(i2 * k[..., None], w2 * k); return I + np.repeat(np.repeat(lowr, 2, 0), 2, 1) * (1 - W)[..., None]
img = fill(img * m[..., None], m.astype(np.float32)); im = bpy.data.images.new('deer_albedo', TEX, TEX, alpha=False); im.pixels.foreach_set(np.concatenate([img, np.ones((TEX, TEX, 1), np.float32)], -1).astype(np.float32).ravel()); im.update(); im.pack()

# ------------------------------------------------------------------ weights (left side), from anatomical capsules
BN = M.bones(); names = list(BN); bi = {n: i for i, n in enumerate(names)}; NB = len(names)
RADII = dict(hips=.33, spine1=.33, spine2=.36, chest=.38, neck1=.24, neck2=.15, neck3=.115, head=.11, tail1=.045, tail2=.03, scapula=.115, humerus=.12, radius=.062, cannon=.036, pastern=.036, hoof=.05, femur=.215, tibia=.088, hock=.036, hpastern=.036, hhoof=.05)
def segd(P, a, b): d = b - a; k = np.clip((P - a) @ d / (d @ d), 0, 1); return np.linalg.norm(P - a - k[:, None] * d, axis=1)
DS = np.full((len(V), NB), 9.)
for n, (a, c, p) in BN.items():
    r = RADII.get(n.split('_')[0])
    if r: DS[:, bi[n]] = segd(V, a, c) - r
x, f, z = V.T; t, v = S.head_uv(V); body = PID == K.BODY
for n in names:                                                                   # keep limbs and tail local
    if n[:-2] in M.FRONT: DS[:, bi[n]] += .5 * S.sstep(.45, .20, f)
    if n[:-2] in M.HIND: DS[:, bi[n]] += .5 * S.sstep(-.35, -.05, f)
    if n[-2:] == '_R': DS[:, bi[n]] += .08
    if n.startswith('tail'): DS[:, bi[n]] += .4 * S.sstep(-.94, -.88, f)
DS[:, bi['radius_L']] += .35 * S.sstep(.09, .17, np.abs(f - .665)) * S.sstep(1.12, 1.24, z); DS[:, bi['humerus_L']] += .30 * S.sstep(1.46, 1.30, z) * S.sstep(.74, .86, f)      # the brisket stays with the chest
soft = .018 + .062 * S.sstep(1.20, 1.55, z); soft = np.where((f < -.95) & (np.abs(x) < .08), .02, soft); W = np.exp(-(DS - DS.min(1, keepdims=True)) / soft[:, None])
lat = S.sstep(.02, .15, np.abs(x)) + S.sstep(1.12, .98, z); lat = np.minimum(lat, 1); spl = np.array([n[:-2] in ('scapula', 'humerus', 'radius', 'femur', 'tibia') for n in names]); W[:, spl] *= np.where(body, lat, 1)[:, None]      # sternum and groin follow the trunk only
W += 1e-6 * (np.arange(NB) == bi['chest']) * (f > 0)[:, None] + 1e-6 * (np.arange(NB) == bi['hips']) * (f <= 0)[:, None]
hw = S.headmask(V, -.12, .16); nk = np.zeros(NB); nk[bi['head']] = 1; W[:, bi['head']] *= hw; W /= np.maximum(W.sum(1, keepdims=True), 1e-9); W = W * (1 - hw[:, None]) + nk * hw[:, None]
adj = [set() for _ in V]
for q in F:
    for a, c in zip(q, q[1:] + q[:1]): adj[a].add(c); adj[c].add(a)
src = np.array([i for i, a in enumerate(adj) for _ in a]); dst = np.array([j for a in adj for j in a]); deg = np.bincount(src, minlength=len(V))[:, None]
midv = body & (np.abs(x) < 1e-6); swap = [bi[n[:-1] + ('R' if n[-1] == 'L' else 'L')] if n[-2:] in ('_L', '_R') else bi[n] for n in names]
sm = (.10 + .55 * S.sstep(.98, 1.28, z) * (1 - .6 * S.sstep(.0, .3, t) * (z > 2.1)))[:, None]                      # diffusion along the mesh graph, so weights never jump between unconnected areas
for _ in range(70):
    acc = np.zeros_like(W); np.add.at(acc, src, W[dst]); acc[midv] = (acc[midv] + acc[midv][:, swap]) / 2; W[midv] = (W[midv] + W[midv][:, swap]) / 2       # the other half is seen through the mirror
    W = np.where(body[:, None], W * (1 - sm) + acc / np.maximum(deg, 1) * sm, W)
ml = -.024 - .032 * S.sstep(.98, .72, t); jw = S.sstep(.20, .42, t) * S.sstep(ml + .006, ml - .026, v) * body * S.headmask(V, .1, .2); W *= (1 - jw)[:, None]; W[:, bi['jaw']] += jw
def rigid(m, n): W[m] = 0; W[m, bi[n]] = 1
rigid(np.isin(PID, (K.EYEBALL, K.LIDS, K.NOSE)), 'head'); rigid(PID == K.SHELL, 'lid_L'); m = PID == K.EAR; s = EUV[m, 0]; W[m] = 0; a = S.sstep(.0, .16, s); c = S.sstep(.32, .68, s); W[m, bi['head']] = 1 - a; W[m, bi['ear_L']] = a * (1 - c); W[m, bi['eartip_L']] = a * c
er = S.sstep(.085, .035, segd(V, S.EAR_B, S.EAR_B + S.EAR_A * .1)) * .5 * body; W *= (1 - er)[:, None]; W[:, bi['ear_L']] += er
for k, p in enumerate(parts):
    if p[3] == K.HOOF: q = np.zeros(len(V), bool); q[off[k]:off[k + 1]] = True; fr = p[0][:, 1].mean() > 0; rigid(q, ('' if fr else 'h') + ('hoof_L' if len(p[0]) == 61 else 'pastern_L'))

# ------------------------------------------------------------------ mirror, occlusion, hair length, final mesh
AO = S.occlusion(V, N); AO = .46 + .54 * np.clip(AO * 1.12, 0, 1) ** .85; AO *= .90 + .10 * S.sstep(.0, .5, z); m = np.isin(PID, (K.EYEBALL, K.SHELL, K.NOSE)); AO[m] = np.maximum(AO[m], .92)
m = PID == K.EAR; AO[m] = np.where(EUV[m, 2] > .5, .62 + .38 * S.sstep(.0, .55, EUV[m, 0]), .9)
FUR = K.furlen(V, N, PID, EUV)
mid = np.isin(PID, (K.BODY, K.NOSE)) & (np.abs(V[:, 0]) < 1e-6); rmap = np.where(mid, np.arange(len(V)), 0); k = np.flatnonzero(~mid); rmap[k] = len(V) + np.arange(len(k)); mir = lambda A: A * [-1, 1, 1]
W[mid] = (W[mid] + W[mid][:, swap]) / 2
V2 = np.concatenate([V, mir(V[k])]); N2 = np.concatenate([N, mir(N[k])]); AO2 = np.r_[AO, AO[k]]; FUR2 = np.r_[FUR, FUR[k]]; W2 = np.concatenate([W, W[k][:, swap]]); F2 = list(F) + [tuple(int(rmap[i]) for i in q[::-1]) for q in F]; UV2 = np.concatenate([UV] + [UV[ls[i]:ls[i + 1]][::-1] for i in range(len(F))])
Wq = np.maximum(W2 - np.sort(W2, 1)[:, -5:-4] - .004, 0); Wq /= Wq.sum(1, keepdims=True)      # four influences without a jump: subtract the fifth instead of cutting it
bpy.data.objects.remove(o); o = newobj('deer', B3(V2), F2); me = o.data; me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); uvl = me.uv_layers.new(name='UVMap'); uvl.data.foreach_set('uv', UV2.astype(np.float32).ravel())
ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.stack([AO2, AO2 ** 1.06, AO2 ** 1.12, np.ones(len(AO2))], 1).astype(np.float32).ravel()); me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
me.attributes.new('_FUR', 'FLOAT', 'POINT').data.foreach_set('value', FUR2.astype(np.float32))
me.normals_split_custom_set_from_vertices(B3(S.unit(N2)).tolist()); log('mesh', len(V2), 'verts', sum(len(q) - 2 for q in F2), 'tris')
print('  invalid geometry fixed:', me.validate(verbose=True)); 
fn = np.empty(len(me.polygons) * 3, np.float32); me.polygons.foreach_get('normal', fn); fn = fn.reshape(-1, 3); vn = B3(N2); print('  flipped faces:', sum(fn[i] @ vn[list(q)].sum(0) < 0 for i, q in enumerate(F2)))
for nm, rough in (('fur_deer', .8), ('eye_deer', .12)):
    mt = bpy.data.materials.new(nm); mt.use_backface_culling = True; nt = mt.node_tree; bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = im; nt.links.new(tx.outputs[0], bs.inputs['Base Color']); bs.inputs['Roughness'].default_value = rough; bs.inputs['Metallic'].default_value = 0; me.materials.append(mt)
me.polygons.foreach_set('material_index', np.tile(np.isin(FID, (K.EYEBALL, K.NOSE)), 2).astype(np.int32)); me.update()

# ------------------------------------------------------------------ armature
arm = bpy.data.armatures.new('deer_rig'); rig = bpy.data.objects.new('deer_rig', arm); sc.collection.objects.link(rig); active(rig); bpy.ops.object.mode_set(mode='EDIT')
for n, (a, c, p) in BN.items():
    e = arm.edit_bones.new(n); e.head = B3(a); e.tail = B3(c); e.parent = arm.edit_bones[p] if p else None; e.use_deform = n != 'root'
bpy.ops.object.mode_set(mode='OBJECT'); o.parent = rig; o.modifiers.new('rig', 'ARMATURE').object = rig
for n in names:
    g = o.vertex_groups.new(name=n); w = Wq[:, bi[n]]
    for i in np.flatnonzero(w): g.add([int(i)], float(w[i]), 'REPLACE')
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
REST = {n: np.array(arm.bones[n].matrix_local)[:3, :3] for n in names}; CC = np.diag([1., -1., 1.]); sc.render.fps = 30; rig.animation_data_create()

# ------------------------------------------------------------------ clips
for name, (fn_, NF, stp) in M.CLIPS.items():
    act = bpy.data.actions.new(name); rig.animation_data.action = act; fr = np.arange(0, NF + 1, stp); q = {n: [] for n in names}; loc = []
    for k in fr:
        P_ = M.solve(fn_((k % NF) / NF), name)
        for n in names:
            R = CC @ P_[n][0] @ CC; p = BN[n][2]; Rp = CC @ P_[p][0] @ CC if p else np.eye(3); q[n].append(Matrix(REST[n].T @ Rp.T @ R @ REST[n]).to_quaternion())
        loc.append(REST['hips'].T @ B3(P_['hips'][1] - BN['hips'][0]))
    for n in names[1:]:
        Q_ = np.array(q[n])
        for i in range(1, len(Q_)):
            if Q_[i] @ Q_[i - 1] < 0: Q_[i] *= -1
        for ch, A_ in [('rotation_quaternion', Q_)] + ([('location', np.array(loc))] if n == 'hips' else []):
            for i in range(A_.shape[1]):
                c = act.fcurve_ensure_for_datablock(rig, f'pose.bones["{n}"].{ch}', index=i); c.keyframe_points.add(len(fr)); c.keyframe_points.foreach_set('co', np.stack([fr, A_[:, i]], 1).astype(np.float32).ravel()); c.keyframe_points.foreach_set('interpolation', [1] * len(fr)); c.update()
    rig.animation_data.action = None; tr = rig.animation_data.nla_tracks.new(); tr.name = name; st = tr.strips.new(name, 0, act); st.name = name; st.action_slot = act.slots[0]; tr.mute = True; log('clip', name, NF / 30, 's  ik miss', M.MISS.get(name))

assert np.isfinite(Wq).all() and np.isfinite(V2).all() and (Wq > 0).sum(1).max() <= 4
# ------------------------------------------------------------------ skin check: linear blend skinning in every clip, edge stretch
ED = np.array(sorted({(min(a, c), max(a, c)) for q in F2 for a, c in zip(q, q[1:] + q[:1])})); L0 = np.linalg.norm(V2[ED[:, 0]] - V2[ED[:, 1]], axis=1); big = L0 > .006
for name, (fn_, NF, stp) in M.CLIPS.items():
    worst = np.zeros(len(ED)); low = 9
    for k in range(0, NF, max(1, NF // 36)):
        P_ = M.solve(fn_(k / NF), name + '!'); X = sum(Wq[:, i:i + 1] * ((V2 - BN[n][0]) @ P_[n][0].T + P_[n][1]) for i, n in enumerate(names)); worst = np.maximum(worst, np.linalg.norm(X[ED[:, 0]] - X[ED[:, 1]], axis=1) / L0); low = min(low, X[:, 2].min())
    j = np.argsort(-worst * big)[:4]; print(f'  {name}: stretch max {(worst * big).max():.2f}, edges over 1.8: {((worst > 1.8) & big).sum()}, lowest point {low:.3f}', [(np.round(V2[ED[i, 0]], 2).tolist(), round(float(worst[i]), 2)) for i in j])

active(o); rig.select_set(True)
bpy.ops.export_scene.gltf(filepath=GLB, export_format='GLB', use_selection=True, export_yup=True, export_apply=False, export_attributes=True, export_vertex_color='ACTIVE', export_all_vertex_colors=False, export_image_format='WEBP', export_image_quality=88, export_tangents=False, export_skins=True, export_influence_nb=4,
                          export_animations=True, export_animation_mode='NLA_TRACKS', export_force_sampling=False, export_optimize_animation_size=True, export_def_bones=False, export_reset_pose_bones=True, export_cameras=False, export_lights=False)
sc.frame_end = 180; bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_as_mainfile(filepath=BLEND, compress=True)
log('done', os.path.getsize(GLB) // 1024, 'KB glb', os.path.getsize(BLEND) // 1024, 'KB blend')
