"""trees.glb generator. Wood = analytic strands (root -> trunk -> limb) fused as a smooth-union SDF, polygonised with OpenVDB,
decimated, then UV'd per face from the owning strand so bark always follows the grain. Foliage = bent sprig cards in layered pads.
  Blender -b --factory-startup -P blender/trees.py [-- only=tree_giant_a,log_a]   (only= skips the export of others)"""
import bpy, os, sys, math, time, numpy as np, openvdb
from mathutils import Vector
from mathutils.bvhtree import BVHTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import trees_tex as T
UP = np.array([0, 0, 1.])
TILE = 2.0                                   # world size of one bark tile
V = lambda *a: np.array(a, float)
def unit(v): return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)
def lerp(a, b, t): return a + (b - a) * t
def sstep(a, b, x): return T.sstep(a, b, x)
def polar(a, r=1., z=0.): return np.array([math.cos(a) * r, math.sin(a) * r, z])

# =============================================================== strands
def spline(P, R, step):
    P, R = np.array(P, float), np.array(R, float)
    Pe = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); Re = np.concatenate([[R[0]], R, [R[-1]]])
    X, W = [], []
    for i in range(1, len(Pe) - 2):
        n = max(2 if step < .7 else 1, int(np.linalg.norm(Pe[i + 1] - Pe[i]) / step)); t = np.arange(n)[:, None] / n
        a, b, c, d = Pe[i - 1], Pe[i], Pe[i + 1], Pe[i + 2]
        X.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
        t = t[:, 0]; W.append(lerp(Re[i], Re[i + 1], t * t * (3 - 2 * t)))
    return np.vstack(X + [P[-1:]]), np.concatenate(W + [R[-1:]])

class Strand:
    def __init__(s, P, R, step=.22, lobes=0, amp=0., twist=0., phase=0., flat=None):
        s.P, s.R = spline(P, R, step); n = len(s.P)
        d = np.diff(s.P, axis=0); s.L = np.linalg.norm(d, axis=1); s.s = np.concatenate([[0], np.cumsum(s.L)])
        t = np.vstack([d[:1], d[:-1] + d[1:], d[-1:]]); s.T = unit(t)
        ref = UP if abs(s.T[0][2]) < .8 else V(1, 0, 0)
        N = [unit(np.cross(np.cross(s.T[0], ref), s.T[0]))]
        for i in range(1, n):
            a = N[-1] - s.T[i] * np.dot(N[-1], s.T[i]); N.append(unit(a))
        s.N = np.array(N); s.B = np.cross(s.T, s.N)
        s.lobes, s.amp, s.twist, s.phase = lobes, amp, twist, phase
        rm = np.average(s.R[:-1], weights=s.L * s.R[:-1])
        s.rep = max(1, round(2 * math.pi * rm / TILE))
        ds = s.L * s.rep / np.clip(2 * math.pi * .5 * (s.R[1:] + s.R[:-1]), .55 * TILE * .5, 1e9)
        s.v = np.concatenate([[0], np.cumsum(ds)]) + phase * .37
    def seg(s, i, Q):
        """distance, segment param, theta for points Q against segment i (Q (...,3))"""
        a = s.P[i]; ab = s.P[i + 1] - a; q = Q - a
        t = np.clip(q @ ab / (ab @ ab + 1e-12), 0, 1); r = q - t[..., None] * ab
        d = np.sqrt((r * r).sum(-1)); N = lerp(s.N[i], s.N[i + 1], t[..., None]); B = lerp(s.B[i], s.B[i + 1], t[..., None])
        th = np.arctan2((r * B).sum(-1), (r * N).sum(-1)); R = lerp(s.R[i], s.R[i + 1], t)
        if s.lobes:
            sv = lerp(s.s[i], s.s[i + 1], t); g = th + s.twist * sv + s.phase
            # soft ropes with sharp creases between them
            w = np.abs(np.cos(.5 * s.lobes * g)) - .62 + .18 * np.sin(2 * g + sv * .9 + s.phase)
            R = R * (1 + s.amp * w * np.clip(d / (R * .5 + 1e-6), 0, 1))
        return d - R, t, th
    def query(s, Q):
        best = np.full(len(Q), 1e9); vv = np.zeros(len(Q)); th = np.zeros(len(Q))
        for i in range(len(s.L)):
            d, t, h = s.seg(i, Q); m = d < best
            best[m] = d[m]; vv[m] = lerp(s.v[i], s.v[i + 1], t[m]); th[m] = h[m]
        return best, vv, th

# =============================================================== SDF solid
class Solid:
    def __init__(s, strands, k=.1, voxel=.09, cut=None, floor=-.45):
        """cut(P)->(n,c) optional distances (>0 = removed), c cut layers"""
        s.S, s.k, s.vox, s.cut, s.floor = strands, k, voxel, cut, floor
    def wood(s, Q):
        acc = np.zeros(len(Q)); D = []
        for st in s.S:
            d, _, _ = st.query(Q); D.append(d); acc += np.exp(np.clip(-d / s.k, -60, 60))
        return -s.k * np.log(acc + 1e-26), np.array(D)
    def grad(s, f, Q, e=.03):
        g = np.stack([f(Q + e * V(*(np.eye(3)[i]))) - f(Q - e * V(*(np.eye(3)[i]))) for i in range(3)], -1); return unit(g)
    def polygonise(s):
        k, h = s.k, s.vox; m = 3 * k + 2.5 * h
        lo = np.min([(st.P - st.R[:, None] * 1.4).min(0) for st in s.S], 0) - 3 * h
        hi = np.max([(st.P + st.R[:, None] * 1.4).max(0) for st in s.S], 0) + 3 * h
        lo[2] = max(lo[2], s.floor - 3 * h)
        n = np.ceil((hi - lo) / h).astype(int) + 1; acc = np.zeros(n, np.float32)
        for st in s.S:
            tmp = {}; 
            a0 = np.clip(np.floor(((st.P - st.R[:, None] * 1.4).min(0) - m - lo) / h).astype(int), 0, n - 1)
            b0 = np.clip(np.ceil(((st.P + st.R[:, None] * 1.4).max(0) + m - lo) / h).astype(int) + 1, 1, n)
            if (b0 <= a0).any(): continue
            D = np.full(b0 - a0, 1e3, np.float32)
            for i in range(len(st.L)):
                r = max(st.R[i], st.R[i + 1]) * 1.4 + m
                p, q = np.minimum(st.P[i], st.P[i + 1]) - r, np.maximum(st.P[i], st.P[i + 1]) + r
                a = np.clip(np.floor((p - lo) / h).astype(int), a0, b0); b = np.clip(np.ceil((q - lo) / h).astype(int) + 1, a0, b0)
                if (b <= a).any(): continue
                G = np.stack(np.meshgrid(*[lo[j] + h * np.arange(a[j], b[j]) for j in range(3)], indexing='ij'), -1)
                d, _, _ = st.seg(i, G); sl = tuple(slice(a[j] - a0[j], b[j] - a0[j]) for j in range(3))
                D[sl] = np.minimum(D[sl], d)
            sl = tuple(slice(a0[j], b0[j]) for j in range(3)); acc[sl] += np.exp(np.clip(-D / k, -60, 60))
        sd = np.where(acc > 1e-12, -k * np.log(np.maximum(acc, 1e-12)), 3 * k + h)
        if s.cut:
            idx = np.argwhere(sd < 2 * h); Q = lo + idx * h
            c = s.cut(Q).max(1); I = tuple(idx.T); sd[I] = np.maximum(sd[I], c)
        sd = np.clip(sd, -4 * h, 4 * h).astype(np.float32)
        g = openvdb.FloatGrid(4 * h); g.copyFromArray(sd, tolerance=0.0)
        P, quads = g.convertToQuads(isovalue=0.0); P = lo + np.asarray(P, float) * h; quads = np.asarray(quads)
        keep = P[quads][:, :, 2].max(1) > s.floor; return P, quads[keep]

