"""Doe body: an implicit surface made of lofted cross sections, meshed and decimated, plus parametric eyes, lids, ears and hooves.
Author space: x = the animal's left, f = forward, z = up (world units, 1 u = 0.5 m). Blender = (x, -f, z). Only the left half is built.
"""
import numpy as np

rad = np.radians
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def catmull(P, n):
    P = np.asarray(P, float); Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); out = []
    for i in range(1, len(Q) - 2):
        a, b, c, d = Q[i - 1:i + 3]; t = np.linspace(0, 1, 16, endpoint=False)[:, None]
        out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out = np.vstack(out + [P[-1:]])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out[:, :2], axis=0), axis=1))]
    u = np.linspace(0, s[-1], n)
    return np.stack([np.interp(u, s, out[:, j]) for j in range(P.shape[1])], 1)


# ------------------------------------------------------------------ head frame
H0 = np.array([1.335, 2.800]); H1 = np.array([1.978, 2.452])     # occiput -> muzzle tip (f, z)
HL = float(np.linalg.norm(H1 - H0)); HT = (H1 - H0) / HL; HN = np.array([-HT[1], HT[0]])


def head_uv(P):
    """t along the head (0 occiput, 1 nose), v above the head axis"""
    q = P[..., 1:] - H0
    return (q @ HT) / HL, q @ HN


def headmask(P, a=0., b=.12):
    """1 on the head, 0 on the neck (the head frame alone would also catch the throat)"""
    t, v = head_uv(P); return sstep(a, b, t) * sstep(-.215, -.150, v) * (P[..., 2] > 2.1)


def head_pt(x, t, v):
    q = H0 + HT * HL * t + HN * v
    return np.array([x, q[0], q[1]])


hdir = lambda x, t, v: unit(np.array([x, *(HT * t + HN * v)]))
EYE_R = .043
EYE = head_pt(.0735, .372, .040)
EYE_AX = hdir(.90, .27, .24)
EYE_1 = hdir(-.27, .95, -.13); EYE_1 = unit(EYE_1 - EYE_AX * (EYE_1 @ EYE_AX))       # towards the inner (front) corner
EYE_2 = np.cross(EYE_AX, EYE_1); EYE_2 *= np.sign(EYE_2[2])
EAR_B = head_pt(.070, .085, .070)
EAR_A = unit(np.array([.74, -.18, .66]))           # base -> tip
EAR_O = np.array([.42, .90, .10]); EAR_O = unit(EAR_O - EAR_A * (EAR_O @ EAR_A))      # opening
EAR_Q = np.cross(EAR_A, EAR_O)
EAR_L = .46


# ------------------------------------------------------------------ implicit primitives
class Loft:
    """rows (f, z, x, up, down, half width) swept along a sagittal curve; superelliptic section, ellipsoidal caps"""

    def __init__(s, rows, n=2., cap=(.05, .05), res=26):
        s.R = catmull(rows, res).astype(np.float32); s.n = n; s.cap = cap
        c = s.R; r = np.maximum(c[:, 3], c[:, 4]) + max(cap)
        s.lo = np.array([(c[:, 2] - c[:, 5]).min(), (c[:, 0] - r).min(), (c[:, 1] - r).min()])
        s.hi = np.array([(c[:, 2] + c[:, 5]).max(), (c[:, 0] + r).max(), (c[:, 1] + r).max()])

    def __call__(s, P):
        x, f, z = P[..., 0], P[..., 1], P[..., 2]
        best = np.full(x.shape, 1e9, np.float32); C = [np.zeros(x.shape, np.float32) for _ in range(6)]      # v, x, up, dn, w, excess
        R = s.R; M = len(R) - 1
        for i in range(M):
            a, b = R[i], R[i + 1]; tx, tz = b[0] - a[0], b[1] - a[1]; L = float(np.hypot(tx, tz)); tx /= L; tz /= L
            u = (f - a[0]) * tx + (z - a[1]) * tz; v = -(f - a[0]) * tz + (z - a[1]) * tx; k = np.clip(u / L, 0, 1); e = u - k * L
            d = v * v + e * e; m = d < best
            if not m.any(): continue
            best[m] = d[m]; km = k[m]
            C[0][m] = v[m]; C[1][m] = a[2] + (b[2] - a[2]) * km
            for j in (3, 4, 5): C[j - 1][m] = a[j] + (b[j] - a[j]) * km
            C[5][m] = (e[m] / s.cap[0] if i == 0 else e[m] / s.cap[1] if i == M - 1 else 0)
        v, cx, up, dn, w, e = C; n = s.n
        r = np.where(v > 0, up, dn); U = np.abs(x - cx) / w; V = np.abs(v) / r; E = np.abs(e)
        q = (U ** n + V ** n + E ** n + 1e-9) ** (1 / n)
        g = np.sqrt((U ** (n - 1) / w) ** 2 + (V ** (n - 1) / r) ** 2 + (E ** (n - 1) / max(s.cap)) ** 2) * q ** (1 - n)
        return (q - 1) / np.maximum(g, 1 / .5)


