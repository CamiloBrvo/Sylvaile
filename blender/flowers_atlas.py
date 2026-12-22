"""Painted 2048 atlas for flowers.glb (numpy only, original work). Slots are full-bleed and opaque: the silhouettes are geometry,
so there is nothing to halo. Row 3 (y >= 1152) is reserved for the LOD sprites that flowers.py renders from its own LOD0 meshes."""
import numpy as np, math
N = 2048; SS = 2
SLOTS = dict(
    pad=(0, 0, 640, 640), sunleaf=(640, 0, 1152, 640), poppy=(1152, 0, 1664, 512), sunray=(1664, 0, 1824, 640), lily=(1824, 0, 2048, 512),
    fmn=(1152, 512, 1280, 640), seed=(1280, 512, 1408, 640), neutral=(1408, 512, 1536, 640), dark=(1536, 512, 1664, 640), eye=(1824, 512, 2048, 640),
    bellO=(0, 640, 384, 1152), bellI=(384, 640, 768, 1152), foxleaf=(768, 640, 1024, 1152), sepal=(1024, 640, 1216, 1152), daisy=(1216, 640, 1312, 1152),
    daileaf=(1312, 640, 1472, 1152), fmnleaf=(1472, 640, 1600, 1152), stem=(1600, 640, 1696, 1152), gold=(1696, 640, 1760, 1152), popleaf=(1760, 640, 1920, 1152), padB=(1920, 640, 2048, 1152),
    foxS1=(0, 1152, 256, 2048), foxS2=(256, 1152, 480, 2048), foxR=(480, 1152, 864, 1408), foxT=(480, 1408, 864, 1792), daiR=(480, 1792, 736, 2048),
    daiT=(864, 1152, 1120, 1408), popT=(1120, 1152, 1376, 1408), daiS=(864, 1408, 1376, 1792), fmnS=(864, 1792, 1376, 2048), popS=(1376, 1152, 1888, 1664),
    fmnT=(1376, 1664, 1760, 2048), popH=(1760, 1664, 2048, 1920), daiH=(1888, 1152, 2048, 1312), popL=(1888, 1312, 2048, 1664))
SPRITES = [k for k, v in SLOTS.items() if v[1] >= 1152]
cl = lambda x, a=0., b=1.: np.clip(x, a, b)
C = lambda *c: np.array(c, np.float32) / 255
def sst(a, b, x): t = cl((x - a) / (b - a)); return t * t * (3 - 2 * t)
def mix(a, b, m): return a * (1 - m[..., None]) + b * m[..., None]
def ramp(stops, t):
    xs = [s[0] for s in stops]; return np.dstack([np.interp(t, xs, [s[1][k] / 255 for s in stops]) for k in range(3)]).astype(np.float32)

class S:
    """one slot: u -1..1 left to right, v 0..1 bottom to top, noise helpers in slot space"""
    def __init__(s, name, seed):
        x0, y0, x1, y1 = SLOTS[name]; s.w, s.h = (x1 - x0) * SS, (y1 - y0) * SS; s.r = np.random.default_rng(seed); s.name = name
        s.u, s.v = np.meshgrid((np.arange(s.w) + .5) / s.w * 2 - 1, 1 - (np.arange(s.h) + .5) / s.h); s.u = s.u.astype(np.float32); s.v = s.v.astype(np.float32)
        s.a = np.abs(s.u); s.pw, s.ph = (x1 - x0), (y1 - y0)
    def n(s, cx, cy, u=None, v=None):
        g = s.r.random((int(cy) + 3, int(cx) + 3)).astype(np.float32); X = cl(((s.u if u is None else u) + 1) / 2, 0, 1) * cx; Y = cl(s.v if v is None else v, 0, 1) * cy
        i, j = Y.astype(int), X.astype(int); f, k = Y - i, X - j; f = f * f * (3 - 2 * f); k = k * k * (3 - 2 * k)
        return (g[i, j] * (1 - k) + g[i, j + 1] * k) * (1 - f) + (g[i + 1, j] * (1 - k) + g[i + 1, j + 1] * k) * f
    def fbm(s, c, o=4):
        t = 0; q = 0
        for i in range(o): k = .55 ** i; t = t + s.n(c * 2 ** i * s.w / s.h if s.w < s.h else c * 2 ** i, c * 2 ** i * (1 if s.w < s.h else s.h / s.w)) * k; q += k
        return t / q
    def facets(s, n, st, seed):
        """crumpled-paper shading: Worley cells, each a plane with its own tilt; -1..1"""
        r = np.random.default_rng(seed); P = r.random((n, 2)) * (2, 1) - (1, 0); G = r.normal(0, 1, (n, 2)); W = np.zeros_like(s.u); out = np.zeros_like(s.u); wx = (s.n(9, 9) - .5) * .12; q = math.sqrt(n)
        for (x, y), (gx, gy), o in zip(P, G, r.uniform(-.5, .5, n)):
            dx, dy = s.u / 2 - x / 2 + wx, (s.v - y) / st + wx * .6; w = np.exp(-(dx * dx + dy * dy) * n * 3.2) + 1e-9; W += w; out += w * ((dx * gx + dy * gy) * q * .9 + o)
        out /= W
        return cl(out, -1, 1)
    def ridge(s, cx, cy): return 1 - np.abs(s.n(cx, cy) - .5) * 2

