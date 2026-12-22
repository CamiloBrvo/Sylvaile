"""flowers.glb (contract v3) - run: Blender -b --factory-startup -P blender/flowers.py [-- only=poppy,daisy_a out=/tmp/x.glb]
only= builds a subset into out= (default: a temp file). Blender space: +Z up, front = -Y. Atlas: flowers_atlas.py. Previews: flowers_preview.py."""
import bpy, os, sys, math, json, struct, hashlib, tempfile
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import flowers_atlas as AT
PI = math.pi; TAU = 2 * PI; GA = PI * (3 - 5 ** .5); cos, sin, rad = math.cos, math.sin, math.radians
A_ = lambda *x: np.array(x, float)
lerp = lambda a, b, t: a + (b - a) * t
cl = lambda x, a=0., b=1.: np.clip(x, a, b)
def sst(a, b, x): t = cl((np.asarray(x, float) - a) / (b - a)); return t * t * (3 - 2 * t)
def lin(r, g, b): return A_(*[((c / 255 + .055) / 1.055) ** 2.4 for c in (r, g, b)])
def unit(v): v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def uvr(slot, u, v):                                    # u -1..1, v 0..1 (up) inside the slot, inset so neighbours never bleed in
    x0, y0, x1, y1 = AT.SLOTS[slot]; x0 += 2.5; y0 += 2.5; x1 -= 2.5; y1 -= 2.5; u = cl(u, -1, 1) * .5 + .5; v = cl(v)
    return np.stack(np.broadcast_arrays((x0 + u * (x1 - x0)) / AT.N, 1 - (y1 - v * (y1 - y0)) / AT.N), -1)
W3 = A_(1, 1, 1); UP = A_(0, 0, 1); D2 = lambda a: A_(cos(a), sin(a), 0)
def rnd3(r, k): return r.uniform(-k, k, 3)

class Mesh:
    """vertex soup with up to three poses (open, closed, mid)"""
    def __init__(s): s.p = []; s.c = []; s.m = []; s.t = []; s.k = []; s.w = []; s.nb = []; s.g = []; s.f = []; s.n = 0
    def add(s, P, uv, col, w, C=None, M=None, nb=None):
        P = np.asarray(P, float).reshape(-1, 3); n = len(P); b = s.n; bc = lambda x, d: np.broadcast_to(np.asarray(x, float), (n, d)).copy() if np.ndim(x) <= 1 and d > 1 and np.size(x) == d else np.asarray(x, float).reshape(n, d) if np.size(x) == n * d else np.full((n, d), float(x))
        s.p.append(P); s.c.append(P if C is None else np.asarray(C, float).reshape(-1, 3)); s.m.append(P if M is None else np.asarray(M, float).reshape(-1, 3))
        s.t.append(bc(uv, 2)); s.k.append(bc(col, 3)); s.w.append(bc(w, 1)); s.nb.append(bc((0, 0, 0) if nb is None else nb, 3)); s.g.append(np.full((n, 1), len(s.g) * 1.)); s.n += n; return b
    def face(s, F): s.f.append(np.asarray(F, int).reshape(-1, 3))
    def grid(s, P, uv, col, w, C=None, M=None, flip=False, wrap=False, nb=None, apex=False):
        """P [m, n, 3]; the front side is dP/drow x dP/dcol. apex: the last row is a single point"""
        m, n = P.shape[:2]; f = lambda x, d: np.broadcast_to(np.asarray(x, float) if d > 1 or np.ndim(x) == 0 else np.asarray(x, float).reshape(m, -1, 1), (m, n, d))
        b = s.add(P, f(uv, 2), f(col, 3), f(w, 1), C, M, nb); F = []; h = n // 2
        for i in range(m - 1):
            for j in range(n if wrap else n - 1):
                j2 = (j + 1) % n; a_, b_, c_, d_ = b + i * n + j, b + (i + 1) * n + j, b + (i + 1) * n + j2, b + i * n + j2
                if apex and i == m - 2: F.append((a_, b_, d_)); continue
                F += [(a_, b_, c_), (a_, c_, d_)] if (j < h) else [(a_, b_, d_), (b_, c_, d_)]
        F = np.array(F); s.face(F[:, ::-1] if flip else F); return b
    def done(s): return [np.concatenate(x) if x else np.zeros((0, d)) for x, d in ((s.p, 3), (s.c, 3), (s.m, 3), (s.t, 2), (s.k, 3), (s.w, 1), (s.nb, 3), (s.f, 3), (s.g, 1))]

def vnormals(P, F, keys):
    """area weighted normals, welded on identical keys (so uv seams and sheet rims stay smooth)"""
    g = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); _, inv = np.unique(np.round(keys * 2e4).astype(np.int64), axis=0, return_inverse=True); inv = inv.ravel(); acc = np.zeros((inv.max() + 1, 3))
    for i in range(3): np.add.at(acc, inv[F[:, i]], g)
    n = acc[inv]; L = np.linalg.norm(n, axis=1); n[L < 1e-14] = UP; return unit(n)

def tube(m, pts, R, sides, slot, col=1., w=0., uvmode='mirror', v=(0, 1), tip=False, flip=False, x0=None, nb=None):
    """R: scalar, [n] or f(t, a) -> [n, sides]. outside is the front"""
    pts = np.asarray(pts, float); n = len(pts); T = unit(np.gradient(pts, axis=0)); X = unit(np.cross(T[0], x0) if x0 is not None else np.cross(T[0], (0.31, .95, .02))); k = sides + 1; t = np.linspace(0, 1, n)[:, None]; a = np.linspace(0, TAU, k)[None]; rows = []
    r = R(t, a) if callable(R) else np.broadcast_to(np.asarray(R, float).reshape(-1, 1), (n, k)); r = np.broadcast_to(r, (n, k))
    for i in range(n): X = unit(X - T[i] * X.dot(T[i])); Y = np.cross(T[i], X); rows.append(pts[i] + r[i][:, None] * (np.cos(a.T) * X + np.sin(a.T) * Y))
    u = 1 - np.abs(2 * a / TAU - 1) * 2 if uvmode == 'mirror' else a / TAU * 2 - 1
    c = col(t, a) if callable(col) else col; ww = w(t) if callable(w) else w
    return m.grid(np.array(rows), uvr(slot, np.broadcast_to(u, (n, k)), np.broadcast_to(lerp(v[0], v[1], t), (n, k))), c, ww, flip=not flip, apex=tip, nb=nb)

_ST = np.linspace(0, 1, 65)
def path(r0, z0, e, L):
    """profile in the (r, z) plane from its elevation e(s) (rad): fine tables r, z, e"""
    q = np.broadcast_to(np.asarray(e(_ST), float), _ST.shape); h = L / 64; c, s = np.cos(q), np.sin(q); I = lambda x: np.concatenate([[0], np.cumsum((x[1:] + x[:-1]) / 2)]) * h
    return r0 + I(c), z0 + I(s), q
def sweep(tab, S, U, w, k, az, tw=0., dn=0., dx=0., o=(0, 0, 0), daz=0.):
    """surface along a path: w half width, k curvature of the cross section (>0 cups towards the upper side), dn/dx offsets along normal / sideways"""
    r, z, e = [np.interp(S, _ST, x) for x in tab]; k = np.where(np.abs(k) < 1e-4, 1e-4, k); th = U * w * k; x = np.sin(th) / k + dx; h = (1 - np.cos(th)) / k + dn; q = tw * S
    x, h = x * np.cos(q) - h * np.sin(q), x * np.sin(q) + h * np.cos(q); r2 = r - np.sin(e) * h; z2 = z + np.cos(e) * h; a = az + daz * S ** 2; ca, sa = np.cos(a), np.sin(a)
    return np.stack([r2 * ca - x * sa, r2 * sa + x * ca, z2], -1) + np.asarray(o, float)
def wrapb(prof, S, U, ha, az, off=0., shingle=0., spin=0., o=(0, 0, 0)):
    """bud: surface of revolution, prof = (t, R, z) table, ha = half angle"""
    t, R, z = prof; f = np.linspace(0, 1, 97); g = lambda y: np.interp(S, f, np.convolve(np.pad(np.interp(f, t, y), 6, 'reflect', reflect_type='odd'), np.ones(13) / 13, 'valid'))
    R_, z_ = np.maximum(g(R), .004), g(z); a = U * ha; R_ = np.maximum(R_ + (off + shingle * a) * cl(R_ / .12), .003); a = az + a + spin * S ** 1.6; return np.stack([R_ * np.cos(a), R_ * np.sin(a), z_], -1) + np.asarray(o, float)

def sheet2(m, O, C, M, uv, col, w, th, uvb=None, colb=None, tip=False):
    """two-sided solid petal: upper sheet = the poses, lower sheet offset by th, sharing the rim"""
    def nrm(P): a = np.gradient(P, axis=0); b = np.gradient(P, axis=1); return unit(np.cross(a, b))
    ns, nu = O.shape[:2]; m.grid(O, uv, col, w, C, M); S = np.linspace(0, 1, ns)[:, None]; U = np.linspace(-1, 1, nu)[None]
    t = (th * (1 - np.abs(U) ** 3) * lerp(1, .55, S) * (1 - (np.abs(2 * S - 1)) ** 14))[..., None]; t[[0, -1]] = 0; t[:, [0, -1]] = 0
    m.grid(O - nrm(O) * t, uv if uvb is None else uvb, col * A_(.93, .91, .91) if colb is None else colb, w, C - nrm(C) * t * .8, M - nrm(M) * t, flip=True)
def SU(ns, nu, pw=1.): s, u = np.meshgrid(np.linspace(0, 1, ns + 1) ** pw, np.linspace(-1, 1, nu + 1), indexing='ij'); return s, u
def hairs(m, pts, R, n, L, r, slot='sepal', w=0., col=1.15, t0=0., wd=.0017, up=.3):
    pts = np.asarray(pts, float); T = unit(np.gradient(pts, axis=0)); N = len(pts) - 1; P = []; NB = []
    for i in range(n):
        t = lerp(t0, 1, (i + r.uniform(0, 1)) / n); f = t * N; j = min(int(f), N - 1); c = lerp(pts[j], pts[j + 1], f - j); a = i * GA; q = D2(a) + UP * .02; q = unit(q - T[j] * q.dot(T[j])); R_ = np.interp(t, np.linspace(0, 1, len(np.atleast_1d(R))), np.atleast_1d(R)); b = c + q * R_ * .96
        h = unit(q + UP * r.uniform(-.1, up * 2) + rnd3(r, .25)); s = unit(np.cross(h, T[j])) * wd; P += [b + s, b - s, b + h * r.uniform(.6, 1.2) * L]; NB += [(q + UP * .25) * 20] * 3
    P = np.array(P); k = len(P) // 3; ww = np.interp(np.repeat(np.linspace(t0, 1, k), 3), np.linspace(0, 1, len(np.atleast_1d(w))), np.atleast_1d(w)); b = m.add(P, uvr(slot, np.tile([.4, .5, .45], k), np.tile([.6, .6, .75], k)), np.tile([[.85] * 3, [.85] * 3, [1.] * 3], (k, 1)), ww, nb=NB); m.face(np.arange(3 * k) + b)