class Ell:
    def __init__(s, c, r, A=None):
        s.c = np.asarray(c, np.float32); s.r = np.asarray(r, np.float32) * np.ones(3, np.float32); s.A = np.eye(3, dtype=np.float32) if A is None else np.asarray(A, np.float32)
        m = s.r.max(); s.lo = s.c - m; s.hi = s.c + m

    def __call__(s, P):
        q = ((P - s.c) @ s.A.T) / s.r; k = np.linalg.norm(q, axis=-1); g = np.linalg.norm(q / s.r, axis=-1)
        return k * (k - 1) / np.maximum(g, 1e-6)


def smin(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


HA = np.array([[1, 0, 0], [0, *HT], [0, *HN]])
_h = lambda t, up, dn, w, dv=0.: (*(H0 + HT * HL * t + HN * dv), 0, up - dv, dn + dv, w)

# (primitive, blend radius, sign)
BLUR = 'blur'
KB = .105                                       # hind quarters shift (short-coupled trunk)
_t = lambda rows: [((.4 + (q[0] - .4) * .926) if q[0] < .4 else q[0], *q[1:]) for q in rows]
_b = lambda rows: [(q[0] + KB, *q[1:]) for q in rows]
OPS = [
    # trunk: deep chest, tucked up flank, level croup
    (Loft(_t([(-1.07, 1.80, 0, .16, .20, .13), (-.95, 1.77, 0, .265, .28, .20), (-.76, 1.735, 0, .345, .30, .245), (-.45, 1.715, 0, .345, .255, .235),
           (-.15, 1.68, 0, .345, .30, .262), (.15, 1.655, 0, .362, .345, .275), (.43, 1.64, 0, .415, .390, .262), (.68, 1.64, 0, .445, .385, .215),
           (.87, 1.66, 0, .37, .305, .175), (.99, 1.72, 0, .25, .20, .13)]), 2.15, (.07, .10), 34), .02, 1),
    # neck
    (Loft([(.66, 1.66, 0, .35, .35, .160), (.86, 1.90, 0, .262, .270, .136), (1.030, 2.11, 0, .180, .176, .108), (1.150, 2.33, 0, .137, .132, .088),
           (1.250, 2.55, 0, .113, .108, .077), (1.365, 2.735, 0, .094, .100, .076)], 2., (.07, .06), 30), .17, 1),
    # shoulder blade, arm, elbow
    (Loft([(.60, 1.97, .125, .10, .10, .05), (.74, 1.76, .155, .15, .15, .070), (.875, 1.55, .160, .125, .125, .068)], 2., (.06, .08), 14), .09, 1),
    (Loft([(.865, 1.53, .158, .12, .12, .068), (.74, 1.45, .163, .145, .145, .074), (.655, 1.36, .160, .10, .11, .066)], 2., (.07, .07), 12), .11, 1),
    # thigh and hamstrings
    (Loft(_b([(-.76, 1.86, .125, .24, .21, .105), (-.71, 1.62, .150, .245, .235, .115), (-.61, 1.42, .165, .17, .195, .098), (-.55, 1.30, .170, .10, .125, .072)]), 2.1, (.09, .06), 20), .12, 1),
    (Loft(_b([(-.98, 1.76, .105, .12, .12, .085), (-.94, 1.52, .130, .11, .12, .078), (-.83, 1.27, .155, .075, .09, .052), (-.77, 1.13, .165, .05, .06, .038)]), 2., (.08, .05), 18), .11, 1),
    (Loft([(-.20, 1.47, .13, .06, .06, .06), (-.38, 1.38, .15, .08, .08, .06)], 2., (.07, .07), 8), .10, 1),       # flank fold
    BLUR,
    # fore limb: forearm muscle, flat knee, thin cannon, fetlock, pastern
    (Loft([(.655, 1.36, .160, .115, .120, .076), (.672, 1.20, .158, .094, .090, .065), (.694, 1.00, .152, .058, .058, .046), (.706, .83, .146, .038, .039, .033), (.712, .72, .143, .049, .047, .043),
           (.708, .65, .142, .041, .042, .039), (.701, .56, .140, .027, .032, .027), (.699, .38, .138, .025, .031, .0235), (.699, .24, .137, .029, .036, .028), (.703, .175, .136, .037, .046, .036),
           (.732, .115, .136, .029, .032, .031), (.758, .072, .136, .036, .038, .044)], 2., (.05, .015), 44), .05, 1),
    # hind limb: gaskin, hock, cannon
    (Loft(_b([(-.56, 1.33, .170, .115, .155, .085), (-.655, 1.17, .172, .088, .118, .066), (-.785, 1.00, .166, .048, .064, .041), (-.905, .875, .160, .038, .044, .035), (-.972, .80, .157, .046, .052, .041),
           (-.990, .71, .155, .043, .042, .037), (-.987, .60, .153, .030, .033, .028), (-.970, .40, .150, .027, .032, .0245), (-.956, .245, .148, .030, .037, .028), (-.946, .175, .147, .037, .046, .036),
           (-.914, .115, .146, .029, .032, .031), (-.888, .072, .146, .036, .038, .044)]), 2., (.07, .015), 48), .085, 1),
    # heel string and point of hock
    (Loft(_b([(-.80, 1.14, .165, .045, .030, .024), (-.915, .985, .161, .050, .017, .018), (-1.012, .868, .157, .040, .024, .023), (-1.022, .795, .156, .022, .018, .021)]), 2., (.03, .03), 14), .04, 1),
    # head
    (Loft([_h(.02, .080, .085, .080), _h(.16, .108, .110, .102), _h(.32, .106, .122, .108), _h(.46, .090, .110, .088), _h(.60, .074, .091, .066), _h(.76, .064, .076, .055), _h(.90, .060, .070, .052), _h(.975, .053, .058, .046)],
          2.25, (.055, .040), 30), .085, 1),
    (Ell(head_pt(.052, .27, -.065), (.050, .115, .062), HA), .05, 1),                     # cheek
    (Ell(head_pt(.076, .345, .066), (.034, .085, .030), HA), .04, 1),                     # brow
    (Ell(EYE, EYE_R * 1.05), .03, 1),
    (Ell(head_pt(.034, .955, .020), (.026, .045, .034), HA), .025, 1),                    # nostril wing
    (Ell(head_pt(0, .915, -.052), (.036, .070, .030), HA), .02, 1),                        # chin
    (Ell(EAR_B - EAR_O * .030 - EAR_A * .035, (.034, .036, .046), HA), .05, 1),                     # ear root
    (Ell(EYE + EYE_AX * EYE_R * .5, EYE_R), .012, -1),                                    # socket
    (Ell(head_pt(.050, 1.000, .018), (.015, .024, .012), HA), .014, -1),                   # nostril
    (Ell(head_pt(.105, .52, .012), (.020, .055, .011), HA), .02, -1),                     # tear line
    # tail
    (Loft(_b([(-1.02, 1.95, 0, .05, .05, .045), (-1.115, 1.875, 0, .042, .046, .042), (-1.165, 1.76, 0, .032, .036, .038), (-1.185, 1.64, 0, .016, .018, .022)]), 2., (.04, .04), 14), .06, 1),
]


HV = .008
LO = np.array([-8 * HV, -1.26, -.03]); HI = np.array([.42, 2.12, 3.02])
VOL = None


def blur(D, sg):
    k = int(np.ceil(sg * 3)); w = np.exp(-.5 * (np.arange(-k, k + 1) / sg) ** 2).astype(np.float32); w /= w.sum()
    for ax in range(3):
        A = np.moveaxis(D, ax, 0); n = len(A); D = np.moveaxis(sum(w[j + k] * A[np.clip(np.arange(n) + j, 0, n - 1)] for j in range(-k, k + 1)), 0, ax)
    return D


def volume():
    """evaluate the whole body once; every later query (projection, normals, occlusion) samples this field"""
    global VOL
    h = HV; n = np.ceil((HI - LO) / h).astype(int); ax = [(LO[i] + np.arange(n[i]) * h).astype(np.float32) for i in range(3)]; ax[0] = np.abs(ax[0])
    D = np.full(n, .5, np.float32)
    for o in OPS:
        if o is BLUR: D = blur(D, 3.2); continue
        op, k, sg = o; m = .03 + k * 1.05
        i0 = np.clip(np.floor((op.lo - m - LO) / h).astype(int), 0, n); i1 = np.clip(np.ceil((op.hi + m - LO) / h).astype(int) + 1, 0, n)
        if op.lo[0] - m < 0: i0[0] = 0
        S = tuple(slice(a, b) for a, b in zip(i0, i1)); P = np.stack(np.meshgrid(*[a[s] for a, s in zip(ax, S)], indexing='ij'), -1)
        d = op(P); D[S] = smin(D[S], d, k) if sg > 0 else -smin(-D[S], d, k)
    VOL = np.ascontiguousarray(blur(D, .7)); return VOL


def sdf(P):
    """trilinear lookup of the body field, mirrored through |x|"""
    q = np.array(P, float); q[..., 0] = np.abs(q[..., 0]); q = np.clip((q - LO) / HV, 0, np.array(VOL.shape) - 1.001); i = q.astype(int); t = q - i; r = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1): r = r + np.abs(1 - a - t[..., 0]) * np.abs(1 - b - t[..., 1]) * np.abs(1 - c - t[..., 2]) * VOL[i[..., 0] + a, i[..., 1] + b, i[..., 2] + c]
    return r


