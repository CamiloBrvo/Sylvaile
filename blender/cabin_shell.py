"""Cabin shell: foundation, notched log walls, roof, floor, porch, chimney and hearth, door, windows."""
import math
import numpy as np
import cabin_geo as G
from cabin_geo import A, add, at, board, box, log, stone, slab, flat, nail, prism, tube, lathe, rng_of, band

HX, HY = 5.25, 4.0                 # wall centre lines
RL, PITCH = .245, .42
FLOOR = .44
Z0 = .42                           # first log of the front / back walls; the side walls sit half a pitch higher
RIDGE, SLOPE = 7.44, .55
YF, YB = -7.3, 4.95                # roof ends
EAVE = 6.36
DOOR = (-.22, 2.22, 3.94)          # x0, x1, top (finished clear opening inside the frame)
WIN = (-1.15, 1.75, 1.39, 3.65)    # right wall: y0, y1, sill, head
FWIN = (-3.55, -2.15, 1.59, 3.03)  # front window x0 x1 z0 z1
BWIN = (-2.15, -.55, 2.01, 3.45)   # back window
CH_Y, CH_W = .6, 1.3               # chimney centre and half width


def under(x, y):
    """underside of the roof boards"""
    ax = np.abs(x)
    t = (np.asarray(y) - YF) / (YB - YF)
    sag = .24 * np.sin(np.pi * np.clip(t, 0, 1)) + .018 * np.sin(np.asarray(y) * 2.1 + np.sign(x))
    return RIDGE - sag * np.clip(1 - ax / HX, 0, 1) - SLOPE * ax - .05 * np.sin(np.pi * np.clip(ax / HX, 0, 1)) + .012 * np.sin(np.asarray(y) * 1.3 + 2 * np.sign(x)) * np.clip(ax - HX, 0, 1)


def roof_n(x):
    return G.unit([math.copysign(SLOPE, x), 0, 1])


# ------------------------------------------------------------------------------------------------ walls
def spans(a, b, z, holes):
    """[a, b] minus the openings that cross height z"""
    out = [(a, b, 1, 1)]
    for h0, h1, z0, z1 in holes:
        if z0 - RL * .72 < z < z1 + RL * .72:
            n = []
            for s, e, c0, c1 in out:
                if h1 <= s or h0 >= e:
                    n.append((s, e, c0, c1))
                else:
                    if h0 > s:
                        n.append((s, h0, c0, 0))
                    if h1 < e:
                        n.append((h1, e, 0, c1))
            out = n
    return out


def chink(p0, p1, out, z, seed):
    """clay between two courses, both faces of the wall"""
    L = np.linalg.norm(A(*p1) - A(*p0))
    if L < .1:
        return
    d = (A(*p1) - A(*p0)) / L
    for s in (-1, 1):
        o = A(*out) * s
        k = 1 if G.LOD else max(1, round(L / 1.6))
        r = rng_of("c", *np.round(p0, 2), s, seed)
        u = np.linspace(0, L, k + 1)
        rings = []
        for q in u:
            w, dp = .072 + r.uniform(-.012, .012), .188 + r.uniform(-.010, .012)
            c = A(*p0) + d * q + A(0, 0, z)
            pts = [c + o * (dp - .035) + A(0, 0, -w), c + o * dp + A(0, 0, -w * .15), c + o * (dp - .035) + A(0, 0, w)]
            if np.cross(d, A(0, 0, 1)) @ o > 0:                     # keep the skin facing out
                pts = pts[::-1]
            rings.append(pts)
        y0 = 1924
        G.sweep("wood_logs", rings, r.random() * 2048 + u * 512, [(y0, y0 + 60), (y0 + 60, y0 + 120)], 60, .92 + r.uniform(-.06, .06), closed=False)


def walls():
    fr = .13                                                         # frame thickness hidden behind the jambs
    fholes = [(DOOR[0] - fr, DOOR[1] + fr, -1, DOOR[2] + .05), (FWIN[0] - .1, FWIN[1] + .1, FWIN[2] - .12, FWIN[3] + .12)]
    bholes = [(BWIN[0] - .1, BWIN[1] + .1, BWIN[2] - .12, BWIN[3] + .12)]
    rholes = [(WIN[0] - fr, WIN[1] + fr, WIN[2] - fr, WIN[3] + fr)]
    seed = 0
    for y, holes in ((-HY, fholes), (HY, bholes)):
        for i in range(17):
            z = Z0 + i * PITCH
            r = rng_of("w", y, i)
            if i < 10:
                e = HX + (.56 if i < 9 else .16)                       # the top course stays under the eaves
                a, b = -e - r.uniform(-.09, .09), e + r.uniform(-.09, .09)
                cut = None
            else:
                xe = (RIDGE - .2 - z) / SLOPE
                if xe < .5:
                    break
                a, b = -xe, xe

                def lim(rg, y=y):
                    rg = rg.copy()
                    x = np.abs(rg[:, 0])
                    for _ in range(12):
                        x = x + (under(x * np.sign(rg[:, 0]), rg[:, 1]) + .025 - rg[:, 2]) / SLOPE * .8
                    rg[:, 0] = np.sign(rg[:, 0]) * np.maximum(x, .02)
                    return rg
                cut = (lim, lim)
            for s, t, c0, c1 in spans(a, b, z, holes):
                if t - s < .12:
                    continue
                full = cut is None
                log((s, y, z), (t, y, z), RL * r.uniform(.96, 1.05), None, seg=1.75, n=12, caps=(full and c0, full and c1), cut=cut, seed=seed)
                seed += 1
            z2 = z + PITCH / 2
            if i < 16:
                lim_ = HX if i < 10 else max(.1, (RIDGE - .28 - z2) / SLOPE)
                h2 = [(h[0], h[1], h[2] + .12, h[3] - .12) for h in holes]
                for s, t, _, _ in spans(-lim_, lim_, z2, h2):
                    chink((s, y, 0), (t, y, 0), (0, 1, 0), z2, i)
    for x, holes in ((-HX, []), (HX, rholes)):
        for i in range(10):
            z = Z0 + PITCH / 2 + i * PITCH
            r = rng_of("sw", x, i)
            rad = RL * r.uniform(.96, 1.05)
            a, b = -HY - .56 - r.uniform(-.09, .09), HY + .56 + r.uniform(-.09, .09)
            if i == 9:
                z, rad, a = z - .045, .205, -6.95                    # wall plate carries on over the porch
            for s, t, c0, c1 in spans(a, b, z, holes):
                log((x, s, z), (x, t, z), rad, None, seg=1.75, n=12, caps=(c0, c1), seed=seed, wob=.05 if i < 9 else .03)
                seed += 1
            if i < 9:
                z2 = z + PITCH / 2
                h2 = [(h[0], h[1], h[2] + .12, h[3] - .12) for h in holes]
                for s, t, _, _ in spans(-HY, HY, z2 - (.02 if i == 8 else 0), h2):
                    chink((x, s, 0), (x, t, 0), (1, 0, 0), z2 - (.02 if i == 8 else 0), i)