def blade(m, o, az, e, L, W, prof, ns, nu, slot, col=1., w=(0., .5), th=0., fold=.25, wave=0., ph=0., quilt=0., daz=0., tw=0., v=(0, 1), nb=None, two=False, umax=None, serr=None):
    """leaf: prof(s) half width 0..1 (x W); uv keeps leaf proportions (umax = widest uv). fold = keel, wave = margin ripple"""
    S, U = SU(ns, nu); pw = prof(S); ww = W * np.maximum(pw, .012)
    if serr is not None: ww = ww * (1 - serr * (np.abs(U) > .99) * (np.arange(ns + 1) % 2)[:, None])
    aU = np.abs(U); dn = ww * (fold * aU - .5 * fold * aU ** 2) + wave * np.sin(S * 11 + ph + U * 1.4) * aU ** 1.5 * pw ** .5 + quilt * np.cos((S * 9 - aU * 2) * TAU) * aU * (1 - aU ** 4) * pw
    P = sweep(path(0, 0, e, L), S, U, ww, .01, az, tw, dn, 0, o, daz); uv = uvr(slot, U * np.maximum(pw, .012) * (umax or .97), lerp(v[0], v[1], S)); c = (.62 + .38 * sst(0, .3, S))[..., None] * np.asarray(col, float) * np.where(aU < .01, .93, 1.)[..., None]; wd = lerp(w[0], w[1], S ** 1.4)
    if two: sheet2(m, P, P, P, uv, c, wd, th, colb=c * A_(.88, .95, .86))
    else: m.grid(P, uv, c, wd, nb=nb)
    return P
ovate = lambda s: np.sin(PI * cl(s, 1e-4, .9999) ** .62) ** .9
lance = lambda s: np.sin(PI * cl(s, 1e-4, .9999) ** .85) ** .9
heartp = lambda s: np.where(s < .10, sst(-.02, .10, s) * .72 + .06, 0) * (s < .10) + (s >= .10) * np.maximum(np.sin(PI * (.30 + .70 * cl((s - .10) / .9) ** .72)), 0) ** 1.12 * .96
petiolate = lambda f, a=.22: (lambda s: np.where(s < a, .10, .10 * (1 - sst(a, a + .06, s)) + f(cl((s - a) / (1 - a)))))
def strew(p, r, col, slot, m, sides=4, ax=UP, st=1.4, w=.3, v=(0, 1), C=None, M=None):
    """tiny lozenge (anther, bud): 2 rings + 2 tips"""
    ax = unit(ax); X = unit(np.cross(ax, (.3, .9, .1))); Y = np.cross(ax, X); a = np.linspace(0, TAU, sides, endpoint=False)[:, None]; ring = np.cos(a) * X + np.sin(a) * Y; Q = np.vstack([-ax * r * st, ring * r * .9 - ax * r * st * .35, ring * r * .8 + ax * r * st * .45, ax * r * st])
    vv = np.concatenate([[0], np.full(sides, .35), np.full(sides, .7), [1]]); b = m.add(p + Q, uvr(slot, np.linspace(-.8, .8, len(Q)), lerp(v[0], v[1], vv)), (.72 + .28 * vv)[:, None] * np.asarray(col, float), w, None if C is None else C + Q, None if M is None else M + Q); F = []
    for i in range(sides): j = (i + 1) % sides; F += [(0, 1 + j, 1 + i), (1 + i, 1 + j, 1 + sides + j), (1 + i, 1 + sides + j, 1 + sides + i), (1 + sides + i, 1 + sides + j, 1 + 2 * sides)]
    m.face(np.array(F) + b)

# ---------------------------------------------------------------- objects
COUNTS = {}; MAT = {}; PAD = {}
def bake_ao(ms, k=.75, dist=.45, n=28, ground=True):
    """hemisphere ray AO over all the meshes of an asset (open pose), written into the colours"""
    d = [m.done() for m in ms]; P = np.concatenate([x[0] for x in d]); o = np.cumsum([0] + [len(x[0]) for x in d]); F = np.concatenate([x[7] + a for x, a in zip(d, o)]); N = vnormals(P, F, np.hstack([P, np.concatenate([x[8] + 1e4 * i for i, x in enumerate(d)])]))
    if ground: q = len(P); P2 = np.vstack([P, [(-3, -3, -.01), (3, -3, -.01), (3, 3, -.01), (-3, 3, -.01)]]); F2 = np.vstack([F, [(q, q + 1, q + 2), (q, q + 2, q + 3)]])
    else: P2, F2 = P, F
    bvh = BVHTree.FromPolygons(P2.tolist(), F2.tolist()); r = np.random.default_rng(1); z = (np.arange(n) + .5) / n; ph = np.arange(n) * GA; dirs = np.stack([np.sqrt(z) * np.cos(ph), np.sqrt(z) * np.sin(ph), np.sqrt(1 - z)], -1); ao = np.zeros(len(P))
    for i in range(len(P)):
        t = N[i]; x = unit(np.cross(t, (.0, 1, 0) if abs(t[1]) < .8 else (1, 0, 0))); y = np.cross(t, x); a = r.uniform(0, TAU); x, y = x * cos(a) + y * sin(a), y * cos(a) - x * sin(a); R = dirs @ np.array([x, y, t]); q = Vector(P[i] + t * .006); h = 0
        for d_ in R:
            l = bvh.ray_cast(q, Vector(d_), dist)[3]
            if l is not None and l > .016: h += 1 - l / dist * .75       # ignore the thin back of the same petal
        ao[i] = 1 - h / n
    ao[np.linalg.norm(np.concatenate([x[6] for x in d]), axis=1) > 10] = 1      # hairs stay light
    for j, m in enumerate(ms): a = ao[o[j]:o[j + 1]]; m.k = [np.concatenate(m.k) * (1 - k + k * np.minimum(1, a * 1.15) ** .8)[:, None]]
def obj(name, m, mat, parent, lo=.45):
    P, C, M, T, K, Wn, NB, F, GI = m.done(); g = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); F = F[np.linalg.norm(g, axis=1) > 6e-9]
    used = np.unique(F); mp = np.zeros(len(P), int); mp[used] = np.arange(len(used)); F = mp[F]; P, C, M, T, K, Wn, NB, GI = [x[used] for x in (P, C, M, T, K, Wn, NB, GI)]; poses = name == 'petals'
    N = unit(vnormals(P, F, np.hstack([P, C, M, GI]) if poses else np.hstack([P, GI])) + NB); K = cl(K, lo, 1)
    me = bpy.data.meshes.new(name); me.from_pydata(P.tolist(), [], F.tolist()); me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); assert len(me.polygons) == len(F), name
    l = me.uv_layers.new(name='UVMap'); li = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', li); l.data.foreach_set('uv', T.astype(np.float32)[li].ravel())
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.hstack([K, np.ones((len(K), 1))]).astype(np.float32).ravel()); me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
    me.attributes.new('_WIND', 'FLOAT', 'POINT').data.foreach_set('value', cl(Wn).astype(np.float32).ravel()); me.normals_split_custom_set_from_vertices(N.tolist()); me.materials.append(MAT[mat])
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.parent = parent; r = parent.name if parent else name; COUNTS[r] = COUNTS.get(r, 0) + len(F)
    if poses:
        o.shape_key_add(name='Basis'); a = o.shape_key_add(name='closed'); b = o.shape_key_add(name='mid'); a.data.foreach_set('co', C.astype(np.float32).ravel()); b.data.foreach_set('co', (P + M - (P + C) * .5).astype(np.float32).ravel()); a.value = b.value = 0
    return o
def root(name): o = bpy.data.objects.new(name, None); o.empty_display_size = .1; bpy.context.scene.collection.objects.link(o); return o
def nm(n, l): return n + (f'_lod{l}' if l else '')
def material(name, rough, img, cut=False, emit=None):
    m = bpy.data.materials.new(name); m.use_backface_culling = False; N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == 'BSDF_PRINCIPLED'); b.inputs['Roughness'].default_value = rough; b.inputs['Specular IOR Level'].default_value = .35
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'Color'; t = N.new('ShaderNodeTexImage'); t.image = img; x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1
    L.new(t.outputs['Color'], x.inputs[6]); L.new(vc.outputs['Color'], x.inputs[7]); L.new(x.outputs[2], b.inputs['Base Color'])
    if cut: r = N.new('ShaderNodeMath'); r.operation = 'GREATER_THAN'; r.inputs[1].default_value = .4; L.new(t.outputs['Alpha'], r.inputs[0]); L.new(r.outputs[0], b.inputs['Alpha'])
    if emit: b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = 1
    return m
def scurve(h, n, ax=.05, ay=.03, z0=-.06): t = np.linspace(0, 1, n + 1); return np.stack([ax * np.sin(t * PI) * (1 - .2 * t), ay * np.sin(t * TAU), lerp(z0, h, t)], -1)

# ---------------------------------------------------------------- poppy (~1.5)
def lobed(m, o, az, e, L, W, r, col=1., w=(.05, .5), n=5, ns=8, nl=4, tw=0.):
    """pinnately cut poppy leaf: rachis blade + toothed lobes that follow it"""
    tab = path(0, 0, e, L); D = D2(az); S_ = D2(az + PI / 2); blade(m, o, az, e, L, W * .16, lambda s: .35 + .65 * np.sin(PI * cl(s, 0, .999) ** .8), ns, 2, 'popleaf', col, w, fold=.3, umax=.35)
    for i in range(n):
        for sg in (-1, 1):
            t = lerp(.24, .88, (i + (.18 if sg > 0 else 0)) / (n - .5)); x, z, q = [float(np.interp(t, _ST, k)) for k in tab]; l = W * (sin(PI * t ** .8) ** .7) * r.uniform(.70, 1.25) + .012; p = o + D * x + UP * z; aa = az + sg * lerp(.95, .50, t) + r.uniform(-.2, .2); e0 = q * .6 + r.uniform(.05, .35)
            blade(m, p, aa, lambda s, e0=e0: lerp(e0, e0 - .9, s), l, l * .24, lambda s: np.interp(s, [0, .3, .55, .85, 1], [.42, .9, .85, .40, .04]), nl, 2, 'popleaf', np.asarray(col) * r.uniform(.88, 1.05), (lerp(w[0], w[1], t), lerp(w[0], w[1], t) + .1), fold=.35, umax=.8, serr=.42)