_g = lambda P, e: np.stack([sdf(P + np.eye(3)[i] * e) - sdf(P - np.eye(3)[i] * e) for i in range(3)], -1) / (2 * e)
grad = lambda P: unit(_g(P, HV))


def project(P, it=5, off=0.):
    P = np.array(P, float)
    for _ in range(it):
        G = _g(P, .006); P -= G * np.clip((sdf(P) - off) / np.maximum((G ** 2).sum(-1), .2), -.02, .02)[:, None]
    return P


def occlusion(P, N, seed=3):
    """hemisphere occlusion from the distance field"""
    rng = np.random.default_rng(seed); a = np.zeros(len(P)); W = 0
    for k in range(24):
        d = unit(rng.normal(size=3))[None]; c = (N * d).sum(-1); d = np.where(c[:, None] < 0, -d, d); c = np.abs(c); v = np.ones(len(P))
        for s in (.03, .07, .14, .26): v = np.minimum(v, np.clip(sdf(P + N * .006 + d * s) / (s * .55) + .1, 0, 1))
        a += v * c; W = W + c
    return a / W


# ------------------------------------------------------------------ parametric parts: (V, F, N)
def gridfaces(nu, nv, closed=False, off=0):
    F = []
    for i in range(nu - 1):
        for j in range(nv if closed else nv - 1):
            a, b = i * nv + j, i * nv + (j + 1) % nv; F.append((a + off, b + off, b + nv + off, a + nv + off))
    return F


