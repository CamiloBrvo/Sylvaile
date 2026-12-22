"""Hand-made tileable 2048 rock textures (numpy only): basecolor (sRGB), normal, ORM."""
import math
import numpy as np
from rocks_sdf import hash01, smooth01

F4 = np.float32
N = 2048


class Tex:
    def __init__(s, seed, n=N):
        s.n = n
        s.rng = np.random.default_rng(seed)
        s.yy, s.xx = np.mgrid[0:n, 0:n].astype(F4)

    def fft(s, beta, lo=1.0, hi=None, stretch=(1.0, 1.0)):
        """tileable noise, amplitude ~ f^-beta between lo and hi cycles per tile, unit std"""
        n = s.n
        fx = np.fft.rfftfreq(n) * n * stretch[0]
        fy = np.fft.fftfreq(n) * n * stretch[1]
        f = np.sqrt(fx[None] ** 2 + fy[:, None] ** 2)
        amp = np.where(f >= lo, np.maximum(f, 1e-6) ** -beta, 0.0)
        if hi:
            amp *= np.exp(-(f / hi) ** 2)
        sp = np.fft.rfft2(s.rng.standard_normal((n, n)).astype(F4)) * amp
        o = np.fft.irfft2(sp, (n, n))
        return ((o - o.mean()) / (o.std() + 1e-9)).astype(F4)

    def warp(s, img, dx, dy):
        n = s.n
        x, y = s.xx + dx, s.yy + dy
        x0, y0 = np.floor(x), np.floor(y)
        fx, fy = x - x0, y - y0
        x0, y0 = x0.astype(int) % n, y0.astype(int) % n
        x1, y1 = (x0 + 1) % n, (y0 + 1) % n
        return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy)
                + img[y1, x0] * (1 - fx) * fy + img[y1, x1] * fx * fy)

    def worley(s, cx, cy, dx=0, dy=0, jitter=0.9, seed=0):
        """tileable cells: border distance (px), centre distance (px), id"""
        n = s.n
        px, py = (s.xx + dx) / n * cx, (s.yy + dy) / n * cy
        bx, by = np.floor(px), np.floor(py)
        fx, fy = px - bx, py - by
        bx, by = bx.astype(np.int64), by.astype(np.int64)
        d1 = np.full((n, n), 9e9, F4)
        d2 = d1.copy()
        i1 = np.zeros((n, n), np.int64)
        sx, sy = n / cx, n / cy
        a = [np.zeros((n, n), F4) for _ in range(4)]
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                h = ((bx + ox) % cx) * 7919 + ((by + oy) % cy) * 104729 + seed * 31
                vx = (fx - ox - .5 - jitter * (hash01(h, 1) - .5)) * sx
                vy = (fy - oy - .5 - jitter * (hash01(h, 2) - .5)) * sy
                d = vx * vx + vy * vy
                m = d < d1
                m2 = ~m & (d < d2)
                a[2] = np.where(m, a[0], np.where(m2, vx, a[2]))
                a[3] = np.where(m, a[1], np.where(m2, vy, a[3]))
                d2 = np.where(m, d1, np.where(m2, d, d2))
                a[0], a[1] = np.where(m, vx, a[0]), np.where(m, vy, a[1])
                d1 = np.where(m, d, d1)
                i1 = np.where(m, h, i1)
        sep = np.sqrt((a[0] - a[2]) ** 2 + (a[1] - a[3]) ** 2) + 1e-6
        return (d2 - d1) / (2 * sep), np.sqrt(d1), i1

    def patch(s, cx, cy, r):
        k = np.arange(-int(r) - 2, int(r) + 3)
        ix, iy = (k + int(cx)) % s.n, (k + int(cy)) % s.n
        X, Y = np.meshgrid(k.astype(F4), k.astype(F4))
        return np.ix_(iy, ix), np.hypot(X, Y), np.arctan2(Y, X), X, Y


