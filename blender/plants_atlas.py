"""Painted 2048 plant atlas (numpy only, no external source). Pixel coords: 2048 space, y down.
Hero sprites are painted first, then the LOD cards are composed from those same sprites so that a swap does not pop."""
import numpy as np, math
N = 2048; SS = 2; M = N * SS
SLOTS = dict(
    fernA=(0, 0, 256, 1024), fernB=(256, 0, 512, 1024),
    pinA=(512, 0, 640, 512), pinC=(640, 0, 768, 512), pinB=(768, 0, 896, 512), pinO=(896, 0, 1024, 512),
    broadA=(1024, 0, 1536, 768), broadB=(1536, 0, 2048, 768),
    leafA=(512, 512, 672, 768), leafB=(672, 512, 832, 768), leafC=(832, 512, 1024, 768),
    palm=(512, 768, 768, 1024), leaflet=(768, 768, 848, 1024), clover=(848, 768, 1024, 944), green=(848, 948, 932, 1020), tan=(936, 948, 1020, 1020),
    ivyA=(1024, 768, 1344, 1088), ivyB=(1344, 768, 1664, 1088), ivyC=(1664, 768, 2048, 1152),
    sprigA=(0, 1024, 320, 1424), sprigB=(320, 1024, 640, 1424), lace=(640, 1024, 1024, 1344),
    cap=(1024, 1092, 1664, 1344), gill=(1024, 1348, 1664, 1472),
    umbel=(1664, 1152, 1920, 1408), floret=(1920, 1152, 2048, 1280), floretC=(1920, 1280, 2048, 1408),
    petal=(0, 1428, 192, 2048), pv=(196, 1428, 352, 1584), bell=(196, 1588, 352, 1904), berry=(196, 1908, 352, 2048),
    strap=(356, 1428, 448, 2048), stem=(452, 1428, 544, 2048), wood=(548, 1428, 636, 2048),
    pea=(640, 1344, 832, 1536), lupspike=(640, 1536, 832, 2048), mossS=(832, 1344, 928, 1536), pore=(932, 1348, 1020, 1436), bud=(928, 1440, 1024, 1536),
    mossT=(836, 1540, 1020, 1724), clover3=(832, 1728, 1024, 1920), chead=(832, 1920, 960, 2048), cfl=(960, 1920, 1024, 2048),
    raceme=(1024, 1472, 1216, 2048), bellC=(1216, 1472, 1344, 1600), rays=(1216, 1600, 1344, 1856),
    bushfar=(1344, 1472, 1728, 1856), fernO=(1728, 1408, 1920, 2048), sedge=(1920, 1408, 2048, 1920), mossK=(1216, 1864, 1472, 2044), pban=(1480, 1864, 1680, 2044), zone=(1924, 1924, 2044, 2044))
col = np.zeros((M, M, 3), np.float32); alp = np.zeros((M, M), np.float32)
rng = np.random.default_rng(11)
cl = lambda x, a=0., b=1.: np.clip(x, a, b)
C = lambda *c: np.array(c, np.float32) / 255
def sstep(a, b, x): t = cl((x - a) / (b - a)); return t * t * (3 - 2 * t)

def _vnoise(cells, seed):
    g = np.random.default_rng(seed).random((cells + 1, cells + 1)).astype(np.float32)
    t = np.linspace(0, cells, M, endpoint=False); i = t.astype(int); f = t - i; f = (f * f * (3 - 2 * f)).astype(np.float32)
    a = g[i] * (1 - f)[:, None] + g[i + 1] * f[:, None]
    return a[:, i] * (1 - f)[None] + a[:, i + 1] * f[None]
NOISE = .5 * _vnoise(40, 1) + .3 * _vnoise(120, 2) + .2 * _vnoise(380, 3)
BIG = _vnoise(22, 8); FINE = _vnoise(700, 9)
RIDGE = np.minimum(np.abs(_vnoise(290, 5) - .5), np.abs(_vnoise(350, 6) - .5)) * 2       # thin zero-crossings = vein network

# ------------------------------------------------------------------ layouts shared with the geometry
FERN = dict(A=dict(L=1.90, hw=.38, s0=.17, slots=('pinA', 'pinC'), card='fernA'), B=dict(L=1.70, hw=.27, s0=.13, slots=('pinB',), card='fernB'))
def fern_layout(kind):
    """[(s along frond, length / hw, angle to the horizontal of the frond)], one side"""
    F = FERN[kind]; s = F['s0']; out = []
    while s < .985:
        t = (s - F['s0']) / (1 - F['s0'])
        k = (min(1, .62 + t * 1.9) * (1 - t ** 1.55) ** .95) if kind == 'A' else (min(1, .42 + t * 2.4) * (1 - t ** 2.1) ** .9)
        k = max(k, .045); out.append((s, k, math.radians((12 if kind == 'A' else 8) + (36 if kind == 'A' else 40) * t ** 1.2)))
        s += (.013 + (.040 if kind == 'A' else .034) * k ** .85) / F["L"] * 1.42
    return out
def umbel_layout(seed=4):
    """[(x, y, r)] umbellets on the unit disc"""
    r = np.random.default_rng(seed); out = [(0, 0, .2)]
    for n, q, s, o in ((6, .40, .205, .2), (11, .79, .215, 0)):
        for i in range(n): a = 2 * math.pi * i / n + o + r.uniform(-.09, .09); qq = q * r.uniform(.94, 1.05); out.append((qq * math.cos(a), qq * math.sin(a), s * r.uniform(.9, 1.1)))
    return out

PROF = {
 'ovate': lambda u: np.sin(np.pi * u ** .72) ** .85,
 'lance': lambda u: np.sin(np.pi * u ** .9) ** .9,
 'oblance': lambda u: np.sin(np.pi * u ** 1.5) ** .75,
 'obov': lambda u: np.sin(np.pi * u ** 1.9) ** .62,
 'strap': lambda u: cl((1 - u ** 2.4), 0, 1) ** .9 * cl(.72 + u * 1.5, 0, 1),
 'lobe': lambda u: np.sin(np.pi * np.clip(u * .88 + .12, 0, .9999) ** .75) ** .9,
 'heart': lambda u: cl(np.sin(np.pi * u ** .55), 0, 1) ** .8,
 'acum': lambda u: np.sin(np.pi * u ** .62) ** 1.05 * (1 - .25 * sstep(.6, 1, u)),
}