def eye_dir(al, th):
    al = np.asarray(al)[..., None]; th = np.asarray(th)[..., None]
    return np.cos(al) * EYE_AX + np.sin(al) * (np.cos(th) * EYE_1 + np.sin(th) * EYE_2)


def lid_open(th):
    """almond opening: angular radius around the eye axis"""
    c, s = np.cos(th), np.sin(th); a = rad(np.where(c > 0, 64, 58)); b = rad(np.where(s > 0, 42, 33))
    return (np.abs(c / a) ** 1.75 + np.abs(s / b) ** 1.75) ** (-1 / 1.75)


def eyeball():
    A = np.linspace(0, rad(84), 8); T = np.arange(20) * 2 * np.pi / 20
    V = [EYE + EYE_AX * EYE_R]; F = [(0, 1 + (j + 1) % 20, 1 + j) for j in range(20)]
    for a in A[1:]: V += list(EYE + EYE_R * eye_dir(np.full(20, a), T))
    F += gridfaces(7, 20, True, 1); V = np.array(V)
    return V, F, unit(V - EYE)


lid_reach = lambda th: 1.10 * np.sin(np.minimum(lid_open(th) + rad(18), np.pi / 2)) + .24


def eyelid(M=36):
    T = np.arange(M) * 2 * np.pi / M; a = lid_open(T); R = []
    R.append(EYE + EYE_R * .965 * eye_dir(a + rad(3), T)); R.append(EYE + EYE_R * 1.035 * eye_dir(a, T)); R.append(EYE + EYE_R * 1.085 * eye_dir(a + rad(7), T)); R.append(EYE + EYE_R * 1.10 * eye_dir(a + rad(18), T))
    lat = lid_reach(T); e = np.cos(T)[:, None] * EYE_1 + np.sin(T)[:, None] * EYE_2
    for k, o in ((0., .0026), (.34, -.0045)):                                        # drop two rings onto the skin along the eye axis
        p = EYE + e * (EYE_R * (lat + k))[:, None] + EYE_AX * EYE_R * 1.9
        for _ in range(60): p = p - EYE_AX * (np.maximum(sdf(p) - o, -.004) * .7)[:, None]
        R.append(p)
    V = np.concatenate(R); F = gridfaces(6, M, True); N = np.zeros_like(V)
    G = grad(V[4 * M:]); N[4 * M:] = G
    for k, w in ((0, -.6), (1, .35), (2, .9), (3, 1.)):
        d = eye_dir(a, T); rim = unit(eye_dir(a + .2, T) - d); N[k * M:(k + 1) * M] = unit(d * max(w, .2) - rim * (1 - abs(w)) * 1.2)
    g = np.zeros_like(V)                                                          # geometric normals: the outer rings climb out of the socket towards the brow
    for q in F:
        n = np.cross(V[q[2]] - V[q[0]], V[q[3]] - V[q[1]])
        for i in q: g[i] += n
    g = unit(g); g *= np.sign((g[2 * M:4 * M] * N[2 * M:4 * M]).sum()); N[2 * M:4 * M] = unit(.35 * N[2 * M:4 * M] + g[2 * M:4 * M]); N[4 * M:5 * M] = unit(g[4 * M:5 * M] * .5 + N[4 * M:5 * M])
    ring = np.repeat(np.arange(6), M); up = np.tile(np.sin(T), 6)
    return V, F, N, ring, up


