"""Hero butterflies: monarch, admiral, skipper, peacock, machaon, morpho, brimstone, apollo  ->  public/models/<name>.glb + blender/<name>.blend
Run: Blender -b --factory-startup -P blender/butterflies.py [-- names]
Previews: blender/butterflies_preview.py

Working space ("wing units"): x = lateral outward, y = forward, z = up, half wingspan = 1.
Blender = (x, -y, z) * S, so glTF gets +X = left, +Y up, +Z forward.
"""
import bpy, os, sys, math
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "models")
S = 0.3
TEX = 2048
BTEX = 1024
FOOT_Z = -0.10 / S
rgb = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


# ------------------------------------------------------------------ helpers
def catmull(P, n, closed=False):
    """centripetal-ish Catmull-Rom, resampled uniformly by arc length"""
    P = np.asarray(P, float)
    if closed:
        Q = np.vstack([P[-1], P, P[0], P[1]])
    else:
        Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1:i + 3]
        k = lambda a, b: max(np.linalg.norm(b - a) ** 0.5, 1e-5)
        t0, t1 = 0, k(p0, p1); t2 = t1 + k(p1, p2); t3 = t2 + k(p2, p3)
        t = np.linspace(t1, t2, 24, endpoint=False)[:, None]
        A1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
        A2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        A3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        B1 = (t2 - t) / (t2 - t0) * A1 + (t - t0) / (t2 - t0) * A2
        B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3
        out.append((t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2)
    out = np.vstack(out + [P[:1] if closed else P[-1:]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))]
    s = np.linspace(0, d[-1], n + 1 if closed else n)
    R = np.stack([np.interp(s, d, out[:, j]) for j in range(P.shape[1])], 1)
    return R[:-1] if closed else R


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, m):
    return a + (b - a) * m[..., None]


def up2(a):
    """bilinear x2 upsample, pixel-centre aligned"""
    h, w = a.shape
    y = np.clip((np.arange(h * 2) + .5) / 2 - .5, 0, h - 1); x = np.clip((np.arange(w * 2) + .5) / 2 - .5, 0, w - 1)
    y0 = np.minimum(y.astype(int), h - 2); x0 = np.minimum(x.astype(int), w - 2)
    fy = (y - y0)[:, None].astype(np.float32); fx = (x - x0)[None].astype(np.float32)
    r = a[y0] * (1 - fy) + a[y0 + 1] * fy
    return r[:, x0] * (1 - fx) + r[:, x0 + 1] * fx


def vnoise(X, Y, f, seed):
    """smooth value noise in [-1,1]"""
    g = np.random.default_rng(seed).uniform(-1, 1, (64, 64)).astype(np.float32)
    x = X * f + 7.3; y = Y * f + 3.1
    xi = np.floor(x).astype(int); yi = np.floor(y).astype(int)
    fx = x - xi; fy = y - yi
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    G = lambda i, j: g[j % 64, i % 64]
    return ((G(xi, yi) * (1 - fx) + G(xi + 1, yi) * fx) * (1 - fy) +
            (G(xi, yi + 1) * (1 - fx) + G(xi + 1, yi + 1) * fx) * fy).astype(np.float32)


def fbm(X, Y, f, seed, o=4):
    return sum(vnoise(X, Y, f * 2 ** i, seed + i) * .5 ** i for i in range(o)) / 1.6


def hash2(i, j, seed=0):
    v = np.sin(i * 127.1 + j * 311.7 + seed * 17.17) * 43758.5453
    return (v - np.floor(v)).astype(np.float32)


