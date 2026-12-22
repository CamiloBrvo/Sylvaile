"""Shared toolbox of fox.py and rabbit.py: implicit body (numpy SDF) -> surface nets -> region decimation -> mirrored UVs -> painted
albedo (3D colour function + fur strokes by line integral convolution along the hair flow) -> skin weights from the limb chains -> IK clips -> GLB.

Working space = glTF space: +X left, +Y up, +Z forward, feet at y = 0. Blender = (x, -z, y).
"""
import bpy, bmesh, os, math, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'public', 'models')
F = np.float32
FPS = 30
T0 = time.time()
rgb = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], F)
V = lambda *a: np.array(a, float)
unit = lambda v: v / max(np.linalg.norm(v), 1e-9)
units = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
MIR = np.array([-1, 1, 1], F)


def log(*a): print('[%5.1fs]' % (time.time() - T0), *a, flush=True)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, m): return a + (b - a) * m[..., None]


def catmull(P, n):
    P = np.asarray(P, float); Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1:i + 3]
        k = lambda a, b: max(np.linalg.norm((b - a)[:3]) ** .5, 1e-4)
        t1 = k(p0, p1); t2 = t1 + k(p1, p2); t3 = t2 + k(p2, p3)
        t = np.linspace(t1, t2, 24, endpoint=False)[:, None]
        A1 = (t1 - t) / t1 * p0 + t / t1 * p1; A2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        A3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        B1 = (t2 - t) / t2 * A1 + t / t2 * A2; B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3
        out.append((t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2)
    out = np.vstack(out + [P[-1:]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out[:, :3], axis=0), axis=1))]
    s = np.linspace(0, d[-1], n)
    return np.stack([np.interp(s, d, out[:, j]) for j in range(P.shape[1])], 1)


# ------------------------------------------------------------------ noise
_tab = np.random.default_rng(11).uniform(-1, 1, 64 ** 3).astype(F)


def noise3(P, f, seed=0):
    x = P * f + F(17.3 + seed * 5.7); i = np.floor(x).astype(np.int32); t = x - i; t = t * t * (3 - 2 * t)
    i0 = i & 63; i1 = (i + 1) & 63
    X0, X1 = i0[:, 0] * 4096, i1[:, 0] * 4096; Y0, Y1 = i0[:, 1] * 64, i1[:, 1] * 64; Z0, Z1 = i0[:, 2], i1[:, 2]
    g = _tab; tx, ty, tz = t[:, 0], t[:, 1], t[:, 2]
    l = lambda a, b, w: a + (b - a) * w
    return l(l(l(g[X0 + Y0 + Z0], g[X1 + Y0 + Z0], tx), l(g[X0 + Y1 + Z0], g[X1 + Y1 + Z0], tx), ty),
             l(l(g[X0 + Y0 + Z1], g[X1 + Y0 + Z1], tx), l(g[X0 + Y1 + Z1], g[X1 + Y1 + Z1], tx), ty), tz)


def fbm3(P, f, seed=0, o=3): return sum(noise3(P, f * 2 ** i, seed + i) * .5 ** i for i in range(o)) / 1.6


def lic(P, D, f, length, steps, seed):
    """hair strokes: high frequency noise averaged along the hair direction D"""
    a = np.zeros(len(P), F); w = 0
    for s in np.linspace(-1, 1, steps):
        k = 1 - .6 * abs(s); a += k * noise3(P + D * F(s * length), f, seed); w += k
    a /= w; return np.clip(a / (a.std() * 2 + 1e-6), -1.6, 1.6)


# ------------------------------------------------------------------ implicit primitives
def smin(a, b, k):
    if k <= 0: return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * .25


def smax(a, b, k): return -smin(-a, -b, k)


def ell(a, b, c, rx, ry, rz):
    k0 = np.sqrt((a / rx) ** 2 + (b / ry) ** 2 + (c / rz) ** 2); k1 = np.sqrt((a / rx ** 2) ** 2 + (b / ry ** 2) ** 2 + (c / rz ** 2) ** 2)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)


class Loft:
    """tube with elliptic sections. keys: rows (x, y, z, r_side, r_other)"""

    def __init__(s, keys, k=.04, chain=None, side=(1, 0, 0), n=20, flow=1, drop=0., name=''):
        s.S = catmull(keys, n).astype(F); s.S[:, 3:] = np.maximum(s.S[:, 3:], .003); s.k, s.chain, s.flow, s.drop, s.name = k, chain, flow, drop, name
        s.side = np.array(side, float); r = s.S[:, 3:].max(1)[:, None]
        s.lo = (s.S[:, :3] - r).min(0); s.hi = (s.S[:, :3] + r).max(0)
        s.paired = abs(s.S[:, 0]).max() > .02

    def d(s, P):
        q = np.maximum(np.maximum(s.lo - P, P - s.hi), 0); bd = np.sqrt((q * q).sum(1)); m = bd < .1
        out = bd + .02; Q = P[m]
        if not len(Q): return out
        best = np.full(len(Q), 9, F)
        for A, B in zip(s.S[:-1], s.S[1:]):
            ab = B[:3] - A[:3]; L2 = max(float(ab @ ab), 1e-10); t = np.clip((Q - A[:3]) @ ab / L2, 0, 1)
            T = ab / L2 ** .5; sd = s.side - T * (s.side @ T); sd = unit(sd).astype(F); nn = np.cross(T, sd).astype(F)
            q = Q - A[:3] - t[:, None] * ab; rx = A[3] + (B[3] - A[3]) * t; ry = A[4] + (B[4] - A[4]) * t
            best = np.minimum(best, ell(q @ sd, q @ nn, q @ T, rx, ry, np.minimum(rx, ry)))
        out[m] = best; return out

    def dirs(s, P):
        c = s.S[:, :3]; i = np.argmin(((P[:, None] - c[None]) ** 2).sum(2), 1); T = units(np.gradient(c, axis=0))[i] * s.flow
        T = T + np.array([0, -s.drop, 0]); return T


