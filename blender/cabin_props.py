"""Everything the warden left lying around: furniture, tools, fabrics, and the glowing parts."""
import math
import numpy as np
import cabin_geo as G
from cabin_geo import A, add, at, board, box, log, stone, nail, prism, tube, lathe, sheet, sweep, cap, rng_of, unit
from cabin_shell import FLOOR, under, HX, HY, CH_Y, FWIN, DOOR
import cabin_tex as TX

FL = FLOOR + .006
TABLE = (-1.35, 2.86, 1.22)            # centre x, y, top height above the floor
POT = (-.42, 2.78)
sin, cos, pi = math.sin, math.cos, math.pi


class glow:
    def __enter__(s):
        G.NODE.append("glow")

    def __exit__(s, *a):
        G.NODE.pop()


def smooth(a, b, x):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def leg(x, y, z0, z1, w=.13, tex="warm2"):
    board((x, y, z0), (x, y, z1), (0, -1, 0), w, w, tex, ch=.014)


# ------------------------------------------------------------------------------------------------ furniture
def bed():
    x0, x1, y0, y1 = 1.55, 4.92, 1.78, 3.66
    with at((0, 0, FL)):
        for x, h in ((x0 + .09, 1.12), (x1 - .09, 1.75)):            # foot, head
            for y in (y0 + .09, y1 - .09):
                log((x, y, 0), (x, y, h), .088, .078, n=9, seg=1, caps=(0, 1), wob=.04)
            for z, r in ((h - .16, .062), (.44, .06)):
                log((x, y0 + .09, z), (x, y1 - .09, z), r, n=8, seg=1, caps=(0, 0), wob=.05)
            m = 5
            for i in range(m):
                y = y0 + .09 + (y1 - y0 - .18) * (i + 1) / (m + 1)
                log((x, y, .46), (x, y, h - .16), .036, n=6, seg=2, caps=(0, 0), wob=.06)
        for y in (y0 + .09, y1 - .09):
            board((x0 + .1, y, .42), (x1 - .1, y, .42), (0, -1, 0), .24, .07, "warm2", ch=.012, segs=2)
        for i in range(0 if G.LOD else 6):
            x = x0 + .45 + i * .5
            board((x, y0 + .1, .47), (x, y1 - .1, .47), (0, 0, 1), .26, .04, "warm0", ch=0)
        # straw mattress in linen
        cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - .17, (y1 - y0) / 2 - .05
        pil(cx, cy, .62, a, b, .15, "linen", 14, 10, 16., .9)
        pil(x1 - .58, cy, .87, .36, .66, .155, "linen", 12, 14, 2.6, 1.05, dent=.07, rz=4)
        r = rng_of("quilt")
        ph = r.uniform(0, 6.3, 6)

        def quilt(u, v):                                             # v 0 at the pillow, falls over both long sides and the foot
            xx = x1 - 1.02 - v * 2.30
            s = (u - .5) * 2.9
            half = b + .035
            q = abs(s)
            top = .80 + .012 * sin(v * 9 + ph[0]) + .014 * sin(s * 5 + v * 4 + ph[1]) + .012 * sin(v * 17 + s * 7)
            top += .05 * math.exp(-(v / .05) ** 2) + .035 * math.exp(-((v - .12) / .05) ** 2)
            if q < half - .06:
                y, z = s, top
            else:
                t = q - (half - .06)
                k = min(1, t / .16)
                y = math.copysign(half - .06 + .10 * sin(k * pi / 2) + .022 * sin(v * 26 + ph[2]) * min(1, t * 3) + .02 * t, s)
                z = top - .10 * (1 - cos(k * pi / 2)) - max(0, t - .16)
            z += .02 * sin(v * 21 + ph[3]) * (q > half)
            return (xx, cy + y, z)
        sheet(quilt, 36, 26, "quilt", th=.035, tint=1.0, rot=False)
        # folded wool blanket on the foot rail
        def fold(u, v):
            a = (v - .5) * 1.15
            z = .985 - max(0, abs(a) - .10) * .92 - (.02 if abs(a) > .1 else 0)
            x = x0 + .09 + math.copysign(min(abs(a), .10) + .012 * sin(u * 11 + v * 6), a)
            return (x, y0 + .28 + u * .86 + .012 * sin(v * 8), z + .045)
        sheet(fold, 10, 12, "wool", th=.03, tint=(1.25, .95, .85))


def pil(cx, cy, z, a, b, h, tex, nu, nv, p, tint, dent=0., rz=0):
    """stuffed cushion: rounded box"""
    if G.LOD:
        nu, nv = nu // 2, nv // 2
    ca, sa = cos(math.radians(rz)), sin(math.radians(rz))
    for s in (1, -1):
        def f(u, v):
            x, y = u * 2 - 1, 1 - v * 2
            x = math.copysign(1 - (1 - abs(x)) ** 1.5, x)
            y = math.copysign(1 - (1 - abs(y)) ** 1.5, y)
            e = max(0, 1 - abs(x) ** p) ** .5 * max(0, 1 - abs(y) ** p) ** .5
            zz = s * h * e * (1 + .06 * sin(x * 5 + y * 3) + .05 * sin(y * 7 - x * 2)) - (dent * math.exp(-(x * x + y * y) * 3) if s > 0 else 0)
            X, Y = x * a, y * b
            return (cx + X * ca - Y * sa, cy + X * sa + Y * ca, z + zz)
        g = f if s > 0 else (lambda u, v: f(1 - u, v))
        sheet(g, nu, nv, tex, th=0, tint=tint)


def table():
    cx, cy, h = TABLE
    w, d = 2.7, 1.38
    with at((cx, cy, FL)):
        r = rng_of("table")
        e = np.linspace(-d / 2, d / 2, 5)
        for i in range(4):
            board((-w / 2 + r.uniform(-.02, .02), (e[i] + e[i + 1]) / 2, h - .045), (w / 2 + r.uniform(-.02, .02), (e[i] + e[i + 1]) / 2, h - .045), (0, 0, 1), d / 4 - .005, .09, ["warm0", "warm1", "warm0", "warm1"][i], ch=.012, segs=5, seed=i)
            for x in (-w / 2 + .3, w / 2 - .3):
                nail((x, (e[i] + e[i + 1]) / 2, h), (0, 0, 1), .014)
        for sx in (-1, 1):
            for sy in (-1, 1):
                leg(sx * (w / 2 - .2), sy * (d / 2 - .16), 0, h - .09)
            box((sx * (w / 2 - .2) - .03, -d / 2 + .2, h - .27), (sx * (w / 2 - .2) + .03, d / 2 - .2, h - .09), 1, "warm2", ch=.008)
            box((sx * (w / 2 - .2) - .035, -d / 2 + .2, .22), (sx * (w / 2 - .2) + .035, d / 2 - .2, .32), 1, "warm2", ch=.008)
        for sy in (-1, 1):
            box((-w / 2 + .2, sy * (d / 2 - .16) - .03, h - .27), (w / 2 - .2, sy * (d / 2 - .16) + .03, h - .09), 0, "warm2", ch=.008)
        box((-w / 2 + .2, -.04, .24), (w / 2 - .2, .04, .31), 0, "warm2", ch=.008)
        # drawer
        box((-.42, -d / 2 + .115, h - .265), (.42, -d / 2 + .145, h - .095), 0, "warm1", ch=.008)
        with at((0, -d / 2 + .07, h - .18), rx=-90):
            lathe([(.014, .045), (.016, .02), (.034, .012), (.034, -.006), (.001, -.016)][::-1], "brass", 10)
        # map with curled corners
        with at((-.62, -.10, h + .003), rz=7):
            def mp(u, v):
                x, y = (u - .5) * 1.02, (.5 - v) * .76
                c = .10 * max(0, u - .84) ** 2 / .0256 * max(0, v * 1.3 - .5) + .07 * max(0, .13 - u) ** 2 / .0169 * max(0, 1 - v * 1.6)
                return (x - c * .4 * (1 if u > .5 else -1), y, .004 + c + .003 * sin(u * 14) * sin(v * 9))
            sheet(mp, 12, 9, "map", th=.004, back="pages", ao=.5)
        for x, y, s in ((-1.06, .22, .055), (-.16, -.36, .06)):       # pebbles hold it down
            stone((x, y, h + .055), None, (0, 1, 0), (0, 0, 1), s * 2.3, s * 1.8, .06, ("pb", x), "rock_hearth", back=True, round_=2.6, jit=.03)
        # open notebook and pencil
        with at((.28, -.28, h + .002), rz=-9):
            sheet(lambda u, v: ((u - .5) * .76, (.5 - v) * .56, .012), 2, 1, "leather", th=.012)
            for s in (0, 1):
                def page(u, v, s=s):
                    q = u if s else 1 - u
                    z = .016 + .042 * (sin(min(1, q * 2.6) * pi / 2) * (1 - q) ** .8 + .10 * q)
                    return ((q if s else -q) * .355, (.5 - v) * .52, z)
                sheet(page, 9, 2, "notebook", th=.0, rect=(.5 * s, 0, .5 + .5 * s, 1))
                pts = [page(u, 1, s) for u in np.linspace(0, 1, 7)]
                for v, fl in ((1, 0), (0, 1)):                       # page block edges
                    P = [page(u, v, s) for u in np.linspace(0, 1, 7)]
                    P = np.array(P + [(p[0], p[1], .013) for p in P])
                    q = np.array([(i + 7, i + 8, i + 1, i) for i in range(6)])
                    if fl:
                        q = q[:, ::-1]
                    c = TX.PROPS["pages"]
                    uv = np.array([[(c[0] + 10 + i * 40, c[3] - 8), (c[0] + 50 + i * 40, c[3] - 8), (c[0] + 50 + i * 40, c[3] - 40), (c[0] + 10 + i * 40, c[3] - 40)] for i in range(6)], float)
                    if fl:
                        uv = uv[:, ::-1]
                    t, w_ = G.quads(q, uv)
                    add("fabric_props", P, t, w_, 30, .95)
            tube([(.10, -.33, .022), (.44, -.20, .022)], [.013, .013], "straw", n=6)
            tube([(.10, -.33, .022), (.075, -.34, .021)], [.013, .003], "felt", n=6, caps=False)
        # mug, steam-stained
        with at((.60, .40, h)):
            lathe([(.002, .004), (.085, 0), (.098, .012), (.104, .10), (.100, .20), (.102, .216), (.094, .218), (.090, .20), (.090, .15), (.002, .148)], "blue", 16, tint=1.1)
            a = np.linspace(-1.35, 1.35, 9)
            tube([(.095 + .075 * cos(t), 0, .108 + .072 * sin(t)) for t in a], .015, "blue", n=6, tint=1.1)
        lamp(-1.12 + .02, .46, h)
        # inkwell and quill
        with at((.02, .46, h)):
            lathe([(.002, 0), (.055, .0), (.062, .02), (.056, .06), (.026, .078), (.028, .096), (.018, .096), (.018, .06)], "blue", 12, tint=.7)
            tube([(0, 0, .07), (.03, .02, .24), (.10, .05, .42)], [.006, .005, .002], "wax", n=4)
            def quill(u, v):
                t = .30 + v * .7
                p = A(.0 + .10 * t ** 1.5, .05 * t, .07 + .36 * t)
                wd = .034 * sin(pi * min(1, v * .85 + .12)) ** .7
                return tuple(p + A((u - .5) * 2 * wd * .6, -(u - .5) * 2 * wd, abs(u - .5) * .02))
            sheet(quill, 2, 6, "cream", th=.002)
    # flower pot for the objective, clear above
    with at((POT[0], POT[1], FL + h)):
        lathe([(.001, .004), (.15, 0), (.165, .015), (.215, .30), (.245, .305), (.25, .33), (.247, .385), (.232, .392), (.216, .385), (.205, .32)], "terracotta", 22, cells=2)
        lathe([(.208, .325), (.14, .345), (.06, .352), (.001, .356)], "soil", 14, cells=2, wob=lambda t, z: .04 * np.sin(5 * t + z * 90))
        lathe([(.001, .008), (.20, .004), (.235, .03), (.225, .036), (.19, .016)], "terracotta", 18, tint=.9)