IMG = np.zeros((N, N, 4), np.float32)
def put(name, c, a=None):
    x0, y0, x1, y1 = SLOTS[name]; h, w = y1 - y0, x1 - x0
    c = np.asarray(c, np.float32); c = c.reshape(h, SS, w, SS, 3).mean((1, 3)) if c.shape[0] == h * SS else c
    IMG[y0:y1, x0:x1, :3] = cl(c, .05, .87); IMG[y0:y1, x0:x1, 3] = 1 if a is None else cl(a, 3 / 255, 1)

def leaf(name, seed, base, tip, vein, nv, slope, vpow=1.3, rib=3., ter=.5, quilt=.12, hue=.14, spots=0, long=0, edge=None, hair=0.):
    """veined blade; u is distance from the midrib in slot widths (not normalised), so the veins do not pinch at the tip"""
    s = S(name, seed); big = s.fbm(3); fi = s.fbm(40, 2); t = sst(0, 1, s.v); c = mix(C(*base)[None, None] * np.ones((s.h, s.w, 1), np.float32), C(*tip), t)
    h = (big - .5) * 2 * hue; c = c * np.dstack([1 + 1.4 * h, 1 + .5 * h, 1 - .7 * h]) * (.86 + .28 * s.fbm(8))[..., None] * (.94 + .12 * fi)[..., None]
    wob = (s.n(5, 9) - .5) * .35; vn = np.zeros_like(s.u); V = C(*vein)
    if nv:
        ph = s.v * nv - s.a ** vpow * slope + wob; f0 = np.mod(ph, 1); cell = s.h / nv / np.sqrt(1 + (slope * vpow * s.a ** (vpow - 1) * (s.h / nv) / (s.w / 2)) ** 2)
        d = np.minimum(f0, 1 - f0) * cell / SS; c = c * (1 + quilt * np.cos(2 * np.pi * (f0 - .5)) - .11 * np.exp(-((d - 3.4) / 2.2) ** 2))[..., None]
        vn = cl(1.5 - d / (1.0 + .6 * (1 - s.a))) * (.62 - .25 * s.a)
        if ter: q = np.maximum(s.ridge(26 * s.w / s.h, 26), s.ridge(34 * s.w / s.h, 34)); q = cl((q - .955) / .045) * ter; c = c * (1 - .10 * sst(.6, .96, q))[..., None]; vn = np.maximum(vn, q * .45)
    if long:                                                                             # parallel veins (grass-like blades, sepals)
        f0 = np.mod(s.u * long / (1.02 - .35 * s.v) + wob * .5, 1); d = np.minimum(f0, 1 - f0); c = c * (1 + .08 * np.cos(2 * np.pi * (f0 - .5)))[..., None]; vn = np.maximum(vn, cl(1 - d * 9) * .4)
    dm = s.a * s.pw / 2; rw = rib * (1.2 - .8 * s.v); c = c * (1 - .22 * np.exp(-((dm - rw * 1.9) / (rw * 1.0 + .6)) ** 2))[..., None]
    c = mix(c, V, cl(vn)); c = mix(c, V * 1.04, cl(1.35 - dm / rw) * .85)
    for _ in range(spots):
        x, y, q = s.r.uniform(-.9, .9), s.r.uniform(.1, .95), s.r.uniform(2, 6); d = np.hypot((s.u - x) * s.pw / 2, (s.v - y) * s.ph) * (.7 + .6 * fi); c = mix(c, C(126, 104, 54), cl(1.5 - d / q) * .55)
    if hair:
        f = np.zeros_like(s.u)
        for k in range(2): f = np.maximum(f, cl((s.ridge(70, 22) - .93) / .07))
        c = mix(c, C(196, 206, 160), f * hair)
    if edge is not None: c = mix(c, C(*edge), sst(.72, 1., s.a) * .6)
    put(name, c)

