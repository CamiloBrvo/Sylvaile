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
def bark(N=1024):
    v, u = np.mgrid[0:N, 0:N] / N
    P = perlin
    wu = u + .035 * P(u, v, 2, 2, 1) + .016 * P(u, v, 5, 4, 2) + .005 * P(u, v, 14, 9, 3)
    wv = v + .05 * P(u, v, 3, 2, 4)
    # broad flowing cords
    cords = 1 - np.abs(P(wu, wv, 6, 1, 10)) * 1.7
    cords2 = 1 - np.abs(P(wu, wv, 13, 2, 11)) * 1.8
    fib = P(wu, wv, 34, 3, 12); fib2 = P(wu, wv, 76, 5, 13); fib3 = P(wu, wv, 170, 9, 14)
    big = P(wu, wv, 3, 2, 15)
    # deep cracks: zero crossings of an anisotropic field, broken up along their length
    # (distance to the crossing measured across the grain, so horizontal contours never smear)
    def dist(f, fx): return np.abs(f) / (np.abs(np.roll(f, -2, 1) - np.roll(f, 2, 1)) * N / 4 / fx + .25)
    def steep(f):   # fades cracks wherever they run across the grain
        a, b = np.abs(np.roll(f, -2, 1) - np.roll(f, 2, 1)), np.abs(np.roll(f, -2, 0) - np.roll(f, 2, 0))
        return sstep(.45, .8, blur(a, 3) / (blur(a, 3) + 1.6 * blur(b, 3) + 1e-9))
    f0 = P(wu, wv, 8, 1, 20); f1 = dist(f0, 8); br = P(u, v, 4, 3, 21)
    crack = (1 - sstep(.0, .11, f1)) * sstep(-.25, .25, br) * steep(f0)
    f0 = P(wu + .3, wv, 20, 2, 22); f2 = dist(f0, 20); br2 = P(u, v, 8, 5, 23)
    crack2 = (1 - sstep(.0, .13, f2)) * sstep(-.05, .3, br2) * steep(f0)
    # short cross breaks that chip the plates
    f3 = np.abs(P(wu, wv + .06 * P(u, v, 12, 3, 31), 5, 20, 30))
    chip = (1 - sstep(0, .09, f3)) * sstep(.12, .4, P(u, v, 10, 8, 32))
    h = .42 * cords + .30 * cords2 + .15 * fib + .10 * fib2 + .05 * fib3 + .2 * big - .75 * crack - .38 * crack2 - .025 * chip
    h = norm01(h, .5, 99.7)
    hs = blur(h, 7)
    cav = np.clip((h - hs) * 2.2 + .5, 0, 1)
    tone = np.clip(.62 * h + .38 * cav + .07 * P(u, v, 40, 8, 40), 0, 1)
    col = ramp(tone, [(0, '#1f1410'), (.22, '#3c281e'), (.42, '#63442f'), (.6, '#84603f'), (.78, '#a68056'), (1, '#d3b083')])
    grey = ramp(tone, [(0, '#1e1a18'), (.25, '#3f3833'), (.5, '#6b6158'), (.75, '#918576'), (1, '#c4b8a3')])
    g = sstep(-.05, .5, P(wu, wv, 4, 2, 50) + .4 * P(wu, wv, 18, 3, 51)) * .62
    col = lerp(col, grey, g[..., None])
    red = sstep(.1, .55, P(wu, wv, 5, 2, 52))[..., None] * .28
    col = lerp(col, col * np.array([1.12, .86, .72]), red)
    # brush streaks: hand painted value breaks
    s = P(wu, wv, 52, 4, 60) + .6 * P(wu, wv, 24, 3, 61)
    s = np.round(s * 3.5) / 3.5
    col *= (1 + .13 * blur(s, .8))[..., None]
    save('bark_tree_col', col)
    save('bark_tree_nrm', normal_from(blur(h, .9), 15))

def wood(N=512):
    """freshly split / weathered inner wood, fibres along v"""
    v, u = np.mgrid[0:N, 0:N] / N
    P = perlin
    wu = u + .03 * P(u, v, 3, 2, 101) + .008 * P(u, v, 12, 5, 102)
    h = .5 * (1 - np.abs(P(wu, v, 9, 1, 103)) * 1.8) + .3 * P(wu, v, 28, 2, 104) + .2 * P(wu, v, 80, 4, 105)
    c = (1 - sstep(0, .12, np.abs(P(wu, v, 11, 2, 106)))) * sstep(-.1, .3, P(u, v, 6, 5, 107))
    h = norm01(h - .7 * c)
    col = ramp(h, [(0, '#3a2417'), (.3, '#7c5231'), (.55, '#b07f4c'), (.8, '#d3a86d'), (1, '#efd09a')])
    g = sstep(0, .5, P(wu, v, 4, 2, 108))[..., None] * .45
    col = lerp(col, ramp(h, [(0, '#2f2a26'), (.5, '#8b8071'), (1, '#cfc5ae')]), g)
    save('bark_wood_col', col); save('bark_wood_nrm', normal_from(blur(h, .7), 7))

