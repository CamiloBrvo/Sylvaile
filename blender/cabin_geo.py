"""Modelling kit of the cabin: numpy lofts, boards, logs, stones, lathes, tubes and cloth with per-corner UVs.
Space: Blender (Z up, front = -Y). UVs are given in texture pixels from the top-left corner and converted here."""
import math
import numpy as np
import cabin_tex as TX

LOD = 0
OPS = {"shell": [], "props": [], "glow": []}
NODE = ["shell"]
SIZE = {"wood_logs": 2048, "wood_planks": 2048, "wood_shingles": 2048, "rock_fieldstone": 2048, "rock_hearth": 2048,
        "fabric_props": 2048, "metal_iron": 1024, "glass_pane": 1024, "glow_fire": 256}
XF = [np.eye(4)]
PX = 512.0
A = lambda *v: np.array(v, float)


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def rng_of(*k):
    h = 2166136261
    for x in k:
        for c in str(x):
            h = ((h ^ ord(c)) * 16777619) & 0xffffffff
    return np.random.default_rng(h)


class at:
    """local frame: origin, rotation about x, y, z (degrees)"""
    def __init__(s, o=(0, 0, 0), rz=0, rx=0, ry=0, sc=1):
        a, b, c = map(math.radians, (rx, ry, rz))
        X = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
        Y = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
        Z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
        s.m = np.eye(4)
        s.m[:3, :3] = Z @ Y @ X * sc
        s.m[:3, 3] = o

    def __enter__(s):
        XF.append(XF[-1] @ s.m)

    def __exit__(s, *a):
        XF.pop()


def add(mat, V, T, UV, smooth=40, tint=1.0, ao=1.0):
    """V (n,3)  T (m,3)  UV (m,3,2) px  tint scalar | rgb | (n,3)"""
    V, T, UV = np.asarray(V, float), np.asarray(T, int), np.asarray(UV, float)
    e1, e2 = V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
    ok = np.linalg.norm(np.cross(e1, e2), axis=1) > 1e-7
    T, UV = T[ok], UV[ok]
    M = XF[-1]
    C = np.ones((len(V), 3)) * np.asarray(tint, float)
    s = SIZE[mat]
    OPS[NODE[-1]].append(dict(mat=mat, V=V @ M[:3, :3].T + M[:3, 3], T=T, UV=np.stack([UV[..., 0] / s, 1 - UV[..., 1] / s], -1), sm=smooth, C=C, ao=ao))


def tris(node):
    return sum(len(o["T"]) for o in OPS[node])


def quads(q, uv):
    """(k,4) indices + (k,4,2) uv -> triangles"""
    q, uv = np.asarray(q), np.asarray(uv, float)
    return np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), np.concatenate([uv[:, [0, 1, 2]], uv[:, [0, 2, 3]]])


# ------------------------------------------------------------------------------------------------ lofts
def sweep(mat, rings, eu, ev, smooth=40, tint=1.0, closed=True, edges=None, ao=1.0, eoff=None):
    """rings (k,p,3), counter-clockwise seen from the end. eu (k,) px along; ev list of (v0, v1) px for each profile edge"""
    rings = np.asarray(rings, float)
    k, p = rings.shape[:2]
    ne = p if closed else p - 1
    s, e = np.meshgrid(np.arange(k - 1), np.arange(ne) if edges is None else np.asarray(edges), indexing="ij")
    s, e = s.ravel(), e.ravel()
    j = (e + 1) % p
    ev = np.asarray(ev, float)
    q = np.stack([s * p + e, s * p + j, (s + 1) * p + j, (s + 1) * p + e], 1)
    eu = np.asarray(eu, float)
    u0, u1 = (eu[s], eu[s + 1]) if eu.ndim == 1 else (eu[s, 0], eu[s, 1])
    if eoff is not None:
        u0, u1 = u0 + eoff[e], u1 + eoff[e]
    uv = np.stack([np.stack([u0, ev[e, 0]], 1), np.stack([u0, ev[e, 1]], 1), np.stack([u1, ev[e, 1]], 1), np.stack([u1, ev[e, 0]], 1)], 1)
    t, w = quads(q, uv)
    tt = np.asarray(tint, float)
    if tt.ndim == 2 and len(tt) == k:
        tt = np.repeat(tt, p, 0)
    add(mat, rings.reshape(-1, 3), t, w, smooth, tt, ao)


