"""Voxel sculpting kit used by rocks.py: signed distance volumes in numpy, geological detail passes,
OpenVDB meshing, decimation, region-based UVs, volumetric AO / cavity. Blender space (Z up, front -Y)."""
import bpy, bmesh, math
import numpy as np
import openvdb

F4 = np.float32
SQ = 0.70710678


def smooth01(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def cmax(a, b, r=0.0):
    """intersection whose edge is cut by a chamfer of width r (number or array)"""
    return np.maximum(np.maximum(a, b), (a + b + r) * SQ)


def cmin(a, b, r=0.0):
    """union with a filled 45 degree seam of width r"""
    return np.minimum(np.minimum(a, b), (a + b - r) * SQ)


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def hash01(i, salt=0):
    """integer array -> uniform 0..1"""
    h = (np.asarray(i).astype(np.uint32) * np.uint32(2654435761)) ^ np.uint32((salt * 40503 + 12345) & 0xffffffff)
    h ^= h >> np.uint32(15)
    h = h * np.uint32(2246822519)
    h ^= h >> np.uint32(13)
    h = h * np.uint32(3266489917)
    h ^= h >> np.uint32(16)
    return (h & np.uint32(0xffffff)).astype(F4) / 16777216.0


def ihash(ix, iy, iz, salt=0):
    return (ix.astype(np.int64) * 73856093 ^ iy.astype(np.int64) * 19349663 ^ iz.astype(np.int64) * 83492791
            ^ (salt * 7919)) & 0x7fffffff


def _bsw(c):
    """cubic B-spline weights for coordinates c: base index, 4 weights"""
    i = np.floor(c).astype(int)
    f = c - i
    return i - 1, np.stack([(1 - f) ** 3 / 6, (3 * f ** 3 - 6 * f ** 2 + 4) / 6,
                            (-3 * f ** 3 + 3 * f ** 2 + 3 * f + 1) / 6, f ** 3 / 6], -1)


def pnoise(P, freq, seed=0):
    """smooth value noise at points (N,3), about unit std, hashed so it is stable in world space"""
    f = np.broadcast_to(np.asarray(freq, float), 3)
    c = P * f[None] + np.array([seed * 13.37 % 97, seed * 7.77 % 89, seed * 3.31 % 83])
    i = np.floor(c).astype(np.int64)
    t = (c - i).astype(F4)
    t = t * t * t * (t * (t * 6 - 15) + 10)
    out = np.zeros(len(P), F4)
    for k in range(8):
        a, b, e = k & 1, k >> 1 & 1, k >> 2 & 1
        w = (t[:, 0] if a else 1 - t[:, 0]) * (t[:, 1] if b else 1 - t[:, 1]) * (t[:, 2] if e else 1 - t[:, 2])
        out += w * (hash01(ihash(i[:, 0] + a, i[:, 1] + b, i[:, 2] + e, seed)) * 2 - 1)
    return out * 2.6


class Vol:
    def __init__(s, lo, hi, h):
        s.h = h
        s.lo = np.array(lo, float)
        s.n = np.ceil((np.array(hi, float) - s.lo) / h).astype(int) + 1
        s.ax = [(s.lo[i] + np.arange(s.n[i]) * h).astype(F4) for i in range(3)]
        s.x, s.y, s.z = s.ax[0][:, None, None], s.ax[1][None, :, None], s.ax[2][None, None, :]
        s.d = np.full(s.n, 9.0, F4)
        s.tint = np.zeros(s.n, F4)

    def noise(s, freq, seed=0, ax=None, sl=None):
        """separable cubic B-spline value noise on the grid, unit std"""
        freq = np.broadcast_to(np.asarray(freq, float), 3)
        ax = ax or s.ax
        Ws, los = [], []
        for k in range(3):
            c = ax[k].astype(float) * freq[k] + (seed * (3.17 + k) % 17)
            if sl:
                c = c[sl[k]]
            i, w = _bsw(c)
            lo = i.min()
            W = np.zeros((len(c), i.max() - lo + 4), F4)
            r = np.arange(len(c))
            for m in range(4):
                W[r, i - lo + m] += w[:, m]
            Ws.append(W)
            los.append(lo)
        g = np.meshgrid(*[np.arange(W.shape[1]) + l for W, l in zip(Ws, los)], indexing="ij")
        L = hash01(ihash(g[0], g[1], g[2], seed), 5) * 2 - 1
        out = np.tensordot(Ws[0], L, (1, 0))
        out = np.tensordot(out, Ws[1], (1, 1))      # x z y
        out = np.tensordot(out, Ws[2], (1, 1))      # x y z
        return out.astype(F4) / 0.19

    def sub(s, c, r):
        """index slices of the box centre c +- r"""
        out = []
        for k in range(3):
            a = int(np.clip(math.floor((c[k] - r[k] - s.lo[k]) / s.h), 0, s.n[k] - 1))
            b = int(np.clip(math.ceil((c[k] + r[k] - s.lo[k]) / s.h) + 1, a + 1, s.n[k]))
            out.append(slice(a, b))
        return tuple(out)

    def poly(s, planes, cham=0.05, rough=0.0, seed=0, center=None, radius=None, rfreq=1.6):
        """convex chunk = chamfered intersection of planes (n, d). Returns (slices, sdf)"""
        sl = s.sub(center, radius) if center is not None else (slice(None),) * 3
        x, y, z = s.x[sl[0]], s.y[:, sl[1]], s.z[:, :, sl[2]]
        r = cham * np.clip(0.75 + 0.55 * s.noise(rfreq, seed + 91, sl=sl), 0.12, 2.6)
        w1 = rough * s.noise(0.9, seed + 7, sl=sl) if rough else 0.0
        w2 = rough * s.noise(1.1, seed + 8, sl=sl) if rough else 0.0
        f = None
        for i, (n, d) in enumerate(planes):
            p = n[0] * x + n[1] * y + n[2] * z - d + (w1 if i % 2 else w2)
            f = p if f is None else cmax(f, p, r)
        return sl, np.asarray(f, F4)

    def add(s, sl_f, seam=0.0):
        sl, f = sl_f
        s.d[sl] = cmin(s.d[sl], f, seam) if seam else np.minimum(s.d[sl], f)

    # ------------------------------------------------------------ detail passes on a narrow band
    def band(s, lo=-0.3, hi=0.09):
        idx = np.nonzero((s.d > lo) & (s.d < hi))
        P = np.stack([s.ax[k][idx[k]] for k in range(3)], -1)
        return idx, P

    def blur(s, a, r):
        k = max(1, int(round(r / s.h)))
        for ax in range(3):
            for _ in range(1):
                p = np.pad(a, [(k + 1, k) if i == ax else (0, 0) for i in range(3)], mode="edge")
                c = np.cumsum(p, axis=ax, dtype=np.float64 if a.shape[ax] > 200 else F4)
                n = a.shape[ax]
                a = ((np.take(c, np.arange(2 * k + 1, 2 * k + 1 + n), ax) - np.take(c, np.arange(0, n), ax))
                     / (2 * k + 1)).astype(F4)
        return a

    def occ(s):
        return np.clip(0.5 - s.d / s.h, 0, 1).astype(F4)

    def sample(s, a, P):
        c = (P - s.lo) / s.h
        c = np.clip(c, 0, np.array(s.n) - 1.001)
        i = c.astype(int)
        t = c - i
        out = 0
        for k in range(8):
            o = (k & 1, k >> 1 & 1, k >> 2 & 1)
            w = 1.0
            for m in range(3):
                w = w * (t[:, m] if o[m] else 1 - t[:, m])
            out = out + w * a[i[:, 0] + o[0], i[:, 1] + o[1], i[:, 2] + o[2]]
        return out


def worley(P, freq, seed=0, jitter=0.85):
    """nearest / second nearest cell. Returns border distance (in cell units), id1, id2, vector from centre (world)"""
    freq = np.broadcast_to(np.asarray(freq, F4), 3)
    out = []
    for A in range(0, len(P), 400000):
        p = P[A:A + 400000].astype(F4) * freq
        b = np.floor(p).astype(np.int32)
        f = p - b
        n = len(p)
        d1 = np.full(n, 9e9, F4)
        d2 = np.full(n, 9e9, F4)
        i1 = np.zeros(n, np.int64)
        i2 = np.zeros(n, np.int64)
        v1 = np.zeros((n, 3), F4)
        v2 = np.zeros((n, 3), F4)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for oz in (-1, 0, 1):
                    h = ihash(b[:, 0] + ox, b[:, 1] + oy, b[:, 2] + oz, seed)
                    v = np.stack([f[:, 0] - ox - 0.5 - jitter * (hash01(h, 1) - 0.5),
                                  f[:, 1] - oy - 0.5 - jitter * (hash01(h, 2) - 0.5),
                                  f[:, 2] - oz - 0.5 - jitter * (hash01(h, 3) - 0.5)], -1)
                    d = (v * v).sum(-1)
                    m = d < d1
                    m2 = ~m & (d < d2)
                    d2[m], i2[m], v2[m] = d1[m], i1[m], v1[m]
                    d2[m2], i2[m2], v2[m2] = d[m2], h[m2], v[m2]
                    d1[m], i1[m], v1[m] = d[m], h[m], v[m]
        sep = np.sqrt(((v1 - v2) ** 2).sum(-1)) + 1e-6
        out.append(((d2 - d1) / (2 * sep), i1, i2, v1 / freq))
    return [np.concatenate([o[k] for o in out]) for k in range(4)]


def warpP(P, amp, freq, seed):
    return P + amp * np.stack([pnoise(P, freq, seed + k) for k in range(3)], -1)


def fracture(P, size, off, tilt, crack, width, seed, warp=0.045, keep=0.55, aniso=(1, 1, 1)):
    """blocky breaks: each cell is recessed and slightly re-oriented; some borders open as cracks.
    returns displacement (positive = carve), id"""
    Q = warpP(P, warp * size, 1.3 / size, seed)
    bd, i1, i2, v = worley(Q, np.array(aniso) / size, seed)
    disp = off * np.maximum(0, hash01(i1, 11) * 1.5 - 0.5)
    g = np.stack([hash01(i1, 12) - 0.5, hash01(i1, 13) - 0.5, hash01(i1, 14) - 0.5], -1) * 2 * tilt
    disp = disp + (g * v).sum(-1)
    pair = hash01((i1 ^ i2), 15)
    if crack > 0:
        w = width * (0.6 + 0.9 * pair)
        prof = np.clip(1 - bd * size / w, 0, 1)
        disp = disp + crack * prof ** 0.8 * (pair < keep)
    return disp, i1


def strata(P, thick, off, crack, width, seed, tilt=(0.06, 0.03), warp=0.05, nmax=60, keep=0.5):
    """bedding: layers of uneven thickness, each recessed differently, some joints open. returns disp, id, frac"""
    rng = np.random.default_rng(seed + 500)
    s = P[:, 2] + tilt[0] * P[:, 0] + tilt[1] * P[:, 1] + warp * pnoise(P, 0.55, seed + 40) + warp * 0.25 * pnoise(P, 2.1, seed + 41)
    t = thick * rng.uniform(0.35, 1.75, nmax)
    b = np.cumsum(t) - 2.0
    k = np.clip(np.searchsorted(b, s), 1, nmax - 1)
    lo, hi = b[k - 1], b[k]
    e = np.minimum(s - lo, hi - s)
    o = off * np.maximum(0, rng.uniform(-0.4, 1, nmax))[k]
    lat = smooth01(-0.9, 0.7, pnoise(P * 1.0, (0.7, 0.7, 0.2), seed + 43) + (hash01(k, 21) - 0.5))   # layers fade in and out sideways
    near_hi = (hi - s) < (s - lo)
    j = np.where(near_hi, k, k - 1)
    jm = smooth01(0.0, 0.8, pnoise(P + hash01(j, 22)[:, None] * 9, (0.8, 0.8, 0.01), seed + 44) + (keep - 0.5) * 2)
    disp = o * lat + crack * np.clip(1 - e / width, 0, 1) ** 0.8 * jm
    disp = disp + off * 0.16 * (1 - np.clip(e / (0.35 * thick), 0, 1)) ** 2                            # rounded arrises
    return disp, k, s


# ---------------------------------------------------------------------------------- meshing
def to_mesh(vol):
    d = vol.d.copy()
    for ax in range(3):                            # force closed borders
        for e in (0, -1):
            ix = [slice(None)] * 3
            ix[ax] = e
            d[tuple(ix)] = np.maximum(d[tuple(ix)], vol.h)
    B = 3 * vol.h
    g = openvdb.FloatGrid(B)
    g.copyFromArray(np.clip(d, -B, B).astype(F4), tolerance=0)
    p, t, q = g.convertToPolygons(isovalue=0, adaptivity=0)
    if q.ndim != 2 or q.shape[1] != 4:
        t, q = q, t
    p = p.astype(float) * vol.h + vol.lo
    q = q.astype(np.int64)
    T = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    a, b, c = p[T[:, 0]], p[T[:, 1]], p[T[:, 2]]
    sv = (a * np.cross(b, c)).sum(-1) / 6
    if sv.sum() < 0:
        T = T[:, ::-1]
        sv = -sv
    # drop crumbs and inner bubbles
    lab = np.arange(len(p))
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]]])
    for _ in range(400):
        m = np.minimum(lab[E[:, 0]], lab[E[:, 1]])
        new = lab.copy()
        np.minimum.at(new, E[:, 0], m)
        np.minimum.at(new, E[:, 1], m)
        new = new[new]
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    tl = lab[T[:, 0]]
    vv = np.bincount(tl, sv, minlength=len(p))
    low = np.full(len(p), 9e9)
    np.minimum.at(low, lab, p[:, 2])
    big = tl == vv.argmax()
    ok = big | ((vv[tl] > max(vv.max() * 0.002, 1e-6)) & (low[tl] < p[:, 2].min() + 0.12))      # nothing may float
    T = T[ok]
    used = np.unique(T)
    re = np.full(len(p), -1)
    re[used] = np.arange(len(used))
    return p[used], re[T]


