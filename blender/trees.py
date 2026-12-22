"""trees.glb generator (quality pass v2, 3 levels of detail).
Wood = analytic strands (root -> trunk -> limb) fused as a smooth-union SDF, polygonised fine with OpenVDB, displaced by the SAME height field
as the tiling bark texture (looked up through the strand UVs) plus knots / burls / hollows, then collapsed to each LOD budget and re-UV'd per
face from the owning strand, so relief, texture and grain always line up. Foliage = curved sprig cards + real folded leaves; every LOD meshes
the same list of cards. Each asset is baked to an .npz cache, then all of them are packed in one GLB written here (no exporter involved).
  Blender -b --factory-startup -P blender/trees.py                          build everything
  ... -- only=tree_giant_a,log_a cache=/tmp/x                               bake those assets only (runs can go in parallel)
  ... -- pack cache=/tmp/x out=/tmp/trees.glb                               pack the cache           ... -- tex    rebuild the textures"""
import bpy, os, sys, math, time, json, struct, numpy as np, openvdb
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import trees_tex as T
UP = np.array([0, 0, 1.])
TILES = dict(giant=2.2, twist=2.0, pine=1.25); TILE = 2.2; KIND = 'giant'      # world size of one bark tile (set per asset by use_bark)
AMP = dict(giant=.105, twist=.060, pine=.072); HF = {}
RELIEF = 1.
def use_bark(k, scale=1.):
    """scale < 1 = denser bark, for props seen from very near"""
    global TILE, KIND, RELIEF; KIND, TILE, RELIEF = k, TILES[k] * scale, scale ** .7
def height(u, v):
    """bark height at uv, zero mean"""
    if KIND not in HF: h = np.load(os.path.join(T.OUT, f'bark_{KIND}_h.npy')); HF[KIND] = h - h.mean()
    h = HF[KIND]; n = h.shape[0]; x, y = u * n - .5, v * n - .5; i, j = np.floor(x).astype(int), np.floor(y).astype(int); a, b = x - i, y - j; g = lambda p, q: h[q % n, p % n]
    return lerp(lerp(g(i, j), g(i + 1, j), a), lerp(g(i, j + 1), g(i + 1, j + 1), a), b)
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
        s.lobes, s.amp, s.twist, s.phase = lobes, amp, twist, phase; s.knots = []; s.relief = 1.
        rm = np.average(s.R[:-1], weights=s.L * s.R[:-1])
        s.rep = max(1, round(2 * math.pi * max(rm, .82 * s.R.max()) / TILE + .15))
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
    def query(s, Q, full=False):
        """distance, v, theta of the nearest point (+ arc length and radius if full). Segments far from Q are culled"""
        n = len(Q); best = np.full(n, 1e3); k = np.zeros(n, int); m_ = len(s.L)
        for i in range(m_):
            r = max(s.R[i], s.R[i + 1]) * 1.4 + .5; lo, hi = np.minimum(s.P[i], s.P[i + 1]) - r, np.maximum(s.P[i], s.P[i + 1]) + r
            I = np.nonzero((Q[:, 0] > lo[0]) & (Q[:, 0] < hi[0]) & (Q[:, 1] > lo[1]) & (Q[:, 1] < hi[1]) & (Q[:, 2] > lo[2]) & (Q[:, 2] < hi[2]))[0]
            if not len(I): continue
            d, t, h = s.seg(i, Q[I]); m = d < best[I]; I = I[m]; best[I] = d[m]; k[I] = i
        # length parameter from the bisector planes at the nodes, so the texture never stalls on the outside of a bend
        for _ in range(3):
            a = ((Q - s.P[k]) * s.T[k]).sum(1); b = ((Q - s.P[k + 1]) * s.T[k + 1]).sum(1); k = np.clip(k - ((a < 0) & (b < 0)) + ((b > 0) & (a > 0)), 0, m_ - 1)
        a = ((Q - s.P[k]) * s.T[k]).sum(1); b = ((Q - s.P[k + 1]) * s.T[k + 1]).sum(1); den = a - b; t = np.clip(np.where(den > 1e-6, a / np.maximum(den, 1e-6), 0), 0, 1); w = t[:, None]
        q = Q - lerp(s.P[k], s.P[k + 1], w); th = np.arctan2((q * lerp(s.B[k], s.B[k + 1], w)).sum(1), (q * lerp(s.N[k], s.N[k + 1], w)).sum(1)); vv = lerp(s.v[k], s.v[k + 1], t)
        return (best, vv, th, lerp(s.s[k], s.s[k + 1], t), lerp(s.R[k], s.R[k + 1], t)) if full else (best, vv, th)
    def uv(s, v, th, ss, rr):
        """texture coordinates; the grain flows around knots like a stream around a stone"""
        u = th * s.rep / (2 * math.pi) + s.phase
        for (s0, t0, r, a, hole) in s.knots:
            dx = rr * ((th - t0 + math.pi) % (2 * math.pi) - math.pi); dy = ss - s0; d2 = dx * dx + dy * dy
            u = u - dx * .25 * r * r / (d2 + .5 * r * r) * np.exp(-d2 / (9 * r * r)) * s.rep / (2 * math.pi * np.maximum(rr, .05))
        return u, v
    def bump(s, th, ss, rr):
        """relief of knots: swollen collar with growth folds, sunken heart"""
        o = np.zeros(len(th))
        for (s0, t0, r, a, hole) in s.knots:
            dx = rr * ((th - t0 + math.pi) % (2 * math.pi) - math.pi); dy = (ss - s0) * .85; d = np.hypot(dx, dy) / r
            o += a * (np.exp(-(d / 1.05) ** 2) * (1 + .16 * np.cos(d * 9) * (d < 1.6)) - hole * np.exp(-(d / .42) ** 2))
        return o
    def knot(s, z, az, r, a, hole=1.5):
        """place a knot where the strand passes height z, on the side facing azimuth az"""
        i = int(np.abs(s.P[2:-2, 2] - z).argmin()) + 2; d = polar(az); s.knots.append((s.s[i], math.atan2(d @ s.B[i], d @ s.N[i]), r, a, hole)); return s

# =============================================================== SDF solid
class Solid:
    def __init__(s, strands, k=.1, voxel=.09, cut=None, floor=-.45):
        """cut(P)->(n,c) optional distances (>0 = removed), c cut layers"""
        s.S, s.k, s.vox, s.floor = strands, k, voxel, floor; s.cut = None if cut is None else (lambda P, sd=None: cut(P, s.wood(P)[0] if sd is None else sd))
    def wood(s, Q):
        acc = np.zeros(len(Q)); D = []
        for st in s.S:
            d, _, _ = st.query(Q); D.append(d); acc += np.exp(np.clip(-d / s.k, -60, 60))
        return -s.k * np.log(acc + 1e-26), np.array(D)
    def grad(s, f, Q, e=.03):
        g = np.stack([f(Q + e * V(*(np.eye(3)[i]))) - f(Q - e * V(*(np.eye(3)[i]))) for i in range(3)], -1); return unit(g)
    def displace(s, P, N):
        """push the fine mesh along N with the bark height field; fades to zero in the creases between strands"""
        Dq = [st.query(P, True) for st in s.S]; D = np.array([q[0] for q in Dq]); own = D.argmin(0); 
        gap = np.sort(D, 0)[1] - D.min(0) if len(D) > 1 else np.ones(len(P)); o = np.zeros(len(P)); on = np.abs(D.min(0) - 0) < .5
        for k, st in enumerate(s.S):
            m = (own == k) & on
            if not m.any(): continue
            _, v, th, ss, rr = [q[m] for q in Dq[k]]; u, v = st.uv(v, th, ss, rr); sc = np.clip(2 * math.pi * rr / (st.rep * TILE), .15, 1.15)
            o[m] = st.relief * RELIEF * AMP[KIND] * sc * height(u, v) * 1.6 * sstep(.0, .09, gap[m]) + st.bump(th, ss, rr)
        lay = s.cut(P).max(1) > s.wood(P)[0] + 1e-4 if s.cut else np.zeros(len(P), bool)
        o[lay] = 0; return P + N * o[:, None]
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
            c = s.cut(Q, sd[tuple(idx.T)]).max(1); I = tuple(idx.T); sd[I] = np.maximum(sd[I], c)
        sd = np.clip(sd, -4 * h, 4 * h).astype(np.float32)
        g = openvdb.FloatGrid(4 * h); g.copyFromArray(sd, tolerance=0.0)
        P, quads = g.convertToQuads(isovalue=0.0); P = lo + np.asarray(P, float) * h; quads = np.asarray(quads)
        keep = P[quads][:, :, 2].max(1) > s.floor; return P, quads[keep]

def new_mesh(name, P, F):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(p) for p in P], [], [tuple(int(i) for i in f) for f in F]); me.validate(); return me

def tri_mesh(P, Q): return P, np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])
def vnormals(P, F):
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]; n = np.cross(b - a, c - a); N = np.zeros_like(P)
    for j in range(3): np.add.at(N, F[:, j], n)
    return unit(N)
FOCUS = float(os.environ.get('FOCUS', .6))
def decimate(P, F, target, w=None, name='tmp'):
    """edge collapse; w (0..1 per vertex) = where to keep more triangles"""
    me = new_mesh(name, P, F); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    if w is not None:
        g = ob.vertex_groups.new(name='w'); q = np.round(np.clip(w, 0, 1) * 10).astype(int)
        for k in np.unique(q): g.add(np.nonzero(q == k)[0].tolist(), float(k) / 12, 'REPLACE')
    md = ob.modifiers.new('d', 'DECIMATE'); md.ratio = min(1, target / len(F)); md.use_collapse_triangulate = True
    if w is not None: md.vertex_group = 'w'; md.invert_vertex_group = True; md.vertex_group_factor = FOCUS
    e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); n = len(e.vertices); X = np.empty(n * 3); e.vertices.foreach_get('co', X)
    t = np.empty(len(e.polygons) * 3, np.int32); e.loops.foreach_get('vertex_index', t) if len(e.loops) == len(t) else None; assert len(e.loops) == len(t)
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); return X.reshape(-1, 3), t.reshape(-1, 3)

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

class Buf:
    """triangle soup with per-corner uv and per-corner normal/colour/wind"""
    def __init__(s): s.P, s.F, s.UV, s.N, s.C, s.W = [], [], [], [], [], []; s.n = 0
    def add(s, P, F, UV, N, C, W=None):
        s.P.append(P); s.F.append(np.asarray(F) + s.n); s.UV.append(UV); s.N.append(N); s.C.append(C); s.W.append(np.zeros(len(P)) if W is None else W); s.n += len(P)
    def tris(s): return sum(len(f) for f in s.F)

