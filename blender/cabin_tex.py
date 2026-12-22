"""Hand-painted textures of the forest warden's cabin (numpy only): basecolor (sRGB), normal, ORM as uint8 .npz in the cache.
Trim sheets: u runs along the grain and tiles, each material owns horizontal bands (v). 512 px per world unit.
Run alone: Blender's python blender/cabin_tex.py [names] [preview=dir]      (cabin.py calls it when the cache is empty)"""
import os, sys, tempfile, zlib, struct, math
import numpy as np

F = np.float32
CACHE = os.environ.get("CABIN_CACHE") or os.path.join(tempfile.gettempdir(), "sylvaile_cabin_cache")
S = 2048

# ---- layout shared with cabin.py: name -> (y0, y1) pixel rows from the top, or (x0, y0, x1, y1) cells
LOGS = {"logA": (0, 576), "logB": (576, 1152), "ends": (1152, 1664), "bark": (1664, 1920), "mortar": (1920, 2048)}
PLANKS = {"grey0": (0, 256), "grey1": (256, 512), "warm0": (512, 768), "warm1": (768, 1024), "warm2": (1024, 1280),
          "beam": (1280, 1536), "paint": (1536, 1792), "endgrain": (1792, 1920), "split": (1920, 2048)}
PROPS = {"quilt": (0, 0, 1024, 1024), "rug": (1024, 0, 2048, 512), "linen": (1024, 512, 1536, 1024), "wool": (1536, 512, 2048, 1024),
         "map": (0, 1024, 512, 1408), "notebook": (512, 1024, 1024, 1408), "books": (1024, 1024, 2048, 1408),
         "study0": (0, 1408, 384, 1856), "study1": (384, 1408, 768, 1856), "study2": (768, 1408, 1152, 1856), "study3": (1152, 1408, 1536, 1856),
         "sign": (1536, 1408, 2048, 1664), "pages": (1536, 1664, 2048, 1856)}
SMALL = ["leather", "rope", "felt", "antler", "herb", "lavender", "cream", "terracotta", "soil", "wax", "blue", "straw"]
for _i, _n in enumerate(SMALL):
    PROPS[_n] = (_i * 170, 1856, _i * 170 + 170, 2048)
METAL = {"iron": (0, 0, 512, 1024), "brass": (512, 0, 1024, 512), "tin": (512, 512, 1024, 1024)}


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = t[..., None] if np.ndim(t) == 2 else t
    return a * (1 - t) + np.asarray(b, F) * t


def noise(rng, h, w, beta=1.0, lo=1.0, hi=None, sx=1.0, sy=1.0):
    """tileable spectral noise, unit std. sx > 1 stretches features along x"""
    fx = np.fft.rfftfreq(w) * w * sx * (S / w)
    fy = np.fft.fftfreq(h) * h * sy * (S / h)
    f = np.sqrt(fx[None] ** 2 + fy[:, None] ** 2)
    a = np.where(f >= lo, np.maximum(f, 1e-6) ** -beta, 0)
    if hi:
        a = a * np.exp(-(f / hi) ** 2)
    o = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((h, w)).astype(F)) * a, (h, w))
    return ((o - o.mean()) / (o.std() + 1e-9)).astype(F)


def warp(img, dx, dy):
    h, w = img.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(F)
    x, y = x + dx, y + dy
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = x - x0, y - y0
    x0, y0 = x0.astype(int) % w, y0.astype(int) % h
    x1, y1 = (x0 + 1) % w, (y0 + 1) % h
    return img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy) + img[y1, x0] * (1 - fx) * fy + img[y1, x1] * fx * fy


