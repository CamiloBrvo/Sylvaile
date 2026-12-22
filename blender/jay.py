"""Eurasian jay (geai des chenes)  ->  public/models/jay.glb + blender/jay.blend
Run: Blender -b --factory-startup -P blender/jay.py      Previews: blender/jay_preview.py

Blender space: +X = bird's left, -Y = forward, +Z = up (glTF: +Z forward, +Y up). Origin = body centre.
Design coordinates are written (f, l, u) = forward, left, up  ->  P(f, l, u).
Wings: two sets of geometry. The spread wings (bones wing_upper/fore/hand/tip) fly; the folded wings
(bones wing_fold) are modelled directly on the flank for perch/peck.
Materials: feather_jay (atlas, vertex occlusion) and eye_jay (glossy, its own small texture).
`_FUR` (0..1 per vertex) tells the game where to grow short down with its shell shader. Each clip scales the unused set
down to nothing inside the body, so folded wings never cross or spike.
"""
import bpy, os, math
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEX = 2048
rng = np.random.default_rng(12)
rgb = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)
P = lambda f, l, u: np.array((l, -f, u), float)


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, col, m):
    return a + (col - a) * np.clip(m, 0, 1)[..., None]


def vnoise(x, y, seed):
    g = np.random.default_rng(seed).uniform(-1, 1, (256, 256)).astype(np.float32)
    xi = np.floor(x).astype(int); yi = np.floor(y).astype(int)
    fx = x - xi; fy = y - yi
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    G = lambda i, j: g[j % 256, i % 256]
    return ((G(xi, yi) * (1 - fx) + G(xi + 1, yi) * fx) * (1 - fy) +
            (G(xi, yi + 1) * (1 - fx) + G(xi + 1, yi + 1) * fx) * fy)


# ------------------------------------------------------------------ body loft
#        f       top     bottom  half-width
PROF = np.array([
    (-.245, .020, -.006, .022),
    (-.215, .042, -.026, .046),
    (-.150, .072, -.074, .079),
    (-.060, .093, -.113, .107),
    (.035, .104, -.124, .117),
    (.105, .112, -.108, .111),
    (.160, .127, -.072, .094),
    (.200, .156, -.028, .080),
    (.235, .188, .012, .079),
    (.275, .209, .040, .081),
    (.315, .207, .057, .075),
    (.348, .190, .071, .059),
    (.374, .166, .085, .040),
    (.392, .146, .100, .024)])


def interp(f):
    """smooth (top, bottom, width) along the body"""
    x = PROF[:, 0]; out = []
    for j in (1, 2, 3):
        y = PROF[:, j]; m = np.gradient(y, x)
        i = np.clip(np.searchsorted(x, f, 'right') - 1, 0, len(x) - 2)
        h = x[i + 1] - x[i]; t = np.clip((f - x[i]) / h, 0, 1); t2 = t * t; t3 = t2 * t
        out.append((2 * t3 - 3 * t2 + 1) * y[i] + (t3 - 2 * t2 + t) * h * m[i] + (-2 * t3 + 3 * t2) * y[i + 1] + (t3 - t2) * h * m[i + 1])
    return out


NEXP = 2.15


def body_point(f, a):
    """a = angle around, 0 = belly, pi = back; returns (f, l, u)"""
    top, bot, w = interp(f)
    uc = (top + bot) / 2; hh = (top - bot) / 2
    s, c = np.sin(a), -np.cos(a)
    l = w * np.sign(s) * np.abs(s) ** (2 / NEXP)
    u = uc + hh * np.sign(c) * np.abs(c) ** (2 / NEXP)
    return f, l, u


def flank(f, u):
    """half width of the body surface at (f,u): used to lay the folded wing on the flank"""
    ff = max(f, -.245)
    top, bot, w = interp(np.float64(ff))
    uc = (top + bot) / 2; hh = (top - bot) / 2
    q = min(abs((u - uc) / hh), 1.0)
    l = w * max(1 - q ** NEXP, 0) ** (1 / NEXP)
    floor = .012 + .040 * float(sstep(-.42, -.14, f))
    k = .012
    return float(k * np.log(np.exp(l / k) + np.exp(floor / k)))


# ------------------------------------------------------------------ texture
T_BODY = (0, 0, 2048, 1024)
FEATHERS = ['prim', 'prim_b', 'sec_w', 'sec', 'tert', 'tail', 'blue', 'brown', 'black', 'white', 'under', 'under_tail',
            'median', 'lesser', 'greater', 'under_cov']
for_tile = {k: (128 * i, 1024, 128, 512) for i, k in enumerate(FEATHERS)}
T_COV = (0, 1536, 1024, 512)
T_BEAK = (1024, 1536, 256, 256)
T_LEG = (1280, 1536, 256, 256)
T_LID = (1536, 1536, 128, 128)

C_BODY = rgb('ae7e6c'); C_BACK = rgb('8d6a5c'); C_BELLY = rgb('c9a898'); C_WHITE = rgb('eee9e0')
C_BLACK = rgb('17161a'); C_CROWN = rgb('ddd3c8'); C_BLUE = rgb('2a9be6'); C_DBLUE = rgb('10418c')
C_PALE = rgb('bfe4f8')


def hash2(i, j, seed=0):
    v = np.sin(i * 127.1 + j * 311.7 + seed * 17.17) * 43758.5453
    return (v - np.floor(v)).astype(np.float32)


def grid(tile):
    w, h = tile[2], tile[3]
    return np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h)


def blue_bars(t, x):
    """the jay's barred panel: t across the bars"""
    q = (t * 1.0) % 1.0
    c = np.zeros(t.shape + (3,), np.float32) + C_BLUE
    c = mix(c, C_PALE, sstep(.55, .68, q) * (1 - sstep(.74, .84, q)))
    c = mix(c, C_DBLUE, sstep(.0, .06, q) * (1 - sstep(.34, .44, q)))
    c = mix(c, rgb('0b0d18'), sstep(.07, .13, q) * (1 - sstep(.22, .30, q)))
    return c


def paint_body():
    U, V = grid(T_BODY)
    f = PROF[0, 0] + U * (PROF[-1, 0] - PROF[0, 0])
    _, l, u = body_point(f, V * 2 * math.pi)
    top, bot, w = interp(f)
    hv = (u - bot) / np.maximum(top - bot, 1e-5)
    al = np.abs(l)
    n1 = vnoise(f * 60, V * 90, 1); n2 = vnoise(f * 26, V * 38, 2); n3 = vnoise(f * 210, V * 250, 9)
    wob = .006 * n1 + .004 * n2 + .0025 * n3
    c = np.zeros(U.shape + (3,), np.float32) + C_BODY
    c = mix(c, C_BELLY, sstep(.45, .12, hv + wob * 4))
    c = mix(c, C_BACK, sstep(.62, .9, hv + wob * 4) * sstep(.2, .1, f))
    c = mix(c, rgb('b9826a'), sstep(.16, .2, f + wob) * sstep(.3, .25, f) * sstep(.35, .7, hv))
    # white rump and vent
    white = np.maximum(sstep(-.075, -.105, f + wob * 2) * sstep(.42, .55, hv), sstep(-.055, -.11, f + wob * 3) * sstep(.45, .3, hv))
    c = mix(c, C_WHITE, white)
    # throat
    thr = sstep(.205, .26, f + wob) * sstep(.103, .09, u + wob + (f - .3) * .08)
    c = mix(c, rgb('e9e2d8'), thr)
    # contour feathers: overlapping rounded tips, shorter on the head
    fs = np.linspace(PROF[0, 0], PROF[-1, 0], 800)
    length = np.interp(fs, [-.25, -.05, .14, .24, .32, .39], [.022, .021, .016, .0095, .0065, .0045])
    g = np.r_[0, np.cumsum(np.diff(fs) / length[1:])]
    a = -np.interp(f, fs, g) + .22 * n2 + .1 * n3
    b = V * 44 + .2 * n1
    row = np.floor(a)
    x = (b + .5 * (row % 2)) % 1 - .5
    q = (a + 1.5 * x * x) % 1                       # 0 at the root (under the row above) .. 1 at the tip
    jitter = hash2(row, np.floor(b + .5 * (row % 2)), 4) - .5
    scale = (q - .5) * .11 + jitter * .09 - .10 * sstep(.22, .0, q) + .07 * sstep(.68, .92, q) * sstep(.99, .9, q)
    soft = (1 - .45 * np.maximum(white, thr)) * (1 - .5 * sstep(.23, .33, f))
    c = c * (1 + scale * soft)[..., None]
    # crown, streaked
    cr = sstep(.225, .265, f + wob) * sstep(.168, .183, u + wob * 1.5 - (f - .3) * .12)
    c = mix(c, C_CROWN * (1 + .5 * scale)[..., None], cr)
    st = np.abs(((l + .004 * vnoise(f * 70, l * 40, 7)) / .0135) % 1.0 - .5) * 2
    br = vnoise(f * 90, l * 230, 8)
    c = mix(c, C_BLACK, cr * sstep(.5, .25, st) * sstep(-.45, .05, br) * sstep(.375, .34, f))
    # black moustache: from the gape, down and back
    t = (.385 - f) / .13
    mu = .114 - .044 * t
    mw = .005 + .012 * np.sin(np.pi * np.clip(t * .85 + .05, 0, 1))
    mm = sstep(1.12, .8, np.abs(u - mu + wob * .4) / mw) * sstep(1.08, .92, t) * sstep(.012, .03, al)
    c = mix(c, C_BLACK * (1 + 1.4 * np.maximum(scale, 0))[..., None], mm)
    # gape line, running back from the beak, and nostril bristles
    gu = .1195 - .10 * np.maximum(.372 - f, 0)
    gape = sstep(.0030, .0012, np.abs(u - gu)) * sstep(.338, .352, f)
    c = mix(c, rgb('cbb3a4'), sstep(.0030, .0012, np.abs(u - gu - .0042)) * sstep(.345, .36, f) * .6)
    c = mix(c, rgb('1d1517'), gape)
    bristle = sstep(.360, .378, f + .006 * n3) * sstep(.128, .136, u)
    c = mix(c, rgb('5a453c'), bristle * (.55 + .45 * sstep(-.2, .3, vnoise(V * 500, f * 90, 6))))
    # soft brown shading around the eye
    de = np.hypot(f - .308, u - .150)
    c = mix(c, rgb('6b5048'), sstep(.032, .017, de) * sstep(.03, .05, al) * .6)
    # barbs running along the body
    stroke = vnoise(f * 90 + .6 * n2, V * 300, 3) * .6 + vnoise(f * 200, V * 600, 4) * .4
    c = c * (1 + .09 * stroke * soft + .04 * n2)[..., None]
    return c


