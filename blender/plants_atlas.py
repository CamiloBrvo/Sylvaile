"""Painted 1024 leaf atlas (numpy only). Pixel coords: 1024 space, y down."""
import numpy as np, math
N = 1024; SS = 2; M = N * SS
SLOTS = dict(fernA=(0, 0, 256, 1024), fernB=(256, 0, 512, 1024),
             broadA=(512, 0, 768, 384), broadB=(768, 0, 1024, 384),
             sprigA=(512, 384, 768, 704), sprigB=(768, 384, 1024, 704),
             palm=(512, 704, 730, 922), green=(733, 706, 750, 812), wood=(733, 816, 750, 922),
             ivyA=(752, 704, 888, 840), ivyB=(888, 704, 1024, 840), lace=(752, 840, 1024, 1024),
             pea=(512, 924, 612, 1024), umbel=(616, 924, 748, 1024))
col = np.zeros((M, M, 3), np.float32); alp = np.zeros((M, M), np.float32)
rng = np.random.default_rng(11)

def _vnoise(cells, seed):
    g = np.random.default_rng(seed).random((cells + 1, cells + 1)).astype(np.float32)
    t = np.linspace(0, cells, M, endpoint=False); i = t.astype(int); f = t - i; f = (f * f * (3 - 2 * f)).astype(np.float32)
    a = g[i] * (1 - f)[:, None] + g[i + 1] * f[:, None]
    return a[:, i] * (1 - f)[None] + a[:, i + 1] * f[None]
NOISE = .5 * _vnoise(24, 1) + .3 * _vnoise(70, 2) + .2 * _vnoise(200, 3)
C = lambda *c: np.array(c, np.float32) / 255

PROF = {
 'ovate': lambda u: np.sin(np.pi * np.clip(u, 0, 1) ** .72) ** .85,
 'lance': lambda u: np.sin(np.pi * np.clip(u, 0, 1) ** .9) ** .9,
 'oblance': lambda u: np.sin(np.pi * np.clip(u, 0, 1) ** 1.45) ** .8,
 'strap': lambda u: np.clip((1 - np.clip(u, 0, 1) ** 2.2), 0, 1) * np.clip(.72 + u * 1.5, 0, 1),
 'lobe': lambda u: np.sin(np.pi * np.clip(u * .88 + .12, 0, 1) ** .75) ** .9,
 'heart': lambda u: np.clip(np.sin(np.pi * np.clip(u, 0, 1) ** .55), 0, 1) ** .8,
}