def new_mesh(name, P, F):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(p) for p in P], [], [tuple(int(i) for i in f) for f in F]); me.validate(); return me

def decimate(P, F, target, name='tmp'):
    me = new_mesh(name, P, F); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    # keep the biggest connected shells only
    md = ob.modifiers.new('t', 'TRIANGULATE')
    md = ob.modifiers.new('d', 'DECIMATE'); md.ratio = min(1, target / (2 * len(F))); md.use_collapse_triangulate = True
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    n = len(e.vertices); X = np.empty(n * 3); e.vertices.foreach_get('co', X)
    tri = np.array([p.vertices[:] for p in e.polygons if len(p.vertices) == 3])
    bpy.data.objects.remove(ob); return X.reshape(-1, 3), tri

def drop_islands(P, F, frac=.04):
    lab = np.arange(len(P))
    while True:
        m = lab[F].min(1); n = lab.copy()
        for j in range(3): np.minimum.at(n, F[:, j], m)
        n = n[n]
        if (n == lab).all(): break
        lab = n
    fl = lab[F[:, 0]]; u, c = np.unique(fl, return_counts=True); F = F[np.isin(fl, u[c > frac * len(F)])]
    vid, inv = np.unique(F, return_inverse=True); return P[vid], inv.reshape(-1, 3)

def split_borders(P, F, D):
    """cut triangles where the owning strand changes, so bark seams are clean curves lying in the crevices.
    D (nstrand, nvert) distances -> P, F, face label"""
    lab = D.argmin(0); P = list(P); new = {}; out, L = [], []
    def mid(a, b, la, lb):
        k = (min(a, b), max(a, b))
        if k not in new:
            ga, gb = D[la, a] - D[lb, a], D[la, b] - D[lb, b]; t = np.clip(ga / (ga - gb + 1e-12), .12, .88)
            new[k] = len(P); P.append(P[a] * (1 - t) + P[b] * t)
        return new[k]
    for f in F:
        l = lab[f]
        if l[0] == l[1] == l[2]: out.append(tuple(f)); L.append(l[0]); continue
        if len(set(l)) == 2:
            i = 0 if l[1] == l[2] else 1 if l[0] == l[2] else 2; a, b, c = f[i], f[(i + 1) % 3], f[(i + 2) % 3]; la, lb = lab[a], lab[b]
            p, q = mid(a, b, la, lb), mid(a, c, la, lb); out += [(a, p, q), (p, b, c), (p, c, q)]; L += [la, lb, lb]
        else:
            a, b, c = f; p, q, r_ = mid(a, b, l[0], l[1]), mid(b, c, l[1], l[2]), mid(c, a, l[2], l[0]); g = len(P); P.append((P[p] + P[q] + P[r_]) / 3)
            out += [(a, p, g), (a, g, r_), (b, q, g), (b, g, p), (c, r_, g), (c, g, q)]; L += [l[0]] * 2 + [l[1]] * 2 + [l[2]] * 2
    return np.array(P), np.array(out), np.array(L)

# =============================================================== sampling / shading
def fib_dirs(n):
    i = np.arange(n) + .5; z = 1 - i / n; ph = i * 2.399963; r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(ph), r * np.sin(ph), z], -1)
HEMI = fib_dirs(40)
def ao(bvh, P, N, dist, ground=True):
    out = np.empty(len(P)); w = HEMI[:, 2]; W = w.sum()
    for i, (p, n) in enumerate(zip(P, N)):
        t = unit(np.cross(n, UP if abs(n[2]) < .9 else V(1, 0, 0))); b = np.cross(n, t)
        D = HEMI[:, :1] * t + HEMI[:, 1:2] * b + HEMI[:, 2:] * n; o = Vector(p + n * .03); a = 0.
        for d, ww in zip(D, w):
            if ground and d[2] < -.05 and p[2] > 0 and p[2] / -d[2] < dist * .6: a += ww * .75 * (1 - p[2] / -d[2] / (dist * .6)); continue
            h = bvh.ray_cast(o, Vector(d), dist)
            if h[0] is not None: a += ww * (1 - (h[3] / dist) ** 1.0 * .8)
        out[i] = 1 - a / W
    return out

def vnoise(P, f, seed):
    """cheap smooth 3d value noise -1..1"""
    q = P * f + seed * 17.3; i = np.floor(q).astype(int); t = q - i; t = t * t * (3 - 2 * t); o = 0
    for c in range(8):
        k = np.array([c & 1, c >> 1 & 1, c >> 2 & 1]); j = i + k
        h = np.sin(j @ np.array([127.1, 311.7, 74.7]) + seed) * 43758.5453; h = h - np.floor(h)
        o = o + (h * 2 - 1) * np.prod(np.where(k, t, 1 - t), 1)
    return o

MATS = {}
def mat(name, col, nrm=None, leaf=False, rough=.85):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']; b.inputs['Roughness'].default_value = rough
    def tex(f, nc=False):
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(os.path.join(T.OUT, f + '.png'), check_existing=True)
        if nc: t.image.colorspace_settings.name = 'Non-Color'
        return t
    t = tex(col); nt.links.new(t.outputs[0], b.inputs['Base Color'])
    if nrm:
        n = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(tex(nrm, True).outputs[0], n.inputs['Color']); nt.links.new(n.outputs[0], b.inputs['Normal'])
    if leaf:      # alpha > .5 through a Math node = alphaMode MASK for the glTF exporter
        g = nt.nodes.new('ShaderNodeMath'); g.operation = 'GREATER_THAN'; g.inputs[1].default_value = .5
        nt.links.new(t.outputs[1], g.inputs[0]); nt.links.new(g.outputs[0], b.inputs['Alpha'])
    m.use_backface_culling = not leaf; MATS[name] = m; return m