def foundation():
    r = rng_of("found")
    for ax, sgn, L, top in (("y", -1, HX, .21), ("y", 1, HX, .21), ("x", -1, HY, .43), ("x", 1, HY, .43)):
        n = A(0, sgn, 0) if ax == "y" else A(sgn, 0, 0)
        t = np.cross(A(0, 0, 1), n)
        base = (HY if ax == "y" else HX) + .30
        lo, hi = -L - .34, L + .34
        q = lo
        while q < hi - .2:
            w = min(r.uniform(.55, .95) if ax == "y" else r.uniform(.62, 1.0), hi - q)
            if hi - q - w < .3:
                w = hi - q
            c = q + w / 2
            wy = c * t[1]
            skip = ax == "x" and sgn < 0 and abs(wy - CH_Y) < CH_W - .2
            if not skip:
                h = top + (.32 if ax == "y" else .16)
                stone(t * c + n * (base + r.uniform(-.02, .05)) + A(0, 0, top - h / 2), t, (0, 0, 1), n, w * 1.07, h * 1.05, .62, seed=("f", round(c, 2), ax, sgn), bottom=False)
            q += w
    core = [[(-HX - .20, -HY - .20, z), (HX + .20, -HY - .20, z), (HX + .20, HY + .20, z), (-HX - .20, HY + .20, z)] for z in (-.3, .31)]
    slab("rock_fieldstone", core, (.72, .69, .64))
    flat("rock_fieldstone", core[1], .4)


# ------------------------------------------------------------------------------------------------ roof
def in_chimney(x, y, m=0.):
    return x < -5.42 + m and CH_Y - .80 - m < y < CH_Y + .80 + m


def roof():
    n = 7 if G.LOD else 14
    s = np.linspace(0, EAVE, n + 1)
    for sg in (-1, 1):
        for i in range(n):
            x0, x1 = s[i], s[i + 1]
            cut = sg < 0 and x1 > 5.5
            for ya, yb in (((YF, CH_Y - .78), (CH_Y + .78, YB)) if cut else ((YF, YB),)):
                k = max(1, round((yb - ya) / (6 if G.LOD else 1.9)))
                ys = np.linspace(ya, yb, k + 1)
                rings = []
                for y in ys:
                    xa, xb = x0 * sg, x1 * sg
                    lo0, lo1 = under(x0 * sg if x0 else 1e-6 * sg, y), under(xb, y)
                    pts = [(xa, y, lo0), (xb, y, lo1), (xb, y, lo1 + .05), (xa, y, lo0 + .05)]
                    rings.append(pts if sg < 0 else pts[::-1])        # counter-clockwise looking towards -y ... +y
                r = rng_of("deck", i, sg)
                va, vb = band(["warm2", "beam", "warm1", "warm2"][r.integers(0, 4)], x1 - x0, r)
                ev = [(va, vb), (va, va + 20), (vb, va), (va, va + 20)] if sg < 0 else [(vb, va), (va, va + 20), (va, vb), (va, va + 20)]
                G.sweep("wood_planks", rings, r.random() * 2048 + ys * 512, ev, 25, .92 * (1 + r.uniform(-.13, .13)))
                e = [(0, 1800), (100, 1800), (100, 1826), (0, 1826)]
                G.cap("wood_planks", rings[-1], e)
                G.cap("wood_planks", rings[0], e, True)
    # shakes
    cs = math.sqrt(1 + SLOPE ** 2)
    top = EAVE + .08
    rows = 16
    ex = top / rows
    for sg in (-1, 1):
        for j in range(rows):
            xb = top - j * ex
            xt = max(xb - ex * 1.95, .0)
            r = rng_of("sh", j, sg)
            y = YF - .06 - r.uniform(0, .3)
            while y < YB + .06:
                w = r.uniform(.30, .56)
                a, b = max(y + .006, YF - .06), min(y + w - .006, YB + .06)
                y += w
                if b - a < .10:
                    continue
                if sg < 0 and in_chimney(-xb + ex * .3, a, 0) != in_chimney(-xb + ex * .3, b, 0):
                    if a < CH_Y - .8 < b:
                        b = CH_Y - .79
                    else:
                        a = CH_Y + .79
                    if b - a < .08:
                        continue
                elif sg < 0 and in_chimney(-xb + ex * .3, (a + b) / 2):
                    continue
                shake(a, b, xb + r.uniform(-.045, .045), xt, sg, r, j)
    # ridge caps
    m = 27
    ys = np.linspace(YF - .08, YB + .08, m + 1)
    for i in range(m):
        r = rng_of("rc", i)
        a, b = ys[i] - .10, ys[i + 1]
        for sg in (-1, 1):
            za, zb = under(1e-6 * sg, a) + .135, under(1e-6 * sg, b) + .135
            W = .34 + r.uniform(-.03, .03)
            up = .05 + r.uniform(0, .02)
            P = []
            for y, z, l in ((a, za, up), (b, zb, 0)):
                P += [(0, y, z + l + .035), (sg * W, y, z + l - SLOPE * W + .012), (sg * W, y, z + l - SLOPE * W - .025), (0, y, z + l)]
            c = shake_cell(r)
            q = [(0, 1, 5, 4), (1, 2, 6, 5), (3, 2, 1, 0)]
            uv = [[(c[0], c[3]), (c[2], c[3]), (c[2], c[1]), (c[0], c[1])], [(c[2] - 12, c[3]), (c[2], c[3]), (c[2], c[1]), (c[2] - 12, c[1])],
                  [(c[0], c[3]), (c[2], c[3]), (c[2], c[3] - 14), (c[0], c[3] - 14)]]
            if sg < 0:
                q = [k[::-1] for k in q]
                uv = [k[::-1] for k in uv]
            if G.LOD:
                q, uv = q[:1], uv[:1]
            t, u = G.quads(q, uv)
            add("wood_shingles", P, t, u, 25, 1.0 + r.uniform(-.12, .1))