def normal(h, k=1.0, wrap=True):
    """height in pixels -> tangent space normal (OpenGL, +Y up)"""
    if wrap:
        gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2
    else:
        gy, gx = np.gradient(h)
    n = np.stack([-gx * k, gy * k, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


def srgb(*c):
    return np.array(c, F) / 255


def cracks(rng, h, w, n, lmin, lmax, wmax, sway=3.0):
    """drying checks: long tapered splits along the grain. returns depth 0..1"""
    out = np.zeros((h, w), F)
    for _ in range(n):
        L = int(rng.uniform(lmin, lmax))
        x0, y0 = rng.integers(0, w), rng.uniform(0, h)
        t = np.arange(L) / L
        yy = y0 + sway * np.cumsum(rng.standard_normal(L)) / math.sqrt(L) * 2 + rng.uniform(-6, 6) * t
        wd = wmax * rng.uniform(.4, 1) * np.sin(np.pi * np.clip(t, 0, 1)) ** .6 * (.75 + .25 * np.sin(t * rng.uniform(15, 40)))
        k = int(wmax * 2.5) + 2
        for o in range(-k, k + 1):
            yi = np.floor(yy).astype(int) + o
            d = np.abs(yi - yy) / np.maximum(wd, .35)
            v = np.clip(1.15 - d, 0, 1) * np.clip(wd, 0, 1)
            a, b = yi % h, (x0 + np.arange(L)) % w
            out[a, b] = np.maximum(out[a, b], v)
    return out


def knots(rng, h, w, n, r=(10, 26), xs=1.5):
    """displacement of the grain around knots + knot mask + ring phase"""
    dy, mask, ring = np.zeros((h, w), F), np.zeros((h, w), F), np.zeros((h, w), F)
    y, x = np.mgrid[0:h, 0:w].astype(F)
    for _ in range(n):
        R = rng.uniform(*r)
        cx, cy = rng.uniform(0, w), rng.uniform(R * 1.6, h - R * 1.6)
        X = (x - cx + w / 2) % w - w / 2
        Y = (y - cy + h / 2) % h - h / 2
        q = np.sqrt((X / xs) ** 2 + Y ** 2) / R
        dy += -np.sign(Y) * R * .95 * np.exp(-(X / (R * 3.2)) ** 2) * np.exp(-np.abs(Y) / (R * 1.5)) * np.minimum(np.abs(Y) / (R * .4), 1)
        mask = np.maximum(mask, 1 - ss(.82, 1.08, q))
        ring = np.where(q < 1.5, q * R, ring)
    return dy, mask, ring


def wood(rng, h, w, dark, mid, light, nk=4, kr=(9, 22), weather=0., checks=14, ring_k=1.0, flat=True, tone=.0, tool=0.):
    """one board: cathedral grain from a slanted cut, fibres, knots, checks. returns colour, height(px), rough"""
    y, x = np.mgrid[0:h, 0:w].astype(F)
    dy, km, kr_ = knots(rng, h, w, nk, kr)
    wob = noise(rng, h, w, 1.6, 1, 22, 3.0, 1.0) * 5
    v = (y + dy + wob)
    if flat:                                             # growth cone cut lengthwise: arches in the middle, straight at the edges
        c = h * rng.uniform(.38, .62)
        slow = np.interp(np.arange(w), np.linspace(0, w, 9), np.r_[(q := rng.uniform(-1, 1, 8)), q[0]]) * 26
        slow = np.convolve(np.r_[slow, slow, slow], np.hanning(161) / np.hanning(161).sum(), "same")[w:2 * w]
        f = ring_k * (np.sqrt(((v - c) / h * 9) ** 2 + .35) * 4.2) + slow[None] * .16
    else:
        f = ring_k * v / 9.
        f = f + 1.2 * np.sin(v / h * 2 * np.pi * 2)
        k = round(f[-1, 0] - f[0, 0])
    fr = f - np.floor(f)
    late = ss(.35, .92, fr) * (1 - ss(.94, 1.0, fr))    # slow darkening then a crisp winter line
    fib = noise(rng, h, w, .55, 6, 900, 26, 1)
    fib2 = noise(rng, h, w, .9, 3, 300, 12, 1)
    blot = noise(rng, h, w, 1.5, 1, 14, 2.2, 1)
    t = .48 - .34 * late + .11 * fib + .10 * fib2 + .10 * blot + tone
    col = np.where((t < .5)[..., None], mix(np.broadcast_to(dark, (h, w, 3)), mid, np.clip(t * 2, 0, 1)),
                   mix(np.broadcast_to(mid, (h, w, 3)), light, np.clip(t * 2 - 1, 0, 1)))
    hue = noise(rng, h, w, 1.4, 1, 10, 2.5, 1)
    col = col * (1 + np.stack([hue * .035, hue * .005, -hue * .04], -1))
    kc = dark * .72
    kt = .5 + .5 * np.sin(kr_ * 1.25)
    col = mix(col, mix(np.broadcast_to(kc, (h, w, 3)), mid * .8, kt * .55), km * .92)
    height = -1.0 * late + .55 * fib + .5 * fib2 + km * (1.6 + .5 * kt)
    if weather:                                          # silvered, eroded early wood
        g = np.array([.50, .485, .455], F) * (.80 + .22 * t[..., None])
        a = np.clip(weather + .16 * blot - .25 * km, 0, .92)
        col = mix(col, g, a)
        height *= 1.5
        streak = ss(.7, 2.2, noise(rng, h, w, .8, 2, 120, 16, 1))
        col *= 1 - .22 * streak[..., None]
    ck = cracks(rng, h, w, checks, 120, 900, 2.6)
    col *= 1 - .72 * ck[..., None]
    height -= ck * 5
    if tool:                                             # shallow adze facets
        cx = 14
        px = x / w * cx + .35 * noise(rng, h, w, 1.6, 1, 10)
        fx = px - np.floor(px)
        cell = np.sin(np.floor(px) % cx * 12.9 + np.floor(y / h * 2) * 7.1)
        fac = (fx - .5) ** 2 * 4
        height += tool * fac * 6
        col *= (1 - .10 * tool * ss(.75, 1, fac) + .05 * cell * tool)[..., None]
    rough = np.clip(.74 + .10 * late + .06 * blot + weather * .12, .45, 1)
    return col, height, rough, ck


def disk_end(rng, n, dark, mid, light):
    """sawn log end: off-centre rings, radial checks, darker sapwood rim, saw marks"""
    y, x = np.mgrid[0:n, 0:n].astype(F)
    X, Y = x - n / 2, y - n / 2
    R = n * .485
    r = np.hypot(X, Y)
    ox, oy = rng.uniform(-.13, .13, 2) * n
    s = np.clip(1 - r / R, 0, 1)
    Xp, Yp = X - ox * s, Y - oy * s
    a = np.arctan2(Yp, Xp)
    rr = np.hypot(Xp, Yp)
    wob = sum(rng.uniform(.4, 1) / f * np.sin(f * a + rng.uniform(0, 6.3)) for f in range(2, 8))
    rr = rr * (1 + .035 * wob)
    w = np.cumsum(rng.uniform(.5, 1.6, 200))
    f = np.interp(rr, np.arange(200) * R / 24, w)
    fr = f - np.floor(f)
    late = ss(.3, .9, fr) * (1 - ss(.93, 1, fr))
    fib = noise(rng, n, n, .5, 20, 600)
    blot = noise(rng, n, n, 1.4, 2, 20)
    heart = 1 - ss(.35, .62, rr / R + .03 * wob)
    t = .62 - .42 * late + .09 * fib + .12 * blot - .20 * heart
    col = np.where((t < .5)[..., None], mix(np.broadcast_to(dark, (n, n, 3)), mid, np.clip(t * 2, 0, 1)),
                   mix(np.broadcast_to(mid, (n, n, 3)), light, np.clip(t * 2 - 1, 0, 1)))
    h = -1.1 * late + .5 * fib
    for _ in range(rng.integers(5, 9)):                  # radial checks
        a0, L, wd = rng.uniform(-np.pi, np.pi), rng.uniform(.45, 1.0), rng.uniform(1.6, 4.2)
        da = (a - a0 + .06 * np.sin(rr / R * 9 + a0) + np.pi) % (2 * np.pi) - np.pi
        d = np.abs(da) * rr
        inside = rng.random() < .5
        ww = wd * (np.clip(1 - rr / (R * L), 0, 1) if inside else np.clip((rr / R - (1 - L)) / L, 0, 1)) ** .7
        c = np.clip(1.2 - d / np.maximum(ww, .3), 0, 1) * np.clip(ww, 0, 1) * (np.abs(da) < 1)
        col *= 1 - .75 * c[..., None]
        h -= c * 6
    saw = np.sin((X * .9 + Y * .4 + 4 * np.sin(Y / 60)) * .55)
    h += .35 * saw
    rim = ss(.93, .985, r / R)
    col = mix(col, dark * .62, rim * .85)
    return col, h, np.full((n, n), .84, F)


def orm(ao, rough, metal=0.):
    return np.stack([ao, rough, np.broadcast_to(np.asarray(metal, F), ao.shape)], -1)


def cavity(h, k=.05):
    """fine occlusion from height"""
    from_blur = h.copy()
    for s in (1, 2, 4):
        from_blur = (from_blur + np.roll(from_blur, s, 0) + np.roll(from_blur, -s, 0) + np.roll(from_blur, s, 1) + np.roll(from_blur, -s, 1)) / 5
    return np.clip(1 + (h - from_blur) * k * 2.2, .35, 1)


def logs():
    rng = np.random.default_rng(21)
    C, H, R = np.zeros((S, S, 3), F), np.zeros((S, S), F), np.zeros((S, S), F)
    pal = [(srgb(72, 54, 40), srgb(122, 97, 72), srgb(164, 138, 106)), (srgb(66, 52, 42), srgb(114, 94, 74), srgb(152, 132, 106))]
    for i, k in enumerate(("logA", "logB")):
        y0, y1 = LOGS[k]
        h = y1 - y0
        c, he, r, ck = wood(rng, h, S, *pal[i], nk=13, kr=(12, 26), weather=.20 + .14 * i, checks=46, ring_k=1.0, flat=False)
        inner = ss(.55, 1.15, noise(rng, h, S, 1.5, 2, 60, 2.4, 1) + .18 * noise(rng, h, S, .7, 30, 400, 3, 1))   # bark left in patches
        bn = noise(rng, h, S, .8, 10, 200, 2.6, 1)
        bark = srgb(74, 58, 45) * (1 + .24 * bn[..., None])
        c = mix(c, bark, inner * .82)
        he = he + inner * (3.2 + 1.3 * bn)
        r = r + inner * .1
        yy, xx = np.mgrid[0:h, 0:S].astype(F)
        for _ in range(26):                                # drawknife scallops: long bright shallow cuts
            cx, cy, L, W = rng.uniform(0, S), rng.uniform(0, h), rng.uniform(70, 230), rng.uniform(12, 30)
            X, Y = (xx - cx + S / 2) % S - S / 2, (yy - cy + h / 2) % h - h / 2
            q = (X / L) ** 2 + (Y / W) ** 2
            m = 1 - ss(.86, 1.0, q)
            c = mix(c, c * 1.17 + .012, m * .8)
            he -= m * (1 - q) * 5
        C[y0:y1], H[y0:y1], R[y0:y1] = c, he, r
    y0, y1 = LOGS["ends"]
    for i in range(4):
        c, he, r = disk_end(rng, 512, srgb(92, 67, 45), srgb(152, 120, 84), srgb(190, 160, 120))
        g = [.18, .42, .28, .5][i]
        c = mix(c, c.mean(-1, keepdims=True) * np.array([1.0, .97, .91], F), np.full(c.shape[:2], g, F))
        C[y0:y1, i * 512:i * 512 + 512], H[y0:y1, i * 512:i * 512 + 512], R[y0:y1, i * 512:i * 512 + 512] = c, he, r
    y0, y1 = LOGS["bark"]
    h = y1 - y0
    a = noise(rng, h, S, 1.0, 8, 160, 3.4, 1)
    fur = ss(-.1, .9, np.abs(a) * 1.3) * ss(-1.6, .4, noise(rng, h, S, 1.0, 14, 120, .8, 1.4))
    fn = noise(rng, h, S, .6, 30, 800, 2, 1)
    C[y0:y1] = mix(np.broadcast_to(srgb(46, 37, 31), (h, S, 3)), srgb(116, 98, 82), fur) * (1 + .12 * fn[..., None])
    H[y0:y1], R[y0:y1] = fur * 7 + fn * .7, .93
    y0, y1 = LOGS["mortar"]
    h = y1 - y0
    fn, md, lg = noise(rng, h, S, .3, 40, 900), noise(rng, h, S, 1.0, 8, 200), noise(rng, h, S, 1.6, 1, 14, 2)
    C[y0:y1] = srgb(164, 150, 128) * (1 + .055 * fn + .06 * md + .07 * lg)[..., None]
    H[y0:y1], R[y0:y1] = 1.0 * fn + 1.5 * md, .95
    st = cracks(rng, h, S, 90, 18, 60, 1.2, 6)             # straw in the daub
    C[y0:y1] = mix(C[y0:y1], srgb(176, 158, 112), st * .7)
    H[y0:y1] += st * 1.5
    ck = cracks(rng, h, S, 22, 40, 200, 1.6, 22)
    C[y0:y1] *= 1 - .5 * ck[..., None]
    H[y0:y1] -= ck * 3
    C[:LOGS["mortar"][0]] *= 1.16
    return C, normal(H, .55), orm(cavity(H), np.clip(R, 0, 1))


def planks():
    rng = np.random.default_rng(37)
    C, H, R = np.zeros((S, S, 3), F), np.zeros((S, S), F), np.zeros((S, S), F)
    conf = {"grey0": dict(p=((74, 64, 55), (126, 113, 98), (164, 152, 134)), weather=.52, nk=3, checks=20),
            "grey1": dict(p=((68, 57, 48), (118, 102, 85), (156, 140, 118)), weather=.40, nk=5, checks=24),
            "warm0": dict(p=((90, 64, 44), (144, 110, 78), (180, 146, 108)), weather=0, nk=4, checks=5),
            "warm1": dict(p=((78, 54, 38), (126, 93, 65), (162, 127, 92)), weather=0, nk=3, checks=6),
            "warm2": dict(p=((62, 40, 27), (106, 73, 48), (140, 102, 69)), weather=0, nk=4, checks=8),
            "beam": dict(p=((54, 40, 30), (94, 73, 54), (128, 104, 78)), weather=.12, nk=3, checks=26, tool=1.)}
    for k, a in conf.items():
        y0, y1 = PLANKS[k]
        p = [srgb(*q) for q in a.pop("p")]
        c, h, r, _ = wood(rng, y1 - y0, S, *p, kr=(8, 17), **a)
        if k.startswith("warm"):                           # worn, waxed, stained by use
            wear = ss(.2, 1.7, noise(rng, 256, S, 1.4, 1, 26, 2))
            c = mix(c, c * 1.14 + .01, wear * .7)
            r = r - .16 * wear
            for _ in range(5):
                cx, cy, q = rng.uniform(0, S), rng.uniform(30, 226), rng.uniform(16, 38)
                yy, xx = np.mgrid[0:256, 0:S].astype(F)
                d = np.hypot((xx - cx + S / 2) % S - S / 2, yy - cy) / q
                c *= (1 - .10 * (1 - ss(.7, 1.0, d)) - .10 * np.exp(-((d - .93) / .06) ** 2))[..., None]
            sc = cracks(rng, 256, S, 34, 20, 130, .8, 20)
            c = mix(c, c * 1.25, sc * .5)
            h -= sc * 1.2
        C[y0:y1], H[y0:y1], R[y0:y1] = c, h, r
    y0, y1 = PLANKS["paint"]                               # faded forest-green paint, chipped to grey wood
    c, h, r, _ = wood(rng, 256, S, srgb(76, 66, 57), srgb(126, 114, 100), srgb(160, 150, 134), nk=3, kr=(8, 15), weather=.45, checks=16)
    m1, m2 = noise(rng, 256, S, 1.1, 4, 160, 5, 1), noise(rng, 256, S, .5, 20, 600, 9, 1)
    keep = 1 - ss(.55, .75, m1 * .75 + m2 * .42 - h * .10)
    tone = noise(rng, 256, S, 1.4, 1, 20, 2)
    pc = srgb(66, 98, 84) * (1 + .09 * tone + .035 * m2)[..., None]
    pc = mix(pc, srgb(108, 134, 116), ss(.3, 2, noise(rng, 256, S, 1, 3, 90, 7, 1)) * .45)
    rim = np.clip(keep - np.roll(keep, 2, 0), 0, 1)
    C[y0:y1] = mix(c, pc, keep) * (1 - .3 * rim[..., None])
    H[y0:y1], R[y0:y1] = h * (1 - .6 * keep) + 2.0 * keep, mix(r[..., None], np.array([.66], F), keep)[..., 0]
    y0, y1 = PLANKS["endgrain"]
    h = y1 - y0
    yy, xx = np.mgrid[0:h, 0:S].astype(F)
    f = (yy + 26 * np.cos(xx / S * 2 * np.pi * 8) + 3 * noise(rng, h, S, 1.4, 2, 20)) / 7.
    fr = f - np.floor(f)
    la = ss(.3, .9, fr) * (1 - ss(.93, 1, fr))
    fn = noise(rng, h, S, .5, 20, 700)
    C[y0:y1] = mix(np.broadcast_to(srgb(150, 120, 86), (h, S, 3)), srgb(96, 70, 48), la * .8 + .1 * fn + .1)
    H[y0:y1], R[y0:y1] = -la * 1.2 + .6 * fn, .88
    y0, y1 = PLANKS["split"]                               # freshly split firewood
    c, h, r, _ = wood(rng, y1 - y0, S, srgb(112, 78, 48), srgb(166, 126, 82), srgb(196, 160, 112), nk=2, kr=(7, 12), checks=22)
    fl = noise(rng, y1 - y0, S, .9, 6, 160, 14, 1)
    C[y0:y1], H[y0:y1], R[y0:y1] = c * (1 + .09 * fl[..., None]), h + fl * 2.6, .85
    return C, normal(H, .55), orm(cavity(H), np.clip(R, 0, 1))


def shingles():
    """32 split cedar shakes, grain vertical, butt (weathered lower edge) at the bottom of each 256 x 512 cell"""
    rng = np.random.default_rng(53)
    C, H, R = np.zeros((S, S, 3), F), np.zeros((S, S), F), np.zeros((S, S), F)
    n = 0
    for j in range(4):
        for i in range(8):
            w = rng.uniform(.15, .62)
            base = [((66, 54, 46), (108, 93, 79), (142, 127, 110)), ((62, 48, 39), (104, 83, 66), (140, 116, 93)),
                    ((60, 55, 51), (100, 95, 89), (136, 131, 123))][rng.integers(0, 3)]
            c, h, r, _ = wood(rng, 256, 512, *[srgb(*q) for q in base], nk=int(rng.random() < .3), kr=(7, 12), weather=w, checks=int(rng.integers(3, 8)),
                              ring_k=.8, tone=rng.uniform(-.1, .08))
            rg = noise(rng, 256, 512, .8, 5, 120, 16, 1)    # riven ridges
            c, h = c * (1 + .10 * rg[..., None]), h * 1.1 + rg * 3.4
            c, h, r = c.transpose(1, 0, 2) * 1.22, h.T, r.T
            t = (np.arange(512) / 511)[:, None]
            damp = ss(.80, 1.0, t + .035 * noise(rng, 512, 256, 1.2, 4, 80))
            c = c * (1 - .30 * damp[..., None]) * (1 - .22 * (1 - ss(.30, .52, t + .05 * rg.T)))[..., None]   # shade under the course above
            spk = ss(1.3, 2.0, noise(rng, 512, 256, .8, 12, 200))
            c = mix(c, srgb(126, 132, 112), spk * .35 * (rng.random() < .5))
            C[j * 512:j * 512 + 512, i * 256:i * 256 + 256] = c
            H[j * 512:j * 512 + 512, i * 256:i * 256 + 256] = h
            R[j * 512:j * 512 + 512, i * 256:i * 256 + 256] = np.clip(r + .06, 0, 1)
            n += 1
    return C, normal(H, .55), orm(cavity(H), np.clip(R, 0, 1))


def stone():
    """tileable field stone skin (3 units): grain, chipped planes, pits, a few crustose lichens"""
    rng = np.random.default_rng(71)
    f1, f2, f3 = noise(rng, S, S, 1.5, 2, 40), noise(rng, S, S, 1.1, 8, 240), noise(rng, S, S, .35, 60, 1000)
    pl = noise(rng, S, S, 1.8, 3, 60)
    st = np.floor(pl * 2.2 + .4 * f2) / 2.2                 # terraces: flaked planes
    ed = np.abs(st - np.roll(np.roll(st, 2, 0), 2, 1))
    h = st * 5 + f2 * 2.2 + f3 * .55 + f1 * 2
    v = 1 + .10 * f1 + .075 * f2 + .06 * f3 + .05 * st
    c = srgb(128, 125, 119) * v[..., None]
    hue = noise(rng, S, S, 1.5, 2, 24)
    c = c * (1 + np.stack([hue * .024, hue * .004, -hue * .026], -1))
    pit = ss(1.5, 2.3, noise(rng, S, S, .5, 40, 420))
    c *= (1 - .38 * pit - .25 * np.clip(ed * 1.2, 0, 1))[..., None]
    h -= pit * 3
    y, x = np.mgrid[0:S, 0:S].astype(F)
    fine = noise(rng, S, S, .5, 40, 700)
    pal = [srgb(150, 156, 136), srgb(166, 160, 138), srgb(134, 146, 128)]
    for _ in range(46):
        q = 9 + 44 * rng.random() ** 2
        cx, cy = rng.uniform(0, S, 2)
        X, Y = (x - cx + S / 2) % S - S / 2, (y - cy + S / 2) % S - S / 2
        near = (np.abs(X) < q * 1.6) & (np.abs(Y) < q * 1.6)
        yy, xx = np.nonzero(near)
        X, Y = X[near], Y[near]
        a = np.arctan2(Y, X)
        d = np.hypot(X, Y) / (q * (1 + .12 * np.sin(3 * a + cx) + .09 * np.sin(7 * a + cy) + .06 * np.sin(13 * a)) + fine[near] * 1.2)
        m = (1 - ss(.9, 1.0, d)) * (.45 + .5 * ss(.3, .85, d)) * .75
        c[yy, xx] = c[yy, xx] * (1 - m[:, None]) + pal[rng.integers(0, 3)] * (1 + .07 * fine[near])[:, None] * m[:, None]
        h[yy, xx] += m * 1.6
    return c, normal(h, .45), orm(cavity(h, .03), np.clip(.86 + .05 * f2, 0, 1))


# -------------------------------------------------------------------------------------------- props atlas
def segd(X, Y, x0, y0, x1, y1):
    vx, vy = x1 - x0, y1 - y0
    t = np.clip(((X - x0) * vx + (Y - y0) * vy) / (vx * vx + vy * vy + 1e-9), 0, 1)
    return np.hypot(X - x0 - t * vx, Y - y0 - t * vy), t


def poly_mask(X, Y, pts, soft=1.2):
    """soft filled polygon (even-odd) with anti-aliased border"""
    ins, d = np.zeros(X.shape, bool), np.full(X.shape, 1e9, F)
    n = len(pts)
    for i in range(n):
        (xa, ya), (xb, yb) = pts[i], pts[(i + 1) % n]
        if ya != yb:
            c = ((ya > Y) != (yb > Y)) & (X < (xb - xa) * (Y - ya) / (yb - ya) + xa)
            ins ^= c
        d = np.minimum(d, segd(X, Y, xa, ya, xb, yb)[0])
    return np.clip(np.where(ins, d, -d) / soft + .5, 0, 1), np.where(ins, d, -d)


def spline(pts, n=14):
    p = np.array(pts, float)
    out = []
    m = len(p)
    for i in range(m):
        a, b, c, d = p[(i - 1) % m], p[i], p[(i + 1) % m], p[(i + 2) % m]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (-a + 3 * b - 3 * c + d) * t ** 3))
    return np.array(out)