def stamp(x, y, ang, L, W, prof='ovate', base=(90, 140, 50), tip=None, vein=(165, 195, 105), nv=0, slope=1.2,
          vstr=.55, rib=1.4, curve=0., serr=0, serramp=.08, shadow=.35, side=.12, edge=.1, jit=.06, var=.22, clip=None, vpow=1.):
    """leaf shape from (x,y), heading ang (deg, 90 = up the image)"""
    x *= SS; y *= SS; L *= SS; W *= SS
    a = math.radians(ang); dx, dy = math.cos(a), -math.sin(a); nx, ny = -dy, dx
    pad = 6 * SS; R = W / 2 + abs(curve) * L + pad
    xs = [x + dx * t + nx * s for t in (-pad, L + pad) for s in (-R, R)]; ys = [y + dy * t + ny * s for t in (-pad, L + pad) for s in (-R, R)]
    x0, x1, y0, y1 = max(0, int(min(xs))), min(M, int(max(xs)) + 1), max(0, int(min(ys))), min(M, int(max(ys)) + 1)
    if clip:
        x0, y0, x1, y1 = max(x0, clip[0] * SS), max(y0, clip[1] * SS), min(x1, clip[2] * SS), min(y1, clip[3] * SS)
    if x1 <= x0 or y1 <= y0: return
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); X = X + .5 - x; Y = Y + .5 - y
    u = (X * dx + Y * dy) / L; v = (X * nx + Y * ny) - curve * L * u * u; v = v / (W / 2); av = np.abs(v)
    with np.errstate(invalid='ignore'): w = np.nan_to_num(PROF[prof](u))
    if serr: w = w * (1 - serramp * (1 - np.mod(u * serr - av * .3, 1)))
    inside = (u > 0) & (u < 1)
    d = np.where(inside, (w - av) * W / 2, -9.)
    m = np.clip(d + .5, 0, 1)
    n = NOISE[y0:y1, x0:x1]
    bs = base or (90, 90, 90)
    b = C(*bs) * (1 + rng.uniform(-jit, jit, 3).astype(np.float32) * np.array([1.2, .7, 1.], np.float32)) * (1 + rng.uniform(-jit, jit))
    t = C(*(tip or bs))
    k = np.clip(u, 0, 1)[..., None] ** 1.4
    c = b * (1 - k) + t * (b.mean() / C(*bs).mean()) * k
    c = c * (1 + var * 2 * (n - .5))[..., None]
    c = c * (1 + side * np.tanh(v * W / 4))[..., None]                      # one half catches the light
    c = c * (1 - edge * np.clip(1 - d / (3.5 * SS), 0, 1))[..., None]
    if nv:
        ph = u * nv - av ** vpow * slope; f = np.abs(np.mod(ph, 1) - .5) * 2         # 1 on vein
        c = c * (1 + .06 * np.cos(2 * np.pi * np.mod(ph, 1)) * -1)[..., None]
        px = nv / L * 2.2
        vn = np.clip((f - 1 + px * SS * .9) / (px * SS * .9), 0, 1) * vstr * (1 - .5 * av)
        c = c * (1 - vn[..., None]) + C(*vein) * vn[..., None]
    if rib:
        r = np.clip(1.2 - np.abs(v) * W / 2 / (rib * SS * (1.15 - .8 * np.clip(u, 0, 1))), 0, 1) * min(1, vstr + .25)
        c = c * (1 - r[..., None]) + C(*vein) * r[..., None]
    A = alp[y0:y1, x0:x1]; K = col[y0:y1, x0:x1]
    if shadow:
        s = np.clip((d + 5 * SS) / (6 * SS), 0, 1) * shadow * inside
        K *= (1 - s * (A > 0))[..., None]
    if base is None: return
    o = m + A * (1 - m)
    K[:] = np.where(o[..., None] > 1e-4, (c * m[..., None] + K * (A * (1 - m))[..., None]) / np.maximum(o, 1e-4)[..., None], K)
    A[:] = o

def stroke(pts, w0, w1, c, clip=None):
    pts = np.array(pts, np.float32)
    n = len(pts) - 1
    for i in range(n):
        p, q = pts[i], pts[i + 1]; L = float(np.hypot(*(q - p))) + 1.5
        ww = w0 + (w1 - w0) * (i + .5) / n
        x0, x1 = int((min(p[0], q[0]) - ww) * SS) - 2, int((max(p[0], q[0]) + ww) * SS) + 2
        y0, y1 = int((min(p[1], q[1]) - ww) * SS) - 2, int((max(p[1], q[1]) + ww) * SS) + 2
        lim = clip or (0, 0, N, N)
        x0, y0, x1, y1 = max(x0, lim[0] * SS), max(y0, lim[1] * SS), min(x1, lim[2] * SS), min(y1, lim[3] * SS)
        if x1 <= x0 or y1 <= y0: continue
        Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); X = (X + .5) / SS; Y = (Y + .5) / SS
        d = q - p; t = np.clip(((X - p[0]) * d[0] + (Y - p[1]) * d[1]) / max(1e-6, float(d @ d)), 0, 1)
        sx = X - p[0] - t * d[0]; sy = Y - p[1] - t * d[1]; r = np.hypot(sx, sy)
        m = np.clip((ww / 2 - r) * SS + .5, 0, 1)
        cc = C(*c) * (1.0 - .35 * np.clip((sx + sy) / max(ww, .1), -.6, 1))[..., None]
        A = alp[y0:y1, x0:x1]; K = col[y0:y1, x0:x1]; o = m + A * (1 - m)
        K[:] = np.where(o[..., None] > 1e-4, (cc * m[..., None] + K * (A * (1 - m))[..., None]) / np.maximum(o, 1e-4)[..., None], K); A[:] = o