class Ball:
    def __init__(s, c, r, rot=(0, 0, 0), k=.03, chain=None, flow=(0, 0, -1), name=''):
        s.c = np.array(c, F); s.r = r; s.R = euler(*rot).astype(F); s.k, s.chain, s.fl, s.name = k, chain, np.array(flow, float), name; s.paired = abs(c[0]) > .001

    def d(s, P):
        q = (P - s.c) @ s.R; return ell(q[:, 0], q[:, 1], q[:, 2], *s.r)

    def dirs(s, P): return np.repeat(unit(s.fl)[None], len(P), 0)


class Ear:
    """cupped leaf: base B, axis up, facing; H height, W half width"""

    def __init__(s, B, up, face, H, W, cup=.6, th=.010, prof=(1.6, .8), k=.025, sink=.05, chain=None, lean=0., name='ear'):
        s.B = np.array(B, float); s.u = unit(np.array(up, float)); f = np.array(face, float); s.f = unit(f - s.u * (f @ s.u)); s.b = np.cross(s.u, s.f)
        s.H, s.W, s.cup, s.th, s.prof, s.k, s.sink, s.chain, s.lean, s.name = H, W, cup, th, prof, k, sink, chain, lean, name; s.paired = True

    def loc(s, P):
        q = P - s.B; return (q @ s.u).astype(F), (q @ s.b).astype(F), (q @ s.f).astype(F)

    def width(s, u):
        t = np.clip(u / s.H, 0, 1); return s.W * (1 - t ** s.prof[0]) ** s.prof[1] * (.74 + .26 * ss(-.05, .32, t)) if s.prof[0] < 3 else s.W * np.maximum(1 - t ** s.prof[0], 0) ** s.prof[1] * (.62 + .38 * ss(0, .5, t))

    def sheet(s, u, v):
        t = np.clip(u / s.H, 0, 1); return s.cup * (1.25 - .75 * t) * (v * v / s.W - s.W * .35) - s.lean * t * t * s.H

    def d(s, P):
        u, v, w = s.loc(P); W = s.width(u); g = w - s.sheet(u, v); th = s.th * (1 - .55 * np.clip(np.abs(v) / np.maximum(W, 1e-4), 0, 1)) * (1.3 - .6 * np.clip(u / s.H, 0, 1))
        sl = np.sqrt(1 + (2 * s.cup * v / s.W) ** 2)
        return smax(smax(np.abs(g) / sl - th, (np.abs(v) - W) * .8, .008), np.maximum(u - s.H, -u - s.sink), .006)

    def dirs(s, P): return np.repeat(s.u[None], len(P), 0)


class Eye:
    def __init__(s, c, r, fwd, slant, a, b, bu=None):
        """a, b: half width / lower height of the opening in eye radii, bu: upper height (lid)"""
        s.c = np.array(c, float); s.r = r; s.f = unit(np.array(fwd, float)); up = V(0, 1, 0); up = unit(up - s.f * (up @ s.f)); sd = np.cross(up, s.f)   # sd points outward (left)
        c_, s_ = math.cos(slant), math.sin(slant); s.s = sd * c_ + up * s_; s.u = np.cross(s.f, s.s); s.a, s.b = a * r, b * r
        bu = (bu or b) * r; s.R = (s.a ** 2 + s.b ** 2) / (2 * s.b); s.o = s.R - s.b; s.R2 = (s.a ** 2 + bu ** 2) / (2 * bu); s.o2 = s.R2 - bu

    def loc(s, P): q = P - s.c; return (q @ s.s).astype(F), (q @ s.u).astype(F), (q @ s.f).astype(F)

    def lens(s, P):
        a, b, c = s.loc(P); return np.maximum(np.hypot(a, b - s.o) - s.R, np.hypot(a, b + s.o2) - s.R2), c


def euler(x, y, z):
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return V([cy, 0, sy], [0, 1, 0], [-sy, 0, cy]) @ V([1, 0, 0], [0, cx, -sx], [0, sx, cx]) @ V([cz, -sz, 0], [sz, cz, 0], [0, 0, 1])