def shake_cell(r):
    i, j = r.integers(0, 8), r.integers(0, 4)
    c = [i * 256 + 5, j * 512 + 5, i * 256 + 251, j * 512 + 507]
    if r.random() < .5:
        c[0], c[2] = c[2], c[0]
    return c


def shake(a, b, xb, xt, sg, r, row):
    c = shake_cell(r)
    f = (b - a) / .58
    c[2] = c[0] + (c[2] - c[0]) * min(1, f)
    th = r.uniform(.028, .046)
    lift, cup, tw = max(0, r.normal(.006, .012)), r.uniform(-.006, .012), r.uniform(-.010, .010)
    sk = r.uniform(-.018, .018)
    st = (0, 1) if G.LOD else (0, .52, 1)
    P = []
    for t in st:
        x = xt + (xb - xt) * t
        h = .052 + .012 + (.050 + th) * t + lift * max(0, t - .5) * 2
        for y, s in ((a, -1), (b, 1)):
            xx = x + (sk * s if t == 1 else 0)
            P.append((sg * xx, y, under(sg * max(xx, 1e-6), y) + h + (cup + tw * s) * t))
    k = len(st) * 2
    P += [(P[k - 2][0], a, P[k - 2][2] - th - .004), (P[k - 1][0], b, P[k - 1][2] - th - .004)]
    v = lambda t: c[1] + (c[3] - c[1]) * t
    q, uv = [], []
    for i in range(len(st) - 1):
        o = i * 2
        q.append((o, o + 2, o + 3, o + 1))
        uv.append([(c[0], v(st[i])), (c[0], v(st[i + 1])), (c[2], v(st[i + 1])), (c[2], v(st[i]))])
    q.append((k - 2, k, k + 1, k - 1))
    uv.append([(c[0], c[3] - 14), (c[0], c[3]), (c[2], c[3]), (c[2], c[3] - 14)])
    if sg < 0:
        q = [z[::-1] for z in q]
        uv = [z[::-1] for z in uv]
    t, u = G.quads(q, uv)
    if not G.LOD:                                                    # split edges
        T, W = [], []
        for e, y0 in ((0, c[0]), (1, c[2])):
            tri = (k - 4 + e, k + e, k - 2 + e)
            fl = (e == 0) == (sg > 0)
            T.append(tri if fl else tri[::-1])
            ww = [(y0, v(.52)), (y0 + 1, c[3]), (y0 + 10, c[3])]
            W.append(ww if fl else ww[::-1])
        t, u = np.r_[t, T], np.r_[u, W]
    g = r.uniform(-.17, .15)
    add("wood_shingles", P, t, u, 25, (1.02 + g) * (1 + A(1, .2, -1) * r.normal(0, .035)))