def paint_cov():
    """spread wing covert surface: U = body -> hand, V = leading -> trailing edge"""
    U, V = grid(T_COV)
    n = vnoise(U * 40, V * 60, 11)
    c = np.zeros(U.shape + (3,), np.float32) + rgb('9b6f5e')
    c = mix(c, rgb('b48674'), sstep(.3, 0, V))
    c = mix(c, rgb('8a4c38'), sstep(.4, .7, V) * sstep(.45, .2, U))
    c = mix(c, C_BLACK, sstep(.6, .72, V + .03 * n) * sstep(.25, .38, U))
    c = mix(c, C_BLACK, sstep(.86, .92, U))
    c = mix(c, C_BLACK, sstep(.5, .56, U) * sstep(.14, .08, V) * sstep(.68, .76, U))
    # rows of small rounded feathers
    row = V * 11 + .15 * n; col = U * 34 + .5 * (np.floor(row) % 2)
    x = col % 1 - .5; q = (row - 1.4 * (.25 - x * x)) % 1
    scale = (q - .5) * .2 - .18 * sstep(.2, 0, q) + .12 * sstep(.65, .9, q)
    blue = sstep(.50, .54, U + .012 * n) * sstep(.90, .85, U) * sstep(.14, .2, V + .02 * n)
    c = c * (1 + scale * (1 - blue))[..., None]
    # the barred patch: every small feather carries its own bars
    fid = np.floor(V * 7 + .12 * n)
    bars = blue_bars(U * 30 + .37 * fid, V)
    c = mix(c, bars, blue)
    edge = (V * 7 + .12 * n) % 1
    c = c * (1 - .45 * blue * sstep(.14, .02, edge))[..., None]
    c = c * (1 + .07 * vnoise(U * 90, V * 260, 12))[..., None]
    return c


def paint_feather(kind):
    U, V = grid(for_tile[kind])          # U: outer vane -> inner vane, V: root -> tip
    x = (U - .5) * 2
    seed = 30 + FEATHERS.index(kind)
    n = vnoise(U * 8, V * 30, seed)
    black = np.zeros(U.shape + (3,), np.float32) + C_BLACK
    rim = rgb('5d5a62'); shaft_col = rgb('6e6058'); rim_amount = .7
    if kind in ('prim', 'prim_b'):
        c = mix(black, rgb('34302f'), sstep(.3, 1, V) * .6)
        if kind == 'prim_b':
            c = mix(c, rgb('c3c7ce'), sstep(-.12, -.5, x) * sstep(.12, .25, V) * sstep(.82, .6, V))
        else:
            c = mix(c, rgb('777b84'), sstep(-.45, -.85, x) * sstep(.1, .3, V) * sstep(.9, .7, V))
    elif kind == 'sec_w':
        c = mix(black, C_WHITE, sstep(.2, .23, V) * sstep(.60, .56, V + .04 * x) * sstep(.45, .2, x))
        c = mix(c, blue_bars(V * 18, U), sstep(.21, .18, V) * sstep(.3, -.1, x))
    elif kind == 'sec':
        c = mix(black, rgb('2c3452'), sstep(.1, -.7, x) * sstep(.6, .15, V))
    elif kind == 'tert':
        c = mix(np.zeros_like(black) + rgb('83402c'), C_BLACK, sstep(.5, .66, V + .1 * np.abs(x) + .03 * n))
        rim = rgb('9a6552'); rim_amount = .45
    elif kind == 'tail':
        bars = sstep(.2, .8, .5 + .5 * np.sin(V * 100 - x))
        c = mix(black, rgb('485060'), bars * sstep(.42, .08, V))
        rim_amount = .45
        c = mix(c, rgb('2b2a31'), sstep(.6, 1, V) * .5)
    elif kind == 'blue':
        # crisp bars across the outer vane, dark inner vane
        c = blue_bars(V * 7.5 - .42 * x + .12 * x * x, U)
        c = mix(c, rgb('16161e'), sstep(.6, .85, x))
        c = mix(c, C_BLACK, sstep(.88, .93, V))
        rim = rgb('6fb6ea'); shaft_col = rgb('1a3a7c'); rim_amount = .25
    elif kind == 'greater':
        c = mix(black, blue_bars(V * 14, U), sstep(.3, -.2, x) * sstep(.5, .4, V))
    elif kind == 'median':
        c = mix(np.zeros_like(black) + rgb('8d4f3b'), rgb('9c6450'), sstep(.3, 1, V))
        c = mix(c, rgb('a06c5a'), sstep(.3, 0, V))
        rim = rgb('b08372'); shaft_col = rgb('6e3a2c'); rim_amount = .55
    elif kind in ('brown', 'lesser'):
        c = np.zeros_like(black) + rgb('a87a68')
        c = mix(c, rgb('a27565'), sstep(.2, .8, V) if kind == 'lesser' else sstep(.55, 1, V))
        rim = rgb('bb9282'); shaft_col = rgb('8d6759'); rim_amount = .22
    elif kind == 'black':
        c = mix(black, rgb('35323a'), sstep(.3, 1, V) * .6)
    elif kind == 'white':
        c = mix(np.zeros_like(black) + C_WHITE, C_BLACK, sstep(.74, .82, V))
        rim = rgb('bdb8b2')
    elif kind == 'under':
        c = mix(np.zeros_like(black) + rgb('8f8c90'), rgb('5e5b61'), sstep(.55, .95, V))
        c = mix(c, rgb('a9a6a8'), sstep(.0, .8, x) * sstep(.8, .2, V))
        rim = rgb('b6b3b6'); shaft_col = rgb('cfc8c0')
    elif kind == 'under_tail':
        c = mix(np.zeros_like(black) + rgb('47464c'), rgb('6a6a73'), sstep(.3, .7, .5 + .5 * np.sin(V * 120)) * sstep(.4, .1, V))
        rim = rgb('6f6d75'); shaft_col = rgb('a39a92')
    else:                                               # under the coverts
        c = np.zeros_like(black) + rgb('a89489')
        row = V * 12; q = (row - 1.3 * (.25 - ((U * 5 + .5 * np.floor(row)) % 1 - .5) ** 2)) % 1
        c = c * (1 + (q - .5) * .16)[..., None]
        rim_amount = 0; shaft_col = rgb('a89489')
    # barbs slanting from the shaft, the shaft itself, a fine lighter rim that separates the layers
    barbs = vnoise(U * 14, (V - .11 * np.abs(x + .06)) * 230, seed + 40)
    split = sstep(.55, .8, vnoise((V - .11 * np.abs(x)) * 46, x * 2, seed + 60)) * sstep(.45, .9, np.abs(x))
    soft_k = .5 if kind in ('lesser', 'median', 'brown') else 1.
    c = c * (1 + soft_k * (.17 * barbs - .25 * split) + .05 * n)[..., None]
    sh = sstep(.07, .025, np.abs(x + .06) - .025 * (1 - V)) * sstep(.97, .7, V) * (soft_k * 2 - 1 if soft_k < 1 else 1)
    c = mix(c, c * .25 + shaft_col * .75, sh * .9)
    c = c * (1 - .25 * sstep(.14, .08, np.abs(x + .06)) * sstep(.05, .09, np.abs(x + .06)))[..., None]
    edge = np.maximum(sstep(.76, .9, np.abs(x)), sstep(.95, .985, V))
    c = mix(c, rim, edge * rim_amount)
    return c