class Body:
    def __init__(s, prims, eye=None, lid=1.14, detail=None, cuts=None):
        s.prims, s.eye, s.lid, s.detail, s.cuts = prims, eye, lid, detail, cuts

    def __call__(s, P):
        P = np.array(P, F); P[:, 0] = np.abs(P[:, 0]); d = np.full(len(P), 9, F)
        for p in s.prims: d = smin(d, p.d(P), p.k)
        if s.detail: d = d + s.detail(P)
        if s.eye:
            e = s.eye; m = ((P - e.c.astype(F)) ** 2).sum(1) < (e.r * 4) ** 2; Q = P[m]; r = np.linalg.norm(Q - e.c, axis=1).astype(F)
            x = smin(d[m], r - e.r * s.lid, e.r * .8); l, c = e.lens(Q)
            d[m] = smax(x, -np.maximum(l, e.r * .3 - c), e.r * .12)
        if s.cuts: d = s.cuts(P, d)
        return d

    def grad(s, P, e=.0015):
        P = np.asarray(P, F); g = np.stack([s(P + np.eye(3, dtype=F)[i] * e) - s(P - np.eye(3, dtype=F)[i] * e) for i in range(3)], 1) / (2 * e); return g

    def project(s, P, it=3):
        for _ in range(it):
            g = s.grad(P); P = P - np.clip(s(P), -.01, .01)[:, None] * g / np.maximum((g * g).sum(1), .2)[:, None]
        return P

    ascale = 1.

    def ao(s, P, N):
        o = np.zeros(len(P), F)
        for i, h in enumerate((.02, .05, .09, .14)): h *= s.ascale; o += np.clip(h - s(P + N * h), 0, h) / h * (.36, .3, .24, .18)[i]
        g = np.clip(P[:, 1] / (.35 * s.ascale), 0, 1) * .12 + .88
        return np.clip(1 - .62 * o, .3, 1) * np.where(N[:, 1] < 0, 1 + N[:, 1] * .14, 1) * g


# ------------------------------------------------------------------ meshing
def axis(lo, hi, bands, h):
    """rectilinear axis, step h, finer inside bands (a, b, step)"""
    x = [lo]
    while x[-1] < hi:
        st = h
        for a, b, q in bands:
            if a <= x[-1] < b: st = min(st, q)
        x.append(x[-1] + st)
    return np.array(x, F)


def surface_nets(f, X, Y, Z):
    nx, ny, nz = len(X), len(Y), len(Z)
    # coarse pass, then only the narrow band
    q = 4; ci = [np.unique(np.r_[np.arange(0, n, q), n - 1]) for n in (nx, ny, nz)]
    C = np.stack(np.meshgrid(X[ci[0]], Y[ci[1]], Z[ci[2]], indexing='ij'), -1).reshape(-1, 3)
    c = f(C).reshape([len(a) for a in ci]); D = c
    for ax, (n, a) in enumerate(zip((nx, ny, nz), ci)):
        i = np.clip(np.searchsorted(a, np.arange(n), 'right') - 1, 0, len(a) - 2); t = ((np.arange(n) - a[i]) / (a[i + 1] - a[i])).astype(F)
        sh = [1, 1, 1]; sh[ax] = n; D = np.take(D, i, ax) * (1 - t.reshape(sh)) + np.take(D, i + 1, ax) * t.reshape(sh)
    m = np.abs(D) < .03; I = np.argwhere(m); D[m] = f(np.stack([X[I[:, 0]], Y[I[:, 1]], Z[I[:, 2]]], 1))
    s = D < 0; cnt = sum(s[a:nx - 1 + a, b:ny - 1 + b, c_:nz - 1 + c_].astype(np.int8) for a in (0, 1) for b in (0, 1) for c_ in (0, 1))
    act = (cnt > 0) & (cnt < 8); idx = np.full(act.shape, -1, np.int32); cells = np.argwhere(act); idx[act] = np.arange(len(cells))
    acc = np.zeros((len(cells), 3)); w = np.zeros(len(cells)); ax = (X, Y, Z)
    for a in range(3):
        for u in (0, 1):
            for v in (0, 1):
                o0 = [0, 0, 0]; b, c_ = [i for i in range(3) if i != a]; o0[b] = u; o0[c_] = v; o1 = list(o0); o1[a] = 1
                i0 = cells + o0; i1 = cells + o1; d0 = D[tuple(i0.T)]; d1 = D[tuple(i1.T)]; m = (d0 < 0) != (d1 < 0); t = d0[m] / (d0[m] - d1[m])
                p0 = np.stack([ax[j][i0[m, j]] for j in range(3)], 1); p1 = np.stack([ax[j][i1[m, j]] for j in range(3)], 1)
                acc[m] += p0 + (p1 - p0) * t[:, None]; w[m] += 1
    P = acc / w[:, None]; quads = []
    for a in range(3):
        b, c_ = [(1, 2), (2, 0), (0, 1)][a]; sl0 = [slice(None)] * 3; sl1 = [slice(None)] * 3; sl0[a] = slice(0, -1); sl1[a] = slice(1, None)
        ch = s[tuple(sl0)] != s[tuple(sl1)]; e = np.argwhere(ch); n = np.array(D.shape)
        e = e[(e[:, b] > 0) & (e[:, c_] > 0) & (e[:, b] < n[b] - 1) & (e[:, c_] < n[c_] - 1)]; ins = s[tuple(e.T)]
        g = lambda db, dc: idx[tuple((e - np.eye(3, dtype=int)[b] * db - np.eye(3, dtype=int)[c_] * dc).T)]
        Q = np.stack([g(1, 1), g(0, 1), g(0, 0), g(1, 0)], 1); Q[~ins] = Q[~ins][:, ::-1]; quads.append(Q)
    return P, np.vstack(quads)


def to_b(P): P = np.asarray(P); return np.stack([P[..., 0], -P[..., 2], P[..., 1]], -1)
def from_b(P): P = np.asarray(P); return np.stack([P[..., 0], P[..., 2], -P[..., 1]], -1)


def new_mesh(name, P, faces):
    me = bpy.data.meshes.new(name); me.from_pydata(to_b(P).tolist(), [], [list(map(int, f)) for f in faces]); me.update()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); return ob


def activate(ob):
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob


def skin_mesh(body, axes, regions):
    """half body -> list of (P, tris, uv). regions: [(mask fn(P), triangle target)] last one = rest"""
    P, Q = surface_nets(body, *axes); P = body.project(P, 1); log('surface nets', len(P))
    ob = new_mesh('half', P, Q); bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(-1, 0, 0), dist=1e-5, clear_outer=True)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    # keep the main shell only
    seen = set(); best = []
    for v in bm.verts:
        if v in seen: continue
        st = [v]; seen.add(v); comp = []
        while st:
            a = st.pop(); comp.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b not in seen: seen.add(b); st.append(b)
        if len(comp) > len(best): best = comp
    keep = set(best); bmesh.ops.delete(bm, geom=[v for v in bm.verts if v not in keep], context='VERTS')
    bm.to_mesh(ob.data); bm.free(); activate(ob)
    for fn, target in regions:
        me = ob.data; c = np.empty(len(me.polygons) * 3); me.polygons.foreach_get('center', c); sel = fn(from_b(c.reshape(-1, 3)))
        if not sel.any(): continue
        me.vertices.foreach_set('select', np.zeros(len(me.vertices), bool)); me.edges.foreach_set('select', np.zeros(len(me.edges), bool)); me.polygons.foreach_set('select', sel)
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_mode(type='FACE'); bpy.ops.mesh.decimate(ratio=min(1, target / sel.sum())); bpy.ops.object.mode_set(mode='OBJECT')
    me = ob.data; P = from_b(np.array([v.co[:] for v in me.vertices])); mid = np.abs(P[:, 0]) < 1e-4
    P = body.project(P, 3); P[mid, 0] = 0; P[~mid, 0] = np.maximum(P[~mid, 0], 1e-4)
    for v, p in zip(me.vertices, to_b(P)): v.co = p
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.uv.smart_project(angle_limit=math.radians(70), island_margin=0, area_weight=.6, correct_aspect=True, scale_to_bounds=False); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=True, scale=True, shape_method='CONCAVE', margin_method='FRACTION', margin=.0025); bpy.ops.object.mode_set(mode='OBJECT')
    T = np.array([p.vertices[:] for p in me.polygons]); uv = np.array([d.uv[:] for d in me.uv_layers.active.data]).reshape(-1, 3, 2)
    lo, hi = uv.min((0, 1)), uv.max((0, 1)); uv = (uv - lo) / (hi - lo)
    bpy.data.objects.remove(ob); log('half', len(P), 'verts', len(T), 'tris'); return P.astype(F), T, uv.astype(F), mid


# ------------------------------------------------------------------ painting
STRIP = .09     # bottom strip of the atlas: eye disc and plain swatches