def cap(mat, ring, uv, flip=False, smooth=30, tint=1.0):
    ring, uv = np.asarray(ring, float), np.asarray(uv, float)
    n = len(ring)
    T = np.array([(0, i, i + 1) for i in range(1, n - 1)])
    if flip:
        T = T[:, ::-1]
    add(mat, ring, T, uv[T], smooth, tint)


def band(name, w, rng, edge=6):
    """pixel rows of a strip w units wide inside a plank band"""
    y0, y1 = TX.PLANKS[name]
    y0, y1 = y0 + edge, y1 - edge
    h = min(w * PX, y1 - y0)
    a = y0 + rng.random() * (y1 - y0 - h)
    return a, a + h


def board(p0, p1, up, w, t, tex="warm1", ch=.012, segs=1, ends=(1, 1), seed=None, bend=0., tint=1.0, end_cut=None, vary=.07, jit=0.):
    """sawn board from p0 to p1 (centre line), wide face looking to `up`"""
    p0, p1 = A(*p0), A(*p1)
    r = rng_of("b", *np.round(np.r_[p0, p1, w, t], 3), seed)
    L = np.linalg.norm(p1 - p0)
    d = (p1 - p0) / L
    R = unit(np.cross(up, d))
    U = np.cross(d, R)
    ch = min(ch, w * .25, t * .4)
    if LOD:
        ch, segs = 0, max(1, segs // 3)
    a, b = w / 2, t / 2
    if ch:
        pr = [(a, -b + ch), (a, b - ch), (a - ch, b), (-a + ch, b), (-a, b - ch), (-a, -b + ch), (-a + ch, -b), (a - ch, -b)]
    else:
        pr = [(a, -b), (a, b), (-a, b), (-a, -b)]
    pr = np.array(pr)
    s = np.linspace(0, 1, segs + 1)
    rings = []
    if jit:
        pr = pr + r.normal(0, jit, pr.shape)
    for q in s:
        c = p0 + d * L * q + U * bend * (1 - (2 * q - 1) ** 2)
        rg = c + pr[:, :1] * R + pr[:, 1:] * U
        if end_cut and q in (0, 1):
            rg = rg + d * np.array([end_cut(int(q), x, y) for x, y in pr])[:, None]
        rings.append(rg)
    va, vb = band(tex, w, r)
    sa, sb = band(tex, t, r)
    ev = []
    n = len(pr)
    for i in range(n):
        j = (i + 1) % n
        nr, nu = pr[j][1] - pr[i][1], -(pr[j][0] - pr[i][0])
        if abs(nu) > abs(nr) * .5:
            f = lambda x: va + (x + a) / w * (vb - va)
            ev.append((f(pr[i][0]), f(pr[j][0])))
        else:
            f = lambda y: sa + (y + b) / t * (sb - sa)
            ev.append((f(pr[i][1]), f(pr[j][1])))
    u = r.random() * 2048 + s * L * PX
    tt = np.asarray(tint, float) * (1 + r.uniform(-vary, vary))
    sweep("wood_planks", rings, u, ev, 30, tt)
    y0, y1 = TX.PLANKS["endgrain"]
    x0 = r.random() * 1500
    k = min(PX, (y1 - y0 - 8) / t)
    uv = np.stack([x0 + (pr[:, 0] + a) * PX, y0 + 4 + (pr[:, 1] + b) * k], 1)
    if ends[1]:
        cap("wood_planks", rings[-1], uv, tint=tt * .92)
    if ends[0]:
        cap("wood_planks", rings[0], uv, True, tint=tt * .92)


def box(lo, hi, axis, tex="warm1", up=None, **k):
    lo, hi = A(*lo), A(*hi)
    c, s = (lo + hi) / 2, hi - lo
    p0, p1 = c.copy(), c.copy()
    p0[axis], p1[axis] = lo[axis], hi[axis]
    o = [i for i in range(3) if i != axis]
    thin = o[0] if s[o[0]] <= s[o[1]] else o[1]
    wide = o[0] + o[1] - thin
    n = np.zeros(3)
    n[thin] = 1
    board(p0, p1, n, s[wide], s[thin], tex, **k)


def frames(P):
    P = np.asarray(P, float)
    D = np.gradient(P, axis=0) if len(P) > 2 else np.repeat((P[1] - P[0])[None], 2, 0)
    D /= np.linalg.norm(D, axis=1)[:, None] + 1e-12
    r = np.cross(D[0], [0, 0, 1.0])
    if np.linalg.norm(r) < .2:
        r = np.cross(D[0], [0, 1.0, 0])
    Rs, Us = [], []
    for d in D:
        r = unit(r - d * (r @ d))
        Rs.append(r)
        Us.append(np.cross(d, r))
    return np.array(Rs), np.array(Us), D


def log(p0, p1, r0=.245, r1=None, tex=None, seg=1.3, n=10, caps=(1, 1), cut=None, seed=0, wob=.05, bend=.02, tint=1.0, vary=.09):
    """round peeled log with sawn ends"""
    p0, p1 = A(*p0), A(*p1)
    r = rng_of("l", *np.round(np.r_[p0, p1], 3), seed)
    r1 = r0 if r1 is None else r1
    L = np.linalg.norm(p1 - p0)
    if LOD:
        n, seg = 8 if r0 > .2 else 6 if r0 > .1 else 4 if r0 > .04 else 3, 99
    k = max(1, round(L / seg))
    s = np.linspace(0, 1, k + 1)
    d = (p1 - p0) / L
    P = p0 + d * L * s[:, None]
    R, U, _ = frames(np.stack([p0, p1]))
    R, U = R[0], U[0]
    th = np.arange(n) / n * 2 * math.pi + (.5 * math.pi / n)
    a1, a2, f1, f2 = r.uniform(0, 6.3, 4)
    rings = []
    for i, q in enumerate(s):
        rad = (r0 + (r1 - r0) * q) * (1 + wob * (np.sin(2 * th + a1 + q * L * .5) * .5 + .5 * np.sin(3 * th + a2 - q * L * .8) + .35 * np.sin(th + q * L * 1.3)))
        if LOD:
            rad = rad * 1.05
        off = (R * math.sin(q * L * .6 + f1) + U * math.sin(q * L * .5 + f2) * .6) * bend * (0 < i < k)
        rg = P[i] + off + rad[:, None] * (np.cos(th)[:, None] * R + np.sin(th)[:, None] * U)
        if cut and i in (0, k) and cut[i > 0]:
            rg = cut[i > 0](rg)
        rings.append(rg)
    eoff = None
    name = tex or ("logA" if r.random() < .5 else "logB")
    y0, y1 = TX.LOGS[name]
    full = 2 * math.pi * r0 * PX
    h = y1 - y0
    if name == "bark" or full < h * .8:
        a = y0 + 3 + r.random() * max(0, h - 6 - full)
        fr = np.abs(1 - np.abs(np.arange(n + 1) / n * 2 - 1)) * min(full / 2, h - 6)
        ev = np.stack([a + fr[:-1], a + fr[1:]], 1)
        per = [q for q in range(2, n + 1) if n % q == 0 and q >= full / h * .8]
        if name == "bark" and full > 2 * h and per and not LOD:      # thick trunk: the band repeats around it, shifted along the grain
            m = n // per[0]
            i = np.arange(n)
            ev = np.stack([y0 + (i % m) / m * h, y0 + (i % m + 1) / m * h], 1)
            eoff = (i // m) * 611.
    else:
        o = r.integers(0, n)
        fr = ((np.arange(n) + o) % n) / n
        ev = np.stack([y0 + fr * h, y0 + (fr + 1 / n) * h], 1)
    tt = np.asarray(tint, float) * (1 + r.uniform(-vary, vary)) * (1 + A(1, 0, -1) * r.uniform(-.03, .03))
    sweep("wood_logs", rings, r.random() * 2048 + s * L * PX, ev, 60, tt, eoff=eoff)
    for e in (0, 1):
        if caps[e]:
            end_disc(rings[-1] if e else rings[0], d if e else -d, flip=not e, r=r, tint=tt)


def end_disc(ring, d, flip, r, tint=1.0, bulge=.02):
    """sawn end with an adzed arris and ring texture"""
    c = ring.mean(0)
    n = len(ring)
    R = np.linalg.norm(ring - c, axis=1).mean()
    if not LOD and R > .12:
        inner = c + (ring - c) * .90 + d * bulge
        rg = [inner, ring] if flip else [ring, inner]
        y0, y1 = TX.LOGS["bark"]
        sweep("wood_logs", rg, [0, 20], [(y0 + 20 + 14 * i, y0 + 34 + 14 * i) for i in range(n)], 60, np.asarray(tint) * 1.15)
        ring = inner
    i = r.integers(0, 4)
    a = np.arange(n) / n * 2 * math.pi + r.uniform(0, 6.3)
    y0 = TX.LOGS["ends"][0]
    uv = np.stack([i * 512 + 256 + 236 * np.cos(a), y0 + 256 + 236 * np.sin(a)], 1)
    cap("wood_logs", ring, uv, flip, tint=tint)


# ------------------------------------------------------------------------------------------------ stones
def _cube(res):
    g = np.linspace(-1, 1, res + 1)
    V, F, idx = [], [], {}

    def vid(p):
        k = tuple(np.round(p, 5))
        if k not in idx:
            idx[k] = len(V)
            V.append(p)
        return idx[k]
    for ax in range(3):
        for s in (-1, 1):
            a, b = (ax + 1) % 3, (ax + 2) % 3
            for i in range(res):
                for j in range(res):
                    q = []
                    for (x, y) in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                        p = np.zeros(3)
                        p[ax], p[a], p[b] = s, g[x], g[y]
                        q.append(vid(p))
                    F.append((q if s > 0 else q[::-1], ax, s))
    return np.array(V), F


CUBE = {k: _cube(k) for k in (1, 2)}


def stone(c, R, U, N, w, h, d, seed, mat="rock_fieldstone", tint=1.0, res=2, round_=5., jit=.09, back=False, bottom=True):
    """one field stone; R right, U up, N outward; c = centre of its front face"""
    r = rng_of("s", seed, *np.round(c, 2))
    U, N = unit(U), unit(N)
    R = unit(np.cross(U, N))
    U = np.cross(N, R)
    if LOD:
        res, w, h = 1, w * 1.05, h * 1.05
    V, Fs = CUBE[res]
    nn = (np.abs(V) ** round_).sum(1) ** (1 / round_)
    P = V / np.maximum(nn, 1)[:, None] if res > 1 else V * .93
    j = r.normal(0, jit * (.35 if LOD else 1), P.shape)
    P = P + j * (np.abs(V).sum(1) > 1.5)[:, None] + j * .35
    P[:, 0] *= 1 + r.uniform(-.10, .10) * P[:, 1]
    P[:, 1] *= 1 + r.uniform(-.12, .12) * P[:, 0]
    P[:, 2] *= 1 + (.05 if LOD else .16) * (r.uniform(-1, 1) * P[:, 0] + r.uniform(-1, 1) * P[:, 1])
    W = A(*c) - N * d / 2 + P[:, :1] * R * w / 2 + P[:, 1:2] * U * h / 2 + P[:, 2:] * N * d / 2
    loc = P * A(w, h, d) / 2
    of = r.uniform(0, 2048, 2)
    k = 2048 / 3.
    q, uv = [], []
    for f, ax, s in Fs:
        if LOD and not back and (ax != 2 or s < 0) and mat != "x":
            continue
        if (ax == 2 and s < 0 and not back) or (ax == 1 and s < 0 and not bottom):
            continue
        a, b = [(1, 2), (0, 2), (0, 1)][ax]
        q.append(f)
        uv.append(np.stack([of[0] + loc[f][:, a] * k * (s if ax != 1 else -s), of[1] - loc[f][:, b] * k], 1))
    t, u = quads(q, np.array(uv))
    v = r.normal(0, .10)
    add(mat, W, t, u, 58, np.asarray(tint) * np.clip(1 + v, .75, 1.2) * (1 + A(1, .1, -1) * r.normal(0, .035)))


def slab(mat, rings, tint=1.0, k=2048 / 3.):
    """stone-textured solid (mortar cores): rings of 4 points, sides only, box mapped"""
    rings = np.asarray(rings, float)
    m, p = rings.shape[:2]
    V = rings.reshape(-1, 3)
    q, uv = [], []
    for s in range(m - 1):
        for e in range(p):
            j = (e + 1) % p
            f = [s * p + e, s * p + j, (s + 1) * p + j, (s + 1) * p + e]
            n = np.abs(np.cross(V[f[1]] - V[f[0]], V[f[3]] - V[f[0]]))
            a = [(1, 2), (0, 2), (0, 1)][int(n.argmax())]
            q.append(f)
            uv.append(np.stack([V[f][:, a[0]] * k, -V[f][:, a[1]] * k], 1))
    t, u = quads(q, np.array(uv))
    add(mat, V, t, u, 20, tint)


def flat(mat, pts, tint=1.0, k=2048 / 3., uv=None):
    P = np.array(pts, float)
    n = np.abs(np.cross(P[1] - P[0], P[2] - P[0]))
    a = [(1, 2), (0, 2), (0, 1)][int(n.argmax())]
    cap(mat, P, np.stack([P[:, a[0]] * k, -P[:, a[1]] * k], 1) if uv is None else uv, tint=tint)


# ------------------------------------------------------------------------------------------------ lathes, tubes, cloth
def cell(name, m=4):
    t = TX.PROPS.get(name) or TX.METAL.get(name)
    if t is None:
        t = (4, 4, 124, 252) if name == "ember" else (132, 4, 252, 252)
        return t
    return t[0] + m, t[1] + m, t[2] - m, t[3] - m


def mat_of(name):
    return "metal_iron" if name in TX.METAL else "glass_pane" if name == "glass" else "glow_fire" if name in ("ember", "flame") else "fabric_props"


def lathe(prof, tex, n=16, o=(0, 0, 0), smooth=45, tint=1.0, sq=(1, 1), wob=None, cells=1):
    """prof: list of (radius, z) bottom -> top on the outside, then back down for the inside"""
    if LOD:
        if max(p[0] for p in prof) < .036 and tex != "flame":
            return
        n = max(6, round(n * .38))
        if len(prof) > 7:
            prof = [p for i, p in enumerate(prof) if i % 2 == 0 or i == len(prof) - 1]
    elif n > 8:
        n = round(n * 1.4)
    n += n % 2
    pr = np.array(prof, float)
    th = np.arange(n) / n * 2 * math.pi
    rings = []
    for i, (r, z) in enumerate(pr):
        rr = max(r, 1e-4) * (1 + (wob(th, z) if wob else 0))
        rings.append(np.stack([o[0] + rr * np.cos(th) * sq[0], o[1] + rr * np.sin(th) * sq[1], np.full(n, o[2] + z)], 1))
    x0, y0, x1, y1 = (0, 0, 64, 64) if tex == "glass" else cell(tex)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pr, axis=0), axis=1))]
    L /= L[-1] + 1e-9
    f = np.abs(1 - np.abs((np.arange(n + 1) / n * cells * 2) % 2 - 1))
    sweep(mat_of(tex), rings, y1 + (y0 - y1) * L, [(x0 + (x1 - x0) * f[i], x0 + (x1 - x0) * f[i + 1]) for i in range(n)], smooth, tint)
    o_ = OPS[NODE[-1]][-1]                               # sweep maps (along, around); atlas wants (around, along)
    s = SIZE[o_["mat"]]
    uv = o_["UV"].copy()
    o_["UV"] = np.stack([(1 - uv[..., 1]), 1 - uv[..., 0]], -1)