def poppy():
    r = np.random.default_rng(31); ro = root('poppy'); ZR = 1.10; st = scurve(ZR - .03, 24, .06, .035)
    # pistil capsule and its velvet stigma disc: the landing pad
    g = Mesh(); A = 78; a = np.linspace(0, TAU, A + 1); NR = 13; ray = .5 + .5 * np.cos(a * NR); pr = [(.030, 1.045), (.085, 1.060), (.128, 1.105), (.150, 1.165), (.152, 1.220), (.146, 1.256), (.176, 1.262), (.214, 1.275), (.219, 1.287), (.200, 1.300), (.150, 1.309), (.095, 1.316), (.045, 1.322), (1e-7, 1.325)]; P = []; K = []; V = []
    cb = lin(118, 128, 92); cl_ = lin(66, 28, 58); cr = lin(98, 58, 84); cd = lin(34, 13, 32)
    for i, (q, z) in enumerate(pr):
        k = max(0, i - 6) / 7; sc = 1 + (.050 * (ray - .5) if 6 <= i <= 9 else .035 * (ray - .5) if i < 6 else 0); rd = np.exp(-((1 - ray) / .20) ** 2) if i >= 9 else 0 * ray; zz = z + (.0135 * rd * (1 if i < 13 else .3) if i >= 9 else 0); P.append(np.stack([q * sc * np.cos(a), q * sc * np.sin(a), zz + 0 * a], -1))
        K.append((cb * lerp(.35, 1, i / 5) * (.72 + .28 * ray[:, None]) if i < 6 else lerp(cl_, cb, .35)[None] * np.ones((A + 1, 1)) if i == 6 else cd * (1 - rd[:, None]) + cr * rd[:, None] if i >= 9 else np.ones((A + 1, 1)) * lerp(cl_, cr, .35) * (.7 + .5 * ray[:, None]))); V.append(np.full(A + 1, i / 13))
    P = np.array(P); u = np.broadcast_to(np.cos(a * 4), P.shape[:2]); g.grid(P, uvr('neutral', u, np.array(V)), np.array(K) / .7, .3, flip=True, apex=True)
    for i in range(210):                                        # pollen grains stuck between the rays
        q = .19 * math.sqrt(r.random()); b = r.uniform(0, TAU); strew(A_(q * cos(b), q * sin(b), 1.303 + (.2 - q) * .10), r.uniform(.0028, .0046), lin(196, 172, 120) * r.uniform(.8, 1.2), 'neutral', g, 3)
    # petals: 3 outer + 3 inner, crumpled silk
    m = Mesh(); NS, NU = 16, 24; bud = (A_(0, .12, .3, .5, .7, .86, .95, 1), A_(.085, .165, .226, .243, .213, .135, .06, .012), A_(1.075, 1.095, 1.17, 1.28, 1.42, 1.53, 1.575, 1.59))
    for i in range(6):
        inn = i >= 3; az = TAU * (i % 3) / 3 + (PI / 3 if inn else 0) + r.uniform(-.10, .10); S0, U = SU(NS, NU, .92); f = [r.uniform(0, 6) for _ in range(9)]; L = (.55 if inn else .60) * r.uniform(.95, 1.06); W = (.335 if inn else .375) * r.uniform(.95, 1.05)
        edge = 1 - .36 * np.abs(U) ** 3.2 + .022 * np.sin(U * 9 + f[0]) + .010 * np.sin(U * 17 + f[1]); S = S0 * edge; wd = W * (.20 + .80 * np.sin(PI / 2 * cl(S0 * 1.18) ** .85)) * (1 - .34 * sst(.60, 1, S0) ** 1.3); amp = sst(.08, .9, S0)
        fan = np.sin(U * 13 + f[3] + S0 * 1.2) * .5 + np.sin(U * 24 + f[4] - S0) * .32 + np.sin(U * 41 + f[5]) * .16; cr_ = np.sin(S0 * 17 + U * 6 + f[6]) * np.sin(U * 11 - S0 * 9 + f[7]) + .6 * np.sin(S0 * 31 - U * 9 + f[8]) * np.sin(U * 19 + S0 * 12); ruf = np.sin(U * 7.5 + f[1]) * sst(.62, 1, S0)
        dn = amp * (.0165 * fan + .0105 * cr_) + .030 * ruf; e0, e1, e2 = [(rad(2), rad(27), rad(-14)), (rad(12), rad(44), rad(2))][inn]; e0 += r.uniform(-.08, .08); e2 += r.uniform(-.2, .2); ef = lambda s: e0 + (e1 - e0) * np.sin(PI * cl(s * 1.15) ** .9 * .62) / 1. + (e2 - e1) * sst(.55, 1.0, s)
        O = sweep(path(.075, 1.075 + .006 * (i % 3) + .016 * inn, ef, L), S, U, wd, 1.9 + .5 * inn, az, r.uniform(-.12, .12), dn, .02 * np.sin(S * 5 + f[2])); Mi = sweep(path(.09 if inn else .105, 1.072 + .006 * (i % 3) + .012 * inn, lambda s: lerp(rad(14), rad(97 if inn else 90), sst(0, .42, s)), L * .92), S, U, wd * .92, 3.7 if inn else 2.75, az, 0, dn * .6)
        C = wrapb(bud, cl(S0 * lerp(1, edge, .5)), U, 1.12 + .10 * S0, az, -.016 * inn - .010 + .005 * fan * amp, .008, .5)
        c = A_(1, 1, 1) * r.uniform(.90, 1.0); K = (c * (.86 + .14 * sst(0, .3, S0) + 0)[..., None]) * (1 + cl(.13 * fan + .16 * cr_, -.24, .06))[..., None]; sheet2(m, O, C, Mi, uvr('poppy', U * .985, S0), K, .3 + .22 * S0 ** 1.4, .006)
    # two hairy sepals: they are the bud, then hang under the open flower
    for i in range(2):
        az = PI * i + .25; S, U = SU(12, 10); w_ = np.maximum(ovate(S * .97 + .02), .10); O = sweep(path(.045, 1.066, lambda s: lerp(rad(-28), rad(-98), sst(0, .55, s)), .37), S, U, .125 * w_, 5.5, az, .25 * (1 - 2 * i), .012 * np.sin(S * 9) * np.abs(U)); Mi = sweep(path(.07, 1.066, lambda s: lerp(rad(-25), rad(52), sst(0, .5, s)), .45), S, U, .19 * w_, 3.4, az)
        ha = PI / 2 * np.minimum(1.06, w_ * 1.5) * np.where(S > .62, 1 - .16 * sst(.62, .95, S), 1.); C = wrapb(bud, S * .985, U, ha, az, .018, .004, .5); sheet2(m, O, C, Mi, uvr('sepal', U * .96, S), (.80 + .20 * S)[..., None] * W3, .3, .009, colb=W3 * .98 * np.ones((*S.shape, 1)))
        n = 150                                                 # bristles ride on the sepals in every pose
        for k in range(n):
            s, u_ = r.uniform(.04, .96), r.uniform(-.9, .9); fi, fj = s * 12, (u_ + 1) * 5; I, J = min(int(fi), 11), min(int(fj), 9); T = []
            for X in (O, C, Mi): p = lerp(lerp(X[I, J], X[I, J + 1], fj - J), lerp(X[I + 1, J], X[I + 1, J + 1], fj - J), fi - I); e_ = unit(X[I + 1, J] - X[I, J]); h = unit(X[I, J + 1] - X[I, J]); nn = -unit(np.cross(e_, h)); b = p + nn * .007; T.append(np.array([b + h * .0018, b - h * .0018, b + (nn + e_ * .5) * r.uniform(.020, .036)]))
            q = m.add(T[0], uvr('sepal', A_(.4, .5, .45), A_(.8, .8, .85)), 1., .3, T[1], T[2]); m.face((q, q + 1, q + 2))
    # stamens: open crown around the capsule, folded against it in the bud
    for i in range(96):
        a_ = i * GA; k = r.uniform(.0, 1); D = D2(a_); L = lerp(.13, .20, k); poses = []
        for q0, e0, e1 in ((.105, rad(lerp(38, 14, k)), rad(lerp(74, 48, k))), (.115, rad(35), rad(97)), (.11, rad(48), rad(88))): R_, Z_, E_ = path(q0, 1.082, lambda s: lerp(e0, e1, s), L * (1 if q0 != .115 else .84)); j = [0, 32, 64]; poses.append(np.stack([R_[j, None] * D[0], R_[j, None] * D[1], Z_[j, None]], -1)[:, 0])
        poses[1] = np.array([D * min(np.linalg.norm(p[:2]), .222) + UP * p[2] for p in poses[1]]); X = D2(a_ + PI / 2) * .0034; fb = [np.stack([p - X, p + D * .003, p + X], 1) for p in poses]; m.grid(fb[0], uvr('dark', np.tile([-.5, 0, .5], (3, 1)), np.tile(A_(.05, .25, .45)[:, None], (1, 3))), 1., .3, fb[1], fb[2]); strew(poses[0][2], .0115 * r.uniform(.85, 1.15), W3, 'dark', m, 4, UP + D * .4 + rnd3(r, .3), 1.45, .3, (.5, 1), poses[1][2], poses[2][2])
    # stem, bristles, cut leaves
    s = Mesh(); R = np.interp(np.linspace(0, 1, 25), [0, .5, .93, 1], [.027, .021, .019, .040]); wf = .3 * np.linspace(0, 1, 25) ** 1.5; tube(s, st, R, 10, 'stem', lambda t, a: (.62 + .38 * sst(0, .2, t))[..., None] * W3, wf[:, None], v=(0, 1)); hairs(s, st, R, 520, .034, r, w=wf)
    for i, (z, az, L) in enumerate(((.0, .3, .60), (.0, 1.6, .68), (.01, 2.8, .56), (.0, 4.0, .66), (.01, 5.2, .58), (.30, 2.3, .46), (.54, 5.0, .32))):
        t = (z + .06) / (ZR + .03); p = st[int(t * 24)] * A_(1, 1, 0) + UP * z; e0 = r.uniform(.75, 1.05); lobed(s, p, az, lambda q: lerp(e0, -.45, q ** .9), L, L * .27, r, r.uniform(.88, 1.), (float(np.interp(t, np.linspace(0, 1, 25), wf)), .45), 5, 8, 3)
    bake_ao([g, m, s]); obj('cone', g, 'cone', ro, 0); obj('petals', m, 'petal', ro); obj('stem', s, 'stem', ro)