def raster(uv, attrs, T, S):
    """uv (t,3,2) in [0,1]; attrs per vertex (n,k). returns mask, image (S,S,k)"""
    k = attrs.shape[1]; img = np.zeros((S, S, k), F); mask = np.zeros((S, S), bool); px = uv * S - .5
    for t in range(len(T)):
        a, b, c = px[t]; den = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(den) < 1e-6: continue
        x0, y0 = np.maximum(np.floor(px[t].min(0)).astype(int) - 1, 0); x1, y1 = np.minimum(np.ceil(px[t].max(0)).astype(int) + 2, S)
        X, Y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1)); w1 = ((X - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (Y - a[1])) / den; w2 = ((b[0] - a[0]) * (Y - a[1]) - (X - a[0]) * (b[1] - a[1])) / den
        w0 = 1 - w1 - w2; e = 1.2 * max(np.abs(b - a).max(), np.abs(c - a).max()) / abs(den); m = (w0 > -e) & (w1 > -e) & (w2 > -e) & ~(mask[y0:y1, x0:x1] & ((w0 < 0) | (w1 < 0) | (w2 < 0)))
        yy, xx = Y[m], X[m]; A = attrs[T[t]]; img[yy, xx] = w0[m][:, None] * A[0] + w1[m][:, None] * A[1] + w2[m][:, None] * A[2]; mask[yy, xx] = True
    return mask, img


def dilate(img, mask, n=10):
    img = img.copy(); mask = mask.copy()
    for _ in range(n):
        a = np.zeros_like(img); w = np.zeros(mask.shape, F)
        for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
            m = np.roll(mask, s, ax); a += np.roll(img, s, ax) * m[..., None]; w += m
        f = ~mask & (w > 0); img[f] = a[f] / w[f][:, None]; mask |= f
    img[~mask] = img[mask].mean(0); return img


def eye_disc(n, pal, slit=(.30, .52), iris=.86):
    """painted eyeball, front view, disc radius 1 = eyeball radius"""
    y, x = np.meshgrid(np.linspace(-1, 1, n, dtype=F), np.linspace(-1, 1, n, dtype=F), indexing='ij'); r = np.hypot(x, y); th = np.arctan2(y, x)
    P = np.stack([np.cos(th) * 3, np.sin(th) * 3, r * .25], -1).reshape(-1, 3); fib = noise3(P, 7, 3).reshape(n, n) * .6 + noise3(P, 15, 4).reshape(n, n) * .4
    c = np.ones((n, n, 3), F) * pal['white']; ir = mix(np.ones((n, n, 3), F) * pal['in'], pal['out'], ss(.25, .8, r + fib * .12)); ir = ir * (1 + .28 * fib)[..., None]
    ir = mix(ir, pal['glow'], ss(.2, -.75, y) * ss(.3, .6, r) * .55)            # light pooling in the lower iris
    ir = mix(ir, pal['ring'], ss(iris - .2, iris - .02, r)); c = mix(ir, c, ss(iris - .02, iris + .04, r))
    pu = np.hypot(x / slit[0], y / slit[1]); c = mix(c, pal['pupil'], ss(1.12, .94, pu)); c = c * (1 - .35 * ss(.15, .8, y))[..., None]      # lid shadow
    return np.clip(c, 0, 1)


# ------------------------------------------------------------------ skinning
def chain_weights(P, chain, names, W):
    """chain: [(joint pos, bone, blend half width)...]; bone i starts at joint i. adds to nothing, returns (n, bones)"""
    J = [np.array(c[0], float) for c in chain]; out = np.zeros((len(P), W), F); rest = np.ones(len(P), F)
    for i, (j, b, w) in enumerate(chain):
        if i + 1 < len(chain):
            nx = J[i + 1]; d0 = unit(nx - J[i]); d1 = unit((J[i + 2] - nx)) if i + 2 < len(chain) else d0; d = unit(d0 + d1); hw = chain[i + 1][2]
            m = ss(-hw, hw, (P - nx) @ d).astype(F)
        else: m = np.zeros(len(P), F)
        out[:, names.index(b)] += rest * (1 - m); rest = rest * m
    return out


def swap(n): return n[:-2] + ('.R' if n.endswith('.L') else '.L') if n[-2:] in ('.L', '.R') else n


def skin(body, P, T, names, ks=.022, smooth=3, extra=None):
    D = []; Ws = []; Fl = []; Pm = P * MIR.astype(P.dtype)
    for p in body.prims:
        for side in ((0, 1) if p.paired else (0,)):
            Q = Pm if side else P; ch = [(c[0], swap(c[1]) if side else c[1], c[2]) for c in p.chain]
            D.append(p.d(Q.astype(F))); Ws.append(chain_weights(Q, ch, names, len(names))); f = p.dirs(Q); Fl.append(f * MIR if side else f)
    D = np.stack(D, 1); m = np.exp(-np.clip(D - D.min(1, keepdims=True), 0, 1) / ks); m[m < .02] = 0; m /= m.sum(1, keepdims=True)
    W = sum(m[:, i:i + 1] * Ws[i] for i in range(len(Ws))); fl = sum(m[:, i:i + 1] * Fl[i] for i in range(len(Fl)))
    E = np.unique(np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0); deg = np.bincount(E.ravel(), minlength=len(P))[:, None]
    for _ in range(smooth):
        for A in (W, fl):
            S = np.zeros_like(A); np.add.at(S, E[:, 0], A[E[:, 1]]); np.add.at(S, E[:, 1], A[E[:, 0]]); A[:] = A * .5 + S / np.maximum(deg, 1) * .5
    return limit(W), fl


def limit(W):
    i = np.argsort(-W, 1)[:, 4:]; W = W.copy(); np.put_along_axis(W, i, 0, 1); W[W < .01] = 0; return W / W.sum(1, keepdims=True)


# ------------------------------------------------------------------ extra parts (arrays P, N, UV, colour, weights, triangles)
class Parts:
    def __init__(s): s.P, s.N, s.U, s.C, s.W, s.H, s.T, s.M, s.n = [], [], [], [], [], [], [], [], 0

    def add(s, P, N, U, C, W, T, H=0., M=0):
        s.P.append(np.asarray(P, F)); s.N.append(np.asarray(N, F)); s.U.append(np.asarray(U, F)); s.C.append(np.asarray(C, F)); s.W.append(np.asarray(W, F)); s.H.append(np.ones(len(P), F) * H); s.M.append(np.ones(len(T), int) * M); s.T.append(np.asarray(T, int) + s.n); s.n += len(P)

    def cat(s): return [np.concatenate(a) for a in (s.P, s.N, s.U, s.C, s.W, s.H, s.T, s.M)]


def sphere_patch(e, r, el0, el1, az, nu, nv):
    """patch in the eye frame, elevation el0..el1 about the side axis"""
    a = np.linspace(-az, az, nu); b = np.linspace(el0, el1, nv); A, B = np.meshgrid(a, b)
    q = np.stack([np.sin(A), np.cos(A) * np.sin(B), np.cos(A) * np.cos(B)], -1).reshape(-1, 3); N = q[:, :1] * e.s + q[:, 1:2] * e.u + q[:, 2:] * e.f
    i = np.arange((nv - 1) * nu).reshape(nv - 1, nu)[:, :-1].ravel(); T = np.vstack([np.stack([i, i + 1, i + nu + 1], 1), np.stack([i, i + nu + 1, i + nu], 1)]); return e.c + N * r, N, q, T


def add_eyes(parts, e, names, eye_uv, lid_uv, sclera=1.0, lid_open=1.55, nu=13, nv=11):
    for side in (0, 1):
        m = MIR if side else np.ones(3); fl = (lambda T: T[:, ::-1]) if side else (lambda T: T); s = '.R' if side else '.L'
        one = lambda b, n: np.eye(len(names), dtype=F)[np.full(n, names.index(b))]
        P, N, q, T = sphere_patch(e, e.r, -1.15, 1.15, 1.2, nu, nv); c, h = eye_uv; U = np.stack([c[0] + q[:, 0] * h, c[1] + q[:, 1] * h], 1)
        parts.add(P * m, N * m, U, np.ones((len(P), 3)) * .97, one('head', len(P)), fl(T), 0, 1)
        P, N, q, T = sphere_patch(e, e.r * 1.05, -.80 + lid_open, .85 + lid_open, 1.25, 9, 6)
        parts.add(P * m, N * m, np.repeat([lid_uv], len(P), 0), np.ones((len(P), 3)) * .8, one('lid' + s, len(P)), fl(T))


def claws(parts, items, lid_uv, W, P, names, sides=5):
    """items: (base, direction, length, radius) on the left, mirrored. small curved dark cones"""
    for c, d, L, r_ in items:
        for m in (np.ones(3), MIR.astype(float)):
            b = np.array(c) * m; f = unit(np.array(d, float)) * m; s = unit(np.cross(V(0, 1, 0), f)); u = np.cross(f, s); w = W[np.argmin(((P - b) ** 2).sum(1))]; a = np.arange(sides) * TAU / sides
            ring = np.cos(a)[:, None] * s * .8 + np.sin(a)[:, None] * u; V_ = np.vstack([b + ring * r_, b + f * L * .55 + u * r_ * .25 + ring * r_ * .72, b + f * L - u * r_ * .7]); N = np.vstack([ring, ring, f]); i = np.arange(sides); j = (i + 1) % sides
            T = np.vstack([np.stack([i, j, j + sides], 1), np.stack([i, j + sides, i + sides], 1), np.stack([i + sides, j + sides, i * 0 + 2 * sides], 1)])
            fn = np.cross(V_[T[:, 1]] - V_[T[:, 0]], V_[T[:, 2]] - V_[T[:, 0]]); bad = ((V_[T].mean(1) - (b + f * L * .3)) * fn).sum(1) < 0; T[bad] = T[bad][:, ::-1]
            parts.add(V_, N, np.repeat([lid_uv], len(V_), 0), np.ones((len(V_), 3)) * .13, np.repeat(w[None], len(V_), 0), T)


# ------------------------------------------------------------------ rig: every rotation is a delta from rest expressed in world axes
class Rig:
    def __init__(s, bones):
        """bones: name -> (head, tail, parent). left bones '.L' are mirrored"""
        s.b = {}
        for n, (h, t, p) in bones.items():
            s.b[n] = (V(*h), V(*t), p)
            if n.endswith('.L'): s.b[swap(n)] = (V(*h) * MIR, V(*t) * MIR, swap(p) if p else p)
        s.names = list(s.b)

    def fk(s, loc, rot):
        """loc: root offsets {bone: vec}; rot {bone: 3x3 local}. returns posed heads, global rotations"""
        H, R = {}, {}
        for n in s.names:
            h, t, p = s.b[n]; r = rot.get(n, np.eye(3))
            if p is None: H[n] = h + loc.get(n, 0); R[n] = r
            else: H[n] = R[p] @ (h - s.b[p][0]) + H[p] + loc.get(n, 0); R[n] = R[p] @ r
        return H, R

    def frame(s, d, x): d = unit(d); a = unit(x - d * (x @ d)); return np.stack([a, d, np.cross(a, d)], 1)

    def leg(s, H, R, rot, chain, ball, pitch, toe, bend, xaxis=V(1, 0, 0), splay=0.):
        """chain: upper, lower, meta, toe bones. ball: target of the meta/toe joint, pitch: rotation of meta about X, toe idem"""
        up, lo, me, to = chain; h = s.b; A = H[up]; Ry = euler(0, splay, 0); Rm = Ry @ euler(pitch, 0, 0); mv = h[to][0] - h[me][0]; C = ball - Rm @ mv
        l1 = np.linalg.norm(h[lo][0] - h[up][0]); l2 = np.linalg.norm(h[me][0] - h[lo][0]); d = C - A; L = np.linalg.norm(d); Lm = min(L, (l1 + l2) * .997); over = L - Lm
        dn = d / L; a = (l1 * l1 - l2 * l2 + Lm * Lm) / (2 * Lm); hh = math.sqrt(max(l1 * l1 - a * a, 0)); x = Ry @ xaxis; n = np.cross(x, dn); n = unit(n); n = n * bend * (1 if n[2] > 0 else -1)
        K = A + dn * a + n * hh; C2 = A + dn * Lm
        G = {up: s.frame(K - A, x) @ s.frame(h[lo][0] - h[up][0], V(1, 0, 0)).T, lo: s.frame(C2 - K, x) @ s.frame(h[me][0] - h[lo][0], V(1, 0, 0)).T, me: Rm, to: Ry @ euler(toe, 0, 0)}
        par = R[h[up][2]]
        for b in chain: rot[b] = par.T @ G[b]; par = G[b]
        return over

    def build(s, name):
        ad = bpy.data.armatures.new(name + '_rig'); ob = bpy.data.objects.new(name + '_rig', ad); bpy.context.collection.objects.link(ob); activate(ob); bpy.ops.object.mode_set(mode='EDIT')
        for n in s.names:
            h, t, p = s.b[n]; b = ad.edit_bones.new(n); b.head = to_b(h); b.tail = to_b(t); b.use_deform = True
            if p: b.parent = ad.edit_bones[p]
        bpy.ops.object.mode_set(mode='OBJECT'); s.ob = ob; s.B = {n: np.array(ad.bones[n].matrix_local.to_3x3()) for n in s.names}; return ob


C3 = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)      # glTF -> Blender