FORE = [(.03, -.10), (.20, -.38), (.50, -.66), (.80, -.78), (.90, -.68), (.82, -.44), (.66, -.16), (.40, .0), (.10, .03)]
HIND = [(.05, .0), (.36, .0), (.62, .10), (.70, .32), (.56, .56), (.36, .66), (.20, .48), (.08, .20)]


def butterfly(c, X, Y, s, cols, rng, ink=srgb(44, 34, 28), strength=.88):
    """watercolour specimen: mirrored wings with veins, margin, eyespots; X,Y centred pixel grids, s = half span in px"""
    A = np.abs(X)
    gr = noise(rng, *(X.shape), 1.2, 6, 200) if min(X.shape) > 8 else 0
    for k, (shape, root) in enumerate(((HIND, (.05, .06)), (FORE, (.04, -.06)))):
        m, d = poly_mask(A / s, Y / s, spline(shape), 1.4 / s)
        u = np.hypot(A / s - root[0], Y / s - root[1])
        base = mix(np.broadcast_to(cols[0], c.shape), cols[1], np.clip(ss(.05, .75, u) + .10 * gr, 0, 1))
        band = ss(.095, .055, d + .012 * gr)
        base = mix(base, cols[2], band * .92)
        ang = np.arctan2(Y / s - root[1], A / s - root[0])
        for j in range(7):                                  # veins
            a0 = (-1.05 + j * .17) if k else (-.05 + j * .24)
            dd = np.abs(ang - a0 - .10 * (u - .3)) * u * s
            base = mix(base, cols[2] * .8, np.clip(1.5 - dd, 0, 1) * ss(.12, .22, u) * .75)
        for j in range(6):                                  # marginal dots
            a0 = (-1.0 + j * .16) if k else (.05 + j * .24)
            w = np.array([np.cos(a0), np.sin(a0)])
            for rr in np.linspace(.3, 1.2, 40):
                q = np.array(root) + w * rr
                _, dq = poly_mask(np.array([[q[0]]]), np.array([[q[1]]]), spline(shape), .1)
                if dq[0, 0] < .045:
                    break
            e = np.hypot(A / s - q[0], Y / s - q[1])
            base = mix(base, cols[3], (1 - ss(.016, .024, e)) * .95)
        if k == 0 or len(cols) > 5:
            q = (.46, .34) if k == 0 else (.62, -.50)
            e = np.hypot(A / s - q[0], Y / s - q[1])
            base = mix(base, ink, 1 - ss(.075, .085, e))
            base = mix(base, cols[4], 1 - ss(.050, .058, e))
            base = mix(base, ink, 1 - ss(.026, .032, e))
        edge = np.clip(1.6 - np.abs(d) * s, 0, 1)
        c[:] = mix(c, base * (1 + .06 * np.asarray(gr)[..., None]), m * strength)
        c[:] = mix(c, ink, edge * .8)
    bw = .036 * (1 - .5 * ss(.1, .5, Y / s)) * ss(-.2, -.12, Y / s) * (1 - ss(.42, .50, Y / s))
    b = np.clip((bw - np.abs(X) / s) * s, 0, 1) * (np.abs(Y / s) < .55)
    c[:] = mix(c, ink * (1.25 + .4 * np.sin(Y / s * 60))[..., None], b * .95)
    for sg in (-1, 1):
        d, _ = segd(X, Y, 0, -.15 * s, sg * .20 * s, -.50 * s)
        c[:] = mix(c, ink, np.clip(1.4 - d, 0, 1) * .9)
        c[:] = mix(c, ink, np.clip(.022 * s - np.hypot(X - sg * .20 * s, Y + .50 * s), 0, 1))