def rings(N=512):
    """end grain, NOT tiled: centred disc uv"""
    v, u = np.mgrid[0:N, 0:N] / N
    P = perlin
    x, y = u - .5 + .012 * P(u, v, 5, 5, 201), v - .5 + .012 * P(u, v, 5, 5, 202)
    r = np.hypot(x, y) * 2; th = np.arctan2(y, x)
    rr = r + .035 * np.sin(3 * th + 1) * r + .02 * np.sin(7 * th) * r
    ring = .5 + .5 * np.sin((rr ** .85) * 95 + 1.5 * P(u, v, 6, 6, 203))
    ring2 = .5 + .5 * np.sin(rr * 210)
    tt = (th / (2 * np.pi)) % 1
    rad = 1 - sstep(0, .10, np.abs(P(tt, r * .2, 26, 2, 204)))
    rad *= sstep(.1, .5, r) * sstep(-.1, .3, P(tt, r * .5, 18, 3, 205))
    h = norm01(.55 * ring + .15 * ring2 + .3 * P(u, v, 20, 20, 206) - .9 * rad)
    col = ramp(h, [(0, '#3b2416'), (.35, '#8a5d38'), (.65, '#bd8d57'), (1, '#e8c68e')])
    heart = (1 - sstep(.1, .62, rr))[..., None]
    col = lerp(col, col * np.array([.86, .66, .52]), heart * .7)
    edge = sstep(.8, .97, rr)[..., None]
    col = lerp(col, col * .42, edge)
    save('bark_rings_col', col); save('bark_rings_nrm', normal_from(blur(h, .8), 5))

# ---------------------------------------------------------------- leaf atlases
def hexlin(h):
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

class Soup:
    def __init__(s): s.v, s.f, s.c = [], [], []
    def add(s, v, f, c):
        o = len(s.v); s.v += [tuple(p) for p in v]; s.f += [tuple(i + o for i in t) for t in f]; s.c += [tuple(x) for x in c]

PROFILE = [(0, .0), (.07, .17), (.2, .37), (.36, .48), (.52, .46), (.68, .36), (.82, .21), (.93, .08), (1, .0)]

def leaf(S, p, ang, L, W, z, base, light, rng, fold=.0):
    d = np.array([math.sin(ang), math.cos(ang)]); n = np.array([d[1], -d[0]])
    bend = rng.uniform(-.12, .12)
    def P2(t, w): return p + d * t * L + n * (w * W + bend * L * (t * t))
    dark, lit = base * .42, base * np.array([1.35, 1.25, .95])
    # drop shadow copy for layer separation
    V, C, F = [], [], []
    for t, w in PROFILE:
        for s in (-1, 1):
            q = P2(t, s * w * .97) + np.array([.003, -.007]); V.append((q[0], q[1], z - .004)); C.append(base * .30)
    for i in range(len(PROFILE) - 1):
        F.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    S.add(V, F, C)
    # two halves: one side catches light, other is in half tone; rim + base darker
    for s in (-1, 1):
        V, C, F = [], [], []
        side = (n[1] * s * .5 + n[0] * s * -.35)
        k = light * (1.0 + .38 * side)
        for t, w in PROFILE:
            for j, (ww, m) in enumerate(((0.03, 1.12), (.45, 1.0), (.86, .84), (1, .66))):
                q = P2(t, s * w * ww); V.append((q[0], q[1], z))
                g = .62 + .5 * t
                cc = lerp(dark, lit, np.clip(k * m * g * .82 + rng.uniform(-.025, .025), 0, 1.2)); C.append(cc)
        for i in range(len(PROFILE) - 1):
            for j in range(3): F.append((4 * i + j, 4 * i + j + 1, 4 * i + j + 5, 4 * i + j + 4))
        S.add(V, F, C)
        # side veins
        for t in (.22, .38, .54, .7):
            w = np.interp(t, [a for a, _ in PROFILE], [b for _, b in PROFILE])
            a, b = P2(t, 0), P2(t + .13, s * w * .8); e = d * L * .011
            cc = lit * .92 * min(1.1, light + .2)
            S.add([(*(a - e), z + .001), (*(a + e), z + .001), (*b, z + .001)], [(0, 1, 2)], [cc] * 3)
    V, C, F = [], [], []
    for t in np.linspace(-.12, .95, 6):
        w = .035 * (1 - .8 * max(t, 0)) + .01
        for s in (-1, 1): q = P2(t, s * w); V.append((q[0], q[1], z + .002)); C.append(lit * 1.08 * min(1.1, light + .15))
    for i in range(5): F.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    S.add(V, F, C)