def over(y0, y1, x0, x1, c, m):
    A = alp[y0:y1, x0:x1]; K = col[y0:y1, x0:x1]; o = m + A * (1 - m)
    K[:] = np.where(o[..., None] > 1e-4, (c * m[..., None] + K * (A * (1 - m))[..., None]) / np.maximum(o, 1e-4)[..., None], K); A[:] = o

def stamp(x, y, ang, L, W, prof='ovate', base=(90, 140, 50), tip=None, vein=(150, 182, 100), nv=0, slope=1.2, vpow=1., vstr=.5, rib=1.4, curve=0.,
          serr=0, serramp=.08, shadow=.35, side=.07, edge=.12, lite=.22, jit=.05, var=.2, hue=.12, ter=0., bulge=.07, notch=0., holes=(), spots=0, clip=None, fibre=0.):
    """leaf shape from (x,y), heading ang (deg, 90 = up the image)"""
    x *= SS; y *= SS; L *= SS; W *= SS
    a = math.radians(ang); dx, dy = math.cos(a), -math.sin(a); nx, ny = -dy, dx
    pad = 6 * SS; R = W / 2 + abs(curve) * L + pad
    xs = [x + dx * t + nx * s for t in (-pad, L + pad) for s in (-R, R)]; ys = [y + dy * t + ny * s for t in (-pad, L + pad) for s in (-R, R)]
    x0, x1, y0, y1 = max(0, int(min(xs))), min(M, int(max(xs)) + 1), max(0, int(min(ys))), min(M, int(max(ys)) + 1)
    if clip: x0, y0, x1, y1 = max(x0, clip[0] * SS), max(y0, clip[1] * SS), min(x1, clip[2] * SS), min(y1, clip[3] * SS)
    if x1 <= x0 or y1 <= y0: return
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); X = X + .5 - x; Y = Y + .5 - y
    u = (X * dx + Y * dy) / L; v = ((X * nx + Y * ny) - curve * L * u * u) / (W / 2); av = np.abs(v); uc = cl(u)
    n = NOISE[y0:y1, x0:x1]; bg = BIG[y0:y1, x0:x1]; fi = FINE[y0:y1, x0:x1]
    w = np.nan_to_num(PROF[prof](np.clip(u, 1e-4, .9999))) * (1 + .05 * (n - .5))
    if serr:
        ph = np.mod(u * serr - av * .5, 1); w = w * (1 - serramp * (1 - ph) * (1 - .6 * uc))
    if notch: w = np.where(u > 1 - notch, np.minimum(w, w * cl(.25 + av * 3 + (1 - u) / notch)), w)
    inside = (u > 0) & (u < 1)
    d = np.where(inside, np.minimum((w - av) * W / 2, (1 - u) * L * 1.2 + 1), -9.)
    for hu, hv, hr in holes:
        q = np.hypot((u - hu) * L, (v - hv) * W / 2) - hr * W / 2 * (.7 + .6 * n); d = np.minimum(d, q)
    m = cl(d + .5)
    b = C(*(base or (90, 90, 90))); jj = (1 + rng.uniform(-jit, jit, 3).astype(np.float32) * np.array([1.2, .7, 1.], np.float32)) * (1 + rng.uniform(-jit, jit)); b = b * jj
    t = C(*(tip or base or (90, 90, 90))) * jj; k = (uc ** 1.4)[..., None]; c = b * (1 - k) + t * k
    h = (bg - .5) * 2 * hue + (n - .5) * hue                                     # hue drift: yellow-green <-> blue-green
    c = c * np.dstack([1 + 1.3 * h, 1 + .3 * h, 1 - .8 * h]) * (1 + var * 2 * (n - .5) + .10 * (fi - .5))[..., None]
    c = c * (1 + side * np.tanh(v * W / 6))[..., None]
    if fibre: c = c * (1 + fibre * np.sin(v * W / (2.2 * SS) + 3 * n))[..., None]
    if ter:
        rg = cl(1 - RIDGE[y0:y1, x0:x1] / .15) * ter * .62 * cl(d / (8 * SS)); c = c * (1 - .35 * rg)[..., None] + C(*vein) * (.35 * rg)[..., None]
    if nv:
        ph = u * nv - av ** vpow * slope; f0 = np.mod(ph, 1); f = np.abs(f0 - .5) * 2; px = W / 2 * abs(slope) + L / nv     # f = 1 on a vein
        cellpx = L / nv / math.sqrt(1 + (slope * vpow * L / nv / (W / 2)) ** 2)
        dist = (1 - f) * .5 * cellpx                                             # px distance to the vein
        c = c * (1 + bulge * np.cos(2 * np.pi * (f0 - .5)) - .11 * vstr * np.exp(-((dist - 2.6 * SS) / (1.8 * SS)) ** 2))[..., None]
        th = (.55 + .35 * (1 - av)) * SS * max(.8, min(1.6, W / SS / 150)); vn = cl(1.2 - dist / th) * vstr * (1 - .35 * av) * cl(d / (3 * SS)); c = c * (1 - vn[..., None]) + C(*vein) * vn[..., None]
    if rib:
        rd = av * W / 2; rw = rib * SS * (1.15 - .85 * uc)
        c = c * (1 - .16 * np.exp(-((rd - rw * 1.7) / (rw * .9 + 1)) ** 2) * inside)[..., None]
        r = cl(1.25 - rd / rw) * min(1, vstr + .3); c = c * (1 - r[..., None]) + C(*vein) * r[..., None]
    c = c * (1 - edge * cl(1 - np.abs(d - 5 * SS) / (5 * SS)))[..., None]
    e = cl(1 - d / (1.6 * SS)) * lite; c = c * (1 - e[..., None]) + np.minimum(C(*vein) * 1.05, 1) * e[..., None]     # thin light edge
    if len(holes):
        for hu, hv, hr in holes:
            q = np.hypot((u - hu) * L, (v - hv) * W / 2) - hr * W / 2 * (.7 + .6 * n); e = cl(1 - q / (4 * SS)) * .75; c = c * (1 - e[..., None]) + C(118, 92, 48) * e[..., None]
    for _ in range(spots):
        su, sv, sr = rng.uniform(.15, .9), rng.uniform(-.6, .6), rng.uniform(2, 5.5) * SS; q = np.hypot((u - su) * L, (v - sv) * W / 2) * (.75 + .5 * fi)
        e = cl(1.4 - q / sr) * .6; c = c * (1 - e[..., None]) + C(134, 112, 56) * e[..., None]; e = np.exp(-((q - sr * 1.7) / (sr * .6)) ** 2) * .22; c = c * (1 - e[..., None]) + C(170, 178, 84) * e[..., None]
    if shadow: col[y0:y1, x0:x1] *= (1 - cl((d + 6 * SS) / (7 * SS)) * shadow * inside * (alp[y0:y1, x0:x1] > 0))[..., None]
    if base is None: return
    over(y0, y1, x0, x1, c, m)