def ear(ns=15, nf=13):
    s = np.linspace(0, 1, ns) ** 1.0
    wd = np.interp(s, [0, .10, .25, .42, .60, .76, .88, .96, 1], [.040, .050, .080, .108, .112, .090, .056, .027, .004])
    ph = rad(np.interp(s, [0, .12, .3, .6, 1], [150, 138, 104, 80, 60])); r = wd / np.sin(np.minimum(ph, np.pi / 2))
    bend = .055 * s ** 2.2; L = EAR_L
    V, N, UV = [], [], []
    for side in (0, 1):
        for i in range(ns):
            c = EAR_B - EAR_A * .06 + EAR_A * ((L + .03) * s[i]) - EAR_O * (bend[i] - .012) + EAR_Q * (.018 * np.sin(s[i] * np.pi) - .02 * s[i] ** 2)
            f = np.linspace(-1, 1, nf); f = np.sign(f) * np.abs(f) ** .85; a = f * ph[i]
            n = -EAR_O * np.cos(a)[:, None] + EAR_Q * np.sin(a)[:, None]; th = .0075 * (1 - np.abs(f) ** 3) * (1 - .6 * s[i]) + .0008
            p = c + n * r[i] + EAR_O * r[i] * (.35 + .4 * s[i])
            V.append(p + (n if side == 0 else -n) * th[:, None]); N.append(n if side == 0 else -n); UV.append(np.stack([np.full(nf, s[i]), f, np.full(nf, side)], 1))
    V = np.concatenate(V); N = np.concatenate(N); UV = np.concatenate(UV); F = gridfaces(ns, nf) + [t[::-1] for t in gridfaces(ns, nf, False, ns * nf)]; o = ns * nf
    for i in range(ns - 1):                                                         # rim
        for j in (0, nf - 1): F.append((i * nf + j, (i + 1) * nf + j, o + (i + 1) * nf + j, o + i * nf + j))
    F.append(tuple((ns - 1) * nf + j for j in range(nf)) + tuple(o + (ns - 1) * nf + j for j in range(nf))[::-1])
    # geometric normals, softened at the rim
    fn = np.zeros_like(V)
    for q in F[:2 * (ns - 1) * (nf - 1)]:
        a, b, c, d = V[list(q)]; m = np.cross(c - a, d - b)
        if m @ N[q[0]] < 0: m = -m
        for k in q: fn[k] += m
    N = unit(unit(fn) + .15 * N); return V, F, N, UV