def paper(rng, h, w, tone=(206, 190, 156)):
    c = np.broadcast_to(srgb(*tone), (h, w, 3)).copy()
    c *= (1 + .035 * noise(rng, h, w, .4, 30, 900) + .05 * noise(rng, h, w, 1.4, 2, 40))[..., None]
    y, x = np.mgrid[0:h, 0:w].astype(F)
    e = np.minimum(np.minimum(x, w - x), np.minimum(y, h - y)) / min(h, w)
    return c * (1 - .24 * ss(.10, 0, e + .015 * noise(rng, h, w, 1.2, 4, 80)))[..., None]


def scribble(c, rng, x0, y0, x1, lines, step, ink):
    """illegible handwriting"""
    H, W = c.shape[:2]
    for j in range(lines):
        x, y = x0, y0 + j * step
        end = x1 - rng.uniform(0, .35) * (x1 - x0) * (rng.random() < .4)
        while x < end:
            L = rng.uniform(14, 42)
            t = np.arange(0, L, .22)
            yy = y + np.sin(t * 1.15 + rng.uniform(0, 6)) * 2.4 * (.55 + .45 * np.sin(t * .37 + rng.uniform(0, 6))) - (rng.random() < .3) * 3 * np.exp(-((t - L / 2) / 2) ** 2)
            xi, yi = (x + t).astype(int), yy.astype(int)
            ok = (xi >= 0) & (xi < W - 1) & (yi >= 0) & (yi < H - 1)
            c[yi[ok], xi[ok]] = c[yi[ok], xi[ok]] * .45 + ink * .55
            x += L + rng.uniform(6, 11)