# ---------------------------------------------------------------- sunflower (~2.4)
def sunflower():
    r = np.random.default_rng(12); ro = root('sunflower'); ZD = 2.27; RD = .41; st = scurve(2.13, 26, .09, .05); TL = rad(5)
    dome = lambda q: ZD + .058 * (1 - (q / RD) ** 2.2); tilt = lambda P: np.stack([P[..., 0], P[..., 1] * cos(TL) - (P[..., 2] - ZD) * -sin(TL), ZD + (P[..., 2] - ZD) * cos(TL) + P[..., 1] * sin(TL)], -1)
    g = Mesh(); a = np.linspace(0, TAU, 37); qs = A_(.405, .425, .39, .30, .20, 0.10, 1e-7); zz = np.where(np.arange(7) == 0, ZD - .030, dome(qs)); P = np.stack([qs[:, None] * np.cos(a), qs[:, None] * np.sin(a), np.broadcast_to(zz[:, None], (7, 37))], -1); g.grid(tilt(P), uvr('neutral', np.broadcast_to(np.cos(a * 3), (7, 37)), np.broadcast_to(np.linspace(0, 1, 7)[:, None], (7, 37))), np.array([(lin(84, 104, 44) if i < 1 else lin(92, 84, 30) if i < 2 else lerp(lin(40, 24, 12), lin(66, 70, 26), sst(.16, .04, q))) * np.ones((37, 3)) for i, q in enumerate(qs)]) / .7, .3, flip=True, apex=True)
    N = 600; stops = [(0, lin(120, 138, 48), lin(166, 174, 70)), (.22, lin(104, 104, 34), lin(186, 170, 58)), (.36, lin(66, 42, 22), lin(134, 84, 36)), (.66, lin(52, 30, 18), lin(118, 66, 26)), (.76, lin(120, 62, 18), lin(214, 138, 26)), (1, lin(150, 82, 18), lin(224, 164, 30))]; xs = [x[0] for x in stops]
    for i in range(N):                                          # phyllotactic florets: buds in the middle, seeds, then open florets
        q = RD * math.sqrt((i + .03) / N); b = i * GA; k = q / RD; op = k > .74; e = float(dome(q)); D = D2(b); c0 = A_(*[np.interp(k, xs, [x[1][j] for x in stops]) for j in range(3)]); c1 = A_(*[np.interp(k, xs, [x[2][j] for x in stops]) for j in range(3)]); j_ = r.uniform(.80, 1.12)
        ax = unit(UP + D * .75 * k ** 1.6 + rnd3(r, .08)); h = lerp(.017, .026, k) * r.uniform(.85, 1.15) * (1.25 if op else 1); w = lerp(.0118, .0150, k ** .8); X = unit(np.cross(ax, D2(b + PI / 2 + .0))); Y = np.cross(ax, X); o = D * q + UP * (e - .004); s4 = np.linspace(0, TAU, 4, endpoint=False)[:, None] + r.uniform(-.3, .3); ring = np.cos(s4) * X + np.sin(s4) * Y
        ray_ = A_(1.18, .86, 1.18, .86)[:, None] if op else 1.; V = np.vstack([o + ring * w * .62, o + ax * h * (.62 + (.30 * (ray_ - 1) if op else 0)) + ring * w * ray_ * (1. if op else .92), o + ax * h * (1.05 if not op else .50)]); kk = np.vstack([np.tile(c0 * .45, (4, 1)), np.tile(c1 * (1. if op else .72), (4, 1)), c1 * (1.15 if not op else .42)]) * j_ / .7; m0 = g.add(tilt(V), uvr('neutral', np.linspace(-.8, .8, 9), np.linspace(.1, .9, 9)), kk, .3); F = []
        for t in range(4): n = (t + 1) % 4; F += [(t, n, 4 + n), (t, 4 + n, 4 + t), (4 + t, 4 + n, 8)]
        g.face(np.array(F) + m0)
    m = Mesh(); bud = (A_(0, .12, .28, .46, .66, .85, 1), A_(.43, .462, .470, .425, .30, .14, .012), A_(2.225, 2.278, 2.350, 2.425, 2.482, 2.512, 2.520)); n0, n1 = 19, 16
    for i in range(n0 + n1):
        inn = i >= n0; n = n1 if inn else n0; az0 = TAU * ((i - n0 * inn) + .5 * inn) / n; az = az0 + r.uniform(-.055, .055); S, U = SU(8, 5); L = (.44 if inn else .50) * r.uniform(.88, 1.08); W = (.074 if inn else .080) * r.uniform(.9, 1.1); pf = np.maximum(np.sin(PI * cl(S * .90 + .08) ** .82) ** .72, .06); pf = pf * (1 - .35 * sst(.80, 1, S)); f = r.uniform(0, 6); gr = np.cos(U * PI * 3) * .0035 * np.sin(PI * S)
        e0 = rad(30 if inn else 14) + r.uniform(-.10, .10); e1 = rad(4 if inn else -14) + r.uniform(-.28, .22); dn = gr + .012 * np.sin(S * 6 + f) * U + .008 * np.sin(S * 9 + f) * np.abs(U)
        O = sweep(path(.375, ZD - .012 + .012 * inn, lambda s: lerp(e0, e1, s ** .8), L), S, U, W * pf, r.uniform(2, 6), az, r.uniform(-.45, .45), dn, r.uniform(-.03, .03) * S ** 2); Mi = sweep(path(.40, ZD - .012 + .012 * inn, lambda s: lerp(rad(42), rad(108 if inn else 98), s ** .7), L), S, U, W * pf, 5, lerp(az, az0, .5), 0, gr)
        ha = np.minimum(W * pf * 1.15 / np.interp(S, bud[0], bud[1]), TAU / n * .62); C = wrapb(bud, S, U, ha, az0, -.020 - .012 * inn, .030, .55)
        K = W3 * r.uniform(.90, 1.) * (1 + .10 * np.cos(U * PI * 3) * np.sin(PI * S))[..., None]; sheet2(m, tilt(O), C, tilt(Mi), uvr('sunray', U * .97, S), K * (A_(1, .93, .9) if inn else 1.), .3 + .2 * S ** 1.4, .0055)
    for i in range(24):                                         # leafy bracts: the bud's armour
        ring = i % 2; az = TAU * i / 24 + r.uniform(-.03, .03); S, U = SU(7, 4); L = lerp(.30, .25, ring) * r.uniform(.9, 1.1); pf = np.maximum(np.sin(PI * cl(S * .93 + .06) ** .55) ** 1.1, .05); W = .062
        O = sweep(path(.385 - .05 * ring, ZD - .055 - .02 * ring, lambda s, q=r.uniform(-.2, .25): lerp(rad(-6), rad(-34) + q, s), L), S, U, W * pf, 3, az, r.uniform(-.3, .3), .004 * np.sin(S * 9)); Mi = sweep(path(.40 - .04 * ring, ZD - .055 - .02 * ring, lambda s: lerp(rad(12), rad(84), sst(0, .6, s)), L * 1.05), S, U, W * pf * 1.05, 3, az)
        ha = .20 * np.maximum((pf / pf.max()) ** .85, .95 * sst(.45, .1, S)); C = wrapb(bud, S * lerp(.90, .70, ring), U, ha, az, .014 + .016 * ring + .012 * sst(.72, 1, S), .035, .12); C[..., 2] -= .03 * ring * (1 - S)
        sheet2(m, tilt(O), C, tilt(Mi), uvr('sepal', U * .96, S), W3 * r.uniform(.86, 1.) * (.8 + .2 * S)[..., None], .3 + .06 * S, .006)
    s = Mesh(); R = np.interp(np.linspace(0, 1, 27), [0, .3, .9, 1], [.058, .048, .036, .044]); wf = .3 * np.linspace(0, 1, 27) ** 1.5; tube(s, st, lambda t, a: np.interp(t, np.linspace(0, 1, 27), R) * (1 + .05 * np.cos(a * 5)), 14, 'stem', lambda t, a: (.62 + .38 * sst(0, .15, t))[..., None] * W3 * (.92 + .08 * np.cos(a * 5))[..., None], wf[:, None]); hairs(s, st, R, 560, .026, r, w=wf, up=.1)
    a = np.linspace(0, TAU, 29); rc = [(.043, 2.125), (.09, 2.150), (.20, 2.180), (.32, 2.200), (.405, 2.218), (.432, 2.258)]; s.grid(tilt(np.array([np.stack([q * np.cos(a), q * np.sin(a), z + 0 * a], -1) for q, z in rc])), uvr('sepal', np.broadcast_to(np.cos(a * 5) * .7, (6, 29)), np.broadcast_to(np.linspace(0, 1, 6)[:, None], (6, 29))), .9, .3, flip=True)
    pf = petiolate(heartp, .24)
    for z, az, L, e0, e1 in ((.32, .5, .86, .95, -.65), (.70, 2.75, .92, .9, -.6), (1.06, 4.75, .80, .85, -.55), (1.42, .9, .62, .75, -.25), (1.74, 3.4, .42, .65, -.12)):
        t = (z + .06) / 2.19; i = t * 26; p = lerp(st[int(i)], st[int(i) + 1], i % 1); w0 = float(np.interp(t, np.linspace(0, 1, 27), wf)); blade(s, p, az, lambda q: lerp(e0, e1, q ** .8), L, L * .42, pf, 14, 8, 'sunleaf', r.uniform(.90, 1.), (w0, w0 + .3), .006, .30, .016, r.uniform(0, 6), .006, r.uniform(-.25, .25), v=(-.30, 1), two=True, serr=.09)
        h = np.stack([p + D2(az) * float(np.interp(k, _ST, path(0, 0, lambda q: lerp(e0, e1, q ** .8), L)[0])) + UP * (float(np.interp(k, _ST, path(0, 0, lambda q: lerp(e0, e1, q ** .8), L)[1])) - .006) for k in np.linspace(0, .27, 4)]); tube(s, h, A_(.014, .011, .009, .006), 5, 'stem', .9, w0)
    bake_ao([g, m, s]); obj('cone', g, 'cone', ro, 0); obj('petals', m, 'petal', ro); obj('stem', s, 'stem', ro)

# ---------------------------------------------------------------- waterlily (y = 0 is the water)
def lilypad(m, c, R, rot, r, na, nr, z=.02, curl=None, under=True, w=.03, col=1.):
    """floating pad: radial slit, turned-up rim, slight ripples; planar uv on the painted pad"""
    g = .07; a = np.linspace(g, TAU - g, na + 1); q = np.linspace(0, 1, nr + 1)[1:] ** .8; q = np.concatenate([[1e-6], q[q > .05]]); Q, A = np.meshgrid(q, a, indexing='ij'); f = [r.uniform(0, 6) for _ in range(3)]
    rr = R * (1 + .025 * np.sin(A * 3 + f[0]) + .015 * np.sin(A * 7 + f[1])) * (1 - .09 * np.exp(-((np.minimum(A, TAU - A) - g) / .10))); zz = z + R * (.012 * np.sin(A * 4 + f[2]) * Q ** 2 + .075 * sst(.86, 1, Q) * (.35 + .4 * np.sin(A * 2 + f[0]) ** 2) + .010 * np.cos(A * 22) * Q * (1 - Q))
    x, y = Q * np.cos(A), Q * np.sin(A)
    if curl is not None:                                         # one side rolled up: arc-length preserving bend past a chord
        d = np.maximum(x * cos(curl) + y * sin(curl) - .45, 0); kk = 2.6; e = np.sin(d * kk) / kk - d; x, y = x + e * cos(curl), y + e * sin(curl); zz = zz + R * (1 - np.cos(d * kk)) / kk
    X = np.stack([x * rr * cos(rot) - y * rr * sin(rot), x * rr * sin(rot) + y * rr * cos(rot), np.maximum(zz, z - .004)], -1) + A_(*c, 0); K = (.90 + .10 * Q)[..., None] * np.asarray(col, float) * W3; m.grid(X[::-1], uvr('pad', Q * np.cos(A) * .955, Q * np.sin(A) * .955 * .5 + .5)[::-1], K[::-1], w, flip=True, apex=True)
    if under: P = X.copy(); P[..., 2] -= .007 * (1 - Q ** 8); seg = 1 - np.abs(np.mod((A - g) / (TAU - 2 * g) * 11, 1) * 2 - 1); m.grid(P[::-1], uvr('padB', seg * .95, Q)[::-1], .95, w, flip=False, apex=True)