def lamp(x, y, z):
    """brass oil lamp with a glass chimney"""
    with at((x, y, z)):
        lathe([(.002, .0), (.125, 0), (.13, .014), (.07, .035), (.045, .06), (.05, .085), (.115, .12), (.13, .17), (.115, .22), (.055, .25), (.05, .275), (.075, .285), (.078, .31), (.03, .318), (.002, .318)], "brass", 18)
        lathe([(.062, .312), (.088, .38), (.092, .43), (.068, .52), (.050, .60), (.047, .68), (.043, .68), (.046, .60), (.064, .52), (.087, .43), (.083, .38), (.058, .312)], "glass", 14)
        with at((.085, 0, .27), ry=90):
            lathe([(.002, .05), (.024, .045), (.024, .035), (.006, .03), (.006, -.02)][::-1], "brass", 8)
        with glow():
            lathe([(.002, .318), (.016, .335), (.021, .37), (.014, .42), (.005, .465), (.001, .48)], "flame", 8)


def chair():
    with at((-1.75, 1.84, FL), rz=192):
        w, d, h = .82, .78, .74
        for i in range(3):
            board(((i - 1) * w / 3, -d / 2, h), ((i - 1) * w / 3, d / 2, h), (0, 0, 1), w / 3 - .006, .06, "warm0", ch=.012, segs=2, seed=i)
        for sx in (-1, 1):
            log((sx * .33, -.31, 0), (sx * .32, -.30, h - .03), .045, .05, n=8, caps=(0, 0), wob=.03)
            log((sx * .33, .33, 0), (sx * .34, .33, h), .045, .05, n=8, caps=(0, 0), wob=.03)
            log((sx * .34, .33, h), (sx * .36, .47, 1.72), .048, .036, n=8, caps=(0, 1), wob=.03)
            log((sx * .325, -.30, .30), (sx * .335, .33, .34), .026, n=6, caps=(0, 0))
        log((-.32, -.30, .42), (.32, -.30, .42), .026, n=6, caps=(0, 0))
        log((-.33, .33, .26), (.33, .33, .26), .026, n=6, caps=(0, 0))
        for z, y in ((1.02, .375), (1.28, .41), (1.54, .445)):
            board((-.35, y, z), (.35, y, z), (0, -1, .15), .15, .035, "warm1", ch=.010, segs=3, bend=-.035, seed=z)


def stool(x, y, rz):
    with at((x, y, FL), rz=rz):
        lathe([(.001, .545), (.27, .55), (.292, .565), (.297, .60), (.28, .622), (.12, .612), (.001, .608)], "leather", 18, tint=1.2)
        for k in range(3):
            a = k * 2 * pi / 3
            log((.31 * cos(a), .31 * sin(a), 0), (.17 * cos(a), .17 * sin(a), .56), .036, .042, n=7, caps=(0, 0), wob=.03)


def book(x, y, z, w, d, h, i, lean=0., flat_=False, rz=0.):
    """standing book: spine to -y"""
    c = TX.PROPS["books"]
    x0 = c[0] + (i % 8) * 128
    with at((x, y, z), ry=lean, rz=rz):
        if flat_:
            G.XF[-1] = G.XF[-1] @ np.array([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, w / 2], [0, 0, 0, 1.0]])
            G.XF[-1] = G.XF[-1] @ np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, -h / 2], [0, 0, 0, 1.0]])
        t = .012
        a = w / 2
        # cover: U-shaped sweep, rounded spine
        pr = [(a, d), (a, .03), (a * .75, .006), (0, -.004), (-a * .75, .006), (-a, .03), (-a, d), (-a + t, d), (-a + t, .03), (a - t, .03), (a - t, d)]
        pr = pr[::-1]
        n = len(pr)
        rings = [[(p[0], p[1], zz) for p in pr] for zz in (0, h)]
        ev = []
        for k in range(n):
            q = [pr[k], pr[(k + 1) % n]]
            v = [x0 + 64 + (p[0] / a) * 56 if p[1] < .032 else x0 + 64 + np.sign(p[0]) * (56 - min(50, p[1] * 90)) for p in q]
            ev.append(tuple(v))
        sweep("fabric_props", rings, [c[3] - 6, c[1] + 6], ev, 40, 1.05)
        o = G.OPS[G.NODE[-1]][-1]
        uv = o["UV"].copy()
        o["UV"] = np.stack([1 - uv[..., 1], 1 - uv[..., 0]], -1)
        uvf = np.array([(x0 + 64 + p[0] / a * 50, c[1] + 200 + p[1] * 200) for p in pr])
        for idx in ((2, 3, 4, 5), (9, 10, 0, 1), (5, 6, 7, 8, 9)):   # board edges and head / tail caps
            for zz, f in ((h, False), (0, True)):
                cap("fabric_props", [(pr[k][0], pr[k][1], zz) for k in idx], uvf[list(idx)], f, 20)
        m = TX.PROPS["pages"]
        g = .014
        lo, hi = (-a + t, .03, g), (a - t, d - .014, h - g)
        V = [(lo[0], hi[1], lo[2]), (hi[0], hi[1], lo[2]), (hi[0], hi[1], hi[2]), (lo[0], hi[1], hi[2]), (lo[0], lo[1], hi[2]), (hi[0], lo[1], hi[2]), (lo[0], lo[1], lo[2]), (hi[0], lo[1], lo[2])]
        q = np.array([(1, 0, 3, 2), (4, 5, 2, 3), (7, 6, 0, 1)])
        uv = np.array([[(m[0] + 8, m[1] + 8), (m[0] + 8, m[1] + 8 + w * 400), (m[0] + 8 + h * 400, m[1] + 8 + w * 400), (m[0] + 8 + h * 400, m[1] + 8)]] * 3, float)
        t_, u_ = G.quads(q, uv)
        add("fabric_props", V, t_, u_, 20, 1)