def lichen(t, col, h, rough, clusters, palette, rmin=14, rmax=62, seed=3):
    """foliose / crustose rosettes: lobed crisp rim, radial wrinkles, eroded centre, spore discs"""
    rng = np.random.default_rng(seed)
    fine = t.fft(0.5, 60, 700)
    mid = t.fft(1.2, 14)
    for cx, cy, sp, k, pi in clusters:
        for _ in range(k):
            R = rmin + (rmax - rmin) * rng.random() ** 2.2
            x, y = rng.normal(cx, sp), rng.normal(cy, sp * .8)
            ix, d, a, X, Y = t.patch(x, y, R * 1.45)
            lob = np.zeros_like(d)
            for f, am in ((2, .10), (3, .09), (5, .07), (9, .055), (15, .05), (26, .035)):
                lob += am * np.sin(f * a + rng.uniform(0, 6.3) + 1.2 * np.sin(a + rng.uniform(0, 6)))
            rr = R * (0.86 + lob) + mid[ix] * R * .07 + fine[ix] * 1.0
            q = d / np.maximum(rr, 1)
            m = 1 - smooth01(1 - 2.2 / R, 1.0, q)
            age = rng.random()
            hole = smooth01(.55, .2, q) * smooth01(.2, .9, mid[ix] + age * 1.4 - .5)        # dead centre shows stone
            m = m * (1 - .9 * hole)
            base = np.array(palette[pi]) * rng.uniform(.93, 1.05)
            wr = np.sin(a * int(R * .55) + 3 * mid[ix]) * smooth01(.25, .8, q)
            tone = 1 + .055 * wr + .05 * fine[ix] + .10 * smooth01(.72, .97, q) - .10 * smooth01(.8, .3, q)
            c = base[None, None] * tone[..., None]
            c[..., 2] *= 1 - .05 * smooth01(.9, .4, q)
            spot = (fine[ix] > 1.9) & (q < .6) & (pi != 2)
            c[spot] = c[spot] * .72
            shadow = (1 - smooth01(1.0, 1.0 + 5 / R, q)) * (1 - m)
            col[ix] = col[ix] * (1 - .28 * shadow[..., None])
            col[ix] = col[ix] + (c - col[ix]) * (m * .93)[..., None]
            h[ix] = h[ix] * (1 - .55 * m) + m * (2.0 + .9 * wr + .6 * fine[ix] + 1.2 * smooth01(.6, .95, q))
            rough[ix] = rough[ix] + (.95 - rough[ix]) * m