def bark_colour(P, A, cav, green=1., seed=0, tint=(1, 1, 1)):
    """A = ao, cav = -1 crevice .. +1 ridge. Large-scale value and hue breaks hide the tiling"""
    n = vnoise(P, .55, seed); n2 = vnoise(P, 2.3, seed + 5); n3 = vnoise(P * V(1, 1, .35), 1.1, seed + 9); v = np.clip(.26 + .74 * A ** 1.15, 0, 1) * (.86 + .14 * np.clip(cav, -1, 1)) * (.93 + .07 * n2)
    c = v[:, None] * np.array(tint); c = c * lerp(np.ones(3), V(.80, .74, .72), np.clip(-cav * .8 + (1 - A) * .5, 0, 1)[:, None]); c *= lerp(np.ones(3), V(.88, .93, 1.0), (np.clip(n, 0, 1) * .8)[:, None]); c *= lerp(np.ones(3), V(1., .90, .80), (np.clip(n3, 0, 1) * .7)[:, None])
    g = (green * (1 - sstep(.1, 3.2, P[:, 2] + n * 1.1)) * (.55 + .45 * n2)).clip(0, 1)[:, None]; return np.clip(c * lerp(np.ones(3), V(.84, .97, .72), g), .16, 1)

def build_wood(sol, targets, seed, green=1., aod=2.2, tint=(1, 1, 1), cut_mats=None, focus=None, peel=0, dark=None, relayer=None, lip=False):
    """-> ([{matkey: Buf} per LOD], bvh). cut_mats: (key, uvfunc(P, faceN)) per cut layer. focus(P) 0..1 = where triangles matter most. peel = lifted bark flakes"""
    t0 = time.time(); P, Q = sol.polygonise(); P, F = drop_islands(*tri_mesh(P, Q), .01); P = sol.displace(P, vnormals(P, F)); P = P + 0; HN = vnormals(P, F)
    for _ in range(2):      # soft normals of the high mesh, handed down to the far LODs
        S_ = HN.copy()
        for j in range(3): np.add.at(S_, F[:, j], HN[F[:, (j + 1) % 3]] + HN[F[:, (j + 2) % 3]])
        HN = unit(S_)
    bvh = BVHTree.FromPolygons(P.tolist(), F.tolist()); kd = KDTree(len(P))
    for i, p in enumerate(P.tolist()): kd.insert(p, i)
    kd.balance(); w = None if focus is None else focus(P); full = P, F; print(f'  hi mesh {len(F)} tris {time.time() - t0:.1f}s', flush=True); lods = []; ref = None; flakes = peels(sol, bvh, peel, seed) if peel else []
    for lod, goal in enumerate(targets):
        target = goal - (sum(len(f[1]) for f in flakes) if lod == 0 else 0); goal_ = target
        for _ in range(6):
            P, F = drop_islands(*decimate(*full, target, w), .004 if lod == 0 else .01)
            if lod < 2: P, F, own_f = split_borders(P, F, sol.wood(P)[1])
            else: own_f = sol.wood(P[F].mean(1))[1].argmin(0)
            if lip and lod == 0:        # cut triangles along the broken bark edge: a clean lip instead of a saw blade
                g_ = sol.cut(P).max(1) - sol.wood(P)[0] - .012; P, F, lipf = split_borders(P, F, np.stack([g_, -g_])); own_f = sol.wood(P[F].mean(1))[1].argmin(0)
            if len(F) <= goal_: break
            target *= goal_ / len(F) * .985
        a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]; ok = np.linalg.norm(np.cross(b - a, c - a), axis=1) > 2e-7; F, own_f = F[ok], own_f[ok]; lf = lipf[ok] if lip and lod == 0 else None; cen = P[F].mean(1); layer = np.full(len(F), -1)
        if sol.cut:
            dw = sol.wood(cen)[0]; c = sol.cut(cen); m = c.max(1) > dw + (.012 if lod == 0 else .03); m = m if lf is None else lf == 1; layer[m] = c.argmax(1)[m]
            if relayer: relayer(cen, layer)
        near = np.array([kd.find(p)[1] for p in P.tolist()]); Nm = vnormals(P, F); N = unit(Nm * (.55 if lod == 0 else .2) + HN[near] * (.45 if lod == 0 else .8))
        if lod == 0: A = ao(bvh, P, N, aod); r2 = KDTree(len(P)); [r2.insert(p, i) for i, p in enumerate(P.tolist())]; r2.balance(); ref = (r2, A)
        else: q = [r2.find_n(p, 6) for p in P.tolist()]; A = np.array([sum(ref[1][i] / (d + .02) for _, i, d in k) / sum(1 / (d + .02) for _, i, d in k) for k in q])
        out = {}
        for L in np.unique(layer):
            own = own_f[layer == L]; f = F[layer == L]; vid, inv = np.unique(f, return_inverse=True); f = inv.reshape(-1, 3); X = P[vid]; ce = X[f].mean(1); n = N[vid]; UV = np.zeros((len(f), 3, 2)); a_ = A[vid]
            if L < 0:
                dd = np.sort(sol.wood(X)[1], 0); seam = np.clip(1 - (dd[1] - dd[0]) / .10, 0, 1) if len(dd) > 1 else 0 * a_; h = np.zeros(len(X)); hn = np.zeros(len(X)) + 1e-6
                for k in np.unique(own):
                    m = own == k; st = sol.S[k]; _, _, th0 = st.query(ce[m]); _, v, th, ss, rr = st.query(X[f[m]].reshape(-1, 3), True); th = (th.reshape(-1, 3) - th0[:, None] + math.pi) % (2 * math.pi) - math.pi + th0[:, None]
                    u, v = st.uv(v, th.ravel(), ss, rr); UV[m] = np.stack([u, v], -1).reshape(-1, 3, 2); np.add.at(h, f[m].ravel(), height(u, v)); np.add.at(hn, f[m].ravel(), 1)
                    # knots off-centre on the triangle: keep u monotonic (never flips a texel row)
                C = bark_colour(X, a_, np.clip(h / hn * 2.2 - .9 * seam, -1, 1), green, seed, tint) * lerp(.66, 1, sstep(-.1, 1.2, X[:, 2]))[:, None]; key = 'bark'
            else:
                key, uvf = cut_mats[L]; fn = unit(np.cross(X[f[:, 1]] - X[f[:, 0]], X[f[:, 2]] - X[f[:, 0]])); UV = uvf(X[f], unit(n[f].mean(1) + .3 * fn)); C = np.clip(.30 + .70 * a_, 0, 1)[:, None] * np.ones(3)
                if dark: C = C * dark(X, L)
            out.setdefault(key, Buf()).add(X, f, UV.reshape(-1, 2), n, C)
        if lod == 0:
            for fl in flakes: out['bark'].add(*fl)
        lods.append(out)
    print(f'  below z5: {[int((np.concatenate(o["bark"].P)[:, 2] < 5).sum()) for o in lods]} of {[o["bark"].n for o in lods]}'); print(f'  wood {[sum(b.tris() for b in o.values()) for o in lods]} {time.time() - t0:.1f}s', flush=True); return lods, bvh

def peels(sol, bvh, n, seed):
    """thin curved bark flakes still attached along one edge, sitting on the real surface"""
    rng = np.random.default_rng(seed + 77); out = []; tries = 0
    while len(out) < n and tries < n * 30:
        tries += 1; st = sol.S[rng.integers(min(len(sol.S), 9))]; j = rng.integers(3, len(st.P) - 3); z = st.P[j][2]
        if not (.5 < z < 7.5) or st.R[j] < .16: continue
        th0 = rng.uniform(0, 6.283); hw = rng.uniform(.07, .16); hl = rng.uniform(.18, .42); lift = rng.uniform(.05, .13); side = rng.random() < .5; na, nb = 6, 5; G = np.zeros((na, nb, 3)); GN = np.zeros((na, nb, 3)); bad = False
        d0 = st.N[j] * math.cos(th0) + st.B[j] * math.sin(th0); e = np.cross(st.T[j], d0)
        for a in range(na):
            for b in range(nb):
                s_ = a / (na - 1) * 2 - 1; t = b / (nb - 1); w = hw * (1 - .55 * abs(s_) ** 2.5) * (1 + .25 * math.sin(a * 2.1 + seed)); p = st.P[j] + st.T[j] * hl * s_ * (1 + .12 * math.sin(b * 2.7 + a)) + e * (t * 2 - 1) * w
                h = bvh.ray_cast(Vector(p + d0 * (st.R[j] * 1.5 + .35)), Vector(-d0), st.R[j] * 1.5 + .35)
                if h[0] is None: bad = True; break
                q = (t if side else (s_ + 1) / 2) ** 1.6; G[a, b] = np.array(h[0]) + d0 * (-.030 + lift * q * (1 + .25 * math.sin(a * 1.7 + b))); GN[a, b] = d0 
            if bad: break
        if bad or np.abs(np.diff((G - st.P[j]) @ d0, axis=0)).max() > .12 or np.abs(np.diff((G - st.P[j]) @ d0, axis=1)).max() > .12: continue
        X = G.reshape(-1, 3); X2 = X - d0 * .016; F = []; idx = lambda a, b: a * nb + b
        for a in range(na - 1):
            for b in range(nb - 1): F += [(idx(a, b), idx(a + 1, b), idx(a + 1, b + 1)), (idx(a, b), idx(a + 1, b + 1), idx(a, b + 1))]
        if np.dot(np.cross(X[F[0][1]] - X[F[0][0]], X[F[0][2]] - X[F[0][0]]), d0) < 0: F = [(a, c, b) for a, b, c in F]
        m = len(X); N = vnormals(X, np.array(F)); B_ = [(c + m, b + m, a + m) for a, b, c in F]; rim = [idx(a, 0) for a in range(na)] + [idx(na - 1, b) for b in range(1, nb)] + [idx(a, nb - 1) for a in range(na - 2, -1, -1)] + [idx(0, b) for b in range(nb - 2, 0, -1)]; R_ = []
        XX = np.vstack([X, X2])
        for i in range(len(rim)):
            a, b = rim[i], rim[(i + 1) % len(rim)]; o = np.cross(XX[b] - XX[a], XX[a + m] - XX[a]); t = [(a, b, b + m), (a, b + m, a + m)]; R_ += t if o @ (X[a] + X[b] - 2 * X.mean(0)) > 0 else [(p, r, q) for p, q, r in t]
        sc = 1 / TILE; uv = np.stack([(XX - st.P[j]) @ e * sc + st.phase + .37, (XX - st.P[j]) @ st.T[j] * sc + st.v[j]], -1); FF = np.array(F + B_ + R_); C = np.vstack([np.ones((m, 3)) * .88, np.ones((m, 3)) * V(.50, .42, .36)]); out.append((XX, FF, uv[FF].reshape(-1, 2), np.vstack([N, -N]), C, None))
    return out