def jar(x, y, z, r, h, fill, tint=1.0, lid="straw"):
    with at((x, y, z)):
        if not G.LOD:
            lathe([(.002, .004), (r * .92, 0), (r, .02), (r, h * .74), (r * .72, h * .88), (r * .72, h)], "glass", 12)
        lathe([(.002, .010), (r * .88, .008), (r * .92, .025), (r * .92, h * .55), (r * .5, h * .60), (.002, h * .58)], fill, 10, tint=tint, cells=2)
        if lid == "cloth":
            lathe([(r * .86, h * .84), (r * .80, h * .93), (r * .76, h * 1.02), (.002, h * 1.05)], "linen", 12, wob=lambda t, zz: .06 * np.sin(6 * t) * (zz < h * .9))
        else:
            lathe([(r * .60, h * .95), (r * .66, h * .98), (r * .66, h * 1.10), (.002, h * 1.12)], "straw", 10, tint=.85)


def crock(x, y, z, r, h, tex="cream", tint=1.0):
    with at((x, y, z)):
        lathe([(.002, .003), (r * .8, 0), (r * .9, .015), (r, h * .4), (r * .92, h * .78), (r * .66, h * .92), (r * .72, h), (r * .60, h), (r * .55, h * .9)], tex, 14, tint=tint, cells=2)
        lathe([(r * .62, h * .97), (r * .60, h * 1.03), (r * .16, h * 1.08), (r * .16, h * 1.16), (.002, h * 1.18)], tex, 12, tint=np.asarray(tint) * .92)


def bundle(p, L, r, tex, seed, n=15, tint=1.0):
    """herbs drying head down: a tied sheaf of stems with small leaves"""
    q = rng_of("herb", seed)
    p = A(*p)
    if G.LOD:
        n = 4
    tube([p + A(0, 0, .16), p + A(.01, 0, .02)], .006, "rope", n=4, caps=False)
    lathe([(.022, -.05), (.030, -.03), (.030, .015), (.018, .03)], "rope", 8, o=p)
    for i in range(n):
        a = q.uniform(0, 2 * pi)
        s = q.uniform(.25, 1) ** .6 * r
        e = p + A(cos(a) * s, sin(a) * s, -L * q.uniform(.75, 1.0) * (1 - .15 * s / r))
        m = p + A(cos(a) * s * .28, sin(a) * s * .28, -L * .42)
        tube([p + A(cos(a) * .012, sin(a) * .012, .05), m, e], [.006, .005, .003], "herb", n=3, caps=False, tint=np.asarray(tint) * .8)
        for k in range(4 if G.LOD else 11):
            t = q.uniform(.30, 1.0)
            c = m + (e - m) * ((t - .42) / .58) if t > .42 else p + (m - p) * (t / .42)
            b = q.uniform(0, 2 * pi)
            l = q.uniform(.05, .10) * (1.6 if G.LOD else 1) * (1.15 - .4 * t)
            d = unit(A(cos(b), sin(b), -q.uniform(.3, 1.3)))
            wv = unit(np.cross(d, A(sin(b * 3), cos(b * 5), .4))) * l * .26
            x0, y0, x1, y1 = G.cell(tex)
            u0, v0 = q.uniform(x0, x1 - 60), q.uniform(y0, y1 - 70)
            nrm = unit(np.cross(d, wv)) * l * .10
            V = [c, c + d * l * .5 + wv + nrm, c + d * l, c + d * l * .5 - wv + nrm]
            V += [v - unit(nrm) * .004 for v in V]
            T = np.array([(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6)])
            uv = np.array([(u0, v0), (u0 + 24, v0 + 30), (u0, v0 + 60), (u0 + 48, v0 + 30)] * 2, float)
            add("fabric_props", V, T, uv[T], 80, np.asarray(tint) * q.uniform(.75, 1.2))


def shelves():
    """dresser against the right wall, between the door side and the big window"""
    ya, yb, x1 = -3.62, -1.62, 4.96
    dep = .52
    zs = [.10, .86, 1.60, 2.30, 2.95]
    r = rng_of("shelf")
    with at((0, 0, FL)):
        for y in (ya, yb):
            box((x1 - dep, y - .035, 0), (x1, y + .035, 3.12), 2, "warm2", ch=.012, segs=3)
        for i, z in enumerate(zs):
            box((x1 - dep + .01, ya + .03, z - .03), (x1 - .02, yb - .03, z + .03), 1, "warm1", ch=.010, segs=3, seed=i)
        for i in range(6):
            w = (yb - ya) / 6
            box((x1 - .045, ya + i * w + .004, .05), (x1 - .015, ya + (i + 1) * w - .004, 3.05), 2, "warm0" if i % 2 else "warm1", ch=.006, tint=.8, seed=i)
        box((x1 - dep - .03, ya - .09, 3.10), (x1, yb + .09, 3.17), 1, "warm2", ch=.02, segs=2)
        X = x1 - dep * .52

        def books(y, z, n, s0, lean=0):
            for i in range(n):
                w, h, d = r.uniform(.07, .125), r.uniform(.40, .54), r.uniform(.27, .33)
                y += w / 2
                with at((x1 - dep + .055 + r.uniform(0, .04), y, z + .03), rz=-90):
                    book(0, 0, 0, w, d, h, s0 + i * 3, lean=(-12 if i == n - 1 and lean else 0))
                y += w / 2 + .004
            return y
        y = books(ya + .10, zs[2], 7, 1, 1)
        crock(X, y + .30, zs[2] + .03, .15, .34, "cream")
        jar(X + .05, yb - .20, zs[2] + .03, .105, .34, "lavender", lid="cloth")
        y = ya + .10
        for k, (f, t, rr, h, l) in enumerate((("herb", 1.1, .11, .38, "cork"), ("straw", 1., .095, .30, "cloth"), ("soil", 1.7, .10, .34, "cork"), ("terracotta", 1.1, .115, .40, "cloth"), ("lavender", 1.1, .09, .30, "cork"), ("wax", 1.05, .105, .36, "cloth"))):
            y += rr + .02
            jar(X + r.uniform(-.07, .06), y + .01, zs[3] + .03, rr, h, f, t, l)
            y += rr + .05
        crock(X, ya + .30, zs[1] + .03, .20, .46, "terracotta")
        crock(X + .02, ya + .72, zs[1] + .03, .15, .36, "blue")
        for i in range(3):                                           # stacked books and bowl
            with at((X + .13, yb - .68, zs[1] + .03 + i * .105), rz=-90 + (-6, 9, 2)[i]):
                book(0, -.16, 0, .10, .32, .46, 2 + i * 3, flat_=True)
        lathe([(.002, .004), (.06, 0), (.075, .02), (.16, .11), (.165, .125), (.155, .125), (.07, .03), (.002, .025)], "cream", 16, o=(X, yb - .27, zs[1] + .03))
        # bottom: wicker basket with kindling, folded cloths
        basket(X, ya + .48, zs[0] + .03, .24, .36)
        for i in range(3):
            pil(X, yb - .46, zs[0] + .10 + i * .115, .20, .33, .062, ["linen", "wool", "linen"][i], 8, 10, 8., [(.80, .95, 1.0), (1.4, .95, .8), 1.0][i], rz=(-2, 3, 0)[i])
        # top: lantern, small jar, antler shed
        books(ya + .16, zs[4], 0, 0)
        jar(X, ya + .30, 3.17, .12, .42, "herb", .9, "cloth")
        crock(X, ya + .72, 3.17, .16, .36, "cream", (.95, .85, .7))
        lantern((X, yb - .36, 3.17), lit=False)


def basket(x, y, z, r, h):
    with at((x, y, z)):
        n = 14
        m = 3 if G.LOD else 9
        pr = [(.001, .01), (r * .82, 0)] + [(r * (.84 + .16 * i / m) + .008 * (i % 2), .015 + (h - .03) * i / m) for i in range(m + 1)] + [(r * .97, h), (r * .92, h - .02), (r * .78, .03), (.001, .03)]
        lathe(pr, "straw", 18, cells=6, wob=lambda t, zz: .022 * np.sin(9 * t + (round(zz / (h / m)) % 2) * pi), smooth=60, tint=.9)
        a = np.linspace(0, 2 * pi, 19)
        tube([(r * cos(t), r * sin(t), h) for t in a], .020, "rope", n=6, closed=True, rep=3)
        q = rng_of("kind", x)
        for i in range(3 if G.LOD else 9):
            b = q.uniform(0, 6.3)
            s = q.uniform(0, .6) * r
            log((s * cos(b), s * sin(b), .05), (s * cos(b) * 1.5, s * sin(b) * 1.5, h + q.uniform(.10, .26)), q.uniform(.014, .026), n=5, seg=2, tex="bark")