def framing():
    """rafters, purlins, trusses, barge boards"""
    ys = np.linspace(YF + .12, YB - .12, 6 if G.LOD else 14)
    for sg in (-1, 1):
        for y in ys:
            if sg < 0 and abs(y - CH_Y) < .85:
                xe = 5.4
            else:
                xe = EAVE - .06
            d = .10
            m = 1 if G.LOD else 2
            for i in range(m):
                xa, xb = .03 + (xe - .03) * i / m, .03 + (xe - .03) * (i + 1) / m
                p, q = (sg * xa, y, under(sg * xa, y) - d + .01), (sg * xb, y, under(sg * xb, y) - d + .01)
                board(p, q, np.cross(A(0, 1, 0), G.unit(A(*q) - A(*p))), .125, .20, "beam", ch=.0, ends=(i > 0, 1), seed=y)
        for y, o in ((YF - .02, -1), (YB + .02, 1)):                # barge boards
            m = 2 if G.LOD else 5
            for i in range(m):
                xa, xb = (EAVE + .05) * i / m, (EAVE + .05) * (i + 1) / m
                f = lambda x: (sg * x, y, float(under(sg * max(x, 1e-6), y)) - .10)
                board(f(xa), f(xb), (0, o, 0), .30, .055, "grey1", ch=.0 if G.LOD else .01, ends=(0, i == m - 1), seed=i, vary=.02)
        m = 1 if G.LOD else 3
        yy = np.linspace(YF, YB, m + 1)
        for x in (2.7,):                                             # purlins
            for i in range(m):
                log((sg * x, yy[i], under(sg * x, yy[i]) - .30), (sg * x, yy[i + 1], under(sg * x, yy[i + 1]) - .30), .10, n=7, caps=(i == 0, i == m - 1), wob=.03, bend=0)
    m = 1 if G.LOD else 4
    yy = np.linspace(YF, YB, m + 1)
    for i in range(m):
        log((0, yy[i], under(1e-6, yy[i]) - .20), (0, yy[i + 1], under(1e-6, yy[i + 1]) - .20), .135, n=8, caps=(i == 0, i == m - 1), wob=.03, bend=0)
    for y in (-1.65, 1.75, -6.55):
        porch = y < -4
        zt = 4.355
        xe = 5.22
        log((-xe, y, zt), (xe, y, zt), .170, .160, n=9, seg=1.6, wob=.05, bend=.02, caps=(0, 0))
        zr = float(under(1e-6, y)) - .30
        log((0, y, zt), (0, y, zr), .125, n=8, caps=(0, 0), wob=.04)
        for sg in (-1, 1):
            x1 = 5.0
            log((sg * .05, y, zr + .02), (sg * x1, y, under(sg * x1, y) - .27), .135, n=8, seg=2.4, caps=(0, 0), wob=.04)
            xm = 2.35
            log((sg * .08, y, zt + .35), (sg * xm, y, under(sg * xm, y) - .32), .10, n=7, seg=3, caps=(0, 0), wob=.04)


# ------------------------------------------------------------------------------------------------ floors and porch
def floor():
    r = rng_of("floor")
    x = -HX + .1
    i = 0
    tones = ["warm1", "warm0", "warm2", "warm1", "warm0"]
    while x < HX - .12:
        w = min(r.uniform(.34, .50), HX - .1 - x)
        cut = r.uniform(-2.2, 2.2)
        for a, b in ((-HY + .05, cut - .006), (cut + .006, HY - .05)):
            t = tones[r.integers(0, 5)]
            plank_top(x + .008, x + w - .008, a, b, FLOOR + r.uniform(-.006, .006), t, r, .80)
            for yy in (a + .09, b - .09):
                if abs(yy) < 3.6 and not G.LOD:
                    for xx in (x + w * .25, x + w * .75):
                        nail((xx, yy, FLOOR + .006), (0, 0, 1), .017)
        x += w
        i += 1
    flat("wood_planks", [(-HX, -HY, .36), (HX, -HY, .36), (HX, HY, .36), (-HX, HY, .36)], .16, uv=np.array([(0, 1300), (900, 1300), (900, 1500), (0, 1500)]))
    # porch
    x = -5.55
    while x < 5.5:
        w = min(r.uniform(.36, .52), 5.55 - x)
        plank_top(x + .009, x + w - .009, -7.0 + r.uniform(-.04, .04), -HY - .02, FLOOR - .02 + r.uniform(-.008, .008), "grey0" if r.random() < .6 else "grey1", r, .95, True)
        for yy in (-6.8, -4.5):
            if not G.LOD:
                nail((x + w * .5, yy, FLOOR - .012), (0, 0, 1), .018)
        x += w
    for y in (-6.86,) if G.LOD else (-6.86, -5.5):
        log((-5.6, y, .25), (5.6, y, .25), .115, n=7, seg=3, wob=.03)
    for s in () if G.LOD else (-1, 1):
        log((s * 5.4, -6.95, .24), (s * 5.4, -4.3, .24), .11, n=7, seg=3, wob=.03)
    for x in (-5.1, -2.8, -.6, 2.6, 5.1):
        stone((x, -7.0 + .02, .0), (1, 0, 0), (0, 0, 1), (0, -1, 0), .62, .50, .6, ("pier", x), bottom=False)
    # steps
    for k, (y, z) in enumerate(((-7.27, .27), (-7.72, .11))):
        board((-.65, y, z), (2.65, y, z), (0, 0, 1), .47, .13, "grey1" if k else "grey0", ch=.025, segs=3, seed=k, jit=.006)
        for x in (-.35, 2.35):
            stone((x, y - .15, z - .20), (1, 0, 0), (0, 0, 1), (0, -1, 0), .55, .30, .40, ("st", k, x), bottom=False)
    # threshold
    board((DOOR[0], -HY - .02, FLOOR + .012), (DOOR[1], -HY - .02, FLOOR + .012), (0, 0, 1), .56, .05, "grey1", ch=.014, segs=2)
    # posts, braces, rails
    P = [-5.1, -.62, 2.62, 5.1]
    for x in P:
        log((x, -6.55, .30), (x, -6.55, 4.30), .155, .140, n=9, seg=1.4, wob=.05, caps=(0, 0))
        for s in ((1,) if x == P[0] else (-1,) if x == P[-1] else ()):
            log((x + s * .05, -6.55, 3.55), (x + s * .85, -6.55, 4.30), .075, n=6, caps=(0, 0))
    for x in () if G.LOD else (P[0], P[-1]):
        log((x, -6.5, 3.55), (x, -5.7, 4.36), .075, n=6, caps=(0, 0))
    runs = [((P[0], -6.55), (P[1], -6.55)), ((P[2], -6.55), (P[3], -6.55)), ((P[0], -6.55), (P[0], -4.3)), ((P[3], -6.55), (P[3], -4.3))]
    for (xa, ya), (xb, yb) in runs:
        for z, q in ((1.36, .062), (.68, .048)):
            log((xa, ya, z), (xb, yb, z), q, n=7, seg=1.5, wob=.06, bend=.015, caps=(0, 0))
        L = math.hypot(xb - xa, yb - ya)
        m = round(L / .40)
        for i in range(1, m):
            t = i / m
            r2 = rng_of("bal", xa, xb, i)
            x, y = xa + (xb - xa) * t, ya + (yb - ya) * t
            log((x + r2.uniform(-.03, .03), y, .70), (x + r2.uniform(-.03, .03), y, 1.34), .028, n=5, seg=2, caps=(0, 0), wob=.08)