# ------------------------------------------------------------------ wing definition
class Wing:
    """outline + venation of one wing, in wing units"""

    def __init__(self, base, outline, veins, margin, scallop, rounding=1.):
        self.base = np.array(base, float)
        N = 720
        o = catmull(outline, N, True)
        # snap vein tips flagged with '*' (margin list) on the outline, record their arc index
        self.tips = []
        V = {}
        for k, pts in veins.items():
            pts = [np.array(p, float) for p in pts]
            if k in margin:
                i = int(np.argmin(((o - pts[-1]) ** 2).sum(1)))
                pts[-1] = o[i].copy(); self.tips.append(i)
            V[k] = catmull(pts, 26) if len(pts) > 1 else np.array(pts)
        self.tips = sorted(self.tips)
        d = np.roll(o, -1, 0) - np.roll(o, 1, 0)
        nrm = np.stack([d[:, 1], -d[:, 0]], 1); nrm /= np.linalg.norm(nrm, axis=1)[:, None]
        disp = np.zeros(N)
        for a, b in zip(self.tips[:-1], self.tips[1:]):
            f = np.linspace(0, 1, b - a + 1)
            disp[a:b + 1] = np.sin(np.pi * f) ** .8 * scallop * min(1, (b - a) / 45)
        o = o + nrm * disp[:, None]
        self.o, self.n, self.V, self.N = o, nrm, V, N
        self.lo = o.min(0) - .012; self.hi = o.max(0) + .012

    def at(self, s, depth=0):
        """point at (float) outline index s, `depth` inward"""
        i = int(s) % self.N
        return self.o[i] + self.n[i] * depth

    def cells(self):
        return list(zip(self.tips[:-1], self.tips[1:]))

    def fields(self, w, h, scale):
        """compute SDF fields at half res and upsample. w,h: full-res tile size (even)"""
        xs = self.lo[0] + (np.arange(w // 2) + .5) * 2 / scale
        ys = self.lo[1] + (np.arange(h // 2) + .5) * 2 / scale
        X, Y = np.meshgrid(xs.astype(np.float32), ys.astype(np.float32))

        def seg(A, B):
            ab = B - A; L = max((ab ** 2).sum(), 1e-12)
            t = np.clip(((X - A[0]) * ab[0] + (Y - A[1]) * ab[1]) / L, 0, 1)
            return (X - A[0] - t * ab[0]) ** 2 + (Y - A[1] - t * ab[1]) ** 2, t
        best = np.full(X.shape, 9., np.float32); sidx = np.zeros(X.shape, np.float32); inside = np.zeros(X.shape, bool)
        P = self.o[::2]; n = len(P)
        for i in range(n):
            A, B = P[i], P[(i + 1) % n]
            d, t = seg(A, B); m = d < best
            best[m] = d[m]; sidx[m] = ((i + t) * 2)[m]
            if (A[1] > 0) is None: pass
            c = (A[1] > Y) != (B[1] > Y)
            if abs(B[1] - A[1]) > 1e-9:
                inside ^= c & (X < (B[0] - A[0]) * (Y - A[1]) / (B[1] - A[1]) + A[0])
        e = np.sqrt(best); e[~inside] *= -1
        F = dict(edge=up2(e))
        ih, iw = X.shape
        ry = np.clip(np.arange(h) // 2, 0, ih - 1); rx = np.clip(np.arange(w) // 2, 0, iw - 1)
        F['s'] = sidx[ry][:, rx]
        F['v'] = {}; F['vt'] = {}
        for k, C in self.V.items():
            best = np.full(X.shape, 9., np.float32); tt = np.zeros(X.shape, np.float32)
            for i in range(len(C) - 1):
                d, t = seg(C[i], C[i + 1]); m = d < best
                best[m] = d[m]; tt[m] = ((i + t) / (len(C) - 1))[m]
            F['v'][k] = up2(np.sqrt(best)); F['vt'][k] = tt[ry][:, rx]
        xs = self.lo[0] + (np.arange(w) + .5) / scale; ys = self.lo[1] + (np.arange(h) + .5) / scale
        F['X'], F['Y'] = np.meshgrid(xs.astype(np.float32), ys.astype(np.float32))
        X, Y = F['X'], F['Y']
        F['r'] = np.hypot(X - self.base[0], Y - self.base[1]); F['th'] = np.arctan2(Y - self.base[1], X - self.base[0])
        # roof-tile scale mosaic: rows perpendicular to the wing's long axis
        c = self.o.mean(0) - self.base; c /= np.linalg.norm(c)
        a = (X - self.base[0]) * c[0] + (Y - self.base[1]) * c[1]; b = -(X - self.base[0]) * c[1] + (Y - self.base[1]) * c[0]
        a = a + .012 * vnoise(X, Y, 9, 5); NS = 210
        row = np.floor(a * NS); col = np.floor(b * NS * 1.25 + .5 * (row % 2))
        F['scale'] = hash2(row, col, 1) * 2 - 1
        F['scale2'] = hash2(row, col, 2)
        F['tile'] = (a * NS - row)               # 0..1 along the scale: shaded root, bright tip
        F['px'] = 1 / scale
        return F


def smin_all(ds, k):
    acc = sum(np.exp(-d / k) for d in ds)
    return -k * np.log(acc + 1e-12)


def vein_d(F, w0, w1, keys=None):
    """per vein distance minus half width tapering w0(root) -> w1(tip)"""
    return [F['v'][k] - (w0 + (w1 - w0) * F['vt'][k]) for k in (keys or F['v'])]


def ellipse(F, c, a, b, ang, sq=2.):
    """approx signed distance (positive inside) to a super-ellipse"""
    ca, sa = math.cos(ang), math.sin(ang)
    dx = F['X'] - c[0]; dy = F['Y'] - c[1]
    u = np.abs(dx * ca + dy * sa) / a; v = np.abs(-dx * sa + dy * ca) / b
    q = (u ** sq + v ** sq + 1e-9) ** (1 / sq)
    return (1 - q) * min(a, b)


def cell_spots(W, F, items, sq=2.6):
    """items: (vein1, vein2, R from base, half length, fill 0..1 of the cell width). returns distance, per-spot random"""
    acc = np.full(F['X'].shape, -1., np.float32); rnd = np.zeros_like(F['X']); rng = np.random.default_rng(5)
    for k1, k2, Rr, la, fill in items:
        q = []
        for k in (k1, k2):
            C = W.V[k]; i = int(np.argmin(np.abs(np.linalg.norm(C - W.base, axis=1) - Rr))); i0 = max(i - 2, 0); i1 = min(i + 2, len(C) - 1)
            t = C[i1] - C[i0]; q.append((C[i], t / np.linalg.norm(t)))
        t = q[0][1] + q[1][1]; t /= np.linalg.norm(t); g = q[0][0] - q[1][0]
        hw = abs(g[0] * -t[1] + g[1] * t[0]) / 2
        d = ellipse(F, (q[0][0] + q[1][0]) / 2, la, hw * fill, math.atan2(t[1], t[0]), sq)
        m = d > acc; rnd[m] = rng.uniform(-1, 1); acc = np.maximum(acc, d)
    return acc, rnd


def finish(img, F, amp=.07):
    """scale mosaic modulation on the painted colour"""
    m = 1 + amp * F['scale'] + amp * .9 * (F['tile'] - .5)
    return np.clip(img * m[..., None], 0, 1)


def cell_labels(mask):
    """connected components on a 1/6 res mask -> per pixel pseudo random in [-1,1]"""
    st = 6
    m = mask[::st, ::st]; h, w = m.shape
    lab = np.where(m, np.arange(h * w).reshape(h, w) + 1, 0)
    for _ in range(900):
        p = np.pad(lab, 1)
        n = np.maximum.reduce([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]]) * m
        if (n == lab).all(): break
        lab = n
    r = hash2(lab.astype(float), 3.) * 2 - 1
    return np.repeat(np.repeat(r, st, 0), st, 1)[:mask.shape[0], :mask.shape[1]]


AA = lambda F, d, soft=1.2: np.clip(d / (F['px'] * soft) + .5, 0, 1)

# ================================================================== SPECIES : wings
FORE_VEINS = dict(
    cu=[(.06, .072), (.25, .125), (.42, .185), (.52, .235)],
    rs=[(.06, .08), (.25, .215), (.45, .345), (.55, .395)],
    dc=[(.55, .395), (.552, .33), (.542, .28), (.52, .235)],
    sc=[(.06, .09), (.25, .25), (.45, .39), (.60, .495)],
    r1=[(.45, .345), (.60, .45), (.72, .55)],
    r4=[(.55, .395), (.72, .49), (.88, .59)],
    r5=[(.70, .478), (.84, .515), (.98, .53)],
    m1=[(.55, .395), (.75, .437), (.99, .44)],
    m2=[(.552, .33), (.75, .347), (.965, .335)],
    m3=[(.52, .235), (.70, .235), (.92, .22)],
    c1=[(.47, .208), (.65, .14), (.865, .11)],
    c2=[(.34, .155), (.55, .045), (.80, -.02)],
    a1=[(.06, .06), (.30, .04), (.55, -.045), (.73, -.115)])
FORE_MARGIN = ('r4', 'r5', 'm1', 'm2', 'm3', 'c1', 'c2', 'a1')
HIND_VEINS = dict(
    cu=[(.05, -.03), (.13, -.14), (.22, -.25), (.30, -.33)],
    rs=[(.05, -.025), (.17, -.05), (.34, -.115)],
    dc=[(.34, -.115), (.385, -.20), (.365, -.28), (.30, -.33)],
    sc=[(.06, -.01), (.22, -.005), (.42, -.03), (.60, -.08)],
    r5=[(.25, -.075), (.42, -.12), (.57, -.175), (.70, -.24)],
    m1=[(.34, -.115), (.52, -.24), (.70, -.37)],
    m2=[(.385, -.20), (.53, -.35), (.665, -.49)],
    m3=[(.365, -.28), (.475, -.45), (.585, -.60)],
    c1=[(.30, -.33), (.39, -.52), (.47, -.70)],
    c2=[(.22, -.25), (.285, -.50), (.345, -.735)],
    a1=[(.05, -.04), (.12, -.25), (.18, -.50), (.225, -.69)])
HIND_MARGIN = ('sc', 'r5', 'm1', 'm2', 'm3', 'c1', 'c2', 'a1')


def edge_dots(W, F, d, rows, seed, thin=1.):
    """rows: (depth, size, per-cell fractions). returns max of spot distances"""
    rng = np.random.default_rng(seed)
    acc = np.full(F['X'].shape, -1., np.float32)
    for a, b in W.cells():
        L = (b - a)
        if L < 14: continue
        for depth, size, fr in rows:
            for f in (fr if L > 34 else [.5]):
                s = a + L * f + rng.uniform(-1, 1) * 1.5
                p = W.at(s, depth * rng.uniform(.93, 1.07)); n = W.n[int(s) % W.N]
                r = size * rng.uniform(.82, 1.18)
                acc = np.maximum(acc, ellipse(F, p, r * 1.18, r * .92, math.atan2(n[1], n[0]) + math.pi / 2, 2.3))
    return acc


def W_above(F, W, k):
    """signed distance below vein k (negative above it, towards the costa)"""
    C = W.V[k]; yv = np.interp(F['X'], C[:, 0], C[:, 1])
    return np.where(F['Y'] > yv, -F['v'][k], F['v'][k])


def paint_monarch(W, F, fore, under):
    X, Y, r, e = F['X'], F['Y'], F['r'], F['edge']
    jit = .0006 * F['scale']
    ds = vein_d(F, .0060, .0100) if not under else vein_d(F, .0052, .0085)
    if fore:
        border = .080 + .012 * vnoise(X, Y, 9, 3)
        # costa stays a thin black line, outer margin is a wide band
        s = F['s']; t0 = W.tips[0]
        wide = sstep(t0 - 170, t0 - 20, s) * (1 - sstep(W.tips[-1] - 5, W.tips[-1] + 45, s))
        border = .034 + (border - .034) * wide
        apex = (X * .80 + Y * .60) - .80 + .02 * vnoise(X, Y, 8, 8)      # black apical field
        ds.append(-apex * .9)
        ds.append(np.where(Y > .3 * X + .06, W_above(F, W, 'sc') - .010, 9.))
    else:
        s = F['s']
        wide = sstep(W.tips[0] - 30, W.tips[0] + 40, s) * (1 - sstep(W.tips[-1] + 5, W.tips[-1] + 60, s))
        border = .030 + .052 * wide + .008 * vnoise(X, Y, 9, 4) * wide
    ds.append(e - border)
    d = smin_all(ds, .0062) + jit
    lab = cell_labels(d > .002)
    # orange : hot near veins / margin, lighter golden heart
    deep, mid, lite = (rgb('b83a06'), rgb('ec7110'), rgb('fb9a26')) if not under else (rgb('c8691c'), rgb('ee9a3c'), rgb('f8c67c'))
    if under and not fore: deep, mid, lite = rgb('c67a2e'), rgb('eeae5e'), rgb('f9d596')
    core = sstep(.0, .045, d)
    col = mix(np.broadcast_to(deep, X.shape + (3,)), mid, sstep(-.004, .016, d))
    col = mix(col, lite, core * (.55 + .3 * lab))
    col = mix(col, deep, .42 * sstep(.42, .0, r) * (1 - .5 * core))      # warmer, darker near the body
    streak = fbm(F['th'] * 9, r * 1.2, 5, 21)
    col = col * (1 + .10 * streak + .05 * lab)[..., None]
    blk = mix(np.broadcast_to(rgb('140d0b'), X.shape + (3,)), rgb('2c1c14'), .5 + .5 * fbm(X, Y, 14, 31))
    img = mix(blk, col, AA(F, d, 2.2))
    white = rgb('fdf6e8')
    if fore:
        spots = [((.665, .455), .030, .013, .62), ((.735, .497), .030, .011, .60), ((.700, .405), .034, .015, .30),
                 ((.790, .468), .024, .012, .35), ((.815, .398), .023, .013, .08), ((.780, .31), .018, .014, .0)]
        for i, (c, a, b, an) in enumerate(spots):
            m = ellipse(F, c, a, b, an, 2.4) + jit
            cc = rgb('fbb04a') if i in (0, 2, 5) else rgb('fde3b4')
            img = mix(img, cc, AA(F, m, 2))
        rows = [(.024, .0088, (.27, .73)), (.054, .0112, (.25, .75))]
    else:
        rows = [(.022, .0088, (.27, .73)), (.052, .0108, (.25, .75))]
    dots = edge_dots(W, F, d, rows, 11 + fore) + jit
    img = mix(img, white, AA(F, dots, 2))
    # tiny white fringe ticks between veins
    if 1:
        t = np.full(X.shape, -1., np.float32)
        for a, b in W.cells():
            if b - a > 14: t = np.maximum(t, ellipse(F, W.at((a + b) / 2, .001), .016 * (b - a) / 60, .0042, math.atan2(*W.n[(a + b) // 2][::-1]) + math.pi / 2))
        img = mix(img, white * .92, AA(F, t, 2))
    return finish(img, F, .06), d


def paint_admiral(W, F, fore, under):
    X, Y, r, e, s = F['X'], F['Y'], F['r'], F['edge'], F['s']
    jit = .0013 * F['scale']
    dv = smin_all(vein_d(F, .0030, .0028), .003)
    in_m = sstep(W.tips[0] - 45, W.tips[0] - 8, s) * (1 - sstep(W.tips[-1] + 4, W.tips[-1] + 30, s))
    # frac: position across current marginal cell, 0..1
    frac = np.zeros_like(X); dep = np.full(X.shape, .5, np.float32)
    for a, b in W.cells():
        m = (s >= a) & (s < b); frac[m] = ((s - a) / max(b - a, 1))[m]
    bow = np.sin(np.pi * np.clip(frac, 0, 1))                # 0 at veins .. 1 mid-cell
    if not under:
        base = mix(np.broadcast_to(rgb('17110f'), X.shape + (3,)), rgb('2a1d18'), sstep(.35, .0, r))
        sheen = sstep(.18, .55, r) * (.55 + .45 * fbm(X, Y, 5, 41)) * (.5 + .5 * F['scale2'])
        img = mix(base, rgb('174a78'), .80 * sheen)
        img = mix(img, rgb('0d1016'), .55 * AA(F, -dv + .001, 6))
        img = img * (1 + .22 * fbm(F['th'] * 9, r, 6, 43))[..., None]
    else:
        base = mix(np.broadcast_to(rgb('b4571c'), X.shape + (3,)), rgb('d98238'), .5 + .5 * fbm(X, Y, 5, 44))
        img = mix(base, rgb('8ba6ad'), .85 * sstep(.24, .05, r + .04 * vnoise(X, Y, 12, 45)))
        img = mix(img, rgb('3a2016'), .8 * AA(F, -dv + .0005, 5))
    white = rgb('f6f8f8')
    # marginal ornaments (depth, half thickness, colour), following scallops
    def line(depth, th, bend, col, k, gap=.0):
        nonlocal img
        m = th * (gap + (1 - gap) * bow) - np.abs(e - depth - bend * (1 - bow)) + jit * .6
        img = mix(img, col, AA(F, m, 3) * in_m * k)
    blk = rgb('0a090c')
    if not under:
        line(.093, .025, -.006, blk, .85)
        brk = .35 + .65 * sstep(-.5, .35, vnoise(X, Y, 34, 47) + .4 * F['scale'])
        line(.073, .0088, .004, rgb('27597f'), (.95 if not fore else .5) * brk)
        line(.044, .0065, .003, rgb('2b5f88'), (.9 if not fore else .65) * brk)
        line(.022, .012, .0, blk, .9)
    else:
        line(.115, .012, .0, rgb('17120f'), .95, )
        line(.066, .016, .0, rgb('8fb0bb'), .95, .3)
        line(.040, .006, .0, rgb('2a1a14'), .9, .5)
        line(.022, .007, .0, rgb('8fb0bb'), .9, .3)
    # orange crescents
    for i, (a, b) in enumerate(W.cells()):
        L = b - a
        if L < 20: continue
        if fore and i not in (1, 2, 3): continue
        p = W.at((a + b) / 2, .138 if not fore else .125); n = W.n[(a + b) // 2]
        wd = np.linalg.norm(W.o[a] - W.o[b % W.N]) * (.40 if not fore else .33)
        ang = math.atan2(n[1], n[0]) + math.pi / 2
        o1 = ellipse(F, p, wd, .021 if not fore else .013, ang, 2.2)
        o2 = ellipse(F, p - n * .016, wd * .60, .015, ang, 2.)       # bite on the outer side => crescent
        m = np.minimum(np.minimum(o1, -o2), dv - .005) + jit
        img = mix(img, mix(np.broadcast_to(rgb('d9480e'), X.shape + (3,)), rgb('f58a34'), F['scale2']), AA(F, m, 3) * (.75 if fore else 1))
    # white markings
    acc = np.full(X.shape, -1., np.float32)
    if fore:
        acc, _ = cell_spots(W, F, [('rs', 'cu', .405, .020, .80), ('r1', 'r4', .735, .030, .55), ('r5', 'm1', .725, .040, .80), ('m1', 'm2', .690, .028, .62),
                                   ('m2', 'm3', .700, .026, .40), ('m3', 'c1', .665, .032, .62), ('c1', 'c2', .600, .034, .66), ('c2', 'a1', .500, .048, .74),
                                   ('r5', 'm1', .925, .015, .46), ('m1', 'm2', .905, .013, .30)], 2.8)
        acc = acc + .003 * vnoise(X, Y, 40, 48)
        acc = np.minimum(acc, dv - .0035)
    else:
        C = catmull([(.60, -.115), (.555, -.20), (.49, -.30), (.40, -.385), (.29, -.445), (.19, -.475), (.08, -.46)], 40)
        best = np.full(X.shape, 9., np.float32); tt = np.zeros_like(X)
        for i in range(39):
            ab = C[i + 1] - C[i]; t = np.clip(((X - C[i][0]) * ab[0] + (Y - C[i][1]) * ab[1]) / (ab ** 2).sum(), 0, 1)
            q = np.hypot(X - C[i][0] - t * ab[0], Y - C[i][1] - t * ab[1]); m = q < best
            best[m] = q[m]; tt[m] = ((i + t) / 39)[m]
        hw = .024 + .030 * np.maximum(np.sin(np.pi * np.clip(tt + .02, 0, 1)), 0) ** .7
        cid = np.floor(tt * 7.0)
        acc = np.minimum(hw * (1 + .10 * np.sin(cid * 2.4)) - best, dv - .0028)
        acc = np.where(tt > .9, acc - (tt - .9) * .5, acc)
    halo = AA(F, acc + .018, 14)
    if not under: img = mix(img, rgb('1f5f96'), .22 * halo)            # blue scatter around the whites
    img = mix(img, white * (1 - .10 * F['scale2'])[..., None], AA(F, acc + jit, 2.4))
    # white scalloped fringe, broken by dark vein tips
    fr = (.0125 * np.clip(bow * 1.7 - .35, 0, 1) - e) + jit * .5
    img = mix(img, white, AA(F, fr, 2.5) * in_m * (e < .03))
    if not under:                                                       # brown hair field on the inner margin
        img = mix(img, rgb('3a2a20'), .5 * sstep(.13, .02, np.abs(F['th'] - (F['th'][F['r'] < .1].min() if 0 else -1.35 if not fore else -.18))) * sstep(.5, .1, r))
    return finish(img, F, .085), dv


def paint_skipper(W, F, fore, under):
    X, Y, r, e, s = F['X'], F['Y'], F['r'], F['edge'], F['s']
    jit = .0014 * F['scale']
    dv = smin_all(vein_d(F, .0035, .0035), .003)
    rng = np.random.default_rng(5)
    if fore:
        spots = [('rs', 'cu', .235, .058, .80), ('rs', 'cu', .425, .048, .74), ('cu', 'a1', .270, .066, .66), ('c1', 'c2', .505, .048, .74), ('c2', 'a1', .420, .052, .72),
                 ('m3', 'c1', .620, .040, .74), ('c1', 'c2', .660, .036, .56), ('c2', 'a1', .590, .044, .66), ('sc', 'rs', .50, .040, .60), ('r1', 'r4', .725, .038, .62), ('r5', 'm1', .725, .040, .78),
                 ('m1', 'm2', .700, .036, .72), ('m2', 'm3', .690, .038, .74)]
        rows = [(.070, .0170, (.5,))]
    else:
        spots = [('rs', 'cu', .150, .042, .62), ('rs', 'cu', .275, .050, .66), ('sc', 'r5', .385, .050, .68), ('r5', 'm1', .470, .050, .78),
                 ('m1', 'm2', .530, .048, .76), ('m2', 'm3', .540, .046, .80), ('m3', 'c1', .520, .050, .76), ('c1', 'c2', .470, .054, .80), ('c2', 'a1', .420, .056, .74),
                 ('cu', 'a1', .200, .050, .60)]
        rows = [(.072, .0215, (.5,))]
    acc, rnd = cell_spots(W, F, spots)
    acc = np.maximum(acc, edge_dots(W, F, None, rows, 3 + fore))
    acc = acc + .004 * vnoise(X, Y, 26, 61)
    acc = np.minimum(acc, dv - .001)
    in_m = sstep(W.tips[0] - 55, W.tips[0] - 8, s) * (1 - sstep(W.tips[-1] + 4, W.tips[-1] + 30, s))
    hair = fbm(F['th'] * 14, r * 1.6, 6, 63)
    if not under:
        img = mix(np.broadcast_to(rgb('2b1708'), X.shape + (3,)), rgb('4a2a10'), .5 + .5 * fbm(X, Y, 7, 62))
        img = mix(img, rgb('8f5c1c'), .75 * sstep(.36, .03, r) * sstep(-.35, .5, hair))       # golden basal hair
        img = mix(img, rgb('1c0e06'), .55 * AA(F, -dv + .001, 5))
        img = mix(img, rgb('1d0f06'), .55 * AA(F, acc + .010, 9))
        rim, heart = rgb('df7f12'), rgb('ffc64a')
    else:
        g0, g1 = (rgb('b4681c'), rgb('d98f34')) if not fore else (rgb('c06a18'), rgb('e3932e'))
        img = mix(np.broadcast_to(g0, X.shape + (3,)), g1, .5 + .5 * fbm(X, Y, 8, 64))
        img = mix(img, rgb('6d3f12'), .7 * AA(F, -dv + .002, 6))
        img = mix(img, rgb('c99a4c'), .7 * sstep(.34, .03, r) * sstep(-.4, .4, hair))
        img = mix(img, rgb('32190a'), .92 * AA(F, acc + .0085, 5))                            # dark ring around the cells
        rim, heart = (rgb('eec06a'), rgb('fbeeb8')) if not fore else (rgb('f0a53a'), rgb('fbd06c'))
    c = mix(np.broadcast_to(rim, X.shape + (3,)), heart, sstep(.0, .020, acc) * (.8 + .2 * rnd))
    img = mix(img, c * (1 + .06 * rnd + .10 * hair)[..., None], AA(F, acc + jit, 2.6))
    # dark marginal line then chequered golden-brown fringe
    img = mix(img, rgb('180c05'), .85 * AA(F, .006 - np.abs(e - .021) + jit * .4, 3) * in_m)
    fr = .5 + .5 * np.sin(s * .9)
    f = mix(np.broadcast_to(rgb('7a5423'), X.shape + (3,)), rgb('c99a50'), fr * .6 + .4 * F['scale2'])
    img = mix(img, f, AA(F, .015 - e, 4) * in_m)
    img = mix(img, rgb('b9701f') if under else rgb('6e4315'), .8 * AA(F, .010 - e, 4) * (1 - in_m))
    return finish(img, F, .10), dv


def smooth_veins(V, dx=0, dy=0, **over):
    V = {k: [(x + dx, y + dy) for x, y in v] for k, v in V.items()}
    V.update(over); return V


SPEC = {}
SPEC['monarch'] = dict(
    paint=paint_monarch,
    fore=Wing((.06, .075),
              [(.045, .075), (.075, .125), (.25, .275), (.50, .443), (.74, .563), (.88, .592), (.965, .558), (.992, .465), (.968, .335), (.915, .205), (.858, .08),
               (.805, -.03), (.750, -.105), (.665, -.125), (.42, -.068), (.20, .0), (.075, .025)],
              FORE_VEINS, FORE_MARGIN, .006),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .025), (.22, .042), (.42, .022), (.60, -.075), (.692, -.21), (.710, -.36), (.665, -.50), (.578, -.615), (.465, -.70), (.345, -.738),
               (.235, -.700), (.165, -.55), (.115, -.35), (.062, -.13)],
              HIND_VEINS, HIND_MARGIN, .008),
    hinge=(.050, .034), turn=dict(fore=7, hind=8), body=dict(
        thorax=(.140, .078, .082), head=(.170, .052), eye=.034, abdomen=(-.095, -.50, .056), antenna=(.44, .0052, .0125, 0.),
        hair=dict(n=1500, len=.032, w=.0036, head=.20, wing=.12)))
SPEC['admiral'] = dict(
    paint=paint_admiral,
    fore=Wing((.06, .075),
              [(.045, .075), (.075, .125), (.23, .262), (.47, .418), (.71, .520), (.865, .558), (.955, .535), (.985, .455), (.955, .325), (.918, .205), (.888, .085),
               (.858, -.025), (.812, -.105), (.725, -.130), (.45, -.080), (.20, -.002), (.075, .025)],
              smooth_veins(FORE_VEINS, r1=[(.45, .345), (.60, .435), (.72, .53)], sc=[(.06, .09), (.25, .245), (.45, .378), (.60, .475)],
                           r4=[(.55, .395), (.72, .470), (.88, .565)], r5=[(.70, .462), (.84, .492), (.97, .515)],
                           m1=[(.55, .395), (.75, .418), (.98, .42)], c1=[(.47, .208), (.65, .135), (.89, .10)], c2=[(.34, .155), (.55, .040), (.862, -.015)],
                           a1=[(.06, .06), (.30, .04), (.55, -.045), (.79, -.12)]), FORE_MARGIN, .013),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .025), (.22, .045), (.44, .025), (.62, -.060), (.715, -.18), (.735, -.33), (.70, -.48), (.625, -.60), (.51, -.69), (.375, -.735),
               (.250, -.715), (.170, -.58), (.115, -.36), (.062, -.13)],
              smooth_veins(HIND_VEINS, m3=[(.365, -.28), (.485, -.45), (.62, -.605)], c1=[(.30, -.33), (.405, -.52), (.51, -.69)],
                           c2=[(.22, -.25), (.295, -.50), (.375, -.735)], a1=[(.05, -.04), (.12, -.25), (.185, -.50), (.24, -.71)]), HIND_MARGIN, .021),
    hinge=(.052, .036), turn=dict(fore=9, hind=8), body=dict(
        thorax=(.155, .088, .090), head=(.186, .054), eye=.036, abdomen=(-.105, -.52, .066), antenna=(.50, .0055, .0120, 0.),
        hair=dict(n=1600, len=.052, w=.0040, head=.16, wing=.16)))
SPEC['skipper'] = dict(
    paint=paint_skipper,
    fore=Wing((.07, .075),
              [(.05, .075), (.085, .150), (.28, .300), (.55, .452), (.78, .562), (.90, .585), (.968, .535), (.972, .43), (.935, .29), (.868, .14), (.795, .0),
               (.735, -.095), (.645, -.130), (.42, -.088), (.22, -.020), (.085, .005)],
              smooth_veins(FORE_VEINS), FORE_MARGIN, .003),
    hind=Wing((.06, -.03),
              [(.04, -.03), (.10, .020), (.24, .034), (.43, .010), (.60, -.080), (.690, -.20), (.695, -.34), (.635, -.465), (.535, -.560), (.425, -.615), (.315, -.625),
               (.225, -.575), (.165, -.44), (.115, -.27), (.070, -.12)],
              smooth_veins(HIND_VEINS, m2=[(.385, -.20), (.53, -.33), (.66, -.43)], m3=[(.365, -.28), (.465, -.42), (.56, -.54)], c1=[(.30, -.33), (.375, -.48), (.44, -.61)],
                           c2=[(.22, -.25), (.28, -.45), (.33, -.625)], a1=[(.05, -.04), (.12, -.22), (.175, -.42), (.24, -.59)]), HIND_MARGIN, .004),
    hinge=(.062, .046), turn=dict(fore=4, hind=2), body=dict(
        thorax=(.175, .112, .118), head=(.215, .076), eye=.046, abdomen=(-.115, -.60, .088), antenna=(.36, .0065, .0190, .9),
        hair=dict(n=2050, len=.070, w=.0052, head=.27, wing=.14)))


# ================================================================== SPECIES : second set
def flat(X, h): return np.broadcast_to(rgb(h), X.shape + (3,))


def margin_cells(W, F):
    """in_m: 1 along the outer margin; frac: position across the marginal cell; bow: 0 at veins .. 1 mid-cell"""
    s = F['s']; frac = np.zeros_like(F['X'])
    in_m = sstep(W.tips[0] - 45, W.tips[0] - 8, s) * (1 - sstep(W.tips[-1] + 4, W.tips[-1] + 30, s))
    for a, b in W.cells():
        m = (s >= a) & (s < b); frac[m] = ((s - a) / max(b - a, 1))[m]
    return in_m, np.sin(np.pi * np.clip(frac, 0, 1))


def ocellus(img, F, c, rings, jit, k=1.):
    """nested discs, outermost first: (radius, colour, dx, dy, squash)"""
    for R, col, dx, dy, sq in rings:
        d = R - np.hypot(F['X'] - c[0] - dx, (F['Y'] - c[1] - dy) * sq) + jit + .004 * vnoise(F['X'], F['Y'], 30, 91)
        img = mix(img, rgb(col), AA(F, d, 4) * k)
    return img


def powder(F, lo, hi, seed, f=9):
    """broken, dusty coverage made of single wing scales"""
    return sstep(lo, hi, .55 * vnoise(F['X'], F['Y'], f, seed) + .75 * (F['scale2'] - .5))


def paint_peacock(W, F, fore, under):
    X, Y, r, e = F['X'], F['Y'], F['r'], F['edge']; jit = .0016 * F['scale']
    dv = smin_all(vein_d(F, .0030, .0026), .003); in_m, bow = margin_cells(W, F)
    if under:       # bark-like: nearly black, crossed by fine wavy lines
        img = mix(flat(X, '1b1512'), rgb('3a2d25'), .5 + .5 * fbm(X, Y, 6, 101))
        wave = np.sin(r * 150 + 5 * vnoise(X, Y, 9, 102) + 3 * vnoise(X, Y, 26, 103))
        img = mix(img, rgb('0c0908'), .75 * sstep(.1, .8, wave)); img = mix(img, rgb('6d5a48'), .35 * sstep(.85, 1, -wave) * powder(F, -.3, .3, 104))
        img = mix(img, rgb('0a0807'), .8 * AA(F, .012 - np.abs(r - .52 - .03 * vnoise(X, Y, 10, 105)), 6))
        img = mix(img, rgb('75614c'), .55 * in_m * sstep(.075, .03, e) * powder(F, -.4, .3, 106))
        return finish(img, F, .10), dv
    img = mix(flat(X, '9c2a14'), rgb('c2421d'), .5 + .5 * fbm(X, Y, 4, 107))
    img = mix(img, rgb('5b2a18'), .8 * sstep(.30, .03, r)); img = mix(img, rgb('6e1d0e'), .5 * AA(F, -dv, 5))
    band = .050 + .010 * vnoise(X, Y, 12, 108)
    img = mix(img, rgb('2a1c17'), in_m * AA(F, band + .016 - e, 16)); img = mix(img, rgb('6b594c'), .85 * in_m * AA(F, band - .006 - e, 8) * (.6 + .4 * F['scale2']))
    if fore:
        costa = np.where(Y > .3 * X + .06, .034 - e, -1)
        img = mix(img, rgb('2b1b14'), AA(F, costa, 6)); img = mix(img, rgb('c79a55'), .8 * AA(F, costa - .012, 4) * powder(F, -.2, .2, 109, 24))
        for c, a, b, col in (((.330, .262), .062, .058, '15100e'), ((.445, .338), .055, .050, 'e6b75e'), ((.560, .405), .066, .056, '15100e')):
            img = mix(img, rgb(col), AA(F, ellipse(F, c, a, b, .60, 2.6) + jit + .006 * vnoise(X, Y, 28, 110), 4))
        c = (.765, .425)
        img = ocellus(img, F, c, [(.128, '15100e', -.010, .004, 1.05), (.112, 'efcf82', -.012, .004, 1.05), (.094, '7c1f14', .006, 0, 1.05), (.070, '14101a', .012, -.004, 1.1)], jit)
        d = .088 - np.hypot(X - c[0] - .030, Y - c[1])
        img = mix(img, rgb('6f86d8'), .95 * AA(F, d, 8) * powder(F, -.05, .30, 111, 12) * sstep(-.02, .04, X - c[0]))
        for p, q in (((.800, .278), .016), ((.795, .205), .015), ((.785, .130), .012)): img = mix(img, rgb('dfe6ff'), AA(F, ellipse(F, p, q, q * .8, 0) + jit, 3))
    else:
        c = (.535, -.190)
        img = mix(img, rgb('54402f'), .75 * sstep(.45, .12, r) * powder(F, -.5, .2, 112))
        img = ocellus(img, F, c, [(.142, '3a1810', 0, 0, 1.), (.128, 'cbb898', 0, 0, 1.), (.100, '100c12', .004, 0, 1.)], jit)
        for dx, dy, q in ((.012, .012, .066), (.004, -.030, .050)):
            img = mix(img, rgb('5b7de6'), AA(F, q - np.hypot(X - c[0] - dx, Y - c[1] - dy) + jit, 16) * powder(F, -.30, .22, 113, 9))
    return finish(img, F, .09), dv


def paint_machaon(W, F, fore, under):
    X, Y, r, e = F['X'], F['Y'], F['r'], F['edge']; jit = .0012 * F['scale']
    dv = smin_all(vein_d(F, .0050 if not under else .0036, .0075 if not under else .0045), .004); in_m, bow = margin_cells(W, F)
    img = mix(flat(X, 'f2cf3e' if not under else 'f4dd7c'), rgb('fbe88a'), .45 + .45 * fbm(X, Y, 5, 121))
    blk = mix(flat(X, '14110f'), rgb('2a241c'), .5 + .5 * fbm(X, Y, 16, 122))
    base = .275 - r + .02 * vnoise(X, Y, 14, 123) if fore else .10 - r
    img = mix(img, blk, AA(F, base, 10)); img = mix(img, rgb('d8bd4e'), .55 * AA(F, base, 10) * powder(F, .05, .5, 124, 20))
    img = mix(img, blk, AA(F, -dv + jit, 3))
    if fore:
        for c, a, b in (((.392, .285), .070, .026), ((.535, .378), .072, .024)): img = mix(img, blk, AA(F, ellipse(F, c, b, a, .52, 3.) + jit, 3))
        img = mix(img, blk, AA(F, ellipse(F, (.735, .470), .018, .050, .5) + jit, 3))
        img = mix(img, blk, AA(F, np.where(Y > .3 * X + .06, .016 - e, -1), 4))
    wide = .118 if fore else .172
    inner = wide - .020 * bow - e
    img = mix(img, blk, in_m * AA(F, inner + jit, 4) * (.94 if not under else .80))
    if fore: img = mix(img, rgb('d9c04c'), .5 * in_m * AA(F, .018 - np.abs(e - .086), 8) * powder(F, -.1, .35, 125, 16))
    else: img = mix(img, rgb('4f8fe0'), in_m * AA(F, .030 * np.sqrt(bow) - np.abs(e - .112), 8) * AA(F, dv - .006, 6) * powder(F, -.45, .1, 126, 12))
    size = .017 if fore else .023       # yellow lunules, one per cell
    lun = np.minimum(size * np.clip(bow * 1.6 - .5, 0, 1) - np.abs(e - (.034 if fore else .038) - .010 * bow), dv - .003)
    if not fore: lun = np.where(np.hypot(X - .05, Y + .03) > .86, -1, lun)       # the tails stay black
    img = mix(img, rgb('f7dc5a'), in_m * AA(F, lun + jit, 3))
    if not fore:
        img = ocellus(img, F, (.262, -.590), [(.066, '14110f', 0, .010, 1.), (.052, '5a86d8', 0, .014, 1.), (.045, 'd5401a', 0, -.002, 1.)], jit)
        if under:
            for c in ((.50, -.27), (.47, -.385)): img = mix(img, rgb('dc8433'), .8 * AA(F, ellipse(F, c, .034, .022, -.7) + jit, 10))
    return finish(img, F, .08), dv


def paint_morpho(W, F, fore, under):
    X, Y, r, e = F['X'], F['Y'], F['r'], F['edge']; jit = .0014 * F['scale']
    dv = smin_all(vein_d(F, .0026, .0030), .003); in_m, bow = margin_cells(W, F)
    if under:
        img = mix(flat(X, '5d4028'), rgb('8a6440'), .5 + .5 * fbm(X, Y, 5, 131)); img = mix(img, rgb('3c2919'), .7 * AA(F, -dv + .001, 5))
        for R0, w, col in ((.30, .012, 'cdb085'), (.52, .010, 'cdb085'), (.335, .006, '35220f')): img = mix(img, rgb(col), .6 * AA(F, w - np.abs(r - R0 - .035 * vnoise(X, Y, 8, 132)), 8))
        img = mix(img, rgb('c9ab80'), .75 * in_m * AA(F, .006 - np.abs(e - .050), 5)); img = mix(img, rgb('a98a62'), .65 * in_m * AA(F, .005 - np.abs(e - .026), 5))
        spots = [((.700, .395), .050), ((.715, .175), .056), ((.665, .055), .048)] if fore else [((.560, -.150), .060), ((.520, -.390), .056), ((.435, -.510), .052), ((.330, -.560), .042)]
        for c, R in spots: img = ocellus(img, F, c, [(R, 'e2c88e', 0, 0, 1), (R * .84, '1c120c', 0, 0, 1), (R * .50, '8a3f1c', 0, 0, 1), (R * .30, '14100e', 0, 0, 1), (R * .16, 'f4f6ff', -R * .1, R * .12, 1)], jit)
        return finish(img, F, .09), dv
    sheen = .5 + .5 * fbm(F['th'] * 5, r * 2, 3, 133)
    img = mix(flat(X, '0b46c4'), rgb('2f9dff'), .25 + .65 * sheen * sstep(.05, .45, r)); img = mix(img, rgb('7fd0ff'), .30 * sstep(.35, .62, r) * sstep(.95, .70, r) * F['scale2'])
    img = mix(img, rgb('08276e'), .75 * sstep(.20, .03, r)); img = mix(img, rgb('0a2f8c'), .65 * AA(F, -dv + .001, 5))
    band = (.060 if fore else .052) + .012 * vnoise(X, Y, 10, 134) - .012 * bow
    if fore: band = band + .150 * sstep(.62, .98, X * .80 + Y * .62)
    blk = mix(flat(X, '0b0a0f'), rgb('1a1820'), F['scale2'])
    img = mix(img, blk, in_m * AA(F, band - e + jit, 9))
    if fore: img = mix(img, blk, AA(F, np.where(Y > .3 * X + .06, .020 + .03 * sstep(.4, .9, X) - e, -1) + jit, 6))
    dots = edge_dots(W, F, None, [(.024, .0085, (.5,))], 31 + fore) + jit
    img = mix(img, rgb('e8f2ff'), .9 * AA(F, dots, 3))
    if fore:
        for c, q in (((.800, .455), .017), ((.848, .385), .013)): img = mix(img, rgb('f2f7ff'), AA(F, ellipse(F, c, q, q * .75, .4) + jit, 3))
    return finish(img, F, .10), dv


def paint_brimstone(W, F, fore, under):
    X, Y, r, e = F['X'], F['Y'], F['r'], F['edge']; jit = .001 * F['scale']
    dv = smin_all(vein_d(F, .0030, .0022), .003); in_m, bow = margin_cells(W, F)
    a, b = ('eedf2c', 'fbf27a') if not under else ('cfd86e', 'e9edab')
    img = mix(flat(X, a), rgb(b), .45 + .45 * fbm(F['th'] * 6, r * 2, 4, 141)); img = mix(img, rgb('b9c636'), (.50 if not under else .35) * sstep(.34, .02, r))
    img = mix(img, rgb('c5bd2a' if not under else 'aab860'), .55 * AA(F, -dv + .001, 6))
    img = mix(img, rgb('d9e36a' if not under else 'c3cf7c'), .40 * in_m * sstep(.11, .0, e))
    img = mix(img, rgb('b2622a'), .85 * AA(F, .0045 - e, 4) * np.maximum(in_m * powder(F, -.5, .2, 142, 18), .5 * (Y > .3 * X + .06) * fore))
    c = (.555, .330) if fore else (.385, -.205)
    img = ocellus(img, F, c, [(.026, 'f0b23a', 0, 0, 1), (.017, 'e2701c' if not under else 'a4562c', 0, 0, 1)], jit)
    return finish(img, F, .07), dv


def paint_apollo(W, F, fore, under):
    X, Y, r, e = F['X'], F['Y'], F['r'], F['edge']; jit = .0018 * F['scale']
    dv = smin_all(vein_d(F, .0028, .0024), .003); in_m, bow = margin_cells(W, F)
    img = mix(flat(X, 'e9e6d8'), rgb('fbfaf2'), .5 + .5 * fbm(X, Y, 5, 151))
    img = mix(img, rgb('8d8a80'), .55 * AA(F, -dv + .001, 5)); img = mix(img, rgb('57534c'), .75 * sstep(.24, .03, r) * powder(F, -.6, .15, 152, 16))
    img = mix(img, rgb('9a9a94'), .80 * in_m * AA(F, (.072 if fore else .040) - e, 14) * (.7 + .3 * F['scale2']))
    img = mix(img, rgb('8b8a84'), .55 * in_m * AA(F, .013 - np.abs(e - .130 + .018 * bow), 12) * powder(F, -.5, .2, 153, 14))
    img = mix(img, rgb('eceadf'), .75 * in_m * AA(F, .010 * bow - np.abs(e - .088), 8) * fore)
    k = lambda c, a, b, an=.5: AA(F, ellipse(F, c, a, b, an, 2.3) + jit + .005 * vnoise(X, Y, 26, 154), 5)
    if fore:
        for c, a, b in (((.335, .245), .036, .044), ((.520, .345), .032, .052), ((.680, .430), .026, .034), ((.715, .345), .022, .026), ((.560, .030), .034, .034)): img = mix(img, rgb('16141a'), k(c, a, b))
    else:
        img = mix(img, rgb('2a272a'), .85 * sstep(.10, .02, np.abs(F['th'] + 1.32) * r) * sstep(.62, .20, r) * powder(F, -.6, 0, 155, 12))
        for c, R in (((.460, -.120), .058), ((.500, -.345), .066)):
            img = ocellus(img, F, c, [(R, '141216', 0, 0, 1.), (R * .78, 'd32a1c', 0, 0, 1.), (R * .34, 'fbf4ea', -R * .06, R * .06, 1.)], jit)
        for c in ((.335, -.560), (.265, -.585)): img = mix(img, rgb('16141a'), k(c, .026, .020, -.9)); img = mix(img, rgb('c8321f'), (1 if under else .3) * k(c, .014, .010, -.9))
        if under:
            for c in ((.150, -.095), (.215, -.170), (.140, -.200)): img = ocellus(img, F, c, [(.036, '1a171a', 0, 0, 1), (.027, 'd2402c', 0, 0, 1)], jit)
    return finish(img, F, .07), dv


polar = lambda R, deg: (.05 + R * math.cos(math.radians(deg)), -.03 + R * math.sin(math.radians(deg)))
HAIR = lambda n, ln, w, head=.18, wing=.16: dict(n=n, len=ln, w=w, head=head, wing=wing)
SPEC['peacock'] = dict(
    paint=paint_peacock,
    fore=Wing((.06, .075),
              [(.045, .075), (.075, .125), (.25, .272), (.50, .437), (.73, .556), (.86, .588), (.945, .560), (.962, .480), (.893, .390), (.868, .29), (.874, .18),
               (.868, .07), (.840, -.04), (.785, -.115), (.69, -.135), (.42, -.078), (.20, .0), (.075, .025)],
              smooth_veins(FORE_VEINS, m1=[(.55, .395), (.75, .437), (.955, .47)], m2=[(.552, .33), (.75, .347), (.88, .335)], c1=[(.47, .208), (.65, .14), (.87, .10)],
                           c2=[(.34, .155), (.55, .045), (.84, -.03)], a1=[(.06, .06), (.30, .04), (.55, -.045), (.77, -.12)]), FORE_MARGIN, .011),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .025), (.22, .045), (.44, .025), (.62, -.055), (.705, -.17), (.700, -.31), (.690, -.42), (.640, -.52), (.600, -.625), (.500, -.655),
               (.385, -.700), (.250, -.690), (.170, -.56), (.115, -.35), (.062, -.13)],
              smooth_veins(HIND_VEINS, m3=[(.365, -.28), (.485, -.45), (.605, -.625)], c1=[(.30, -.33), (.40, -.52), (.49, -.66)], c2=[(.22, -.25), (.29, -.50), (.375, -.70)]), HIND_MARGIN, .014),
    hinge=(.052, .036), turn=dict(fore=8, hind=8), body=dict(
        thorax=(.152, .086, .088), head=(.183, .054), eye=.035, abdomen=(-.100, -.47, .062), antenna=(.46, .0054, .0125, 0.), hair=HAIR(1650, .054, .0040)))