def lantern(o, lit=True, hang=0.):
    """tin storm lantern, foot at o; hang = length of the chain above it"""
    with at(o):
        lathe([(.002, .0), (.15, 0), (.155, .02), (.125, .05), (.12, .09), (.002, .09)], "iron", 14, tint=1.2)
        lathe([(.105, .09), (.118, .16), (.112, .28), (.092, .36), (.088, .36), (.107, .28), (.112, .16), (.10, .09)], "glass", 12)
        lathe([(.128, .36), (.135, .375), (.10, .42), (.06, .47), (.062, .50), (.075, .505), (.045, .545), (.002, .55)], "iron", 14, tint=1.2)
        for k in range(4):
            a = k * pi / 2 + .5
            tube([(.135 * cos(a), .135 * sin(a), .03), (.140 * cos(a), .140 * sin(a), .22), (.128 * cos(a), .128 * sin(a), .37)], .009, "iron", n=5, caps=False)
        a = np.linspace(0, 2 * pi, 13)
        tube([(.137 * cos(t), .137 * sin(t), .22) for t in a], .007, "iron", n=5, closed=True)
        a = np.linspace(-.2, pi + .2, 11)
        tube([(.13 * cos(t), 0, .46 + .20 * sin(t)) for t in a], .008, "iron", n=5, caps=False)
        if lit:
            lathe([(.002, .09), (.035, .095), (.035, .17), (.002, .172)], "wax", 10)
            with glow():
                lathe([(.002, .172), (.018, .19), (.023, .225), (.015, .27), (.005, .305), (.001, .315)], "flame", 8)
        if hang:
            z = .655
            i = 0
            while z < hang:
                a = np.linspace(0, 2 * pi, 9)
                P = [(.0 + (.017 * cos(t) if i % 2 else 0), (0 if i % 2 else .017 * cos(t)), z + .025 + .034 * sin(t)) for t in a]
                if not G.LOD:
                    tube(P, .006, "iron", n=4, closed=True)
                z += .052
                i += 1
            if G.LOD:
                tube([(0, 0, .65), (0, 0, hang)], .012, "iron", n=3, caps=False)


# ------------------------------------------------------------------------------------------------ walls: clothes, tools, pictures
def peg(x, y, z, n=(0, 1, 0)):
    n = A(*n)
    log(A(x, y, z), A(x, y, z) + n * .20 + A(0, 0, .05), .024, .028, n=6, caps=(0, 1), wob=.03)


def coats():
    y = -HY + .33
    z = 3.02 + FLOOR
    with at((0, 0, 0)):
        board((2.55, y - .02, z), (4.85, y - .02, z), (0, 1, 0), .22, .06, "warm2", ch=.014, segs=3)
        for x in (2.80, 3.45, 4.10, 4.65):
            peg(x, y, z - .02)
        # wool cloak: gathered on the peg, falling in deep folds
        cx = 3.45
        r = rng_of("cloak")
        p = r.uniform(0, 6.3, 5)

        def cloak(u, v):
            a = (u - .5) * 2
            sp = .13 + .52 * smooth(0, .35, v) + .10 * v
            f = smooth(.02, .5, v)
            b = a + .16 * sin(a * 2.7 + p[4]) + .05 * v * sin(a * 5 + p[1])       # folds bunch up unevenly and split on the way down
            fo = .60 * sin(b * 7.5 + p[0]) + .40 * sin(b * 12.5 + p[1] + v * 1.3) * smooth(.15, .7, v) + .22 * sin(b * 19 + p[2])
            d = .07 + .085 * f * (1 + fo) * (.55 + .45 * v) + .09 * (1 - a * a) * smooth(0, .15, v)
            zz = z + .03 - (2.02 + .10 * sin(a * 2 + 1)) * v - .16 * abs(a) ** 1.5 * (1 - v) - .025 * sin(a * 7 + p[2]) * v
            return (cx - a * sp * (1 + .03 * sin(v * 8 + p[3])), y + .02 + d, zz)
        sheet(cloak, 48, 18, "wool", th=.03, tint=(1.42, 1.02, .98))

        def hood(u, v):
            a = (u - .5) * 2
            return (cx - a * (.13 + .19 * sin(v * pi * .9)), y + .10 + .16 * (1 - a * a) * sin(v * pi * .85 + .25) + .03 * sin(a * 8 + v * 5), z + .05 - .52 * v - .10 * a * a)
        sheet(hood, 18, 10, "wool", th=.03, tint=(1.34, .97, .93))
        tube([(cx - .15, y + .20, z - .44), (cx - .05, y + .27, z - .50), (cx + .06, y + .27, z - .50), (cx + .16, y + .20, z - .43)], .016, "rope", n=6)
        with at((cx, y + .285, z - .50), rx=-90):
            lathe([(.002, .016), (.028, .012), (.034, 0), (.028, -.012)][::-1], "brass", 12)
        # felt hat on its peg
        with at((4.10, y + .15, z + .02), rx=-72):
            lathe([(.002, .19), (.10, .20), (.145, .17), (.165, .10), (.175, .02), (.20, .004), (.30, .012), (.345, .035), (.348, .045), (.30, .026), (.20, .018), (.185, .02), (.16, .02)][::-1], "felt", 22, sq=(1, 1.08), cells=2, wob=lambda t, zz: .03 * np.sin(2 * t + .6) * (zz < .05))
            lathe([(.178, .022), (.178, .062), (.170, .062)], "leather", 22, sq=(1, 1.08), tint=.8)
            tube([(.17, .04, .04), (.23, .0, .16), (.25, -.08, .30)], [.006, .006, .002], "cream", n=4)
        # satchel
        with at((2.80, y + .12, z - .98)):
            pil3((0, 0, 0), .27, .10, .22, "leather")
            sheet(lambda u, v: ((.5 - u) * .52, .108 - .02 * (1 - v) + .012 * sin(v * 3), .205 - v * .30), 6, 4, "leather", th=.014, tint=.82)
            for s in (-1, 1):
                tube([(s * .22, .0, .18), (s * .15, -.02, .62), (s * .02, -.04, 1.0)], .014, "leather", n=5, flat_=.5, tint=.8)
                prism([(-.02, -.05), (.02, -.05), (.02, .05), (-.02, .05)], .006, "brass", (s * .12, .135, -.06), (-1, 0, 0), (0, 0, 1))


def pil3(o, a, b, h, tex, tint=1.0):
    """upright stuffed bag: a half width (x), b half depth (y), h half height"""
    n = 12
    rings = []
    for z in np.linspace(-1, 1, 7):
        k = (1 - abs(z) ** 4) ** .25 if abs(z) < 1 else .55
        th = np.arange(n) / n * 2 * pi
        c, s = np.cos(th), np.sin(th)
        rings.append(np.stack([o[0] + a * np.sign(c) * np.abs(c) ** .5 * (.86 + .14 * k), o[1] + b * np.sign(s) * np.abs(s) ** .6 * k * (1.1 - .15 * z), np.full(n, o[2] + h * z)], 1))
    x0, y0, x1, y1 = G.cell(tex)
    f = np.abs(1 - np.abs(np.arange(n + 1) / n * 2 - 1))
    sweep("fabric_props", rings, np.linspace(x0, x1, 7), [(y0 + (y1 - y0) * f[i], y0 + (y1 - y0) * f[i + 1]) for i in range(n)], 60, tint)
    for e in (0, 1):
        cap("fabric_props", rings[-1 if e else 0], np.stack([x0 + 60 + 40 * np.cos(th), y0 + 60 + 40 * np.sin(th)], 1), not e, tint=tint)


def axe(L=1.35, tint=1.0):
    """felling axe along +z, edge towards +x, head near the top"""
    P = [(.0 + .035 * sin(t * 5.2) * (1 - t * .6) - .02 * (t < .06), 0, t * L) for t in np.linspace(0, 1, 10)]
    tube(P, [.030, .026, .024, .024, .025, .027], "straw", n=8, flat_=.68, tint=(.88, .84, 1.05))
    x, z = P[-1][0], L - .09
    pts = [(-.085, -.045), (-.02, -.055), (.05, -.045), (.13, -.075), (.21, -.135), (.235, -.06), (.24, .02), (.225, .09), (.13, .055), (.05, .045), (-.02, .055), (-.085, .045)]
    th = [.034, .038, .034, .020, .002, .002, .002, .002, .020, .034, .038, .034]
    prism(pts, th, "iron", (x, 0, z), (1, 0, 0), (0, 0, 1), tint=1.35, smooth=25)
    prism([(-.02, -.02), (.02, -.02), (.02, .03), (-.02, .03)], .022, "straw", (x, 0, L - .02), tint=.8)