def fern_a():
    s = SLOTS['fernA']; y = 895.; k = 0; items = []
    while y > 14:
        t = (895 - y) / 885
        ln = 236 * min(1, .74 + t * 1.6) * max(0, 1 - max(0, (t - .16) / .84) ** 1.25) ** .92 + 4
        items.append((y, t, ln)); y -= 10 + 34 * (ln / 236) ** .8; k += 1
    for y, t, ln in items:                      # base first, upper pinnae overlap
        ang = 20 + 26 * t + rng.uniform(-3, 3); cv = .10
        a = math.radians(ang); n = max(3, int(ln / 7.6))
        ln = min(ln, 244 / math.cos(a) * .97)
        axis = []
        for i in range(n + 1):
            f = i / n; axis.append((s[0] + 3 + ln * f * math.cos(a) , y - ln * f * math.sin(a) + ln * cv * f * f * .9))
        for i in range(n):
            f = (i + .3) / n; px, py = axis[i]
            pl = (8 + 17 * (ln / 236) ** .6) * (1 - f ** 1.7) ** .8 * min(1, .8 + f * 2) + 3
            g = 1 - .18 * f
            bc = (84 * g + 26 * t + 16 * f, 138 + 14 * t + 10 * f, 44)
            for sg in (-1, 1):
                stamp(px, py, ang - 8 * f + sg * (64 - 14 * f), pl, 9.6, 'strap', bc, (bc[0] + 26, bc[1] + 20, 56), nv=0, rib=.7, vstr=.3, shadow=.22, side=.10, edge=.16, clip=s, serr=3, serramp=.18)
        stroke(axis, 3.0, 1.0, (142, 168, 78), s)
        stamp(axis[-1][0] - 3, axis[-1][1] + 1, ang - 12, 12, 6, 'lance', (112, 160, 60), rib=0, shadow=0, clip=s)
    stroke([(s[0], 1024), (s[0], 900), (s[0], 500), (s[0], 8)], 17, 3, (138, 150, 72), s)

def fern_b():
    s = SLOTS['fernB']; y = 925.; items = []
    while y > 10:
        t = (925 - y) / 915
        ln = 215 * min(1, .5 + t * 2.4) * max(0, 1 - max(0, (t - .3) / .7) ** 1.6) ** .95 + 5
        items.append((y, t, ln)); y -= 8 + 19 * (ln / 215) ** .7
    for y, t, ln in items:
        ang = 10 + 34 * t + rng.uniform(-3, 3)
        W = 9 + 21 * (ln / 215) ** .8
        stamp(s[0] + 3, y, ang, min(ln, 245), W, 'strap', (62 + 24 * t, 118 + 16 * t, 44), (104 + 20 * t, 158, 56), nv=max(4, int(ln / 7)), slope=1.6, vstr=.33,
              rib=1.5, curve=.07, serr=max(5, int(ln / 9)), serramp=.2, shadow=.4, side=.16, clip=s)
        stamp(s[0] + 5, y - W * .22, ang + 52, W * .8, W * .5, 'ovate', (74, 130, 48), rib=0, shadow=.1, clip=s)
    stroke([(s[0], 1024), (s[0], 700), (s[0], 8)], 18, 3, (126, 128, 66), s)

def broad():
    s = SLOTS['broadA']; cx = (s[0] + s[2]) / 2
    stamp(cx, s[3] - 4, 90, 374, 244, 'heart', (70, 122, 44), (112, 156, 58), nv=11, slope=4.6, vpow=1.5, vstr=.5, rib=4.5, side=.10, edge=.2, var=.24, clip=s, jit=0)
    s = SLOTS['broadB']; cx = (s[0] + s[2]) / 2
    stamp(cx, s[3] - 4, 90, 374, 214, 'ovate', (84, 136, 46), (134, 168, 60), nv=10, slope=2.1, vstr=.55, rib=4, side=.12, edge=.2, serr=26, serramp=.045, var=.24, clip=s, jit=0)