def tube(P, rad, tex, n=8, caps=True, smooth=60, tint=1.0, rep=0, closed=False, flat_=1.0):
    P = np.asarray(P, float)
    if LOD:
        if np.max(rad) < .0125:
            return
        n = max(3, n // 2)
        if len(P) > 6:
            P = P[np.unique(np.r_[np.arange(0, len(P), 2), len(P) - 1])]
    elif 6 <= n <= 9:
        n += 2
    k = len(P)
    rad = np.interp(np.linspace(0, 1, k), np.linspace(0, 1, np.size(rad)), np.atleast_1d(rad))
    R, U, D = frames(P)
    th = np.arange(n) / n * 2 * math.pi
    rings = P[:, None] + rad[:, None, None] * (np.cos(th)[None, :, None] * R[:, None] + flat_ * np.sin(th)[None, :, None] * U[:, None])
    if closed:
        rings[-1] = rings[0]
    x0, y0, x1, y1 = cell(tex)
    if rep:
        i = np.arange(k - 1) % rep
        eu = np.stack([y0 + (y1 - y0) * i / rep, y0 + (y1 - y0) * (i + 1) / rep], 1)
    else:
        eu = np.linspace(y0, y1, k)
    f = np.arange(n + 1) / n if tex == "rope" else np.abs(1 - np.abs(np.arange(n + 1) / n * 2 - 1))
    sweep(mat_of(tex), rings, eu, [(x0 + (x1 - x0) * f[i], x0 + (x1 - x0) * f[i + 1]) for i in range(n)], smooth, tint)
    o_ = OPS[NODE[-1]][-1]
    uv = o_["UV"].copy()
    o_["UV"] = np.stack([(1 - uv[..., 1]), 1 - uv[..., 0]], -1)
    if caps and not closed:
        c = np.stack([x0 + (x1 - x0) * (.5 + .4 * np.cos(th)), y0 + (y1 - y0) * (.5 + .4 * np.sin(th))], 1)
        cap(mat_of(tex), rings[-1], c, tint=tint)
        cap(mat_of(tex), rings[0], c, True, tint=tint)


def sheet(fn, nu, nv, tex, th=.01, tint=1.0, smooth=60, rect=(0, 0, 1, 1), back=None, rot=False, mat=None, ao=1.0):
    """cloth or paper: fn(u, v) -> point, v = 0 top. two skins and a rim. front normal = dP/du x dP/d(-v)"""
    if LOD:
        nu, nv = max(1, round(nu * .3)), max(1, round(nv * .3))
    u, v = np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1))
    P = np.array([[fn(a, b) for a, b in zip(ra, rb)] for ra, rb in zip(u, v)], float)
    du, dv = np.gradient(P, axis=1), np.gradient(P, axis=0)
    N = np.cross(du, -dv)
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
    x0, y0, x1, y1 = cell(tex)
    a, b = rect[0] + u * (rect[2] - rect[0]), rect[1] + v * (rect[3] - rect[1])
    if rot:
        a, b = b, 1 - a
    W = np.stack([x0 + a * (x1 - x0), y0 + b * (y1 - y0)], -1)
    m = nu + 1
    i, j = np.meshgrid(np.arange(nu), np.arange(nv))
    i, j = i.ravel(), j.ravel()
    q = np.stack([(j + 1) * m + i, (j + 1) * m + i + 1, j * m + i + 1, j * m + i], 1)
    Wf = W.reshape(-1, 2)
    t, w = quads(q, Wf[q])
    mt = mat or mat_of(tex)
    add(mt, P.reshape(-1, 3), t, w, smooth, tint, ao)
    if th:
        B = P - N * th
        if back:
            bx0, by0, bx1, by1 = cell(back)
            Wb = np.stack([bx0 + u * (bx1 - bx0), by0 + v * (by1 - by0)], -1).reshape(-1, 2)
        else:
            Wb = Wf
        t, w = quads(q[:, ::-1], Wb[q[:, ::-1]])
        add(mat_of(back) if back else mt, B.reshape(-1, 3), t, w, smooth, tint)
        rim = [(0, k) for k in range(m)] + [(k, nu) for k in range(1, nv + 1)] + [(nv, k) for k in range(nu - 1, -1, -1)] + [(k, 0) for k in range(nv - 1, 0, -1)]
        f = np.array([P[r] for r in rim])
        g = np.array([B[r] for r in rim])
        wr = np.array([W[r] for r in rim])
        n = len(rim)
        V = np.concatenate([f, g])
        q = np.array([(k, (k + 1) % n, (k + 1) % n + n, k + n) for k in range(n)])
        uv = np.stack([wr[q[:, 0] % n], wr[q[:, 1] % n], wr[q[:, 1] % n], wr[q[:, 0] % n]], 1)
        t, w = quads(q, uv)
        add(mt, V, t, w, 30, tint)