def m_bark(): return mat('bark_tree', 'bark_tree_col', 'bark_tree_nrm')
def m_pine(): return mat('bark_pine', 'bark_tree_col', 'bark_tree_nrm')
def m_wood(): return mat('bark_wood', 'bark_wood_col', 'bark_wood_nrm')
def m_rings(): return mat('bark_rings', 'bark_rings_col', 'bark_rings_nrm')
def m_leaf(): return mat('leaf_broad', 'leaf_broad', leaf=True, rough=.6)
def m_needle(): return mat('leaf_pine', 'leaf_pine', leaf=True, rough=.7)

class Buf:
    """triangle soup with per-corner uv and per-corner normal/colour/wind"""
    def __init__(s): s.P, s.F, s.UV, s.N, s.C, s.W = [], [], [], [], [], []; s.n = 0
    def add(s, P, F, UV, N, C, W=None):
        s.P.append(P); s.F.append(np.asarray(F) + s.n); s.UV.append(UV); s.N.append(N); s.C.append(C); s.W.append(np.zeros(len(P)) if W is None else W); s.n += len(P)
    def tris(s): return sum(len(f) for f in s.F)

def emit(name, parent, buf, material, wind):
    P, F, UV, N, C, W = [np.concatenate(x) for x in (buf.P, buf.F, buf.UV, buf.N, buf.C, buf.W)]
    me = bpy.data.meshes.new(name); nv, nf = len(P), len(F)
    me.vertices.add(nv); me.vertices.foreach_set('co', P.astype(np.float32).ravel())
    me.loops.add(nf * 3); me.loops.foreach_set('vertex_index', F.astype(np.int32).ravel())
    me.polygons.add(nf); me.polygons.foreach_set('loop_start', np.arange(nf, dtype=np.int32) * 3)
    me.update(calc_edges=True)
    uv = me.uv_layers.new(name='UVMap'); uv.data.foreach_set('uv', UV.astype(np.float32).ravel())
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); c = np.ones((nv, 4), np.float32); c[:, :3] = np.clip(C, 0.02, 1); ca.data.foreach_set('color', c.ravel())
    me.color_attributes.active_color = ca
    if wind: a = me.attributes.new('_WIND', 'FLOAT', 'POINT'); a.data.foreach_set('value', np.clip(W, 0, 1).astype(np.float32))
    me.polygons.foreach_set('use_smooth', np.ones(nf, bool)); me.materials.append(material); me.validate()
    me.normals_split_custom_set_from_vertices(unit(N).astype(np.float32).tolist())
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); ob.parent = parent; return ob

def bark_colour(P, N, A, cav, green=1., seed=0, tint=(1, 1, 1)):
    """A = ao, cav = -1 crevice .. +1 ridge"""
    n = vnoise(P, .8, seed); n2 = vnoise(P, 2.7, seed + 5)
    v = np.clip(.10 + .90 * A ** 1.25, 0, 1) * (.80 + .20 * np.clip(cav, -1, 1)) * (.93 + .09 * n2)
    c = v[:, None] * np.array(tint)
    warm = np.clip(cav, 0, 1)[:, None]; deep = np.clip(-cav + (1 - A) * .6, 0, 1)[:, None]
    c *= lerp(np.ones(3), V(1.12, 1.03, .88), warm); c *= lerp(np.ones(3), V(.74, .66, .68), deep)
    c *= lerp(np.ones(3), V(.92, .96, 1.02), (np.clip(n, 0, 1) * .7)[:, None])
    g = (green * (1 - sstep(.1, 3.2, P[:, 2] + n * 1.1)) * (.55 + .45 * n2)).clip(0, 1)[:, None]
    return c * lerp(np.ones(3), V(.76, .98, .60), g)

def build_wood(sol, target, seed, green=1., aod=2.2, tint=(1, 1, 1), extra_bvh=None, cut_mats=None):
    """returns {matkey: Buf}. cut_mats: list of (key, uvfunc(P, faceN)) one per cut layer"""
    P, Q = sol.polygonise(); goal = target; full = P, Q
    for _ in range(5):        # splitting adds triangles: iterate the decimation target until the total fits
        P, F = drop_islands(*decimate(*full, target)); D = sol.wood(P)[1]
        P, F, own_f = split_borders(P, F, D)
        if len(F) <= goal: break
        target *= goal / len(F) * .985
    bvh = BVHTree.FromPolygons(P.tolist(), F.tolist())
    cen = P[F].mean(1); fw = lambda q: sol.wood(q)[0]
    layer = np.full(len(F), -1)
    if sol.cut:
        dw = fw(cen); c = sol.cut(cen); m = c.max(1) > dw + 1e-4; layer[m] = c.argmax(1)[m]
    out = {}
    for L in np.unique(layer):
        own = own_f[layer == L]; f = F[layer == L]; vid, inv = np.unique(f, return_inverse=True); f = inv.reshape(-1, 3); X = P[vid]; ce = X[f].mean(1)
        if L < 0:
            N = sol.grad(fw, X); e = .16; cav = np.clip((fw(X + N * e) - fw(X) - e * .93) / (e * .22), -1.6, 1)
            DD = np.sort(sol.wood(X)[1], 0); seam = np.clip(1 - (DD[1] - DD[0]) / .10, 0, 1) if len(DD) > 1 else 0 * cav
            UV = np.zeros((len(f), 3, 2))
            for k in np.unique(own):
                m = own == k; st = sol.S[k]; _, _, th0 = st.query(ce[m]); _, v, th = st.query(X[f[m]].reshape(-1, 3))
                th = th.reshape(-1, 3); th = th0[:, None] + (th - th0[:, None] + math.pi) % (2 * math.pi) - math.pi
                UV[m] = np.stack([th * st.rep / (2 * math.pi) + st.phase, v.reshape(-1, 3)], -1)
            key = 'bark'
        else:
            key, uvf = cut_mats[L]; N = sol.grad(lambda q: sol.cut(q)[:, L], X, .05); UV = uvf(X[f], N[f].mean(1)); cav = np.zeros(len(X))
        A = ao(bvh, X, N, aod); C = bark_colour(X, N, A, cav, green, seed, tint) * (1 - .42 * seam * np.clip(.55 - cav, .25, 1))[:, None] * lerp(.58, 1, sstep(-.1, 1.4, X[:, 2]))[:, None] if L < 0 else (np.clip(.2 + .8 * A, 0, 1)[:, None] * np.ones(3))
        out.setdefault(key, Buf()).add(X, f, UV.reshape(-1, 2), N, C)
    return out, bvh