def sprig(name, seed, big):
    s = SLOTS[name]; cx = (s[0] + s[2]) / 2; r = np.random.default_rng(seed)
    f = lambda t: (cx + 16 * math.sin(t * 2.6 + seed), s[3] - 2 - t * 232)
    stroke([f(i / 14) for i in range(15)], 6, 2, (112, 104, 58), s)
    L = []; n = 7 if big else 11
    for i in range(n):
        t = .16 + .72 * i / (n - 1); L.append((t, 1 if i % 2 else -1))
    for t, sg in L:
        x, y = f(t); ln = (138 if big else 108) * (1 - .45 * abs(t - .4)) * r.uniform(.88, 1.06)
        an = 90 - sg * (72 - 34 * t + r.uniform(-8, 8))
        ln = min(ln, (122) / max(.3, abs(math.cos(math.radians(an)))) - 12)
        g = r.uniform(-8, 8)
        stamp(x, y, an, ln, ln * (.5 if big else .42), 'ovate', (74 + g + 36 * t, 128 + g + 22 * t, 42), (120 + 24 * t + g, 164 + g, 56), nv=7, slope=1.5, vstr=.4, rib=1.6,
              curve=-sg * .06, shadow=.5, side=.17 * sg, clip=s)
    x, y = f(1); stamp(x, y + 3, 90 + r.uniform(-8, 8), 82, 42 if big else 34, 'ovate', (118, 158, 52), (156, 188, 70), nv=7, slope=1.5, vstr=.4, rib=1.5, shadow=.5, clip=s)

def palm():
    s = SLOTS['palm']; cx, cy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    n = 10
    for i in list(range(0, n, 2)) + list(range(1, n, 2)):
        stamp(cx, cy, 90 + 360 * i / n + rng.uniform(-4, 4), 106 * rng.uniform(.9, 1), 38, 'oblance', (72, 126, 60), (108, 156, 76), nv=9, slope=1.4, vstr=.25, rib=1.8, shadow=.4, side=.16, clip=s)
    stamp(cx - 7, cy, 0, 14, 14, 'ovate', (150, 176, 96), rib=0, shadow=.2, clip=s)

def ivyleaf(s, x, y, rot, k, bc, r, sh):
    f = lambda a: a - 90 + rot
    if sh: stamp(x, y, rot, 98 * k, 104 * k, 'lobe', None, rib=0, shadow=.45, clip=s)        # occlusion pad under the leaf
    for a, l, w in ((-28, 48, 36), (208, 48, 36), (28, 66, 46), (152, 66, 46), (90, 98, 60)):
        stamp(x, y, f(a) + r.uniform(-4, 4), l * k, w * k, 'lobe', bc, (bc[0] + 22, bc[1] + 18, bc[2] + 6), vein=(178, 200, 132), nv=5, slope=1.3, vstr=.34, rib=1.8 * k, shadow=0, side=0, edge=0, jit=0, clip=s)
    for a, l, w in ((-28, 40, 1.4), (208, 40, 1.4), (28, 56, 1.8), (152, 56, 1.8), (90, 84, 2.2)):
        q = math.radians(f(a)); stroke([(x, y), (x + l * k * math.cos(q), y - l * k * math.sin(q))], w * max(k, .7), .6, (166, 192, 122), s)
def ivy():
    s = SLOTS['ivyA']; r = np.random.default_rng(3); cx = (s[0] + s[2]) / 2; by = s[3] - 34
    stroke([(cx, by), (cx, s[3])], 4, 4, (130, 130, 70), s); ivyleaf(s, cx, by, 90, 1, (62, 116, 46), r, False)
    s = SLOTS['ivyB']; r = np.random.default_rng(5); cx = (s[0] + s[2]) / 2
    stroke([(cx, s[3]), (cx + 3, s[3] - 40), (cx - 2, s[3] - 84)], 3.5, 2, (130, 126, 70), s)
    for x, y, rot, k, bc in ((-6, 36, 152, .60, (54, 104, 44)), (6, 42, 24, .62, (66, 118, 46)), (-1, 78, 94, .60, (96, 146, 54))): ivyleaf(s, cx + x, s[3] - y, rot, k, bc, r, True)

def lace():
    s = SLOTS['lace']; cy = (s[1] + s[3]) / 2          # grows toward +x
    ax = [(s[0] + i / 20 * 258, cy) for i in range(21)]
    for i in range(4, 21, 2):
        t = i / 20; ln = 88 * math.sin(math.pi * min(1, t * .72 + .28)) ** .8 + 5
        for sg in (-1, 1):
            an = sg * (62 - 22 * t); q = math.radians(an); n = max(2, int(ln / 9))
            for j in range(n):
                f = j / n; px, py = ax[i][0] + ln * f * math.cos(q), cy - ln * f * math.sin(q)
                for s2 in (-1, 1): stamp(px, py, an + s2 * 42, 17 * (1 - .5 * f), 6.5, 'lance', (92, 146, 58), (132, 176, 74), rib=0, shadow=.15, clip=s)
            stamp(px, py, an, 14, 6, 'lance', (122, 168, 70), rib=0, shadow=0, clip=s)
            stroke([ax[i], (px, py)], 1.8, 1, (140, 172, 88), s)
    stroke(ax, 4.5, 1.5, (140, 166, 84), s)