def bake(rig, name, frames, fn):
    """fn(phase 0..1) -> (loc, rot). keys every frame, last = first"""
    from mathutils import Matrix
    ob = rig.ob; ob.animation_data_create(); act = bpy.data.actions.new(name); act.use_fake_user = True; ob.animation_data.action = act; prev = {}
    for pb in ob.pose.bones: pb.rotation_mode = 'QUATERNION'
    data = {}
    for f in range(frames + 1):
        loc, rot = fn((f % frames) / frames)
        for n in rig.names:
            B = rig.B[n]; r = rot.get(n, np.eye(3)); q = Matrix((B.T @ C3 @ r @ C3.T @ B).tolist()).to_quaternion()
            if n in prev and prev[n].dot(q) < 0: q.negate()
            prev[n] = q; data.setdefault((n, 'rotation_quaternion'), []).append(q[:])
            if n in ('hips',): data.setdefault((n, 'location'), []).append(B.T @ C3 @ np.asarray(loc.get(n, np.zeros(3)), float))
    for (n, path), v in data.items():
        v = np.array(v); pb = ob.pose.bones[n]
        for f in range(frames + 1): setattr(pb, path, v[f].tolist()); pb.keyframe_insert(path, frame=f)
    ob.animation_data.action = None
    for pb in ob.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    return act