def plank_top(x0, x1, y0, y1, z, tex, r, tint, ends=False):
    """floor board: worn top with eased edges, sides down into the gap"""
    c = .010
    if G.LOD:
        pr, seg = [(x0 - .008, z), (x1 + .008, z)], 4.2
        pr = pr[::-1]
    else:
        pr, seg = [(x1, z - .05), (x1, z - c), (x1 - c * 1.4, z), (x0 + c * 1.4, z), (x0, z - c), (x0, z - .05)], 1.3
    k = max(1, round((y1 - y0) / seg))
    ys = np.linspace(y0, y1, k + 1)
    rings = [[(x, y, h + (.004 * math.sin(y * 2 + x * 9) if h > z - .04 else 0)) for x, h in pr] for y in ys]
    rings = [g[::-1] for g in rings]                                 # path runs along +y
    va, vb = band(tex, x1 - x0, r)
    if G.LOD:
        ev = [(va, vb)]
    else:
        ev = [(va, va + 20), (va, va + 8), (va + 8, vb - 8), (vb - 8, vb), (vb - 20, vb)]
    G.sweep("wood_planks", rings, r.random() * 2048 + ys * 512, ev, 30, tint * (1 + r.uniform(-.13, .13)), closed=False)
    if ends and not G.LOD:
        flat("wood_planks", [(x0, y0, z - .06), (x1, y0, z - .06), (x1, y0, z), (x0, y0, z)], tint, uv=np.array([(0, 1830), (200, 1830), (200, 1800), (0, 1800)]))


# ------------------------------------------------------------------------------------------------ door and windows
def door():
    x0, x1, zt = DOOR
    d = .56
    for x, s in ((x0, -1), (x1, 1)):
        box((min(x, x + s * .12), -HY - d / 2, FLOOR - .05), (max(x, x + s * .12), -HY + d / 2, zt + .10), 2, "beam", ch=.016, segs=2)
    box((x0 - .20, -HY - d / 2 - .02, zt), (x1 + .20, -HY + d / 2 + .02, zt + .14), 0, "beam", ch=.018, segs=2)
    # leaf: opened 168 degrees, lying along the outside wall
    W, H, T = 2.32, 3.40, .09
    with at((x1 + .10, -HY - .34, FLOOR + .05), rz=-9.):
        n = 6
        r = rng_of("leaf")
        e = np.linspace(0, W, n + 1) + np.r_[0, r.uniform(-.03, .03, n - 1), 0]
        for i in range(n):
            board(((e[i] + e[i + 1]) / 2, 0, 0), ((e[i] + e[i + 1]) / 2, 0, H - .02 * (i % 2)), (0, -1, 0), e[i + 1] - e[i] - .010, T, "paint", ch=.012, segs=3, seed=i, vary=.10)
        flat("wood_planks", [(.03, .0, .03), (W - .03, .0, .03), (W - .03, .0, H - .05), (.03, .0, H - .05)], .12, uv=np.array([(0, 1300), (300, 1300), (300, 1500), (0, 1500)]))
        for z in (.45, 1.75, 2.98):                                  # ledges, visible because the leaf is open
            board((.10, -T / 2 - .035, z), (W - .08, -T / 2 - .035, z), (0, -1, 0), .30, .07, "grey1", ch=.018, segs=2, seed=z)
            for x in np.linspace(.22, W - .2, 6):
                nail((x, -T / 2 - .072, z + .07), (0, -1, 0), .022)
                nail((x, -T / 2 - .072, z - .07), (0, -1, 0), .022)
        for a, b in ((.62, 1.58), (1.92, 2.81)):
            board((.24, -T / 2 - .030, a), (W - .24, -T / 2 - .030, b), (0, -1, 0), .22, .058, "grey1", ch=.014, segs=2, seed=a)
        for z in (.45, 2.98):                                        # forged strap hinges with leaf tips, both faces
            for y, s in ((-T / 2 - .078, 1), (T / 2 + .008, -1)):
                pts = [(-.10, .055), (1.25, .035), (1.42, .10), (1.62, 0), (1.42, -.10), (1.25, -.035), (-.10, -.055)]
                strap(pts, y, z)
                for x in (.2, .55, .9, 1.42):
                    nail((x, y - .009 * s, z), (0, -s, 0), .026)
            tube([(-.07, -.05, z - .09), (-.07, -.05, z + .09)], .032, "iron", n=8)
        for y, s in ((-T / 2, -1), (T / 2, 1)):                      # ring handle and plate
            prism([(-.07, -.17), (.07, -.17), (.09, 0), (.07, .17), (-.07, .17), (-.09, 0)], .008, "iron", (W - .22, y + s * .008, 1.62), (1, 0, 0), (0, 0, 1))
            a = np.linspace(0, 2 * math.pi, 15)
            tube(np.stack([W - .22 + .09 * np.sin(a), np.full(15, y + s * .035), 1.58 - .09 * np.cos(a)], 1), .013, "iron", n=6, closed=True)