SPEC['machaon'] = dict(
    paint=paint_machaon,
    fore=Wing((.06, .075),
              [(.045, .075), (.08, .130), (.26, .290), (.52, .462), (.76, .588), (.90, .622), (.968, .585), (.968, .49), (.938, .36), (.905, .23), (.868, .10),
               (.832, -.02), (.785, -.100), (.69, -.120), (.43, -.070), (.20, .0), (.075, .025)],
              smooth_veins(FORE_VEINS), FORE_MARGIN, .005),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .025), (.22, .040), (.40, .020), (.55, -.060), (.640, -.18), (.665, -.31), (.650, -.43), polar(.775, -46), polar(.845, -50.6), polar(.93, -52.2),
               polar(1.02, -52.8), polar(1.05, -54.5), polar(1.02, -56.2), polar(.93, -56.8), polar(.845, -58.4), polar(.765, -63), (.315, -.712), (.225, -.665), (.165, -.52), (.115, -.33), (.062, -.13)],
              smooth_veins(HIND_VEINS, m2=[(.385, -.20), (.53, -.35), (.645, -.47)], m3=[(.365, -.28), (.475, -.45), (.56, -.68), polar(1.05, -54.5)],
                           c1=[(.30, -.33), (.36, -.52), polar(.765, -63)], c2=[(.22, -.25), (.27, -.50), (.30, -.71)], a1=[(.05, -.04), (.12, -.25), (.17, -.48), (.215, -.655)]), HIND_MARGIN, .012),
    hinge=(.050, .036), turn=dict(fore=8, hind=6), body=dict(
        thorax=(.150, .082, .086), head=(.180, .052), eye=.036, abdomen=(-.100, -.50, .060), antenna=(.44, .0054, .0130, 0.), hair=HAIR(1500, .042, .0040)))