def nla(rig, acts):
    ad = rig.ob.animation_data
    for a in acts:
        t = ad.nla_tracks.new(); t.name = a.name; st = t.strips.new(a.name, 0, a); st.name = a.name; t.mute = True


# periodic helpers for clips
TAU = 2 * math.pi
sn = lambda p, k=1, ph=0.: math.sin(TAU * (k * p + ph))


def bump(p, c, w, flat=0.):
    """smooth periodic bump centred at c, half width w, flat top half width"""
    d = abs((p - c + .5) % 1 - .5); return float(ss(w, flat, d))


def gait(p, phase, duty, a, b, lift, y0, roll_end, swing_flex, toe_off=.9, toe_len=.135):
    """returns z offset, y offset, meta pitch, toe pitch. stance goes from +a to -b at constant speed"""
    t = (p - phase) % 1
    if t < duty:
        s = t / duty; r = float(ss(.55, 1, s)); return a - (a + b) * s, .011 * r * min(1, roll_end), roll_end * r - .12 * float(ss(.25, 0, s)), 0., True
    s = (t - duty) / (1 - duty); v = (a + b) / duty * (1 - duty)          # swing: C1 at both ends (hermite with the stance speed)
    h = lambda s: (2 * s ** 3 - 3 * s ** 2 + 1) * -b + (s ** 3 - 2 * s ** 2 + s) * -v + (-2 * s ** 3 + 3 * s ** 2) * a + (s ** 3 - s ** 2) * -v
    y = lift * math.sin(math.pi * s) ** 1.0 * (1.25 - .5 * s); k = math.sin(math.pi * min(1, s * 1.05)) if s < .95 else 0; e = float(ss(0, .35, s)); g = float(ss(.55, 1, s)); y += .011 * (1 - e) * min(1, roll_end)
    pit = roll_end * (1 - e) + swing_flex * math.sin(math.pi * s) - .12 * g; toe = toe_off * float(ss(0, .22, s)) * (1 - float(ss(.4, .9, s)))
    toe = min(toe, math.asin(min(1, (y + .001) / toe_len)))       # the toe tip never digs
    return h(s), y, pit, toe, False