def props():
    rng = np.random.default_rng(91)
    C, H, R = np.full((S, S, 3), .4, F), np.zeros((S, S), F), np.full((S, S), .9, F)

    def put(k, c, h, r=.92):
        x0, y0, x1, y1 = PROPS[k]
        C[y0:y1, x0:x1], H[y0:y1, x0:x1], R[y0:y1, x0:x1] = c, h, r

    def weave(h, w, p=5.):
        y, x = np.mgrid[0:h, 0:w].astype(F)
        a, b = np.sin(x * np.pi / p), np.sin(y * np.pi / p)
        k = ((np.floor(x / p) + np.floor(y / p)) % 2)
        return np.where(k > 0, np.abs(a), np.abs(b)) - .6

    # quilt: eight-pointed stars alternating with plain, hand-stitched squares
    n, q = 1024, 128
    y, x = np.mgrid[0:n, 0:n].astype(F)
    wx, wy = noise(rng, n, n, 1.8, 1, 16) * 2.2, noise(rng, n, n, 1.8, 1, 16) * 2.2
    X, Y = x + wx, y + wy
    ci, cj = np.floor(X / q).astype(int) % 8, np.floor(Y / q).astype(int) % 8
    u, v = X / q - np.floor(X / q) - .5, Y / q - np.floor(Y / q) - .5
    cloth = np.array([srgb(134, 58, 48), srgb(58, 84, 92), srgb(172, 128, 62), srgb(84, 102, 70), srgb(150, 86, 62), srgb(92, 72, 96), srgb(66, 100, 104), srgb(176, 152, 112)])
    cream = srgb(188, 174, 144)
    h1 = (ci * 5 + cj * 3 + (ci * cj) % 3) % 8
    star = (ci + cj) % 2 == 0
    au, av = np.abs(u), np.abs(v)
    mx, mn = np.maximum(au, av), np.minimum(au, av)
    inner = mx < .25
    pt = (mx >= .25) & (mn < .25) & ((mx - .25) + mn < .25)
    c = np.where(star[..., None], cream, cloth[h1])
    c = np.where((star & pt)[..., None], cloth[(h1 + 1) % 8], c)
    c = np.where((star & inner)[..., None], cloth[(h1 + 3) % 8], c)
    c = np.where((~star & (np.abs(au + av - .36) < .035))[..., None], cream * .93, c)
    tiny = (np.sin(X * .42) * np.sin(Y * .42) > .72) & (h1 % 3 == 0) & ~star
    c = np.where(tiny[..., None], mix(c, cream, np.full((n, n), .55, F)), c)
    seam = np.minimum(.5 - mx, 1) * q
    sm = np.where(star, np.minimum(np.abs(mx - .25) * q, np.where(mx > .25, np.abs(mx - .25 + mn - .25) * q * .7, 99)), 99)
    d = np.minimum(seam, sm)
    puff = 1 - np.exp(-d / 11)
    st = (np.abs(d - 7) < 1.1) & (np.sin((X + Y) * .75) > -.1)
    we = weave(n, n, 3.)
    c = c * (.70 + .30 * puff + .045 * we + .05 * noise(rng, n, n, 1.2, 3, 60))[..., None]
    c = np.where(st[..., None], cream * .92, c)
    wr = noise(rng, n, n, 1.5, 4, 40)
    put("quilt", c, puff * 13 + we * .9 + wr * 5 - st * 2)
    # rug: woven bands, zigzag and diamonds
    h, w = 512, 1024
    y, x = np.mgrid[0:h, 0:w].astype(F)
    red, navy, och, crm = srgb(128, 52, 42), srgb(46, 58, 74), srgb(170, 122, 58), srgb(186, 168, 134)
    c = np.broadcast_to(red, (h, w, 3)).copy()
    xs, ys = np.floor(x / 4) * 4, np.floor(y / 4) * 4
    a = np.abs((ys / 512) - .5) * 2
    ex = np.minimum(xs, w - 4 - xs)
    zz = np.abs((ys / 32) % 2 - 1) * 26
    for lo, hi, co in ((0, 28, navy), (28, 40, crm), (40, 60, och), (128, 140, crm), (140, 168, navy), (168, 176, och)):
        c[(ex >= lo) & (ex < hi)] = co
    c[(ex >= 64) & (ex < 124) & (np.abs(ex - 80 - zz) < 9)] = crm
    c[(ex >= 64) & (ex < 124) & (np.abs(ex - 94 - zz) < 5)] = navy
    for k in range(3):
        cx = w / 2 + (k - 1) * 196
        dd = np.abs(xs - cx) / 92 + np.abs(ys - 256) / 205
        for lo, hi, co in ((.92, 1.0, crm), (.74, .92, navy), (.66, .74, och), (.36, .44, crm), (.0, .2, och)):
            c[(dd >= lo) & (dd < hi)] = co
    rows = np.sin(y * np.pi / 4)
    ty = noise(rng, h, w, .7, 6, 300, 6, 1)
    wearm = ss(.4, 2.2, noise(rng, h, w, 1.3, 2, 30))
    c = mix(c * (1 + .08 * rows + .085 * ty)[..., None], srgb(140, 116, 92), wearm * .28)
    put("rug", c, rows * 1.6 + ty * 1.2 + np.sin(x * np.pi / 6) * .7, .96)
    we = weave(512, 512, 3.)
    fo = noise(rng, 512, 512, 1.4, 3, 40)
    sl = noise(rng, 512, 512, .8, 20, 400, 10, 1)
    put("linen", srgb(184, 174, 150) * (1 + .05 * we + .05 * fo + .035 * sl)[..., None], we * 1.1 + fo * 2 + sl * .5, .93)
    fz, fo = noise(rng, 512, 512, .25, 50, 900, 1.5, 1), noise(rng, 512, 512, 1.4, 3, 40)
    y, x = np.mgrid[0:512, 0:512].astype(F)
    tw = np.sin((x + y) * np.pi / 4)
    put("wool", srgb(62, 78, 58) * (1 + .09 * fz + .06 * fo + .07 * tw)[..., None], fz * .7 + tw * .8 + fo * .4, .97)
    # hand-drawn forest map
    h, w = 384, 512
    c = paper(rng, h, w)
    y, x = np.mgrid[0:h, 0:w].astype(F)
    ink = srgb(70, 50, 36)
    el = noise(rng, h, w, 1.9, 4, 18)
    for lv in np.arange(-1.6, 2.4, .5):                    # contour lines
        g = np.hypot(*np.gradient(el)) + 1e-4
        c = mix(c, srgb(140, 108, 76), np.clip(1.1 - np.abs(el - lv) / g, 0, 1) * .5)
    lake = ss(-1.45, -1.6, el)
    c = mix(c, srgb(104, 136, 140), lake * .7)
    ry = 210 + 58 * np.sin(x / 74.) + 20 * np.sin(x / 27.)
    c = mix(c, srgb(82, 118, 126), np.clip(3.6 - np.abs(y - ry), 0, 1) * .85)
    py = 90 + x * .42 + 24 * np.sin(x / 41.)
    c = mix(c, srgb(134, 52, 40), np.clip(2.0 - np.abs(y - py), 0, 1) * (np.sin(x * .42) > -.2) * .85)
    for _ in range(95):                                    # little firs
        cx, cy, s = rng.uniform(30, w - 30), rng.uniform(34, h - 30), rng.uniform(5, 9)
        if abs(cy - ry[0, int(cx)]) < 14 or el[int(cy), int(cx)] < -1.4:
            continue
        tri = np.clip((s - np.abs(x - cx) * 2 - (cy - y) * .9) * (np.abs(y - cy) < s), 0, 1)
        c = mix(c, srgb(84, 100, 68), tri * .75)
        c = mix(c, ink, np.clip(1.2 - np.abs(x - cx), 0, 1) * ((y > cy) & (y < cy + s * .8)) * .8)
    for cx, cy in ((398, 262), (120, 146)):
        m, d = poly_mask(x, y, [(cx - 10, cy + 9), (cx - 10, cy - 2), (cx, cy - 13), (cx + 10, cy - 2), (cx + 10, cy + 9)])
        c = mix(mix(c, srgb(150, 62, 46), m * .8), ink, np.clip(1.6 - np.abs(d), 0, 1) * .8)
    r = np.hypot(x - 450, y - 62)                          # compass rose
    a = np.arctan2(y - 62, x - 450)
    c = mix(c, ink, np.clip(1.3 - np.abs(r - 26), 0, 1) * .8)
    c = mix(c, ink, (r < 34 * np.abs(np.cos(2 * a)) ** 6 + 3).astype(F) * .75)
    e = np.minimum(np.minimum(x, w - x), np.minimum(y, h - y))
    c = mix(c, ink, (np.clip(1.4 - np.abs(e - 15), 0, 1) + np.clip(.9 - np.abs(e - 20), 0, 1)).clip(0, 1) * .6)
    fold = np.minimum(np.abs(x - w / 3), np.abs(x - 2 * w / 3)).clip(0, 50)
    fold = np.minimum(fold, np.abs(y - h / 2))
    c *= (1 - .20 * np.exp(-fold / 3))[..., None]
    put("map", c, -np.exp(-fold / 4) * 5 + noise(rng, h, w, .5, 30, 700) * .4, .9)
    # open notebook
    c = paper(rng, h, w, (212, 200, 172))
    gut = np.abs(x - w / 2)
    c *= (1 - .42 * np.exp(-gut / 12) - .10 * np.exp(-gut / 50))[..., None]
    scribble(c, rng, 28, 40, 226, 8, 19, srgb(52, 46, 54))
    scribble(c, rng, 28, 256, 226, 5, 19, srgb(52, 46, 54))
    s = c[196:246, 60:200]
    sub = c[30:236, 280:490]
    yy, xx = np.mgrid[0:206, 0:210].astype(F)
    butterfly(sub, xx - 105, yy - 106, 96, [srgb(182, 108, 48), srgb(196, 140, 66), srgb(70, 46, 34), srgb(210, 196, 160), srgb(80, 112, 130)], rng)
    scribble(c, rng, 292, 262, 480, 5, 19, srgb(52, 46, 54))
    for k in range(3):                                     # pressed fern sprig sketch
        t = np.linspace(0, 1, 60)
        for q in t:
            cx, cy = 60 + q * 130, 236 - 22 * np.sin(q * 2.2)
            L = 13 * (1 - q) + 2
            for sg in (-1, 1):
                d, _ = segd(x[195:256, 40:230], y[195:256, 40:230], cx, cy, cx + 5, cy + sg * L)
                c[195:256, 40:230] = mix(c[195:256, 40:230], srgb(84, 98, 60), np.clip(1.2 - d, 0, 1) * .35)
    put("notebook", c, -np.exp(-gut / 9) * 9 + noise(rng, h, w, .5, 30, 700) * .3, .9)
    # book spines, 8 x 128 px
    bc = [(112, 44, 36), (44, 68, 72), (92, 74, 44), (58, 78, 50), (74, 48, 62), (136, 96, 52), (52, 52, 66), (98, 60, 40)]
    y, x = np.mgrid[0:384, 0:128].astype(F)
    for i in range(8):
        g, l = noise(rng, 384, 128, .8, 10, 400), noise(rng, 384, 128, 1.3, 3, 40)
        e = np.minimum(x, 127 - x)
        c = srgb(*bc[i]) * (1 + .08 * g + .10 * l + .28 * np.exp(-e / 5))[..., None]
        hh = g * 1.0
        for yb in ((40, 344), (40, 92, 292, 344), (70, 314), (40, 192, 344), (50, 60, 324, 334), (40, 110, 180, 250, 344), (60, 324), (40, 80, 304, 344))[i]:
            b = np.exp(-((y - yb) / 5) ** 2)
            hh += b * 7
            c = mix(c, srgb(174, 140, 72), np.clip(1.6 - np.abs(np.abs(y - yb) - 9), 0, 1) * .85)
        if i % 2 == 0:
            m = np.abs(x - 64) / 26 + np.abs(y - 192) / 34
            c = mix(c, srgb(170, 136, 70), ((m < 1) & (m > .78) | (m < .35)).astype(F) * .8)
        x0 = 1024 + i * 128
        C[1024:1408, x0:x0 + 128], H[1024:1408, x0:x0 + 128], R[1024:1408, x0:x0 + 128] = c, hh, .72
    # framed butterfly studies (monarch, admiral, skipper-like, blue)
    pal = [[srgb(176, 84, 30), srgb(206, 124, 48), srgb(46, 34, 30), srgb(214, 200, 170), srgb(206, 140, 70)],
           [srgb(48, 60, 66), srgb(82, 108, 116), srgb(38, 36, 40), srgb(208, 200, 180), srgb(178, 88, 50), 1],
           [srgb(92, 66, 46), srgb(150, 112, 70), srgb(62, 44, 34), srgb(212, 190, 130), srgb(196, 160, 90)],
           [srgb(78, 98, 150), srgb(124, 146, 188), srgb(56, 58, 84), srgb(210, 208, 200), srgb(186, 140, 84), 1]]
    for i in range(4):
        h, w = 448, 384
        c = paper(rng, h, w, (208, 197, 170))
        y, x = np.mgrid[0:h, 0:w].astype(F)
        tint = np.exp(-(((x - 192) / 150) ** 2 + ((y - 190) / 150) ** 2))
        c = mix(c, [srgb(190, 196, 168), srgb(204, 186, 158), srgb(182, 194, 182), srgb(206, 194, 170)][i], tint * .5)
        butterfly(c, x - 192, y - 196, 158, pal[i], rng)
        scribble(c, rng, 128, 396, 262, 1, 18, srgb(70, 54, 44))
        for k in range(26):                                # a leaf sprig under the specimen
            q = k / 25
            cx, cy = 92 + q * 200, 352 + 14 * np.sin(q * 3.1)
            L = 17 * math.sin(math.pi * min(1, q + .12))
            for sg in (-1, 1):
                d, t = segd(x[300:400], y[300:400], cx, cy, cx + 12, cy + sg * L)
                c[300:400] = mix(c[300:400], srgb(92, 112, 68), np.clip(1 + 2.6 * np.sin(np.pi * t) - d, 0, 1) * .55)
        put(f"study{i}", c, noise(rng, h, w, .5, 30, 700) * .4, .85)
    # sign: painted butterfly and arrow-less trail blaze on a dark green board
    h, w = 256, 512
    c, hh, r, _ = wood(rng, h, w, srgb(76, 58, 42), srgb(126, 100, 72), srgb(158, 132, 98), nk=2, kr=(8, 14), weather=.25, checks=10)
    y, x = np.mgrid[0:h, 0:w].astype(F)
    c2 = c.copy()
    butterfly(c2, x - 256, y - 134, 116, [srgb(196, 178, 130), srgb(204, 188, 146), srgb(176, 150, 98), srgb(210, 196, 160), srgb(176, 96, 52)], rng, ink=srgb(64, 48, 36), strength=.95)
    keep = 1 - ss(.7, 1.1, noise(rng, h, w, .9, 6, 200, 6, 1))
    put("sign", mix(c, c2, .25 + .75 * keep), hh, .85)
    y, x = np.mgrid[0:192, 0:512].astype(F)
    ln = np.sin(y * 1.5 + noise(rng, 192, 512, 1.4, 2, 40)) * .5
    put("pages", srgb(196, 182, 148) * (1 + .13 * ln + .04 * noise(rng, 192, 512, .6, 10, 300, 8, 1))[..., None], ln * 1.6)
    for k, co, b, am, ro, sx in (("leather", (96, 66, 44), .45, .08, .62, 1), ("felt", (94, 78, 56), .5, .07, .96, 1), ("antler", (170, 148, 116), .9, .13, .6, 1),
                                 ("herb", (104, 116, 70), .7, .16, .9, 1), ("lavender", (116, 96, 134), .6, .16, .9, 1), ("cream", (190, 180, 158), 1.4, .04, .34, 1),
                                 ("terracotta", (158, 92, 62), .9, .08, .88, 3), ("soil", (62, 48, 38), .5, .22, .97, 1), ("wax", (198, 186, 152), 1.4, .04, .5, 1),
                                 ("blue", (62, 88, 104), 1.2, .07, .36, 1), ("straw", (166, 140, 88), .6, .16, .92, 1)):
        g, l = noise(rng, 192, 170, b, 10, 700, sx), noise(rng, 192, 170, 1.4, 4, 40)
        put(k, srgb(*co) * (1 + am * g + am * .7 * l)[..., None], g * (2.4 if k in ("soil", "antler") else .7), ro)
    y, x = np.mgrid[0:192, 0:170].astype(F)
    tw = np.sin((x + y * 1.0) * 2 * np.pi / 34)
    fz = noise(rng, 192, 170, .6, 16, 600)
    put("rope", srgb(154, 130, 90) * (.84 + .22 * tw + .09 * fz)[..., None], tw * 6 + fz, .94)
    return C, normal(H, .5, False), orm(cavity(H), np.clip(R, 0, 1))