def stroke(pts, w0, w1, c, clip=None, shade=.3):
    pts = np.array(pts, np.float32); n = len(pts) - 1
    for i in range(n):
        p, q = pts[i], pts[i + 1]; ww = w0 + (w1 - w0) * (i + .5) / n; lim = clip or (0, 0, N, N)
        x0, x1 = int((min(p[0], q[0]) - ww) * SS) - 2, int((max(p[0], q[0]) + ww) * SS) + 2; y0, y1 = int((min(p[1], q[1]) - ww) * SS) - 2, int((max(p[1], q[1]) + ww) * SS) + 2
        x0, y0, x1, y1 = max(x0, lim[0] * SS), max(y0, lim[1] * SS), min(x1, lim[2] * SS), min(y1, lim[3] * SS)
        if x1 <= x0 or y1 <= y0: continue
        Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); X = (X + .5) / SS; Y = (Y + .5) / SS; d = q - p; t = cl(((X - p[0]) * d[0] + (Y - p[1]) * d[1]) / max(1e-6, float(d @ d)))
        r = np.hypot(X - p[0] - t * d[0], Y - p[1] - t * d[1]); over(y0, y1, x0, x1, np.broadcast_to(C(*c), (*r.shape, 3)) * (1 - shade * cl(r / max(ww / 2, .1)) ** 2)[..., None], cl((ww / 2 - r) * SS + .5))