def stem(S, pts, w0, w1, z, c0, c1):
    pts = np.array(pts, float); V, C, F = [], [], []
    for i, p in enumerate(pts):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        d = (b - a) / (np.linalg.norm(b - a) + 1e-9); n = np.array([d[1], -d[0]]); t = i / (len(pts) - 1)
        w = lerp(w0, w1, t)
        V += [(*(p - n * w), z), (*(p + n * w), z)]; C += [c0, c1]
    for i in range(len(pts) - 1): F.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    S.add(V, F, C)

def curve(p0, ang, L, bend, n=9):
    p = np.array(p0, float); out = [p.copy()]
    for i in range(n - 1):
        a = ang + bend * (i / (n - 1)); p = p + np.array([math.sin(a), math.cos(a)]) * L / (n - 1); out.append(p.copy())
    return np.array(out)

BR0, BR1 = hexlin('#3a2618'), hexlin('#7d5a3a')

def broad_cell(S, ox, oy, kind, rng):
    """cell is 1x1, sprig grows from bottom centre"""
    o = np.array([ox + .5, oy + .02])
    pal = [hexlin(c) for c in (['#7fa63a', '#8fb845', '#6d9a3c', '#a3c24a'], ['#6f9f3e', '#86ad3c', '#5d8f3f', '#98b843'],
                               ['#8db13f', '#a9c44c', '#77a03b', '#b9cc58'], ['#739f3d', '#8fb443', '#649340', '#a6bf4b'])[kind]]
    cfg = [dict(n=7, L=.80, lf=.165, b=.85, wid=.44), dict(n=7, L=.74, lf=.145, b=.95, wid=.46),
           dict(n=6, L=.84, lf=.180, b=.80, wid=.42), dict(n=8, L=.80, lf=.130, b=.85, wid=.44)][kind]
    main = curve(o, rng.uniform(-.08, .08), cfg['L'], rng.uniform(-.25, .25), 14)
    stem(S, main, .011, .003, 0, BR0, BR1)
    leaves = []
    def along(path, t0, count, size, zb):
        for i in range(count):
            t = lerp(t0, .98, i / max(count - 1, 1)); k = t * (len(path) - 1); j = min(int(k), len(path) - 2)
            q = lerp(path[j], path[j + 1], k - j); dd = path[j + 1] - path[j]; a = math.atan2(dd[0], dd[1])
            for s in (-1, 1):
                if rng.random() < .06: continue
                aa = a + s * (lerp(1.15, .5, t) + rng.uniform(-.22, .22))
                leaves.append((q, aa, size * rng.uniform(.78, 1.12) * lerp(1.0, .82, t), zb + rng.uniform(0, .05)))
        leaves.append((path[-1], a + rng.uniform(-.2, .2), size, zb + .055))
    along(main, .3, 6, cfg['lf'], .12)
    nb = cfg['n']
    for i in range(nb):
        t = lerp(.03, .72, i / (nb - 1)); q = main[int(t * 13)]; s = 1 if i % 2 else -1
        for ss in ((s, -s) if kind in (1, 3) else (s,)):
            L = cfg['wid'] * rng.uniform(.8, 1.05) * (1 - .35 * t)
            br = curve(q, ss * (cfg['b'] + rng.uniform(.05, .3)), L, -ss * rng.uniform(.1, .5), 7)
            stem(S, br, .006, .002, .005, BR0, BR1)
            along(br, .3, 4, cfg['lf'] * .9, .03 + .05 * rng.random())
    # keep inside the cell
    rng.shuffle(leaves)
    zs = sorted(l[3] for l in leaves)
    for q, a, L, z in leaves:
        tip = q + np.array([math.sin(a), math.cos(a)]) * L
        lim = lambda p: (ox + .015 < p[0] < ox + .985) and (oy + .01 < p[1] < oy + .985)
        while not lim(tip) and L > .04: L *= .88; tip = q + np.array([math.sin(a), math.cos(a)]) * L
        if L < .07 or not lim(q): continue
        rank = zs.index(z) / len(zs)
        base = pal[rng.integers(len(pal))] * rng.uniform(.88, 1.1)
        leaf(S, q, a, L, L * rng.uniform(.62, .76), z, base, lerp(.42, 1.0, rank ** .8) * rng.uniform(.88, 1.08), rng)