def mesh_from(P, T, name="m"):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", np.asarray(P, F4).ravel())
    me.loops.add(len(T) * 3)
    me.loops.foreach_set("vertex_index", np.asarray(T, np.int32).ravel())
    me.polygons.add(len(T))
    me.polygons.foreach_set("loop_start", np.arange(0, len(T) * 3, 3, dtype=np.int32))
    me.update(calc_edges=True)
    return me


def arrays(me):
    me.calc_loop_triangles()
    P = np.zeros(len(me.vertices) * 3, F4)
    me.vertices.foreach_get("co", P)
    T = np.zeros(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", T)
    return P.reshape(-1, 3), T.reshape(-1, 3)


def fnormals(P, T):
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-12)[:, None], a / 2


def decimate(P, T, target, eps=0.002, weight=None):
    """quadric collapse down to target triangles, then weld / drop slivers"""
    me = mesh_from(P, T)
    ob = bpy.data.objects.new("dec", me)
    bpy.context.scene.collection.objects.link(ob)
    k = target
    for attempt in range(3):
        ob.modifiers.clear()
        m = ob.modifiers.new("d", "DECIMATE")
        m.ratio = min(1.0, k / len(T))
        m.use_collapse_triangulate = True
        if weight is not None:
            vg = ob.vertex_groups.get("w") or ob.vertex_groups.new(name="w")
            if attempt == 0:
                for lv in np.unique(np.round(weight, 1)):
                    vg.add(np.nonzero(np.round(weight, 1) == lv)[0].tolist(), float(lv), "REPLACE")
            m.vertex_group = "w"
            m.vertex_group_factor = 1.0
        dg = bpy.context.evaluated_depsgraph_get()
        out = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        bm = bmesh.new()
        bm.from_mesh(out)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=eps)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        loose = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
        bm.to_mesh(out)
        bm.free()
        out.validate()
        p, t = arrays(out)
        bpy.data.meshes.remove(out)
        if len(t) <= target:
            break
        k = int(k * target / len(t) * 0.995)
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    fn, a = fnormals(p, t)
    good = a > 1e-9
    return p, t[good]


