"""Textures for trees.glb: bark / split wood / end-grain (numpy, tileable) and leaf + needle atlases (modelled sprigs, Blender ortho render).
Run standalone, or imported by trees.py (which calls build_all if files are missing)."""
import bpy, os, math, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'trees_tex')

# ---------------------------------------------------------------- numpy helpers
def lerp(a, b, t): return a + (b - a) * t
def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def perlin(u, v, fx, fy, seed):
    """periodic gradient noise, u,v in tile units [0,1), integer frequencies"""
    rng = np.random.default_rng(seed)
    ang = rng.random((fy, fx)) * 2 * np.pi
    gx, gy = np.cos(ang), np.sin(ang)
    x, y = u * fx, v * fy
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    dx, dy = x - x0, y - y0
    fade = lambda t: t * t * t * (t * (t * 6 - 15) + 10)
    def g(ix, iy, ax, ay):
        i, j = ix % fx, iy % fy
        return gx[j, i] * ax + gy[j, i] * ay
    a = g(x0, y0, dx, dy); b = g(x0 + 1, y0, dx - 1, dy)
    c = g(x0, y0 + 1, dx, dy - 1); d = g(x0 + 1, y0 + 1, dx - 1, dy - 1)
    sx, sy = fade(dx), fade(dy)
    return lerp(lerp(a, b, sx), lerp(c, d, sx), sy) * 1.5

def ramp(h, stops):
    xs = [s[0] for s in stops]
    cs = np.array([[int(s[1][i:i + 2], 16) / 255 for i in (1, 3, 5)] for s in stops])
    return np.stack([np.interp(h, xs, cs[:, k]) for k in range(3)], -1)

def norm01(h, lo=1, hi=99):
    a, b = np.percentile(h, [lo, hi]); return np.clip((h - a) / (b - a), 0, 1)

def blur(h, r):
    n = h.shape[0]; f = np.fft.fftfreq(n)
    k = np.exp(-2 * (np.pi * r) ** 2 * (f[:, None] ** 2 + f[None, :] ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(h) * k))