def waterlily():
    r = np.random.default_rng(5); ro = root('waterlily'); g = Mesh(); A = 54; a = np.linspace(0, TAU, A + 1); ray = .5 + .5 * np.cos(a * 18); pr = [(.10, .06), (.125, .13), (.150, .21), (.172, .285), (.196, .322), (.206, .338), (.198, .347), (.165, .338), (.110, .330), (.060, .328), (.030, .340), (1e-7, .344)]
    P = np.array([np.stack([q * np.cos(a), q * np.sin(a), z + (.007 * ray if 6 <= i <= 9 else 0 * a)], -1) for i, (q, z) in enumerate(pr)]); c0, c1, c2 = lin(150, 96, 14), lin(220, 158, 20), lin(222, 196, 88); K = np.array([lerp(c0 * .6, c1, i / 5) * np.ones((A + 1, 3)) if i < 6 else lerp(lin(188, 126, 22), lin(216, 178, 58), ray[:, None] ** 1.5) if i < 10 else lerp(lin(196, 136, 26), c2, .3 + .3 * ray[:, None]) if i < 11 else lin(206, 120, 40) * np.ones((A + 1, 3)) for i in range(12)]) / .7
    g.grid(P, uvr('neutral', np.broadcast_to(np.cos(a * 4), P.shape[:2]), np.broadcast_to(np.linspace(0, 1, 12)[:, None], P.shape[:2])), K, .06, flip=True, apex=True)
    def stamen(M, a_, q0, z0, es, L, W, c, slot, shut=None):
        S, U = SU(4, 2); pf = np.interp(S, [0, .45, .8, 1], [1, .80, .55, .05]); X = [sweep(path(q0, z0, lambda s: lerp(e[0], e[1], s), L), S, U, W * pf, 18, a_, 0, 0) for e in es]
        if shut: X[1] = X[1].copy(); h = np.hypot(X[1][..., 0], X[1][..., 1]); X[1][..., :2] *= (np.minimum(h, shut) / h)[..., None]
        M.grid(X[0], uvr(slot, U * .8, S), c * (.62 + .38 * S)[..., None], .06, X[1] if len(X) > 1 else None, X[2] if len(X) > 2 else None)
    for i in range(46): stamen(g, TAU * i / 46 + r.uniform(-.05, .05), .165, .12, [(rad(70), rad(101))], .218 * r.uniform(.90, 1.0), .0125, lin(224, 168, 34) / .7 * r.uniform(.85, 1.05), 'neutral')
    m = Mesh(); bud = (A_(0, .12, .30, .48, .66, .82, .93, 1), A_(.12, .205, .262, .262, .205, .118, .050, .010), A_(.045, .085, .185, .320, .450, .550, .610, .640))
    for k, (n, q0, z0, e0, e1, L, W, off, hz) in enumerate(((4, .13, .040, 15, 1, .66, .108, .021, .97), (8, .13, .055, 27, 6, .66, .104, .000, 1.0), (8, .125, .080, 42, 22, .60, .096, -.012, .97), (7, .12, .105, 56, 42, .52, .084, -.022, .93), (6, .12, .125, 67, 60, .41, .066, -.030, .86))):
        for i in range(n):
            ge = k == 0; az0 = TAU * (i + .5 * (k % 2)) / n + .2 * k; az = az0 + r.uniform(-.07, .07); S, U = SU(11, 6); pf = np.maximum(np.sin(PI * cl(S * .97 + .03) ** .80) ** .78, .035); L_ = L * r.uniform(.93, 1.05); a0, a1 = rad(e0) + r.uniform(-.05, .06), rad(e1) + r.uniform(-.10, .12); f = r.uniform(0, 6); dn = .0035 * np.cos(U * PI * 2.4) * np.sin(PI * S) + .007 * np.sin(S * 8 + f) * np.abs(U) ** 2
            O = sweep(path(q0, z0, lambda s: lerp(a0, a1, s ** 1.1) + .30 * sst(.75, 1, s), L_), S, U, W * pf, 5.2 - .5 * k, az, r.uniform(-.14, .14), dn); O[..., 2] = np.maximum(O[..., 2], .030); Mi = sweep(path(q0, z0, lambda s: lerp(rad(lerp(24, 60, k / 4) - 9 * ge), rad(lerp(84, 99, k / 4) - 5 * ge), sst(0, .7, s)), L_ * .97), S, U, W * pf, 6, lerp(az, az0, .5), 0, dn); Mi[..., 2] = np.maximum(Mi[..., 2], .025)
            ha = np.minimum(np.maximum(W * pf * 1.12 / np.maximum(np.interp(S, bud[0], bud[1]), .02), .05), TAU / n * (.60 if not ge else .54)); C = wrapb(bud, S * hz, U, ha, az0, off, .016 if not ge else .004, .22)
            tn = lerp(A_(1, .86, .93), A_(1, 1, 1), sst(0, 3, k)) * r.uniform(.93, 1.); kk = tn * (.90 + .10 * S)[..., None] * (1 + .045 * np.cos(U * PI * 2.4))[..., None]
            if ge: ub = uvr('sepal', U * .97, S); cb = A_(.98, .96, .9) * np.ones((*S.shape, 1))
            sheet2(m, O, C, Mi, uvr('lily', U * .97, S), kk, .05 + .05 * S, .007, *(((ub, cb)) if ge else ()))
    for i in range(75):
        k = (i % 3) / 2; stamen(m, TAU * i / 75 + r.uniform(-.05, .05), .150, .105, [(rad(48 - 24 * k), rad(97 - 6 * k)), (rad(76), rad(96)), (rad(66), rad(96))], (.285 + .03 * k) * r.uniform(.90, 1.06), .0125, W3 * r.uniform(.86, 1.), 'gold', .222)
    s = Mesh(); tube(s, np.stack([.02 * np.sin(np.linspace(0, 3, 7)), 0 * np.linspace(0, 1, 7), np.linspace(-.42, .055, 7)], -1), A_(.022, .022, .022, .024, .028, .05, .115), 12, 'stem', A_(.95, .75, .7), 0.)
    for (x, y, R, rot, z, cu) in ((.62, -.42, .40, 2.6, .014, None), (-.70, -.10, .44, .2, .020, None), (.18, .74, .42, -1.3, .017, None), (-.46, .70, .28, 4.0, .009, 2.6), (-.18, -.80, .30, 1.2, .010, None)): lilypad(s, (x, y), R, rot, r, 40, 5, z, cu, col=r.uniform(.9, 1.)); tube(s, np.array([(x, y, z - .006), (x * .7, y * .7, -.12), (x * .3, y * .3, -.34)]), .010, 4, 'stem', A_(.9, .7, .65), 0.)
    bake_ao([g, m, s], ground=False); obj('cone', g, 'cone', ro, 0); obj('petals', m, 'petal', ro); obj('stem', s, 'stem', ro)

# ---------------------------------------------------------------- decorative plants (LOD0 / lod1 / lod2)
def frame(ax): ax = unit(ax); X = unit(np.cross(ax, (.21, .97, .05))); return ax, X, np.cross(ax, X)
def disc_card(m, o, ax, R, slot, n=8, drop=.0, col=1., w=.4, rot=0., crown=0.):
    """round sprite seen from above on a shallow cone: n triangles"""
    ax, X, Y = frame(ax); a = np.arange(n) * TAU / n + rot; Q = np.vstack([o + ax * crown, o + R * (np.cos(a)[:, None] * X + np.sin(a)[:, None] * Y) - ax * drop]); uv = uvr(slot, np.concatenate([[0], np.cos(a - rot)]), np.concatenate([[.5], .5 + .5 * np.sin(a - rot)])); b = m.add(Q, uv, col, w, nb=ax * 1.2); m.face([(b, b + 1 + i, b + 1 + (i + 1) % n) for i in range(n)])
def cross(m, slot, H, Wd, n=3, z0=0., w=(0, .5), rot=0., o=(0, 0), seg=1, col=1., lean=None, bow=0.):
    """n standing cards through the axis, one front side each (materials are double sided), normals biased up"""
    for i in range(n):
        a = rot + PI * i / n; X = D2(a) * Wd / 2; N_ = D2(a - PI / 2); t = np.linspace(0, 1, seg + 1); O_ = A_(*o, 0) if lean is None else A_(*o, 0); P = np.array([[O_ + X * u + UP * lerp(z0, H, k) + (lean * k * k if lean is not None else 0) + N_ * bow * (1 - abs(u)) for u in (-1, 1)] for k in t]); m.grid(P, uvr(slot, np.tile([-1, 1], (seg + 1, 1)), np.tile(t[:, None], (1, 2))), col, lerp(w[0], w[1], t ** 1.4)[:, None], nb=UP * 1.1)
def ribbon(m, pts, wd, slot='stem', col=1., w=(0, .4)):
    """3-sided LOD stem"""
    pts = np.asarray(pts, float); t = np.linspace(0, 1, len(pts)); tube(m, pts, wd, 3, slot, col, lerp(w[0], w[1], t ** 1.4)[:, None])

def daisy_head(m, o, ax, R, r, w=.45, n=18, ns=3):
    ax, X, Y = frame(ax); B = np.stack([X, Y, ax]); d0 = r.uniform(-.12, .30)
    for i in range(n):
        az = TAU * i / n + r.uniform(-.07, .07); S, U = SU(ns, 2); pf = np.interp(S, [0, .25, .7, .92, 1], [.42, .74, 1, .86, .34]); L = R * .76 * r.uniform(.9, 1.06); e1 = d0 - r.uniform(.15, .75); P = sweep(path(R * .23, (i % 2) * .004 - .004, lambda s: lerp(d0 + .1, e1, s), L), S, U, R * .125 * pf, -14, az, r.uniform(-.4, .4), 0); m.grid(P @ B + o, uvr('daisy', U * .95, S), r.uniform(.90, 1.) * (.84 + .16 * S)[..., None] * W3, w, nb=ax * .3)
    a = np.linspace(0, TAU, 10); pr = [(1.02, -.06), (1, .16), (.62, .36), (1e-6, .32)]; P = np.array([np.stack([q * R * .27 * np.cos(a), q * R * .27 * np.sin(a), z * R * .5 + 0 * a], -1) for q, z in pr]); m.grid(P @ B + o, uvr('eye', np.broadcast_to(np.cos(a * 2), (4, 10)), np.broadcast_to(A_(0, .4, .75, 1)[:, None], (4, 10))), np.broadcast_to(A_(.62, .92, 1, .82)[:, None, None], (4, 10, 1)) * W3, w, flip=True, apex=True)
    P = np.array([np.stack([q * R * np.cos(a), q * R * np.sin(a), z * R + 0 * a], -1) for q, z in ((.07, -.15), (.24, -.075), (.31, -.02))]); m.grid(P @ B + o, uvr('sepal', np.broadcast_to(np.cos(a * 4), (3, 10)), np.broadcast_to(A_(0, .5, 1)[:, None], (3, 10))), .85, w, flip=True)
def daisy_a(lod, heads=True):
    r = np.random.default_rng(8); H = []
    for i in range(11): a = i * GA + r.uniform(-.2, .2); q = .20 * math.sqrt((i + .4) / 11); h = lerp(.60, .34, (i / 10) ** 1.2) * r.uniform(.94, 1.03); f = D2(a) * r.uniform(.03, .09); H.append((D2(a) * q * .55, D2(a) * q + f + UP * h, unit(UP + D2(a) * r.uniform(.1, .45) + A_(0, -.18, 0)), r.uniform(.082, .100)))
    buds = [(D2(2.0) * .05, D2(2.2) * .17 + UP * .37), (D2(4.4) * .05, D2(4.6) * .20 + UP * .30), (D2(.3) * .05, D2(.2) * .21 + UP * .33)]; lv = [(D2(i * GA) * r.uniform(.02, .09), i * GA + r.uniform(-.3, .3), r.uniform(.13, .22), r.uniform(.4, 1.1)) for i in range(26)]
    ro = root(nm('daisy_a', lod)) if heads else None; m = Mesh(); q = lambda b, t, n: np.array([lerp(b - UP * .03, t, k) + (t - b) * A_(1, 1, 0) * (k * k - k) * .8 for k in np.linspace(0, 1, n)]); r = np.random.default_rng(80)
    if lod == 0:
        for b, t, ax, R in H: p = q(b, t - ax * .012, 6); tube(m, p, np.linspace(.0058, .0042, 6), 5, 'stem', .95, .45 * np.linspace(0, 1, 6)[:, None] ** 1.4); heads and daisy_head(m, t, ax, R, r)
        for b, t in buds: tube(m, q(b, t, 5), .0042, 4, 'stem', .95, .4 * np.linspace(0, 1, 5)[:, None]); strew(t + UP * .012, .019, W3, 'sepal', m, 7, st=1.05, w=.4); strew(t + UP * .028, .012, W3, 'daisy', m, 6, st=1.0, w=.4, v=(.6, 1))
        for b, az, L, e in lv: blade(m, b, az, lambda s: lerp(e, -.35, s ** .8), L, L * .17, lambda s: np.interp(s, [0, .4, .72, .9, 1], [.16, .22, 1, .85, .12]), 7, 2, 'daileaf', r.uniform(.8, 1.), (0, .22), fold=.25, wave=.004, nb=UP * .5, serr=.22)
        for i in (0, 1, 3, 4, 6, 8): b, t, ax, R = H[i]; p = q(b, t, 9)[3]; blade(m, p, i * 2.1, lambda s: lerp(1.0, .2, s), .085, .014, lance, 4, 2, 'daileaf', .95, (.15, .25), serr=.3)
        if not heads: return m
        bake_ao([m], .7, .25); obj('daisy_a_mesh', m, 'flora', ro); return
    cut = Mesh()
    if lod == 1:
        for b, t, ax, R in H: ribbon(m, q(b, t, 4), .0062, col=.95); disc_card(cut, t, ax, R * 1.03, 'daiT', 8, R * .26, crown=.012)
        for b, t in buds: ribbon(m, q(b, t, 3), .005); strew(t + UP * .012, .019, W3, 'sepal', m, 3, w=.4)
        for b, az, L, e in lv: blade(m, b, az, lambda s: lerp(e, -.35, s ** .8), L, L * .17, lambda s: np.interp(s, [0, .4, .72, .9, 1], [.16, .22, 1, .85, .12]), 3, 1, 'daileaf', .88, (0, .22), nb=UP * .8)
        obj('daisy_a_lod1_mesh', m, 'flora', ro)
    else:
        cross(cut, 'daiS', *CROP['daiS'], 3, -.02, seg=2, bow=.0)
        for b, t, ax, R in H: disc_card(cut, t, ax, R * 1.05, 'daiT', 5, R * .22, crown=.010)
        disc_card(cut, UP * .055, UP, .215, 'daiR', 6, .035, w=.1)
    obj(f'daisy_a_lod{lod}_leaf', cut, 'leaf', ro)