def tools():
    """left part of the front wall and the front-left corner: snowshoes, rope, axe, rods"""
    y = -HY + .30
    for k, (x, a) in enumerate(((-4.62, 6), (-4.02, -5))):
        with at((x, y + .05, 2.95), ry=a):
            snowshoe()
        peg(x + (-.02 if k else .03), y - .06, 3.42)
    # coil of rope
    with at((-4.36, y + .06, 1.70)):
        peg(0, -.10, .30)
        P = []
        n = 12 if G.LOD else 20
        for i in range(n * 5 + 1):
            t = i / n * 2 * pi
            k = i / n
            P.append((.235 * sin(t) * (1 + .05 * sin(k * 2.1)), .02 + .028 * ((k * 1.7) % 2 - 1) + .02 * sin(t * .5), .02 + .30 * cos(t) * (1 + .04 * sin(k * 3.3)) - .02 * k * .3))
        tube(P, .021, "rope", n=6, rep=3)
        P = [(.02 + .045 * sin(t), .03 + .05 * cos(t), -.06 + .022 * t / 6.28) for t in np.linspace(0, 6.28 * 3, 28)]
    # leaning axe and walking staff
    with at((-4.86, y + .50, FL), ry=0, rx=9, rz=90):
        axe(1.45)
    log((-4.78, y + .18, FL), (-4.90, y + .02, FL + 2.35), .030, .024, n=7, seg=.5, wob=.10, bend=.02)
    broom((-3.72, y + .16, FL))


def broom(o):
    with at(o, rx=6):
        tube([(0, 0, .42), (0, 0, 2.0)], .024, "straw", n=7, tint=(.80, .78, .98))
        q = rng_of("broom")
        for i in range(5 if G.LOD else 22):
            a, s = q.uniform(0, 6.3), q.uniform(.3, 1)
            tube([(.02 * cos(a), .02 * sin(a), .62), (.05 * cos(a) * s, .04 * sin(a) * s, .36), (.17 * cos(a) * s, .09 * sin(a) * s, q.uniform(0, .05))], [.012, .013, .007], "straw", n=4, caps=False, tint=q.uniform(.75, 1.05))
        for z in (.44, .54):
            lathe([(.045, -.02), (.052, 0), (.045, .02)], "rope", 9, o=(0, 0, z))


def snowshoe():
    a = np.linspace(0, 2 * pi, 27)
    f = lambda t: ((.215 + .03 * cos(t)) * sin(t) * (1 if cos(t) > -.2 else 1 - .55 * ((-cos(t) - .2) / .8) ** 1.3), .0, .52 * cos(t) + (-.18 * max(0, -cos(t)) ** 3))
    tube([f(t) for t in a], .020, "straw", n=7, closed=True, tint=(.88, .80, .95))
    tube([(0, 0, -.68), (0, .0, -.92)], [.022, .014], "straw", n=6, tint=(.88, .80, .95))
    half = lambda z: float(np.interp(z, [f(t)[2] for t in np.linspace(pi, 0, 40)], [abs(f(t)[0]) for t in np.linspace(pi, 0, 40)]))
    for z in (.20, -.16):
        board((-half(z), 0, z), (half(z), 0, z), (0, 1, 0), .05, .024, "warm1", ch=.006)
    if G.LOD:
        for z in (.33, .02, -.3):
            tube([(-half(z), 0, z), (half(z), 0, z)], .006, "leather", n=3, caps=False)
        return
    z = -.52
    while z < .46:                                                   # babiche weave
        for s in (-1, 1):
            z2 = min(.49, z + .17)
            tube([(-s * half(z), .002 * s, z), (s * half(z2), .002 * s, z2)], .0055, "linen", n=3, caps=False, tint=(.95, .82, .62))
        z += .062
    for x in (-.07, .0, .07):
        tube([(x, 0, -.50), (x * 1.3, 0, .48 if x == 0 else .44)], .005, "linen", n=3, caps=False, tint=(.95, .82, .62))
    sheet(lambda u, v: ((u - .5) * .15, .022 + .03 * sin(u * pi), .13 - v * .16), 6, 2, "leather", th=.008)


def pictures():
    """butterfly studies between the small window and the door"""
    y = -HY + .30
    for i, (x, z, w, h, a) in enumerate(((-1.62, 3.28, .60, .72, 1.5), (-.86, 3.18, .54, .65, -1.8), (-1.58, 2.36, .54, .65, -1.), (-.88, 2.32, .60, .72, 1.2))):
        with at((x, y - .01, z), ry=a, rz=180, rx=-3):
            f = .062
            tex = ["warm2", "warm0", "warm1", "warm2"][i]
            for s in (-1, 1):
                board((-w / 2 - f * .5, 0, s * h / 2), (w / 2 + f * .5, 0, s * h / 2), (0, -1, 0), f, .05, tex, ch=.012, seed=i)
                board((s * w / 2, .002, -h / 2 + f / 2), (s * w / 2, .002, h / 2 - f / 2), (0, -1, 0), f, .046, tex, ch=.012, seed=i)
            sheet(lambda u, v: ((u - .5) * w, -.004, (.5 - v) * h), 1, 1, f"study{i}", th=.018, back="pages", ao=.35)
            tube([(-w * .3, .02, h / 2), (0, .03, h / 2 + .16), (w * .3, .02, h / 2)], .005, "rope", n=3, caps=False)
            nail((0, .02, h / 2 + .165), (0, -1, 0), .02)


def rug():
    r = rng_of("rug")
    p = r.uniform(0, 6.3, 4)
    f = lambda u, v: ((u - .5) * 3.9, (.5 - v) * 2.1 + .02 * sin(u * 9 + p[0]), .016 + .008 * sin(u * 8 + v * 5 + p[1]) + .006 * sin(v * 11 + p[2]) + .035 * max(0, u - .93) * 10 * max(0, .3 - v) * 3)
    with at((.55, -.35, FL), rz=5):
        sheet(f, 20, 11, "rug", th=.022)
        n = 0 if G.LOD else 26
        for s in (0, 1):
            for i in range(n):
                v = (i + .5) / n
                b = A(*f(s, v))
                d = 1 if s else -1
                e = b + A(d * r.uniform(.10, .15), r.uniform(-.03, .03), 0)
                e[2] = .009
                tube([b - A(0, 0, .012), (b + e) / 2 + A(0, 0, .002), e], [.011, .012, .009], "linen", n=3, caps=False, tint=.9)


# ------------------------------------------------------------------------------------------------ hearth
def split(p0, p1, r, seed, kind=None, tint=1.0):
    """firewood: quarter / half log with bark outside, or a small round"""
    q = rng_of("fw", seed)
    p0, p1 = A(*p0), A(*p1)
    kind = kind or ("round" if q.random() < .28 else "split")
    if kind == "round":
        log(p0, p1, r * .82, n=8, seg=3, tex="bark", seed=seed, wob=.07, tint=np.asarray(tint) * 1.05)
        return
    d = unit(p1 - p0)
    R = unit(np.cross(d, A(.1, .2, 1)))
    U = np.cross(d, R)
    span = q.uniform(1.5, 2.6)
    a0 = q.uniform(0, 6.3)
    k = 2 if G.LOD else 4
    th = a0 + np.linspace(0, span, k + 1)
    rr = r * 1.32
    pr = np.stack([np.cos(th), np.sin(th)], 1) * rr * (1 + q.uniform(-.06, .06, k + 1))[:, None]
    pr = np.r_[pr, [q.uniform(-.08, .08, 2) * r]]
    pr -= pr.mean(0)
    m = 1 if G.LOD else 2
    rings = [p0 + (p1 - p0) * t + (pr[:, :1] * R + pr[:, 1:] * U) * (1 + q.uniform(-.05, .05)) for t in np.linspace(0, 1, m + 1)]
    L = np.linalg.norm(p1 - p0) * 512
    eu = q.random() * 2048 + np.linspace(0, L, m + 1)
    y0, y1 = TX.LOGS["bark"]
    al = r * span * 512 * 1.3 / k
    ev = [(y0 + 4 + min(240 / k, al) * i, y0 + 4 + min(240 / k, al) * (i + 1)) for i in range(k)] + [(0, 0)] * 2
    sweep("wood_logs", rings, eu, ev, 50, tint, edges=range(k))
    s0, s1 = TX.PLANKS["split"]
    g = min(s1 - s0 - 8, r * 512)
    sweep("wood_planks", rings, eu, [(0, 0)] * k + [(s0 + 4, s0 + 4 + g), (s0 + 4 + g, s0 + 4)], 20, np.asarray(tint) * q.uniform(.80, 1.05), edges=(k, k + 1))
    e0 = TX.LOGS["ends"][0]
    ci = q.integers(0, 4)
    uv = np.r_[[(256 + 236 * cos(t), 256 + 236 * sin(t)) for t in th], [(256, 256)]] + A(ci * 512, e0)
    cap("wood_logs", rings[-1], uv, tint=tint)
    cap("wood_logs", rings[0], uv, True, tint=tint)


def pile(o, L, H, depth, r, seed, axis=0, slope=.0):
    """stacked firewood; stacked along x (local), pieces pointing along y"""
    q = rng_of("pile", seed)
    with at(o):
        z, k = r, 0
        while z < H:
            x = r + (r if k % 2 else 0)
            while x < L - r * (1 + k % 2):
                if q.random() > slope * z / H:
                    jy = q.uniform(-.05, .05)
                    split((x + q.uniform(-.012, .012), -depth / 2 + jy, z), (x + q.uniform(-.02, .02), depth / 2 + jy, z), r * q.uniform(.86, 1.04), (seed, k, round(x, 2)))
                x += r * 1.96
            z += r * 1.70
            k += 1