def smooth_normals(P, T, sharp=40, weight=70):
    """corner normals: area weighted, split on creases"""
    me = mesh_from(P, T)
    me.polygons.foreach_set("use_smooth", np.ones(len(T), bool))
    me.set_sharp_from_angle(angle=math.radians(sharp))
    ob = bpy.data.objects.new("n", me)
    bpy.context.scene.collection.objects.link(ob)
    m = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.mode = "FACE_AREA"
    m.weight = weight
    m.keep_sharp = True
    dg = bpy.context.evaluated_depsgraph_get()
    out = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    N = np.zeros(len(out.loops) * 3, F4)
    out.corner_normals.foreach_get("vector", N)
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    bpy.data.meshes.remove(out)
    N = N.reshape(-1, 3, 3)
    fn, _ = fnormals(P, T)
    bad = ~np.isfinite(N).all((1, 2)) | (np.linalg.norm(N, axis=2).min(1) < 0.5) | ((N * fn[:, None]).sum(2).min(1) < 0)
    N[bad] = fn[bad][:, None]
    return N


# ---------------------------------------------------------------------------------- UV
def _dirs():
    d = [(sx, 0, 0) for sx in (-1, 1)] + [(0, s, 0) for s in (-1, 1)] + [(0, 0, s) for s in (-1, 1)]
    d += [(a, b, 0) for a in (-1, 1) for b in (-1, 1)]
    d += [(a, b, c * 0.95) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
    d = np.array(d, float)
    return d / np.linalg.norm(d, axis=1)[:, None]


UVD = _dirs()


def region_uv(P, T, tile, lam=0.9, seed=0):
    """planar projection per region: 18 directions, borders pushed onto creases, no stretch above 1.3"""
    fn, area = fnormals(P, T)
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    f = np.tile(np.arange(len(T)), 3)
    key = e[:, 0].astype(np.int64) * len(P) + e[:, 1]
    o = np.argsort(key, kind="stable")
    k, f = key[o], f[o]
    m = k[1:] == k[:-1]
    A, B = f[:-1][m], f[1:][m]
    elen = np.linalg.norm(P[e[o][:-1][m][:, 0]] - P[e[o][:-1][m][:, 1]], axis=1)
    cosd = np.clip((fn[A] * fn[B]).sum(1), 0, 1)
    w = elen * (0.12 + cosd ** 6)
    scale = np.sqrt(np.maximum(area, 1e-10))
    un = np.clip(fn @ UVD.T, 0, 1) ** 3 * (area / scale)[:, None] * 1.6
    un[fn @ UVD.T < 0.55] -= (1.5 * scale)[:, None].repeat(len(UVD), 1)[fn @ UVD.T < 0.55]
    lab = un.argmax(1)
    for it in range(24):
        s = un.copy()
        np.add.at(s, (A, lab[B]), w * lam)
        np.add.at(s, (B, lab[A]), w * lam)
        new = s.argmax(1)
        flip = (hash01(np.arange(len(T)), it) < 0.7)
        new = np.where(flip, new, lab)
        if (new == lab).all():
            break
        lab = new
    N = UVD[lab]
    flat = np.abs(N[:, 2]) > 0.9
    U = np.stack([-N[:, 1], N[:, 0], np.zeros(len(T))], 1)
    U[flat] = np.stack([np.ones(flat.sum()), np.zeros(flat.sum()), np.zeros(flat.sum())], 1)
    U /= np.linalg.norm(U, axis=1)[:, None]
    V = np.cross(N, U)
    C = P[T]
    u = (C * U[:, None]).sum(2) / tile
    v = (C * V[:, None]).sum(2) / tile
    u += (hash01(lab, seed + 31) * 0.999)[:, None]
    side = np.abs(N[:, 2]) < 0.3                      # keep bedding lines level across vertical regions
    v += np.where(side, hash01(np.zeros(1, int), seed + 33)[0], hash01(lab, seed + 32))[:, None]
    return np.stack([u, v], 2).astype(F4)


def vnormals(P, T):
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    out = np.zeros_like(P, dtype=float)
    for k in range(3):
        np.add.at(out, T[:, k], n)
    return out / np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]