def bell(m, o, az, down, L, R, r, w, lod=0, col=1.):
    """foxglove bell: hangs out from the spire, spotted inside, lower lip longer"""
    D = D2(az); ax = unit(D * cos(down) - UP * sin(down)); t = np.linspace(0, 1, 5 if lod == 0 else 2); bend = lambda k: o + ax * L * k - UP * L * .10 * k * k; pts = np.array([bend(k) for k in t]); T = unit(np.gradient(pts, axis=0)); low = unit(np.cross(np.cross(ax, -UP), ax)); sd = 6 if lod == 0 else 4; a = np.linspace(0, TAU, sd + 1)
    rf = np.interp(t, [0, .12, .35, .75, .90, 1], [.22, .52, .80, .95, 1.02, 1.26]) * R; Y = np.cross(T, low); P = pts[:, None] + rf[:, None, None] * (np.cos(a)[None, :, None] * -low + np.sin(a)[None, :, None] * Y[:, None]); lip = .5 - .5 * np.cos(a); P[-1] += ax * L * (.14 * lip ** 2 + .03 * np.cos(a * 4))[:, None]; uv = uvr('bellO', np.broadcast_to(a / PI - 1, P.shape[:2]), np.broadcast_to(t[:, None], P.shape[:2])); k = (.80 + .20 * t)[:, None, None] * np.asarray(col, float) * W3
    m.grid(P, uv, k, w, flip=False)
    if lod: b = m.add(lerp(P[-1, :-1], pts[0], .10), uvr('bellI', np.cos(a[:-1]) * -.45, .74 + .2 * np.sin(a[:-1])), np.asarray(col, float) * .9, w); m.face([(b, b + 1, b + 2), (b, b + 2, b + 3)]); return          # pale mouth
    I = P[[2, 3]].copy(); I[1] = lerp(P[3], P[4], .8); I -= unit(I - pts[[2, 4]][:, None]) * .0035; m.grid(I, uvr('bellI', np.broadcast_to(a / PI - 1, (2, sd + 1)), np.broadcast_to(A_(.40, .97)[:, None], (2, sd + 1))), A_(.70, 1)[:, None, None] * np.asarray(col, float) * W3, w, flip=True)
    b = m.add(bend(t[1])[None], uvr('bellI', A_(.0), A_(.1)), .5, w); ring = m.add(I[0], uvr('bellI', a / PI - 1, np.full(sd + 1, .40)), .70, w); m.face([(b, ring + i, ring + i + 1) for i in range(sd)])
    for i in range(2): q = PI * i + PI / 2; rr = R * .5; p = bend(.03) + (np.cos(q) * -low + np.sin(q) * Y[0]) * rr * .55; blade(m, p, az, lambda s: -down + .25 * cos(q) + 0 * s, L * .26, R * .34, lambda s: np.interp(s, [0, .5, 1], [.55, 1, .05]), 2, 1, 'sepal', .95, (w, w), nb=(np.cos(q) * -low + np.sin(q) * Y[0]) * 2)
def foxglove_a(lod):
    SP = [((0, 0), 1.50, A_(.05, -.03, 0), 21, 1), ((-.17, .08), 1.16, A_(-.09, .04, 0), 14, 2), ((.15, .12), .84, A_(.08, .05, 0), 9, 3)]; ro = root(nm('foxglove_a', lod)); m = Mesh(); cut = Mesh()
    for (x, y), H, ln, n, sd in SP:
        r = np.random.default_rng(40 + sd); f = lambda t: A_(x, y, 0) + UP * (H * t - .04 * (1 - t)) + ln * t * t + A_(.018 * sin(t * 5 + sd), .012 * cos(t * 4), 0) * t
        if lod == 2: cross(cut, 'foxS1' if sd != 2 else 'foxS2', H * 1.02, H * .30, 3, -.02, rot=sd * .6, o=(x, y), seg=2, lean=ln, w=(0, .6)); continue
        ns = 11 if lod == 0 else 3; tube(m, [f(k / ns) for k in range(ns + 1)], np.linspace(.0145, .0035, ns + 1), 5 if lod == 0 else 3, 'stem', .95, .6 * np.linspace(0, 1, ns + 1)[:, None] ** 1.5); face = -PI / 2 + r.uniform(-.4, .4)
        for i in range(n):
            t = lerp(.40, .885, (i / n) ** .92); az = face + (i * GA % TAU - PI) * .60; k = (i / n); s = lerp(1, .52, k ** 1.3) * r.uniform(.93, 1.05); dn = rad(lerp(46, 18, k)) + r.uniform(-.12, .12); bell(m, f(t) + D2(az) * .008, az, dn, .118 * s, .036 * s, r, .6 * t ** 1.5 + .06, lod, A_(1, lerp(.94, 1, k), 1) * r.uniform(.88, 1.))
        nb_ = 11 if lod == 0 else 1
        for i in range(nb_): k = i / nb_; t = lerp(.89, .995, k); az = face + (i * GA % TAU - PI) * .8; q = lerp(.017, .006, k); strew(f(t) + D2(az) * (q * 1.1) , q, lerp(A_(1, .95, 1), A_(1, 1, .9), k), 'bellO' if k < .35 and lod == 0 else 'sepal', m, 4 if lod == 0 else 3, D2(az) * .8 * (lod == 0) + UP * lerp(-.2 if lod == 0 else 1, .8, k), 1.5 if lod == 0 else 2.6, .6)
    r = np.random.default_rng(44)
    for i in range((14, 12, 0)[lod]):
        az = i * GA; e0 = r.uniform(.45, 1.1); L = r.uniform(.30, .42); tw = r.uniform(-.2, .2); c = r.uniform(.84, 1.); blade(m, A_(.0, .05, 0) + D2(az) * .06, az, lambda s: lerp(e0, -.55, s ** .9), L, L * .20, petiolate(lance, .15), 6 if lod == 0 else 2, 4 if lod == 0 else 1, 'foxleaf', c, (0, .3), fold=.35, wave=.008, ph=i, quilt=.004 if lod == 0 else 0, tw=tw, nb=UP * .4)
    if lod == 0:
        for i, (k, (x, y), H, ln) in enumerate(((.13, *SP[0][:3]), (.22, *SP[0][:3]), (.31, *SP[0][:3]), (.18, *SP[1][:3]), (.30, *SP[1][:3]), (.22, *SP[2][:3]))): az = i * 2.2 + 1; blade(m, A_(x, y, H * k) + ln * k * k, az, lambda s: lerp(.9, -.4, s), .24 * (1 - k), .046 * (1 - k), lance, 5, 2, 'foxleaf', .95, (.1, .3), fold=.35, wave=.005, quilt=.003)
        bake_ao([m], .7, .25); obj('foxglove_a_mesh', m, 'flora', ro); return
    if lod == 1: obj('foxglove_a_lod1_mesh', m, 'flora', ro)
    else: disc_card(cut, A_(0, .05, .16), UP, .40, 'foxT', 8, .11, w=.2); cross(cut, 'foxR', *CROP['foxR'], 3, -.02, w=(0, .2)); obj('foxglove_a_lod2_leaf', cut, 'leaf', ro)

def wild_head(m, o, ax, R, r, w=.5):
    ax, X, Y = frame(ax); B = np.stack([X, Y, ax])
    for i in range(4):
        inn = i % 2; az = PI / 2 * i + r.uniform(-.12, .12); S0, U = SU(6, 7); f = r.uniform(0, 6, 4); S = S0 * (1 - .34 * np.abs(U) ** 3.0 + .03 * np.sin(U * 9 + f[0])); wd = R * .80 * (.18 + .82 * np.sin(PI / 2 * cl(S0 * 1.15) ** .85)); fan = np.sin(U * 9 + f[1]) * .6 + np.sin(U * 17 + f[2]) * .4; cr = np.sin(S0 * 13 + U * 5 + f[3]) * np.sin(U * 8 - S0 * 6); dn = R * sst(.1, .9, S0) * (.035 * fan + .035 * cr)
        e0, e1, e2 = (.25 + .25 * inn, .95 + .25 * inn, -.15 + .35 * inn); P = sweep(path(R * .05, .004 * inn, lambda s: lerp(lerp(e0, e1, np.sin(PI * s * .55)), e2, sst(.5, 1, s)), R * 1.02), S, U, wd, .75 / R, az, r.uniform(-.15, .15), dn); m.grid(P @ B + o, uvr('poppy', U * .98, S0), r.uniform(.88, 1.) * (1 + cl(.14 * fan + .12 * cr, -.2, .05))[..., None] * W3, w)
    strew(o + ax * R * .15, R * .10, W3 * 1., 'popleaf', m, 6, ax, 1.4, w); strew(o + ax * R * .30, R * .125, W3, 'dark', m, 6, ax, .32, w, (.5, 1))
    for i in range(12): d = D2(i * GA); q = r.uniform(.17, .27) * R; p = o + (d * q + UP * R * r.uniform(.16, .28)) @ B; strew(p, R * .032, W3, 'dark', m, 3, ax, 1.4, w, (.5, 1)); b = m.add(np.array([o + (d * R * .06) @ B - X * .001, o + (d * R * .06) @ B + X * .001, p]), uvr('dark', A_(0, .1, .05), A_(.1, .1, .4)), 1., w); m.face((b, b + 1, b + 2))