def metal():
    rng = np.random.default_rng(17)
    n = 1024
    C, H, R = np.zeros((n, n, 3), F), np.zeros((n, n), F), np.zeros((n, n), F)
    M = np.zeros((n, n), F)

    def put(k, c, h, r, m):
        x0, y0, x1, y1 = METAL[k]
        C[y0:y1, x0:x1], H[y0:y1, x0:x1], R[y0:y1, x0:x1], M[y0:y1, x0:x1] = c, h, r, m
    a, b, f = noise(rng, 1024, 512, 1.0, 14, 120), noise(rng, 1024, 512, 1.4, 3, 30), noise(rng, 1024, 512, .5, 40, 900)
    rust = ss(.5, 1.5, b + .4 * a)
    c = mix(srgb(82, 80, 80) * (1 + .10 * a + .05 * f)[..., None], srgb(116, 74, 48) * (1 + .15 * f)[..., None], rust * .7)
    put("iron", c, a * 3.4 + f * .6, np.clip(.56 + .06 * a + .3 * rust, 0, 1), .55 * (1 - rust))
    for k, co, m, ro in (("brass", (178, 138, 70), .75, .36), ("tin", (142, 146, 146), .65, .42)):
        a, b, f = noise(rng, 512, 512, .9, 10, 90), noise(rng, 512, 512, 1.4, 3, 30), noise(rng, 512, 512, .4, 40, 900, 4)
        d = ss(.4, 1.8, b)
        put(k, mix(srgb(*co) * (1 + .05 * a + .04 * f)[..., None], srgb(*co) * .52, d * .6), a * 1.2 + f * .4, np.clip(ro + .06 * a + .25 * d, 0, 1), m * (1 - .4 * d))
    return C, normal(H, .5, False), orm(cavity(H), R, M)