def needle_cell(S, ox, oy, kind, rng):
    o = np.array([ox + .5, oy + .01])
    pal = [hexlin(c) for c in ('#6fa374', '#86b56c', '#9cc673', '#639a76')]
    main = curve(o, 0, .93, rng.uniform(-.12, .12), 22)
    twigs = [(main, .03, 1.0)]
    n = [11, 9, 12, 8][kind]
    for i in range(n):
        t = lerp(.07, .86, i / (n - 1)); q = main[int(t * 21)]
        for s in (-1, 1):
            if rng.random() < (.10 if kind != 1 else .22): continue
            L = [.43, .47, .40, .45][kind] * (math.sin(math.pi * min(1, .30 + .74 * t)) ** .8) * rng.uniform(.72, 1.08) + .05
            br = curve(q, s * (.95 + rng.uniform(-.12, .18)), L, -s * rng.uniform(.25, .65), 11)
            twigs.append((br, .01 + .02 * rng.random(), rng.uniform(.62, 1.0)))
            if L > .25:
                for k in (4, 6):
                    ss = rng.choice((-1, 1)); a = math.atan2(*(br[k + 1] - br[k]))
                    twigs.append((curve(br[k], a + ss * .7, L * .42, -ss * .3, 6), .02 + .02 * rng.random(), rng.uniform(.7, 1.05)))
    for path, z, lt in twigs:
        stem(S, path, .006, .002, z, BR0, BR1)
        length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum(); cnt = int(length / .0105)
        for i in range(cnt):
            t = i / cnt; k = t * (len(path) - 1); j = int(k); q = lerp(path[j], path[j + 1], k - j)
            a = math.atan2(*(path[j + 1] - path[j]))
            for s in (-1, 1):
                aa = a + s * (.72 - .3 * t + rng.uniform(-.2, .2)); L = .062 * rng.uniform(.75, 1.15) * (1 - .3 * t)
                d = np.array([math.sin(aa), math.cos(aa)]); nn = np.array([d[1], -d[0]]) * .0062
                m = q + d * L * .5; e = q + d * L
                if not (ox + .01 < e[0] < ox + .99 and oy + .005 < e[1] < oy + .99): continue
                b = pal[rng.integers(4)] * lt * rng.uniform(.8, 1.15); zz = z + rng.uniform(.001, .012)
                S.add([(*q, zz), (*(m - nn), zz), (*(m + nn), zz), (*e, zz)], [(0, 1, 3), (0, 3, 2)],
                      [b * .6, b * (1.0 + .3 * s), b * (1.0 + .3 * s), b * np.array([1.5, 1.4, 1.0])])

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

def atlas(name, fn, seed):
    rng = np.random.default_rng(seed); S = Soup()
    for k in range(4): fn(S, k % 2, k // 2, k, rng)
    sc = bpy.data.scenes.new('atlas')
    me = bpy.data.meshes.new('atlas'); me.from_pydata(S.v, [], S.f)
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    c = np.ones((len(S.v), 4), np.float32); c[:, :3] = np.clip(np.array(S.c), 0, 1); ca.data.foreach_set('color', c.ravel())
    ob = bpy.data.objects.new('atlas', me); sc.collection.objects.link(ob)
    m = bpy.data.materials.new('atlas'); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    at = nt.nodes.new('ShaderNodeVertexColor'); at.layer_name = 'Col'; em = nt.nodes.new('ShaderNodeEmission'); o = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(at.outputs[0], em.inputs[0]); nt.links.new(em.outputs[0], o.inputs[0]); me.materials.append(m)
    cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2
    cam.location = (1, 1, 5); sc.collection.objects.link(cam); sc.camera = cam
    r = sc.render; r.engine = 'BLENDER_EEVEE'; r.film_transparent = True; r.resolution_x = r.resolution_y = 1024
    r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGBA'; r.image_settings.color_depth = '16'
    sc.view_settings.view_transform = 'Standard'; sc.eevee.taa_render_samples = 32
    p = os.path.join(OUT, name + '_raw.png'); r.filepath = p
    bpy.ops.render.render(write_still=True, scene=sc.name)
    im = bpy.data.images.load(p); px = np.empty(1024 * 1024 * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(1024, 1024, 4)
    bpy.data.images.remove(im); os.remove(p); bpy.data.scenes.remove(sc)
    a = px[..., 3]; rgb = bleed(px[..., :3], (a > .6) * a)
    save(name, rgb, np.clip((a - .5) * 1.4 + .55, 0, 1) * (a > .02))
    print(name, 'coverage', (a > .5).mean())

def build_all():
    os.makedirs(OUT, exist_ok=True)
    bark(); wood(); rings()
    atlas('leaf_broad', broad_cell, 5); atlas('leaf_pine', needle_cell, 9)

if __name__ == '__main__': build_all()