def tube_mesh(buf, P, R, sides=5, step=.5, tint=1., seed=0):
    """thin swept branch, closed at the tip"""
    st = Strand(P, R, step); n = len(st.P); a = np.arange(sides) / sides * 2 * math.pi; ca, sa = np.cos(a), np.sin(a); d = st.N[:, None] * ca[None, :, None] + st.B[:, None] * sa[None, :, None]; bumpy = 1 + .10 * np.sin(np.arange(n) * 2.4 + seed)[:, None, None]
    X = (st.P[:, None] + d * st.R[:, None, None] * bumpy)[:-1].reshape(-1, 3); X = np.vstack([X, st.P[-1:]]); N = np.vstack([d[:-1].reshape(-1, 3), st.T[-1:]]); F, UV = [], []; tip = len(X) - 1
    for i in range(n - 1):
        for j in range(sides):
            k = (j + 1) % sides; u0, u1 = j / sides * st.rep, (j + 1) / sides * st.rep
            if i == n - 2: F.append((i * sides + j, i * sides + k, tip)); UV += [(u0, st.v[i]), (u1, st.v[i]), ((u0 + u1) / 2, st.v[i + 1])]; continue
            q = [i * sides + j, i * sides + k, (i + 1) * sides + k, (i + 1) * sides + j]; t = [(u0, st.v[i]), (u1, st.v[i]), (u1, st.v[i + 1]), (u0, st.v[i + 1])]; F += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]; UV += [t[0], t[1], t[2], t[0], t[2], t[3]]
    A = np.clip((.74 + .26 * (N[:, 2] * .5 + .5)) * lerp(.8, 1., np.append(np.arange(n - 1).repeat(sides) / n, 1)) * tint, .2, 1); buf.add(X, F, np.array(UV) + [seed * .31, seed * .17], N, A[:, None] * V(1, .97, .94))
def tube(rec, P, R, sides=5, step=.5, tint=1., seed=0, far=9): rec.append((P, R, sides, step, tint, seed, far))
def mesh_tubes(bufs, rec, key='bark'):
    """far = last LOD that keeps the tube"""
    for lod, b in enumerate(bufs):
        for P, R, sides, step, tint, seed, far in rec:
            if lod <= far and lod < len(bufs): tube_mesh(b.setdefault(key, Buf()), P, R, max(3, sides - 2 * lod), step * (1, 2.2, 5)[lod], tint, seed)