def poppy():
    s = S('poppy', 5); cr = s.fbm(7, 4); v = s.v; u = s.u
    c = ramp([(0, (150, 14, 16)), (.35, (186, 20, 16)), (.7, (208, 34, 20)), (.93, (218, 58, 30)), (1, (222, 84, 46))], cl(v + (cr - .5) * .25))
    f1 = s.n(46, 3); f2 = s.n(120, 5); c = c * (1 + .20 * (f1 - .5) + .16 * (f2 - .5))[..., None]                                  # silk threads fanning from the claw
    vn = cl((s.ridge(30, 2.2) - .90) / .10) * (1 - .5 * v); c = mix(c, C(128, 8, 18), vn * .42)
    for n, k, seed in ((60, .20, 1), (230, .15, 2)):                                                                                   # creased silk: random tilted facets
        g = s.facets(n, 1.7, seed); c = c * (1 + k * g)[..., None]
    c = mix(c, C(226, 96, 58), sst(.93, 1, np.maximum(v, s.a)) * .45)
    b = v + .10 * (f1 - .5) + .06 * (f2 - .5) + .10 * u * u; c = mix(c, C(28, 12, 26), sst(.31, .21, b)); c = mix(c, C(66, 30, 58), sst(.12, .02, b) * .7)
    put('poppy', c)
def sunray():
    s = S('sunray', 6); th = s.n(60, 4); c = ramp([(0, (206, 120, 10)), (.18, (221, 152, 12)), (.5, (222, 178, 20)), (.85, (222, 186, 34)), (1, (216, 184, 60))], s.v)
    g = np.cos(s.u * np.pi * 3.0); c = c * (.90 + .10 * g + .14 * (th - .5) + .10 * (s.fbm(6) - .5))[..., None]; d = np.abs(np.mod(s.u * 7.5 + .5 + .3 * (s.n(3, 5) - .5), 1) - .5); c = mix(c, C(176, 88, 6), cl(1 - d * 9) * (.42 - .25 * s.v))
    c = mix(c, C(176, 92, 8), sst(.12, 0, s.v) * .6); put('sunray', c)
def lily():
    s = S('lily', 7); th = s.n(80, 4); e = sst(.35, 1.05, np.maximum(s.a * .82, 0) + .55 * sst(.45, 1, s.v)); c = mix(ramp([(0, (206, 204, 160)), (.12, (214, 208, 192)), (.5, (220, 206, 208)), (1, (218, 184, 198))], s.v), C(206, 104, 148), e * .80)
    d = np.abs(np.mod(s.u * 6.5 / (1.05 - .35 * s.v ** 2) + .5 + .25 * (s.n(3, 5) - .5), 1) - .5); c = mix(c, C(196, 100, 142), cl(1 - d * 10) * .30 * sst(.02, .3, s.v)); c = c * (.95 + .10 * (th - .5) + .10 * (s.fbm(5) - .4))[..., None]
    c = c * (1 - .10 * np.exp(-(s.a / .05) ** 2))[..., None]; put('lily', c)
def daisy():
    s = S('daisy', 8); c = ramp([(0, (186, 190, 140)), (.12, (206, 206, 190)), (.5, (218, 217, 210)), (1, (220, 219, 214))], s.v); g = np.cos(s.u * np.pi * 2.6); c = c * (.93 + .06 * g + .05 * (s.n(30, 5) - .5))[..., None]
    d = np.abs(np.abs(s.u) - .38); c = mix(c, C(158, 160, 172), cl(1 - d * 9) * .42); put('daisy', c)