def paint_beak():
    """U = base -> tip, V = around the half ring (0 and 1 are the cutting edges)"""
    U, V = grid(T_BEAK)
    edge = np.minimum(V, 1 - V)
    c = np.zeros(U.shape + (3,), np.float32) + rgb('343034')
    c = mix(c, rgb('6a5a52'), sstep(.45, 0, U) * .7)
    c = mix(c, rgb('161317'), sstep(.6, 1, U))
    c = mix(c, rgb('57525a'), sstep(.32, .5, edge) * sstep(.9, .5, U) * .6)     # ridge
    c = mix(c, rgb('8d7a70'), sstep(.17, .10, edge) * sstep(.95, .55, U))       # pale cutting edge
    c = mix(c, rgb('0a080a'), sstep(.055, .025, edge))                          # gape line
    nost = np.hypot((U - .2) / .09, (edge - .27) / .05)
    c = mix(c, rgb('0c0a0c'), sstep(1.1, .7, nost))
    return c * (1 + .08 * vnoise(U * 12, V * 90, 50))[..., None]


def make_eye():
    """radial eye map: r = angle from the optical axis. No painted highlight: the game lights it."""
    N = 256
    g = (np.arange(N) + .5) / N * 2 - 1
    x, y = np.meshgrid(g.astype(np.float32), g.astype(np.float32))
    r = np.hypot(x, y); th = np.arctan2(y, x)
    c = np.zeros((N, N, 3), np.float32) + rgb('a9c3d0')
    c = mix(c, rgb('cfdde3'), sstep(.5, .38, r))                                 # pale collar round the pupil
    c = mix(c, rgb('7795a8'), sstep(.55, .76, r))
    c = c * (1 + .13 * vnoise(th * 17, r * 6, 51) + .08 * vnoise(x * 26, y * 26, 53))[..., None]
    c = mix(c, rgb('6b4a44'), sstep(.55, .9, vnoise(th * 9, r * 9, 54)) * sstep(.55, .7, r) * .5)
    c = mix(c, rgb('1b1214'), sstep(.73, .80, r))                                # thin dark rim
    c = mix(c, rgb('050406'), sstep(.385, .345, r))                              # pupil
    im = bpy.data.images.new('jay_eye', N, N, alpha=False)
    a = np.ones((N, N, 4), np.float32); a[..., :3] = np.clip(c, 0, 1)
    im.pixels.foreach_set(a.ravel()); im.update(); im.pack()
    return im


def paint_leg():
    U, V = grid(T_LEG)
    c = np.zeros(U.shape + (3,), np.float32) + rgb('9a7768')
    c = c * (1 - .28 * sstep(.6, 1, np.abs(np.sin(V * 70))) + .1 * vnoise(U * 30, V * 40, 52))[..., None]
    c = mix(c, rgb('2e2523'), sstep(.5, .55, U))      # claws use U > .55
    return c


def make_texture():
    img = np.zeros((TEX, TEX, 3), np.float32) + C_BACK

    def put(t, a):
        x, y, w, h = t; img[y:y + h, x:x + w] = a
    put(T_BODY, paint_body()); put(T_COV, paint_cov())
    for k in FEATHERS: put(for_tile[k], paint_feather(k))
    put(T_BEAK, paint_beak()); put(T_LEG, paint_leg())
    put(T_LID, np.zeros((128, 128, 3), np.float32) + rgb('2a1c1d'))
    img = np.clip(img, 0, 1)
    im = bpy.data.images.new('jay_albedo', TEX, TEX, alpha=False)
    a = np.ones((TEX, TEX, 4), np.float32); a[..., :3] = img
    im.pixels.foreach_set(a.ravel()); im.update(); im.pack()
    return im


def tuv(tile, u, v):
    x, y, w, h = tile
    return ((x + 2 + np.clip(u, 0, 1) * (w - 4)) / TEX, (y + 2 + np.clip(v, 0, 1) * (h - 4)) / TEX)


# ------------------------------------------------------------------ mesh builder
class Mesh:
    def __init__(self):
        self.V = []; self.F = []; self.UV = []; self.W = []; self.G = []; self.MAT = []

    def v(self, p, w, group):
        self.V.append(np.asarray(p, float)); self.W.append(w); self.G.append(group)
        return len(self.V) - 1

    def f(self, idx, uvs, out=None, mat=0):
        """add a face; `out` = rough outward direction used to fix the winding"""
        idx = list(idx); uvs = list(uvs)
        keep = []
        for k, i in enumerate(idx):
            if i not in [idx[j] for j in keep]: keep.append(k)
        idx = [idx[k] for k in keep]; uvs = [uvs[k] for k in keep]
        if len(idx) < 3: return
        if out is not None:
            q = [self.V[i] for i in idx]; n = np.zeros(3)
            for k in range(len(q)): n += np.cross(q[k], q[(k + 1) % len(q)])
            if n @ np.asarray(out) < 0: idx = idx[::-1]; uvs = uvs[::-1]
        self.F.append(idx); self.UV.append(uvs); self.MAT.append(mat)

    def tris(self):
        return sum(len(f) - 2 for f in self.F)


def mirror(w):
    return {k.replace('_l', '_r') if k.endswith('_l') else k: v for k, v in w.items()}


# ------------------------------------------------------------------ parts
def body(M):
    nr, na = 48, 34
    fs = PROF[0, 0] + (PROF[-1, 0] - PROF[0, 0]) * np.linspace(0, 1, nr)
    ids = []
    for f in fs:
        row = []
        for j in range(na):
            a = 2 * math.pi * j / na
            _, l, u = body_point(f, a)
            wn = float(sstep(.15, .215, f)); wh = float(sstep(.225, .265, f))
            w = {'spine': 1 - wn, 'neck': wn * (1 - wh), 'head': wn * wh}
            if f < -.17: w = {'spine': float(sstep(-.25, -.17, f)), 'tail': 1 - float(sstep(-.25, -.17, f))}
            row.append(M.v(P(f, l, u), w, 'body'))
        ids.append(row)
    U = lambda i: (fs[i] - fs[0]) / (fs[-1] - fs[0])
    for i in range(nr - 1):
        for j in range(na):
            k = (j + 1) % na
            q = [ids[i][j], ids[i + 1][j], ids[i + 1][k], ids[i][k]]
            uv = [tuv(T_BODY, U(i), j / na), tuv(T_BODY, U(i + 1), j / na), tuv(T_BODY, U(i + 1), (j + 1) / na), tuv(T_BODY, U(i), (j + 1) / na)]
            c = sum(M.V[x] for x in q) / 4
            top, bot, _ = interp(np.float64(-c[1]))
            M.f(q, uv, c - np.array((0, c[1], (top + bot) / 2)))
    for i, d, fo in ((0, -.006, (0, 1, 0)), (nr - 1, .004, (0, -1, 0))):
        top, bot, _ = interp(fs[i])
        ce = M.v(P(fs[i] + d, 0, (top + bot) / 2), M.W[ids[i][0]], 'body')
        for j in range(na):
            M.f([ids[i][j], ids[i][(j + 1) % na], ce],
                [tuv(T_BODY, U(i), j / na), tuv(T_BODY, U(i), (j + 1) / na), tuv(T_BODY, U(i), (j + .5) / na)], fo)