def toe(c, sx):
    """one cloven toe; c = coffin joint (x, f), sx = which side of the cleft"""
    lv = [(.094, -.010, .012, .006), (.072, -.031, .042, .0205), (.040, -.039, .068, .0255), (.012, -.044, .089, .0285), (.0, -.041, .086, .026)]; m = 12; V = []
    for z, b, f, w in lv:
        a = np.arange(m) * 2 * np.pi / m; cx = np.cos(a); sy = np.sin(a); L = (f - b) / 2; ff = (f + b) / 2 + L * cx; pt = 1 - .62 * np.clip(cx, 0, 1) ** 2.2
        w0 = w * np.sign(sy) * np.abs(sy) ** .8 * pt; inner = sy * sx < 0; w0 = np.where(inner, w0 * .72, w0)
        V.append(np.stack([c[0] + sx * (.0235 + .003 * (1 - z / .09)) + w0 - sx * .010 * np.clip(cx, 0, 1) ** 2, c[1] + ff, np.full(m, z)], 1))
    V = np.concatenate(V + [np.array([[c[0] + sx * .0235, c[1] + .015, 0.]])]); F = gridfaces(5, m, True); k = len(V) - 1; F += [(4 * m + j, 4 * m + (j + 1) % m, k) for j in range(m)]
    ctr = np.array([c[0] + sx * .024, c[1] + .015, .05]); N = np.zeros_like(V)
    for q in F:
        a, b, d = V[q[0]], V[q[1]], V[q[2]]; n = np.cross(b - a, d - a); n = n if n @ (V[list(q)].mean(0) - ctr) > 0 else -n
        for i in q: N[i] += n
    return V, F, unit(N)