def normal_from(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .5 * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .5 * strength   # row 0 = bottom (v up)
    n = np.stack([-dx, -dy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * .5 + .5

def save(name, rgb, alpha=None, noncolor=False):
    """rows bottom-up, values are display (sRGB) values"""
    h, w = rgb.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=alpha is not None)
    a = np.ones((h, w, 4), np.float32); a[..., :3] = np.clip(rgb, 0, 1)
    if alpha is not None: a[..., 3] = alpha
    im.pixels.foreach_set(a.ravel()); im.file_format = 'PNG'
    im.filepath_raw = os.path.join(OUT, name + '.png'); im.save()
    bpy.data.images.remove(im)

# ---------------------------------------------------------------- bark
def lin2s(c): c = np.clip(c, 0, 1); return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)
def s2lin(c): c = np.asarray(c, float); return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

def cells(x, y, fx, fy, seed, asp, jit=.9, rx=2, along=0.):
    """periodic Voronoi on a fx * fy grid; x, y in tile units; asp = weight of one row against one column in the metric.
    `along` > 0 narrows the edges that run across the grain. -> distance to the nearest edge (column units), cell random (3 channels), offset to the cell centre"""
    rng = np.random.default_rng(seed); jx, jy = (.5 + jit * (rng.random((2, fy, fx)) - .5)); rnd = rng.random((fy, fx, 3))
    X, Y = x * fx, y * fy; ix, iy = np.floor(X).astype(np.int32), np.floor(Y).astype(np.int32)
    best = np.full(X.shape, 1e9, np.float32); mx = np.zeros_like(best); my = np.zeros_like(best); idx = np.zeros(X.shape, np.int32)
    off = [(a, b) for b in (-1, 0, 1) for a in range(-rx, rx + 1)]
    for a, b in off:
        i, j = (ix + a) % fx, (iy + b) % fy
        dx = (ix + a + jx[j, i] - X).astype(np.float32); dy = ((iy + b + jy[j, i] - Y) * asp).astype(np.float32); d = dx * dx + dy * dy
        m = d < best; best[m] = d[m]; mx[m] = dx[m]; my[m] = dy[m]; idx[m] = (j * fx + i)[m]
    e = np.full(X.shape, 1e9, np.float32)
    for a, b in off:
        i, j = (ix + a) % fx, (iy + b) % fy
        dx = (ix + a + jx[j, i] - X).astype(np.float32); dy = ((iy + b + jy[j, i] - Y) * asp).astype(np.float32)
        qx, qy = dx - mx, dy - my; l = np.sqrt(qx * qx + qy * qy); m = l > 1e-3
        d = np.where(m, (.5 * (mx + dx) * qx + .5 * (my + dy) * qy) / np.maximum(l, 1e-6) * (1 + along * (qy / np.maximum(l, 1e-6)) ** 2), 1e9); e = np.minimum(e, d)
    return np.maximum(e, 0), rnd.reshape(-1, 3)[idx], (mx, my)

def stripes(x, y, n, slant, w=0.):
    """n furrows per tile, drifting `slant` columns over one tile (integers keep it periodic) -> distance to the furrow, 0 .. .5 columns"""
    f = (x * n + y * slant + w) % 1; return .5 - np.abs(f - .5)
def fibre(x, y, fx, fy, seed):
    """stretched noise without the woven lattice look of plain Perlin"""
    P = perlin; a = x + .7 / fx * P(x, y, max(2, fx // 4), fy * 2, seed + 500); b = y + .6 / fy * P(x, y, max(2, fx // 2), fy, seed + 501)
    return .62 * P(a, b, fx, fy, seed) + .62 * P(a + .37, b + .21, int(fx * .71), int(fy * 1.6), seed + 502)
def furrow(d, wid, depth, p=1.9): return 1 - (1 - np.clip(d / np.maximum(wid, .02), 0, 1)) ** p * depth
def breaks(x, y, n, seed, dens, wid=.05):
    """short cracks across the grain that step from ridge to ridge"""
    P = perlin; q = y * n + .75 * P(x, y, 13, 3, seed) + .14 * P(x, y, 60, 9, seed + 1); d = .5 - np.abs(q % 1 - .5)
    return (1 - sstep(wid * .3, wid, d * (1 + .5 * P(x, y, 40, 30, seed + 2)))) * sstep(dens, dens + .12, P(x, y, 15, 9, seed + 3))

def fissures(x, y, fx, fy, seed, wpx, dens=-.1):
    """crisp splits along the grain: zero lines of a stretched noise, width in texels, broken up along their length"""
    f = perlin(x, y, fx, fy, seed); N = f.shape[0]; gx, gy = (np.roll(f, -1, 1) - np.roll(f, 1, 1)) * .5, (np.roll(f, -1, 0) - np.roll(f, 1, 0)) * .5
    d = np.abs(f) / (np.sqrt(gx * gx + gy * gy) + .15 * fx / N); m = sstep(dens, dens + .25, perlin(x, y, max(2, fx // 3), fy * 3, seed + 1)) * sstep(.5, .85, np.abs(gx) / (np.sqrt(gx * gx + gy * gy) + 1e-9))
    w = wpx * (.35 + .65 * m); return (1 - sstep(w * .55, w * .55 + 1.6, d)) * m

def lichen(u, v, seed, amount=.3, fine=26):
    """crusty rosettes: crisp lobed discs with a pale rim -> mask, tone"""
    P = perlin; w = .010
    uu, vv = u + w * P(u, v, 24, 24, seed) + .4 * w * P(u, v, 60, 60, seed + 1), v + w * P(u, v, 24, 24, seed + 2) + .4 * w * P(u, v, 60, 60, seed + 3)
    out = np.zeros(u.shape); tone = np.zeros(u.shape); reg = P(u, v, 3, 3, seed + 4) + .5 * P(u, v, 7, 7, seed + 5)
    for k, f in enumerate((fine // 3, fine)):
        _, r, (mx, my) = cells(uu, vv, f, f, seed + 6 + k, 1.); d = np.hypot(mx, my); R = (.12 + .33 * r[..., 0]) * (r[..., 1] < .55) * sstep(-.1, .45, reg + amount - .3)
        m = 1 - sstep(R * .82, R + 1e-6, d); m *= R > .05; t = .55 + .45 * sstep(.35, .95, d / (R + 1e-6)) - .25 * (np.abs(P(u, v, 90, 90, seed + 9)) > .35)
        tone = np.where(m > out, t, tone); out = np.maximum(out, m)
    return out, tone

def finish_bark(name, col, h, nstr, occ, rough, geo_blur=5, desat=.32):
    """col = sRGB values, h 0..1. Writes colour / normal / ORM and the low-passed height used to displace the mesh"""
    lin = s2lin(np.clip(col, 0, 1)); g = (lin @ V3(.3, .6, .1))[..., None]; lin = np.clip(lerp(lin, g * V3(1.04, 1., .93), desat), .042, .70); save(name + '_col', lin2s(lin))
    save(name + '_nrm', normal_from(h - .35 * blur(h, 14), nstr))
    save(name + '_orm', np.stack([np.clip(occ, .15, 1), np.clip(rough, .35, 1), 0 * h], -1))
    g = blur(h, geo_blur); s = g.shape[0] // 512; np.save(os.path.join(OUT, name + '_h.npy'), g.reshape(512, s, 512, s).mean((1, 3)).astype(np.float32))
    print(name, 'mean sRGB', lin2s(lin.mean((0, 1))).round(3), 'h mean', round(float(h.mean()), 3), flush=True)

def grid(N): v, u = np.mgrid[0:N, 0:N].astype(np.float32) / N; return u, v

def bark_giant(N=2048):
    """old furrowed bark: interlacing long ridges cut by deep V furrows, split again into slabs"""
    u, v = grid(N); P = perlin
    wu = u + .040 * P(u, v, 2, 2, 1) + .018 * P(u, v, 5, 3, 2) + .0045 * P(u, v, 16, 10, 3) + .0016 * P(u, v, 50, 30, 4) + .009 * P(u, v, 9, 6, 7); wv = v + .05 * P(u, v, 5, 3, 5) + .012 * P(u, v, 20, 12, 6)
    n1, n2 = P(u, v, 5, 4, 12), P(u, v, 6, 3, 13); w1, w2 = .9 * P(u, v, 3, 2, 14), .9 * P(u, v, 3, 2, 15)
    dA, dB = stripes(wu, wv, 9, 1, w1), stripes(wu, wv, 7, -2, w2)
    rag = .045 * P(wu, wv, 40, 14, 24) + .030 * P(wu, wv, 95, 36, 25) + .016 * P(u, v, 210, 110, 26); dA = np.clip(dA + rag, 0, .5); dB = np.clip(dB + rag * .8, 0, .5)
    plate = np.minimum(furrow(dA, .30 + .16 * n1, np.clip(.86 + .6 * n2, .15, 1)), furrow(dB, .20 + .12 * n2, np.clip(.62 - .9 * n1 + .5 * P(u, v, 9, 6, 16), 0, 1)))
    dC, dD = stripes(wu, wv, 25, -1, .8 * P(u, v, 6, 4, 17)), stripes(wu, wv, 31, 2, .8 * P(u, v, 7, 5, 18)); on = sstep(-.3, .3, P(u, v, 8, 5, 22))
    slab = np.minimum(furrow(dC, .30, np.clip(.75 + .9 * P(wu, wv, 14, 5, 19), 0, 1)), furrow(dD, .22, np.clip(.45 + 1.1 * P(wu, wv, 16, 6, 20), 0, 1)))
    brk = np.maximum(breaks(wu, wv, 9, 30, -.02, .07), .75 * breaks(wu + .3, wv, 23, 34, .08, .10)); q = lambda a, b, sd: np.clip(.5 + .75 * P(wu, wv, a, b, sd), 0, 1)
    r1 = np.stack([q(10, 3, 70), q(9, 2, 71), q(6, 5, 72)], -1); r2 = np.stack([q(26, 7, 73), q(24, 6, 74), q(27, 9, 75)], -1)
    fib = P(wu, wv, 46, 4, 40); fib2 = fibre(wu, wv, 104, 9, 41); fib3 = fibre(wu, wv, 240, 26, 42); grit = fibre(u, v, 300, 300, 43)
    dome = np.clip(np.minimum(dA, dB * 1.5) / .45, 0, 1) ** .7
    top = .42 + .30 * dome + .22 * (r1[..., 0] - .5) + .15 * (r2[..., 0] - .5) * on
    top = top - .20 * (.4 + .6 * on) * (1 - slab) - .17 * brk * sstep(.3, .8, plate)
    fs = np.maximum(np.maximum(fissures(wu, wv, 28, 4, 80, 7, -.05), .8 * fissures(wu, wv, 58, 8, 82, 4.5, -.1)), .6 * fissures(wu, wv, 120, 16, 84, 2.5, -.1)) * sstep(.25, .6, plate); fib4 = fibre(wu, wv, 430, 40, 44)
    fam = .075 * fib + .055 * fib2 + .034 * fib3 + .018 * fib4 + .014 * grit - .26 * fs
    h = norm01(plate * top * 1.25 + fam * (.45 + .55 * plate), .2, 99.8); hs, hl = blur(h, 5), blur(h, 22)
    edge = np.clip((h - hs) * 6, -1, 1); cav = np.clip((h - hl) * 1.7, -1, 1)
    tone = np.clip(.14 + .52 * plate * (.6 + .4 * h) + .16 * cav + .17 * edge + .11 * fib2 + .13 * fib3 + .10 * fib4 + .08 * grit - .30 * fs, 0, 1)
    A = ramp(tone, [(0, '#383029'), (.25, '#4e433a'), (.5, '#756758'), (.75, '#9a8b78'), (1, '#c6b9a3')])        # grey-brown
    B = ramp(tone, [(0, '#392c25'), (.25, '#533f32'), (.5, '#7b604a'), (.75, '#a08263'), (1, '#c7ab88')])        # umber
    G = ramp(tone, [(0, '#363432'), (.25, '#4e4b47'), (.5, '#77736c'), (.75, '#a09b90'), (1, '#cbc6b9')])        # weathered silver
    k = np.clip(.5 + .9 * (r1[..., 1] - .5) + .5 * P(wu, wv, 5, 3, 50), 0, 1)[..., None]; col = lerp(A, B, k)
    k = (sstep(.0, .5, P(wu, wv, 4, 2, 51) + .6 * (r2[..., 1] - .5) + .3 * P(wu, wv, 30, 4, 52)) * plate * .75)[..., None]; col = lerp(col, G, k)
    col *= (1 + .10 * (r2[..., 2] - .5) * on)[..., None]; inner = (sstep(.45, .1, plate) * sstep(-.1, .5, P(u, v, 7, 4, 53)))[..., None]; col = lerp(col, col * V3(1.16, .92, .78), inner)
    L, lt = lichen(u, v, 60, .12); L = L * sstep(.55, .85, plate); lc = lerp(np.array(hexs('#8f9a80')), np.array(hexs('#c3c9b0')), lt[..., None]); lc = lerp(lc, lc * V3(1.08, 1.0, .72), (sstep(.62, .7, r1[..., 2]) * .55)[..., None])
    col = lerp(col, lc * (.72 + .45 * tone)[..., None], (L * .80)[..., None]); h = np.clip(h + .035 * L * lt, 0, 1)
    finish_bark('bark_giant', col, h, 46, .30 + .75 * np.clip(.5 * plate + .5 * hl / .62 + .3 * edge, 0, 1), .90 - .14 * np.clip(edge, 0, 1) - .06 * fib2 + .05 * L)

def bark_twist(N=2048):
    """sinewy bark of the young trees: braided cords, thin flowing splits, lenticels"""
    u, v = grid(N); P = perlin
    wu = u + .055 * P(u, v, 2, 2, 101) + .024 * P(u, v, 4, 4, 102) + .004 * P(u, v, 16, 12, 103); wv = v + .03 * P(u, v, 3, 3, 104)
    n1, n2 = P(u, v, 5, 3, 111), P(u, v, 6, 3, 113); w1, w2 = 1.2 * P(u, v, 3, 2, 114), 1.0 * P(u, v, 3, 2, 115)
    dA, dB = stripes(wu, wv, 10, 1, w1), stripes(wu, wv, 8, -1, w2)
    rag = .035 * P(wu, wv, 40, 10, 124) + .025 * P(wu, wv, 95, 26, 125) + .012 * P(u, v, 210, 90, 126); dA = np.clip(dA + rag, 0, .5); dB = np.clip(dB + rag, 0, .5)
    fs = np.maximum(np.maximum(fissures(wu, wv, 32, 3, 180, 6, -.05), .8 * fissures(wu, wv, 70, 6, 182, 4, -.1)), .6 * fissures(wu, wv, 140, 12, 184, 2.5, -.1)); f4 = fibre(wu, wv, 460, 36, 185)
    cord = np.minimum(furrow(dA, .42 + .12 * n1, np.clip(.88 + .5 * n2, .2, 1), 1.7), furrow(dB, .26 + .12 * n2, np.clip(.42 - .9 * n1, 0, 1), 1.7))
    s2 = np.minimum(furrow(stripes(wu, wv, 27, -1, .9 * P(u, v, 6, 4, 116)), .34, np.clip(.7 + .9 * P(wu, wv, 13, 4, 117), 0, 1)), furrow(stripes(wu, wv, 41, 1, .9 * P(u, v, 8, 5, 118)), .26, np.clip(.4 + 1.1 * P(wu, wv, 20, 5, 119), 0, 1)))
    q = lambda a, b, sd: np.clip(.5 + .75 * P(wu, wv, a, b, sd), 0, 1); r1 = np.stack([q(11, 2, 170), q(9, 2, 171)], -1); r2 = np.stack([q(28, 5, 173)], -1); brk = breaks(wu, wv, 7, 134, .30, .05)
    on = sstep(-.45, .2, P(u, v, 5, 4, 122)); f1, f2, f3 = P(wu, wv, 70, 4, 130), fibre(wu, wv, 150, 9, 131), fibre(wu, wv, 300, 24, 132); grit = fibre(u, v, 280, 280, 133)
    e4, r4, (lx, ly) = cells(u + .003 * P(u, v, 30, 30, 141), v, 26, 34, 140, 1.); len_ = (1 - sstep(.55, 1, np.hypot(lx / .30, ly / .085))) * (r4[..., 0] > .86) * cord      # lenticels
    peel = sstep(.18, .22, P(wu, wv, 7, 3, 150) + .25 * P(u, v, 30, 12, 151)) * sstep(.3, .6, cord)       # thin outer skin, crisp torn border
    h = cord * (.55 + .20 * (r1[..., 0] - .5) + .13 * (r2[..., 0] - .5)) - .12 * brk * cord - .20 * on * (1 - s2) * (.35 + .65 * cord) + .085 * f1 + .055 * f2 + .032 * f3 + .016 * f4 + .012 * grit - .24 * fs * cord + .02 * len_ + .055 * peel
    h = norm01(h, .2, 99.8); hs, hl = blur(h, 4), blur(h, 20); edge = np.clip((h - hs) * 7, -1, 1); cav = np.clip((h - hl) * 1.8, -1, 1)
    tone = np.clip(.12 + .50 * cord * (.55 + .45 * h) + .18 * cav + .16 * edge + .12 * f1 + .10 * f2 + .11 * f3 + .09 * f4 + .07 * grit - .28 * fs * cord, 0, 1)
    A = ramp(tone, [(0, '#392f29'), (.25, '#54463b'), (.5, '#7f6c5a'), (.75, '#a6937d'), (1, '#cfc0aa')])
    B = ramp(tone, [(0, '#3b2a24'), (.25, '#5b4033'), (.5, '#84614c'), (.75, '#a98569'), (1, '#ceb093')])
    G = ramp(tone, [(0, '#373534'), (.25, '#54514d'), (.5, '#817d75'), (.75, '#aba69a'), (1, '#d3cec1')])
    k = np.clip(.45 + 1.1 * (r1[..., 1] - .5) + .6 * P(wu, wv, 6, 2, 160), 0, 1)[..., None]; col = lerp(A, B, k); col = lerp(col, G, (peel * .72)[..., None])
    col = lerp(col, np.array(hexs('#b9a78e')) * (.7 + .4 * tone)[..., None], (len_ * .25)[..., None])
    L, lt = lichen(u, v, 170, .16, 32); L = L * sstep(.5, .8, cord); col = lerp(col, lerp(np.array(hexs('#8c977f')), np.array(hexs('#bcc4ab')), lt[..., None]) * (.72 + .45 * tone)[..., None], (L * .75)[..., None])
    finish_bark('bark_twist', col, h, 42, .32 + .75 * np.clip(.5 * cord + .5 * hl / .6 + .3 * edge, 0, 1), .86 - .14 * np.clip(edge, 0, 1) - .07 * f2 + .06 * L)

def bark_pine(N=2048):
    """scots-pine plates: stacked flakes with thin lifted borders, reddish grey"""
    u, v = grid(N); P = perlin; w = .008
    wu = u + .02 * P(u, v, 3, 3, 201) + w * P(u, v, 14, 11, 202) + .0035 * P(u, v, 50, 44, 203) + .02 * P(u, v, 7, 5, 207); wv = v + .02 * P(u, v, 3, 3, 204) + w * P(u, v, 14, 11, 205) + .0035 * P(u, v, 50, 44, 206) + .02 * P(u, v, 7, 5, 208)
    e1, r1, _ = cells(wu, wv, 8, 3, 210, 2.3, rx=3, along=3.); t1 = np.clip(e1 / (.30 + .16 * P(u, v, 6, 5, 211)), 0, 1); pl = 1 - (1 - t1) ** 2.4 * np.clip(.72 + .75 * P(u, v, 8, 6, 213), .12, 1)
    pl = np.minimum(pl, furrow(np.clip(stripes(wu, wv, 6, 1, 1.1 * P(u, v, 3, 3, 214)) + .05 * P(u, v, 60, 40, 215) + .03 * P(u, v, 130, 90, 216), 0, .5), .24 + .14 * P(u, v, 7, 5, 217), np.clip(.80 + .9 * P(u, v, 5, 4, 218), 0, 1)))
    h = pl * (.34 + .16 * r1[..., 0]); tint = r1[..., 1].copy(); lay = np.zeros_like(h)
    for k, (fx, fy, a) in enumerate(((12, 6, .30), (19, 11, .22), (33, 19, .10))):       # flakes on flakes: each cell keeps or loses a leaf of bark
        e, r, (mx, my) = cells(wu + .11 * k, wv + .07 * k, fx, fy, 220 + k, 1.4); keep = (sstep(.45, .5, r[..., 0] + .35 * P(u, v, 26, 20, 260 + k))) * pl; rim = np.clip(e / .07, 0, 1)
        h = h + a * keep * (1 - (1 - rim) ** 3) * (.75 + .25 * np.clip(-my, -1, 1)); lay = np.where(keep > .5, r[..., 1], lay); tint = lerp(tint, r[..., 1], .45 * keep)
    f = P(wu, wv, 60, 18, 230); g = P(u, v, 130, 90, 231); grit = P(u, v, 300, 300, 232); h = norm01(h + .025 * f + .018 * g + .008 * grit, .2, 99.8)
    hs, hl = blur(h, 4), blur(h, 20); edge = np.clip((h - hs) * 6, -1, 1); cav = np.clip((h - hl) * 1.6, -1, 1); tone = np.clip(.12 + .46 * pl * (.5 + .5 * h) + .24 * cav + .26 * edge + .10 * f + .10 * g + .05 * grit, 0, 1)
    A = ramp(tone, [(0, '#382f2c'), (.25, '#53453f'), (.5, '#7b6a61'), (.75, '#a19084'), (1, '#c8baad')])
    B = ramp(tone, [(0, '#3b2a25'), (.25, '#58413a'), (.5, '#806051'), (.75, '#a5826f'), (1, '#c9a894')])
    col = lerp(A, B, np.clip(.42 + 1.1 * (tint - .5) + .4 * P(u, v, 4, 4, 240), 0, 1)[..., None]); L, lt = lichen(u, v, 250, .12, 30); L = L * sstep(.6, .9, pl)
    col = lerp(col, lerp(np.array(hexs('#869089')), np.array(hexs('#b7c0b2')), lt[..., None]) * (.72 + .45 * tone)[..., None], (L * .7)[..., None])
    finish_bark('bark_pine', col, h, 46, .32 + .75 * np.clip(.5 * pl + .5 * hl / .6 + .3 * edge, 0, 1), .90 - .16 * np.clip(edge, 0, 1) + .04 * L, desat=.52)

def V3(*a): return np.array(a, float)
def hexs(h): return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]

def woodsplit(): wood(name='bark_woodsplit', stain=.22)
def wood(N=1024, name='bark_wood', stain=1.):
    # stain < 1: no large rot or grey patches, for small tiles where they would repeat as bands (the mesh paints them in vertex colour)
    """split / weathered heartwood, fibres along v, checks and rot stains"""
    u, v = grid(N); P = perlin; wu = u + .035 * P(u, v, 3, 2, 301) + .010 * P(u, v, 9, 5, 302)
    sp = np.minimum(np.clip(stripes(wu, v, 13, 1, 1.2 * P(u, v, 4, 2, 311)) / .3, 0, 1), np.clip(stripes(wu, v, 21, -1, 1.2 * P(u, v, 5, 2, 312)) / .2, 0, 1)); r = np.stack([.5 + .6 * P(wu, v, 24, 2, 313), .5 + .6 * P(wu, v, 15, 2, 314)], -1); f1, f2, f3 = P(wu, v, 34, 2, 303), fibre(wu, v, 90, 4, 304), fibre(wu, v, 190, 10, 305)
    ck = (1 - sstep(0, .10, np.abs(P(wu, v, 12, 2, 306)))) * sstep(.0, .35, P(u, v, 6, 5, 307)); h = norm01(.22 * (1 - (1 - sp) ** 2) + .28 * (r[..., 0] - .5) + .22 * f1 + .13 * f2 + .06 * f3 - .55 * ck - .22 * fissures(wu, v, 40, 3, 330, 4, -.1) - .12 * fissures(wu, v, 90, 5, 332, 2.5, -.1) + .05 * fibre(wu, v, 380, 16, 334))
    edge = np.clip((h - blur(h, 3)) * 5, -1, 1); tone = np.clip(.2 + .5 * h + .16 * edge + .16 * f1 + .1 * f2 + .10 * f3 + .07 * fibre(wu, v, 380, 16, 334), 0, 1)
    A = ramp(tone, [(0, '#3f3127'), (.3, '#735a45'), (.55, '#a1835f'), (.8, '#c4a67c'), (1, '#dcc49a')]); G = ramp(tone, [(0, '#3a3632'), (.3, '#68625b'), (.55, '#948c80'), (.8, '#b9b1a2'), (1, '#d6cfbf')])
    col = lerp(A, G, np.clip(sstep(-.15, .45, P(wu, v, 5, 2, 320) + .5 * (r[..., 1] - .5)) * .85 * stain + .30 * (1 - stain), 0, 1)[..., None]); rot = sstep(.12, .5, P(u, v, 4, 3, 321) + .25 * P(u, v, 20, 12, 322))[..., None]; col = lerp(col, col * V3(.66, .54, .46), rot * .7 * stain)
    finish_bark(name, col, h, 17, .45 + .6 * h, .84 - .1 * edge + .1 * rot[..., 0], 2, .30)

def rings(N=1024):
    """end grain, NOT tiled: centred disc uv, bark ring outside r = .93"""
    u, v = grid(N); P = perlin; x, y = u - .5 + .012 * P(u, v, 5, 5, 401) + .003 * P(u, v, 24, 24, 402), v - .5 + .012 * P(u, v, 5, 5, 403) + .003 * P(u, v, 24, 24, 404)
    r = np.hypot(x + .03, y - .02) * 2; th = np.arctan2(y, x); rr = r * (1 + .05 * np.sin(3 * th + 1) + .025 * np.sin(7 * th) + .012 * np.sin(13 * th + 2)); q = (rr ** .9) * 30 + .3 * P(u, v, 5, 5, 405); fr = q % 1; k = np.floor(q); rk = np.sin(k * 91.7) * .5 + .5
    late = sstep(.45, .97, fr) * (1 - sstep(.97, 1, fr)); tt = (th / (2 * np.pi)) % 1
    chk = np.zeros_like(r); rng = np.random.default_rng(6)
    for i in range(11):         # drying checks: thin wedges from the rim, two reach the heart
        a = rng.uniform(-math.pi, math.pi); deep = .05 if i < 2 else rng.uniform(.35, .75); d = np.abs((th - a - .035 * P(u, v, 7, 7, 410 + i) + math.pi) % (2 * math.pi) - math.pi) * r; w = .011 * sstep(deep, 1.05, r) + .002
        chk = np.maximum(chk, (1 - sstep(w * .6, w, d)) * sstep(deep, deep + .05, r))
    ray = P(tt, r * .3, 90, 2, 420) * sstep(.1, .4, r); saw = P(u + .1 * v, v * .1, 4, 9, 421); pit = P(u, v, 200, 200, 422)
    h = norm01(.34 * late + .10 * rk + .10 * ray + .12 * saw + .05 * pit + .16 * P(u, v, 7, 7, 423) - 1.1 * chk + .5, .1, 99.9); tone = np.clip(.72 - .34 * late + .16 * (rk - .5) + .08 * ray + .05 * pit + .10 * P(u, v, 6, 6, 424) - .75 * chk, 0, 1)
    A = ramp(tone, [(0, '#3a2e26'), (.35, '#79604a'), (.6, '#a58661'), (.85, '#c8a97d'), (1, '#dcc298')]); G = ramp(tone, [(0, '#393430'), (.35, '#6e655b'), (.6, '#978b7b'), (1, '#c9beaa')]); col = lerp(A, G, (sstep(-.2, .5, P(u, v, 4, 4, 425)) * .6)[..., None])
    heart = (1 - sstep(.18, .55, rr))[..., None]; col = lerp(col, col * V3(.74, .58, .47), heart * .8); rot = (sstep(.15, .5, P(u, v, 5, 5, 426)) * (1 - sstep(.2, .8, rr)))[..., None]; col = lerp(col, col * V3(.55, .46, .40), rot)
    e = sstep(.90, .95, rr)[..., None]; col = lerp(col, V3(*hexs('#4b3e34')) * (.8 + .5 * h[..., None]), e); finish_bark('bark_rings', col, h, 15, .5 + .6 * h, .85 + .08 * rot[..., 0], 2, .22)

# ---------------------------------------------------------------- leaf atlases
# leaf_broad 2048: v 0-1/8 eight single leaves (256 px cells, base down) | v 1/8-1/4 a trailing strand growing along u | v 1/4-1 four sprigs of 1024x768 growing along u
# leaf_pine  2048: four needle sprays of 1024x1024 growing along v (3 = dead, sparse)
LW, LH, LN = 256, 512, 12         # painted single-leaf sheet: 12 leaves, base down
def paint_leaf(i):
    """one hand-painted leaf -> linear rgb, alpha. 0-6 green, 7 yellowing, 8-11 dead"""
    rng = np.random.default_rng(900 + i); v, u = np.mgrid[0:LH, 0:LW].astype(np.float32); u = (u + .5) / LW; v = (v + .5) / LH; P = perlin; sd = 700 + i * 13
    t = (v - .07) / .90; bend = rng.uniform(-.05, .05); c = .5 + bend * np.sin(np.clip(t, 0, 1) * 3.1) + .012 * np.sin(t * 9 + i); x = (u - c)
    W = np.interp(t, [a for a, _ in PROFILE], [b for _, b in PROFILE]) * rng.uniform(.80, .96); W = blur(np.pad(W, ((0, 0), (0, LH - LW)), mode='edge'), 4)[:, :LW]
    nv = 8; k = .62; s = np.abs(x) / np.maximum(W, 1e-4); q = (t - .07) * nv - np.abs(x) * k * nv * 1.15 + (x > 0) * .35 + .10 * P(u, v, 5, 7, sd); fr = q % 1
    W2 = W * (1 + .045 * (np.abs(((q * 2.) % 1) - .5) * 2 - .5)) + .003 * P(u, v, 9, 14, sd + 1)                         # soft teeth, one per half vein
    d = W2 - np.abs(x); alpha = sstep(-.004, .008, d) * (t > 0) * (t < 1.0); stalk = (np.abs(x) < .013) * (t <= .06) * (v > .004); alpha = np.maximum(alpha, stalk)
    vein = (1 - sstep(.0, .055 + .05 * (1 - np.clip(s, 0, 1)), np.minimum(fr, 1 - fr))) * sstep(1.0, .75, s) * (t > .03); fr2 = (q * 4 + P(u, v, 10, 14, sd + 2)) % 1
    fine = (1 - sstep(0, .22, np.minimum(fr2, 1 - fr2))) * .30; net = np.abs(P(u, v, 26, 44, sd + 3)); mid = 1 - sstep(.007, .017 * (1.15 - .8 * np.clip(t, 0, 1)) + .002, np.abs(x))
    puff = np.sin(np.clip(fr, 0, 1) * math.pi) ** .7
    G = [('#3c5a26', '#6d9038', '#a3bb58'), ('#36562b', '#5f8a3a', '#96b75c'), ('#41602a', '#7a9c3e', '#b0c462'), ('#324f2a', '#547c39', '#8bab58'), ('#486428', '#87a53f', '#bccb68'), ('#3a5a2c', '#6a9040', '#a0bb60'), ('#44602c', '#78963c', '#adc05e'),
         ('#6a6428', '#b09a3c', '#d4c26a'), ('#4a382c', '#7a5b42', '#a88a68'), ('#59442c', '#94713f', '#c09f66'), ('#453930', '#6f5a47', '#9c876c'), ('#4e342a', '#80503c', '#b07f5e')][i]
    D, M, H = [s2lin(np.array(hexs(g))) for g in G]
    tone = .44 + .20 * (x > 0) * .6 + .16 * puff * (1 - s * .5) - .14 * sstep(.35, 0, s) * (1 - mid) + .12 * P(u, v, 4, 6, sd + 4) + .07 * P(u, v, 14, 20, sd + 5) - .05 * net - .10 * sstep(.3, 0, t)
    col = np.where(tone[..., None] < .5, lerp(D, M, np.clip(tone * 2, 0, 1)[..., None]), lerp(M, H, np.clip(tone * 2 - 1, 0, 1)[..., None]))
    col = lerp(col, H * V3(1.05, 1.05, .95), (np.clip(vein * .55 + fine * .35 * (1 - s), 0, 1))[..., None]); col = lerp(col, H * V3(1.12, 1.08, 1.0), (mid * .85)[..., None])
    rim = sstep(.030, .010, d); col = lerp(col, H * V3(1.0, 1.0, .85), (rim * .50)[..., None]); hue = P(u, v, 3, 4, sd + 6)[..., None]; col = col * (1 + hue * V3(.16, .02, -.12))
    brown = s2lin(np.array(hexs('#7a5230')))
    if i in (3, 7, 9, 11):        # nibbles, holes and scorched borders
        hole = np.zeros_like(u)
        for j in range(3 if i != 3 else 1):
            hx, hy = c + rng.uniform(-.24, .24), rng.uniform(.25, .85); r = rng.uniform(.016, .040); dd = np.hypot((u - hx) * .5, v - hy) * (1 + .35 * P(u, v, 12, 24, sd + 20 + j)); hole = np.maximum(hole, 1 - sstep(r, r * 1.12, dd)); col = lerp(col, brown, ((1 - sstep(r * 1.1, r * 1.9, dd)) * .85)[..., None])
        alpha = alpha * (1 - hole)
    if i in (7, 10): m = sstep(.05, .28, P(u, v, 5, 8, sd + 30) + .7 * (t - .62)) ; col = lerp(col, brown * (1 + .4 * P(u, v, 20, 30, sd + 31))[..., None], (m * .8)[..., None])
    if i >= 8: col *= (1 - .35 * sstep(.05, .5, P(u, v, 9, 14, sd + 32)))[..., None]
    col = np.where((stalk > 0)[..., None], H * .8, col)
    return np.clip(col, .012, .75), alpha

class Soup:
    """v/f + per-vertex linear tint and uv in the leaf sheet (uv < 0 = plain colour)"""
    def __init__(s): s.v, s.f, s.c, s.uv = [], [], [], []
    def add(s, v, f, c, uv=None):
        o = len(s.v); s.v += [tuple(p) for p in v]; s.f += [tuple(i + o for i in t) for t in f]; s.c += [tuple(x) for x in c]; s.uv += [(-1., -1.)] * len(v) if uv is None else [tuple(x) for x in uv]

PROFILE = [(0, .0), (.05, .13), (.14, .29), (.27, .41), (.42, .46), (.58, .42), (.73, .31), (.86, .165), (.95, .055), (1, .0)]

def leaf(S, p, ang, L, W, z, kind, tint, rng, tip=.0):
    """painted leaf on a folded, arched 4x4 patch"""
    d = np.array([math.sin(ang), math.cos(ang)]); n = np.array([d[1], -d[0]]); bend = rng.uniform(-.16, .16); fold = rng.uniform(.08, .22); arch = rng.uniform(.05, .22); V, F, UV = [], [], []
    for i in range(7):
        t = i / 6
        for j in range(5):
            s = j / 4 * 2 - 1; q = p + d * (t - .06) * L + n * (s * .5 * W + bend * L * t * t); V.append((q[0], q[1], z + L * (arch * math.sin(t * 2.6) * .5 + fold * abs(s) * .35 - tip * t * t))); UV.append(((kind + .02 + .96 * j / 4) / LN, .002 + .996 * t))
    for i in range(6):
        for j in range(4): a = i * 5 + j; F.append((a, a + 1, a + 6, a + 5))
    S.add(V, F, [tint] * len(V), UV)

def stem(S, pts, w0, w1, z, c0, c1):
    """round twig: 3-strip half tube, lit side to the left"""
    pts = np.array(pts, float); V, C, F = [], [], []
    for i, p in enumerate(pts):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]; d = (b - a) / (np.linalg.norm(b - a) + 1e-9); n = np.array([d[1], -d[0]]); t = i / (len(pts) - 1); w = lerp(w0, w1, t)
        for k in (-1, -.5, .5, 1): V.append((*(p + n * w * k), z + w * math.sqrt(max(0, 1 - k * k)))); C.append(lerp(c1, c0, (k + 1) / 2))
    for i in range(len(pts) - 1):
        for j in range(3): a = 4 * i + j; F.append((a, a + 1, a + 5, a + 4))
    S.add(V, F, C)

def curve(p0, ang, L, bend, n=9):
    p = np.array(p0, float); out = [p.copy()]
    for i in range(n - 1): a = ang + bend * (i / (n - 1)); p = p + np.array([math.sin(a), math.cos(a)]) * L / (n - 1); out.append(p.copy())
    return np.array(out)

BR0, BR1 = s2lin(np.array(hexs('#4a3728'))), s2lin(np.array(hexs('#8d7156')))

def sprig(S, x0, y0, w, h, kind, rng):
    """leafy twig growing along +x inside the cell (x0, y0, w, h)"""
    main = curve((x0 + .004, y0 + h * .5), math.pi / 2 + rng.uniform(-.06, .06), w * .86, rng.uniform(-.12, .12), 16); stem(S, main, .0055, .0022, .03, BR0, BR1); L0 = [.150, .132, .165, .140][kind]; leaves = []
    def along(path, t0, cnt, size, z):
        for i in range(cnt):
            t = lerp(t0, .97, i / max(cnt - 1, 1)); k = t * (len(path) - 1); j = min(int(k), len(path) - 2); q = lerp(path[j], path[j + 1], k - j); dd = path[j + 1] - path[j]; a = math.atan2(dd[0], dd[1])
            for s in (-1, 1):
                if rng.random() < .10: continue
                leaves.append((q, a + s * (lerp(1.15, .55, t) + rng.uniform(-.25, .25)), size * rng.uniform(.74, 1.12) * lerp(1., .8, t), z + rng.uniform(0, .03)))
        leaves.append((path[-1], a + rng.uniform(-.2, .2), size, z + .03))
    along(main, .03, 8, L0, .10); nb = [7, 8, 6, 8][kind]
    for i in range(nb):
        t = np.clip(lerp(.08, .74, i / (nb - 1)) + rng.uniform(-.03, .03), .04, .8); q = main[int(t * 15)]
        for s in ((1, -1) if i % 2 else (-1, 1))[:2 if kind in (1, 3) or i % 3 == 0 else 1]:
            br = curve(q, math.pi / 2 + s * (.85 + rng.uniform(-.05, .3)), h * .47 * rng.uniform(.75, 1.05) * (1 - .3 * t), -s * rng.uniform(.2, .6), 8); stem(S, br, .0045, .0018, .015, BR0, BR1); along(br, .20, 4, L0 * .90, .035 + .04 * rng.random())
    lim = lambda p, m: x0 + .001 < p[0] < x0 + w - m and y0 + m < p[1] < y0 + h - m
    for q, a, L, z in leaves:
        d = np.array([math.sin(a), math.cos(a)])
        while not (lim(q + d * L, .012) and lim(q + d * L * .5 + np.array([d[1], -d[0]]) * L * .26, .006) and lim(q + d * L * .5 - np.array([d[1], -d[0]]) * L * .26, .006)) and L > .04: L *= .9
        if L < .07: continue
        r = rng.random(); k = int(rng.integers(7)) if r < .985 else 7; leaf(S, q, a, L, L * rng.uniform(.52, .62), z, k, np.ones(3) * rng.uniform(.82, 1.12) * V3(rng.uniform(.9, 1.1), 1, rng.uniform(.9, 1.05)), rng)

def strand(S, y0, h, rng):
    """trailing strand across the full width"""
    x = np.linspace(.002, 1.985, 60); path = np.stack([x, y0 + h * .5 + .016 * np.sin(x * 9) + .008 * np.sin(x * 23)], -1); stem(S, path, .0055, .002, .02, BR0, BR1)
    for i in range(44):
        t = (i + rng.uniform(-.2, .2)) / 44 * .97 + .01; q = path[int(t * 59)]; s = 1 if i % 2 else -1; L = lerp(.125, .075, t) * rng.uniform(.82, 1.12); leaf(S, q, math.pi / 2 + s * rng.uniform(.55, 1.0), L, L * .62, .03 + .03 * rng.random(), int(rng.integers(7)), np.ones(3) * rng.uniform(.85, 1.12), rng)

def needle_cell(S, ox, oy, kind, rng):
    o = np.array([ox + .5, oy + .004]); dead = kind == 3; pal = [s2lin(np.array(hexs(c))) for c in (('#8a6a48', '#9c7a50', '#77604a', '#6f6a4c') if dead else ('#4f7a58', '#5e8a55', '#749a58', '#477058', '#86a860'))]
    main = curve(o, 0, .93, rng.uniform(-.12, .12), 24); twigs = [(main, .05, 1.0)]; n = [9, 8, 10, 7][kind]
    for i in range(n):
        t = lerp(.08, .88, i / (n - 1)); q = main[int(t * 23)]
        for s in (-1, 1):
            if rng.random() < (.12, .22, .15, .30)[kind]: continue
            L = [.44, .47, .41, .42][kind] * (math.sin(math.pi * min(1, .30 + .72 * t)) ** .8) * rng.uniform(.72, 1.06) + .05; br = curve(q, s * (.95 + rng.uniform(-.14, .2)), L, -s * rng.uniform(.25, .7), 12); twigs.append((br, .02 + .03 * rng.random(), rng.uniform(.8, 1.05)))
            if L > .22:
                for k in (5, 8): ss = rng.choice((-1, 1)); a = math.atan2(*(br[k + 1] - br[k])); twigs.append((curve(br[k], a + ss * .75, L * .32, -ss * .3, 6), .03 + .04 * rng.random(), rng.uniform(.85, 1.1)))
    for path, z, lt in twigs:
        stem(S, path, .0065, .0025, z, BR0, BR1); length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum(); cnt = int(length / (.030 if dead else .0062))
        for i in range(cnt):
            t = i / cnt; k = t * (len(path) - 1); j = int(k); q = lerp(path[j], path[j + 1], k - j); a = math.atan2(*(path[j + 1] - path[j])); tipc = 1 + .45 * sstep(.75, 1, t)
            for s in (-1, 1, 0):
                aa = a + (s * (.80 - .3 * t) if s else rng.uniform(-.5, .5)) + rng.uniform(-.2, .2); L = .050 * rng.uniform(.75, 1.2) * (1 - .25 * t); d = np.array([math.sin(aa), math.cos(aa)]); nn = np.array([d[1], -d[0]]) * .0030; e = q + d * L
                if not (ox + .008 < e[0] < ox + .992 and oy + .004 < e[1] < oy + .992): continue
                b = pal[rng.integers(len(pal))] * lt * rng.uniform(.8, 1.2) * tipc; zz = z + (.004 if s else .010) + rng.uniform(0, .004); up = L * rng.uniform(.0, .35)
                S.add([(*(q - nn * .7), zz), (*(q + nn * .7), zz), (*(q + d * L * .6 + nn), zz + up * .6), (*(q + d * L * .6 - nn), zz + up * .6), (*e, zz + up)], [(0, 1, 2, 3), (3, 2, 4)], [b * .75, b * .75, b, b * 1.15, b * V3(1.5, 1.4, 1.15)])

def single_leaves(S):
    for i, k in enumerate((0, 1, 2, 4, 6, 8, 9, 11)):
        x0, w, h = i * .25, .25, .25; V = [(x0 + w * (.04 + .92 * a), h * (.01 + .97 * b), 0) for b in (0, 1) for a in (0, 1)]; S.add(V, [(0, 1, 3, 2)], [np.ones(3)] * 4, [((k + a) / LN, b) for b in (0, 1) for a in (0, 1)])
def broad_atlas(S, rng):
    single_leaves(S); strand(S, .25, .25, rng)
    for k in range(4): sprig(S, k % 2, .5 + .75 * (k // 2), 1., .75, k, rng)
def pine_atlas(S, rng):
    for k in range(4): needle_cell(S, k % 2, k // 2, k, rng)

def bleed(rgb, a, it=7):
    """push-pull fill of colour under transparent texels"""
    lv = [(rgb * a[..., None], a.copy())]
    while lv[-1][1].shape[0] > 2:
        c, w = lv[-1]; f = lambda x: (x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]) / 4
        lv.append((f(c), f(w)))
    c, w = lv[-1]; cur = c / np.maximum(w, 1e-6)[..., None]
    for c, w in reversed(lv[:-1]):
        up = cur.repeat(2, 0).repeat(2, 1); k = np.clip(w * 4, 0, 1)[..., None]
        cur = lerp(up, c / np.maximum(w, 1e-6)[..., None], k)
    return cur

def atlas(name, fn, seed, N=2048):
    """orthographic Cycles render of the modelled sprigs under a white dome: colour * soft occlusion, no directional sunlight"""
    rng = np.random.default_rng(seed); S = Soup(); sheet = os.path.join(OUT, 'leaf_sheet.png')
    if name == 'leaf_broad':
        C = np.zeros((LH, LW * LN, 3)); A = np.zeros((LH, LW * LN))
        for i in range(LN): c, al = paint_leaf(i); C[:, i * LW:(i + 1) * LW] = lin2s(c); A[:, i * LW:(i + 1) * LW] = al
        save('leaf_sheet', C, A)
    fn(S, rng); sc = bpy.data.scenes.new('atlas'); me = bpy.data.meshes.new('atlas'); me.from_pydata(S.v, [], S.f)
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); c = np.ones((len(S.v), 4), np.float32); c[:, :3] = np.clip(np.array(S.c), 0, 2); ca.data.foreach_set('color', c.ravel())
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv); me.uv_layers.new(name='UV').data.foreach_set('uv', np.array(S.uv, np.float32)[lv].ravel()); me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    ob = bpy.data.objects.new('atlas', me); sc.collection.objects.link(ob); m = bpy.data.materials.new('atlas'); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N_, K = nt.nodes.new, nt.links.new
    at = N_('ShaderNodeVertexColor'); at.layer_name = 'Col'; df = N_('ShaderNodeBsdfDiffuse'); o = N_('ShaderNodeOutputMaterial'); out = df.outputs[0]
    if name == 'leaf_broad':
        tx = N_('ShaderNodeTexImage'); tx.image = bpy.data.images.load(sheet, check_existing=True); uv = N_('ShaderNodeUVMap'); uv.uv_map = 'UV'; K(uv.outputs[0], tx.inputs[0]); sp = N_('ShaderNodeSeparateXYZ'); K(uv.outputs[0], sp.inputs[0]); g = N_('ShaderNodeMath'); g.operation = 'GREATER_THAN'; g.inputs[1].default_value = -.5; K(sp.outputs[0], g.inputs[0])
        mu = N_('ShaderNodeMix'); mu.data_type = 'RGBA'; mu.blend_type = 'MULTIPLY'; K(g.outputs[0], mu.inputs[0]); K(at.outputs[0], mu.inputs[6]); K(tx.outputs[0], mu.inputs[7]); K(mu.outputs[2], df.inputs[0])
        al = N_('ShaderNodeMix'); K(g.outputs[0], al.inputs[0]); al.inputs[2].default_value = 1; K(tx.outputs[1], al.inputs[3]); tp = N_('ShaderNodeBsdfTransparent'); mx = N_('ShaderNodeMixShader'); K(al.outputs[0], mx.inputs[0]); K(tp.outputs[0], mx.inputs[1]); K(df.outputs[0], mx.inputs[2]); out = mx.outputs[0]
    else: K(at.outputs[0], df.inputs[0])
    K(out, o.inputs[0]); me.materials.append(m); w = bpy.data.worlds.new('atlas'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .72; sc.world = w
    cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2; cam.location = (1, 1, 5); sc.collection.objects.link(cam); sc.camera = cam
    r = sc.render; r.engine = 'CYCLES'; sc.cycles.samples = 48; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 3; sc.cycles.transparent_max_bounces = 24; r.film_transparent = True; r.resolution_x = r.resolution_y = N; r.filter_size = 1.1
    r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGBA'; r.image_settings.color_depth = '16'; sc.view_settings.view_transform = 'Standard'
    p = os.path.join(OUT, name + '_raw.png'); r.filepath = p; bpy.ops.render.render(write_still=True, scene=sc.name)
    im = bpy.data.images.load(p); px = np.empty(N * N * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(N, N, 4); bpy.data.images.remove(im); os.remove(p); bpy.data.scenes.remove(sc)
    a = px[..., 3]; rgb = bleed(px[..., :3], (a > .6) * a); save(name, lin2s(np.clip(rgb, .035, .72)), np.clip((a - .5) * 1.4 + .55, 0, 1) * (a > .02)); m = a > .5; print(name, 'coverage', m.mean(), 'mean linear', rgb[m].mean(0).round(3), flush=True)

BARKS = ('bark_giant', 'bark_twist', 'bark_pine', 'bark_wood', 'bark_woodsplit', 'bark_rings')
def leaf_broad(): atlas('leaf_broad', broad_atlas, 5)
def leaf_pine(): atlas('leaf_pine', pine_atlas, 9)
def build(name): os.makedirs(OUT, exist_ok=True); globals()[name.replace('bark_wood', 'wood').replace('bark_rings', 'rings')]()
def missing(): return [n for n in BARKS + ('leaf_broad', 'leaf_pine') if not os.path.exists(os.path.join(OUT, n + ('_orm.png' if n in BARKS else '.png')))]
def build_all():
    for n in BARKS + ('leaf_broad', 'leaf_pine'): build(n)

if __name__ == '__main__': build_all()