def beak(M):
    def mandible(sections, bone, lower):
        rows = []; na = 13
        for f, mouth, h, w in sections:
            row = []
            for j in range(na):
                a = math.pi * j / (na - 1)        # half ring from one side over the top (or bottom)
                l = w * math.cos(a)
                u = mouth + (-1 if lower else 1) * h * math.sin(a) ** .85
                row.append(M.v(P(f, l, u), {bone: 1.}, 'beak'))
            rows.append(row)
        n = len(rows)
        for i in range(n - 1):
            for j in range(na):
                k = (j + 1) % na
                q = [rows[i][j], rows[i + 1][j], rows[i + 1][k], rows[i][k]]
                uv = [tuv(T_BEAK, i / (n - 1), j / na), tuv(T_BEAK, (i + 1) / (n - 1), j / na),
                      tuv(T_BEAK, (i + 1) / (n - 1), (j + 1) / na), tuv(T_BEAK, i / (n - 1), (j + 1) / na)]
                c = sum(M.V[x] for x in q) / 4
                flat = j == na - 1
                mo = sections[i][1]
                out = np.array((0, 0, 1 if lower else -1)) if flat else np.array((c[0], 0, c[2] - mo))
                M.f(q, uv, out)
    #          f      mouth  height  halfwidth
    mandible([(.366, .1200, .030, .0265), (.386, .1215, .0285, .0232), (.405, .1222, .0250, .0185), (.424, .1215, .0208, .0140),
              (.440, .1195, .0165, .0098), (.452, .1158, .0118, .0062), (.459, .1108, .0078, .0035), (.4625, .1045, .0030, .0012),
              (.4628, .1010, .0004, .0003)], 'head', False)
    mandible([(.362, .1178, .0215, .0235), (.388, .1192, .0180, .0188), (.410, .1200, .0135, .0132), (.429, .1194, .0092, .0082),
              (.442, .1178, .0050, .0042), (.449, .1165, .0006, .0006)], 'beak', True)


def eyes(M):
    """glossy eyeball (material eye_jay) inside a thin dark lid ring (feather material)"""
    R = .0162; TH = math.radians(58)
    for s in (1, -1):
        c = P(.308, s * .0648, .150)
        ax = np.array((s * .94, -.34, .05)); ax /= np.linalg.norm(ax)
        e1 = np.cross((0, 0, 1), ax); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
        na, nr = 18, 6
        ring = lambda th, rad, j, n: c + rad * (math.cos(th) * ax + math.sin(th) * (math.cos(2 * math.pi * j / n) * e1 + math.sin(2 * math.pi * j / n) * e2))
        rows = [[M.v(ring(TH * (i + 1) / nr, R, j, na), {'head': 1.}, 'eye') for j in range(na)] for i in range(nr)]
        top = M.v(c + R * ax, {'head': 1.}, 'eye')

        def uv(v):
            d = M.V[v] - c
            a, b = d @ e1, d @ e2
            rr = math.acos(max(-1., min(1., (d @ ax) / R))) / TH / 2
            h = math.hypot(a, b) or 1.
            return (.5 + rr * a / h, .5 + rr * b / h)
        for j in range(na):
            k = (j + 1) % na
            M.f([top, rows[0][j], rows[0][k]], [uv(top), uv(rows[0][j]), uv(rows[0][k])], ax, mat=1)
            for i in range(nr - 1):
                q = [rows[i][j], rows[i + 1][j], rows[i + 1][k], rows[i][k]]
                M.f(q, [uv(x) for x in q], sum(M.V[x] for x in q) / 4 - c, mat=1)
        # lid: a slim torus hugging the visible edge of the eyeball
        nl, nt = 18, 5; tube_r = .0021
        lid = []
        for j in range(nl):
            p = ring(TH * .93, R, j, nl)
            out = (p - c) / np.linalg.norm(p - c)
            rad = p - (c + ax * ((p - c) @ ax)); rad /= np.linalg.norm(rad)
            lid.append([M.v(p + tube_r * (math.cos(2 * math.pi * k / nt) * out + math.sin(2 * math.pi * k / nt) * rad), {'head': 1.}, 'eye') for k in range(nt)])
        for j in range(nl):
            for k in range(nt):
                q = [lid[j][k], lid[(j + 1) % nl][k], lid[(j + 1) % nl][(k + 1) % nt], lid[j][(k + 1) % nt]]
                mid = sum(M.V[x] for x in q) / 4
                core = ring(TH * .93, R, j + .5, nl)
                M.f(q, [tuv(T_LID, .5, .5)] * 4, mid - core)


def blade(M, pts, widths, tile, weight, group, up=(0, 0, 1), ridge=.0035, under=None, thick=.0022):
    """a flight feather: outer vane, raised shaft, inner vane. `under` adds the second, paler face."""
    pts = np.asarray(pts, float); n = len(pts)
    up = np.asarray(up, float)
    faces = [(1, tile)] + ([(-1, under)] if under else [])
    for face, tl in faces:
        rows = []
        for i in range(n):
            t = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]; t /= np.linalg.norm(t)
            side = np.cross(t, up); side /= np.linalg.norm(side)
            if side[1] > 0: side = -side          # "outer vane" toward the front
            a, b = widths[i]
            drop = up * ridge * .5 * min(1, (a + b) / .03)
            mid = up * ridge * (1 - .6 * i / n)
            if face < 0: mid = mid - up * thick * (1 - .8 * i / (n - 1))
            row = [pts[i] + side * a - drop, pts[i] + mid, pts[i] - side * b - drop]
            rows.append([M.v(p, weight, group) for p in row])
        for i in range(n - 1):
            for k in range(2):
                q = [rows[i][k], rows[i + 1][k], rows[i + 1][k + 1], rows[i][k + 1]]
                us = (k * .5, (k + 1) * .5)
                uv = [tuv(tl, us[0], i / (n - 1)), tuv(tl, us[0], (i + 1) / (n - 1)),
                      tuv(tl, us[1], (i + 1) / (n - 1)), tuv(tl, us[1], i / (n - 1))]
                M.f(q, uv, up * face)


def feather_line(a, b, n=6, bend=(0, 0, 0)):
    t = np.linspace(0, 1, n)[:, None]
    return a + (b - a) * t + np.asarray(bend) * np.sin(math.pi * t)


def shape(wmax, n=6, outer=.42, tip=.25, root=.55):
    out = []
    for i in range(n):
        t = i / (n - 1)
        w = wmax * (root + (1 - root) * math.sin(min(t * 1.8, 1) * math.pi / 2))
        if t > .62: w *= tip + (1 - tip) * math.sqrt(max(1 - ((t - .62) / .38) ** 2, 0))
        out.append((w * outer, w * (1 - outer)))
    out[-1] = (wmax * .05, wmax * .08)
    return out


# spread wing skeleton (left side), (f, l, u)
SH = P(.085, .070, .055); EL = P(.040, .200, .062); WR = P(.098, .335, .064); HA = P(.088, .450, .064)


def span_weight(l):
    a = float(sstep(.17, .24, l)); b = float(sstep(.31, .37, l))
    w = {'wing_upper_l': 1 - a, 'wing_fore_l': a * (1 - b), 'wing_hand_l': a * b}
    return {k: v for k, v in w.items() if v > .001}