def poppywild_a(lod, heads=True):
    r = np.random.default_rng(17); H = [(D2(a) * q * .4, D2(a) * q + UP * h, unit(UP + D2(a) * tl + A_(0, -.25, 0)), R) for a, q, h, tl, R in ((.4, .05, .70, .25, .135), (2.2, .17, .60, .5, .125), (4.1, .19, .54, .45, .130), (5.4, .21, .63, .4, .118), (3.1, .27, .42, .7, .105), (1.1, .25, .46, .6, .112))]
    buds = [(D2(a) * .06, D2(a) * q + UP * h, a) for a, q, h in ((1.6, .13, .56), (4.8, .10, .47), (3.6, .11, .64), (.0, .24, .38))]; lv = [(D2(i * GA) * .03, i * GA + r.uniform(-.2, .2), r.uniform(.22, .32), r.uniform(.5, 1.15)) for i in range(9)]
    ro = root(nm('poppywild_a', lod)) if heads else None; m = Mesh(); cut = Mesh(); q = lambda b, t, n: np.array([lerp(b - UP * .03, t, k) + (t - b) * A_(1, 1, 0) * (k * k - k) * .9 + A_(.012 * sin(k * 6 + t[0] * 40), .01 * sin(k * 5), 0) * k * (1 - k) * 4 for k in np.linspace(0, 1, n)]); r = np.random.default_rng(70)
    def crook(b, t, a, n): p = q(b, t, n); return np.vstack([p, t + D2(a) * .024 + UP * .018, t + D2(a) * .056 + UP * .008, t + D2(a) * .064 - UP * .014])
    if lod == 0:
        for b, t, ax, R in H: p = q(b, t, 8); wf = .5 * np.linspace(0, 1, 8) ** 1.4; tube(m, p, np.linspace(.0062, .0040, 8), 5, 'stem', .95, wf[:, None]); hairs(m, p, .005, 20, .013, r, w=wf, wd=.0008); heads and wild_head(m, t, ax, R, r)
        for b, t, a in buds: p = crook(b, t, a, 6); tube(m, p, .0040, 4, 'stem', .95, .45 * np.linspace(0, 1, len(p))[:, None]); strew(p[-1] - UP * .026, .0205, W3, 'sepal', m, 8, UP * -1 + D2(a) * .2, 1.6, .45); hairs(m, np.array([p[-1], p[-1] - UP * .05]), .019, 16, .010, r, w=.45, wd=.0008)
        for b, az, L, e in lv: lobed(m, b, az, lambda s: lerp(e, -.4, s ** .9), L, L * .30, r, r.uniform(.84, 1.), (0, .3), 4, 4, 2)
        if not heads: return m
        bake_ao([m], .7, .25); obj('poppywild_a_mesh', m, 'flora', ro); return
    if lod == 1:
        for b, t, ax, R in H:
            ribbon(m, q(b, t, 4), .0062); X = frame(ax); B = np.stack([X[1], X[2], X[0]]); a = np.linspace(0, TAU, 9); P = np.array([np.stack([k * R * np.cos(a), k * R * np.sin(a), z * R + .02 * R * np.sin(a * 4 + 1) * (k > .9)], -1) for k, z in ((.10, .02), (.62, .24), (1.0, .56))]); cut.grid(P @ B + t, uvr('popT', np.array([k * np.cos(a) for k in (.10, .62, 1.0)]), np.array([.5 + .5 * k * np.sin(a) for k in (.10, .62, 1.0)])), 1., .5, nb=ax * .8)
        for b, t, a in buds: p = crook(b, t, a, 3); ribbon(m, p[[0, 1, 2, 4]], .0048); strew(p[-1] - UP * .026, .0205, W3, 'sepal', m, 3, UP * -1, 1.6, .45)
        for b, az, L, e in lv: blade(cut, b, az, lambda s: lerp(e, -.4, s ** .9), L, L * .30, lambda s: 1 + 0 * s, 4, 1, 'popL', 1., (0, .3), nb=UP * .8, umax=1.)
        obj('poppywild_a_lod1_mesh', m, 'flora', ro)
    else:
        cross(cut, 'popS', *CROP['popS'], 3, -.02, seg=2)
        for b, t, ax, R in H: disc_card(cut, t + ax * R * .16, ax, R * 1.0, 'popT', 7, -R * .40)
        for b, az, L, e in lv[:7]: blade(cut, b, az, lambda s: lerp(e, -.4, s ** .9), L, L * .30, lambda s: 1 + 0 * s, 2, 1, 'popL', 1., (0, .3), nb=UP * .8, umax=1.)
    obj(f'poppywild_a_lod{lod}_leaf', cut, 'leaf', ro)

def fmn_flower(m, p, ax, R, r):
    ax, X, Y = frame(ax); P = [p - ax * .003]; UVv = [(0, .5)]; F = []; tn = lerp(A_(1, 1, 1), A_(1, .82, .92), r.random() ** 4) * r.uniform(.9, 1.)
    for j in range(5):
        c = TAU * j / 5 + .3
        for da, rr, z in ((-.60, .55, 0), (-.36, .96, .05), (0, 1.0, .12), (.36, .96, .05), (.60, .55, 0)): k = c + da; P.append(p + R * rr * (cos(k) * X + sin(k) * Y) + ax * R * (z + .05)); UVv.append((rr * .93 * cos(k - .3), .5 + .5 * rr * .93 * sin(k - .3)))
        o_ = 1 + j * 5; F += [(0, o_, o_ + 2), (o_, o_ + 1, o_ + 2), (0, o_ + 2, o_ + 4), (o_ + 2, o_ + 3, o_ + 4)]
    UVv = np.array(UVv); b0 = m.add(np.array(P), uvr('fmn', UVv[:, 0], UVv[:, 1]), tn, .4, nb=ax * 1.5); m.face(np.array(F) + b0)
    return X
def forgetmenot_a(lod):
    r = np.random.default_rng(23); ST = []
    for i in range(20):
        q = .28 * math.sqrt((i + .3) / 20); a = i * GA; h = lerp(.30, .15, q / .28) * r.uniform(.88, 1.06); b = D2(a) * q * .75; t = D2(a) * (q + .03) + UP * h; fl = []
        for k in range(6): d = D2(k * GA + i); fl.append((t + d * .019 * math.sqrt(k) * 1.15 + UP * (r.uniform(-.006, .008) - .006 * k * .6), unit(UP + d * .32 * math.sqrt(k) + rnd3(r, .15)), r.uniform(.0165, .0205)))
        ST.append((b, t, fl, a))
    lv = [(D2(i * GA) * .27 * math.sqrt((i + .2) / 78), i * GA + r.uniform(-.6, .6), r.uniform(.085, .14), r.uniform(.3, 1.15)) for i in range(78)]; ro = root(nm('forgetmenot_a', lod)); m = Mesh(); cut = Mesh(); q = lambda b, t, n: np.array([lerp(b - UP * .02, t, k) for k in np.linspace(0, 1, n)]) + np.array([A_(.012 * sin(k * 5 + b[0] * 50), .010 * sin(k * 4 + b[1] * 50), 0) * k * (1 - k) * 4 for k in np.linspace(0, 1, n)])
    r = np.random.default_rng(230)
    if lod == 0:
        for b, t, fl, a in ST:
            tube(m, q(b, t - UP * .012, 5), .0030, 3, 'stem', .95, .4 * np.linspace(0, 1, 5)[:, None])
            for p, ax, R in fl:
                X = fmn_flower(m, p, ax, R, r); s_ = m.add(np.array([t - UP * .014 - X * .0009, t - UP * .014 + X * .0009, p - ax * .003]), uvr('stem', A_(0, .2, .1), A_(.5, .5, .7)), .9, .4); m.face((s_, s_ + 1, s_ + 2))
            for k in range(1): p = t + D2(a + k * 1.3) * (.024 + .008 * k) + UP * (.006 - .008 * k); strew(p, .0052, A_(1, .72, .95), 'fmn', m, 4, UP + D2(a), 1.2, .4, (.86, 1.))
            blade(m, lerp(b, t, .55), a * 2.3, lambda s: lerp(.9, .1, s), .06, .0095, lance, 3, 2, 'fmnleaf', .95, (.15, .25))
        for b, az, L, e in lv: blade(m, b, az, lambda s: lerp(e, -.25, s), L, L * .16, lambda s: np.maximum(np.sin(PI * cl(s * .95 + .04) ** 1.15), .12), 4, 2, 'fmnleaf', r.uniform(.78, 1.), (0, .18), fold=.25, nb=UP * .5)
        bake_ao([m], .7, .2); obj('forgetmenot_a_mesh', m, 'flora', ro); return
    def cluster(t, a, fl, n): disc_card(cut, np.mean([f[0] for f in fl], 0), UP + D2(a) * .15, .068, 'fmnT', n, .016, rot=a, crown=.004)
    if lod == 1:
        for b, t, fl, a in ST:
            ribbon(m, q(b, t, 2), .0042)
            cluster(t, a, fl, 6)
        for b, az, L, e in lv[:62]: blade(m, b, az, lambda s: lerp(e, -.25, s), L, L * .17, lambda s: np.interp(s, [0, .5, 1], [.35, 1, .1]), 2, 1, 'fmnleaf', .86, (0, .18), nb=UP * .8)
        obj('forgetmenot_a_lod1_mesh', m, 'flora', ro); obj('forgetmenot_a_lod1_leaf', cut, 'leaf', ro)
    else:
        cross(cut, 'fmnS', *CROP['fmnS'], 3, -.01, w=(0, .3)); 
        for b, t, fl, a in ST: cluster(t, a, fl, 4)
        for b, az, L, e in lv[4:15]: blade(cut, b * .5, az, lambda s: lerp(e * .6, -.25, s), .23, .034, lambda s: np.interp(s, [0, .5, 1], [.35, 1, .1]), 2, 1, 'fmnleaf', .80, (0, .18), nb=UP * .8)
        obj('forgetmenot_a_lod2_leaf', cut, 'leaf', ro)

def lilypad_a(lod):
    ro = root(nm('lilypad_a', lod)); m = Mesh()
    for i, (x, y, R, rot, z, cu) in enumerate(((0, 0, .46, .4, .020, None), (.80, .22, .38, 2.5, .013, None), (-.62, .52, .40, 4.4, .016, None), (.20, .78, .31, 1.5, .010, None), (-.46, -.62, .33, 5.5, .012, None), (.50, -.55, .27, 3.4, .008, 2.4))):
        r = np.random.default_rng(60 + i); lilypad(m, (x, y), R, rot, r, 25 if lod == 0 else 12, 4 if lod == 0 else 2, z, cu, under=lod == 0 and cu is not None, w=.03, col=[1., .92, .97, .88, .95, .9][i])
        if lod == 0: tube(m, np.array([(x, y, z - .004), (x * .85, y * .85, -.30)]), .008, 3, 'stem', A_(.9, .7, .65), 0.)
    if lod == 0: bake_ao([m], .5, .3, ground=False)
    obj(nm('lilypad_a', lod) + '_mesh', m, 'flora', ro)