def tube(buf, P, R, sides=5, step=.5, tint=1., seed=0, aof=None, green=0., cap=False):
    """thin swept branch"""
    st = Strand(P, R, step); n = len(st.P); a = np.arange(sides) / sides * 2 * math.pi
    ca, sa = np.cos(a), np.sin(a); d = st.N[:, None] * ca[None, :, None] + st.B[:, None] * sa[None, :, None]
    X = (st.P[:, None] + d * st.R[:, None, None]).reshape(-1, 3); N = d.reshape(-1, 3); F, UV = [], []
    for i in range(n - 1):
        for j in range(sides):
            k = (j + 1) % sides; q = [i * sides + j, i * sides + k, (i + 1) * sides + k, (i + 1) * sides + j]
            u0, u1 = j / sides * st.rep, (j + 1) / sides * st.rep; t = [(u0, st.v[i]), (u1, st.v[i]), (u1, st.v[i + 1]), (u0, st.v[i + 1])]
            F += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]; UV += [t[0], t[1], t[2], t[0], t[2], t[3]]
    sh = .62 + .38 * (N[:, 2] * .5 + .5); g = np.linspace(0, 1, n).repeat(sides)
    A = np.clip(sh * lerp(.72, 1., g) * tint, 0, 1); C = A[:, None] * V(1, .97, .93)
    buf.add(X, F, np.array(UV) + [seed * .31, 0], N, C)