# =============================================================== foliage
SPRIG = [(k % 2 * .5, .25 + .375 * (k // 2), .5, .375) for k in range(4)]            # atlas rects of leaf_broad (sprigs and strand grow along u)
SINGLE = [(i / 8, 0., .125, .125) for i in range(8)]                                 # 0-4 green, 5-7 dead (grow along v)
SPRAY = [(k % 2 * .5, k // 2 * .5, .5, .5) for k in range(4)]                        # leaf_pine (3 = dead spray)
class Crown:
    """collects cards once; mesh(lod) tessellates the same list for each level, so swaps never change the crown"""
    def __init__(s, rng, centre, radius): s.rng, s.c, s.r = rng, V(*centre), radius; s.cards, s.leaves, s.vines = [], [], []
    def shade(s, X, nc, nr, sh, hue, n):
        N = unit(.70 * unit(X - nc) + .34 * unit(X - s.c) + .16 * UP + .16 * n); rel = np.linalg.norm((X - nc) / nr, axis=1); up = ((X - nc)[:, 2] / nr[2]).clip(-1, 1.2); outer = np.clip(np.linalg.norm((X - s.c) / s.r, axis=1), 0, 1.15)
        k = np.clip(.12 + .34 * sstep(.25, 1.15, rel) + .30 * (up * .5 + .5) + .28 * outer ** 2, .1, 1) * sh; C = lerp(V(.60, .74, .66), V(1., .98, .80), k[:, None]) * (.62 + .42 * k)[:, None] * V(1 + hue * .10, 1 + hue * .02, 1 - hue * .16); return N, np.clip(C, .46, 1)
    def card(s, p, d, n, L, W, rect, droop, cup, nc, nr, sh=1., w0=.25, hue=0., roll=0., axis=0, keep=None):
        d = unit(d); n = unit(n - d * np.dot(n, d)); s.cards.append((p, d, n, L, W, rect, droop, cup, nc, nr, sh, w0, hue, roll, axis, s.rng.random() < .5, s.rng.random() if keep is None else keep))
    def grid(s, buf, c, rows, cols, grow=1.):
        p, d, n, L, W, (cx, cy, cw, ch), droop, cup, nc, nr, sh, w0, hue, roll, axis, flip, _ = c; mid = p + d * L * .5; L, W = L * grow, W * grow; p = mid - d * L * .5; t = np.cross(d, n)
        f = np.linspace(0, 1, rows + 1).repeat(cols + 1); g = np.tile(np.linspace(-1, 1, cols + 1), rows + 1); e = .0035
        X = p + d * (L * (f - .18 * droop * f * f))[:, None] - n * (droop * L * f ** 2 + cup * W * g ** 2 * .5 - .06 * W)[:, None] + t * (g * W * .5)[:, None] + n * (roll * W * g * f)[:, None]
        q = g * (-.5 if flip else .5) + .5; UV = np.stack([cx + e + (cw - 2 * e) * f, cy + e + (ch - 2 * e) * q] if axis == 0 else [cx + e + (cw - 2 * e) * q, cy + e + (ch - 2 * e) * f], -1); F = []
        for i in range(rows):
            for j in range(cols): a = i * (cols + 1) + j; b = a + cols + 1; F += [(a, a + 1, b + 1), (a, b + 1, b)] if (i + j) % 2 else [(a, a + 1, b), (a + 1, b + 1, b)]
        N, C = s.shade(X, nc, nr, sh, hue, n); F = np.array(F)
        if np.dot(np.cross(X[F[0][1]] - X[F[0][0]], X[F[0][2]] - X[F[0][0]]), N.mean(0)) < 0: F = F[:, [0, 2, 1]]
        buf.add(X, F, UV[F.ravel()], N, C, w0 + (1 - w0) * f)
    def leaf(s, buf, p, d, n, L, kind, nc, nr, sh, hue, w0=.7, curl=.25, wind=True):
        """real folded leaf, 8 triangles"""
        d = unit(d); n = unit(n - d * np.dot(n, d)); t = np.cross(d, n); cx, cy, cw, ch = SINGLE[kind]; f = np.array([0, .42, 1.]).repeat(3); g = np.tile([-1., 0, 1], 3); W = L * .92; hw = np.array([.55, 1, .62]).repeat(3)
        X = p + d * (L * f)[:, None] + t * (g * hw * W * .5)[:, None] + n * (np.abs(g) * W * .16 * hw - curl * L * f ** 2)[:, None]; e = .003; UV = np.stack([cx + e + (cw - 2 * e) * (.5 + .5 * g * hw), cy + e + (ch - 2 * e) * f], -1); F = []
        for i in range(2):
            for j in range(2): a = 3 * i + j; b = a + 3; F += [(a, a + 1, b + 1), (a, b + 1, b)] if j else [(a, a + 1, b), (a + 1, b + 1, b)]
        F = np.array(F); N, C = s.shade(X, nc, nr, sh, hue, n)
        if np.dot(np.cross(X[1] - X[0], X[3] - X[0]), N.mean(0)) < 0: F = F[:, [0, 2, 1]]
        buf.add(X, F, UV[F.ravel()], N, C, (w0 + (1 - w0) * f) * wind)
    def vine(s, p, L, W, az, nc, nr): s.vines.append((p, L, W, az, nc, nr, s.rng.uniform(0, 6.28), s.rng.uniform(0, .3)))
    def mesh_vine(s, buf, v, rows, cross):
        p, L, W, az, nc, nr, ph, u0 = v; f = np.linspace(0, 1, rows + 1); c = p - UP * (L * f)[:, None] + polar(az) * (.16 * L * np.sin(f * 2.2 + ph) * f)[:, None] + polar(az + 1.57) * (.10 * L * np.sin(f * 3.7 + ph * 2) * f)[:, None]; ul = min(.98 - u0, L / (8 * W))
        for k in range(cross):
            tw = az + k * math.pi / cross + f * 1.1; t = np.stack([np.cos(tw), np.sin(tw), 0 * tw], -1); X = np.stack([c - t * W * .5, c + t * W * .5], 1).reshape(-1, 3); UV = np.stack([(u0 + ul * f).repeat(2), np.tile([.128, .247], rows + 1)], -1); n = np.cross(t[0], UP)
            F = np.array([q for i in range(rows) for q in ((2 * i, 2 * i + 1, 2 * i + 3), (2 * i, 2 * i + 3, 2 * i + 2))]); N, C = s.shade(X, nc, nr, 1., 0, n)
            if np.dot(np.cross(X[1] - X[0], X[3] - X[0]), N.mean(0)) < 0: F = F[:, [0, 2, 1]]
            buf.add(X, F, UV[F.ravel()], N, C, (.15 + .85 * f).repeat(2))
    def mesh(s, budgets, real=True, l0=(2, 2)):
        """budgets = triangles allowed per LOD -> [Buf]"""
        out = []
        for lod, bud in enumerate(budgets):
            b = Buf(); rows, cols = (l0, (2, 1), (1, 1))[lod]; vr, vc = ((7, 2), (4, 2), (2, 1))[lod]
            for v in s.vines: s.mesh_vine(b, v, vr, vc)
            if lod == 0 and real:
                for l in s.leaves: s.leaf(b, *l)
            n = int((bud - b.tris()) / (rows * cols * 2)); cs = sorted(s.cards, key=lambda c: c[-1])
            if n < len(cs): print(f'    lod{lod}: {n}/{len(cs)} cards')
            grow = max(1, len(cs) / max(n, 1)) ** .42
            for c in cs[:max(n, 0)]: s.grid(b, c, rows, cols, grow)
            out.append(b)
        return out
    def pad(s, rec, c, r, cards, size, clumps=6, w=1.):
        """airy cluster: twigs fan out from the limb tip, each carries a rosette of sprigs; gaps stay open between the rosettes"""
        rng = s.rng; U = rng.uniform; c = V(*c); hue0 = rng.normal(0, .5); ph = U(0, 6.28); out0 = unit((c - s.c) * V(1, 1, .3)); K = []
        for i in range(clumps):
            z = lerp(.95, -.38, (i + .5) / clumps); a = ph + i * 2.399963 + U(-.3, .3); q = math.sqrt(1 - z * z); K.append((c + V(q * math.cos(a), q * math.sin(a), z * .72) * r * U(.56, .86) + out0 * r * .12, r * U(.38, .54) * (1 if z > 0 else .82)))
        ar = np.array([k[1] ** 2 for k in K]); ar /= ar.sum()
        for (k, kr), sh in zip(K, ar):
            m = lerp(c - UP * r * .25, k, .5) + rng.normal(size=3) * .08 * r; tube(rec, [c - UP * r * .30, m, lerp(m, k, .8)], [.030 + .012 * r, .020 + .007 * r, .005], 4, .7, .8, U(0, 9), 1); n = max(3, int(round(cards * sh))); hue = hue0 + rng.normal(0, .35); g0 = unit(k - c + UP * .15 * r)
            for i in range(n):
                z = 1 - 1.55 * (i + .5) / n; a = i * 2.399963 + U(-.4, .4); q = math.sqrt(max(0, 1 - z * z)); dn = unit(V(q * math.cos(a), q * math.sin(a), z * .8) + g0 * .35 + rng.normal(size=3) * .16); L = size * U(.76, 1.2) * (.80 if dn[2] > .55 else 1)
                nn = UP * U(.25, 1.) + dn * .25 + rng.normal(size=3) * .55 if i % 5 < 2 else dn + V(dn[0], dn[1], 0) * .4 + rng.normal(size=3) * .32; g = dn if i % 5 < 2 else unit(np.cross(dn, rng.normal(size=3)) + dn * .35 + UP * U(-.5, .3)); b0 = k + dn * kr * U(.0, .25) if i % 5 < 2 else k + dn * kr * U(.55, .95) - g * L * .45
                s.card(b0, g, nn, L, L * .75 * U(.92, 1.1), SPRIG[rng.integers(4)], U(.14, .50), U(.10, .60), lerp(c, k, .6), V(kr, kr, kr) * 1.25 + r * .35, U(.86, 1.1), hue=hue + rng.normal(0, .3), roll=U(-.18, .18))
    def fringe(s, rec, count, size=.30):
        """little twigs with modelled leaves around the crown surface"""
        rng = s.rng; U = rng.uniform; cs = sorted(s.cards, key=lambda c: -np.linalg.norm((c[0] + c[1] * c[3] - s.c) / s.r) + .25 * rng.random())[:count]
        for c in cs:
            p, d, n, L = c[:4]; b0 = p + d * L * U(.55, .8) + n * .03; d2 = unit(d + rng.normal(size=3) * .35 - UP * .1); LL = size * U(1.4, 2.2); q = [b0, b0 + d2 * LL * .5 + UP * .02, b0 + d2 * LL - UP * .06]; tube(rec, q, [.011, .008, .003], 3, .5, .85, 1, 0); t = unit(np.cross(d2, n))
            for i in range(5):
                f = (.30, .50, .68, .86, .98)[i]; sd = (1, -1, 1, -1, 0)[i]; s.leaves.append((lerp(q[0], q[2], f) + UP * .02 * math.sin(f * 3), unit(d2 * .7 + t * sd + rng.normal(size=3) * .18 - UP * .12), n + rng.normal(size=3) * .3, size * U(.75, 1.1), int(rng.integers(5)), c[8], c[9], c[10], c[12] + rng.normal(0, .3), .7, U(.1, .4)))

# =============================================================== asset builders
ASSETS = {}
def asset(name, *budget):
    def deco(fn): ASSETS[name] = (fn, budget); return fn
    return deco
BAKED = {}
def finish(name, lods, bark='bark_giant'):
    """weld the triangle soups and keep them for the cache. lods = [{key: Buf}]"""
    M = dict(bark=bark, bark2='bark_twist', wood='bark_wood', wood2='bark_woodsplit', rings='bark_rings', leaf='leaf_broad', needle='leaf_pine'); o = {}
    for lod, bufs in enumerate(lods):
        for k, b in bufs.items():
            if not b.n: continue
            P, F, UV, N, C, W = [np.concatenate(x) for x in (b.P, b.F, b.UV, b.N, b.C, b.W)]; c = F.ravel()
            for part in range(0, len(F), 1 << 18):       # (never split in practice)
                key = np.stack([c, *np.round(UV * 16384).astype(np.int64).T], -1); _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True); vi = c[first]; T_ = inv.reshape(-1, 3)
                a, b_, c_ = P[vi][T_[:, 0]], P[vi][T_[:, 1]], P[vi][T_[:, 2]]; T_ = T_[np.linalg.norm(np.cross(b_ - a, c_ - a), axis=1) > 1e-8]; order = np.full(len(vi), -1); seen = np.unique(T_.ravel(), return_index=True); rank = seen[0][np.argsort(seen[1])]; order[rank] = np.arange(len(rank)); T_ = order[T_]; vi, fi = vi[rank], first[rank]
                pre = f'{lod}|{k}|{M[k]}|'; o[pre + 'P'] = P[vi].astype(np.float32); o[pre + 'F'] = T_.astype(np.uint32); o[pre + 'UV'] = UV[fi].astype(np.float32); o[pre + 'N'] = unit(N[vi]).astype(np.float32); o[pre + 'C'] = np.clip(C[vi], .02, 1).astype(np.float32); o[pre + 'W'] = np.clip(W[vi], 0, 1).astype(np.float32)
    BAKED[name] = o
def merge(lods, key, bufs):
    for o, b in zip(lods, bufs): o[key] = b
    return lods

def giant(name, seed, H=20., nst=6, tr=.95, sr=.72, tw=.16, lean=(1., .6), rootD=7.5, limbR=6.5, split=(7.5, 10.), wood=(36000, 5000, 1000), total=(58500, 13800, 3950),
          padr=2.3, csize=1.75, vines=2, xroots=3, k=.078, voxel=.055, sec=(3, 4), leaders=2, aod=2.4, bark='giant', ncards=1750, nreal=60, clumps=7, hollow=None, nbroken=2, npeel=12):
    use_bark(bark)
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
    twigs = []
    for (P, R, a) in limbs:         # secondary branches
        L, Rr = spline(P, R, .15); n = rng.integers(*sec, endpoint=True)
        for j in range(n):
            t = lerp(.30, .88, (j + U(.1, .9)) / n); k_ = int(t * (len(L) - 1)); p, r = L[k_], Rr[k_]; tan = unit(L[min(k_ + 1, len(L) - 1)] - L[k_ - 1])
            sd = unit(np.cross(tan, UP)) * (1 if j % 2 else -1); d = unit(tan * U(.4, .8) + sd * U(.6, 1.) + UP * U(.05, .55)); ln = limbR * U(.30, .48)
            q = [p, p + d * ln * .33 + UP * .06 * ln, p + d * ln * .68 - UP * U(-.02, .10) * ln, p + d * ln + UP * U(.0, .2) * ln]
            rr = max(r * U(.48, .66), .10)
            S.append(Strand(q, [rr, rr * .8, rr * .58, max(rr * .32, .06)], phase=U(0, 9)))
            tips.append((q[-1], U(.70, .92)))
    ends = []
    for i in range(2 if sc > .8 else 1):      # dead broken stubs
        h = U(.5, .95) * hs; a = U(0, 6.28); p = axis(h) + polar(a, ar(h) * .8); d = unit(polar(a, 1, U(.2, .8))); L = U(1.8, 2.8) * sc
        sd = np.cross(d, UP) * U(-.3, .3) * L
        S.append(Strand([p, p + d * L * .4 - UP * .12 * L, p + d * L * .75 + sd, p + d * L + sd * .6 + UP * .32 * L], [.34 * sc, .20 * sc, .15 * sc, .11 * sc], phase=U(0, 9))); ends.append((lerp(S[-1].P[-1], S[-1].P[-4], .7), S[-1].T[-3], .14 * sc))
    # merge close tips into pads
    tips.sort(key=lambda t: -t[1]); pads = []
    for p, w in tips:
        for q in pads:
            if np.linalg.norm(q[0] - p) < padr * .95: q[0] = q[0] * .75 + p * .25; q[1] = min(1.25, q[1] + .06); break
        else: pads.append([np.array(p, float), w])
    # ---- v2 detail, on its own random stream so the silhouettes above never move
    r2 = np.random.default_rng(seed + 1000); u2 = r2.uniform; base = Solid(S, k=k * max(sc, .6), voxel=voxel)
    def skin(z, az):        # outermost surface point at height z towards azimuth az
        q = axis(z) + polar(az) * np.linspace(0, 4.5 * tr + 1, 120)[:, None]; w = base.wood(q)[0]; i = np.nonzero(w < 0)[0]; return q[i[-1]] if len(i) else axis(z)
    for i in range(nbroken):        # broken limbs: fat collar, splintered end
        z = u2(.42, .95) * hs; az = u2(0, 6.28); p = skin(z, az); d = unit(polar(az + u2(-.4, .4), 1, u2(.25, .7))); r = u2(.20, .30) * sc ** .7; L = u2(.55, 1.1) * sc ** .7
        S.append(Strand([p - d * .5 * sc, p - d * .05 * sc, p + d * L * .55, p + d * (L + .25)], [r * 1.5, r * 1.55, r * 1.02, r * .92], step=.12, phase=u2(0, 9))); S[-1].relief = .6; ends.append((p + d * L, d, r))
    for st in S[1:nst + 1]:         # knots, eyes and burls along the main strands
        for _ in range(2 if sc > .8 else 1):
            z = u2(.8, hs) * (1 if sc > .8 else .9); j = int(np.abs(st.P[2:-2, 2] - z).argmin()) + 2; o = st.P[j] - axis(z); az = math.atan2(o[1], o[0]) + u2(-.7, .7); r = u2(.13, .30) * sc ** .8; st.knot(z, az, r, r * u2(.28, .42), r2.choice((0., 1.6, 2.0)))
    for i in range(int(16 * sc ** .5)):          # secondary rootlets creeping away from the roots
        st = S[1 + r2.integers(nst)]; j = int(np.argmin(np.abs(st.s - u2(.12, .55) * rootD))); p = st.P[j]; o = unit(p * V(1, 1, 0)); sd = unit(np.cross(st.T[j], UP)) * r2.choice((-1, 1)); L = u2(.8, 2.0) * sc ** .7; r = min(st.R[j] * .32, .085); q = p + sd * st.R[j] * .55
        P = [q, q * V(1, 1, 0) + sd * L * .35 + o * L * .15 + UP * r * .7, q * V(1, 1, 0) + sd * L * .55 + o * L * .55 + UP * r * .2, q * V(1, 1, 0) + sd * L * .62 + o * L + UP * -.12]; tube(twigs, P, [r * 1.25, r, r * .65, r * .25], 6, .22, .8, i, 1 if r > .05 else 0)
    hole = None
    if hollow: hz, haz, ha, hb = hollow; hp = skin(hz, haz); hd = polar(haz); hole = lambda P: np.sqrt((((P - hp) @ hd + .10) / 1.05) ** 2 + ((P - hp) @ np.cross(UP, hd) / ha) ** 2 + ((P - hp)[:, 2] / hb) ** 2 + 1e-9)
    def cut(P, sd):
        c = np.full(len(P), -1.)
        for (p, d, r) in ends: q = P - p; a_ = q @ d; rad = np.linalg.norm(q - a_[:, None] * d, axis=1); c = np.maximum(c, np.minimum(a_ + r * (.9 * np.abs(vnoise(q - a_[:, None] * d, 5.5 / r * .3, 3)) + .7 * vnoise(q - a_[:, None] * d, 11 / r * .3, 5)) , r * 2.4 - rad))
        out = [c]
        if hole: out.append((1 - hole(P) + .10 * vnoise(P, 3.1, 7)) * ha)
        return np.stack(out, -1)
    sol = Solid(S, k=k * max(sc, .6), voxel=voxel, cut=cut)
    if hole:
        disp0 = sol.displace; sol.displace = lambda P, N: disp0(P, N) + N * (.13 * np.exp(-((hole(P) - 1.22) / .22) ** 2) * (hole(P) > 1.02))[:, None]
    def g_(X, n):       # hollow: grain runs inwards from the lip
        q = X - hp; a_ = np.arctan2(q[..., 2] / hb, q @ np.cross(UP, hd) / ha); a0 = a_[:, :1]; return np.stack([(a0 + (a_ - a0 + math.pi) % (2 * math.pi) - math.pi) * 2 / (2 * math.pi), (q @ hd) / 1.1], -1)
    def relayer(c, L):
        if hole: h_ = hole(c); L[(L == 1) & (h_ > 1.07)] = -1; L[(L == -1) & (h_ < .97)] = 1
    focus = lambda P: np.clip(1 - .85 * sstep(4.5 * sc, 10.5 * sc, P[:, 2]), .1, 1) * lerp(.25, 1, sstep(-.35, -.05, P[:, 2]))
    lods, bvh = build_wood(sol, wood, seed, aod=aod, focus=focus, peel=npeel, relayer=relayer, cut_mats=[('wood', ends_uv(ends)), ('wood', g_)], dark=lambda X, L: V(.80, .72, .64) * lerp(1, .22, sstep(-.05, -.55, (X - hp) @ hd))[:, None] if L == 1 else V(.86, .80, .74))
    # fine twigs feeding every pad
    for p, w in pads:
        for j in range(3):
            q_ = p - axis(p[2]); az = math.atan2(q_[1], q_[0]) + (j - 1) * .8 + U(-.2, .2); d = unit(polar(az, 1, U(.0, .7))); L = padr * w * U(.45, .72); e = np.cross(d, UP) * U(-.2, .2)
            tube(twigs, [p - d * .25, p + d * L * .5 + UP * .1 + e, p + d * L], [.075 * sc ** .5, .05 * sc ** .5, .015], 5, .3, .85, j, 1)
    for p, w in list(pads):         # drapes: smaller pads sagging under the rim give the crown depth
        if U() < .55:
            o = p - axis(p[2]); o[2] = 0; o = unit(o); sd = np.cross(o, UP) * U(-.8, .8); pads.append([p + (o * U(.1, .8) + sd) * padr * w - UP * padr * w * U(.75, 1.15), w * U(.48, .64)])
            q = pads[-1][0]; tube(twigs, [p, lerp(p, q, .35) + o * .16 + UP * .10, lerp(p, q, .7) + o * .18, q], [.10 * sc ** .5, .075 * sc ** .5, .05 * sc ** .5, .015], 5, .4, .85, 1, 1)
    cz = np.array([p for p, _ in pads]); c = cz.mean(0) - UP * 1.0; rad = np.max(np.abs(cz - c), 0) + padr; cr = Crown(rng, c, rad); tot = sum(w ** 2 for _, w in pads)
    for p, w in pads: cr.pad(twigs, p + UP * padr * w * .22, padr * w, ncards * w ** 2 / tot, csize * (.84 + .16 * w), max(3, int(round(clumps * w))), w)
    cr.fringe(twigs, nreal)
    for i in range(max(4, int(len(pads) * .55))):       # trailing leafy strands
        p, w = pads[rng.integers(len(pads))]; q = p + polar(U(0, 6.28), padr * w * U(.4, .9), -padr * w * .20); cr.vine(q, U(1.6, 3.6) * sc ** .6, .52 * sc ** .3, U(0, 6.28), p, V(padr, padr, padr * 1.4))
    mesh_tubes(lods, twigs); merge(lods, 'leaf', cr.mesh([t - sum(b.tris() for b in o.values()) for t, o in zip(total, lods)])); finish(name, lods, 'bark_' + bark); print('  pads', len(pads), 'cards', len(cr.cards), 'leaves', len(cr.leaves))

@asset('tree_giant_a', 60000, 14000, 4000)
def _(r): giant(r, 11, H=20.5, nst=6, tw=.17, lean=(1.1, .7), hollow=(2.5, 5.0, .30, .58))
@asset('tree_giant_b', 60000, 14000, 4000)
def _(r): giant(r, 23, H=18.5, nst=7, tw=-.24, lean=(1.5, .5), rootD=8.5, limbR=7.2, tr=1.1, sr=.66, vines=3, split=(6.8, 9.2), nbroken=3)
@asset('tree_giant_c', 60000, 14000, 4000)
def _(r): giant(r, 37, H=22.5, nst=5, tw=.12, lean=(.7, 1.3), rootD=6.8, limbR=5.8, tr=.82, sr=.74, vines=2, split=(8.5, 11.5), padr=2.2, hollow=(3.4, 2.0, .24, .50))
MID = dict(vines=1, xroots=1, wood=(15500, 2500, 600), total=(27700, 6950, 2470), sec=(2, 3), leaders=1, aod=1.4, bark='twist', voxel=.036, ncards=1000, nreal=36, clumps=6, nbroken=1, npeel=6)
@asset('tree_mid_a', 28000, 7000, 2500)
def _(r): giant(r, 41, H=12.5, nst=3, tw=.30, lean=(.9, .5), rootD=3.4, limbR=4.0, tr=.30, sr=.36, split=(4.6, 6.4), padr=1.65, csize=1.36, k=.09, **MID)
@asset('tree_mid_b', 28000, 7000, 2500)
def _(r): giant(r, 58, H=10.5, nst=4, tw=-.38, lean=(1.2, .8), rootD=3.2, limbR=4.3, tr=.31, sr=.275, split=(3.2, 5.2), padr=1.55, csize=1.32, k=.08, **MID)

@asset('sapling_a', 8000, 1800, 500)
def _(name):
    use_bark('twist'); rng = np.random.default_rng(71); U = rng.uniform; b = []; tips = []; S = []
    for i, (h, a0, r) in enumerate(((5.0, .4, .085), (3.9, 2.7, .065), (2.9, 4.6, .05))):
        P = [polar(a0, .05, -.25)] + [polar(a0 + .5 * math.sin(t * 4 + i), .05 + .9 * t ** 1.3 * (1 if i else .45) + .10 * math.sin(t * 7), h * t) for t in (.2, .45, .7, 1.)]
        tube(b, P, [r * 1.7, r * 1.1, r * .85, r * .6, r * .2], 9, .16, .95, i); tips.append((P[-1], .75))
        for j in range(3 if i == 0 else 2):
            t = .45 + .17 * j; k_ = spline(P, [1] * 5, .1)[0]; q = k_[int(t * (len(k_) - 1))]; a = U(0, 6.28); d = unit(polar(a, 1, .55)); L = U(.8, 1.2); tube(b, [q, q + d * L * .5 + UP * .1, q + d * L], [r * .5, r * .35, r * .12], 6, .25, .85, j, 1); tips.append((q + d * L, U(.5, .68)))
    for i in range(6): a = i * 1.05 + U(-.3, .3); L = U(.35, .7); tube(b, [polar(a, .03, .22), polar(a, .12, .05), polar(a + .2, L * .6, .015), polar(a + .35, L, -.10)], [.05, .042, .026, .01], 6, .12, .8, i, 0)
    c = np.mean([t[0] for t in tips], 0) - UP * .4; cr = Crown(rng, c, V(1.8, 1.8, 2.2)); tot = sum(w * w for _, w in tips)
    for p, w in tips: cr.pad(b, p, .95 * w, 370 * w * w / tot, .80, 5, w)
    cr.fringe(b, 26, .24); lods = [{}, {}, {}]; mesh_tubes(lods, b); merge(lods, 'leaf', cr.mesh([t - o['bark'].tris() for t, o in zip((7900, 1780, 490), lods)])); finish(name, lods, 'bark_twist')

def pine(name, seed, H, R0, boughs, reach, dead, wood=(6000, 900, 260), bare=.26, total=(15800, 3950, 1180)):
    use_bark('pine'); rng = np.random.default_rng(seed); U = rng.uniform; ph = U(0, 6.28, 3); S = []
    ax = lambda h: V(.10 * math.sin(h * .35 + ph[0]) + .012 * h, .10 * math.sin(h * .28 + ph[1]), h); hh = np.linspace(0, H, 12)
    S.append(Strand([ax(-.6)] + [ax(h) for h in hh], [R0 * 1.25, R0 * 1.12] + [R0 * (1 - h / H) ** .8 + .035 for h in hh[1:]], step=.4, lobes=5, amp=.08, twist=.12))
    for i in range(5):
        a = i / 5 * 6.283 + U(-.3, .3); d = R0 * U(2.6, 4.2); S.append(Strand([polar(a, d, -.3), polar(a + .1, d * .6, .05), polar(a, R0 * .9, .55), ax(1.7) + polar(a, R0 * .45)], [.07, R0 * .3, R0 * .45, R0 * .35], phase=U(0, 9)))
    b = []; r2 = np.random.default_rng(seed + 1000); u2 = r2.uniform
    for i in range(9): z = u2(.6, H * .5); S[0].knot(z, u2(0, 6.28), u2(.09, .16), u2(.03, .05), 1.8)
    for i in range(7): a = u2(0, 6.28); L = u2(.5, 1.2); d = R0 * u2(1.6, 3.0); tube(b, [polar(a, d * .8, .10), polar(a + .3, d + L * .4, .03), polar(a + .45, d + L, -.08)], [.05, .035, .01], 5, .25, .8, i, 0)
    lods, _ = build_wood(Solid(S, k=.08, voxel=.042), wood, seed, green=.8, aod=1.3, focus=lambda P: np.clip(1 - .8 * sstep(4, 11, P[:, 2]), .1, 1), peel=5)
    cr = Crown(rng, ax(H * .55), V(reach, reach, H * .5)); specs = []; cones = []
    for i in range(dead):          # bare crooked dead limbs under the crown, Firewatch style
        h = H * U(.13, bare + .10); a = U(0, 6.28); L = U(1.4, 2.8); d = polar(a); p = ax(h); s_ = U(-.5, .5); r = R0 * .20
        P = [p, p + d * L * .35 + UP * .28 * L, p + polar(a + s_ * .4, L * .72, .10 * L), p + polar(a + s_, L, -.22 * L)]
        tube(b, P, [r, r * .7, r * .5, .015], 6, .3, .8, i, 1)
        q = P[2]; tube(b, [q, q + polar(a + s_ + .9, L * .25, -.15 * L), q + polar(a + s_ + .7, L * .42, -.38 * L)], [r * .4, r * .3, .01], 4, .4, .75, i, 0)
        for j in range(3): f = (.55, .75, .95)[j]; q = lerp(P[1], P[3], f); cr.card(q, polar(a + s_ + (j - 1) * .9, 1, -.5), UP + polar(a + 1.5, .4), L * .55, L * .5, SPRAY[3], .3, .2, q - UP * .5, V(1, 1, 1.), 1., hue=0, axis=1)
    h = H * bare; a = U(0, 6.28); i = 0
    while h < H * .975:
        t = (h / H - bare) / (1 - bare); L = reach * (1 - t) ** .75 * U(.45, 1.22) * (.72 + .28 * min(1, t * 6)) + .35
        specs.append((h, a, L, t)); a += 2.4 + U(-.55, .55); h += H * (1 - bare) / boughs * U(.3, 1.75) * lerp(1.15, .75, t)
    def ncards(L): return max(3, int(round(3. + L * 5.0)))
    for (h, a, L, t) in specs:
        p = ax(h); up = lerp(-.02, .75, t ** 1.5); dr = lerp(.52, .12, t) * U(.8, 1.2); sw = U(-.25, .25); r = (.05 + .022 * L) * (1 - .4 * t)
        P = [p + UP * 0, p + polar(a, L * .35, L * (up * .4 + .10)), p + polar(a + sw * .5, L * .70, L * (up * .7 - dr * .35)), p + polar(a + sw, L, L * (up - dr) * .9)]
        tube(b, P, [r, r * .75, r * .45, .012], 5, .8, .8, i, 2 if L > reach * .55 else 1); C, _ = spline(P, [1] * 4, .08); i += 1; n = ncards(L)
        for j in range(n):
            f = lerp(.16, .98, (j + U(0, .8)) / n); k_ = min(int(f * (len(C) - 1)), len(C) - 2); q = C[k_]; tan = unit(C[k_ + 1] - C[max(k_ - 1, 0)]); sd = unit(np.cross(tan, UP)) * (1 if j % 2 else -1); sz = lerp(1.15, .74, f) * (.66 + .16 * L) * U(.8, 1.2); hang = j % 4 == 3 and L > 1.2
            if j == n - 1: g = tan; q = C[-1] - tan * sz * .6; nn = UP + sd * .3
            elif hang: g = unit(-UP * 1.0 + tan * U(.1, .6) + sd * U(.0, .35)); nn = sd + tan * U(-.6, .6)            # curtains under the bough
            else: g = unit(tan * U(.35, .9) + sd * U(.6, 1.1) - UP * U(.05, .75) * lerp(1, .3, t)); nn = UP * 1.0 + sd * U(.0, .9) + tan * .1
            cr.card(q, g, nn, sz * (.85 if hang else 1), sz * U(.80, .98) * (.8 if hang else 1), SPRAY[rng.integers(3)], U(.18, .55), U(.15, .65), p + (q - p) * .35 - UP * .7, V(L * .75, L * .75, 1.3), U(1.0, 1.25) * lerp(.95, 1.08, t), .15, hue=U(-.8, .5), axis=1)
        if L > 1.6 and U() < .55:       # cones hanging near the bough tips
            for j in range(rng.integers(1, 4)): k_ = int(U(.55, .92) * (len(C) - 1)); cones.append((C[k_] + polar(U(0, 6.28), .07, -.03), U(.24, .34), U(0, 6.28)))
    top = ax(H)
    for j in range(5): cr.card(top - UP * (.75 + .1 * j), UP + polar(j * 1.26, .22), polar(j * 1.26), 1.2, .8, SPRAY[j % 3], .05, .2, top - UP, V(.7, .7, 1.2), 1.05, .15, axis=1, keep=0)
    mesh_tubes(lods, b)
    for c in cones[:16]: cone(lods[0]['bark'], *c)
    merge(lods, 'needle', cr.mesh([t - sum(b.tris() for b in o.values()) for t, o in zip(total, lods)])); finish(name, lods, 'bark_pine'); print('  boughs', len(specs), 'cards', len(cr.cards))
def cone(buf, p, L, az):
    """hanging pine cone: spiral of lifted scales on a spindle"""
    nr, ns = 6, 7; X, N, C = [], [], []; prof = lambda t: L * .30 * math.sin(math.pi * min(1, .16 + t * .80)) ** .8
    for i in range(nr * 2):
        t = i / (nr * 2 - 1); lip = i % 2
        for j in range(ns): a = az + (j + .5 * (i // 2 % 2)) / ns * 6.283; r = prof(t) * (1.0 if lip else .66); X.append(p + polar(a, r, -L * t - (0 if lip else -.0))); N.append(unit(polar(a, 1, -.5 if lip else .2))); C.append(V(.95, .80, .66) if lip else V(.42, .34, .30))
    F = []
    for i in range(nr * 2 - 1):
        for j in range(ns): k = (j + 1) % ns; a, b, c, d = i * ns + j, i * ns + k, (i + 1) * ns + k, (i + 1) * ns + j; F += [(a, c, b), (a, d, c)]
    e = (nr * 2 - 1) * ns; X.append(p - UP * L * 1.04); N.append(-UP); C.append(V(.8, .68, .56)); F += [(e + j, len(X) - 1, e + (j + 1) % ns) for j in range(ns)]; X = np.array(X); F = np.array(F); U_ = np.stack([np.arange(len(X)) % ns / ns * .3, np.arange(len(X)) // ns * .05], -1); buf.add(X, F, U_[F.ravel()], np.array(N), np.array(C))
@asset('pine_a', 16000, 4000, 1200)
def _(r): pine(r, 83, 21., .50, 42, 4.7, 5)
@asset('pine_b', 16000, 4000, 1200)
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

def wrap_uv(ax, c, R, scale=1.15, flare=0., warp=0.):
    """grain along ax, unrolled around it: no projection seams on round forms"""
    ax = unit(ax); e1 = unit(np.cross(ax, UP if abs(ax[2]) < .9 else V(1, 0, 0))); e2 = np.cross(ax, e1)
    def f(X, n):
        q = X - c; th = np.arctan2(q @ e2, q @ e1); sh = X.shape[:2]
        if warp: th = th + warp / R * vnoise(X.reshape(-1, 3) * V(1, 1, .5), 1.1, 31).reshape(sh); q = q + ax * (warp * 2 * vnoise(X.reshape(-1, 3), .9, 37).reshape(sh))[..., None]
        t0 = th[:, :1]; th = t0 + (th - t0 + math.pi) % (2 * math.pi) - math.pi; return np.stack([th * max(1, round(2 * math.pi * R / scale)) / (2 * math.pi), (q @ ax - flare * np.clip(np.linalg.norm(q - (q @ ax)[..., None] * ax, axis=-1) - R, 0, 9)) / scale], -1)
    return f
def ends_uv(ends, scale=.6):
    """grain that follows each broken limb: every face uses the axis of its nearest end"""
    fs = [wrap_uv(d, p, r, scale) for p, d, r in ends]
    def f(X, n):
        c = X.mean(1); k = np.argmin([np.linalg.norm(c - p, axis=1) for p, _, _ in ends], 0); o = np.zeros(X.shape[:2] + (2,))
        for i, g in enumerate(fs):
            m = k == i
            if m.any(): o[m] = g(X[m], n[m])
        return o
    return f
def shed(P, sd, thick, f, seed, bias):
    """cut layer: patches where the bark has fallen off, `thick` deep with a crisp broken lip"""
    m = vnoise(P, f, seed) + .45 * vnoise(P, f * 2.7, seed + 1) + .09 * vnoise(P, f * 8, seed + 2) + bias; return np.minimum(m * .32 / f, sd + thick)
def splinters(q, a, seed):
    """sharp fibre spikes: ridged noise sampled across the grain, 0 .. ~1.6"""
    n = lambda f, k: 1 - np.abs(vnoise(q, f, seed + k)) * 2; return a * (np.clip(n(3.1, 0), 0, 1) ** 1.6 * .75 + np.clip(n(7.5, 1), 0, 1) ** 2 * .5 + np.clip(n(17, 2), 0, 1) ** 2 * .28)

@asset('stump_a', 16000, 3000)
def _(name):
    use_bark('giant', .40); rng = np.random.default_rng(103); U = rng.uniform; S = [Strand([V(0, 0, -.6), V(0, 0, 1.2), V(.1, 0, 4.2)], [1.15, .95, .85], lobes=5, amp=.14, twist=.3)]; tb = []
    for i in range(7):
        a = i / 7 * 6.283 + U(-.2, .2); D = U(2.4, 4.0); r = U(.34, .5); b = U(-.35, .35)
        S.append(Strand([polar(a + b, D * 1.03, -.13), polar(a + b * .8, D * .74, .07), polar(a + b * .2, D * .5, .22), polar(a, 1.15, .75), polar(a + .15, .92, 1.8), polar(a + .4, .82, 4.2)], [.035, r * .36, r * .70, r, r, r * .9], step=.14, lobes=3, amp=.15, twist=.4, phase=U(0, 9)))
    r2 = np.random.default_rng(1103); u2 = r2.uniform
    for st in S[1:]: 
        if u2() < .7: j = np.array([0, st.P[len(st.P) // 2][0], 0]); st.knot(u2(.7, 1.3), math.atan2(st.P[len(st.P) // 2][1], st.P[len(st.P) // 2][0]) + u2(-.3, .3), u2(.12, .2), .06, r2.choice((0, 1.8)))
    for i in range(16): st = S[1 + i % 7]; j = int(u2(.16, .40) * len(st.P)); p = st.P[j]; o = unit(p * V(1, 1, 0)); sd_ = unit(np.cross(o, UP)) * r2.choice((-1, 1)); L = u2(.5, 1.2); r = u2(.03, .06); q = p * V(1, 1, 0) + sd_ * st.R[j] * .5; tube(tb, [q + UP * p[2] * .5, q + sd_ * L * .10 + o * L * .3 + UP * .04, q + sd_ * L * .28 + o * L * .65 + UP * .01, q + sd_ * L * .36 + o * L - UP * .12], [r * 1.3, r, r * .6, .01], 6, .12, .8, i, int(L > .95))
    fl = lambda P: .42 + .16 * vnoise(P * V(1, 1, 0), 1.6, 4)
    def cut(P, sd):
        th = np.arctan2(P[:, 1], P[:, 0]); q = np.stack([np.cos(th), np.sin(th), np.zeros(len(P))], -1); r = np.hypot(P[:, 0], P[:, 1]); q2 = np.stack([P[:, 0], P[:, 1], np.zeros(len(P))], -1)
        jag = 1.40 + 1.05 * np.clip(np.cos(th - .7), 0, 1) ** 2 + .50 * np.abs(vnoise(q, 4.2, 3)) + splinters(q2, .72, 12); jag = jag * np.clip(.62 + .38 * r / .95, 0, 1.05)
        bowl = .60 + .20 * vnoise(q, 2.5, 9) + .05 * vnoise(q, 14, 10) - r; inner = np.minimum(bowl, P[:, 2] - fl(P)); return np.stack([(P[:, 2] - jag) * .36, inner, shed(P * V(1, 1, .6), sd, .034, 1.1, 21, -.42 + .42 * np.clip(P[:, 2] - .6, -1, 1.4) - 1.2 * sstep(.45, .15, P[:, 2]))], -1)
    def relayer(c, L): L[(L == 1) & (c[:, 2] < fl(c) + .05)] = 3
    w_ = wrap_uv(UP, V(0, 0, 0), .95, .56, flare=1., warp=.07); lods, _ = build_wood(Solid(S, k=.09, voxel=.034, cut=cut), (14600, 2650), 5, aod=1.3, peel=0, relayer=relayer, lip=True, focus=lambda P: np.clip(sstep(-.22, -.04, P[:, 2]) * lerp(.2, 1, sstep(.45, .8, np.hypot(P[:, 0], P[:, 1]))) * lerp(1, .55, sstep(1.1, 1.7, P[:, 2])), .05, 1), cut_mats=[('wood2', w_), ('wood2', w_), ('wood2', w_), ('rings', planar(UP, V(0, 0, 0), 2.1))],
        dark=lambda X, L: {0: V(1, .97, .93), 1: V(.74, .62, .54), 2: V(.92, .84, .76), 3: V(.80, .68, .58)}[L] * lerp(.72, 1, sstep(.3, 1.6, X[:, 2]))[:, None] * lerp(V(1, 1, 1), V(.66, .55, .47), .75 * sstep(.05, .6, vnoise(X * V(1, 1, .45), 1.9, 61) + .4 * vnoise(X * V(1, 1, .3), 6., 62))[:, None])); mesh_tubes(lods, tb); finish(name, lods, 'bark_giant')

def log(name, seed, L, R, hollow, stubs, bark, bow=.25, off=-.30):
    use_bark(bark); rng = np.random.default_rng(seed); U = rng.uniform; zc = R * .80; ax = lambda t: V(L * (t - .5), bow * math.sin(t * 3.1) - bow * .5, zc + .10 * math.sin(t * 5))
    ts = np.linspace(-.06, 1.06, 8); S = [Strand([ax(t) for t in ts], [R * lerp(1.0, .80, t) for t in ts], step=.3, lobes=6, amp=.12, twist=.22)]; ends = []
    for i in range(3):
        f = i / 3 * 6.283 + U(-.4, .4); r = R * U(.34, .48); S.append(Strand([ax(t) + (R * lerp(1, .8, t) * .72) * V(0, math.cos(f + 1.1 * t), math.sin(f + 1.1 * t)) for t in ts], [r] * 8, phase=U(0, 9), lobes=3, amp=.12, twist=.4))
    for (t, a, ln) in stubs:
        p = ax(t); d = unit(V(.45, math.cos(a), math.sin(a))); S.append(Strand([p, p + d * R * .8, p + d * (R + ln * .4), p + d * (R + ln) + UP * .12, p + d * (R + ln + .3) + UP * .2], [R * .50, R * .44, R * .27, R * .20, R * .19], step=.12, phase=U(0, 9))); S[-1].relief = .6; ends.append((p + d * (R + ln) + UP * .12, S[-1].T[-2], R * .2))
    r2 = np.random.default_rng(seed + 1000); u2 = r2.uniform
    for i in range(7): st = S[r2.integers(0, 4)]; j = int(u2(.12, .88) * len(st.P)); r = u2(.10, .2) * R ** .5; st.knots.append((st.s[j], u2(-3.1, 3.1), r, r * u2(.25, .4), r2.choice((0, 1.8))))
    def cut(P, sd):
        q = P * V(0, 1, 1); rr = np.hypot(P[:, 1], P[:, 2] - zc); a = -L / 2 - P[:, 0] + .035 * vnoise(q, 3, seed) + .012 * vnoise(q, 19, seed); b = (P[:, 0] - L / 2 - .12 + .55 * np.abs(vnoise(q, 2.6, seed + 1)) + splinters(q, .62, seed + 3)) * .42; c = np.full(len(P), -1.)
        for (p, d, r) in ends: q_ = P - p; a_ = q_ @ d; e_ = q_ - a_[:, None] * d; c = np.maximum(c, np.minimum(a_ + r * splinters(e_ / r * .3, 1.3, 5), r * 2.4 - np.linalg.norm(e_, axis=1)))
        out = [a, b, c, shed(P * V(.55, 1, 1), sd, .05 + .02 * R, 1.25, seed + 31, off + .35 * sstep(L * .22, L * .5, np.abs(P[:, 0])))]
        if hollow: out.append(np.minimum(R * .60 + .10 * vnoise(P, 1.6, seed + 4) + .035 * vnoise(P * V(.2, 1, 1), 7, seed + 6) - np.hypot(P[:, 1] - ax(0)[1] - .05, P[:, 2] - zc), -(P[:, 0] + L / 2 - L * hollow) * .6))
        return np.stack(out, -1)
    x = V(1, 0, 0); g = grain_uv(x, 1.2); cm = [('rings', planar(x, ax(0), R * 2.62)), ('wood', wrap_uv(x, ax(.5), R)), ('wood', g), ('wood', wrap_uv(x, ax(.5), R)), ('wood', wrap_uv(x, ax(.5), R * .7))]
    lods, _ = build_wood(Solid(S, k=.08, voxel=.040 if L > 7 else .030, cut=cut), (15700, 2950), seed, green=.7, aod=1.2, cut_mats=cm, dark=lambda X, L: (V(1, 1, 1), V(1, .97, .93), V(.9, .85, .8), V(.94, .86, .78), V(.70, .58, .50))[L] * lerp(.70, 1, sstep(-.05, .9, X[:, 2]))[:, None]); finish(name, lods, 'bark_' + bark)
@asset('log_a', 16000, 3000)
def _(r): log(r, 113, 9.0, .92, .55, [(.62, 1.1, 1.0), (.30, 2.3, .55)], 'giant')
@asset('log_b', 16000, 3000)
def _(r): log(r, 127, 6.2, .60, 0, [(.45, .9, 1.3), (.72, 2.4, .8), (.25, 1.9, .5)], 'twist', bow=.5, off=-.22)

@asset('root_arch_a', 16000, 3000)
def _(name):
    use_bark('twist'); rng = np.random.default_rng(139); U = rng.uniform; S = []; tb = []
    def mid(t): return V(-4.1 + 8.2 * t, .7 * math.sin(t * 4.2) - .3, 3.7 * math.sin(math.pi * np.clip(t * .94 + .03, 0, 1)) ** .72 * (1 + .12 * math.sin(t * 5)) - .35)
    for i in range(4):
        f = i / 4 * 6.283; r = (.50, .36, .42, .28)[i]; P, R = [], []
        for t in np.linspace(0, 1, 11):
            x, y, z = mid(t); o = .42 * (1 + .9 * (abs(t - .5) * 2) ** 3); g = f + 4.0 * t; P.append(V(x + .3 * o * math.cos(g), y + o * math.cos(g), z + o * math.sin(g) * .8)); R.append(r * (1.12 - .38 * math.sin(math.pi * t)) * U(.92, 1.08))
        P = [P[0] + V(-1.9, U(-1.5, 1.5), -.12), P[0] + V(-.8, U(-.5, .5), .0)] + P[1:-1] + [P[-1] + V(.8, U(-.5, .5), .0), P[-1] + V(2.0, U(-1.7, 1.7), -.12)]
        R = [.08, r * .75] + R[1:-1] + [r * .75, .08]; S.append(Strand(P, R, lobes=4, amp=.17, twist=.5, phase=U(0, 9)))
    for x, y, z in ((-1.2, .2, 3.0), (1.6, .3, 2.7), (.5, -.2, 3.2)):
        S.append(Strand([V(x, y, z), V(x + .3, y + .5, z - .5), V(x + U(-.3, .5), y + .7, z * .45), V(x + U(-.4, .6), y + U(.5, 1.1), -.35)] if x > 1 else [V(x, y, z), V(x + .25, y + .55, z - .3), V(x + .1, y + .6, z - 1.5), V(x + .3, y + .5, -.35)], [.2, .13, .10, .06], phase=U(0, 9)))
    r2 = np.random.default_rng(1139); u2 = r2.uniform
    for i in range(4):      # thinner roots braided over the big ones
        f = i * 1.7 + .6; w = (-6.5, 5.5, -7.5, 8.)[i]; P = [mid(t) + V(.25 * math.cos(f + w * t), math.cos(f + w * t), .82 * math.sin(f + w * t)) * (.70 + .30 * (abs(t - .5) * 2) ** 3) for t in np.linspace(.03 + .05 * i, .97 - .04 * i, 14)]; r = (.13, .11, .09, .12)[i]; S.append(Strand(P, [r * .5] + [r * u2(.85, 1.15) for _ in range(12)] + [r * .5], phase=u2(0, 9)))
    for st in S[:4]:
        for _ in range(3): j = int(u2(.15, .85) * len(st.P)); r = u2(.10, .18); st.knots.append((st.s[j], u2(-3.1, 3.1), r, r * .36, r2.choice((0, 1.8))))
    lods, bvh = build_wood(Solid(S, k=.06, voxel=.040), (12400, 2850), 9, aod=1.4, peel=0)
    for i in range(34):     # hair roots: hanging under the vault, or feeling their way down the sides
        t = u2(.10, .90); m = mid(t); a = u2(-2.6, -.5); d = V(0, math.cos(a), math.sin(a)); h = bvh.ray_cast(Vector(m + d * 1.6), Vector(-d), 1.6)
        if h[0] is None: continue
        p = np.array(h[0]) - d * .03; L = min(u2(.3, 1.3), p[2] - .15) 
        if L < .15: continue
        q = p + V(u2(-.2, .2), u2(-.2, .2), 0) * L; r = u2(.010, .024); w1, w2 = r2.normal(size=(2, 3)) * V(1, 1, 0) * .10 * L; tube(tb, [p, p + d * .07 - UP * .06, lerp(p, q, .35) - UP * L * .35 + d * .08 + w1, lerp(p, q, .7) - UP * L * .7 + w2, q - UP * L - w1], [r * 1.6, r, r * .8, r * .6, .004], 3, .09, .75, i, 0)
    for i in range(14):     # rootlets on the ground at both feet
        sg = -1 if i % 2 else 1; p = V(sg * u2(4.0, 5.2), u2(-.7, .4), .10); d = unit(V(sg * u2(.2, 1), u2(-1, 1), 0)); L = u2(.6, 1.5); r = u2(.03, .055); e = np.cross(d, UP) * u2(-.3, .3); tube(tb, [p, p + d * L * .4 + e - UP * .06, p + d * L * .75 + e * .5 - UP * .08, p + d * L - UP * .22], [r * 1.4, r, r * .7, .01], 6, .2, .8, i, 0)
    mesh_tubes(lods, tb); finish(name, lods, 'bark_twist')

@asset('twigs_a', 2000, 400)
def _(name):
    use_bark('twist'); rng = np.random.default_rng(151); U = rng.uniform; b = []; w = []
    for i in range(9):
        a = U(0, 6.28); L = U(.45, 1.15); r = U(.012, .028) * (1.5 if i == 0 else 1); c = polar(U(0, 6.28), .5 * U(0, 1) ** .5); d = polar(a); sd = np.cross(d, UP); z = r * .8 + .012 * (i % 4)
        P = [c + d * L * (t - .5) + sd * .05 * L * math.sin(t * 7 + i) + UP * (z + .025 * math.sin(t * 5 + i) ** 2) for t in (0, .25, .5, .75, 1.)]; tube(b, P, [r * .9, r, r * .85, r * .65, r * .25], 7 if i < 5 else 6, .11, .95, i, 1 if i < 4 else 0)
        for j in range(3 if i < 5 else 2):
            t = .3 + .22 * j; q = lerp(P[int(t * 4)], P[int(t * 4) + 1], t * 4 % 1); s_ = 1 if j % 2 else -1; d2 = unit(d * .75 + sd * s_ * U(.5, .9) + UP * U(-.02, .22)); l2 = L * U(.22, .42); tube(b, [q, q + d2 * l2 * .5 + UP * .015, q + d2 * l2], [r * .55, r * .4, r * .12], 5, .13, .9, i + j, 1 if i < 1 else 0)
    lods = [{}, {}]; mesh_tubes(lods, b)
    for lod in (0, 1):      # snapped ends: pale wood discs
        wb = lods[lod].setdefault('wood', Buf())
        for P, R, sides, step, tint, sd, far in b:
            if sides >= 6 and lod == 0: st = Strand(P, R, step); n = sides; a = np.arange(n) / n * 6.283; X = np.vstack([st.P[:1] - st.T[:1] * R[0] * .5, st.P[0] + (st.N[0] * np.cos(a)[:, None] + st.B[0] * np.sin(a)[:, None]) * st.R[0] * .98]); F = np.array([(0, 1 + (j + 1) % n, 1 + j) for j in range(n)]); wb.add(X, F, (X[F.ravel()] - X[0]) @ np.stack([st.N[0], st.B[0]], -1) * 3 + sd * .13, np.tile(-st.T[0], (n + 1, 1)), np.ones((n + 1, 3)) * .95)
    finish(name, lods, 'bark_twist')

@asset('leaflitter_a', 2000, 400)
def _(name):
    rng = np.random.default_rng(163); U = rng.uniform; cr = Crown(rng, V(0, 0, -6), V(8, 8, 8)); b0, b1 = Buf(), Buf(); n = 208
    for i in range(n):
        rad = 1.05 * U(0, 1) ** .80; p = polar(U(0, 6.28), rad, .012 + .055 * (1 - rad) * U(0, 1) + .00012 * i); d = unit(polar(U(0, 6.28), 1, U(-.05, .22))); nn = UP + rng.normal(size=3) * .22; L = U(.10, .22); kind = int(rng.choice((5, 6, 7), p=(.45, .33, .22))) if i % 24 else 1; fl = 1 if U() < .7 else -1; nc = p - UP * 4
        cr.leaf(b0, p + UP * (.02 if fl > 0 else .05), d, nn, L, kind, nc, V(4.5, 4.5, 4.5), U(.45, 1.08), U(-.6, .6), 0, fl * U(.12, .5), False)
        if i < 98: cr.grid(b1, (p + UP * .015, d, unit(nn - d * np.dot(nn, d)), L * 1.32, L * 1.2, SINGLE[kind], .2 * fl, .3, nc, V(4.5, 4.5, 4.5), .95, 0, 0, 0, 1, False, 0), 2, 1); b1.W[-1][:] = 0
    tb = []
    for i in range(3): a = U(0, 6.28); c = polar(U(0, 6.28), U(.1, .5), .035); d = polar(a); L = U(.3, .6); tube(tb, [c - d * L * .5, c + UP * .02, c + d * L * .5], [.012, .010, .003], 5, .15, .9, i, 0)
    use_bark('twist'); lods = [{'leaf': b0}, {'leaf': b1}]; mesh_tubes(lods, tb); lods[1].pop('bark', None); finish(name, lods, 'bark_twist')

# =============================================================== cache -> GLB
TEX = dict(bark_giant=(2048, 2048, 1024), bark_twist=(2048, 2048, 1024), bark_pine=(2048, 1024, 512), bark_wood=(1024, 1024, 512), bark_woodsplit=(1024, 1024, 512), bark_rings=(1024, 1024, 512)); LEAF = dict(leaf_broad=2048, leaf_pine=2048)
def webp(name, size, q, tmp):
    im = bpy.data.images.load(os.path.join(T.OUT, name + '.png')); im.colorspace_settings.name = 'Non-Color' if name.endswith(('nrm', 'orm')) else 'sRGB'
    if im.size[0] != size: im.scale(size, size)
    if name.startswith('leaf'):     # libwebp drops the colour of fully transparent texels: keep alpha >= 3/255 so the bleed survives
        px = np.empty(size * size * 4, np.float32); im.pixels.foreach_get(px); px[3::4] = np.maximum(px[3::4], 3 / 255); im.pixels.foreach_set(px)
    im.file_format = 'WEBP'; f = os.path.join(tmp, name + '.webp'); im.filepath_raw = f; im.save(quality=q); bpy.data.images.remove(im); return open(f, 'rb').read()
def pack(cache, out):
    """float positions / uvs, 8-bit normals (KHR_mesh_quantization) and colours, WebP textures"""
    B = bytearray(); js = dict(asset=dict(version='2.0', generator='sylvaile trees.py'), scene=0, scenes=[dict(nodes=[])], nodes=[], meshes=[], materials=[], textures=[], images=[], samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)], accessors=[], bufferViews=[], extensionsUsed=['EXT_texture_webp', 'KHR_mesh_quantization'], extensionsRequired=['EXT_texture_webp', 'KHR_mesh_quantization'])
    def view(b, target=None, stride=None):
        while len(B) % 4: B.append(0)
        v = dict(buffer=0, byteOffset=len(B), byteLength=len(b)); B.extend(b)
        if target: v['target'] = target
        if stride: v['byteStride'] = stride
        js['bufferViews'].append(v); return len(js['bufferViews']) - 1
    def acc(a, ct, ty, target, norm=False, mm=False, stride=None):
        d = dict(bufferView=view(a.tobytes(), target, stride), componentType=ct, count=len(a), type=ty)
        if norm: d['normalized'] = True
        if mm: d['min'], d['max'] = [[float(x) for x in np.atleast_1d(f(a, axis=0))] for f in (np.min, np.max)]
        js['accessors'].append(d); return len(js['accessors']) - 1
    tex = {}
    def texture(name, size, q):
        if name not in tex: b = webp(name, size, q, cache); print(f'  {name} {size}px {len(b) // 1024} KB'); js['images'].append(dict(name=name, mimeType='image/webp', bufferView=view(b))); js['textures'].append(dict(sampler=0, name=name, extensions=dict(EXT_texture_webp=dict(source=len(js['images']) - 1)))); tex[name] = len(js['textures']) - 1
        return dict(index=tex[name])
    mats = {}
    def material(m):
        if m not in mats:
            if m in LEAF: d = dict(name=m, alphaMode='MASK', alphaCutoff=.5, doubleSided=True, pbrMetallicRoughness=dict(baseColorTexture=texture(m, LEAF[m], 88), metallicFactor=0, roughnessFactor=.65))
            else: c, n, o = TEX[m]; r = m.replace('woodsplit', 'wood'); orm = texture(r + '_orm', o, 82); d = dict(name=m, normalTexture=texture(r + '_nrm', n, 86), occlusionTexture=orm, pbrMetallicRoughness=dict(baseColorTexture=texture(m + '_col', c, 88), metallicRoughnessTexture=orm, metallicFactor=1, roughnessFactor=1))
            js['materials'].append(d); mats[m] = len(js['materials']) - 1
        return mats[m]
    def node(d): js['nodes'].append(d); return len(js['nodes']) - 1
    gy = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], -1)
    for name, (_, budget) in ASSETS.items():
        f = os.path.join(cache, name + '.npz')
        if not os.path.exists(f): print('  missing', name); continue
        z = np.load(f); pre = sorted({k.rsplit('|', 1)[0] for k in z.files})
        for lod in range(len(budget)):
            kids = []; tot = 0; nm = name + ('' if lod == 0 else f'_lod{lod}')
            for q in [q for q in pre if q.startswith(f'{lod}|')]:
                _, key, m = q.split('|'); P, F, UV, N, C, W = [z[f'{q}|{x}'] for x in ('P', 'F', 'UV', 'N', 'C', 'W')]; tot += len(F); nv = len(P); n8 = np.zeros((nv, 4), np.int8); n8[:, :3] = np.round(gy(N) * 127); c8 = np.full((nv, 4), 255, np.uint8); c8[:, :3] = np.round(C * 255)
                at = dict(POSITION=acc(gy(P).astype('<f4'), 5126, 'VEC3', 34962, mm=True), NORMAL=acc(n8, 5120, 'VEC3', 34962, True, stride=4), TEXCOORD_0=acc((UV * V(1, -1) + V(0, 1)).astype('<f4'), 5126, 'VEC2', 34962), COLOR_0=acc(c8, 5121, 'VEC4', 34962, True))
                if m in LEAF: at['_WIND'] = acc(W.astype('<f4'), 5126, 'SCALAR', 34962)
                ix = acc(F.ravel().astype('<u2' if nv < 65535 else '<u4'), 5123 if nv < 65535 else 5125, 'SCALAR', 34963); js['meshes'].append(dict(name=f'{nm}_{key}', primitives=[dict(attributes=at, indices=ix, material=material(m), mode=4)])); kids.append(node(dict(name=f'{nm}_{key}', mesh=len(js['meshes']) - 1)))
            assert tot <= budget[lod], (nm, tot, budget[lod]); js['scenes'][0]['nodes'].append(node(dict(name=nm, children=kids)))
    while len(B) % 4: B.append(0)
    js['buffers'] = [dict(byteLength=len(B))]; j = json.dumps(js, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4); tmp = out + '.tmp'
    with open(tmp, 'wb') as f: f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(B)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(B), 0x004E4942) + B)
    os.replace(tmp, out); print('GLB', out, f'{os.path.getsize(out) / 1048576:.2f} MB, geometry + json {(len(B) - sum(js["bufferViews"][i["bufferView"]]["byteLength"] for i in js["images"])) / 1048576:.2f} MB')

def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []; opt = dict(a.split('=', 1) for a in args if '=' in a); only = opt['only'].split(',') if 'only' in opt else list(ASSETS)
    import tempfile; cache = opt.get('cache', os.path.join(tempfile.gettempdir(), 'sylvaile_trees')); os.makedirs(cache, exist_ok=True)
    if 'tex' in args: T.build_all()
    for n in T.missing(): T.build(n)
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    if 'pack' not in args:
        for n in only:
            t0 = time.time(); fn, budget = ASSETS[n]; fn(n); z = BAKED[n]; c = [sum(len(v) for k, v in z.items() if k.startswith(f'{l}|') and k.endswith('|F')) for l in range(len(budget))]; print(f'{n}: {c} max {budget} {time.time() - t0:.1f}s', flush=True)
            assert all(a <= b for a, b in zip(c, budget)); np.savez(os.path.join(cache, n + '.npz'), **z)
    if 'pack' in args or 'only' not in opt:
        out = opt.get('out', os.path.join(ROOT, 'public/models/trees.glb')); pack(cache, out)
        if 'blend' in args or 'only' not in opt and 'pack' not in args: bpy.ops.import_scene.gltf(filepath=out); bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'trees.blend'), compress=True)
if __name__ == '__main__': main()