# ------------------------------------------------------------------ assembly
def assemble(name, spec, tex=2048, quality=88):
    """spec: dict(body, rig, axes, regions, paint, tuft, eye, clips, ks)"""
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.context.scene.render.fps = FPS
    body, rig = spec['body'], spec['rig']; hp, ht, huv, mid = skin_mesh(body, spec['axes'], spec['regions'])
    n = len(hp); ri = np.where(mid, np.arange(n), 0); ri[~mid] = n + np.arange((~mid).sum()); P = np.vstack([hp, hp[~mid] * MIR]); T = np.vstack([ht, ri[ht][:, ::-1]]); huv[..., 1] = STRIP + huv[..., 1] * (1 - STRIP); UV = np.concatenate([huv, huv[:, ::-1]])
    g = body.grad(hp, .003); g[mid, 0] = 0; hn = units(g); N = np.vstack([hn, hn[~mid] * MIR]); ao = body.ao(hp, hn); AO = np.r_[ao, ao[~mid]]; log('normals, ao')
    W, fl = skin(body, P, T, rig.names, spec.get('ks', .022)); log('weights')
    at = np.hstack([hp, hn, fl[:n]]).astype(F); mask, im = raster(huv, at, ht, tex); log('raster', mask.mean())
    A = im[mask]; Pt, Nt, Dt = A[:, :3], units(A[:, 3:6]), A[:, 6:9]; Dt = units(Dt - Nt * (Dt * Nt).sum(1, keepdims=True)).astype(F)
    col = np.clip(spec['paint'](Pt, Nt.astype(F), Dt), 0, 1); img = np.zeros((tex, tex, 3), F); img[mask] = col; log('painted')
    ez = int(tex * STRIP * .9); m2 = mask.copy(); disc = eye_disc(ez, **spec['eye_paint']); o = 4; img[o:o + ez, o:o + ez] = disc; m2[o:o + ez, o:o + ez] = True
    img[o:o + ez, o + ez + 8:o + ez * 2] = spec['lid_colour']; m2[o:o + ez, o + ez + 8:o + ez * 2] = True; img = dilate(img, m2)
    eye_uv = ((V(o + ez / 2, o + ez / 2)) / tex, ez / 2 / tex); lid_uv = V(o + ez * 1.5, o + ez / 2) / tex
    parts = Parts(); lum = np.repeat(AO[:, None], 3, 1)
    # body: split vertices on UV seams
    key = np.round(UV.reshape(-1, 2) * 65535).astype(np.int64); full = np.stack([T.ravel(), key[:, 0], key[:, 1]], 1); un, inv = np.unique(full, axis=0, return_inverse=True); fi = np.zeros(len(un), int); fi[inv.ravel()] = np.arange(len(full)); vi = un[:, 0]
    H = np.clip(spec['fur'](np.abs(P) * [1, 1, 0] + P * [0, 0, 1], N), 0, 1); mo = spec['moist'](np.abs(P) * [1, 1, 0] + P * [0, 0, 1]); parts.add(P[vi], N[vi], UV.reshape(-1, 2)[fi], lum[vi], W[vi], inv.reshape(-1, 3), H[vi], mo[T].all(1).astype(int))
    if body.eye: add_eyes(parts, body.eye, rig.names, eye_uv, lid_uv)
    if spec.get('extra'): spec['extra'](parts, dict(P=P, N=N, T=T, W=W, UV=UV, names=rig.names, lid_uv=lid_uv))
    P, N, U, C, W, H, T, M = parts.cat(); N = units(N); log(name, 'TRIANGLES', len(T), 'verts', len(P))
    # blender objects
    me = bpy.data.meshes.new(name); me.from_pydata(to_b(P).tolist(), [], T.tolist()); uvl = me.uv_layers.new(name='UVMap'); uvl.data.foreach_set('uv', U[T.ravel()].ravel())
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.hstack([C, np.ones((len(C), 1), F)]).ravel()); me.color_attributes.active_color = ca
    me.attributes.new('_FUR', 'FLOAT', 'POINT').data.foreach_set('value', H.astype(F)); me.polygons.foreach_set('material_index', M)
    me.polygons.foreach_set('use_smooth', np.ones(len(T), bool)); me.normals_split_custom_set_from_vertices(to_b(N).tolist()); me.update()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    for i, b in enumerate(rig.names):
        vg = ob.vertex_groups.new(name=b)
        for v in np.nonzero(W[:, i])[0]: vg.add([int(v)], float(W[v, i]), 'REPLACE')
    im = bpy.data.images.new('fur_' + name, tex, tex, alpha=False); im.pixels.foreach_set(np.dstack([img, np.ones((tex, tex), F)]).ravel()); im.pack()
    for mn, ro in (('fur_' + name, .86), ('eye_' + name, .12)):
        ma = bpy.data.materials.new(mn); ma.use_nodes = True; nt = ma.node_tree; bs = nt.nodes['Principled BSDF']; tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = im; at = nt.nodes.new('ShaderNodeVertexColor'); at.layer_name = 'Color'
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1; nt.links.new(tx.outputs[0], mx.inputs[6]); nt.links.new(at.outputs[0], mx.inputs[7]); nt.links.new(mx.outputs[2], bs.inputs['Base Color'])
        bs.inputs['Roughness'].default_value = ro; bs.inputs['Metallic'].default_value = 0; ma.use_backface_culling = True; me.materials.append(ma)
    arm = rig.build(name); ob.parent = arm; md = ob.modifiers.new('rig', 'ARMATURE'); md.object = arm
    acts = [bake(rig, c, fr, fn) for c, (fr, fn) in spec['clips'].items()]; nla(rig, acts); log('clips')
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'blender', name + '.blend'), compress=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + '.glb'), export_format='GLB', export_yup=True, export_apply=False, export_vertex_color='ACTIVE', export_all_vertex_colors=False, export_normals=True, export_attributes=True, export_tangents=False,
                              export_image_format='WEBP', export_image_quality=quality, export_lights=False, export_cameras=False, export_skins=True, export_influence_nb=4, export_animations=True, export_animation_mode='NLA_TRACKS',
                              export_force_sampling=True, export_optimize_animation_size=True, export_morph=False, export_def_bones=False, export_rest_position_armature=True)
    log('exported', os.path.getsize(os.path.join(OUT, name + '.glb')) // 1024, 'KB')


FRONT = ('arm', 'fore', 'hand', 'ftoe'); HIND = ('thigh', 'shin', 'meta', 'toe')


def drape(E, G, pitch, yaw):
    """tail given by world angles, whatever the pelvis does"""
    for i, (a, b) in enumerate(zip(pitch, yaw)): g = euler(a, b, 0); E[f'tail{i + 1}'] = G.T @ g; G = g


def quad(rig, E, hips=(0, 0, 0), feet=None, strict=False):
    """E: bone -> (pitch, yaw, roll) deltas; '.L' / '.R' given explicitly. feet: 'FL','FR','HL','HR' -> (dx, dy, dz, meta pitch, toe pitch[, splay])"""
    loc = {'hips': V(*hips)}; rot = {n: e if isinstance(e, np.ndarray) else euler(*e) for n, e in E.items()}; H, R = rig.fk(loc, rot)
    for k in ('FL', 'FR', 'HL', 'HR'):
        c = [b + '.' + k[1] for b in (FRONT if k[0] == 'F' else HIND)]; f = (feet or {}).get(k, (0, 0, 0, 0, 0)); sg = 1 if k[1] == 'L' else -1
        o = rig.leg(H, R, rot, c, rig.b[c[3]][0] + V(f[0] * sg, f[1], f[2]), f[3], f[4], -1 if k[0] == 'F' else 1, splay=(f[5] if len(f) > 5 else 0) * sg)
        if o > .02 and strict: print('  overreach', k, round(o, 3))
    return loc, rot