def strap(pts, y, z):
    if G.LOD:
        pts = [pts[0], pts[1], pts[3], pts[5], pts[6]]
    k = len(pts)
    P = [(x, y - .007, z + h) for x, h in pts] + [(x, y + .007, z + h) for x, h in pts]
    top, bot = list(range(k)), list(range(k, 2 * k))
    T, W = [], []
    uv = np.array([(30 + p[0] * 280, 300 + (p[2] - z) * 280) for p in P])
    mid = k // 2
    for i in range(mid):                                             # strips between the mirrored outline halves
        a, b, c, d = i, i + 1, k - 2 - i, k - 1 - i
        for q in ((a, d, c), (a, c, b)):
            if len(set(q)) == 3:
                T.append(q)
                T.append(tuple(k + v for v in q[::-1]))
    for i in range(k):
        j = (i + 1) % k
        T += [(i, j, k + j), (i, k + j, k + i)]
    T = np.array(T)
    e = np.array(P)
    add("metal_iron", e, T, uv[T], 30, .95)


def window(c, R, N, w, h, depth, glass=True, sill=.62, shutters=1.0, open_=168, seed=0, cross=True, tone="paint"):
    """c = centre of the opening on the wall centre line, R right (seen from outside), N outward"""
    R, N, Z = A(*R), A(*N), A(0, 0, 1)
    c = A(*c)
    f = .12
    B = lambda a, b, up, wd, t, tex="beam", **k: board(c + R * a[0] + Z * a[1] + N * a[2], c + R * b[0] + Z * b[1] + N * b[2], up, wd, t, tex, **k)
    for s in (-1, 1):
        B((s * (w / 2 + f / 2), -h / 2 - .02, 0), (s * (w / 2 + f / 2), h / 2 + .02, 0), R, depth, f, ch=.014, segs=2)
    B((-w / 2 - .16, h / 2 + f / 2, 0), (w / 2 + .16, h / 2 + f / 2, 0), Z, depth + .03, f, ch=.014, segs=2)
    B((-w / 2 - .18, -h / 2 - f / 2, .02), (w / 2 + .18, -h / 2 - f / 2, .02), Z, depth + .16, f, "grey1", ch=.02, segs=2)
    if glass:
        g = .045
        for s in (-1, 1):
            B((s * (w / 2 - g / 2), -h / 2, 0), (s * (w / 2 - g / 2), h / 2, 0), N, g, .07, "warm2", ch=.006)
            B((-w / 2 + g, s * (h / 2 - g / 2), 0), (w / 2 - g, s * (h / 2 - g / 2), 0), N, g, .07, "warm2", ch=.006)
        B((0, -h / 2 + g, 0), (0, h / 2 - g, 0), N, .035, .055, "warm2", ch=.006)
        B((-w / 2 + g, .04, 0), (w / 2 - g, .04, 0), N, .035, .055, "warm2", ch=.006)
        P = [c + R * x * (w / 2 - g) + Z * z * (h / 2 - g) + N * d for d in (.006, -.006) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        rh = np.cross(R, Z) @ N > 0
        q = np.array([(0, 1, 2, 3), (7, 6, 5, 4)])
        if not rh:
            q = q[:, ::-1]
        t, u = G.quads(q, np.zeros((2, 4, 2)) + [(0, 0), (9, 0), (9, 9), (0, 9)])
        add("glass_pane", P, t, u, 10, 1)
    ang = math.degrees(math.atan2(R[1], R[0]))
    W = w / 2 * shutters
    for s in (-1, 1):
        o = c + R * s * (w / 2 + .10) + N * (depth / 2 + .05)
        with at(o, rz=ang + s * -(180 - open_)):
            n = 1 if G.LOD else 3 if W < 1 else 4
            H = h + .06
            for i in range(n):
                x = s * (i + .5) * W / n
                board((x, 0, -H / 2), (x, 0, H / 2), (0, -1, 0), W / n - .008, .055, tone, ch=.010, segs=2, seed=(seed, i, s), vary=.09)
            for z in () if G.LOD else (-H * .32, H * .32):
                board((s * .03, -.045, z), (s * (W - .03), -.045, z), (0, -1, 0), .16, .04, "grey1", ch=.010, seed=(seed, z))
                board((s * .03, .045, z), (s * (W - .03), .045, z), (0, 1, 0), .16, .035, "grey1", ch=.010, seed=(seed, z, 1))
                for i in range(n):
                    nail((s * (i + .5) * W / n, -.067, z), (0, -1, 0), .017)
                tube([(-s * .02, -.03, z - .06), (-s * .02, -.03, z + .06)], .022, "iron", n=6)
                prism([(-.05, -.022), (W * .62, -.018), (W * .72, 0), (W * .62, .018), (-.05, .022)] if s > 0 else [(.05, -.022), (-W * .62, -.018), (-W * .72, 0), (-W * .62, .018), (.05, .022)],
                      .006, "iron", (0, -.071, z), (1, 0, 0), (0, 0, 1))


def windows():
    window(((FWIN[0] + FWIN[1]) / 2, -HY, (FWIN[2] + FWIN[3]) / 2), (1, 0, 0), (0, -1, 0), FWIN[1] - FWIN[0], FWIN[3] - FWIN[2], .56, seed=1)
    window(((BWIN[0] + BWIN[1]) / 2, HY, (BWIN[2] + BWIN[3]) / 2), (-1, 0, 0), (0, 1, 0), BWIN[1] - BWIN[0], BWIN[3] - BWIN[2], .56, seed=2)
    window((HX, (WIN[0] + WIN[1]) / 2, (WIN[2] + WIN[3]) / 2), (0, 1, 0), (1, 0, 0), WIN[1] - WIN[0], WIN[3] - WIN[2], .58, glass=False, seed=3, open_=172, shutters=.92)


# ------------------------------------------------------------------------------------------------ chimney and hearth
def ch_half(z):
    return .78 + (CH_W - .78) * (1 - G.TX.ss(2.7, 3.75, z))


def ch_out(z):
    return 6.62 + .22 * (1 - G.TX.ss(2.7, 3.75, z))


def chimney():
    zs = [-.35, 1.2, 2.7, 3.0, 3.25, 3.5, 3.75, 6.5, 8.55]
    xi = -5.47
    core = []
    for z in zs:
        h, o = ch_half(z) - .09, ch_out(z) - .09
        core.append([(-o, CH_Y - h, z), (xi - .09 if z > 4.2 else xi, CH_Y - h, z), (xi - .09 if z > 4.2 else xi, CH_Y + h, z), (-o, CH_Y + h, z)])
    slab("rock_fieldstone", core, (1.02, .97, .88))
    flat("rock_fieldstone", core[-1], .12)
    r = rng_of("chim")
    z, k = -.34, 0
    while z < 8.45:
        h = r.uniform(.34, .50)
        if 8.55 - z - h < .25:
            h = 8.55 - z
        zc = z + h / 2
        hw, xo = float(ch_half(zc)), float(ch_out(zc))
        faces = [((-1, 0, 0), -xo, CH_Y - hw, CH_Y + hw), ((0, -1, 0), CH_Y - hw, -xo, xi + .04), ((0, 1, 0), CH_Y + hw, -xo, xi + .04)]
        if z > 4.2:
            faces.append(((1, 0, 0), xi, CH_Y - hw, CH_Y + hw))
        for fi, (n, off, a, b) in enumerate(faces):
            own = (k % 2 == 0) == (fi in (0, 3))
            ins = 0 if own else .22
            a2, b2 = a + ins, b - (ins if fi in (0, 3) or z > 4.2 else 0)
            L = b2 - a2
            m = max(1, round(L / r.uniform(.52, .72)))
            e = np.linspace(a2, b2, m + 1)
            e[1:-1] += r.uniform(-.10, .10, m - 1)
            for i in range(m):
                w, q = e[i + 1] - e[i], (e[i] + e[i + 1]) / 2
                pr = r.uniform(-.01, .05)
                c = (off + n[0] * pr, q, zc) if fi in (0, 3) else (q, off + n[1] * pr, zc)
                stone(c, None, (0, 0, 1), n, w * 1.03, h * 1.04, .32, ("ch", k, fi, i))
        z += h
        k += 1
    # cap: overhanging slabs, dark flue
    xc = -(6.62 + 5.47) / 2
    for s in (-1, 1):
        stone((xc, CH_Y + s * .98, 8.62), None, (0, 0, 1), (0, s, 0), 1.50, .17, .62, ("cap", s), jit=.04, back=True)
        stone((xc + s * .74, CH_Y, 8.62), None, (0, 0, 1), (s, 0, 0), 1.55, .16, .42, ("cap2", s), jit=.03, back=True)
    for s in (-1, 1):
        for t in (-1, 1):
            stone((xc + t * .42, CH_Y + s * .62, 8.80), None, (0, 0, 1), (0, s, 0), .34, .26, .34, ("leg", s, t), back=True)
    stone((xc, CH_Y - .78, 8.99), None, (0, 0, 1), (0, -1, 0), 1.35, .13, 1.56, "lid", jit=.04, back=True)
    # lead flashing where the stack meets the shakes
    if not G.LOD:
        for s in (-1, 1):
            y = CH_Y + s * .80
            f = lambda x: float(under(-x, y)) + .13
            pts = [(-5.38, f(5.38)), (-6.40, f(6.40)), (-6.40, f(6.40) + .14), (-5.38, f(5.38) + .16)]
            prism([(p[0], p[1]) for p in pts], .012, "tin", (0, y + s * .02, 0), (1, 0, 0), (0, 0, 1), tint=.7)


def hearth():
    M = "rock_hearth"
    xw, xf = -5.02, -4.08                                            # wall, face
    y0, y1 = CH_Y - 1.5, CH_Y + 1.5
    o0, o1, ot = CH_Y - .85, CH_Y + .85, 1.92                        # fire opening
    g = .07
    for a, b in ((y0, o0), (o1, y1)):
        slab(M, [[(xw, a + g, z), (xf - g, a + g, z), (xf - g, b - g, z), (xw, b - g, z)] for z in (FLOOR, 2.34)], (1.02, .95, .85))
    slab(M, [[(xw, o0 - .1, z), (xf - g, o0 - .1, z), (xf - g, o1 + .1, z), (xw, o1 + .1, z)] for z in (ot + .05, 2.34)], .5)
    flat(M, [(xw, o0 - .1, ot + .05), (xw, o1 + .1, ot + .05), (xf - g, o1 + .1, ot + .05), (xf - g, o0 - .1, ot + .05)], .22)
    r = rng_of("hearth")
    for a, b, inner in ((y0, o0, 1), (o1, y1, -1)):
        z, k = FLOOR, 0
        while z < 2.30:
            h = min(r.uniform(.30, .44), 2.34 - z)
            if 2.34 - z - h < .16:
                h = 2.34 - z
            m = 1 if k % 2 else 2
            e = np.linspace(a, b, m + 1)
            if m == 2:
                e[1] += r.uniform(-.10, .10)
            for i in range(m):
                stone((xf + r.uniform(-.02, .04), (e[i] + e[i + 1]) / 2, z + h / 2), None, (0, 0, 1), (1, 0, 0), (e[i + 1] - e[i]) * 1.03, h * 1.04, .34, ("hs", a, k, i), M)
            for yy, s in ((a if inner > 0 else b, -inner), (b if inner > 0 else a, inner)):   # outer side, jamb of the fire
                fire = s == inner
                mm = 1 if fire and k % 2 else 2
                x = np.linspace(xw, xf - .27, mm + 1)
                for i in range(mm):
                    stone(((x[i] + x[i + 1]) / 2, yy + s * r.uniform(-.02, .02), z + h / 2), None, (0, 0, 1), (0, s, 0), (x[i + 1] - x[i]) * 1.02, h * 1.03, .24, ("hj", a, k, i, s), M, tint=(.58, .53, .49) if fire else 1.)
            z += h
            k += 1
    stone((xf + .05, CH_Y, 2.13), None, (0, 0, 1), (1, 0, 0), 2.05, .44, .40, "lintel", M, tint=(.88, .85, .82), round_=8, jit=.05)
    for k in range(4):                                               # sooty back
        for i in range(3):
            w = 1.72 / 3
            stone((xw + .14, o0 + (i + .5) * w + (.08 if k % 2 else -.05), FLOOR + .2 + k * .39), None, (0, 0, 1), (1, 0, 0), w * 1.06, .41, .2, ("bk", k, i), M, tint=(.42, .38, .36))
    # hearth floor
    for i in range(4):
        for j in range(2):
            stone((xf - .12 + j * .62 + r.uniform(-.02, .02), y0 + (i + .5) * .75, FLOOR + .07), (0, 1, 0), (1, 0, 0), (0, 0, 1), .77, .64, .12, ("fl", i, j), M, jit=.05, round_=8)
    for j in range(2):
        stone((xw + .30, o0 + .42 + j * .86, FLOOR + .06), (0, 1, 0), (1, 0, 0), (0, 0, 1), .9, .72, .12, ("fi", j), M, tint=.5, jit=.05, round_=8)
    # mantel
    board((xf - .10, y0 - .16, 2.45), (xf - .10, y1 + .16, 2.45), (0, 0, 1), .74, .20, "beam", ch=.03, segs=4, jit=.008, tint=1.3)
    for y in (y0 + .22, y1 - .22):
        prism([(0, 0), (.30, 0), (.30, -.10), (.10, -.36), (0, -.36)], .08, "beam", (xf + .0, y, 2.35), (1, 0, 0), (0, 0, 1))
    # breast
    b0, b1, bf = CH_Y - 1.05, CH_Y + 1.05, -4.30
    core = []
    for z in (2.5, 4.4):
        core.append([(xw, b0 + g, z), (bf - g, b0 + g, z), (bf - g, b1 - g, z), (xw, b1 - g, z)])
    tp = [[p[0], p[1], float(under(p[0], p[1])) + .02] for p in core[0]]
    slab(M, core + [tp], (1.02, .95, .85))
    z, k = 2.55, 0
    while z < 4.95:
        h = r.uniform(.32, .46)
        m = 3 if k % 2 else 4
        e = np.linspace(b0, b1, m + 1)
        e[1:-1] += r.uniform(-.08, .08, m - 1)
        for i in range(m):
            stone((bf + r.uniform(-.02, .035), (e[i] + e[i + 1]) / 2, z + h / 2), None, (0, 0, 1), (1, 0, 0), (e[i + 1] - e[i]) * 1.03, h * 1.04, .26, ("br", k, i), M)
        for s, y in ((-1, b0), (1, b1)):
            if z + h < 4.72:
                stone(((xw + bf) / 2 - .1, y, z + h / 2), None, (0, 0, 1), (0, s, 0), .62, h * 1.04, .24, ("bs", k, s), M)
        z += h
        k += 1


def build():
    G.NODE.append("shell")
    for f in (foundation, walls, roof, framing, floor, door, windows, chimney, hearth):
        n = G.tris("shell")
        f()
        print("   shell %-10s %6d" % (f.__name__, G.tris("shell") - n))
    G.NODE.pop()