def floret(cx, cy, R, clip, rot):
    for i in range(5):
        a = rot + 72 * i
        for o in (-13, 13): stamp(cx, cy, a + o, R, R * .62, 'oblance', (236, 238, 226), (255, 254, 250), vein=(206, 214, 190), rib=.9, vstr=.2, shadow=.16, side=.03, edge=.07, jit=.015, var=.06, clip=clip)
    stamp(cx - R * .17, cy, 0, R * .34, R * .34, 'ovate', (214, 206, 96), rib=0, shadow=.25, clip=clip)

def flowers():
    s = SLOTS['pea']; k = dict(rib=0, side=.04, clip=s, jit=.02, var=.12)
    for sg in (-1, 1):                                                                # banner: two round lobes, pale at the heart
        stamp(562, 992, 90 - sg * 33, 72, 62, 'ovate', (232, 206, 250), (142, 62, 214), vein=(110, 40, 180), nv=0, shadow=.3, edge=.3, **k)
    stamp(562, 990, 90, 44, 20, 'ovate', (252, 236, 255), (214, 170, 246), shadow=0, edge=0, **k)
    for sg in (-1, 1):                                                                # wings: puffy pouch in front
        stamp(562 + sg * 5, 972, -90 + sg * 16, 50, 42, 'ovate', (196, 128, 246), (106, 34, 184), shadow=.5, edge=.28, **k)
    stamp(562, 976, -90, 46, 22, 'ovate', (222, 164, 252), (128, 48, 200), shadow=.45, edge=.2, **k)
    s = SLOTS['umbel']; r = np.random.default_rng(4); cx, cy = 682, 974
    P = [(0, 0)] + [(math.cos(i * 6.283 / 7) * 42, math.sin(i * 6.283 / 7) * 29) for i in range(7)]
    for x, y in P[::-1]: stroke([(cx, cy), (cx + x, cy + y)], 2, 2, (150, 178, 104), s)
    for x, y in P[::-1]: floret(cx + x, cy + y, r.uniform(18, 21), s, r.uniform(0, 72))

def swatch(name, c):
    s = [v * SS for v in SLOTS[name]]; n = NOISE[s[1]:s[3], s[0]:s[2]]
    col[s[1]:s[3], s[0]:s[2]] = C(*c) * (.8 + .4 * n)[..., None]; alp[s[1]:s[3], s[0]:s[2]] = 1

def build():
    fern_a(); fern_b(); broad(); sprig('sprigA', 1, True); sprig('sprigB', 2, False); palm(); ivy(); lace(); flowers()
    swatch('green', (124, 156, 66)); swatch('wood', (116, 92, 66))
    g = (col @ np.array([.3, .59, .11], np.float32))[..., None]; big = _vnoise(9, 8)[..., None]
    white = np.clip((col.min(-1, keepdims=True) - .3) * 4, 0, 1)
    graded = (g + (col - g) * .86) * (.86 + .24 * big) * np.array([.98, .97, 1.04], np.float32)
    col[:] = graded * (1 - white) + col * white
    # downsample (premultiplied), then push-pull colour bleed
    P = (col * alp[..., None]).reshape(N, SS, N, SS, 3).mean((1, 3)); A = alp.reshape(N, SS, N, SS).mean((1, 3))
    lv = [(P, A)]
    while lv[-1][0].shape[0] > 1:
        p, a = lv[-1]; h = p.shape[0] // 2
        lv.append((p.reshape(h, 2, h, 2, 3).mean((1, 3)), a.reshape(h, 2, h, 2).mean((1, 3))))
    f = lv[-1][0] / max(1e-6, lv[-1][1][0, 0])
    for p, a in lv[-2::-1]:
        up = f.repeat(2, 0).repeat(2, 1); w = np.clip(a * 4, 0, 1)[..., None]
        f = up * (1 - w) + p / np.maximum(a, 1e-5)[..., None] * w
    return np.dstack([np.clip(f, 0, 1), np.clip(A, 0, 1)]).astype(np.float32)