def fireplace():
    M = CH_Y
    xf = -4.08
    # andirons
    for y in (M - .42, M + .42):
        tube([(xf + .04, y, FL + .12), (xf - .70, y, FL + .20)], .022, "iron", n=6)
        tube([(xf + .02, y, FL + .12), (xf + .02, y, FL + .52)], [.026, .020], "iron", n=7)
        lathe([(.002, -.045), (.022, -.040), (.038, -.022), (.044, 0), (.038, .022), (.022, .040), (.002, .045)], "brass", 9, o=(xf + .02, y, FL + .555))
        for s in (-1, 1):
            tube([(xf + .02, y, FL + .20), (xf + .06, y + s * .10, FL + .13)], .018, "iron", n=5)
    for i, (a, b, z, r) in enumerate((((-4.42, M - .62), (-4.50, M + .60), .30, .085), ((-4.68, M - .55), (-4.60, M + .62), .31, .095), ((-4.55, M - .50), (-4.42, M + .42), .46, .075))):
        split((*a, FL + z), (*b, FL + z + .02 * i), r, ("hearth", i), "round" if i == 1 else "split", tint=(.40, .33, .30))
    # ember bed
    q = rng_of("ember")
    with glow():
        for i in range(16 if G.LOD else 46):
            a, s = q.uniform(0, 6.3), q.uniform(0, 1) ** .5
            x, y = -4.55 + .30 * s * cos(a), M + .52 * s * sin(a)
            ember(x, y, FL + .135 + .065 * (1 - s) + q.uniform(-.005, .02), q.uniform(.038, .080), q)
    # ash heap
    lathe([(.44, .05), (.34, .135), (.20, .165), (.001, .175)], "soil", 16, o=(-4.55, M, FL), sq=(.95, 1.55), tint=(1.9, 2.0, 2.2), cells=3, wob=lambda t, z: .05 * np.sin(3 * t) + .03 * np.sin(7 * t + z * 50))
    # crane, hook and kettle
    yk = M + .06
    tube([(-4.22, M - .80, FL + .42), (-4.22, M - .80, FL + 1.36)], .024, "iron", n=7)
    tube([(-4.22, M - .80, FL + 1.32), (-4.28, yk - .2, FL + 1.33), (-4.36, yk + .22, FL + 1.33)], .019, "iron", n=6)
    tube([(-4.22, M - .80, FL + .95), (-4.25, M - .40, FL + 1.31)], .014, "iron", n=5, caps=False)
    kx = -4.33
    P = [(kx, yk + .02 * sin(t * 1.5), FL + 1.345 - .035 * t) for t in np.linspace(0, 5.2, 9)]
    tube(P, .011, "iron", n=5)
    with at((kx, yk, FL + .60)):
        lathe([(.002, .004), (.14, 0), (.20, .035), (.225, .11), (.205, .20), (.14, .26), (.13, .275), (.135, .285), (.075, .31), (.02, .32), (.018, .345), (.035, .36), (.032, .385), (.002, .392)], "iron", 20, tint=(.95, .95, 1.0))
        tube([(.0, .19, .10), (.0, .29, .16), (.0, .345, .27)], [.045, .032, .024], "iron", n=8)
        a = np.linspace(0, pi, 13)
        tube([(0, .19 * cos(t), .22 + .335 * sin(t)) for t in a], .012, "iron", n=6)
    # mantel: candle, tin, jar, clock-less and tidy; antlers above
    zt = 2.55 + .004
    for y, hh in ((M - 1.32, .20), (M + 1.28, .12)):
        with at((-4.10, y, zt)):
            lathe([(.002, .002), (.10, 0), (.115, .014), (.105, .02), (.035, .018), (.034, .05), (.030, .05), (.030, .03)], "brass", 14)
            lathe([(.030, .025), (.030, .03 + hh), (.024, .032 + hh), (.002, .026 + hh)], "wax", 10)
            tube([(0, 0, .03 + hh), (.004, 0, .055 + hh)], .003, "soil", n=3)
            with glow():
                lathe([(.001, .046 + hh), (.011, .06 + hh), (.0135, .08 + hh), (.008, .11 + hh), (.003, .135 + hh), (.0008, .145 + hh)], "flame", 8)
    crock(-4.06, M - .82, zt, .12, .26, "blue")
    with at((-4.02, M + .78, zt), rz=14):
        for i in range(2):
            with at((0, 0, i * .092), rz=6 - i * 14):
                book(0, -.14, 0, .088, .28, .40, 4 + i, flat_=True)
    with at((-4.02, M + .78, zt + .185)):
        bird()
    antlers((-4.27, M, 3.42))
    # poker and shovel on the breast side
    for k, x in enumerate((-4.24, -4.44)):
        y = M + 1.80
        tube([(x, y, FL + .02), (x - .02, M + 1.555, FL + 1.12)], .012, "iron", n=6)
        if k:
            sheet(lambda u, v, x=x: (x + (.5 - u) * .17, y + .014 - .05 * (1 - v), FL + .24 - v * .235), 4, 2, "iron", th=.01)
        lathe([(.002, 0), (.02, .012), (.024, .035), (.002, .06)], "brass", 8, o=(x - .02, M + 1.55, FL + 1.11))


def ember(x, y, z, s, q):
    """irregular glowing coal"""
    V, Fs = G.CUBE[1 if G.LOD else 2]
    V = V / np.linalg.norm(V, axis=1)[:, None] ** .8 * s * q.uniform(.6, 1.05, 3) * (1 + q.normal(0, .10, (len(V), 1)))
    a = q.uniform(0, 6.3)
    M = np.array([[cos(a), -sin(a), 0], [sin(a), cos(a), 0], [0, 0, 1]])
    u, v = q.uniform(34, 92), q.uniform(34, 220)
    f = np.array([k[0] for k in Fs])
    t, w = G.quads(f, (np.array([u, v]) + (V[:, :2] + V[:, 2:] * .5) / s * 20)[f])
    add("glow_fire", V @ M.T + A(x, y, z), t, w, 50, 1)


def antlers(o):
    """shed pair on an oak plaque"""
    with at(o):
        prism([(-.20, .10), (-.17, .24), (0, .30), (.17, .24), (.20, .10), (.15, -.16), (0, -.30), (-.15, -.16)], .03, "warm1", (.03, 0, 0), (0, 1, 0), (0, 0, 1), smooth=20)
        for s in (-1, 1):
            m = [(.08, .05, .02), (.17, .15, .12), (.22, .34, .26), (.20, .54, .46), (.13, .66, .70), (.07, .66, .92)]
            c = lambda p: A(p[0], s * p[1], p[2])
            t = np.linspace(0, 1, 16)
            P = np.stack([np.interp(t, np.linspace(0, 1, 6), np.array(m)[:, k]) for k in range(3)], 1)
            for _ in range(3):
                P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
            tube([c(p) for p in P], [.050, .038, .034, .031, .026, .017, .004], "antler", n=9)
            lathe([(.03, -.02), (.058, -.01), (.062, .008), (.035, .02)], "antler", 10, o=c((.085, .055, .025)), tint=.85)
            for i, (e, l) in enumerate(((.13, (.21, .02, .12)), (.36, (.24, .03, .10)), (.62, (.17, -.10, .20)), (.83, (.02, .15, .16)))):
                p = P[int(e * 15)]
                q = p + A(*l)
                mid = (p + q) / 2 + A(.03, .02, -.035)
                cv = [(1 - k) ** 2 * p + 2 * k * (1 - k) * mid + k * k * q for k in np.linspace(0, 1, 6)]
                tube([c(v) for v in cv], [.026, .020, .013, .003], "antler", n=7, caps=False)


def bird():
    """small carved wooden wren"""
    pr = lambda t: .062 * sin(pi * min(1, t * 1.02)) ** .7 * (1 - .35 * t)
    P = [(-.09 + .20 * t, 0, .062 + .035 * t + .04 * max(0, t - .6)) for t in np.linspace(0, 1, 9)]
    tube(P, [.006, .030, .048, .056, .056, .050, .044, .036, .008], "felt", n=10, tint=1.25)
    tube([(-.07, 0, .062), (-.16, 0, .115)], [.022, .010], "felt", n=6, flat_=.4, tint=1.1)
    tube([(.10, 0, .118), (.135, 0, .116)], [.010, .002], "soil", n=5)
    lathe([(.002, 0), (.055, 0), (.055, .012), (.002, .013)], "leather", 10)