def dewclaw(c):
    e = Ell(c, (.012, .013, .020)); V = [c + np.array([0, 0, .02])]; F = []
    for a in rad(np.array([50, 90, 130])): V += [c + np.array([.0125 * np.sin(a) * np.cos(t), .014 * np.sin(a) * np.sin(t), .020 * np.cos(a)]) for t in np.arange(8) * np.pi / 4]
    V.append(c - np.array([0, 0, .02])); F = [(0, 1 + j, 1 + (j + 1) % 8) for j in range(8)] + gridfaces(3, 8, True, 1) + [(17 + j, 17 + (j + 1) % 8, 25) for j in range(8)]; V = np.array(V)
    return V, F, unit((V - c) / np.array([.0125, .014, .02]) ** 2)


LID_A = rad(82)                                  # travel of the upper lid


def lidshell():
    """rigid spherical lid, parked under the brow in the rest pose and rotated about EYE_1 to blink"""
    el = rad(np.linspace(-37, 50, 8)) + LID_A; az = rad(np.linspace(-80, 80, 11)); r = EYE_R * 1.016
    V = np.array([EYE + r * (np.sin(a) * EYE_1 + np.cos(a) * (np.cos(e) * EYE_AX + np.sin(e) * EYE_2)) for e in el for a in az])
    return V, gridfaces(8, 11), unit(V - EYE)


NOSE_C = head_pt(0, .905, .006)


def hidden(P):
    """skin that lies under the nose patch or behind the lids: cut out so that nothing can poke through"""
    q = P - NOSE_C; ax = unit(np.array([0, *HT]) * .97 + np.array([0, *HN]) * .26); up = unit(np.cross([1., 0, 0], ax)); up = up * np.sign(up[2]); a = np.arccos(np.clip(unit(q) @ ax, -1, 1)); c = np.abs(q[:, 0]); s = q @ up; r = np.maximum(np.hypot(c, s), 1e-9); c, s = c / r, s / r
    m = (np.abs(c / rad(50)) ** 2.3 + np.abs(s / np.where(s > 0, rad(38), rad(24))) ** 2.3) ** (-1 / 2.3); nose = (a < m * .90) & (np.linalg.norm(q, axis=1) < .12)
    q = P - EYE; a1, a2 = q @ EYE_1, q @ EYE_2; return nose | ((np.hypot(a1, a2) < EYE_R * (lid_reach(np.arctan2(a2, a1)) + .10)) & (q @ EYE_AX > -.3 * EYE_R) & (np.linalg.norm(q, axis=1) < EYE_R * 2.2))


def nosepad(nr=11, na=21):
    """moist nose: left half of a patch laid on the muzzle tip, dented by the nostril; the last ring sinks under the skin"""
    X, T3, N3 = np.array([1., 0, 0]), np.array([0, *HT]), np.array([0, *HN]); ax = unit(T3 * .97 + N3 * .26); up = unit(np.cross(X, ax)); up = up * np.sign(up[2]); th = np.linspace(-np.pi / 2, np.pi / 2, na); V = [NOSE_C + ax * .06]
    c, s = np.cos(th), np.sin(th); m = (np.abs(c / rad(50)) ** 2.3 + np.abs(s / np.where(s > 0, rad(38), rad(24))) ** 2.3) ** (-1 / 2.3)
    for k in range(1, nr):
        a = m * min(k / (nr - 2), 1.10)
        V += list(NOSE_C + .06 * (np.cos(a)[:, None] * ax + np.sin(a)[:, None] * (c[:, None] * X + s[:, None] * up)))
    V = project(np.array(V), 8); G = grad(V); ring = np.r_[0, np.repeat(np.arange(1, nr), na)]; o = np.select([ring == nr - 1, ring == nr - 2, ring == nr - 3], [-.004, .0014, .0030], .0034); V = V + G * o[:, None]
    mid = np.r_[True, np.tile(np.isin(np.arange(na), (0, na - 1)), nr - 1)]; V[mid, 0] = 0; G[mid, 0] = 0
    return V, [(0, 1 + j, 2 + j) for j in range(na - 1)] + gridfaces(nr - 1, na, False, 1), unit(G)