def stone_maps(seed=11, n=N):
    t = Tex(seed, n)
    k = n / 2048
    wx, wy = t.fft(1.9, 2, 60) * 34 * k, t.fft(1.9, 2, 60) * 34 * k
    fx, fy = t.fft(1.2, 20, 240) * 3.2 * k, t.fft(1.2, 20, 240) * 3.2 * k
    big, med, mott = t.fft(2.0, 1, 40), t.fft(1.6, 4, 160), t.fft(1.0, 24, 420)
    fine = t.fft(0.35, 120, 900)
    bed = t.warp(t.fft(1.3, 3, 220, (9.0, 1.0)), wx, wy * .9)                               # bedded streaks

    # plates: thin spalled sheets with crisp irregular lips
    f = t.warp(t.fft(1.75, 2, 90, (1.0, 1.7)), wx, wy) * 1.5 + .16 * mott
    lv = np.floor(f)
    fr = f - lv
    gate = smooth01(-.5, .6, t.fft(1.8, 2, 16))
    lip = smooth01(0, .055, fr)
    plate = (lv + lip) * 5.0 * k
    platem = t.fft(2.0, 2, 12)
    plate_id = hash01(lv.astype(np.int64) + 40, 3)
    lipline = (1 - smooth01(.0, .10, np.abs(fr - .02))) * gate

    # hairline cracks, two generations, fading in and out
    b1, _, i1 = t.worley(5, 6, wx * 1.5 + fx * 1.6, wy * 1.5 + fy * 1.6, seed=1)
    b2, _, i2 = t.worley(15, 17, wx + fx * 1.3, wy + fy * 1.3, seed=2)
    g1 = smooth01(.05, .8, t.fft(1.7, 3, 20))
    g2 = smooth01(.55, 1.25, t.fft(1.7, 3, 20))
    c1 = (1 - smooth01(.6 * k, 4.2 * k * (.6 + .4 * g1), b1)) * g1
    c2 = (1 - smooth01(.3 * k, 2.4 * k, b2)) * g2
    crack = np.maximum(c1, .75 * c2)
    halo = (1 - smooth01(2 * k, 20 * k, b1)) * g1

    # pits and mineral grains
    b3, d3, i3 = t.worley(84, 84, fx, fy, seed=3)
    pr = (hash01(i3, 7) ** 3 * 8.5 + 1.6) * k
    pit = (1 - smooth01(.45, 1.0, d3 / pr)) * (hash01(i3, 8) < .20 * (.4 + smooth01(-.6, .8, med)))
    b4, _, i4 = t.worley(400, 400, fx * .3, fy * .3, seed=4)
    g = hash01(i4, 9)
    b5, _, i5 = t.worley(190, 190, fx * .5, fy * .5, seed=5)
    g5 = hash01(i5, 9)

    warm = np.array([.645, .625, .590])
    cool = np.array([.578, .596, .600])
    ochre = np.array([.630, .580, .500])
    pale = np.array([.735, .720, .690])
    dark = np.array([.405, .405, .405])
    s = smooth01(-1.1, 1.1, big + .3 * med)[..., None]
    col = cool + (warm - cool) * s
    col = col + (ochre - col) * (smooth01(.7, 2.2, t.fft(1.7, 2, 60)) * .55)[..., None]        # iron bloom
    col = col + (pale - col) * (smooth01(.5, 2.0, bed) * .42)[..., None]
    col = col + (dark - col) * (smooth01(.6, 2.2, -bed) * .36)[..., None]
    col *= (1 + .075 * (plate_id - .5) * 2 * gate + .045 * med + .035 * mott + .022 * fine)[..., None]
    # crystals
    col *= (1 + .055 * (g - .5) * 2)[..., None]
    q = (g > .93) & (g5 > .25)
    m = (g < .035)
    col[q] = col[q] * .7 + np.array([.80, .79, .77]) * .3
    col[m] = col[m] * .68 + np.array([.24, .24, .25]) * .32
    fel = (g5 > .955)
    col[fel] = col[fel] * .7 + np.array([.76, .69, .60]) * .3
    # water stains: long soft runs with a mineral edge
    run = t.warp(t.fft(1.5, 2, 90, (1.0, 7.0)), wx * .5, wy * .3)
    st = smooth01(.55, 1.05, run)
    tide = np.exp(-((run - .62) / .10) ** 2)
    col *= (1 - .17 * st)[..., None]
    col += (tide * .035)[..., None] * np.array([1, .95, .82])
    # light catches on lips, dirt in recesses
    col *= (1 - .34 * lipline * (1 - lip))[..., None]
    col += (.075 * gate * smooth01(.05, .11, fr) * (1 - smooth01(.11, .24, fr)))[..., None]
    col += (halo * (1 - crack) * .03)[..., None]
    col *= (1 - .50 * crack)[..., None]
    col *= (1 - .42 * pit)[..., None]

    rugged = smooth01(-.2, 1.2, t.fft(1.8, 2, 14))                                           # calm faces next to coarse ones
    h = (t.fft(2.2, 2, 40) * 13 * k + med * 3.4 * k + mott * (.35 + .75 * rugged) * k + bed * 1.5 * k + fine * .38 * k
         + plate * (.5 + .9 * gate) + (g - .5) * .75 * k + (g5 - .5) * .7 * k
         - crack * 10.0 * k - pit * np.minimum(pr, 6) * 1.1)
    rough = .86 + .05 * mott * .5 - .10 * q + .05 * crack - .06 * st
    r = np.random.default_rng(seed + 1)
    pal = [(.655, .690, .610), (.735, .735, .700), (.645, .605, .480)]
    cl = [(300, 420, 46, 9, 0), (420, 560, 60, 5, 1), (1480, 1240, 60, 11, 0), (1330, 1420, 26, 3, 2),
          (980, 1830, 52, 7, 1), (760, 1050, 90, 4, 0), (1960, 1700, 70, 5, 1), (1130, 190, 40, 4, 0)]
    lichen(t, col, h, rough, [(a * k, b * k, c * k, d, e) for a, b, c, d, e in cl], pal, 9 * k, 74 * k)
    return finish_maps(t, col, h, rough, 1.0 / k * k)


def blur(a, r):
    """wrapped gaussian"""
    n = a.shape[0]
    fx = np.fft.rfftfreq(n)
    fy = np.fft.fftfreq(n)
    g = np.exp(-2 * (math.pi * r) ** 2 * (fx[None] ** 2 + fy[:, None] ** 2))
    return np.fft.irfft2(np.fft.rfft2(a) * g, a.shape).astype(F4)


def normal_from(h, strength=1.0):
    du = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .5 * strength
    dv = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .5 * strength
    nn = np.stack([-du, -dv, np.ones_like(h)], -1)
    return nn / np.linalg.norm(nn, axis=-1, keepdims=True) * .5 + .5


def finish_maps(t, col, h, rough, strength):
    cav = np.clip((blur(h, 7) - h) / 9, -1, 1.5) * .6 + np.clip((blur(h, 24) - h) / 22, -1, 1.5) * .4
    ao = np.clip(1 - .75 * np.maximum(cav, 0), .25, 1)
    col = col * (1 - .20 * np.clip(cav, -.5, 1))[..., None]
    col = np.clip(col, .23, .87)
    orm = np.stack([ao, np.clip(rough, .55, 1), np.zeros_like(ao)], -1)
    return col.astype(F4), normal_from(h, .62 * strength).astype(F4), orm.astype(F4), h