def indoor_misc():
    pile((-4.98 + .02, 2.98, FL), 1.05, .95, .95, .092, "in", slope=.10)
    # iron-bound chest at the front left, under the snowshoes' neighbour window
    with at((-2.86, -3.28, FL)):
        w, d, h = 1.35, .74, .62
        box((-w / 2, -d / 2, .05), (w / 2, d / 2, .07), 0, "warm2", ch=0)
        for s in (-1, 1):
            for i in range(3):
                z = .06 + (h - .06) * (i + .5) / 3
                board((-w / 2, s * d / 2, z), (w / 2, s * d / 2, z), (0, s, 0), (h - .06) / 3 - .005, .05, "warm2", ch=.008, segs=2, seed=i)
                board((s * w / 2, -d / 2 + .02, z), (s * w / 2, d / 2 - .02, z), (s, 0, 0), (h - .06) / 3 - .005, .05, "warm2", ch=.008, seed=(i, 1))
        m = 7
        for i in range(m):                                           # barrel lid
            a, b = pi * i / m, pi * (i + 1) / m
            c = (a + b) / 2
            board((-w / 2 - .03, -cos(c) * (d / 2 + .02), h + .02 + sin(c) * .24), (w / 2 + .03, -cos(c) * (d / 2 + .02), h + .02 + sin(c) * .24), (0, -cos(c) * .24, sin(c) * (d / 2)), .172, .045, "warm1", ch=.008, segs=2, seed=i)
        th = np.linspace(0, pi, 9)
        for s in (-1, 1):
            cap("wood_planks", [(s * w / 2, -cos(t) * d / 2, h + .02 + sin(t) * .22) for t in (th if s > 0 else th)], np.stack([200 + 300 * -np.cos(th), 1270 - 110 * np.sin(th)], 1), s < 0)
            tube([(s * .45, -cos(t) * (d / 2 + .05), h + .02 + sin(t) * .27) for t in th], .035, "iron", n=4, flat_=.35, smooth=20)
            prism([(-.035, 0), (.035, 0), (.035, h - .04), (-.035, h - .04)], .008, "iron", (s * .45, d / 2 + .032, .05), (-1, 0, 0))
        prism([(-.08, -.10), (.08, -.10), (.09, .08), (-.09, .08)], .012, "brass", (0, d / 2 + .036, h - .06), (-1, 0, 0))
    for i, (x, y, t, L, r, tn) in enumerate(((-3.10, 1.75, "herb", .62, .15, 1.0), (-2.62, 1.72, "lavender", .54, .13, 1.0), (-3.55, 1.78, "herb", .50, .13, (1.25, 1.0, .7)), (3.05, 1.72, "lavender", .56, .14, 1.05), (3.50, 1.76, "herb", .60, .14, .9))):
        bundle((x, y, 4.355 - .168 - .14), L, r, t, i, tint=tn)
    for x0, x1 in ((-3.75, -2.45), (2.9, 3.7)):
        tube([(x, 1.75, 4.195 - .015 * sin((x - x0) / (x1 - x0) * pi)) for x in np.linspace(x0, x1, 7)], .009, "rope", n=4)
    stool(-2.95, .10, 20)
    # water bucket by the door
    staves((2.95, -3.10, FL), .22, .40, 12, .97, 1.12, "warm1")
    # little shelf over the bed with a candle lantern and three books
    with at((3.95, 3.72, 2.62)):
        board((-.62, -.17, 0), (.62, -.17, 0), (0, 0, 1), .34, .05, "warm2", ch=.012, segs=2)
        for s in (-1, 1):
            prism([(0, 0), (.26, 0), (.20, -.07), (.05, -.24), (0, -.24)], .025, "warm2", (s * .45, .0, -.025), (0, -1, 0), (0, 0, 1))
        y = -.50
        for i in range(4):
            w = .08 + .012 * i
            book(y + w / 2, -.30, .027, w, .24, .34 + .03 * (i % 3), i * 3 + 2, lean=8 if i == 3 else 0)
            y += w + .008 + (.045 if i == 2 else 0)
        lantern((.32, -.17, .027), lit=True)


def staves(o, r, h, n, k0, k1, tex, hoops=(.16, .78), belly=0., t=.03, bottom=.05, water=None):
    """coopered vessel; radius r*k0 at the foot, r*k1 at the rim"""
    q = rng_of("st", *np.round(o, 2))
    rad = lambda z: r * (k0 + (k1 - k0) * z + belly * 4 * z * (1 - z))
    zs = np.linspace(0, 1, 2 if not belly else 4 if G.LOD else 7)
    with at(o):
        for i in range(n):
            a, b = 2 * pi * i / n, 2 * pi * (i + 1) / n
            g = .004 / r
            rings = []
            e = q.uniform(-.008, .008)
            for z in zs:
                R0, R1 = rad(z), rad(z) - t
                zz = h * z + (e if z == 1 else 0)
                am = (a + b) / 2
                rings.append([(R0 * cos(a + g), R0 * sin(a + g), zz), (R0 * 1.012 * cos(am), R0 * 1.012 * sin(am), zz), (R0 * cos(b - g), R0 * sin(b - g), zz), (R1 * cos(b - g), R1 * sin(b - g), zz), (R1 * cos(a + g), R1 * sin(a + g), zz)])
            w = 2 * pi * r / n
            va, vb = G.band(tex, w, q)
            sweep("wood_planks", rings, q.random() * 2048 + zs * h * 512, [(va, (va + vb) / 2), ((va + vb) / 2, vb), (vb - 14, vb), (vb, va), (va, va + 14)], 25, .95 * (1 + q.uniform(-.13, .13)))
            cap("wood_planks", rings[-1], np.array([(i * 60, 1800), (i * 60 + 25, 1798), (i * 60 + 50, 1800), (i * 60 + 50, 1815), (i * 60, 1815)], float))
        for z in hoops:
            for zz in ([z] if np.isscalar(z) else z):
                hw = .026
                lathe([(rad(zz - hw / h) * 1.012, h * zz - hw), (rad(zz - hw / h) * 1.012 + .008, h * zz - hw), (rad(zz + hw / h) * 1.012 + .008, h * zz + hw), (rad(zz + hw / h) * 1.012, h * zz + hw)], "iron", n * 2 if not G.LOD else n, smooth=25)
        if water is None:
            lathe([(rad(.1) - t + .004, bottom), (.001, bottom + .001)], "leather", n, tint=.6)
        else:
            lathe([(rad(water) - t + .004, h * water), (.001, h * water + .001)], "blue", n, tint=(.42, .52, .52), cells=3)
        if k1 > 1.05 and not belly:                                  # bail handle
            for s in (-1, 1):
                prism([(-.03, -.09), (.03, -.09), (.03, .05), (0, .07), (-.03, .05)], .008, "iron", (s * (rad(1) + .012), 0, h - .02), (0, s, 0))
            a = np.linspace(0, pi, 13)
            tube([(rad(1) * 1.03 * cos(t_), .16 * sin(t_), h + .02 + .20 * sin(t_)) for t_ in a], .010, "iron", n=5)


# ------------------------------------------------------------------------------------------------ outside
def outside():
    # wood pile under the left eave
    for y in (-3.72, -1.0):
        log((-5.80, y, -.05), (-5.80, y, 1.62), .06, n=7, caps=(0, 1))
        log((-6.22, y, -.05), (-6.22, y, 1.58), .06, n=7, caps=(0, 1))
    for x in (-5.83, -6.20):
        log((x, -3.7, .06), (x, -1.0, .06), .07, n=6, tex="bark")
    with at((-6.02, -3.64, .125), rz=90):
        pile((0, 0, 0), 2.56, 1.42, .66, .118, "out", slope=.12)
    # rain barrel at the front right corner
    for k in range(3):
        a = k * 2.1 + .4
        stone((6.12 + .24 * cos(a), -3.62 + .24 * sin(a), .10), None, (0, 1, 0), (0, 0, 1), .42, .36, .26, ("rb", k), "rock_fieldstone", bottom=True)
    staves((6.12, -3.62, .09), .40, 1.18, 16, .86, .88, "grey1", hoops=(.09, .30, .70, .91), belly=.135, t=.04, water=.86)
    # chopping block and axe
    with at((-3.55, -8.55, 0)):
        log((0, 0, -.06), (.015, 0, .62), .43, .40, n=18, seg=.35, tex="bark", wob=.07, bend=0)
        with at((0, 0, 0), rz=24), at((-.90, 0, 1.262), ry=115):
            axe(1.22)
        q = rng_of("chips")
        for i in range(4 if G.LOD else 16):
            a, s = q.uniform(0, 6.3), q.uniform(.5, 1.1)
            c = A(s * cos(a), s * sin(a), .022)
            b = q.uniform(0, 3.1)
            L = q.uniform(.05, .11)
            board(c - A(cos(b), sin(b), .12) * L, c + A(cos(b), sin(b), .14) * L, (0, .2, 1), q.uniform(.05, .10), .018, "split", ch=0, seed=i)
        split((.62, .30, .09), (1.12, -.02, .10), .105, "cb1", "split")
        split((.74, -.46, .09), (.40, -.92, .09), .11, "cb2", "split")
        split((-.70, .44, .09), (-.55, .98, .10), .10, "cb3", "split")
    # bench on the porch: half log on splayed legs
    with at((-3.0, -4.98, FLOOR - .02)):
        half_log(-1.05, 1.05, .62, .24)
        for sx in (-1, 1):
            for sy in (-1, 1):
                log((sx * .88, sy * .20, 0), (sx * .76, sy * .10, .50), .048, .05, n=7, caps=(0, 0))
        pil(-.62, .0, .655, .26, .22, .055, "wool", 8, 8, 5., (1.5, .85, .72), rz=8)
        staves((.66, .02, .625), .105, .20, 9, .95, 1.10, "warm1", hoops=(.2, .75), t=.018, bottom=.03)
    # porch lantern on the front tie beam and a second by the door
    hk = 4.355 - .165
    lantern((1.0 - 2.55 + .15, -6.55, hk - 1.02), hang=1.0)
    # sign board without text: a painted butterfly on a post
    with at((3.45, -8.15, 0), rz=-12):
        log((0, 0, -.2), (.02, 0, 1.72), .085, .075, n=9, seg=.6, tex="bark", wob=.06)
        with at((.015, -.10, 1.38), ry=-3):
            c = G.cell("sign")
            board((-.50, 0, 0), (.50, 0, 0), (0, -1, 0), .50, .05, "warm2", ch=.012, segs=2)
            sheet(lambda u, v: ((u - .5) * .96, -.0265, (.5 - v) * .46), 1, 1, "sign", th=0, ao=.4)
            for x in (-.40, .40):
                nail((x, -.028, .17), (0, -1, 0), .018)
                nail((x, -.028, -.17), (0, -1, 0), .018)
    birdhouse((6.55, 2.75))
    # stacked flower crates by the steps, a watering can
    with at((-1.35, -7.62, 0), rz=-6):
        crate()
    with at((3.05, -6.05, FLOOR - .012), rz=35):
        can()