# ---------------------------------------------------------------- LOD sprites: albedo renders of the LOD0 geometry
CROP = {}                                                       # slot -> (height, width) in units of its standing card
def sprites(img, base, only):
    """orthographic emission renders of LOD0 parts into the reserved atlas slots"""
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 24; sc.cycles.device = 'CPU'; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 1; sc.render.film_transparent = True; sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.threads_mode = 'FIXED'; sc.render.threads = 4
    em = bpy.data.materials.new('emit'); N, L = em.node_tree.nodes, em.node_tree.links; N.clear(); t = N.new('ShaderNodeTexImage'); t.image = img; v = N.new('ShaderNodeVertexColor'); v.layer_name = 'Color'; x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1; e = N.new('ShaderNodeEmission'); o = N.new('ShaderNodeOutputMaterial'); L.new(t.outputs[0], x.inputs[6]); L.new(v.outputs[0], x.inputs[7]); L.new(x.outputs[2], e.inputs[0]); L.new(e.outputs[0], o.inputs[0])
    cd = bpy.data.cameras.new('c'); cd.type = 'ORTHO'; cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam; tmp = os.path.join(tempfile.gettempdir(), f'sylv_fl_{os.getpid()}.png'); hid = [q for q in bpy.data.objects if q.type == 'MESH']
    for q in hid: q.hide_render = True
    def shoot(slot, ob, view, cx, cy, W, H, spin=0., bo=1.4):
        """view: top looks down -Z, front looks along +Y. (cx, cy) = centre of the frame"""
        me = ob.data; mats = list(me.materials); me.materials.clear(); me.materials.append(em); ob.hide_render = False; ob.rotation_euler = (0, 0, spin); x0, y0, x1, y1 = AT.SLOTS[slot]; w, h = x1 - x0, y1 - y0
        cam.location, cam.rotation_euler = ((cx, cy, 5), (0, 0, 0)) if view == 'top' else ((cx, -5, cy), (PI / 2, 0, 0)); sc.render.resolution_x, sc.render.resolution_y = w - 4, h - 4; cd.ortho_scale = max(W, H * (w - 4) / (h - 4)) if w >= h else max(H, W * (h - 4) / (w - 4)); sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1
        sc.render.filepath = tmp; bpy.ops.render.render(write_still=True); im = bpy.data.images.load(tmp, check_existing=False); a = np.zeros((h - 4) * (w - 4) * 4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h - 4, w - 4, 4)[::-1]; bpy.data.images.remove(im); ob.hide_render = True; ob.rotation_euler = (0, 0, 0); me.materials.clear(); [me.materials.append(k) for k in mats]
        A = np.pad(a[..., 3], 2); C = np.pad(a[..., :3], ((2, 2), (2, 2), (0, 0))); AT.put(slot, AT.bleed(C, A), cl(A * bo)); s = cd.ortho_scale; q = s / max(w - 4, h - 4); CROP[slot] = (q * (h - 4), q * (w - 4))
    def temp(fn): m = Mesh(); fn(m); bake_ao([m], .6, .2, 20, False); return obj('tmp', m, 'flora', None)
    g = bpy.data.objects.get; r = lambda s: np.random.default_rng(s); O = A_(0, 0, 0)
    def front(slot, name, W, H, spin=0.): shoot(slot, g(name), 'front', 0, H / 2 - .02, W, H, spin)
    if g('daisy_a_mesh'): shoot('daiS', temp(lambda m: m.__dict__.update(daisy_a(0, False).__dict__)), 'front', 0, .2775 - .02, .74, .555); T = temp(lambda m: daisy_head(m, O, UP, .1, r(2))); shoot('daiT', T, 'top', 0, 0, .206, .206, bo=1.); front_leaves = temp(lambda m: [blade(m, D2(i * GA) * .05, i * GA, lambda s: lerp(.6, -.35, s), .19, .032, lambda s: np.interp(s, [0, .4, .72, .9, 1], [.16, .22, 1, .85, .12]), 7, 2, 'daileaf', .9) for i in range(24)]); shoot('daiR', front_leaves, 'top', 0, 0, .50, .50)
    if g('poppywild_a_mesh'): shoot('popS', temp(lambda m: m.__dict__.update(poppywild_a(0, False).__dict__)), 'front', 0, .38, .80, .80); shoot('popT', temp(lambda m: wild_head(m, O, UP, .1, r(3))), 'top', 0, 0, .19, .19); shoot('popL', temp(lambda m: lobed(m, A_(0, -.15, 0), PI / 2, lambda s: 0 * s, .30, .30 * .28, r(4), .95, n=4, ns=5, nl=2)), 'top', 0, .0, .14, .308)
    def fcluster(m):
        q = r(9)
        for k in range(6): d = D2(k * GA + .4); fmn_flower(m, d * .019 * math.sqrt(k) * 1.15 - UP * .006 * k, unit(UP + d * .32 * math.sqrt(k)), .0195, q)
    if g('forgetmenot_a_mesh'): front('fmnS', 'forgetmenot_a_mesh', .80, .40); shoot('fmnT', temp(fcluster), 'top', 0, 0, .136, .136, bo=1.2)
    if g('foxglove_a_mesh'):
        def spire(H, n, sd):
            def fn(m):
                q = r(sd); f = lambda t: UP * (H * t - .02) + A_(.012 * sin(t * 5 + sd), 0, 0) * t; tube(m, [f(k / 12) for k in range(13)], np.linspace(.0155, .0045, 13), 6, 'stem', .95)
                for i in range(n): t = lerp(.40, .885, (i / n) ** .92); az = PI / 2 + (i * GA % TAU - PI) * .82; k = i / n; s = lerp(1, .52, k ** 1.3); bell(m, f(t) + D2(az) * .008, az, rad(lerp(46, 18, k)), .112 * s, .038 * s, q, .5, 0, W3 * q.uniform(.88, 1.))
                for i in range(13): k = i / 13; q2 = lerp(.017, .006, k); az = i * GA; strew(f(lerp(.89, .995, k)) + D2(az) * q2 * 1.1, q2, W3, 'bellO' if k < .35 else 'sepal', m, 5, D2(az) * .8 + UP * lerp(-.2, .8, k), 1.5, .6)
            return fn
        shoot('foxS1', temp(spire(1.5, 23, 1)), 'front', 0, .765 - .02, .44, 1.53); shoot('foxS2', temp(spire(1.16, 16, 2)), 'front', 0, .592 - .02, .35, 1.184)
        def ros(m):
            q = r(44)
            for i in range(14): e0 = q.uniform(.45, 1.1); L = q.uniform(.30, .42); blade(m, D2(i * GA) * .06, i * GA, lambda s: lerp(e0, -.55, s ** .9), L, L * .20, petiolate(lance, .15), 8, 4, 'foxleaf', q.uniform(.84, 1.), (0, .3), fold=.35, wave=.008, ph=i, quilt=.004)
        T = temp(ros); shoot('foxT', T, 'top', 0, 0, .86, .86); shoot('foxR', T, 'front', 0, .29 - .02, .87, .58)
    for q in [q for q in bpy.data.objects if q.name.startswith('tmp')]: bpy.data.objects.remove(q)
    bpy.data.objects.remove(cam); bpy.data.materials.remove(em); COUNTS.pop('tmp', None); [COUNTS.pop(k) for k in list(COUNTS) if k.startswith('tmp')]
    for q in hid: q.hide_render = False
    if os.path.exists(tmp): os.remove(tmp)

def fix_morph_normals(path_):
    """Blender writes the normals of each key as if it were used alone. The engine blends closed = a, mid = 4a(1-a): rewrite base and target normals
    so that N(a) is exact at a = 0, .5 and 1 (computed on the exported vertices)."""
    b = bytearray(open(path_, 'rb').read()); jl = struct.unpack_from('<I', b, 12)[0]; J = json.loads(b[20:20 + jl]); off = 20 + jl + 8; T = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}; C = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}
    def acc(i): a = J['accessors'][i]; assert 'sparse' not in a; v = J['bufferViews'][a['bufferView']]; assert 'byteStride' not in v; n = C[a['type']]; return np.frombuffer(b, T[a['componentType']], a['count'] * n, off + v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, n)
    for me in J['meshes']:
        for p in me['primitives']:
            if 'targets' not in p: continue
            P = acc(p['attributes']['POSITION']).astype(float); c, m = [acc(t['POSITION']).astype(float) for t in p['targets']]; F = acc(p['indices']).reshape(-1, 3).astype(int); key = np.hstack([P, c, m, acc(p['attributes']['NORMAL']) * .01]); n0, n1, nm_ = [vnormals(X, F, key) for X in (P, P + c, P + .5 * c + m)]
            use = np.bincount(F.ravel(), minlength=len(P)); H = F[(use[F] == 1).all(1)]                       # bristles: lit along their own direction
            for X, nn in ((P, n0), (P + c, n1), (P + .5 * c + m, nm_)):
                L_ = np.stack([np.linalg.norm(X[H[:, i]] - X[H[:, i - 1]], axis=1) for i in range(3)], 1); q = L_.argmin(1); r_ = np.arange(len(H)); a, b_, tip_ = H[r_, q - 1], H[r_, q], H[r_, (q + 1) % 3]; nn[H] = unit(X[tip_] - (X[a] + X[b_]) / 2)[:, None]
            for i, v in ((p['attributes']['NORMAL'], n0), (p['targets'][0]['NORMAL'], n1 - n0), (p['targets'][1]['NORMAL'], nm_ - (n0 + n1) / 2)): acc(i)[:] = v.astype(np.float32)
    import re                                                    # Blender made cone.001 etc. unique: restore the contract names
    for k in ('nodes', 'meshes'):
        for x in J[k]: x['name'] = re.sub(r'\.\d{3}$', '', x['name'])
    j = json.dumps(J, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4); rest = bytes(b[20 + jl:]); open(path_, 'wb').write(struct.pack('<4sIIII', b'glTF', 2, 20 + len(j) + len(rest), len(j), 0x4E4F534A) + j + rest)

BUD = dict(poppy=(20000,), sunflower=(20000,), waterlily=(20000,), foxglove_a=(5000, 600, 150), daisy_a=(5000, 600, 150), poppywild_a=(5000, 600, 150), forgetmenot_a=(5000, 600, 150), lilypad_a=(1500, 300))
MAKE = dict(poppy=lambda l: poppy(), sunflower=lambda l: sunflower(), waterlily=lambda l: waterlily(), foxglove_a=foxglove_a, daisy_a=daisy_a, poppywild_a=poppywild_a, forgetmenot_a=forgetmenot_a, lilypad_a=lilypad_a)
if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in (sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []) if '=' in a); only = [x for x in args.get('only', '').split(',') if x]; bpy.ops.wm.read_factory_settings(use_empty=True)
    if bpy.context.scene.world is None: bpy.context.scene.world = bpy.data.worlds.new('w')
    import addon_utils; addon_utils.enable('cycles')
    key = hashlib.md5(open(AT.__file__, 'rb').read()).hexdigest()[:12]; cache = os.path.join(tempfile.gettempdir(), f'sylvaile_flowers_atlas_{key}.npy')
    if os.path.exists(cache): AT.IMG[:] = np.load(cache)
    else: AT.build(); np.save(cache, AT.IMG)
    img = bpy.data.images.new('flower_atlas', AT.N, AT.N, alpha=True); img.alpha_mode = 'CHANNEL_PACKED'
    def push(): img.pixels.foreach_set(AT.IMG[::-1].ravel()); img.update(); img.pack()
    push(); MAT.update(leaf=material('leaf_plants', .62, img, True), flora=material('plant_flora', .6, img), petal=material('plant_petal', .5, img), stem=material('plant_stem', .6, img), cone=material('glow_cone', .55, img, emit=(.03, .012, .0015))); todo = [k for k in MAKE if not only or k in only]
    for k in todo: MAKE[k](0); print('BUILT', k, flush=True)
    sprites(img, None, only); push()
    for k in todo:
        for l in range(1, len(BUD[k])): MAKE[k](l)
    out = args.get('out') or (os.path.join(tempfile.gettempdir(), 'flowers_part.glb') if only else os.path.join(ROOT, 'public/models/flowers.glb')); tmp = os.path.join(tempfile.gettempdir(), f'flowers_{os.getpid()}.glb')
    if not only and 'out' not in args: bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'flowers.blend'))
    bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_yup=True, export_apply=False, export_attributes=True, export_draco_mesh_compression_enable=False, export_lights=False, export_cameras=False, export_vertex_color='ACTIVE',
        export_morph=True, export_morph_normal=True, export_try_sparse_sk=False, export_animations=False, export_image_format='WEBP', export_image_quality=90, export_tangents=False)
    fix_morph_normals(tmp); import shutil; shutil.move(tmp, out)
    for k, v in COUNTS.items(): b, l = (k[:-5], int(k[-1])) if '_lod' in k else (k, 0); print('TRIS', k, v, '/', BUD[b][l], '' if v <= BUD[b][l] else '  <<<< OVER')
    for k in ('poppy', 'sunflower', 'waterlily'):
        ro = bpy.data.objects.get(k)
        if ro: c = next(c for c in ro.children if c.name.startswith('cone')); print('PAD', k, round(max(v.co.z for v in c.data.vertices), 3))
    print('GLB', out, os.path.getsize(out) // 1024, 'KB')