def spread_wing(M):
    G = 'wing_l'
    # primaries, outermost first: root (f,l), tip (f,l), width, bone share of the tip bone
    prim = [((.095, .445), (.098, .655), .042, 1.0), ((.088, .435), (.060, .728), .047, 1.0),
            ((.080, .422), (.004, .750), .052, .85), ((.072, .408), (-.062, .737), .056, .65),
            ((.066, .394), (-.124, .698), .059, .45), ((.060, .380), (-.176, .640), .060, .25),
            ((.055, .366), (-.212, .575), .060, .10), ((.052, .352), (-.232, .512), .060, 0),
            ((.050, .340), (-.243, .452), .060, 0)]
    for i, (r, t, w, k) in enumerate(prim):
        a = P(r[0], r[1], .058 - i * .0016); b = P(t[0], t[1], .066 - i * .0022)
        outer = .34 if i < 6 else .45
        blade(M, feather_line(a, b, 7, (0, -.012 * (i < 4), .008)), shape(w, 7, outer, .2 if i < 5 else .45),
              for_tile['prim_b' if 2 <= i <= 6 else 'prim'], {'wing_tip_l': k, 'wing_hand_l': 1 - k} if k else {'wing_hand_l': 1.}, G,
              under=for_tile['under'])
    # secondaries, from wrist to elbow
    for i in range(8):
        t = i / 7
        rl = .335 - .150 * t; rf = .075 - .035 * t + .012 * (1 - t)
        a = P(rf - .03, rl, .050 - .001 * i); b = P(-.232 + .028 * t ** 2, .415 - .262 * t, .047 - .0005 * i)
        w = span_weight(rl)
        blade(M, feather_line(a, b, 6, (0, 0, .006)), shape(.058, 6, .45, .55), for_tile['sec_w' if i < 5 else 'sec'], w, G, under=for_tile['under'])
    # tertials close to the body
    for i, (a, b) in enumerate((((.02, .160), (-.215, .140)), ((.02, .125), (-.200, .100)), ((.015, .095), (-.170, .065)))):
        blade(M, feather_line(P(a[0], a[1], .056 + .003 * i), P(b[0], b[1], .048 + .004 * i), 6, (0, 0, .006)),
              shape(.052, 6, .5, .5), for_tile['tert'], {'wing_upper_l': 1.}, G, under=for_tile['under'])
    # greater coverts over the flight feather bases (both faces of the wing edge stay closed)
    for i in range(13):
        t = i / 12
        rl = .12 + .34 * t
        rf = float(np.interp(rl, [.1, .2, .34, .46], [.035, .022, .060, .075]))
        tl = rl + .012 + .045 * t
        tf = rf - .105 + .030 * t
        kind = 'white' if i in (4, 5) else ('blue' if i >= 7 else 'greater' if i in (3, 6) else 'median')
        w = span_weight(rl)
        blade(M, feather_line(P(rf, rl, .069), P(tf, tl, .060 - .0003 * i), 4, (0, 0, .006)), shape(.042, 4, .5, .5, .75),
              for_tile[kind], w, G, ridge=.002, under=for_tile['under_cov'], thick=.0015)
    # covert surface: rounded leading edge, upper and lower skin
    ls = np.array([.055, .10, .15, .20, .245, .29, .335, .38, .42, .455, .49])
    lead = np.interp(ls, [.05, .14, .24, .34, .40, .49], [.092, .108, .108, .140, .128, .105])
    rear = np.interp(ls, [.05, .14, .24, .34, .43, .49], [-.070, -.052, -.030, .006, .052, .086])
    thick = np.interp(ls, [.05, .24, .36, .49], [.030, .026, .019, .004])
    cs = np.array([0, .05, .16, .36, .62, 1.0])
    skins = []
    for sign in (1, -1):
        rows = []
        for i, l in enumerate(ls):
            row = []
            for j, c in enumerate(cs):
                prof = math.sqrt(min(c / .16, 1)) * (1 - .9 * max(c - .16, 0) / .84)
                u = .061 + thick[i] * (prof if sign > 0 else -.38 * prof)
                if j == 0 and sign < 0: row.append(skins[0][i][0]); continue
                row.append(M.v(P(lead[i] + (rear[i] - lead[i]) * c, l, u), span_weight(l), G))
            rows.append(row)
        skins.append(rows)
        for i in range(len(ls) - 1):
            for j in range(len(cs) - 1):
                q = [rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]]
                s = lambda k: (ls[k] - ls[0]) / (ls[-1] - ls[0])
                uv = [tuv(T_COV, s(i), cs[j]), tuv(T_COV, s(i + 1), cs[j]), tuv(T_COV, s(i + 1), cs[j + 1]), tuv(T_COV, s(i), cs[j + 1])]
                if sign < 0:                       # under wing: pale grey-brown
                    uv = [tuv(for_tile['under_cov'], s(k), cs[m]) for k, m in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
                M.f(q, uv, (0, 0, sign))


def on_flank(f, u, off):
    """point `off` above the body surface, measured along the surface normal of the cross-section"""
    top, bot, w = interp(np.float64(max(f, -.245)))
    uc = (top + bot) / 2; hh = (top - bot) / 2
    l = flank(f, u)
    q = max(-.93, min(.93, (u - uc) / hh))
    nl = (max(1 - abs(q) ** NEXP, 0) ** (1 / NEXP)) ** (NEXP - 1) / w
    nu = math.copysign(abs(q) ** (NEXP - 1), q) / hh
    k = math.hypot(nl, nu)
    return P(f, l + off * nl / k, u + off * nu / k)


def folded_wing(M):
    """overlapping feathers laid on the flank, each layer a little higher than the one it covers"""
    G = 'fold_l'; W = {'wing_fold_l': 1.}

    def feather(ctrl, width, kind, off, n=6, root=.7, tip=.35, round_=.6, outer=.45, v0=0., v1=1.):
        ctrl = np.array(ctrl, float)
        t = np.linspace(0, 1, n); t = t + .12 * np.sin(math.pi * t) * t      # more rings near the tip
        t /= t[-1]
        if len(ctrl) == 3:
            fu = ((1 - t)[:, None] ** 2 * ctrl[0] + 2 * (t * (1 - t))[:, None] * (2 * ctrl[1] - (ctrl[0] + ctrl[2]) / 2) + (t ** 2)[:, None] * ctrl[2])
        else:
            fu = ctrl[0] + (ctrl[1] - ctrl[0]) * t[:, None]
        rows = []
        for i in range(n):
            d = fu[min(i + 1, n - 1)] - fu[max(i - 1, 0)]; d /= np.linalg.norm(d)
            side = np.array((d[1], -d[0]))
            if side[1] > 0: side = -side          # outer vane = lower side
            w = width * (root + (1 - root) * math.sin(min(t[i] * 2, 1) * math.pi / 2))
            if t[i] > round_: w *= tip + (1 - tip) * math.sqrt(max(1 - ((t[i] - round_) / (1 - round_)) ** 2, 0))
            if i == n - 1: w = width * .08
            row = []
            for k, (du, lift) in enumerate(((side * w * outer, -.0004), (side * 0, .0011), (-side * w * (1 - outer), -.0002))):
                f, u = fu[i] + du
                merge = float(sstep(.165, .085, f))           # melt into the body at the shoulder
                row.append(M.v(on_flank(f, u, .0018 + (off + lift) * merge), W, G))
            rows.append(row)
        for i in range(n - 1):
            for k in range(2):
                q = [rows[i][k], rows[i + 1][k], rows[i + 1][k + 1], rows[i][k + 1]]
                us = (0., .47) if k == 0 else (.47, 1.)
                va, vb = v0 + (v1 - v0) * t[i], v0 + (v1 - v0) * t[i + 1]
                uv = [tuv(for_tile[kind], us[0], va), tuv(for_tile[kind], us[0], vb),
                      tuv(for_tile[kind], us[1], vb), tuv(for_tile[kind], us[1], va)]
                M.f(q, uv, (1, 0, 0))

    # primaries: long, dark, crossing above the tail
    for i in range(6):
        feather([(-.02 - .012 * i, -.050 + .017 * i), (-.18 - .010 * i, -.016 + .015 * i), (-.368 + .017 * i, .022 + .0095 * i)],
                .030, 'prim_b' if 1 <= i <= 4 else 'prim', .0006 + .0009 * i, 8, tip=.2, round_=.7, outer=.35)
    # secondaries carry the white panel
    for i in range(6):
        feather([(.040 - .010 * i, -.068 + .017 * i), (-.085 - .012 * i, -.060 + .020 * i), (-.195 - .014 * i, -.028 + .018 * i)],
                .026, 'sec_w' if i < 4 else 'sec', .0062 + .0010 * i, 7, tip=.45, round_=.78)
    # tertials: chestnut fading to black
    for i in range(3):
        feather([(-.005 - .025 * i, .028 + .015 * i), (-.115 - .020 * i, .027 + .011 * i), (-.232 - .014 * i, .016 + .008 * i)],
                .030, 'tert', .0125 + .0013 * i, 7, tip=.35, round_=.7, outer=.5)
    # black greater coverts with a little blue at the base
    for i in range(5):
        feather([(.045 - .012 * i, -.028 + .019 * i), (-.035 - .016 * i, -.030 + .021 * i), (-.105 - .016 * i, -.020 + .020 * i)],
                .022, 'greater', .0128 + .0009 * i, 5, tip=.5, round_=.75)
    # the barred blue primary coverts
    for i in range(6):
        feather([(.100 - .006 * i, -.050 + .0125 * i), (.040 - .011 * i, -.058 + .0145 * i), (-.028 - .014 * i, -.052 + .0150 * i)],
                .0185, 'blue', .0172 + .0008 * i, 7, root=.85, tip=.55, round_=.8, outer=.55,
                v0=(i * .37) % 1 * .12, v1=.88 + (i * .37) % 1 * .12)
    # soft chestnut median coverts, then small pinkish-brown ones that melt into the mantle
    for i in range(7):
        a = i / 6
        r0 = np.array((.100 - .085 * a, -.014 + .074 * a)); d = np.array((-.062 - .008 * a, -.012 - .002 * a))
        feather([r0, r0 + d], .025, 'median', .0222 + .0005 * i - .004 * a * a, 5, root=.6, tip=.4, round_=.55, outer=.5)
    for j, (x0, x1, ln, off) in enumerate((((.128, -.012), (.050, .074), .056, .0255), ((.146, .000), (.084, .072), .052, .0275))):
        for i in range(7):
            a = (i + .5 * j) / 6.5
            r0 = np.array(x0) + (np.array(x1) - np.array(x0)) * a
            feather([r0, r0 + (-ln, -.010 + .004 * a)], .021, 'lesser', off + .00045 * i - .007 * a * a, 4, root=.65, tip=.35, round_=.45, outer=.5)


def tail(M):
    for i in range(6):                                 # per side: 0 = central (on top)
        s = i / 5
        for side in (1, -1):
            L = .345 - .055 * s ** 1.6
            ang = math.radians(1.2 + 10.5 * s)
            a = P(-.190, side * (.004 + .030 * s), .020 - .030 * s)
            b = a + L * np.array((side * math.sin(ang), math.cos(ang), -.035 + .020 * s))
            k = float(sstep(0, 1, s))
            w = {'tail': 1 - k, 'tail_l' if side > 0 else 'tail_r': k}
            blade(M, feather_line(a, b, 8, (0, 0, .009)), shape(.062, 8, .5, .55, .6), for_tile['tail'], w, 'tail', ridge=.010,
                  under=for_tile['under_tail'], thick=.004)


HIP = P(.012, .044, -.078); HOCK = P(-.034, .048, -.165); FOOT = P(.010, .052, -.254)


def tube(M, path, rad, sides, bones, ucol=(.1, .45), group='leg', tipc=None):
    path = [np.asarray(p, float) for p in path]; rows = []
    for i, p in enumerate(path):
        t = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]; t /= np.linalg.norm(t)
        e1 = np.cross(t, (1, 0, 0)); e1 /= np.linalg.norm(e1); e2 = np.cross(t, e1)
        rows.append([M.v(p + rad[i] * (math.cos(a) * e1 + math.sin(a) * e2), bones[i], group)
                     for a in [2 * math.pi * j / sides for j in range(sides)]])
    n = len(rows)
    for i in range(n - 1):
        col = tipc if (tipc and i >= n - 2) else ucol
        for j in range(sides):
            k = (j + 1) % sides
            q = [rows[i][j], rows[i + 1][j], rows[i + 1][k], rows[i][k]]
            uv = [tuv(T_LEG, col[0], i / (n - 1)), tuv(T_LEG, col[1], i / (n - 1)), tuv(T_LEG, col[1], (i + 1) / (n - 1)), tuv(T_LEG, col[0], (i + 1) / (n - 1))]
            c = sum(M.V[x] for x in q) / 4
            M.f(q, uv, c - (path[i] + path[i + 1]) / 2)
    for i, o in ((0, path[0] - path[1]), (n - 1, path[-1] - path[-2])):
        ce = M.v(path[i] + o / np.linalg.norm(o) * rad[i] * .8, bones[i], group)
        for j in range(sides):
            M.f([rows[i][j], rows[i][(j + 1) % sides], ce], [tuv(T_LEG, ucol[0] if not tipc or i == 0 else tipc[0], 0)] * 3, o)