SPEC['morpho'] = dict(
    paint=paint_morpho,
    fore=Wing((.06, .075),
              [(.045, .075), (.075, .130), (.25, .290), (.50, .462), (.74, .574), (.88, .592), (.962, .545), (.965, .45), (.925, .33), (.897, .20), (.880, .08),
               (.855, -.04), (.805, -.130), (.70, -.160), (.43, -.100), (.20, -.005), (.075, .025)],
              smooth_veins(FORE_VEINS, c2=[(.34, .155), (.55, .035), (.85, -.05)], a1=[(.06, .06), (.30, .03), (.55, -.06), (.78, -.145)]), FORE_MARGIN, .007),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .028), (.22, .050), (.44, .032), (.63, -.055), (.735, -.18), (.765, -.34), (.735, -.50), (.660, -.63), (.540, -.725), (.395, -.770),
               (.255, -.740), (.170, -.59), (.115, -.36), (.062, -.13)],
              smooth_veins(HIND_VEINS, m3=[(.365, -.28), (.49, -.46), (.65, -.64)], c1=[(.30, -.33), (.405, -.54), (.53, -.73)], c2=[(.22, -.25), (.295, -.52), (.385, -.77)],
                           a1=[(.05, -.04), (.12, -.25), (.185, -.52), (.245, -.735)]), HIND_MARGIN, .016),
    hinge=(.046, .032), turn=dict(fore=8, hind=8), body=dict(
        thorax=(.132, .070, .074), head=(.158, .046), eye=.034, abdomen=(-.088, -.42, .048), antenna=(.38, .0046, .0085, 0.), hair=HAIR(1350, .034, .0036)))