def bells():
    s = S('bellO', 9); c = ramp([(0, (150, 96, 116)), (.12, (164, 66, 124)), (.55, (188, 74, 144)), (.85, (206, 108, 168)), (1, (216, 152, 190))], s.v); c = c * (.92 + .16 * s.fbm(5) + .10 * (s.n(60, 4) - .5))[..., None]
    vn = cl((s.ridge(26, 1) - .93) / .07); c = mix(c, C(136, 36, 98), vn * .3); c = mix(c, C(212, 160, 190), sst(.55, .0, s.a) * sst(.1, .6, s.v) * .45); put('bellO', c)
    s = S('bellI', 10); c = mix(ramp([(0, (120, 52, 92)), (.45, (176, 100, 146)), (.8, (214, 170, 196)), (1, (218, 180, 204))], s.v), C(222, 210, 214), sst(.7, .1, s.a) * sst(.2, .6, s.v) * .85); c = c * (.94 + .12 * s.fbm(8))[..., None]
    for i in range(70):
        x = s.r.normal(0, .26); y = s.r.uniform(.3, .97); q = s.r.uniform(5, 11) * (1.15 - .5 * y)
        if abs(x) > .62: continue
        d = np.hypot((s.u - x) * s.pw / 2 * 1.25, (s.v - y) * s.ph) ; d = d * (.85 + .3 * s.n(14, 16)); c = mix(c, C(222, 214, 216), cl(1.9 - d / q) * .8); c = mix(c, C(92, 16, 56), cl((q * .80 - d) / 1.6))
    put('bellI', c)
def pad():
    s = S('pad', 11); x, y = s.u, s.v * 2 - 1; q = np.hypot(x, y); a = np.arctan2(y, x); big = s.fbm(3); fi = s.fbm(30, 3)
    c = mix(mix(C(74, 112, 50)[None, None] * np.ones((s.h, s.w, 1), np.float32), C(112, 134, 54), sst(.35, .7, big)), C(58, 98, 58), sst(.55, .2, big)); c = c * (.86 + .28 * fi)[..., None]
    k = 22; w = a / (2 * math.pi) * k + .16 * np.sin(q * 7 + a * 3); f = np.mod(w, 1); d = np.minimum(f, 1 - f) * 2 * math.pi / k * q * s.pw / 2; c = c * (1 + .10 * np.cos(2 * np.pi * (f - .5)) - .18 * np.exp(-((d - 4) / 2.6) ** 2))[..., None]
    fk = sst(.50, .95, q); d2 = np.abs(np.abs(f - .5) * 2 - (1 - .52 * fk)) * math.pi / k * q * s.pw / 2; rg = cl((np.maximum(s.ridge(30, 30), s.ridge(38, 38)) - .95) / .05)      # forks, net
    V = C(158, 176, 96); c = mix(c, V, rg * .18); c = mix(c, V, cl(1.4 - d2 / 1.2) * .36 * (q > .48)); c = mix(c, V, cl(1.7 - d / (2.2 - 1.4 * q)) * .66)
    c = mix(c, C(132, 66, 50), sst(.90, 1., q + .04 * (big - .5)) * .7); c = mix(c, C(186, 186, 112), sst(.09, .02, q) * .7)
    for _ in range(26):
        r, t, z = s.r.uniform(.2, .95), s.r.uniform(-3.1, 3.1), s.r.uniform(2, 7); dd = np.hypot(x - r * math.cos(t), y - r * math.sin(t)) * s.pw / 2 * (.6 + .8 * fi); c = mix(c, C(124, 92, 48), cl(1.5 - dd / z) * .6)
    put('pad', c)
    s = S('padB', 12); c = ramp([(0, (128, 120, 74)), (.4, (128, 74, 72)), (1, (112, 48, 58))], s.v) * (.84 + .32 * s.fbm(6))[..., None]; c = mix(c, C(168, 126, 104), cl(1.4 - s.a * s.pw / 2 / (7 - 5 * s.v)) * .8); put('padB', c)