def legs(M):
    for side, s in (('l', 1), ('r', -1)):
        m = np.array((s, 1, 1))
        th = {'thigh_' + side: 1.}; ta = {'tarsus_' + side: 1.}; ft = {'foot_' + side: 1.}
        hip, hock, foot = HIP * m, HOCK * m, FOOT * m
        # feathered tibia, then the bare scaled tarsus
        mid = hip + (hock - hip) * .62
        tube(M, [hip + (hip - hock) * .12, hip + (hock - hip) * .3, mid], [.028, .025, .012], 10,
             [th, th, th], (.0, .02), 'leg')
        tube(M, [mid, hock, hock + (foot - hock) * .08], [.011, .0125, .0105], 6, [th, {'thigh_' + side: .5, 'tarsus_' + side: .5}, ta])
        tube(M, [hock, hock + (foot - hock) * .5, foot + P(0, 0, .002)], [.0108, .0092, .0105], 6, [ta, ta, {'tarsus_' + side: .5, 'foot_' + side: .5}])
        for yaw, L, fw in ((-26, .050, 1), (2, .060, 1), (30, .048, 1), (176, .046, -1)):
            a = math.radians(yaw * s if abs(yaw) < 90 else yaw)
            d = np.array((math.sin(a), -math.cos(a), 0))
            path = [foot, foot + d * L * .42 + P(0, 0, -.003), foot + d * L * .80 + P(0, 0, -.010), foot + d * L * 1.0 + P(0, 0, -.017),
                    foot + d * L * 1.07 + P(0, 0, -.027)]
            tube(M, path, [.0095, .0075, .0062, .0040, .0007], 6, [ft] * 5, tipc=(.7, .9))


# ------------------------------------------------------------------ skeleton
def skeleton():
    B = [('root', None, P(0, 0, 0)), ('spine', 'root', P(-.02, 0, -.01)), ('neck', 'spine', P(.165, 0, .055)),
         ('head', 'neck', P(.245, 0, .110)), ('beak', 'head', P(.355, 0, .116)),
         ('tail', 'spine', P(-.185, 0, .010)), ('tail_l', 'tail', P(-.195, .02, .010)), ('tail_r', 'tail', P(-.195, -.02, .010))]
    for side, s in (('l', 1), ('r', -1)):
        m = np.array((s, 1, 1))
        B += [(f'wing_upper_{side}', 'spine', SH * m), (f'wing_fore_{side}', f'wing_upper_{side}', EL * m),
              (f'wing_hand_{side}', f'wing_fore_{side}', WR * m), (f'wing_tip_{side}', f'wing_hand_{side}', HA * m),
              (f'wing_fold_{side}', 'spine', P(0, .035 * s, .02)),
              (f'thigh_{side}', 'spine', HIP * m), (f'tarsus_{side}', f'thigh_{side}', HOCK * m), (f'foot_{side}', f'tarsus_{side}', FOOT * m)]
    return B


BONES = skeleton()
HEAD = {n: h for n, _, h in BONES}
PAR = {n: p for n, p, _ in BONES}


# ------------------------------------------------------------------ animation
def Rx(a): return Matrix.Rotation(a, 4, 'X')
def Ry(a): return Matrix.Rotation(a, 4, 'Y')
def Rz(a): return Matrix.Rotation(a, 4, 'Z')


D = math.radians
pitch = lambda a: Rx(-D(a))          # nose up
yaw = lambda a: Rz(D(a))             # turn left


def delta(name, pose):
    R, t, sc = pose.get(name, (Matrix.Identity(4), (0, 0, 0), 1.))
    h = Vector(HEAD[name])
    return Matrix.Translation(h + Vector(t)) @ R @ Matrix.Scale(sc, 4) @ Matrix.Translation(-h)


def world(pose):
    W = {}
    for n, p, _ in BONES:
        W[n] = (W[p] if p else Matrix.Identity(4)) @ delta(n, pose)
    return W


def wing_pose(pose, side, upper=(0, 0, 0), fore=(0, 0, 0), hand=(0, 0, 0), tip=(0, 0, 0)):
    """each = (raise, sweep back, leading edge up) in degrees, relative to the parent segment"""
    s = 1 if side == 'l' else -1
    for seg, (r, sw, tw) in (('upper', upper), ('fore', fore), ('hand', hand), ('tip', tip)):
        pose[f'wing_{seg}_{side}'] = (Rz(D(sw) * s) @ Ry(-D(r) * s) @ pitch(tw), (0, 0, 0), 1.)