SPEC['brimstone'] = dict(
    paint=paint_brimstone,
    fore=Wing((.06, .075),
              [(.045, .075), (.08, .135), (.26, .315), (.52, .475), (.76, .560), (.90, .570), (.975, .560), (.985, .525), (.920, .440), (.893, .33), (.885, .20),
               (.868, .08), (.835, -.03), (.785, -.105), (.69, -.128), (.43, -.075), (.20, .0), (.075, .025)],
              smooth_veins(FORE_VEINS, r1=[(.45, .345), (.60, .45), (.72, .535)], r4=[(.55, .395), (.72, .480), (.88, .560)], r5=[(.70, .470), (.84, .518), (.985, .545)]), FORE_MARGIN, .003),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .025), (.22, .046), (.44, .026), (.62, -.060), (.705, -.18), (.712, -.33), (.690, -.45), (.665, -.555), (.625, -.640), (.545, -.655),
               (.430, -.700), (.300, -.715), (.205, -.62), (.125, -.36), (.062, -.13)],
              smooth_veins(HIND_VEINS, m3=[(.365, -.28), (.49, -.45), (.635, -.632)], c1=[(.30, -.33), (.40, -.52), (.50, -.68)], c2=[(.22, -.25), (.29, -.50), (.38, -.71)]), HIND_MARGIN, .003),
    hinge=(.052, .036), turn=dict(fore=8, hind=8), body=dict(
        thorax=(.150, .084, .088), head=(.180, .052), eye=.036, abdomen=(-.100, -.44, .058), antenna=(.30, .0056, .0105, 0.), hair=HAIR(1900, .060, .0040, .16, .20)))
SPEC['apollo'] = dict(
    paint=paint_apollo,
    fore=Wing((.06, .075),
              [(.045, .075), (.075, .125), (.25, .275), (.50, .440), (.73, .550), (.86, .568), (.945, .525), (.965, .43), (.945, .30), (.905, .17), (.860, .06),
               (.810, -.04), (.745, -.110), (.655, -.128), (.42, -.070), (.20, .0), (.075, .025)],
              FORE_VEINS, FORE_MARGIN, .002),
    hind=Wing((.05, -.03),
              [(.035, -.03), (.09, .025), (.22, .042), (.42, .022), (.59, -.070), (.680, -.20), (.695, -.34), (.650, -.48), (.565, -.590), (.450, -.665), (.330, -.690),
               (.240, -.640), (.165, -.50), (.115, -.32), (.062, -.13)],
              HIND_VEINS, HIND_MARGIN, .005),
    hinge=(.056, .040), turn=dict(fore=7, hind=7), body=dict(
        thorax=(.158, .096, .098), head=(.190, .056), eye=.035, abdomen=(-.105, -.54, .074), antenna=(.32, .0058, .0145, 0.), hair=HAIR(2100, .066, .0042, .17, .18)))


# ------------------------------------------------------------------ images
def make_image(name, arr, srgb=True):
    h, w = arr.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=False, float_buffer=False)
    im.colorspace_settings.name = 'sRGB' if srgb else 'Non-Color'
    a = np.ones((h, w, 4), np.float32); a[..., :3] = arr
    im.pixels.foreach_set(a.ravel()); im.update(); im.pack()
    return im