def prism(pts, th, tex, o=(0, 0, 0), r=(1, 0, 0), u=(0, 0, 1), tint=1.0, smooth=30):
    """thin forged / cut shape: star-shaped outline, half thickness for each point (scalar or list)"""
    r, u = unit(r), unit(u)
    n = np.cross(r, u)
    p = np.array(pts, float)
    th = np.broadcast_to(np.asarray(th, float), (len(p),))
    if (np.roll(p[:, 0], -1) * p[:, 1] - p[:, 0] * np.roll(p[:, 1], -1)).sum() > 0:
        p, th = p[::-1], th[::-1]
    c = p.mean(0)
    k = len(p)
    P = A(*o) + np.r_[p, [c]][:, :1] * r + np.r_[p, [c]][:, 1:] * u
    tc = np.r_[th, th.max()][:, None] * n
    V = np.r_[P + tc, P - tc]
    x0, y0, x1, y1 = cell(tex) if tex not in TX.PLANKS else (0, TX.PLANKS[tex][0] + 6, 400, TX.PLANKS[tex][1] - 6)
    q = np.r_[p, [c]]
    ex = np.maximum(np.ptp(q, axis=0), 1e-6)
    W = np.stack([x0 + (q[:, 0] - q[:, 0].min()) / ex[0] * (x1 - x0), y1 - (q[:, 1] - q[:, 1].min()) / ex[1] * (y1 - y0)], 1)
    W = np.r_[W, W]
    T = []
    for i in range(k):
        j = (i + 1) % k
        T += [(k, i, j), (2 * k + 1, k + 1 + j, k + 1 + i), (i, k + 1 + i, k + 1 + j), (i, k + 1 + j, j)]
    T = np.array(T)
    add("wood_planks" if tex in TX.PLANKS else mat_of(tex), V, T, W[T], smooth, tint)


def nail(p, n, s=.016):
    if LOD:
        return
    p, n = A(*p), unit(n)
    R = unit(np.cross(n, [.3, .5, .81]))
    U = np.cross(n, R)
    V = [p + s * (R * x + U * y) for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1))] + [p + n * s * .7]
    T = np.array([(i, (i + 1) % 4, 4) for i in range(4)])
    uv = np.array([[80, 80], [90, 80], [90, 90], [80, 90], [85, 85]], float)
    add("metal_iron", V, T, uv[T], 80, .8)