def solve_leg(pose, side, target, foot_rot=None):
    """2-bone IK in the sagittal plane; hock bends backwards. target = model position of the foot joint."""
    s = 1 if side == 'l' else -1
    W = world(pose)
    hip = W['spine'] @ Vector(HEAD[f'thigh_{side}'])
    tgt = Vector(target)
    a = (Vector(HOCK) - Vector(HIP)).length; b = (Vector(FOOT) - Vector(HOCK)).length
    d = tgt - hip
    L = min(d.length, (a + b) * .999)
    ang = math.atan2(d.z, -d.y)                                   # angle in the (forward, up) plane
    ca = max(-1, min(1, (a * a + L * L - b * b) / (2 * a * L)))
    th = ang - math.acos(ca)                                      # hock behind
    hock = hip + Vector((d.x * a / (a + b), -math.cos(th) * a, math.sin(th) * a))
    P_rot = W['spine'].to_quaternion().to_matrix().to_4x4()
    def aim(rest_a, rest_b, cur_a, cur_b):
        return (Vector(rest_b) - Vector(rest_a)).rotation_difference(cur_b - cur_a).to_matrix().to_4x4()
    m = np.array((s, 1, 1))
    Rt = aim(HIP * m, HOCK * m, hip, hock)
    Rs = aim(HOCK * m, FOOT * m, hock, tgt)
    pose[f'thigh_{side}'] = (P_rot.inverted() @ Rt, (0, 0, 0), 1.)
    pose[f'tarsus_{side}'] = (Rt.inverted() @ Rs, (0, 0, 0), 1.)
    pose[f'foot_{side}'] = (Rs.inverted() @ (foot_rot or Matrix.Identity(4)), (0, 0, 0), 1.)


FOOT_U = -.232
TINY = .002


def smooth_keys(t, keys):
    """piecewise smoothstep through (t, value) keys"""
    for (t0, v0), (t1, v1) in zip(keys[:-1], keys[1:]):
        if t <= t1:
            k = max(0., min(1., (t - t0) / (t1 - t0))); k = k * k * (3 - 2 * k)
            return v0 + (v1 - v0) * k
    return keys[-1][1]


def perched(pose, body_pitch, neck, head, headyaw=0., headroll=0., bob=0., shift=0.):
    pose['spine'] = (pitch(body_pitch), (0, -shift, bob), 1.)
    pose['neck'] = (yaw(headyaw * .4) @ pitch(neck), (0, 0, 0), 1.)
    pose['head'] = (yaw(headyaw * .6) @ Ry(D(headroll)) @ pitch(head), (0, 0, 0), 1.)
    for side, s in (('l', 1), ('r', -1)):
        wing_pose(pose, side)
        R, _, _ = pose[f'wing_upper_{side}']
        # tuck the collapsed flight wing deep inside the chest
        pose[f'wing_upper_{side}'] = (R, (-s * .055, .06, -.04), TINY)
        solve_leg(pose, side, P(.004, .052 * s, FOOT_U))


def clip_perch(i, n):
    t = i / n; pose = {}
    br = math.sin(2 * math.pi * t * 3)
    hy = smooth_keys(t, [(0, 0), (.12, 0), (.18, 34), (.38, 34), (.44, -6), (.55, -6), (.60, -40), (.80, -40), (.87, 0), (1, 0)])
    hr = smooth_keys(t, [(0, 0), (.20, 0), (.26, 13), (.36, 13), (.44, 0), (1, 0)])
    perched(pose, 30 + .6 * br, -10 - .4 * br, -20, hy, hr, bob=.0022 * br)
    flick = math.exp(-((t - .50) / .022) ** 2) + math.exp(-((t - .57) / .022) ** 2)
    pose['tail'] = (pitch(-9 - .8 * br - 17 * flick), (0, 0, 0), 1.)     # positive pitch lowers the tail tip
    pose['tail_l'] = (yaw(-3.5 - 4 * flick), (0, 0, 0), 1.); pose['tail_r'] = (yaw(3.5 + 4 * flick), (0, 0, 0), 1.)
    pose['beak'] = (pitch(-8 * math.exp(-((t - .70) / .02) ** 2)), (0, 0, 0), 1.)
    return pose


def clip_peck(i, n):
    t = i / n; pose = {}
    down = smooth_keys(t, [(0, 0), (.20, 1), (.62, 1), (.86, 0), (1, 0)])
    jab = math.exp(-((t - .28) / .04) ** 2) + math.exp(-((t - .50) / .04) ** 2)
    bp = 30 - 40.2 * down - 6 * jab
    perched(pose, bp, -10 - 20 * down - 5 * jab, -20 - 3 * down - 6 * jab, bob=-.015 * down, shift=-.008 * down)
    pose['tail'] = (pitch(-9 + 8 * down), (0, 0, 0), 1.)
    pose['beak'] = (pitch(-22 * (math.exp(-((t - .23) / .035) ** 2) + math.exp(-((t - .45) / .035) ** 2) + .8 * math.exp(-((t - .60) / .04) ** 2))), (0, 0, 0), 1.)
    return pose


def flying(pose, body_pitch, bob=0.):
    pose['spine'] = (pitch(body_pitch), (0, 0, bob), 1.)
    pose['neck'] = (pitch(-body_pitch * .5 - 6), (0, 0, 0), 1.)
    pose['head'] = (pitch(-body_pitch * .5 + 2), (0, -.008, -.012), 1.)
    for side, s in (('l', 1), ('r', -1)):
        pose[f'wing_fold_{side}'] = (Matrix.Identity(4), (-s * .02, 0, -.03), TINY)
        pose[f'thigh_{side}'] = (pitch(-52), (0, 0, .02), 1.)
        pose[f'tarsus_{side}'] = (pitch(-52), (0, 0, 0), 1.)
        pose[f'foot_{side}'] = (pitch(-20), (0, 0, 0), .8)


def clip_flap(i, n):
    ph = 2 * math.pi * i / n; pose = {}
    flying(pose, 4 - 3 * math.sin(ph), bob=-.016 * math.cos(ph - .5))
    # ph 0 = wings high; 0..pi = downstroke; pi..2pi = upstroke
    up = max(0., -math.sin(ph))                        # 1 in the middle of the upstroke
    dn = max(0., math.sin(ph))
    for side in ('l', 'r'):
        wing_pose(pose, side,
                  upper=(8 + 40 * math.cos(ph), -4 * math.sin(ph) + 10 * up, -8 * math.sin(ph)),
                  fore=(16 * math.cos(ph - .7), -10 * up, -4 * math.sin(ph - .5)),
                  hand=(19 * math.cos(ph - 1.15) - 10 * up, 40 * up ** 1.3 - 3 * dn, -10 * math.sin(ph - .6)),
                  tip=(11 * math.cos(ph - 1.7), 14 * up, -5 * math.sin(ph - 1.0)))
    pose['tail'] = (pitch(6 * math.cos(ph - .6)), (0, 0, 0), 1.)
    pose['tail_l'] = (yaw(-3), (0, 0, 0), 1.); pose['tail_r'] = (yaw(3), (0, 0, 0), 1.)
    return pose


def clip_glide(i, n):
    ph = 2 * math.pi * i / n; pose = {}
    flying(pose, 2 + 1.0 * math.sin(ph), bob=.006 * math.sin(ph))
    pose['spine'] = (Ry(D(3.5 * math.sin(ph))) @ pose['spine'][0], pose['spine'][1], 1.)
    for side, s in (('l', 1), ('r', -1)):
        wing_pose(pose, side, upper=(9 + 2.5 * math.sin(ph) * s, 2, 0), fore=(2 + 1.5 * math.sin(ph * 2 + s), 0, 0),
                  hand=(3 + 2 * math.sin(ph * 2 + 1.2), 5, 0), tip=(4 + 2.5 * math.sin(ph * 3 + s), 0, 0))
    pose['head'] = (yaw(7 * math.sin(ph)) @ pose['head'][0], pose['head'][1], 1.)
    pose['tail'] = (pitch(2 * math.sin(ph * 2)), (0, 0, 0), 1.)
    pose['tail_l'] = (yaw(-7 - 2 * math.sin(ph)), (0, 0, 0), 1.); pose['tail_r'] = (yaw(7 - 2 * math.sin(ph)), (0, 0, 0), 1.)
    return pose