def glow():
    """256 px: left half glowing embers with a cooling crust, right half flame gradient (bottom amber -> top pale)"""
    rng = np.random.default_rng(5)
    a, b = noise(rng, 256, 128, 1.1, 14, 200), noise(rng, 256, 128, .8, 40, 900)
    t = np.clip(.62 - np.abs(a) * .55 + .08 * b, 0, 1)
    e = np.where((t < .5)[..., None], mix(np.broadcast_to(srgb(60, 20, 12), (256, 128, 3)), srgb(236, 96, 24), t * 2), mix(np.broadcast_to(srgb(236, 96, 24), (256, 128, 3)), srgb(255, 208, 120), t * 2 - 1))
    v = np.linspace(1, 0, 256)[:, None]
    fl = mix(np.broadcast_to(srgb(255, 168, 66), (256, 128, 3)), srgb(255, 232, 170), np.broadcast_to(ss(0, .7, v), (256, 128)))
    c = np.concatenate([e, fl], 1)
    return c, None, None


MAPS = dict(logs=logs, planks=planks, shingles=shingles, stone=stone, props=props, metal=metal, glow=glow)


def lin(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def get(name, force=False):
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, name + ".npz")
    if force or not os.path.exists(f):
        c, n, o = MAPS[name]()
        if name != "glow":
            L = np.maximum(c @ np.array([.3, .59, .11], F), .02)   # soft toe: nothing darker than ~0.045 linear, hue kept
            c = np.clip(c * ((L ** 3 + .235 ** 3) ** (1 / 3) / L)[..., None], .12, .875)
        d = {k: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8) for k, a in zip("cno", (c, n, o)) if a is not None}
        if "o" in d and d["o"].shape[0] == S:                 # occlusion / roughness are soft: half size
            d["o"] = d["o"].reshape(S // 2, 2, S // 2, 2, 3).mean((1, 3)).astype(np.uint8)
        np.savez(f, **d)
    return dict(np.load(f))


def png(path, a):
    h, w = a.shape[:2]
    raw = b"".join(b"\0" + a[i].tobytes() for i in range(h))
    ck = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ck(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ck(b"IDAT", zlib.compress(raw, 1)) + ck(b"IEND", b""))


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if "=" not in x]
    pv = [x[8:] for x in sys.argv[1:] if x.startswith("preview=")]
    for k in a or MAPS:
        d = get(k, True)
        print(k, d["c"].shape, d["c"].reshape(-1, 3).mean(0).round(), flush=True)
        if pv:
            png(f"{pv[0]}/tex_{k}.png", d["c"])
            if "n" in d:
                png(f"{pv[0]}/tex_{k}_n.png", d["n"][:1024, :1024])