def half_log(x0, x1, z, r):
    n = 5 if G.LOD else 9
    th = np.linspace(pi, 2 * pi, n)
    pr = np.stack([np.cos(th) * r, np.sin(th) * r * .72], 1)
    k = 1 if G.LOD else 4
    xs = np.linspace(x0, x1, k + 1)
    q = rng_of("half", x0)
    rings = [[(x, p[0], z + p[1] * (1 + .04 * sin(x * 5))) for p in pr] for x in xs]
    y0, y1 = TX.LOGS["bark"]
    m = n
    st = (y1 - y0 - 8) / (n - 1)
    d = A(1, 0, 0)
    sweep("wood_logs", rings, xs * 512 + 700, [(y0 + 4 + st * i, y0 + 4 + st * (i + 1)) for i in range(n - 1)] + [(0, 0)], 60, 1.1, edges=range(n - 1))
    va, vb = TX.PLANKS["warm0"]
    sweep("wood_planks", rings, xs * 512 + 200, [(0, 0)] * (n - 1) + [(va + 6, vb - 6)], 30, .98, edges=(n - 1,))
    e0 = TX.LOGS["ends"][0]
    uv = np.stack([256 + 236 * np.cos(th), e0 + 256 - 236 * np.sin(th) * -1], 1)
    cap("wood_logs", rings[-1], uv)
    cap("wood_logs", rings[0], uv, True)


def birdhouse(p):
    with at((p[0], p[1], 0), rz=-52):
        log((0, 0, -.25), (.03, .02, 2.75), .075, .06, n=8, seg=.8, tex="bark", wob=.07, bend=.015)
        with at((.03, .0, 2.74), rx=2, ry=2):
            w, d, h = .42, .40, .50
            box((-w / 2 - .05, -d / 2 - .10, 0), (w / 2 + .05, d / 2 + .05, .045), 0, "grey0", ch=.01)
            for s in (-1, 1):
                box((s * w / 2 - .02, -d / 2, .045), (s * w / 2 + .02, d / 2, h - .06), 1, "paint", ch=.008)
            pts = [(-w / 2, .045), (w / 2, .045), (w / 2, h - .05), (0, h + .16), (-w / 2, h - .05)]
            prism(pts, .018, "grey1", (0, d / 2, 0), (1, 0, 0), (0, 0, 1))
            hole_front(w, h, d)
            for s in (-1, 1):
                board((s * .16, -d / 2 - .12, h + .075), (s * .16, d / 2 + .10, h + .075), (s * .90, 0, 1), .44, .032, "grey0", ch=.008, segs=1, seed=s)
            box((-.03, -d / 2 - .13, h + .185), (.03, d / 2 + .11, h + .215), 1, "grey1", ch=.008)
            log((0, -d / 2, .13), (0, -d / 2 - .16, .13), .012, n=5)


def hole_front(w, h, d):
    """front board with a real round hole"""
    n = 8 if G.LOD else 16
    c = A(0, .30)
    R = .072
    out = [(-w / 2, .045), (w / 2, .045), (w / 2, h - .05), (0, h + .16), (-w / 2, h - .05)]
    P, Q = [], []
    for i in range(n):
        a = 2 * pi * i / n - pi / 2
        dr = A(cos(a), sin(a))
        best = 9
        for k in range(5):
            p, q = A(*out[k]), A(*out[(k + 1) % 5])
            e = q - p
            den = dr[0] * e[1] - dr[1] * e[0]
            if abs(den) > 1e-9:
                t = ((p - c)[0] * e[1] - (p - c)[1] * e[0]) / den
                s = ((p - c)[0] * dr[1] - (p - c)[1] * dr[0]) / den
                if t > 0 and -1e-6 <= s <= 1 + 1e-6:
                    best = min(best, t)
        P.append(c + dr * best)
        Q.append(c + dr * R)
    y0, y1 = -d / 2 - .018, -d / 2 + .018
    V = [(p[0], y0, p[1]) for p in P] + [(p[0], y0, p[1]) for p in Q] + [(p[0], y1, p[1]) for p in P] + [(p[0], y1, p[1]) for p in Q]
    q = []
    for i in range(n):
        j = (i + 1) % n
        q += [(i, j, n + j, n + i), (n + i, n + j, 3 * n + j, 3 * n + i), (2 * n + j, 2 * n + i, 3 * n + i, 3 * n + j), (j, i, 2 * n + i, 2 * n + j)]
    q = np.array(q)
    v = np.array(V)
    pv = TX.PLANKS["paint"]
    uv = np.stack([300 + v[:, 2] * 512, pv[0] + 128 + v[:, 0] * 512], 1)[q]
    t, u = G.quads(q, uv)
    add("wood_planks", v, t, u, 25, 1)
    lathe([(.10, 0), (.001, .001)], "soil", 8, o=(0, 0, .05), tint=.6)


def crate():
    w, d, h = .95, .46, .34
    for s in (-1, 1):
        for i in range(2):
            z = .05 + (i + .5) * h / 2
            board((-w / 2, s * d / 2, z), (w / 2, s * d / 2, z), (0, s, 0), h / 2 - .02, .028, "grey0", ch=.006, seed=(i, s))
            board((s * w / 2, -d / 2 + .015, z), (s * w / 2, d / 2 - .015, z), (s, 0, 0), h / 2 - .02, .028, "grey1", ch=.006, seed=(i, s))
            leg(s * (w / 2 - .04), (i * 2 - 1) * (d / 2 - .04), -.03, h + .05, .05, "grey1")
    box((-w / 2 + .02, -d / 2 + .02, .04), (w / 2 - .02, d / 2 - .02, .07), 0, "grey0", ch=0)
    sheet(lambda u, v: ((u - .5) * (w - .03), (.5 - v) * (d - .03), h - .04 + .025 * sin(u * 13) * sin(v * 7 + 1)), 8, 4, "soil", th=0)
    for i in range(3):
        with at((-.28 + i * .28, .02 * (-1) ** i, h - .06)):
            r = .105
            lathe([(.075, 0), (r, .16), (r * 1.12, .165), (r * 1.12, .205), (r, .208), (r * .92, .17), (.001, .165)], "terracotta", 14, tint=(.95, 1.02, .88)[i])


def can():
    lathe([(.002, .004), (.155, 0), (.16, .01), (.15, .30), (.155, .31), (.145, .312), (.14, .29), (.14, .20), (.002, .20)], "tin", 18)
    tube([(.145, 0, .07), (.27, 0, .20), (.40, 0, .40)], [.030, .022, .018], "tin", n=8)
    with at((.40, 0, .40), ry=42):
        lathe([(.018, -.01), (.05, .045), (.05, .055), (.002, .06)], "tin", 12)
    a = np.linspace(.15, pi - .15, 11)
    tube([(.14 * cos(t), 0, .30 + .17 * sin(t)) for t in a], .010, "tin", n=6)
    a = np.linspace(-1.2, 1.35, 9)
    tube([(-.145 - .10 * cos(t), 0, .17 + .11 * sin(t)) for t in a], .010, "tin", n=6)


ALL = [bed, table, chair, shelves, coats, tools, pictures, rug, fireplace, indoor_misc, outside]


def build():
    G.NODE.append("props")
    for f in ALL:
        n = G.tris("props")
        f()
        print("   props %-12s %6d" % (f.__name__, G.tris("props") - n))
    G.NODE.pop()