def clip_dive(i, n):
    ph = 2 * math.pi * i / n; pose = {}
    flying(pose, -12 + .8 * math.sin(ph * 2), bob=.004 * math.sin(ph * 3))
    for side, s in (('l', 1), ('r', -1)):
        wing_pose(pose, side, upper=(13 + 1.5 * math.sin(ph * 3 + s), 46, -4), fore=(1, -28, 0),
                  hand=(-2 + 1.5 * math.sin(ph * 4 + s), 47, 0), tip=(2 * math.sin(ph * 5 + s), 4, 0))
    pose['tail'] = (pitch(1.5 * math.sin(ph * 4)), (0, 0, 0), 1.)
    pose['tail_l'] = (yaw(5), (0, 0, 0), 1.); pose['tail_r'] = (yaw(-5), (0, 0, 0), 1.)
    return pose


CLIPS = [('perch', clip_perch, 90), ('flap', clip_flap, 11), ('glide', clip_glide, 60), ('dive', clip_dive, 30), ('peck', clip_peck, 42)]


def animate(arm):
    rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
    arm.animation_data_create()
    for pb in arm.pose.bones: pb.rotation_mode = 'QUATERNION'
    for name, fn, n in CLIPS:
        act = bpy.data.actions.new(name); arm.animation_data.action = act
        prev = {}
        for i in range(n + 1):
            pose = fn(i % n, n)
            for bn, parent, _ in BONES:
                d = delta(bn, pose)
                r = rest[bn]
                basis = r.inverted() @ d @ r                     # delta expressed in the bone's rest frame
                loc, q, sc = basis.decompose()
                if bn in prev: q.make_compatible(prev[bn])
                prev[bn] = q
                pb = arm.pose.bones[bn]
                pb.location = loc; pb.rotation_quaternion = q; pb.scale = sc
                for k in ('location', 'rotation_quaternion', 'scale'):
                    pb.keyframe_insert(k, frame=i, group=bn)
        tr = arm.animation_data.nla_tracks.new(); tr.name = name
        tr.strips.new(name, 0, act).name = name
        tr.mute = True
        arm.animation_data.action = None


# ------------------------------------------------------------------ assembly
def ambient(M):
    """ray-cast occlusion per vertex; each wing set only sees itself and the body"""
    groups = np.array(M.G)
    V = [Vector(v) for v in M.V]
    N = [Vector((0, 0, 0)) for _ in V]
    for f in M.F:
        nn = Vector((0, 0, 0))
        for k in range(len(f)): nn += V[f[k]].cross(V[f[(k + 1) % len(f)]])
        for i in f: N[i] += nn
    dirs = []
    for k in range(40):
        z = 1 - 2 * (k + .5) / 40; r = math.sqrt(1 - z * z); a = k * 2.39996
        dirs.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    solid = ['body', 'beak', 'eye']
    ao = np.ones(len(V))
    trees = {}
    for g in set(M.G):
        see = tuple(sorted(set(solid + ([g] if g in ('body', 'leg', 'beak', 'eye') else []) + (['tail'] if g in ('body', 'leg') else []))))
        if see not in trees:
            faces = [f for f in M.F if M.G[f[0]] in see]
            trees[see] = BVHTree.FromPolygons(V, faces)
        t = trees[see]
        for i in np.where(groups == g)[0]:
            n = N[i].normalized(); o = V[i] + n * .003; hit = tot = 0.
            for d in dirs:
                c = d.dot(n)
                if c <= .1: continue
                tot += c
                h = t.ray_cast(o, d, .09)
                if h[0] is not None: hit += c * (1 - h[3] / .09 * .6)
            ao[i] = 1 - .5 * (hit / tot if tot else 0)
    sky = np.array([.9 + .1 * max(-.2, min(1, n.normalized().z * .8 + .4)) for n in N])
    return np.clip(ao * np.where(np.isin(groups, ['eye']), 1, sky), .45, 1)


def fur(M):
    """length of the down the game grows: none on bare parts and flight feathers"""
    out = np.zeros(len(M.V))
    eye_c = [P(.308, s * .0648, .150) for s in (1, -1)]
    for i, v in enumerate(M.V):
        if M.G[i] != 'body': continue
        f, u = -v[1], v[2]
        top, bot, _ = interp(np.float64(f))
        hv = (u - bot) / max(top - bot, 1e-5)
        under = float(sstep(.62, .40, hv))                        # throat, breast, belly
        rump = float(sstep(-.07, -.12, f))
        val = .5 + .5 * max(under, rump)
        val *= float(sstep(.385, .345, f))                        # bare towards the beak
        val *= float(sstep(.022, .04, min(np.linalg.norm(v - e) for e in eye_c)))
        flankside = float(sstep(.30, .55, abs(v[0]) / max(interp(np.float64(f))[2], 1e-5)))
        covered = float(sstep(-.24, -.18, f) * sstep(.17, .11, f) * sstep(.20, .34, hv) * sstep(.96, .82, hv)) * flankside
        out[i] = val * (1 - .95 * covered)                        # short under the folded wing
    return out


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = 30
    M = Mesh()
    body(M); beak(M); eyes(M); tail(M); legs(M)
    nv, nf = len(M.V), len(M.F)
    spread_wing(M); folded_wing(M)
    # mirror both wing sets to the right side
    ne, fe = len(M.V), len(M.F)
    remap = {i: M.v(M.V[i] * (-1, 1, 1), mirror(M.W[i]), M.G[i].replace('_l', '_r')) for i in range(nv, ne)}
    for k in range(nf, fe):
        M.F.append([remap[i] for i in M.F[k]][::-1]); M.UV.append(M.UV[k][::-1]); M.MAT.append(M.MAT[k])
    ao = ambient(M)

    me = bpy.data.meshes.new('jay')
    me.from_pydata([tuple(v) for v in M.V], [], M.F)
    assert len(me.polygons) == len(M.F)
    uvl = me.uv_layers.new(name='UVMap')
    uvl.data.foreach_set('uv', np.array([c for f in M.UV for c in f], np.float32).ravel())
    col = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    col.data.foreach_set('color', np.stack([ao, ao, ao, np.ones_like(ao)], 1).astype(np.float32).ravel())
    me.color_attributes.active_color = col
    me.attributes.new('_FUR', 'FLOAT', 'POINT').data.foreach_set('value', fur(M).astype(np.float32))
    me.shade_smooth()
    im = make_texture()
    mat = bpy.data.materials.new('feather_jay'); mat.use_nodes = True
    nt = mat.node_tree; b = nt.nodes['Principled BSDF']
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = im; nt.links.new(t.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = .72
    b.inputs['Specular IOR Level'].default_value = .3
    mat.use_backface_culling = False
    me.materials.append(mat)
    eye = bpy.data.materials.new('eye_jay'); eye.use_nodes = True
    nt = eye.node_tree; b = nt.nodes['Principled BSDF']
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = make_eye(); t.extension = 'EXTEND'; nt.links.new(t.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = .06
    eye.use_backface_culling = True
    me.materials.append(eye)
    me.polygons.foreach_set('material_index', np.array(M.MAT, np.int32))

    ad = bpy.data.armatures.new('jay_rig'); arm = bpy.data.objects.new('jay_rig', ad); sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    for n, p, h in BONES:
        eb = ad.edit_bones.new(n); eb.head = Vector(h); eb.tail = Vector(h) + Vector((0, 0, .04))
        if p: eb.parent = ad.edit_bones[p]
    bpy.ops.object.mode_set(mode='OBJECT')

    ob = bpy.data.objects.new('jay', me); sc.collection.objects.link(ob)
    groups = {n: ob.vertex_groups.new(name=n) for n, _, _ in BONES}
    for i, w in enumerate(M.W):
        w = sorted(((k, v) for k, v in w.items() if v > .001), key=lambda x: -x[1])[:4]
        s = sum(v for _, v in w)
        for k, v in w: groups[k].add([i], v / s, 'REPLACE')
    ob.parent = arm
    ob.modifiers.new('rig', 'ARMATURE').object = arm
    animate(arm)
    print('TRIS', M.tris(), 'VERTS', len(M.V), 'BONES', len(BONES))

    out = os.path.join(ROOT, 'public', 'models', 'jay.glb')
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'blender', 'jay.blend'), compress=True)
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_yup=True, export_apply=False,
                              export_vertex_color='ACTIVE', export_attributes=True, export_all_vertex_colors=False, export_image_format='WEBP', export_image_quality=90,
                              export_lights=False, export_cameras=False, export_morph=False, export_skins=True,
                              export_animations=True, export_animation_mode='NLA_TRACKS', export_force_sampling=True,
                              export_optimize_animation_size=False)
    print('SIZE', os.path.getsize(out))


if __name__ == '__main__':
    build()