def wing_atlas(name, sp):
    """2 columns: forewing (top, under) | hindwing (top, under). returns image, normal image, uv(kind, under, pts)"""
    W = dict(fore=sp['fore'], hind=sp['hind'])
    sz = {k: w.hi - w.lo for k, w in W.items()}
    pad = 8
    scale = min((TEX - 3 * pad) / (sz['fore'][0] + sz['hind'][0]), (TEX - 3 * pad) / (2 * max(sz['fore'][1], sz['hind'][1])))
    dims = {k: [int(math.ceil(v * scale / 2) * 2) for v in s] for k, s in sz.items()}
    img = np.zeros((TEX, TEX, 3), np.float32); img[:] = .08
    nor = np.zeros((TEX, TEX, 3), np.float32); nor[:] = (.5, .5, 1)
    org = {}; F = {}
    for k in ('fore', 'hind'):
        w, h = dims[k]; ox = 4 if k == 'fore' else TEX - 4 - w
        F[k] = f = W[k].fields(w, h, scale)
        for under in (0, 1):
            oy = 4 if not under else TEX - 4 - h
            org[k, under] = (ox, oy)
            c, d = sp['paint'](W[k], f, k == 'fore', bool(under))
            img[oy:oy + h, ox:ox + w] = c
            dv = np.minimum.reduce([q for q in f['v'].values()])
            H = 1.9 * np.exp(-(dv / .0065) ** 2) + .16 * f['tile'] + .10 * f['scale'] + .5 * vnoise(f['X'], f['Y'], 22, 9)   # px units
            gy, gx = np.gradient(H)
            n = np.stack([-gx, -gy, np.full_like(gx, 1.)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
            nor[oy:oy + h, ox:ox + w] = n * .5 + .5
    print(name, 'atlas px/unit', round(scale))
    n1 = (nor[::2, ::2] + nor[1::2, ::2] + nor[::2, 1::2] + nor[1::2, 1::2]) / 4

    def uv(k, under, P):
        ox, oy = org[k, under]
        return (np.asarray(P) - W[k].lo) * scale / TEX + np.array([ox, oy]) / TEX
    return make_image(name + '_wing', img), make_image(name + '_wing_n', n1, False), uv


# ------------------------------------------------------------------ mesh builder
class Mesh:
    def __init__(self):
        self.v, self.f, self.uv, self.c, self.n, self.m = [], [], [], [], [], []
        self.k = 0

    def add(self, V, T, UV, C, N, mat=0):
        """V verts, T tris, per-vertex UV / colour / normal"""
        V = np.asarray(V, float); T = np.asarray(T, int)
        self.v.append(V); self.f.append(T + self.k); self.uv.append(np.asarray(UV, float))
        C = np.asarray(C, float); C = np.repeat(C[:, None], 3, 1) if C.ndim == 1 else C
        self.c.append(C); self.n.append(np.asarray(N, float)); self.m.append(np.full(len(T), mat)); self.k += len(V)

    def build(self, name, mats, origin=(0, 0, 0), mirror=False, parent=None):
        V = np.vstack(self.v) - np.asarray(origin); T = np.vstack(self.f); N = np.vstack(self.n)
        o = np.array(origin, float)
        if mirror:
            V[:, 0] *= -1; N[:, 0] *= -1; T = T[:, ::-1]; o[0] *= -1
        flip = np.array([1, -1, 1])
        V = V * flip * S; N = N * flip; T = T[:, ::-1]; o = o * flip * S     # working space is left handed vs blender
        me = bpy.data.meshes.new(name)
        me.from_pydata(V.tolist(), [], T.tolist())
        for m in mats: me.materials.append(m)
        me.polygons.foreach_set('material_index', np.concatenate(self.m).astype(np.int32))
        me.polygons.foreach_set('use_smooth', np.ones(len(T), bool))
        li = T.ravel()
        ul = me.uv_layers.new(name='UVMap'); ul.data.foreach_set('uv', np.vstack(self.uv)[li].astype(np.float32).ravel())
        ca = me.color_attributes.new('COLOR_0', 'FLOAT_COLOR', 'POINT')
        C = np.ones((len(V), 4), np.float32); C[:, :3] = np.vstack(self.c); ca.data.foreach_set('color', C.ravel())
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        me.normals_split_custom_set_from_vertices(N.tolist())
        me.update()
        ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
        ob.location = o
        ob.parent = parent
        return ob, len(T)


def smooth_normals(V, T, weld=True):
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    _, inv = np.unique(np.round(V, 6), axis=0, return_inverse=True) if weld else (0, np.arange(len(V)))
    inv = np.asarray(inv).ravel()
    N = np.zeros((inv.max() + 1, 3))
    for j in range(3): np.add.at(N, inv[T[:, j]], fn)
    N = N[inv]
    return N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]


# ------------------------------------------------------------------ wing mesh
def wing_mesh(W, uv, kind, zoff, rings, dense, sparse, turn):
    """polar fan from the hinge; two skins that meet at the rim (gives a crisp thin edge + own underside UVs)"""
    N = W.N
    a, b = W.tips[0], W.tips[-1]
    idx = []
    for p, q in W.cells():
        k = 2 * max(1, int(round((q - p) / dense / 2)))
        idx += [int(round(p + (q - p) * i / k)) for i in range(k)]
    no = 2 * int(round((N - (b - a)) / sparse / 2))
    idx += [int(i) for i in np.round(b + np.arange(no) * (N - (b - a)) / no).astype(int) % N]
    Prim = W.o[idx]; P = Prim[::2]; m = len(P)
    # vein ridges sampled per vertex
    allv = np.vstack(list(W.V.values()))
    ts = np.linspace(0, 1, rings + 1)[1:] ** .85
    verts2 = [W.base[None]] + [W.base + (P - W.base) * t for t in ts[:-1]] + [Prim]
    Q = np.vstack(verts2)
    R = np.linalg.norm(Q - W.base, axis=1); Rm = R.max()
    dv = np.sqrt(((Q[:, None] - allv[None]) ** 2).sum(-1).min(1))
    fr = np.r_[0, np.repeat(ts[:-1], m), np.ones(2 * m)]
    if kind == 'fore':
        chord = (Q[:, 1] - W.base[1]) * .9 - (Q[:, 0] - W.base[0]) * .28
        z = .030 * np.sin(np.pi * np.clip(R / Rm, 0, 1) ** .9) - .16 * chord ** 2 - .012 * (R / Rm) ** 3
    else:
        z = .022 * np.sin(np.pi * np.clip(R / Rm, 0, 1)) + .012 * (R / Rm) ** 2 - .05 * (Q[:, 0] - .35) ** 2
        z += .05 * .3 ** 2 * (R / Rm < 0)
    z = z - z[0] + .0012 * np.exp(-(dv / .014) ** 2)
    th = .0045 * (1 - fr ** 3)
    T = [(0, 1 + (i + 1) % m, 1 + i) for i in range(m)]
    for r in range(rings - 2):
        o0 = 1 + r * m; o1 = o0 + m
        for i in range(m):
            j = (i + 1) % m
            T += [(o0 + i, o0 + j, o1 + i), (o0 + j, o1 + j, o1 + i)] if (i + r) % 2 else [(o0 + i, o0 + j, o1 + j), (o0 + i, o1 + j, o1 + i)]
    o0 = 1 + (rings - 2) * m; o1 = o0 + m
    for i in range(m):
        j = (i + 1) % m; e = o1 + 2 * i
        T += [(o0 + i, e + 1, e), (o0 + i, o0 + j, e + 1), (o0 + j, o1 + 2 * j, e + 1)]
    T = np.array(T)
    M = Mesh()
    ca, sa = math.cos(turn), math.sin(turn)
    Qr = np.c_[(Q[:, 0] - W.base[0]) * ca - (Q[:, 1] - W.base[1]) * sa, (Q[:, 0] - W.base[0]) * sa + (Q[:, 1] - W.base[1]) * ca] + W.base
    ao = .62 + .38 * sstep(.02, .22, R)
    for under in (0, 1):
        V = np.c_[Qr, z + zoff + (th if not under else -th)]
        t = T if not under else T[:, ::-1]
        n = smooth_normals(V, t, False)
        if (n[:, 2].mean() < 0) != bool(under): t = t[:, ::-1]; n = -n
        M.add(V, t, uv(kind, under, Q), ao, n)
    return M


# ------------------------------------------------------------------ body
TILE = dict(thorax=(0, 0, 512, 512), abdomen=(512, 0, 512, 512), head=(0, 512, 512, 256), hair=(0, 768, 512, 256),
            leg=(512, 512, 256, 256), ant=(768, 512, 256, 256), eye=(512, 768, 512, 256))


def tuv(tile, u, v):
    x, y, w, h = TILE[tile]
    return np.stack([(x + 3 + np.asarray(u) * (w - 6)) / BTEX, (y + 3 + np.asarray(v) * (h - 6)) / BTEX], -1)


class Lathe:
    """rings along +y(front)->back. prof: rows (y, rx, rz, zc)."""

    def __init__(self, prof):
        self.p = np.array(prof, float); self.t = np.linspace(0, 1, len(self.p))

    def pos(self, u, v):
        y, rx, rz, zc = [np.interp(v, self.t, self.p[:, j]) for j in range(4)]
        a = 2 * np.pi * np.asarray(u)                 # u=0 belly, .25 left(+x), .5 back(dorsal)
        return np.stack([rx * np.sin(a), y, zc - rz * np.cos(a)], -1)

    def nrm(self, u, v):
        e = 1e-3
        du = self.pos(u + e, v) - self.pos(u - e, v); v0 = np.clip(v - .02, 0, 1); v1 = np.clip(v + .02, 0, 1)
        n = np.cross(self.pos(u, v1) - self.pos(u, v0), du)
        n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
        c = self.pos(u, v) - np.stack([0 * v, np.interp(v, self.t, self.p[:, 0]), np.interp(v, self.t, self.p[:, 3])], -1)
        s = np.sign((n * c).sum(-1, keepdims=True)); s[s == 0] = 1
        return n * s

    def mesh(self, M, tile, sides, aof=None, mat=0):
        nr = len(self.p)
        U, V = np.meshgrid(np.linspace(0, 1, sides + 1), self.t)
        P = self.pos(U, V).reshape(-1, 3); w = sides + 1
        T = []
        for r in range(nr - 1):
            for i in range(sides):
                a, b, c, d = r * w + i, r * w + i + 1, (r + 1) * w + i, (r + 1) * w + i + 1
                if self.p[r, 1] > 1e-6: T.append((a, b, c))
                if self.p[r + 1, 1] > 1e-6: T.append((b, d, c))
        T = np.array(T); n = smooth_normals(P, T)
        cen = np.array([0, self.p[:, 0].mean(), self.p[:, 3].mean()])
        if ((P - cen) * n).sum() < 0: T = T[:, ::-1]; n = -n
        ao = .60 + .40 * (n[:, 2] * .5 + .5) ** .8
        if aof is not None: ao = ao * aof(P)
        M.add(P, T, tuv(tile, U.ravel(), V.ravel()), ao, n, mat)


def ellipsoid(c, r, n=12, front=None):
    t = np.linspace(0, np.pi, n)
    return Lathe([(c[1] + r[1] * np.cos(a), max(r[0] * np.sin(a), 0), max(r[2] * np.sin(a), 0), c[2]) for a in t])


def tube(M, path, rad, sides, tile, ucol, v0=0., v1=1., ao=1., mat=0, cap=True):
    P = np.asarray(path, float); n = len(P); rad = np.broadcast_to(rad, n)
    tan = np.gradient(P, axis=0); tan /= np.linalg.norm(tan, axis=1)[:, None]
    ref = np.array([0, 0, 1.]) if abs(tan[0][2]) < .9 else np.array([1., 0, 0])
    Vs, Ns = [], []
    for i in range(n):
        s = np.cross(tan[i], ref); s /= np.linalg.norm(s); t = np.cross(s, tan[i]); ref = t
        a = np.arange(sides + 1) / sides * 2 * np.pi
        d = np.cos(a)[:, None] * s + np.sin(a)[:, None] * t
        Vs.append(P[i] + d * rad[i]); Ns.append(d)
    V = np.vstack(Vs); N = np.vstack(Ns); w = sides + 1; T = []
    for r in range(n - 1):
        for i in range(sides):
            a, b, c, d = r * w + i, r * w + i + 1, (r + 1) * w + i, (r + 1) * w + i + 1
            T += [(a, b, c), (b, d, c)]
    if cap: T += [((n - 1) * w, (n - 1) * w + i, (n - 1) * w + i + 1) for i in range(1, sides - 1)]
    T = np.array(T); fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    if (fn * N[T[:, 0]]).sum() < 0: T = T[:, ::-1]
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; L /= L[-1]
    A = np.tile(np.arange(w) / sides, n)
    M.add(V, T, tuv(tile, ucol + A * .1, v0 + (v1 - v0) * np.repeat(L, w)), np.full(len(V), ao), N, mat)


def hairs(M, P, N, D, L, W, tint, rng, roots=.62):
    """each hair = one tapered triangle seen from both sides, both lit with the skin normal (no black backfaces)"""
    k = len(P)
    D = D / np.linalg.norm(D, axis=1)[:, None]
    side = np.cross(D, N + rng.normal(0, .5, N.shape)); side /= np.maximum(np.linalg.norm(side, axis=1), 1e-6)[:, None]
    A = P - side * W[:, None] / 2 - N * .004; B = P + side * W[:, None] / 2 - N * .004; C = P + D * L[:, None]
    V = np.stack([A, B, C], 1).reshape(-1, 3); i = np.arange(k) * 3
    nn = N * .8 + D * .35
    NN = np.repeat(nn, 3, 0); uv = tuv('hair', np.repeat((tint + .5) / 8, 3), np.tile([.03, .03, .97], k))
    ao = np.tile([roots, roots, 1.0], k) * np.repeat(.72 + .28 * (N[:, 2] * .5 + .5), 3)
    for f in ([0, 1, 2], [2, 1, 0]):
        M.add(V, i[:, None] + np.array(f), uv, ao, NN)


def body_texture(name, L):
    rng = np.random.default_rng(3)
    img = np.zeros((BTEX, BTEX, 3), np.float32)
    PAL = dict(
        monarch=dict(skin='17110f', skin2='2b211c', leg='1a1412', leg2='3a2c24', ant='17100e', club='0e0a09', clubtip='4a2a14', eye='120c0b', eye2='4a342a',
                     hair=['1c1513', '2c221e', '120e0d', '3a2d27', '241a17', 'e9dfd0', '4a382e', '1a1412']),
        admiral=dict(skin='17110f', skin2='33241b', leg='2a1d15', leg2='8a6a4a', ant='15100f', club='0d0a0a', clubtip='6b3513', eye='4a1408', eye2='b04a1e',
                     hair=['2b1f19', '3c2c22', '1b1412', '4d392b', '241a16', '5d4735', '2f2925', '382a24']),
        skipper=dict(skin='4a2f12', skin2='8a5e24', leg='b57826', leg2='e0a850', ant='3a2410', club='c96a16', clubtip='f0932a', eye='16141f', eye2='4a4a66',
                     hair=['b98434', 'd9a850', '7a4f1c', 'e8c67c', '94662a', '4e3214', 'c69440', 'a87630']),
        peacock=dict(skin='1a120f', skin2='3a2318', leg='3a2a20', leg2='7a6450', ant='1a1310', club='100c0a', clubtip='c98a3a', eye='140f0e', eye2='54463c',
                     hair=['4a2a1a', '63371f', '2c1c14', '7a4a2c', '3a241a', '8a5c3a', '54301e', '402619']),
        machaon=dict(skin='17130e', skin2='3a3018', leg='1c1712', leg2='4a4028', ant='14100d', club='0e0b0a', clubtip='6a5020', eye='17130f', eye2='4c4434',
                     hair=['2a2216', 'd8bc50', '1c1710', 'e8d27a', '3a3018', 'f0de94', 'b89a3c', '241d14']),
        morpho=dict(skin='100d0f', skin2='241e22', leg='1a1412', leg2='4a3828', ant='14100f', club='0f0b0a', clubtip='5a3018', eye='1a100c', eye2='6a4a34',
                     hair=['1c1618', '2a2226', '120e10', '3a2f30', '231c20', '4a3a34', '2c2428', '181214']),
        brimstone=dict(skin='33302a', skin2='6a6654', leg='b98a72', leg2='e2bca4', ant='a8584a', club='8e4438', clubtip='c8745a', eye='2a3018', eye2='7a8450',
                     hair=['e8e6d2', 'f6f4e6', 'c8c6ac', 'ffffff', 'd8d6be', 'eee6a0', 'e0ddc6', 'f0eeda']),
        apollo=dict(skin='1c1a1a', skin2='4a4642', leg='c8a868', leg2='ecd8a4', ant='d8d4c8', club='161416', clubtip='2a2626', eye='161214', eye2='5a5254',
                     hair=['8a857c', 'b8b2a6', '55504a', 'd6d0c2', '6e6962', 'e6e0d2', 'a09a8e', '7c766c']))[name]
    c = {k: (rgb(v) if isinstance(v, str) else [rgb(x) for x in v]) for k, v in PAL.items()}

    def grid(tile):
        x, y, w, h = TILE[tile]
        U, V = np.meshgrid((np.arange(w) + .5 - 3) / (w - 6), (np.arange(h) + .5 - 3) / (h - 6))
        return np.clip(U, 0, 1).astype(np.float32), np.clip(V, 0, 1).astype(np.float32)

    def put(tile, a):
        x, y, w, h = TILE[tile]; img[y:y + h, x:x + w] = np.clip(a, 0, 1)
    for tile in ('thorax', 'abdomen', 'head'):
        U, V = grid(tile); P = L[tile].pos(U, V).astype(np.float32); X, Y, Z = P[..., 0], P[..., 1], P[..., 2]
        fur = fbm(U * 26, V * 3, 3, 71, 3)
        a = mix(np.broadcast_to(c['skin'], U.shape + (3,)), c['skin2'], np.clip(.45 + .7 * fur, 0, 1))
        side = np.abs(np.sin(2 * np.pi * U)); dors = -np.cos(2 * np.pi * U)
        if tile == 'abdomen':
            sg = V * 8.5; q = sg - np.floor(sg)
            joint = np.exp(-((q - .5) / .5 - 1) ** 2 / .02) + np.exp(-((q - .5) / .5 + 1) ** 2 / .02)
            a = a * (1 - .32 * joint)[..., None]
            if name == 'skipper':
                band = sstep(.62, .92, q)
                a = mix(a, rgb('d8ac58'), .75 * band * (.6 + .4 * fur))
                chk = sstep(.36, .20, np.hypot((q - .45) * .9, (side - .95) * 1.7) + .10 * fur) * (dors < .55)
                a = mix(a, rgb('f0d894'), .85 * chk); a = mix(a, rgb('dcb468'), .7 * sstep(-.35, -.9, dors + .2 * fur))
            if name == 'admiral':
                a = mix(a, rgb('7a5a3c'), .5 * sstep(.75, .98, q)); a = mix(a, rgb('8f7d68'), .75 * sstep(-.35, -.85, dors))
            if name == 'machaon':          # yellow flanks, black back
                a = mix(a, rgb('e6cb58'), .92 * sstep(.15, -.15, dors + .12 * fur)); a = mix(a, rgb('17130e'), .8 * sstep(.05, .02, np.abs(dors + .55)))
            if name in ('brimstone', 'apollo'): a = mix(a, rgb('ece8a8' if name == 'brimstone' else 'c8c2b4'), .65 * sstep(.2, -.6, dors + .3 * fur)); a = mix(a, rgb('d8d2c2'), .4 * sstep(.75, .98, q))
            if name == 'peacock': a = mix(a, rgb('6a4630'), .5 * sstep(.75, .98, q))
            if name == 'monarch':
                a = mix(a, rgb('5a4a40'), .5 * sstep(.8, 1., q))
                for su in (.19, .81):
                    a = mix(a, rgb('efe6d8'), sstep(.055, .035, np.hypot((U - su) * 1.1, (q - .5) * .11)) * (V < .93))
        if name == 'monarch' and tile != 'abdomen':
            # bilateral white dots, blue-noise-ish in 3D
            pts = []; size = .0115 if tile == 'thorax' else .0085; sep = .037 if tile == 'thorax' else .026
            for _ in range(4000):
                u, v = rng.uniform(.03, .47), rng.uniform(.06, .94)
                p = L[tile].pos(np.array(u), np.array(v))
                if u > .38 and tile == 'thorax' and rng.random() < .8: continue
                if p[0] < .008: continue
                if all(np.linalg.norm(p - o) > sep for o, _ in pts): pts.append((p, rng.uniform(.75, 1.2)))
            for p, k in pts:
                d = np.sqrt((np.abs(X) - p[0]) ** 2 + (Y - p[1]) ** 2 + (Z - p[2]) ** 2)
                a = mix(a, rgb('fbf5ea'), sstep(size * k * 1.12, size * k * .86, d))
        if name == 'skipper' and tile == 'head': a = mix(a, rgb('d2a450'), .5 * sstep(-.2, .4, fur))
        put(tile, a)
    U, V = grid('hair'); col = np.stack(c['hair'])[np.clip((U * 8).astype(int), 0, 7)]
    put('hair', col * (.50 + .75 * V)[..., None])
    U, V = grid('leg')
    a = mix(np.broadcast_to(c['leg'], U.shape + (3,)), c['leg2'], np.clip(.25 + .5 * vnoise(U * 40, V * 60, 1, 5) + .5 * sstep(.5, 1, V), 0, 1))
    if name == 'monarch': a = mix(a, rgb('d8cfc2'), .8 * sstep(.022, .012, np.abs(V - .34)))
    put('leg', a)
    U, V = grid('ant')
    a = np.broadcast_to(c['ant'], U.shape + (3,)) * (1 + .5 * (np.sin(V * 230) > .7))[..., None]
    if name == 'skipper': a = mix(a, rgb('d9a850'), .75 * (np.sin(V * 150) > .2) * (V < .8))
    a = mix(a, c['club'], sstep(.78, .84, V)); a = mix(a, c['clubtip'], sstep(.93, .985, V)); put('ant', a)
    U, V = grid('eye')
    hx = U * 46; hy = V * 30; hx = hx + .5 * (np.floor(hy) % 2)
    fac = np.hypot(hx - np.floor(hx) - .5, hy - np.floor(hy) - .5)
    a = mix(np.broadcast_to(c['eye'], U.shape + (3,)), c['eye2'], .55 * sstep(.6, .1, fac) * (.35 + .65 * sstep(-.2, 1, -np.cos(2 * np.pi * U))))
    if name == 'skipper': a = mix(a, rgb('6a5a3a'), .0 * U)
    put('eye', a)
    return make_image(name + '_body', img)


def build_body(name, sp, wmat_unused=None):
    B = sp['body']; rng = np.random.default_rng(17)
    tl, trx, trz = B['thorax']; hy, hr = B['head']; a0, a1, ar = B['abdomen']
    # thorax : three merged humps (pro / meso / metathorax)
    v = np.linspace(0, 1, 13); prof = []
    for t in v:
        y = tl - t * (tl * 1.92)
        w = math.sin(math.pi * min(max(t * .97 + .015, 0), 1)) ** .55
        hump = 1 + .07 * math.sin(t * 9.5 - 1.2)
        prof.append((y, trx * w * hump, trz * w * (1 + .06 * math.sin(t * 7 - .5)), .012 * math.sin(math.pi * t)))
    prof[0] = (prof[0][0], 0, 0, prof[0][3]); prof[-1] = (prof[-1][0], 0, 0, prof[-1][3])
    thorax = Lathe(prof)
    # abdomen : 8 overlapping segments, gently drooping
    prof = [(a0 + .05, 0, 0, .0)]
    nseg = 8
    for i in range(nseg * 3 + 1):
        t = i / (nseg * 3); q = i % 3
        env = (.74 + .26 * math.sin(math.pi * min(t * 1.25 + .12, 1) ** .9)) if t < .7 else 1
        env = np.interp(t, [0, .12, .4, .7, .88, 1], [.70, .90, 1., .84, .56, .20])
        bul = [.93, 1.03, 1.05][q]
        prof.append((a0 + (a1 - a0) * t, ar * env * bul, ar * 1.04 * env * bul, -.004 - .055 * t ** 1.7))
    prof.append((a1 - .012, 0, 0, prof[-1][3]))
    abdomen = Lathe(prof)
    head = ellipsoid((0, hy, .004), (hr * 1.05, hr * .92, hr), 10)
    L = dict(thorax=thorax, abdomen=abdomen, head=head)
    img = body_texture(name, L)
    # materials
    def mat(nm, rough, spec=.5, coat=0):
        m = bpy.data.materials.new(nm); m.use_nodes = True; nt = m.node_tree
        b = nt.nodes['Principled BSDF']; t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
        nt.links.new(t.outputs[0], b.inputs['Base Color'])
        b.inputs['Roughness'].default_value = rough
        m.use_backface_culling = True
        return m
    mats = [mat('body_' + name, .72), mat('body_eye_' + name, .14)]
    M = Mesh()
    neck = lambda P: .62 + .38 * sstep(.0, .06, np.abs(P[:, 1] - (tl - .012)))
    waist = lambda P: (.62 + .38 * sstep(.0, .07, np.abs(P[:, 1] - a0)))
    thorax.mesh(M, 'thorax', 16, lambda P: neck(P) * waist(P)); abdomen.mesh(M, 'abdomen', 14, waist); head.mesh(M, 'head', 14, neck)
    # eyes
    er = B['eye']; ey = hy + hr * .18
    for sx in (1, -1):
        c = np.array([sx * hr * .86, ey, hr * .16])
        E = ellipsoid((0, 0, 0), (er * .80, er * .98, er * 1.08), 9)
        m = Mesh(); E.mesh(m, 'eye', 12, None)
        yaw = -sx * .35; R = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
        M.add(m.v[0] @ R.T + c, m.f[0], m.uv[0], np.clip(m.c[0] * 1.15, 0, 1), m.n[0] @ R.T, 1)
    # palps + curled proboscis
    for sx in (1, -1):
        p = np.array([[sx * .010, hy + hr * .55, -hr * .55], [sx * .014, hy + hr * 1.15, -hr * .35], [sx * .013, hy + hr * 1.55, .05 * hr], [sx * .010, hy + hr * 1.75, .30 * hr]])
        tube(M, p, np.array([.009, .0125, .009, .002]) * (hr / .05) ** .6, 7, 'leg', .3, .0, .3, .9)
    th = np.linspace(0, 2 * math.pi * 2.1, 30); r0 = hr * .52
    rr = r0 * (1 - th / th[-1] * .78); cy, cz = hy + hr * .95, -hr * 1.12
    start = np.array([[0, hy + hr * .55, -hr * .55]])
    sp_ = np.stack([0 * th, cy - rr * np.cos(th) * 1.0, cz + rr * np.sin(th)], 1)
    tube(M, np.vstack([start, sp_]), np.linspace(.0052, .0024, 31) * (hr / .05), 4, 'ant', .3, .1, .6, .9)
    # fuzz
    H = B['hair']; ntot = H['n']; nh = int(ntot * H['head']); nw = int(ntot * H['wing']); na = int(ntot * .13); nt_ = ntot - nh - nw - na
    back = np.array([0, -1., 0])
    def tints(k, pal): return rng.choice(8, k, p=np.array(pal) / sum(pal))
    PALT = dict(monarch=[4, 3, 4, 2, 3, .35, 1.2, 3], admiral=[3, 3, 2, 2.2, 2, 1, 2, 2], skipper=[4, 3.4, 1.2, 2.0, 1.6, .5, 3, 2], machaon=[4, 1.2, 4, .8, 3, .6, 1.2, 3]).get(name, [3, 3, 2, 2, 2, 1.5, 2, 2])
    def scatter(Lt, k, v0, v1, ulo=0, uhi=1, pw=1):
        u = rng.uniform(ulo, uhi, k); v = v0 + (v1 - v0) * rng.random(k) ** pw
        return Lt.pos(u, v), Lt.nrm(u, v), u, v
    P, N, u, v = scatter(thorax, nt_, .04, .93)
    D = N * rng.uniform(.18, .55, (nt_, 1)) + back * rng.uniform(.5, 1., (nt_, 1)) + rng.normal(0, .13, (nt_, 3))
    ln = H['len'] * rng.uniform(.55, 1.25, nt_) * (.75 + .5 * v)
    hairs(M, P, N, D, ln, H['w'] * rng.uniform(.8, 1.4, nt_), tints(nt_, PALT), rng)
    P, N, u, v = scatter(head, nh, .10, .93)
    keep = ~((np.abs(P[:, 0]) > hr * .50) & (np.abs(P[:, 1] - ey) < er * .95) & (np.abs(P[:, 2] - hr * .16) < er)); P, N = P[keep], N[keep]; k = len(P)
    D = N * .55 + np.array([0, .35, .55]) + rng.normal(0, .20, (k, 3))
    hairs(M, P, N, D, H['len'] * .72 * rng.uniform(.5, 1.2, k), H['w'] * .8 * rng.uniform(.7, 1.2, k), tints(k, PALT), rng)
    # long silky hairs lying over the wing roots: hide the hinge in any flap pose
    k = nw; sx = rng.choice([-1, 1], k); u = np.where(sx > 0, rng.uniform(.27, .42, k), 1 - rng.uniform(.27, .42, k)); v = rng.uniform(.25, .80, k)
    P, N = thorax.pos(u, v), thorax.nrm(u, v)
    D = np.stack([sx * 1.0, rng.uniform(-1.1, .0, k), rng.uniform(.05, .45, k)], 1) + rng.normal(0, .12, (k, 3))
    hairs(M, P, N, D, H['len'] * rng.uniform(.9, 1.6, k), H['w'] * rng.uniform(.9, 1.3, k), tints(k, PALT), rng)
    P, N, u, v = scatter(abdomen, na, .03, .96, pw=1.3 if name != 'skipper' else 1)
    D = N * .28 + back + rng.normal(0, .12, (na, 3))
    hairs(M, P, N, D, H['len'] * rng.uniform(.5, .95, na), H['w'] * rng.uniform(.8, 1.2, na), tints(na, PALT), rng, .8)
    # antennae
    AL, r0, r1, hook = B['antenna']; ants = {}
    base = np.array([hr * .30, hy + hr * .55, hr * .78])
    dirv = np.array([.50, .80, .34]) if name != 'skipper' else np.array([.62, .70, .42]); dirv /= np.linalg.norm(dirv)
    t = np.r_[np.linspace(0, .76, 7), .82, .87, .92, .965, 1.0]
    pth = base + dirv * (t * AL)[:, None] + np.array([.10, .02, -.12]) * (t ** 2 * AL)[:, None] + np.array([0, 0, .16]) * (np.sin(np.pi * t) * AL)[:, None] * .5
    if hook: pth += np.array([.55, -.35, .25]) * (np.clip(t - .84, 0, 1) ** 1.5 * AL * hook * 3.2)[:, None]
    rad = np.interp(t, [0, .03, .06, .76, .84, .93, .975, 1], [r0 * 2, r0 * 1.7, r0, r0 * .92, r1 * .62, r1, r1 * .85, r1 * .30])
    A = Mesh(); tube(A, pth, rad, 6, 'ant', .3, 0, 1, .95)
    # legs
    G = Mesh(); k = trz / .082; kx = trx / .078
    gz = FOOT_Z
    LEGS = [[(.035 * kx, .085 * k, -.055 * k), (.165, .165, -.085), (.225, .235, -.275), (.262, .315, gz)],
            [(.042 * kx, .010, -.062 * k), (.205, .045, -.060), (.300, .030, -.275), (.375, .025, gz)],
            [(.036 * kx, -.065 * k, -.055 * k), (.170, -.150, -.050), (.262, -.270, -.275), (.310, -.360, gz)]]
    for lg in LEGS:
        c, kn, an, ft = [np.array(p, float) for p in lg]
        rf = .0125 * (1 + .25 * (kx - 1)); tr = .0052; ft[2] = gz + tr * .95
        an2 = an.copy(); mid = ft * .55 + an * .45; mid[2] = gz + tr * 1.4
        f = lambda a, b, t: a + (b - a) * t
        path = [c, f(c, kn, .10), f(c, kn, .5), f(c, kn, .92), kn, f(kn, an, .06), f(kn, an, .5), f(kn, an, .95), an, f(an, mid, .15), mid, ft]
        rad = [rf * 1.3, rf * .8, rf * 1.08, rf * .72, rf * .70, rf * .52, rf * .60, rf * .50, rf * .66, tr, tr * .9, tr * .95]
        for sx in (1, -1):
            tube(G, np.array(path) * [sx, 1, 1], np.array(rad), 5, 'leg', .4, 0, 1, .9)
            for e in (-1, 1):       # tibial spurs, tarsal claws
                o = an * [sx, 1, 1]; d = (ft - kn) * [sx, 1, 1]; d /= np.linalg.norm(d); w = np.array([-d[1], d[0], 0]) * e
                tube(G, [o, o + d * .03 + w * .012], [.0035, .0008], 3, 'leg', .4, .8, 1, .9, cap=False)
    fz = min(v[:, 2].min() for v in G.v)
    for v in G.v: v[:, 2] += np.where(v[:, 2] < gz + .03, gz - fz, 0)
    return mats, M, A, base, G


def wing_material(name, img, nor):
    m = bpy.data.materials.new('wing_' + name); m.use_nodes = True; nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img; nt.links.new(t.outputs[0], b.inputs['Base Color'])
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = nor; k = nt.nodes.new('ShaderNodeNormalMap'); k.inputs[0].default_value = .8
    nt.links.new(n.outputs[0], k.inputs[1]); nt.links.new(k.outputs[0], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .78 if name != 'admiral' else .62
    m.use_backface_culling = True
    return m


def build(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sp = SPEC[name]
    root = bpy.data.objects.new('butterfly', None); bpy.context.collection.objects.link(root)
    img, nor, uv = wing_atlas(name, sp)
    wm = wing_material(name, img, nor)
    mats, M, A, abase, G = build_body(name, sp)
    tris = {}
    _, tris['body'] = M.build('body', mats, parent=root)
    hx, hz = sp['hinge']
    for kind, tag, zo, rings in (('fore', 'f', hz, 7), ('hind', 'h', hz - .014, 7)):
        W = sp[kind]
        m = wing_mesh(W, uv, kind, zo, rings, 13 if name != 'admiral' else 10, 17, -math.radians(sp['turn'][kind]))
        org = (hx, W.base[1], zo)
        for side in ('l', 'r'):
            _, tris[f'wing_{tag}{side}'] = m.build(f'wing_{tag}{side}', [wm], org, side == 'r', root)
    for side in ('l', 'r'): _, tris['antenna_' + side] = A.build('antenna_' + side, [mats[0]], abase, side == 'r', root)
    _, tris['legs'] = G.build('legs', [mats[0]], parent=root)
    print(name, tris, 'TOTAL', sum(tris.values()))
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'blender', name + '.blend'), compress=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + '.glb'), export_format='GLB', export_yup=True, export_apply=True,
                              export_attributes=True, export_vertex_color='ACTIVE', export_image_format='WEBP', export_image_quality=90,
                              export_lights=False, export_cameras=False, export_animations=False, export_morph=False, export_skins=False)


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    for n in (args or list(SPEC)): build(n)