def blit(src, ox, oy, ax, ay, bx, by, clip=None, tint=(1, 1, 1), shadow=.3, u0=0., u1=1.):
    """draw sprite src (grows upward): origin = middle of its base, a = vector to the tip, b = half-width vector (px, y down)"""
    s = [int(v * SS) for v in SLOTS[src]]; S = col[s[1]:s[3], s[0]:s[2]]; A = alp[s[1]:s[3], s[0]:s[2]]
    f = max(1, int(min((s[3] - s[1]) / max(1, math.hypot(ax, ay) * SS), (s[2] - s[0]) / max(1, 2 * math.hypot(bx, by) * SS)) + .3))
    H, Wd = A.shape[0] // f * f, A.shape[1] // f * f
    P = (S * A[..., None])[:H, :Wd].reshape(H // f, f, Wd // f, f, 3).mean((1, 3)); Q = A[:H, :Wd].reshape(H // f, f, Wd // f, f).mean((1, 3))
    P = np.pad(P, ((1, 1), (1, 1), (0, 0))); Q = np.pad(Q, 1)
    cs = [(ox + ax * t + bx * k, oy + ay * t + by * k) for t in (0, 1) for k in (-1, 1)]; lim = clip or (0, 0, N, N)
    x0, x1 = max(int(min(c[0] for c in cs)) - 3, lim[0]) * SS, min(int(max(c[0] for c in cs)) + 4, lim[2]) * SS; y0, y1 = max(int(min(c[1] for c in cs)) - 3, lim[1]) * SS, min(int(max(c[1] for c in cs)) + 4, lim[3]) * SS
    if x1 <= x0 or y1 <= y0: return
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); X = (X + .5) / SS - ox; Y = (Y + .5) / SS - oy; det = ax * by - ay * bx
    t = (X * by - Y * bx) / det; k = (ax * Y - ay * X) / det
    def smp(t, k):
        sx = cl((k * .5 + .5) * (Wd // f) + .5, 0, Wd // f + .999); sy = cl((1 - t) * (H // f) + .5, 0, H // f + .999); i, j = sx.astype(int), sy.astype(int); fx, fy = sx - i, sy - j; i1, j1 = np.minimum(i + 1, Wd // f + 1), np.minimum(j + 1, H // f + 1)
        w = [(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy]; q = [Q[j, i], Q[j, i1], Q[j1, i], Q[j1, i1]]; p = [P[j, i], P[j, i1], P[j1, i], P[j1, i1]]
        return sum(a * b for a, b in zip(w, q)), sum(a[..., None] * b for a, b in zip(w, p))
    m, c = smp(t, k); ins = (t > 0) & (t < 1) & (np.abs(k) < 1); m = m * ins
    if shadow:
        o = 3 / max(8., math.hypot(ax, ay)); q = smp(t + o, k)[0] * ((t + o > 0) & (t + o < 1) & (np.abs(k) < 1)); col[y0:y1, x0:x1] *= (1 - shadow * q * (1 - m))[..., None]
    over(y0, y1, x0, x1, c / np.maximum(m, 1e-4)[..., None] * np.array(tint, np.float32), m)
def blita(src, ox, oy, ang, L, hw, **k):
    a = math.radians(ang); c, s = math.cos(a), -math.sin(a); blit(src, ox, oy, c * L, s * L, -s * hw, c * hw, **k)

# ------------------------------------------------------------------ hero sprites
def pinna(name, kind, base, tip, vein, seed):
    s = SLOTS[name]; r = np.random.default_rng(seed); cx = (s[0] + s[2]) / 2; f = lambda t: (cx + 3 * math.sin(t * 3 + seed), s[3] - 1 - t * 504)
    n = 19 if kind == 'lacy' else 15; it = []
    for i in range(n):
        t = .012 + .955 * (i / n) ** .93; ln = 61 * min(1, .80 + t) * (1 - t ** 1.9) ** .8 + 5; it.append((t, ln))
    for t, ln in it:
        x, y = f(t); gap = 505 * .955 / n
        for sg in (-1, 1):
            an = 90 - sg * (68 - 24 * t + r.uniform(-4, 4)); g = r.uniform(-7, 7); bc = tuple(b + g + 10 * t for b in base); tc = tuple(b + g for b in tip); yy = y - (0 if sg > 0 else gap * .35)
            if kind == 'lacy': stamp(x, yy, an, ln, gap * 1.0 * (1 - .35 * t), 'strap', bc, tc, vein, nv=max(3, int(ln / 9)), slope=.8, vstr=.34, rib=1.1, shadow=.3, serr=max(3, int(ln / 9)), serramp=.42, side=.08, edge=.08, lite=.3, clip=s, curve=-sg * .06, bulge=.05)
            else: stamp(x, yy, an, ln, gap * 1.12 * (1 - .3 * t), 'strap', bc, tc, vein, nv=max(3, int(ln / 10)), slope=1.1, vstr=.36, rib=1.2, shadow=.34, serr=max(2, int(ln / 14)), serramp=.14, side=.08, edge=.12, lite=.32, clip=s, curve=-sg * .10, bulge=.06)
    x, y = f(.955); stamp(x, y + 4, 90, 24, 13, 'lance', tip, tip, vein, rib=.8, shadow=.2, clip=s)
    stroke([f(i / 12) for i in range(13)], 4.4, 1.4, tuple(.9 * v for v in vein), s)

def broad():
    s = SLOTS['broadA']; cx = (s[0] + s[2]) / 2
    stamp(cx, s[3] - 3, 90, 756, 494, 'heart', (66, 106, 46), (92, 128, 52), (152, 178, 104), nv=11, slope=4.4, vpow=1.5, vstr=.62, rib=6.5, ter=.9, edge=.12, lite=.4, bulge=.10, var=.2, hue=.16, spots=5, clip=s, jit=0, serr=22, serramp=.02)
    s = SLOTS['broadB']; cx = (s[0] + s[2]) / 2
    stamp(cx, s[3] - 3, 90, 756, 440, 'ovate', (80, 118, 50), (112, 138, 56), (164, 184, 108), nv=12, slope=2.2, vpow=1.25, vstr=.6, rib=6, ter=.9, edge=.12, lite=.4, bulge=.10, serr=30, serramp=.05, var=.2, hue=.2, spots=8, clip=s, jit=0,
          holes=((.36, .50, .11), (.40, .60, .07), (.62, -.86, .17), (.70, -.80, .11), (.78, .30, .06), (.22, -.34, .05), (.50, .97, .10)))

def leaves():
    for nm, bc, tc, W, sd in (('leafA', (70, 108, 44), (100, 134, 52), 140, 0), ('leafB', (82, 118, 46), (120, 146, 56), 128, 3), ('leafC', (60, 98, 48), (84, 122, 54), 156, 2)):
        s = SLOTS[nm]; stamp((s[0] + s[2]) / 2, s[3] - 2, 90, 250, W, 'acum', bc, tc, (158, 184, 104), nv=8, slope=1.7, vpow=1.2, vstr=.5, rib=2.8, ter=.7, serr=15, serramp=.09, bulge=.10, lite=.38, spots=sd, clip=s, jit=0, holes=((.62, .85, .16),) if nm == 'leafC' else ())
    s = SLOTS['leaflet']; stamp((s[0] + s[2]) / 2, s[3] - 2, 90, 251, 70, 'oblance', (68, 108, 62), (98, 136, 72), (156, 184, 122), nv=13, slope=1.5, vstr=.34, rib=2.4, ter=.4, bulge=.07, lite=.5, clip=s, jit=0)
    s = SLOTS['clover']; cx = (s[0] + s[2]) / 2; stamp(cx, s[3] - 2, 90, 171, 164, 'obov', (74, 118, 52), (92, 136, 56), (150, 184, 104), nv=11, slope=2.2, vstr=.34, rib=2, ter=.4, notch=.07, lite=.4, clip=s, jit=0, bulge=.06)
    y0, y1, x0, x1 = [int(v * SS) for v in (s[1], s[3], s[0], s[2])]; Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32) / SS; u = (s[3] - Y) / 171; v = np.abs(X - cx) / 82     # pale chevron
    q = np.exp(-((u - (.60 - .42 * v ** 1.4)) / .055) ** 2) * cl(1.25 - v) * .55; col[y0:y1, x0:x1] = col[y0:y1, x0:x1] * (1 - q[..., None]) + C(168, 196, 142) * q[..., None]

def ivyleaf(s, x, y, rot, k, bc, r, vein=(172, 194, 132)):
    f = lambda a: a - 90 + rot; X = C(*bc)
    L = ((-34, 104, 92), (214, 104, 92), (28, 158, 112), (152, 158, 112), (90, 232, 142))
    for i, (a, l, w) in enumerate(L): stamp(x, y, f(a) + r.uniform(-3, 3), l * k, w * k, 'lobe', bc, tuple(b * 1.12 for b in bc), vein, nv=5, slope=1.3, vstr=.42, rib=0, ter=.8, shadow=0, side=0, edge=0, lite=0, jit=0, bulge=.05, clip=s)
    # one common light edge + dark inner rim from the union alpha
    x0, y0, x1, y1 = [int(v * SS) for v in s]; A = alp[y0:y1, x0:x1]; B = A.copy()
    for sh in (2, 3, 4):
        for ax in (0, 1): B = np.minimum(B, np.minimum(np.roll(B, sh, ax), np.roll(B, -sh, ax)))
    if k > .9: K = col[y0:y1, x0:x1]; e = ((A - B) * .32)[..., None]; K[:] = K * (1 - e) + C(*vein) * e
    for a, l, w in L:
        q = math.radians(f(a)); P = [(x + l * .9 * k * t * math.cos(q), y - l * .9 * k * t * math.sin(q)) for t in (0, .3, .6, 1)]; stroke(P, (w / 22) * max(k, .7), .8, vein, s, .1)
def ivy():
    s = SLOTS['ivyA']; r = np.random.default_rng(3); cx = (s[0] + s[2]) / 2; ivyleaf(s, cx, s[3] - 84, 90, 1, (56, 94, 46), r)
    s = SLOTS['ivyB']; r = np.random.default_rng(5); cx = (s[0] + s[2]) / 2; ivyleaf(s, cx, s[3] - 84, 88, .98, (82, 116, 52), r, (184, 200, 132))

def lace():
    s = SLOTS['lace']; cy = (s[1] + s[3]) / 2; ax = [(s[0] + i / 24 * 370, cy + 5 * math.sin(i * .3)) for i in range(25)]                      # grows toward +x
    for i in range(3, 25, 2):
        t = i / 24; ln = min(152 * math.sin(math.pi * min(1, t * .74 + .24)) ** .8 + 8, (362 - 370 * t) / max(.3, math.cos(math.radians(50 - 24 * t))) + 10)
        for sg in (-1, 1):
            an = sg * (64 - 24 * t); n = max(2, int(ln / 11)); P = []
            for j in range(n + 1): f = j / n; q = math.radians(an - sg * 14 * f); P.append((ax[i][0] + ln * f * math.cos(q), ax[i][1] - ln * f * math.sin(q)))
            for j in range(n):
                f = j / n; px, py = P[j]; l2 = 30 * (1 - .55 * f)
                for s2 in (-1, 1):
                    a2 = an + s2 * 44; stamp(px, py, a2, l2, 9.5, 'lance', (78, 118, 58), (108, 146, 70), rib=.6, vstr=.2, shadow=.15, clip=s, serr=3, serramp=.45)
            stamp(*P[-1], an, 18, 8, 'lance', (108, 146, 66), rib=0, shadow=0, clip=s); stroke(P, 2.6, 1.2, (124, 152, 84), s)
    stroke(ax, 7, 2, (126, 150, 82), s)

def floret(cx, cy, R, clip, rot, k=1., shade=1.):
    r = np.random.default_rng(int(cx * 7 + cy)); w = lambda *c: tuple(v * shade for v in c)
    for i in range(5):
        a = rot + 72 * i + r.uniform(-5, 5); l = R * r.uniform(.9, 1.04)
        stamp(cx, cy, a, l, R * .86, 'obov', w(204, 208, 176), w(224, 223, 212), vein=(186, 194, 164), nv=0, rib=1.1 * k, vstr=.05, shadow=.30, side=.02, edge=.10, lite=.0, jit=.015, var=.07, hue=.03, notch=.12, clip=clip)
    stamp(cx - R * .19, cy, 0, R * .38, R * .38, 'ovate', (150, 164, 74), (168, 172, 86), rib=0, shadow=.3, clip=clip, lite=0)
    for i in range(5):
        a = math.radians(rot + 36 + 72 * i); p = (cx + R * .44 * math.cos(a), cy - R * .44 * math.sin(a)); stroke([(cx, cy), p], 1.1 * k, .9 * k, (196, 204, 160), clip); stroke([p, (p[0] + .1, p[1])], 3.2 * k, 3.2 * k, (214, 196, 112), clip)

def petals():
    # coneflower ray petal: near-neutral, opaque, fibres + veins (tinted pink by COLOR_0)
    def tile(name, fn):
        s = SLOTS[name]; y0, y1, x0, x1 = [int(v * SS) for v in (s[1], s[3], s[0], s[2])]; Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); u = (X - x0) / (x1 - x0); v = 1 - (Y - y0) / (y1 - y0)
        col[y0:y1, x0:x1] = cl(fn(u, v, NOISE[y0:y1, x0:x1], FINE[y0:y1, x0:x1], BIG[y0:y1, x0:x1])); alp[y0:y1, x0:x1] = 1
    def petal(u, v, n, f, b):
        x = (u - .5) * 2; sp = x * (1.05 + .3 * v); st = np.sin(sp * 38 + 5 * n) * .5 + .5; ln = np.abs(np.mod(sp * 6.5 + .35 * (n - .5) + .5, 1) - .5) * 2; vein = cl(1 - ln / .13) * (1 - .5 * v)
        fork = cl(1 - np.abs(np.mod(sp * 13 + .5 * (n - .5), 1) - .5) * 2 / .12) * sstep(.35, .7, v) * .5; g = .85 + .11 * st + .16 * (n - .5) + .05 * (f - .5) - .06 * cl(np.abs(x) - .7) * 3
        k = np.maximum(vein, fork); return np.dstack([g - .08 * k, g - .36 * k, g - .20 * k])
    tile('petal', petal)
    def pv(u, v, n, f, b):                                                   # lupine petal, base (white blaze) -> violet rim, fanning veins
        x = (u - .5) * 2; th = np.arctan2(x, v + .35); ve = cl(1 - np.abs(np.mod(th * 7 + .5 * (n - .5), 1) - .5) * 2 / .2); k = sstep(.34, .66, v + .10 * (n - .5) + .55 * x * x)[..., None]
        c = C(232, 220, 226) * (1 - k) + (C(158, 106, 202) * (1 - v[..., None]) + C(116, 66, 174) * v[..., None]) * k; c = c * (1 + .22 * (n - .5) + .06 * (f - .5))[..., None]
        ve = ve * sstep(.15, .4, v) * .34; c = c * (1 - .10 * cl(1 - np.abs(np.abs(x) - .8) / .2))[..., None]; return c * (1 - ve[..., None]) + C(74, 34, 128) * ve[..., None]
    tile('pv', pv)
    def bell(u, v, n, f, b):                                                 # one tepal: dark midline, pale margins, deeper at the crown (v = 0)
        x = np.abs(u - .5) * 2; k = np.exp(-(x / .16) ** 2) * .55; st = .5 + .5 * np.sin(u * 60 + 4 * n); c = C(108, 94, 188) * (1 - v[..., None]) + C(148, 134, 214) * v[..., None]
        c = c * (1 + .06 * st + .2 * (n - .5) + .16 * sstep(.6, 1, x) + .05 * f)[..., None]; return c * (1 - k[..., None]) + C(70, 56, 154) * k[..., None]
    tile('bell', bell)
    def berry(u, v, n, f, b):
        g = .85 + .3 * v + .2 * (n - .5); hl = np.exp(-(((u - .36) / .10) ** 2 + ((v - .72) / .07) ** 2)) * .55; return np.dstack([.62 * g + hl, .11 * g + hl * .8, .12 * g + hl * .75])
    tile('berry', berry)
    def strap(u, v, n, f, b):                                                # grass / bluebell blade, parallel veins
        x = np.abs(u - .5) * 2; ve = .5 + .5 * np.sin(u * 2 * math.pi * 9); mid = np.exp(-(x / .10) ** 2); h = (b - .5) * .3
        c = C(74, 108, 48) * (1 - v[..., None]) + C(126, 146, 66) * v[..., None]; c = c * np.dstack([1 + h, 1 + .3 * h, 1 - h]) * (.94 + .10 * ve + .3 * (n - .5) + .08 * (x > .86))[..., None]
        k = (mid * .45)[..., None]; return c * (1 - k) + C(152, 172, 98) * k
    tile('strap', strap)
    def stem(u, v, n, f, b):
        st = np.sin(u * 2 * math.pi * 5 + 3 * b) * .5 + .5; fl = cl((FL - .72) * 6); c = C(106, 128, 62) * (.86 + .14 * st + .4 * (n - .5) + .1 * (f - .5))[..., None]; k = (fl * .5)[..., None]
        return c * (1 - k) + C(136, 98, 86) * k
    s = SLOTS['stem']; FL = _vnoise(260, 12)[int(s[1] * SS):int(s[3] * SS), int(s[0] * SS):int(s[2] * SS)]; tile('stem', stem)
    def wood(u, v, n, f, b):
        st = np.sin(u * 2 * math.pi * 4 + 7 * n + v * 5) * .5 + .5; lt = cl((n - .56) * 7); c = C(104, 84, 64) * (.68 + .42 * st + .5 * (n - .5) + .16 * (f - .5))[..., None]; k = (lt * .4)[..., None]; return c * (1 - k) + C(150, 146, 124) * k
    tile('wood', wood)
    tile('green', lambda u, v, n, f, b: C(104, 132, 62) * (.9 + .4 * (n - .5) + .12 * (f - .5))[..., None]); tile('tan', lambda u, v, n, f, b: C(172, 148, 98) * (.9 + .5 * (n - .5) + .2 * (f - .5))[..., None])
    def cap(u, v, n, f, b):                                                  # polar: u = angle, v = centre -> rim, near-neutral, radial fibres
        a = np.sin(u * 260 + 9 * n) * .5 + .5; a2 = np.sin(u * 90 + 14 * n + 2 * v) * .5 + .5; g = .68 + (.10 * a + .10 * a2) * sstep(.1, .8, v) + .34 * (n - .5) + .10 * (f - .5); dk = cl((.34 - n) * 5) * .22
        return np.dstack([g - dk * .6, g - dk, g - dk]) * .98
    tile('cap', cap)
    def gill(u, v, n, f, b):                                                 # polar underside: fine lamellae
        a = np.abs(np.mod(u * 46 + .12 * (n - .5), 1) - .5) * 2; g = .62 + .34 * a ** .7 + .16 * (n - .5); return np.dstack([g, g * .985, g * .95])
    tile('gill', gill)
    def pore(u, v, n, f, b):
        q = np.hypot(np.mod(u * 24 + .5 * (np.floor(v * 24) % 2), 1) - .5, np.mod(v * 24, 1) - .5); g = .90 - .36 * cl(1 - q / .36) + .16 * (n - .5); return np.dstack([g, g * .97, g * .9])
    tile('pore', pore)
    def moss(u, v, n, f, b):                                                 # tiny star shoots seen from above
        o = np.zeros_like(u); r = np.random.default_rng(2)
        for i in range(260):
            cx, cy, R, ph = r.uniform(0, 1), r.uniform(0, 1), r.uniform(.045, .075), r.uniform(0, 6); dx, dy = u - cx, v - cy; q = np.hypot(dx, dy); mm = q < R
            st = (np.cos(np.arctan2(dy[mm], dx[mm]) * 7 + ph) * .5 + .5) * .55 + .45; o[mm] = np.maximum(o[mm] * .72, st * (1 - .55 * q[mm] / R))
        c = C(56, 78, 30) * (1 - o[..., None]) + C(142, 158, 66) * o[..., None]; return c * (1 + .4 * (n - .5))[..., None]
    tile('mossT', moss)
    def zone(u, v, n, f, b):                                                 # bracket fungus top, v = trunk -> rim: concentric growth lines
        q = v + .05 * (n - .5) + .012 * np.sin(u * 19); a = .5 + .5 * np.sin(q * 62); a2 = .5 + .5 * np.sin(q * 23 + 1); g = .60 + .16 * a + .20 * a2 + .22 * (n - .5) + .10 * (f - .5); return np.dstack([g, g * .97, g * .94])
    tile('zone', zone)

def small():
    s = SLOTS['mossS']; cx = (s[0] + s[2]) / 2                                # star-moss shoot, side view
    for i in range(15):
        t = i / 15; y = s[3] - 6 - t * 150
        for sg in (-1, 1): stamp(cx, y - (6 if sg > 0 else 0), 90 - sg * (62 - 34 * t), 46 - 12 * t, 8.5, 'lance', (74 + 40 * t, 98 + 36 * t, 38), (134 + 24 * t, 156 + 14 * t, 66), rib=.8, vstr=.25, shadow=.35, clip=s)
    for an in (74, 90, 106): stamp(cx, s[3] - 154, an, 34, 9, 'lance', (128, 152, 60), (170, 182, 90), rib=.7, shadow=.25, clip=s)
    s = SLOTS['mossK']; r = np.random.default_rng(7)                          # tuft of star-moss shoots
    for j in range(13):
        bx = s[0] + 18 + 220 * ((j * 5 % 13) + r.uniform(-.2, .2)) / 12; H = r.uniform(96, 158) * (1 - .25 * abs(bx - 1344) / 128); ln = r.uniform(-.22, .22) + (bx - 1344) / 700; g = r.uniform(-14, 12) + 8 * (j / 13); n = int(H / 8)
        for i in range(n):
            t = i / n; x, y = bx + ln * H * t * t, s[3] - 3 - H * t
            for sg in (-1, 1): stamp(x, y - (3 if sg > 0 else 0), 90 - sg * (64 - 32 * t) - ln * 40, 25 - 8 * t, 6, 'lance', (62 + 44 * t + g, 86 + 40 * t + g, 34), (112 + 40 * t + g, 138 + 26 * t + g, 60), rib=.6, vstr=.2, shadow=.3, clip=s)
        for an in (70, 90, 110): stamp(x, y - 3, an - ln * 50, 19, 6, 'lance', (128 + g, 150 + g, 60), (168 + g, 180 + g, 92), rib=.5, shadow=.25, clip=s)
    s = SLOTS['floret']; floret((s[0] + s[2]) / 2, (s[1] + s[3]) / 2, 61, s, 17)
    s = SLOTS['floretC']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    for i, (x, y, R) in enumerate(((-26, 22, 33), (27, 25, 32), (1, -27, 34), (32, -22, 25), (-32, -18, 26))): floret(cx + x, cy + y, R, s, 31 * i, .62, .93 if i > 2 else 1)
    s = SLOTS['bud']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    for i, (x, y, R) in enumerate(((-18, 16, 17), (19, 17, 16), (0, -20, 17), (26, -16, 13), (-26, -13, 13), (0, 2, 16))):
        for o in (-1, 0, 1): stamp(cx + x, cy + y + R, 90 + o * 14, R * 2, R * 1.35, 'lobe', (158, 176, 112), (212, 214, 190), rib=0, shadow=.4 if o == -1 else .1, edge=.2, lite=0, clip=s)
    # pea flower, front view (LOD card)
    s = SLOTS['pea']; x0 = (s[0] + s[2]) / 2; y0 = s[1] + 126; k = dict(rib=0, side=.03, clip=s, jit=.015, var=.12, hue=.05, lite=.22, vein=(176, 140, 214))
    for sg in (-1, 1): stamp(x0, y0, 90 - sg * 32, 122, 108, 'ovate', (176, 146, 208), (110, 62, 172), nv=7, slope=.6, vstr=.12, shadow=.3, edge=.16, **{**k, 'vein': (84, 42, 140)})
    stamp(x0, y0 - 2, 90, 74, 32, 'ovate', (226, 216, 232), (186, 156, 212), shadow=0, edge=0, **{**k, 'lite': 0})
    for sg in (-1, 1): stamp(x0 + sg * 10, y0 - 34, -90 + sg * 15, 92, 72, 'ovate', (150, 102, 198), (92, 48, 156), shadow=.42, edge=.18, **k)
    stamp(x0, y0 - 26, -90, 78, 34, 'ovate', (196, 164, 220), (118, 70, 178), shadow=.4, edge=.12, **k)
    s = SLOTS['pban']; x0 = (s[0] + s[2]) / 2                                 # lupine banner petal: two round lobes, white blaze, fan of veins
    for sg in (-1, 1): stamp(x0 + sg * 2, s[3] - 4, 90 - sg * 27, 176, 132, 'obov', (150, 104, 196), (124, 74, 182), (86, 44, 146), nv=0, rib=0, clip=s, jit=.015, var=.14, hue=.05, side=-.06 * sg, edge=.22, lite=0, shadow=.38)
    for i in range(-7, 8):
        a = math.radians(90 - i * 7.2); L = 150 - 1.2 * i * i; stroke([(x0 + math.cos(a) * r0 * L, s[3] - 4 - math.sin(a) * r0 * L) for r0 in (.32, .55, .78, .96)], 1.9, .7, (92, 48, 152), s, 0)
    for w0, c0 in ((62, (184, 150, 212)), (46, (212, 192, 222)), (30, (232, 222, 226))): stamp(x0, s[3] - 4, 90, 84 + w0 * .5, w0, 'ovate', c0, tuple(v * .95 for v in c0), rib=0, shadow=0, edge=0, lite=0, clip=s, jit=0, var=.06, hue=.02)
    # clover floret + bell card
    s = SLOTS['cfl']; cx = (s[0] + s[2]) / 2
    for o in (-1, 1, 0): stamp(cx, s[3] - 3, 90 + o * 9, 120, 34, 'oblance', (204, 186, 184), (226, 212, 214), vein=(200, 160, 170), rib=1.2, vstr=.15, shadow=.35, edge=.14, lite=.1, hue=.03, clip=s)
    s = SLOTS['bellC']; cx = (s[0] + s[2]) / 2                                # hangs down: mouth at the bottom
    for o, l in ((-1, .88), (1, .88)): stamp(cx, s[1] + 3, -90 + o * 24, 112, 36, 'strap', (102, 90, 180), (140, 126, 208), vein=(62, 58, 156), rib=2, vstr=.3, shadow=.2, clip=s)
    stamp(cx, s[1] + 2, -90, 104, 62, 'lobe', (106, 92, 184), (138, 126, 206), vein=(62, 58, 156), rib=2.2, vstr=.35, shadow=.35, clip=s)
    for o in (-1, 1, 0): stamp(cx + o * 21, s[1] + 84, -90 + o * 38, 38, 23, 'ovate', (130, 118, 202), (160, 148, 220), vein=(70, 66, 164), rib=1.4, vstr=.3, shadow=.3, clip=s)

# ------------------------------------------------------------------ LOD cards composed from the sprites above
def cards():
    r = np.random.default_rng(21)
    for kind, slot, pins, tint in (('A', 'fernA', ('pinA', 'pinC'), (1, 1, 1)), ('B', 'fernB', ('pinB',), (1, 1, 1)), ('A', 'fernO', ('pinO',), (1, 1, 1))):
        s = SLOTS[slot]; F = FERN[kind]; sx = (s[2] - s[0] - 5) / F['hw']; sy = (s[3] - s[1] - 5) / F['L']
        for i, (t, k, a) in enumerate(fern_layout(kind)):
            ln = k * F['hw']; hw = ln * .135 + .008; c, q = math.cos(a), math.sin(a); g = r.uniform(.9, 1.06)
            blit(pins[i % len(pins)], s[0] + 1, s[3] - 3 - t * F['L'] * sy, c * ln * sx, -q * ln * sy, q * hw * sx, c * hw * sy, clip=s, tint=(g * tint[0], g * tint[1], g * tint[2]), shadow=.32)
        stroke([(s[0], s[3]), (s[0], s[3] - 500 if slot != 'fernO' else s[3] - 300), (s[0], s[1] + 6)], 15, 3, (132, 138, 78) if slot != 'fernO' else (120, 88, 54), s)
    s = SLOTS['palm']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    for i in (0, 2, 4, 6, 8, 1, 3, 5, 7): blita('leaflet', cx, cy, 90 + 40 * i + r.uniform(-4, 4), 126 * r.uniform(.9, 1), 21, clip=s, tint=(r.uniform(.92, 1.06),) * 3)
    s = SLOTS['clover3']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2 + 8
    for a in (90, 210, 330): blita('clover', cx, cy, a, 92, 46, clip=s)
    for nm, seed, n in (('sprigA', 1, 7), ('sprigB', 2, 8)):
        s = SLOTS[nm]; r = np.random.default_rng(seed); cx = (s[0] + s[2]) / 2; f = lambda t: (cx + 16 * math.sin(t * 2.6 + seed), s[3] - 2 - t * 262)
        stroke([f(i / 14) for i in range(15)], 7, 3, (112, 104, 62), s)
        for i in range(n):
            t = .12 + .80 * i / (n - 1); sg = 1 if i % 2 else -1; an = 90 - sg * (70 - 30 * t + r.uniform(-8, 8)); ln = min(152 * (1 - .3 * t), 150 / max(.3, abs(math.cos(math.radians(an))))); g = r.uniform(.88, 1.02) + .1 * t
            blita(('leafA', 'leafB', 'leafC')[(i + seed) % 3], *f(t), an, ln, ln * .30, clip=s, tint=(g, g, g), shadow=.42)
        blita('leafB', *f(1), 90, 134, 41, clip=s, tint=(1.05,) * 3, shadow=.42)
    s = SLOTS['ivyC']; r = np.random.default_rng(9); cx = (s[0] + s[2]) / 2; stroke([(cx, s[1]), (cx + 14, s[1] + 130), (cx - 10, s[3] - 70)], 7, 4, (116, 100, 66), s)
    for i, (x, y, an, k) in enumerate(((-70, 60, 208, .60), (76, 84, -34, .62), (-84, 200, 214, .56), (84, 220, -40, .56), (0, 120, 262, .64), (-6, 232, 272, .58))): blita('ivyA' if i % 3 else 'ivyB', cx + x * .4 - 95 * k * math.cos(math.radians(an)) * .4, s[1] + y - 20, an, 320 * k, 160 * k, clip=s, tint=(r.uniform(.88, 1.05),) * 3, shadow=.45)
    # umbel seen from above
    s = SLOTS['umbel']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2; r = np.random.default_rng(6); U = umbel_layout()
    for x, y, q in U: stroke([(cx, cy), (cx + x * 100, cy - y * 100)], 3, 2.4, (128, 152, 88), s)
    for x, y, q in U[::-1]:
        for j in range(6):
            a = j * 1.257 + x * 9; o = 0 if j == 5 else q * 74; g = r.uniform(.86, 1.) * (.94 if j < 5 else 1); R = q * 100 * .66
            blita('floretC' if j % 2 else 'floret', cx + x * 100 + o * math.cos(a) - R * math.cos(a * 3), cy - y * 100 - o * math.sin(a) + R * math.sin(a * 3), math.degrees(a * 3), R * 2, R, clip=s, tint=(g, g, g), shadow=.22)
    # rays from the side (fan, base at the bottom)
    s = SLOTS['rays']; cx = (s[0] + s[2]) / 2
    for i in range(9): x = (i - 4) * 14; stroke([(cx, s[3] - 2), (cx + x * .55, s[3] - 120), (cx + x, s[1] + 4 + abs(i - 4) * 9)], 9, 8, (120, 146, 80), s)
    # lupine spike, side view
    s = SLOTS['lupspike']; cx = (s[0] + s[2]) / 2; r = np.random.default_rng(3); stroke([(cx, s[3]), (cx, s[1] + 12)], 9, 4, (112, 124, 74), s); nr = 17
    for i in range(nr):
        t = i / (nr - 1); y = s[3] - 74 - t * 412; hw = 46 * (1 - t) ** .75 + 4; L = 70 * (1 - .70 * t) + 4; n = 5 if t < .7 else 3
        for j in (range(n) if i % 2 else range(n - 1, -1, -1)):
            x = ((j + .5 * (i % 2) * .5) / (n - 1) - .5) * 2; g = (1.02 - .22 * abs(x)) * r.uniform(.88, 1.04); tc = (g * (1 - .16 * t), g * (1 + .12 * t), g * (1 - .2 * t))
            blita('pea', cx + x * hw * .72, y + L * .5, 90 - x * 26, L * 1.15, L * .55, clip=s, tint=tc, shadow=.4)
    # bluebell raceme (LOD), nodding to one side
    s = SLOTS['raceme']; r = np.random.default_rng(5); P = [(s[0] + 34 + 110 * (i / 20) ** 2.6, s[3] - (i / 20) * 520 + 60 * max(0, i / 20 - .8) ** 1.) for i in range(21)]; stroke(P, 8, 4, (104, 122, 82), s)
    for i in range(9): t = .42 + .57 * i / 8; p = P[int(t * 20)]; L = 78 - 26 * i / 8; blita('bellC', p[0] + (12 if i % 2 else -4), p[1] + 2, -90 + (28 if i % 2 else 4), -L, L * .52, clip=s, tint=(r.uniform(.9, 1.05),) * 3)
    s = SLOTS['chead']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2; r = np.random.default_rng(8)
    for q, n in ((40, 16), (26, 12), (10, 7), (0, 3)):
        for i in range(n): a = 360 * i / n + q; g = 1.0 - .006 * q; blita('cfl', cx + q * .5 * math.cos(math.radians(a)), cy - q * .5 * math.sin(math.radians(a)), a, 40, 9, clip=s, tint=(g, g * .98, g), shadow=.35)
    s = SLOTS['bushfar']; cx = (s[0] + s[2]) / 2; r = np.random.default_rng(12)
    for i in range(34):
        q = 1 - i / 34; a = i * 2.39996; rr = 124 * q ** .6; an = math.degrees(a) + r.uniform(-25, 25); x, y = cx + (rr * .95 - 55) * math.cos(a), s[3] - 192 - (rr * .95 - 55) * math.sin(a); g = r.uniform(.82, .98) + .12 * (1 - q)
        blita('sprigA' if i % 2 else 'sprigB', x, y, an, 120, 48, clip=s, tint=(g, g, g), shadow=.4)
    s = SLOTS['sedge']; cx = (s[0] + s[2]) / 2                                # seed-head spikelet cluster
    for i in range(22):
        t = i / 22; y = s[3] - 8 - t * 452
        for sg in (-1, 1): stamp(cx, y, 90 - sg * (34 - 12 * t), 76 * (1 - .6 * t), 17, 'lance', (142, 128, 82), (186, 172, 120), vein=(206, 196, 150), rib=1.2, vstr=.3, shadow=.35, clip=s)
    stroke([(cx, s[3]), (cx, s[1] + 40)], 4, 2, (150, 148, 92), s)

def build():
    pinna('pinA', 'lacy', (64, 104, 44), (92, 132, 54), (142, 168, 92), 1); pinna('pinC', 'lacy', (76, 114, 46), (108, 142, 56), (150, 174, 94), 2)
    pinna('pinB', 'lobed', (58, 98, 48), (82, 124, 56), (136, 164, 96), 3); pinna('pinO', 'lobed', (112, 78, 46), (138, 100, 58), (152, 122, 78), 4)
    broad(); leaves(); ivy(); lace(); petals(); small(); cards()
    P = (col * alp[..., None]).reshape(N, SS, N, SS, 3).mean((1, 3)); A = alp.reshape(N, SS, N, SS).mean((1, 3)); lv = [(P, A)]      # downsample, then push-pull colour bleed
    while lv[-1][0].shape[0] > 1:
        p, a = lv[-1]; h = p.shape[0] // 2; lv.append((p.reshape(h, 2, h, 2, 3).mean((1, 3)), a.reshape(h, 2, h, 2).mean((1, 3))))
    f = lv[-1][0] / max(1e-6, lv[-1][1][0, 0])
    for p, a in lv[-2::-1]: up = f.repeat(2, 0).repeat(2, 1); w = cl(a * 4)[..., None]; f = up * (1 - w) + p / np.maximum(a, 1e-5)[..., None] * w
    g = (f @ np.array([.3, .59, .11], np.float32))[..., None]; k = np.where(f[..., 1:2] > np.maximum(f[..., :1], f[..., 2:]), .90, 1); f = g + (f - g) * k; f = np.where(k < 1, f * 1.13, f)      # calm the greens
    return np.dstack([cl(f, .05, .885), cl(A, 3 / 255, 1)]).astype(np.float32)      # alpha never 0: WebP would drop the bled colour there