def small():
    s = S('fmn', 13); x, y = s.u, s.v * 2 - 1; q = np.hypot(x, y); a = np.arctan2(y, x); c = ramp([(0, (92, 132, 206)), (.4, (106, 150, 216)), (.8, (118, 164, 220)), (1, (150, 178, 222))], q); c = c * (.92 + .16 * s.n(10, 10))[..., None]
    f = np.abs(np.mod(a / (2 * np.pi) * 5 * 5, 1) - .5); c = mix(c, C(74, 106, 188), cl(1 - f * 7) * .35 * sst(.3, .5, q)); c = mix(c, C(222, 220, 206), sst(.38, .28, q + .05 * np.cos(a * 5))); c = mix(c, C(222, 172, 34), sst(.25, .20, q)); c = mix(c, C(128, 78, 16), sst(.09, .05, q)); put('fmn', c)
    s = S('seed', 14); c = ramp([(0, (52, 34, 22)), (.5, (112, 72, 32)), (.8, (190, 128, 34)), (1, (222, 170, 52))], s.v) * (.86 + .28 * s.fbm(6))[..., None]; put('seed', c)
    s = S('neutral', 15); put('neutral', C(219, 219, 219)[None, None] * (.90 + .10 * s.fbm(8))[..., None])
    s = S('dark', 16); put('dark', ramp([(0, (58, 28, 48)), (.45, (44, 22, 42)), (.6, (54, 34, 60)), (1, (92, 70, 98))], s.v) * (.8 + .4 * s.fbm(12))[..., None])
    s = S('eye', 17); c = mix(ramp([(0, (176, 112, 10)), (1, (222, 172, 28))], s.v), C(206, 180, 60), s.fbm(8) * .5); put('eye', c * (.8 + .36 * s.fbm(26, 2))[..., None])
    s = S('stem', 18); c = mix(ramp([(0, (96, 112, 58)), (1, (92, 126, 58))], s.v), C(132, 152, 84), s.n(12, 3) * .7) * (.86 + .28 * s.n(40, 6))[..., None]; c = mix(c, C(128, 82, 66), sst(.6, .9, s.fbm(3)) * .5); f = cl((s.ridge(40, 60) - .95) / .05); c = mix(c, C(182, 192, 140), f * .35); put('stem', c)
    s = S('gold', 19); put('gold', ramp([(0, (208, 190, 120)), (.4, (218, 170, 48)), (.7, (222, 164, 26)), (1, (222, 182, 60))], s.v) * (.88 + .22 * s.fbm(10))[..., None])
def build():
    IMG[:] = 0; poppy(); sunray(); lily(); daisy(); bells(); pad(); small()
    leaf('sunleaf', 20, (70, 106, 46), (92, 126, 52), (150, 174, 100), 9, 3.4, 1.45, 5, .8, .09, spots=9)
    leaf('foxleaf', 21, (78, 110, 60), (98, 128, 66), (152, 172, 114), 13, 3.0, 1.3, 3.2, .8, .13, hair=.12)
    leaf('daileaf', 22, (64, 102, 44), (84, 122, 50), (140, 166, 92), 8, 2.2, 1.2, 2.2, .5, .12)
    leaf('fmnleaf', 23, (74, 112, 52), (96, 132, 60), (140, 166, 98), 3, 1.8, 1.2, 2.2, .3, .06, hair=.25)
    leaf('popleaf', 24, (64, 98, 52), (90, 122, 60), (136, 160, 100), 5, 1.8, 1.2, 2.6, .4, .07, hair=.18)
    leaf('sepal', 25, (92, 122, 58), (112, 136, 62), (150, 170, 96), 0, 1, long=5, rib=2.2, hair=.35, edge=(142, 92, 72))
    return IMG
def bleed(rgb, a):
    """push-pull: fills the colour under transparent texels"""
    H, W = a.shape; n = 1 << max(H - 1, W - 1).bit_length(); P = np.zeros((n, n, 3), np.float32); A = np.zeros((n, n), np.float32); P[:H, :W] = rgb * a[..., None]; A[:H, :W] = a; lv = [(P, A)]
    while lv[-1][0].shape[0] > 1: p, q = lv[-1]; h = p.shape[0] // 2; lv.append((p.reshape(h, 2, h, 2, 3).mean((1, 3)), q.reshape(h, 2, h, 2).mean((1, 3))))
    f = lv[-1][0] / max(1e-6, float(lv[-1][1][0, 0]))
    for p, q in lv[-2::-1]: up = f.repeat(2, 0).repeat(2, 1); w = cl(q * 4)[..., None]; f = up * (1 - w) + p / np.maximum(q, 1e-5)[..., None] * w
    return f[:H, :W]