# =============================================================== foliage
class Crown:
    def __init__(s, rng, centre, radius): s.rng, s.c, s.r = rng, V(*centre), radius; s.buf = Buf(); s.z0, s.z1 = 1e9, -1e9
    def card(s, p, d, n, L, W, cell, droop, nc, nr, shade, wind0=.25, rows=2, fl=1., hue=0.):
        """p base, d growth dir, n facing; nc/nr = pad centre/radius for the spherical normal"""
        d = unit(d); n = unit(n - d * np.dot(n, d)); t = np.cross(d, n); rng = s.rng
        X, UVv, W_ = [], [], []; cx, cy = (cell % 2) * .5, (cell // 2) * .5; flip = rng.random() < .5
        for i in range(rows + 1):
            f = i / rows; c = p + d * L * f - n * droop * L * f * f * fl
            for sgn in (-1, 1):
                X.append(c + t * sgn * W * .5 + n * (-.10 * W)); u = (.5 + .5 * sgn) if not flip else (.5 - .5 * sgn)
                UVv.append((cx + .004 + .492 * u, cy + .002 + .494 * f)); W_.append(wind0 + (1 - wind0) * f)
        X = np.array(X); UVv = np.array(UVv); F = []
        for i in range(rows): a = 2 * i; F += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
        N = unit(.72 * unit(X - nc) + .34 * unit(X - s.c) + .14 * UP + .12 * n)
        # wind each card so its front face agrees with the spherical normal (double-sided shaders flip normals on back faces)
        if np.dot(np.cross(X[1] - X[0], X[2] - X[0]), N.mean(0)) < 0: F = [(a, c, b) for a, b, c in F]
        # value: dark core and underside -> bright yellow-green crest
        rel = np.linalg.norm((X - nc) / nr, axis=1); up = ((X - nc)[:, 2] / nr[2]).clip(-1, 1.2)
        outer = np.clip(np.linalg.norm((X - s.c) / s.r, axis=1), 0, 1.15)
        k = np.clip(.10 + .36 * sstep(.35, 1.15, rel) + .30 * (up * .5 + .5) + .26 * outer ** 2, .1, 1) * shade
        C = lerp(V(.44, .60, .46), V(1.0, .98, .72), k[:, None]) * (.36 + .66 * k)[:, None]
        C *= V(1 + hue * .10, 1 + hue * .02, 1 - hue * .2)
        s.buf.add(X, F, UVv[np.array(F).ravel()], N, np.clip(C, 0, 1), np.array(W_))
    def pad(s, c, r, cards, size, subs=4, hang=.15):
        """one cloud-like pad = union of flattened ellipsoids; cards cover the shell, denser above"""
        rng = s.rng; c = V(*c); E = [(c, V(r, r, r * .72))]
        for i in range(subs):
            a = i / subs * 2 * math.pi + rng.uniform(-.5, .5); q = r * rng.uniform(.5, .68)
            E.append((c + polar(a, r * rng.uniform(.6, .85), r * rng.uniform(-.22, .30)), V(q, q, q * .78)))
        area = np.array([e[1][0] ** 2 for e in E]); pr = area / area.sum(); hue0 = rng.normal(0, .6); done = 0; tries = 0
        while done < cards and tries < cards * 12:
            tries += 1; k = rng.choice(len(E), p=pr); ec, er = E[k]; z = rng.uniform(-.55, 1); a = rng.uniform(0, 2 * math.pi)
            q = math.sqrt(1 - z * z); dn = V(q * math.cos(a), q * math.sin(a), z)
            if z < 0 and rng.random() < .35: continue
            p = ec + dn * er * rng.uniform(.80, 1.0)
            if any(np.linalg.norm((p - o) / or_) < .82 for j, (o, or_) in enumerate(E) if j != k): continue
            ndir = unit(dn / er); L = size * rng.uniform(.78, 1.22)
            # growth: outward + tangential, tips droop at the rim
            tang = unit(np.cross(ndir, rng.normal(size=3))); out = unit(V(dn[0], dn[1], .001))
            g = unit(tang * .75 + out * .75 + ndir * rng.uniform(.10, .75) - UP * (.30 if z < .25 else .0))
            face = unit(ndir + rng.normal(size=3) * .50 + unit(V(dn[0], dn[1], 0)) * .35)
            shade = rng.uniform(.84, 1.1) * (.72 if z < -.1 else 1)
            s.card(p - g * L * .52, g, face, L, L * rng.uniform(.92, 1.08), rng.integers(4), rng.uniform(.08, .30), ec * .6 + c * .4, er * 1.12, shade, hue=hue0 + rng.normal(0, .45))
            done += 1
        # hanging fringe under the rim breaks the flat bottom
        for i in range(int(cards * hang)):
            a = rng.uniform(0, 2 * math.pi); p = c + polar(a, r * rng.uniform(.35, 1.15), -r * rng.uniform(.10, .38)); L = size * rng.uniform(.7, 1.05)
            s.card(p + UP * L * .3, unit(-UP + polar(a, .55)), polar(a) + rng.normal(size=3) * .3, L, L, rng.integers(4), .1, c, V(r, r, r), .66, hue=hue0)

# =============================================================== asset builders
ASSETS = {}
def asset(name, budget):
    def deco(fn): ASSETS[name] = (fn, budget); return fn
    return deco
def begin(name):
    o = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(o); return o

def finish(root, bufs):
    n = root.name; M = dict(bark=(m_bark, 0), pine=(m_pine, 0), wood=(m_wood, 0), rings=(m_rings, 0), leaf=(m_leaf, 1), needle=(m_needle, 1))
    for k, b in bufs.items():
        if b.n: emit(f'{n}_{k}', root, b, M[k][0](), M[k][1])

def giant(root, seed, H=20., nst=6, tr=.95, sr=.72, tw=.16, lean=(1., .6), rootD=7.5, limbR=6.5, split=(7.5, 10.), wood=9600, tris=15900, npad=None,
          padr=2.3, csize=1.9, vines=2, xroots=3, k=.078, voxel=.095, sec=(3, 4), leaders=2, crown_z=None, aod=2.4, fused_sec=True):
    rng = np.random.default_rng(seed); S = []; U = rng.uniform
    ph = U(0, 6.28, 6); sc = H / 20.
    def axis(h):
        h = np.asarray(h, float); e = sstep(0, 5 * sc, h)
        return np.stack([lean[0] * np.sin(h / (4.3 * sc) + ph[0]) * e + .07 * lean[0] * h * e, lean[1] * np.sin(h / (3.6 * sc) + ph[1]) * e, h], -1)
    ar = lambda h: tr * (1 - .30 * np.clip(h / split[1], 0, 1)) + .55 * sc * np.exp(-h / (1.1 * sc))
    tips = []; limbs = []
    hs = split[0]
    S.append(Strand([axis(z) for z in np.linspace(-.6, hs + .6, 9)], [tr * 1.0] + [tr * .86 * lerp(1, .7, t) for t in np.linspace(0, 1, 8)], lobes=5, amp=.1, twist=tw))
    for i in range(nst):
        f0 = i / nst * 6.283 + U(-.22, .22); big = U(.82, 1.18); hi = U(*split); wob = U(.18, .42); wp = U(0, 6.28)
        fa = lambda h: f0 + tw * h + wob * math.sin(h * .75 / sc + wp)
        D = rootD * U(.68, 1.12); bend = U(.25, .55) * rng.choice((-1, 1)); r0 = sr * big
        P, R = [], []
        for t, z, r in ((1.0, -.30, .07), (.84, .05, .13), (.68, -.02, .19), (.53, .13, .26), (.39, .16, .35), (.27, .34, .46)):
            a = f0 + bend * math.sin(t * 4.2 + wp) * (.35 + t * .65); d = lerp(ar(0) * .6, D, t); P.append(polar(a, d, z * sc ** .5)); R.append(r * r0 / .55)
        for h, m, r in ((.95 * sc, 1.12, .74), (2.0 * sc, 1.0, .84), (3.2 * sc, .98, .88)):
            P.append(axis(h) + polar(fa(h), ar(h) * m)); R.append(r * r0)
        nmid = max(1, int((hi - 3.2 * sc) / (1.5 * sc)))
        for j in range(1, nmid + 1):
            h = lerp(3.2 * sc, hi, j / nmid); P.append(axis(h) + polar(fa(h), ar(h) * U(.86, 1.06))); R.append(r0 * lerp(.88, .76, j / nmid) * U(.93, 1.07))
        # limb: first two strands become leaders, others spread
        a = fa(hi); lead = i < leaders; base = P[-1]; n0 = len(P)
        reach = limbR * (U(.28, .45) if lead else U(.8, 1.12)); rise = (H * U(.76, .84) - hi) if lead else (H * U(.50, .74) - hi)
        side = U(.35, .8) * rng.choice((-1, 1)); sag = 0 if lead else U(.0, .10)
        if lead: a += U(-.3, .3)
        for t in (.16, .36, .58, .8, 1.0):
            q = base + polar(a + side * math.sin(t * 3.6) * .45, reach * t ** .92) + UP * rise * (t ** (.8 if lead else 1.15) - sag * math.sin(t * 6.28))
            q = q + rng.normal(size=3) * .16 * sc; P.append(q); R.append(r0 * lerp(.70, .16, t ** .8))
        st = Strand(P, R, lobes=rng.integers(3, 6), amp=.17, twist=U(.15, .5) * np.sign(tw), phase=U(0, 9)); S.append(st)
        limbs.append((np.array(P[n0 - 1:]), np.array(R[n0 - 1:]), a)); tips.append((P[-1], 1.0))
    for i in range(xroots):         # extra crossing roots, merge partway up the trunk
        a = U(0, 6.28); b = U(.4, .9) * rng.choice((-1, 1)); D = rootD * U(.5, .85); r = sr * U(.40, .62)
        P = [polar(a + b, D, -.3), polar(a + b * .8, D * .76, .10), polar(a + b * .35, D * .5, .16), polar(a + b * .15, D * .32, .5 * sc)]
        P += [axis(h) + polar(a - .16 * h * np.sign(b), ar(h) * 1.18) for h in (1.3 * sc, 2.6 * sc, 4.2 * sc)] + [axis(5.6 * sc) + polar(a - .9 * np.sign(b), ar(5) * .8)]
        S.append(Strand(P, [.08, .3 * r / .5, .42 * r / .5, .55 * r / .5, r * 1.05, r, r * .8, r * .4], phase=U(0, 9), lobes=3, amp=.12, twist=.4))
    for i in range(vines):          # counter-twisting climbers
        a = U(0, 6.28); r = U(.15, .23) * sc; w = -np.sign(tw) * U(.30, .48) / sc
        P = [polar(a, ar(0) + 1.5, -.25)] + [axis(h) + polar(a + w * h, ar(h) + sr * lerp(.80, .62, h / hs)) for h in np.linspace(.5, hs * U(.85, 1.05), 9)]
        P.append(P[-1] + polar(a + w * hs, -.5, .5)); S.append(Strand(P, [r * .6] + [r] * 9 + [r * .5], phase=U(0, 9)))
    twigs = Buf()
    for (P, R, a) in limbs:         # secondary branches
        L, Rr = spline(P, R, .15); n = rng.integers(*sec, endpoint=True)
        for j in range(n):
            t = lerp(.30, .88, (j + U(.1, .9)) / n); k_ = int(t * (len(L) - 1)); p, r = L[k_], Rr[k_]; tan = unit(L[min(k_ + 1, len(L) - 1)] - L[k_ - 1])
            sd = unit(np.cross(tan, UP)) * (1 if j % 2 else -1); d = unit(tan * U(.4, .8) + sd * U(.6, 1.) + UP * U(.05, .55)); ln = limbR * U(.30, .48)
            q = [p, p + d * ln * .33 + UP * .06 * ln, p + d * ln * .68 - UP * U(-.02, .10) * ln, p + d * ln + UP * U(.0, .2) * ln]
            rr = max(r * U(.48, .66), .10)
            if fused_sec: S.append(Strand(q, [rr, rr * .8, rr * .58, max(rr * .32, .06)], phase=U(0, 9)))
            else: tube(twigs, q, [rr, rr * .8, rr * .55, .03], 5, .5, .85, j)
            tips.append((q[-1], U(.70, .92)))
    for i in range(2 if sc > .8 else 1):      # dead broken stubs
        h = U(.5, .95) * hs; a = U(0, 6.28); p = axis(h) + polar(a, ar(h) * .8); d = unit(polar(a, 1, U(.2, .8))); L = U(1.8, 2.8) * sc
        sd = np.cross(d, UP) * U(-.3, .3) * L
        S.append(Strand([p, p + d * L * .4 - UP * .12 * L, p + d * L * .75 + sd, p + d * L + sd * .6 + UP * .32 * L], [.34 * sc, .20 * sc, .15 * sc, .09 * sc], phase=U(0, 9)))
    # merge close tips into pads
    tips.sort(key=lambda t: -t[1]); pads = []
    for p, w in tips:
        for q in pads:
            if np.linalg.norm(q[0] - p) < padr * .95: q[0] = q[0] * .75 + p * .25; q[1] = min(1.25, q[1] + .06); break
        else: pads.append([np.array(p, float), w])
    sol = Solid(S, k=k * max(sc, .6), voxel=voxel)
    bufs, bvh = build_wood(sol, wood, seed, aod=aod)
    # fine twigs feeding every pad
    for p, w in pads:
        for j in range(3):
            q_ = p - axis(p[2]); az = math.atan2(q_[1], q_[0]) + (j - 1) * .8 + U(-.2, .2); d = unit(polar(az, 1, U(.0, .7))); L = padr * w * U(.6, .95); e = np.cross(d, UP) * U(-.2, .2)
            tube(twigs, [p - d * .25, p + d * L * .5 + UP * .1 + e, p + d * L], [.075 * sc ** .5, .05 * sc ** .5, .015], 3, 1.0, .7, j)
    # drapes: smaller pads sagging under the rim, so the crown has depth instead of reading as an umbrella
    for p, w in list(pads):
        if U() < .55:
            o = p - axis(p[2]); o[2] = 0; o = unit(o); sd = np.cross(o, UP) * U(-.8, .8); pads.append([p + (o * U(.1, .8) + sd) * padr * w - UP * padr * w * U(.75, 1.15), w * U(.48, .64)])
            q = pads[-1][0]; tube(twigs, [p, lerp(p, q, .5) + o * .35 + UP * .25, q], [.10 * sc ** .5, .07 * sc ** .5, .03], 4, 1.0, .75, 1)
    if twigs.n: b = bufs['bark']; b.add(*[np.concatenate(x) for x in (twigs.P, twigs.F, twigs.UV, twigs.N, twigs.C)])
    cz = np.array([p for p, _ in pads]); c = cz.mean(0) - UP * 1.0; rad = np.max(np.abs(cz - c), 0) + padr
    cr = Crown(rng, c, rad); left = tris - bufs['bark'].tris(); tot = sum(w ** 2 for _, w in pads); ngar = max(3, int(len(pads) * .5)); ncard = (left - ngar * 12) / 4 / 1.16
    for p, w in pads: cr.pad(p + UP * padr * w * .22, padr * w, int(ncard * w ** 2 / tot), csize * (.8 + .2 * w))
    for i in range(ngar):       # trailing leafy strands
        p, w = pads[rng.integers(len(pads))]; q = p + polar(U(0, 6.28), padr * w * U(.4, .9), -padr * w * .30); az = U(0, 6.28); L = csize * U(.7, .95)
        for j in range(3):
            g = unit(-UP + polar(az + j, .16)); cr.card(q, g, polar(az + j * .5), L, L * (.52 - .10 * j), rng.integers(4), .04, p, V(padr, padr, padr * 1.4), .85, .2 + .2 * j, rows=1 + (j == 0) * 0 + 1); q = q + g * L * .72
    bufs['leaf'] = cr.buf; finish(root, bufs); print('  pads', len(pads), 'cards/pad', int(ncard / len(pads)))

@asset('tree_giant_a', 16000)
def _(r): giant(r, 11, H=20.5, nst=6, tw=.17, lean=(1.1, .7))
@asset('tree_giant_b', 16000)
def _(r): giant(r, 23, H=18.5, nst=7, tw=-.24, lean=(1.5, .5), rootD=8.5, limbR=7.2, tr=1.1, sr=.66, vines=3, split=(6.8, 9.2))
@asset('tree_giant_c', 16000)
def _(r): giant(r, 37, H=22.5, nst=5, tw=.12, lean=(.7, 1.3), rootD=6.8, limbR=5.8, tr=.82, sr=.74, vines=2, split=(8.5, 11.5), padr=2.2)
@asset('tree_mid_a', 8000)
def _(r): giant(r, 41, H=12.5, nst=3, tw=.30, lean=(.9, .5), rootD=3.4, limbR=4.0, tr=.30, sr=.36, vines=1, xroots=1, split=(4.6, 6.4), wood=4000, tris=7900, padr=1.65, csize=1.5, voxel=.06, k=.09, sec=(2, 3), leaders=1, aod=1.4)
@asset('tree_mid_b', 8000)
def _(r): giant(r, 58, H=10.5, nst=4, tw=-.38, lean=(1.2, .8), rootD=3.2, limbR=4.3, tr=.34, sr=.30, vines=1, xroots=1, split=(3.2, 5.2), wood=4100, tris=7900, padr=1.55, csize=1.45, voxel=.06, k=.08, sec=(2, 3), leaders=1, aod=1.4)

@asset('sapling_a', 2000)
def _(root):
    rng = np.random.default_rng(71); U = rng.uniform; b = Buf(); tips = []
    for i, (h, a0, r) in enumerate(((5.0, .4, .085), (3.9, 2.7, .065), (2.9, 4.6, .05))):
        P = [polar(a0, .05, -.25)] + [polar(a0 + .5 * math.sin(t * 4 + i), .05 + .9 * t ** 1.3 * (1 if i else .45) + .10 * math.sin(t * 7), h * t) for t in (.2, .45, .7, 1.)]
        tube(b, P, [r * 1.7, r * 1.1, r * .85, r * .6, r * .2], 6, .55, .95, i); tips.append((P[-1], .75))
        for j in range(3 if i == 0 else 2):
            t = .45 + .17 * j; q = np.array(P[1]) * (1 - t) + np.array(P[-1]) * t; k_ = spline(P, [1] * 5, .1)[0]; q = k_[int(t * (len(k_) - 1))]
            a = U(0, 6.28); d = unit(polar(a, 1, .55)); L = U(.8, 1.2); tube(b, [q, q + d * L * .5 + UP * .1, q + d * L], [r * .5, r * .35, r * .12], 4, .5, .85, j); tips.append((q + d * L, U(.5, .68)))
    c = np.mean([t[0] for t in tips], 0) - UP * .4; cr = Crown(rng, c, V(1.8, 1.8, 2.2)); left = (1960 - b.tris()) / 4 / 1.2; tot = sum(w * w for _, w in tips)
    for p, w in tips: cr.pad(p, .95 * w, int(left * w * w / tot), .85, subs=2)
    finish(root, dict(bark=b, leaf=cr.buf))

def pine(root, seed, H, R0, boughs, reach, dead, wood=900, bare=.26, budget=3950):
    rng = np.random.default_rng(seed); U = rng.uniform; ph = U(0, 6.28, 3); S = []
    ax = lambda h: V(.10 * math.sin(h * .35 + ph[0]) + .012 * h, .10 * math.sin(h * .28 + ph[1]), h); hh = np.linspace(0, H, 12)
    S.append(Strand([ax(-.6)] + [ax(h) for h in hh], [R0 * 1.25, R0 * 1.12] + [R0 * (1 - h / H) ** .8 + .035 for h in hh[1:]], step=.4, lobes=5, amp=.08, twist=.12))
    for i in range(5):
        a = i / 5 * 6.283 + U(-.3, .3); d = R0 * U(2.6, 4.2); S.append(Strand([polar(a, d, -.3), polar(a + .1, d * .6, .05), polar(a, R0 * .9, .55), ax(1.7) + polar(a, R0 * .45)], [.07, R0 * .3, R0 * .45, R0 * .35], phase=U(0, 9)))
    bufs, _ = build_wood(Solid(S, k=.08, voxel=.07), wood, seed, green=.8, aod=1.3, tint=(.66, .58, .56)); b = bufs['pine'] = bufs.pop('bark')
    cr = Crown(rng, ax(H * .55), V(reach, reach, H * .5)); specs = []
    for i in range(dead):          # bare crooked dead limbs under the crown, Firewatch style
        h = H * U(.13, bare + .10); a = U(0, 6.28); L = U(1.4, 2.8); d = polar(a); p = ax(h); s_ = U(-.5, .5); r = R0 * .20
        P = [p, p + d * L * .35 + UP * .28 * L, p + polar(a + s_ * .4, L * .72, .10 * L), p + polar(a + s_, L, -.22 * L)]
        tube(b, P, [r, r * .7, r * .5, .015], 4, .45, .6, i)
        q = P[2]; tube(b, [q, q + polar(a + s_ + .9, L * .25, -.15 * L), q + polar(a + s_ + .7, L * .42, -.38 * L)], [r * .4, r * .3, .01], 3, .8, .55, i)
    h = H * bare; a = U(0, 6.28); i = 0
    while h < H * .975:
        t = (h / H - bare) / (1 - bare); L = reach * (1 - t) ** .75 * U(.45, 1.22) * (.72 + .28 * min(1, t * 6)) + .35
        specs.append((h, a, L, t)); a += 2.4 + U(-.55, .55); h += H * (1 - bare) / boughs * U(.3, 1.75) * lerp(1.15, .75, t)
    def ncards(L): return max(2, int(round(1.2 + L * 1.3)))
    left = budget - b.tris() - sum(3 * 2 * 4 for _, _, L, _ in specs) - 40; want = sum(ncards(s[2]) for s in specs) * 2.4 * 4; q_ = left / want
    for (h, a, L, t) in specs:
        p = ax(h); up = lerp(-.02, .75, t ** 1.5); dr = lerp(.52, .12, t) * U(.8, 1.2); sw = U(-.25, .25); r = (.05 + .022 * L) * (1 - .4 * t)
        P = [p + UP * 0, p + polar(a, L * .35, L * (up * .4 + .10)), p + polar(a + sw * .5, L * .70, L * (up * .7 - dr * .35)), p + polar(a + sw, L, L * (up - dr) * .9)]
        tube(b, P, [r, r * .75, r * .45, .012], 3, 1.2, .6, i); C, _ = spline(P, [1] * 4, .08); i += 1
        n = max(3, int(round(ncards(L) * 2.4 * q_)))
        for j in range(n):
            f = lerp(.20, .97, (j + U(0, .8)) / n); k_ = min(int(f * (len(C) - 1)), len(C) - 2); q = C[k_]; tan = unit(C[k_ + 1] - C[max(k_ - 1, 0)])
            sd = unit(np.cross(tan, UP)) * (1 if j % 2 else -1); sz = lerp(1.35, .85, f) * (.72 + .19 * L) * U(.8, 1.2)
            if j == n - 1: g = tan; q = C[-1] - tan * sz * .6; nn = UP + sd * .3
            else: g = unit(tan * U(.35, .9) + sd * U(.6, 1.1) - UP * U(.05, .95) * lerp(1, .3, t)); nn = UP * 1.0 + sd * U(.0, 1.1) + tan * .1
            nc = p * V(1, 1, 1) + (q - p) * .35 - UP * .7
            cr.card(q, g, nn, sz, sz * U(.80, .98), rng.integers(4), U(.10, .30), nc, V(L * .75, L * .75, 1.3), U(1.0, 1.4) * lerp(.9, 1.1, t), .15, rows=2, hue=U(-.8, .5))
    top = ax(H)
    for j in range(4): cr.card(top - UP * .75, UP + polar(j * 1.57, .25), polar(j * 1.57), 1.3, .85, j, .05, top - UP, V(.7, .7, 1.2), 1.05, .15)
    bufs['needle'] = cr.buf; finish(root, bufs); print('  boughs', len(specs))
@asset('pine_a', 4000)
def _(r): pine(r, 83, 21., .52, 42, 4.3, 5)
@asset('pine_b', 4000)
def _(r): pine(r, 97, 16., .40, 37, 3.5, 6, bare=.32)

# ------------------------------------------------------------- dead wood
def planar(axisv, c, scale, off=.5):
    a = unit(np.cross(axisv, UP if abs(axisv[2]) < .9 else V(1, 0, 0))); b = np.cross(axisv, a)
    return lambda X, n: np.stack([(X - c) @ a / scale + off, (X - c) @ b / scale + off], -1)
def grain_uv(axisv, scale=1.4):
    """box projection with v locked on the grain axis"""
    axisv = unit(axisv); e1 = unit(np.cross(axisv, UP if abs(axisv[2]) < .9 else V(1, 0, 0))); e2 = np.cross(axisv, e1)
    def f(X, n):
        pick = np.abs(n @ e1) > np.abs(n @ e2); u = np.where(pick[:, None], X @ e2, X @ e1); return np.stack([u, X @ axisv], -1) / scale
    return f

@asset('stump_a', 3000)
def _(root):
    rng = np.random.default_rng(103); U = rng.uniform; S = [Strand([V(0, 0, -.6), V(0, 0, 1.2), V(.1, 0, 4.2)], [1.15, .95, .85], lobes=5, amp=.14, twist=.3)]
    for i in range(7):
        a = i / 7 * 6.283 + U(-.2, .2); D = U(2.4, 4.0); r = U(.34, .5); b = U(-.35, .35)
        S.append(Strand([polar(a + b, D, -.3), polar(a + b * .8, D * .72, .08), polar(a + b * .2, D * .5, .22), polar(a, 1.15, .75), polar(a + .15, .92, 1.8), polar(a + .4, .82, 4.2)], [.07, r * .5, r * .75, r, r, r * .9], lobes=3, amp=.15, twist=.4, phase=U(0, 9)))
    def cut(P):
        th = np.arctan2(P[:, 1], P[:, 0]); q = np.stack([np.cos(th), np.sin(th), np.zeros(len(P))], -1); r = np.hypot(P[:, 0], P[:, 1])
        sp = np.abs(vnoise(q, 4.2, 3)); jag = 1.45 + 1.15 * np.clip(np.cos(th - .7), -.4, 1) ** 2 * (np.cos(th - .7) > 0) + 1.25 * sp + .35 * vnoise(q, 11., 8)
        jag = jag * np.clip(.62 + .38 * r / .95, 0, 1.05)
        bowl = .62 + .22 * vnoise(q, 2.5, 9) - r; inner = np.minimum(bowl, P[:, 2] - .35 - .3 * vnoise(P * V(1, 1, 0), 2., 4))
        return np.stack([(P[:, 2] - jag) * .45, inner], -1)
    g = grain_uv(UP); bufs, _ = build_wood(Solid(S, k=.09, voxel=.055, cut=cut), 2950, 5, aod=1.3, cut_mats=[('wood', g), ('wood', g)]); finish(root, bufs)

def log(root, seed, L, R, hollow, stubs, tris=2950, bow=.25):
    rng = np.random.default_rng(seed); U = rng.uniform; zc = R * .80; ax = lambda t: V(L * (t - .5), bow * math.sin(t * 3.1) - bow * .5, zc + .10 * math.sin(t * 5))
    ts = np.linspace(-.06, 1.06, 8); S = [Strand([ax(t) for t in ts], [R * lerp(1.0, .80, t) for t in ts], step=.3, lobes=6, amp=.12, twist=.22)]
    for i in range(3):
        f = i / 3 * 6.283 + U(-.4, .4); r = R * U(.34, .48); S.append(Strand([ax(t) + (R * lerp(1, .8, t) * .72) * V(0, math.cos(f + 1.1 * t), math.sin(f + 1.1 * t)) for t in ts], [r] * 8, phase=U(0, 9), lobes=3, amp=.12, twist=.4))
    for (t, a, ln) in stubs:
        p = ax(t); d = unit(V(.45, math.cos(a), math.sin(a))); S.append(Strand([p, p + d * (R + ln * .4), p + d * (R + ln) + UP * .12], [R * .42, R * .27, R * .20], phase=U(0, 9)))
    def cut(P):
        q = P * V(0, 1, 1); rr = np.hypot(P[:, 1], P[:, 2] - zc)
        a = -L / 2 - P[:, 0] + .05 * vnoise(q, 5, seed); jag = .75 * np.abs(vnoise(q, 2.6, seed + 1)) + .4 * vnoise(q, 7, seed + 2); b = (P[:, 0] - L / 2 + jag) * .55
        out = [a, b]
        if hollow: out.append(np.minimum(R * .60 + .10 * vnoise(P, 1.6, seed + 4) - np.hypot(P[:, 1] - ax(0)[1] - .05, P[:, 2] - zc), -(P[:, 0] + L / 2 - L * hollow) * .6))
        return np.stack(out, -1)
    x = V(1, 0, 0); cm = [('rings', planar(x, ax(0), R * 2.75)), ('wood', grain_uv(x))] + ([('wood', grain_uv(x, 1.6))] if hollow else [])
    bufs, _ = build_wood(Solid(S, k=.08, voxel=.06, cut=cut), tris, seed, green=.7, aod=1.2, cut_mats=cm); finish(root, bufs)
@asset('log_a', 3000)
def _(r): log(r, 113, 9.0, .92, .55, [(.62, 1.1, 1.0), (.30, 2.3, .55)])
@asset('log_b', 3000)
def _(r): log(r, 127, 6.2, .60, 0, [(.45, .9, 1.3), (.72, 2.4, .8), (.25, 1.9, .5)], bow=.5)

@asset('root_arch_a', 3000)
def _(root):
    rng = np.random.default_rng(139); U = rng.uniform; S = []
    for i in range(4):
        f = i / 4 * 6.283; r = (.50, .36, .42, .28)[i]; P, R = [], []
        for t in np.linspace(0, 1, 11):
            x = -4.1 + 8.2 * t; z = 3.7 * math.sin(math.pi * np.clip(t * .94 + .03, 0, 1)) ** .72 * (1 + .12 * math.sin(t * 5)) - .35; y = .7 * math.sin(t * 4.2) - .3
            o = .42 * (1 + .9 * (abs(t - .5) * 2) ** 3); g = f + 4.0 * t; P.append(V(x + .3 * o * math.cos(g), y + o * math.cos(g), z + o * math.sin(g) * .8)); R.append(r * (1.12 - .38 * math.sin(math.pi * t)) * U(.92, 1.08))
        # ends dive away along the ground
        P = [P[0] + V(-1.9, U(-1.5, 1.5), -.12), P[0] + V(-.8, U(-.5, .5), .0)] + P[1:-1] + [P[-1] + V(.8, U(-.5, .5), .0), P[-1] + V(2.0, U(-1.7, 1.7), -.12)]
        R = [.08, r * .75] + R[1:-1] + [r * .75, .08]; S.append(Strand(P, R, lobes=4, amp=.17, twist=.5, phase=U(0, 9)))
    for x, y, z in ((-1.2, .2, 3.0), (1.6, .3, 2.7), (.5, -.2, 3.2)):   # thin rootlets hanging / dropping to the ground
        S.append(Strand([V(x, y, z), V(x + .3, y + .5, z - .5), V(x + U(-.3, .5), y + .7, z * .45), V(x + U(-.4, .6), y + U(.5, 1.1), -.35)] if x > 1 else [V(x, y, z), V(x + .25, y + .55, z - .3), V(x + .1, y + .6, z - 1.5), V(x + .3, y + .5, -.35)], [.2, .13, .10, .06], phase=U(0, 9)))
    bufs, _ = build_wood(Solid(S, k=.08, voxel=.065), 2950, 9, aod=1.4); finish(root, bufs)

# =============================================================== main
def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    only = [a[5:].split(',') for a in args if a.startswith('only=')]; only = only[0] if only else list(ASSETS)
    out = ([a[4:] for a in args if a.startswith('out=')] or [os.path.join(ROOT, 'public/models/trees.glb')])[0]
    need = ['bark_tree_col', 'bark_wood_col', 'bark_rings_col', 'leaf_broad', 'leaf_pine']
    if 'tex' in args or any(not os.path.exists(os.path.join(T.OUT, n + '.png')) for n in need): T.build_all()
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    for n in only:
        t0 = time.time(); r = begin(n); ASSETS[n][0](r); c = sum(len(o.data.polygons) for o in r.children)
        print(f'{n}: {c} tris (max {ASSETS[n][1]})', {o.name.split("_")[-1]: len(o.data.polygons) for o in r.children}, f'{time.time() - t0:.1f}s', flush=True); assert c <= ASSETS[n][1]
    tmp = out + '.tmp.glb'
    bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_yup=True, export_apply=False, export_attributes=True, export_normals=True, export_tangents=False,
        export_image_format='WEBP', export_image_quality=95, export_vertex_color='ACTIVE', export_all_vertex_colors=False, export_animations=False, export_lights=False, export_cameras=False)
    os.replace(tmp, out); print('GLB', out, f'{os.path.getsize(out) / 1e6:.2f} MB')
    if len(only) == len(ASSETS): bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'trees.blend'), compress=True)
if __name__ == '__main__': main()
