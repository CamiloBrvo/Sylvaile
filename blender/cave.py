"""The hidden sanctuary under the waterfall -> public/models/cave.glb + public/textures/runes.jpg + blender/cave.blend
Run: Blender -b --factory-startup -P blender/cave.py [-- fast]     (fast: coarse voxels, for layout checks)
Everything is modelled in level space (Blender axes: X = x, Y = -z, Z = y), so the nodes need no transform:
  cliff_b, cliff_b_lod1   the waterfall cliff again, now with its doorway (own space, replaces the one of rocks.glb)
  cave_rock               tunnel and chamber, seen from the inside     cave_tree   the mother tree
  cave_crystals, cave_shrooms, cave_door (origin on the sill)
_COOL / _WARM attributes hold baked light: crystals first, the woken tree second."""
import bpy, math, os, sys, tempfile
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.dont_write_bytecode = True
ROOT = os.path.dirname(HERE); FAST = "fast" in sys.argv
CACHE = os.environ.setdefault("ROCKS_CACHE", os.path.join(tempfile.gettempdir(), "sylvaile_rocks_cache"))
have = os.path.exists(os.path.join(CACHE, "cliff_b.0.npz")) and "recut" not in sys.argv
sys.argv = [sys.argv[0], "--", "only=" + ("none" if have else "cliff_b")]
import rocks as R
from rocks_sdf import *
rng = np.random.default_rng(21)
bpy.ops.wm.read_factory_settings(use_empty=True)

DOOR = np.array([2.0, 55.6, .572])                         # origin of cliff_b in the level
TREE, POND, POND_Z = np.array([-1.0, 80.2]), np.array([-1.0, 73.6]), -5.05
PATH = np.array([[2, 55.2, 1.45], [2, 57.5, 1.35], [3.0, 60.2, .5], [3.1, 62.6, -.9], [1.2, 65.0, -2.3], [-.8, 68.0, -2.8]], float)


def floor_z(x, y):
    """height of the chamber ground"""
    dp = np.hypot((x - POND[0]) * .86, y - POND[1]); dt = np.hypot(x - TREE[0], y - TREE[1])
    n = .16 * np.sin(x * 1.1 + 1) * np.cos(y * .9) + .09 * np.sin(x * 2.3 + y * 1.7)
    r = np.hypot((x + 1) / 12, (y - 75.5) / 11)
    return -4.55 + n + 1.5 * smooth01(.62, 1., r) - 1.6 * (1 - smooth01(3.5, 5.3, dp + n * 2)) + .75 * (1 - smooth01(.8, 3.6, dt))


# ------------------------------------------------------------------ rock
def cave_rock():
    v = Vol((-17.6, 56.2, -7.4), (14.4, 90.0, 5.3), .16 if FAST else .10)
    x, y, z = v.x, v.y, v.z
    wob = .55 * v.noise((.16, .16, .2), 3) + .24 * v.noise(.42, 4)
    q = np.sqrt(((x + 1) / 12) ** 2 + ((y - 75.5) / 11) ** 2 + ((z + 1) / 5.6) ** 2)
    air = ((q - 1) * 6.2 * (1 + .35 * np.clip(q - 1, -1, 1)) + wob).astype(F4)
    air = np.maximum(air, z - 4.25 + .3 * v.noise(.5, 8))
    S = R.spline([tuple(p) for p in PATH], 12, False) if False else np.array([[np.interp(t, np.arange(len(PATH)), PATH[:, k]) for k in range(3)] for t in np.linspace(0, len(PATH) - 1, 40)])
    S = np.array([S[max(0, i - 3):i + 4].mean(0) for i in range(len(S))]); S[0] = PATH[0]
    tun = np.full(v.n, 9., F4)
    for i, p in enumerate(S):
        t = i / (len(S) - 1); rr = 1.72 + .75 * smooth01(.62, 1, t)
        tun = smin(tun, np.sqrt((x - p[0]) ** 2 + (y - p[1]) ** 2 + ((z - p[2]) * .95) ** 2).astype(F4) - rr, .35)
    fz = np.interp(y[0, :, 0], S[:, 1], S[:, 2] - 1.42)[None, :, None]                         # path floor of the tunnel
    tun = np.maximum(tun + .14 * v.noise(.8, 12), fz - z + .05 * v.noise(1.6, 13))
    air = np.maximum(air, (floor_z(x, y) - z))
    air = smin(air, tun.astype(F4), .5)
    v.d = -air
    # columns, stalactites and stalagmites: cones grown from roof and ground
    n = 0
    for k in range(260):
        if n >= (64 if not FAST else 30): break
        a, r = rng.uniform(0, 6.283), math.sqrt(rng.uniform(.12, .92)); cx, cy = -1 + 12 * r * math.cos(a), 75.5 + 11 * r * math.sin(a)
        if math.hypot(cx - TREE[0], cy - TREE[1]) < 5.2 or (abs(cx + .5) < 3.2 and cy < 72): continue
        i, j = int((cx - v.lo[0]) / v.h), int((cy - v.lo[1]) / v.h); col = np.nonzero(v.d[i, j] > 0)[0]
        if len(col) < 10: continue
        zb, zt = v.ax[2][col[0]], v.ax[2][col[-1]]; up = n % 3 == 2; H = zt - zb
        if up and math.hypot(cx - POND[0], cy - POND[1]) < 5.8: continue
        L = min(H * .85, rng.uniform(.8, 2.6 if not up else 1.5) * (1.5 if r > .8 else 1)); w = L * rng.uniform(.16, .25) + .06
        c = np.array([cx, cy, (zb + L / 2 if up else zt - L / 2)]); sl = v.sub(c, np.array([w * 1.8 + .2, w * 1.8 + .2, L / 2 + .5]))
        X, Y, Z = x[sl[0]] - cx, y[:, sl[1]] - cy, z[:, :, sl[2]]
        t = (Z - zb) / L if up else (zt - Z) / L
        rad = w * np.clip(1 - t, 0, 1.3) ** .8 * (1 + .14 * np.sin(Z * 9 + cx * 7)) + .012
        cone = np.maximum(np.sqrt((X + .05 * np.sin(Z * 2 + cy)) ** 2 + (Y + .05 * np.cos(Z * 1.7 + cx)) ** 2) - rad, (t - 1) * L)
        v.d[sl] = smin(v.d[sl], (cone * .8).astype(F4), .22); n += 1
    for k in range(40):                                                                         # fallen blocks on the shore
        a = rng.uniform(0, 6.283); r = rng.uniform(.62, .95); cx, cy = -1 + 12 * r * math.cos(a), 75.5 + 11 * r * math.sin(a); s = rng.uniform(.3, 1.1)
        if math.hypot(cx - TREE[0], cy - TREE[1]) < 4 or (abs(cx + .6) < 2.4 and cy < 72): continue
        b = R.block((s * 1.3, s, s * .8), rng, (cx, cy, float(floor_z(cx, cy)) + s * .1), (rng.uniform(-.3, .3), rng.uniform(-.3, .3), rng.uniform(0, 3)), 8, (.66, .9), .14)
        v.add(v.poly(b["planes"], .07, .015, 700 + k, b["center"], b["radius"], rfreq=2.), .05)
    calm = lambda P: smooth01(.5, .1, np.abs(P[:, 2] - floor_z(P[:, 0], P[:, 1]))) * .55
    R.detail(v, 17, big=(1.9, .16, .06), mid=(.7, .06, .08), chip=(.3, .06), bed=(.75, .09), crack=(.15, .08), scoops=0 if FAST else 30, fine=.006, calm=calm,
             bedtilt=(.05, .08), bedkeep=.3, keep=.3, midgate=-.45, wave=.03, shard=.2)
    P, T = to_mesh(v); vols = R.ao_volumes(v, ground=0, r=(.14, .32, 1.0))
    c = P[T].mean(1); lo, hi = v.lo + v.h * 3.2, v.lo + (v.n - 1) * v.h - v.h * 3.2
    T = T[((c > lo) & (c < hi)).all(1)]; k, inv = np.unique(T, return_inverse=True); P, T = P[k], inv.reshape(-1, 3)
    p, t = decimate(P, T, 30000 if FAST else 78000, eps=.004)
    N = vnormals(p, t)
    C = R.shade_color(p, N, v, vols, 5, base=.86, bands=.22, streaks=.3, tintk=.2, warm=.05, ground=False)
    return dict(P=p, T=t, N=smooth_normals(p, t, 40), UV=region_uv(p, t, 3.0, seed=5), C=C, n=N)


# ------------------------------------------------------------------ tree
def limbs():
    """(points, radii) of trunk, boughs and roots"""
    out = []
    base = np.array([TREE[0], TREE[1], float(floor_z(*TREE)) - .3])
    tr = [base + np.array([.35 * math.sin(t * 3.2), -.55 * t + .2 * math.sin(t * 5), 3.5 * t]) for t in np.linspace(0, 1, 12)]
    out.append((np.array(tr), np.interp(np.linspace(0, 1, 12), [0, .15, .5, 1], [1.12, .84, .66, .72])))
    def grow(p, d, r, L, lvl):
        n = max(5, int(L / .22)); pts, rad = [p], [r]
        for i in range(n):
            d = d + rng.normal(0, .15, 3) + np.array([0, 0, .035 if lvl < 2 else .07 * math.sin(i)]); d /= np.linalg.norm(d)
            q = pts[-1] + d * L / n
            if q[2] > 2.9: d[2] = -abs(d[2]) * .3; q[2] = 2.9
            if math.hypot((q[0] + 1) / 10.4, (q[1] - 75.5) / 9.6) > 1: d[:2] *= -.2
            pts.append(q); rad.append(r * (1 - .72 * (i + 1) / n))
        out.append((np.array(pts), np.array(rad)))
        if lvl == 3: return
        for k in range((4, 3, 3)[lvl]):
            i = int(n * (.42 + .56 * (k + rng.uniform(.1, .9)) / (4, 3, 3)[lvl])); i = min(i, n)
            side = rng.normal(0, 1, 3); side[2] = abs(side[2]) * .5; e = pts[i] - pts[max(0, i - 1)]; e = e / (np.linalg.norm(e) + 1e-6); side -= e * side.dot(e); side /= np.linalg.norm(side)
            grow(pts[i], e * .55 + side * .85, max(.045, rad[i] * .72), L * rng.uniform(.5, .72), lvl + 1)
    for k in range(7):
        a = k * 2 * math.pi / 7 + rng.uniform(-.2, .2); el = rng.uniform(.25, .75)
        grow(np.array(tr[-1]) + np.array([.2 * math.cos(a), .2 * math.sin(a), -.15]), np.array([math.cos(a), math.sin(a), el]), rng.uniform(.34, .46), rng.uniform(3.1, 4.3) * (.8 if math.sin(a) > .3 else 1), 0)
    for k in range(11):                                                                         # roots creep over the ground, some into the pond
        a = k * 2 * math.pi / 11 + rng.uniform(-.2, .2); p = base[:2] + .55 * np.array([math.cos(a), math.sin(a)]); pts = []; L = rng.uniform(2.6, 5.2)
        for i in range(18):
            p = p + L / 18 * np.array([math.cos(a), math.sin(a)]); a += rng.normal(0, .16); z = float(floor_z(p[0], p[1])); pts.append((p[0], p[1], z + .45 * math.exp(-i * .55) + .05 * math.sin(i * 1.3)))
        out.append((np.array(pts), np.linspace(.42, .05, 18)))
    return out


def cave_tree(LB):
    v = Vol((-7.6, 73.6, -6.4), (5.6, 87.2, 3.3), .075 if FAST else .05)
    for pts, rad in LB:
        for a, b, ra, rb in zip(pts[:-1], pts[1:], rad[:-1], rad[1:]):
            c, e = (a + b) / 2, b - a
            if (c < v.lo).any() or (c > v.lo + v.n * v.h).any(): continue
            sl = v.sub(c, np.abs(e) / 2 + max(ra, rb) + .22); X, Y, Z = v.x[sl[0]] - a[0], v.y[:, sl[1]] - a[1], v.z[:, :, sl[2]] - a[2]
            t = np.clip((X * e[0] + Y * e[1] + Z * e[2]) / (e @ e + 1e-9), 0, 1)
            f = np.sqrt((X - t * e[0]) ** 2 + (Y - t * e[1]) ** 2 + (Z - t * e[2]) ** 2) - (ra + (rb - ra) * t)
            v.d[sl] = smin(v.d[sl], f.astype(F4), .04 + .5 * min(ra, .3))
    dx, dy = v.x - TREE[0], v.y - TREE[1]; an = np.arctan2(dy, dx); rr = np.hypot(dx, dy)
    flute = .055 * np.sin(an * 9 + v.z * 1.5 + 1.5 * np.sin(v.z * .9)) * smooth01(1.8, .7, rr) * smooth01(-1.0, -1.8, v.z)
    v.d = v.d + flute.astype(F4) + np.where(np.abs(v.d) < .25, .013 * v.noise((6, 6, 1.6), 3) + .010 * v.noise(4., 4), 0).astype(F4)
    P, T = to_mesh(v); vols = R.ao_volumes(v, ground=0, r=(.08, .2, .6)); p, t = decimate(P, T, 16000 if FAST else 40000, eps=.002); N = vnormals(p, t)
    C = R.shade_color(p, N, v, vols, 9, base=.92, bands=0, streaks=.1, warm=.03, ground=False)
    return dict(P=p, T=t, N=smooth_normals(p, t, 62), UV=region_uv(p, t, 2.2, seed=8), C=C, n=N)


# ------------------------------------------------------------------ crystals, mushrooms, door
def prism(P, T, C, at, d, L, r, col, seed):
    d = d / np.linalg.norm(d); u = np.cross(d, (0.31, .2, .93)); u /= np.linalg.norm(u); w = np.cross(d, u); g = np.random.default_rng(seed); i0 = len(P); a0 = g.uniform(0, 6)
    ring = [(math.cos(a0 + k * math.pi / 3), math.sin(a0 + k * math.pi / 3)) for k in range(6)]; tip = d * L + (u * g.normal(0, .3) + w * g.normal(0, .3)) * r
    for h, s, b in ((-.25, .8, .15), (.30, 1.05, .55), (.78, .92, 1.)):
        for c, e in ring: P.append(at + d * L * h + (u * c + w * e) * r * s); C.append(np.array(col) * b)
    P.append(at + tip); C.append(np.array(col) * 1.35)
    for q in range(2):
        for k in range(6): a, b = i0 + q * 6 + k, i0 + q * 6 + (k + 1) % 6; T += [(a, b, b + 6), (a, b + 6, a + 6)]
    for k in range(6): T.append((i0 + 12 + k, i0 + 12 + (k + 1) % 6, i0 + 18))


CYAN, VIOLET, TEAL = (.25, .85, 1.), (.62, .42, 1.), (.2, 1., .72)
def crystals(bvh):
    P, T, C, lights = [], [], [], []; n = 0
    spots = [((2.2, 58.8, .8), 1), ((2.8, 61.4, 0), -1), ((2.2, 63.6, -1.4), 1), ((.6, 66, -2.4), -1)]
    def cluster(o, d, size, col, k):
        h = bvh.ray_cast(Vector(o), Vector(d).normalized(), 30)
        if h[0] is None: return False
        at, nn = np.array(h[0]), np.array(h[1]); nn = nn if nn @ np.array(d) < 0 else -nn
        for i in range(k):
            t = np.cross(nn, rng.normal(0, 1, 3)); t /= np.linalg.norm(t); off = t * rng.uniform(0, size * .55) * (i > 0); L = size * rng.uniform(.45, 1.) * (1.35 if i == 0 else 1)
            prism(P, T, C, at + off - nn * .06, nn + t * rng.uniform(.1, .75) * (i > 0), L, L * rng.uniform(.10, .16) + .012, np.array(col) * rng.uniform(.8, 1.1), int(rng.integers(1e6)))
        lights.append((at + nn * size * .8, np.array(col), size)); return True
    for (o, s) in spots:
        for q in (s, -s): cluster(o, (q, rng.uniform(-.3, .3), rng.uniform(-.55, .1)), rng.uniform(.28, .42), CYAN if q > 0 else TEAL, 5)
    while n < 24:
        a = rng.uniform(0, 6.283); el = rng.choice([-.35, -.2, -.1, .05, .35, .6]); o = (-1 + 4 * math.cos(a), 75.5 + 4 * math.sin(a), -2)
        if abs(((a - (-math.pi / 2)) + math.pi) % (2 * math.pi) - math.pi) < .32: continue
        n += cluster(o, (math.cos(a), math.sin(a), el), rng.uniform(.6, 1.45) if n % 3 else rng.uniform(1.4, 1.9), (CYAN, TEAL, VIOLET, CYAN)[n % 4], int(rng.integers(5, 10)))
    P, T, C = np.array(P), np.array(T), np.array(C); q = P[T].reshape(-1, 3); t = np.arange(len(q)).reshape(-1, 3); fn = np.cross(q[1::3] - q[::3], q[2::3] - q[::3]); fn /= np.linalg.norm(fn, axis=1)[:, None] + 1e-12
    return dict(P=q, T=t, N=np.repeat(fn, 3, 0).reshape(-1, 3, 3), UV=np.zeros((len(t), 3, 2)), C=C[T].reshape(-1, 3), n=np.repeat(fn, 3, 0)), lights


def shrooms(bvh):
    P, T, C, lights = [], [], [], []; n = 0
    prof = [(.06, 0), (.045, .35), (.05, .72), (.42, .60), (.47, .66), (.36, .88), (.16, 1.0), (0, 1.03)]; tone = [.15, .25, .5, 1., 1.15, .8, .65, .6]
    groups = []
    while len(groups) < 15:
        a, r = rng.uniform(0, 6.283), rng.uniform(.5, .9); x, y = -1 + 12 * r * math.cos(a), 75.5 + 11 * r * math.sin(a)
        if math.hypot(x - POND[0], y - POND[1]) > 5.6 and math.hypot(x - TREE[0], y - TREE[1]) > 1.8: groups.append((x, y))
    for gx, gy in groups:
        top = None
        for i in range(rng.integers(4, 9)):
            x, y = gx + rng.normal(0, .38), gy + rng.normal(0, .38); h = bvh.ray_cast(Vector((x, y, -2.2)), Vector((0, 0, -1)), 6)
            if h[0] is None or abs(h[1][2]) < .55: continue
            s = rng.uniform(.22, .75); lean = rng.normal(0, .12, 2); i0 = len(P); M = 14
            for (rr, z), b in zip(prof, tone):
                for k in range(M): a = k * 2 * math.pi / M; P.append(np.array(h[0]) + s * np.array([rr * math.cos(a) + lean[0] * z, rr * math.sin(a) + lean[1] * z, z * 1.05 - .03])); C.append(np.array((.22, .95, .85)) * b)
            for q in range(len(prof) - 1):
                for k in range(M): a, b = i0 + q * M + k, i0 + q * M + (k + 1) % M; T += [(a, b, b + M), (a, b + M, a + M)]
            top = np.array(h[0]) + (0, 0, s)
        if top is not None: lights.append((top + (0, 0, .15), np.array((.2, .9, .8)), .42))
    P, T, C = np.array(P), np.array(T), np.array(C); _, a = fnormals(P, T); T = T[a > 1e-8]; N = vnormals(P, T)
    return dict(P=P, T=T, N=N[T], UV=np.zeros((len(T), 3, 2)), C=C, n=N), lights


def door():
    """slab that fills the doorway, a butterfly over three spirals carved in it; returns mesh + carving mask"""
    v = Vol((-1.32, -.34, -.75), (1.32, .30, 2.68), .03 if FAST else .017); X, Z = np.meshgrid(v.ax[0], v.ax[2], indexing="ij")
    A = R.arch(X, Z, -.03); f = R.Carve(v.ax[0], v.ax[2]); D = .05
    for o, w in ((-.13, .022), (-.24, .022)): f.cut(np.abs(A - o), w, .034)
    bz = 1.36; ax = np.abs(X); K = 1.55
    fw = R.spline([(a * K, b * K) for a, b in [(.035, .06), (.12, .22), (.30, .36), (.415, .33), (.40, .20), (.33, .07), (.20, .0), (.06, -.01)]])
    hw = R.spline([(a * K, b * K) for a, b in [(.04, -.01), (.20, -.03), (.32, -.06), (.33, -.17), (.25, -.28), (.17, -.36), (.13, -.27), (.06, -.16)]])
    but = np.minimum(R.poly_sdf(fw, ax, Z - bz), R.poly_sdf(hw, ax, Z - bz)); f.depth = np.maximum(f.depth, D * smooth01(.012, -.02, but))
    for s in (-1, 1): f.spiral(s * .36, .36, .27, 2.3, s, -math.pi / 2, .028, .045, [(0, .06)])
    f.line([(x, -.22 + .04 * math.sin(x * 12)) for x in np.linspace(-.8, .8, 50)], .02, .036)
    v.d = cmax(np.abs(v.y) - .20 - .01 * v.noise(1.6, 5), np.broadcast_to(A[:, None, :], v.n) + .008 * v.noise(2., 6), .05).astype(F4)
    dep = np.where(v.y < 0, f.depth[:, None, :], 0); v.d = np.maximum(v.d, np.where(np.abs(v.d) < .12, v.d + dep, v.d)).astype(F4); v.tint = np.where(dep > .012, -1., 0).astype(F4)
    P, T = to_mesh(v); p, t = decimate(P, T, 14000, eps=.0015); N = vnormals(p, t)
    return dict(P=p, T=t, N=smooth_normals(p, t, 34), UV=region_uv(p, t, 3., seed=3), C=R.shade_color(p, N, v, R.ao_volumes(v, ground=0), 3, base=.8, ground=False), n=N), (f.depth / D, v.ax[0], v.ax[2])


# ------------------------------------------------------------------ light
def bake(parts, bvh, cool, warm):
    for q in parts:
        p = q["P"] + q["n"] * .05
        for key, L, amb in (("_COOL", cool, np.array((.012, .030, .040))), ("_WARM", warm, np.array((.05, .036, .018)))):
            out = np.zeros((len(p), 3)) + amb * (.6 + .4 * q["n"][:, 2:3])
            for at, col, pw in L:
                v = at - p; d = np.linalg.norm(v, axis=1); nl = np.clip((q["n"] * v).sum(1) / d * .85 + .15, 0, 1); e = nl * pw / (.35 + d * d) * smooth01(15, 6, d)
                for i in np.nonzero(e > .004)[0]:
                    if d[i] > .5:
                        h = bvh.ray_cast(Vector(p[i]), Vector(v[i] / d[i]), d[i] - .35)
                        if h[0] is not None: e[i] *= .10
                out += e[:, None] * col
            q[key] = np.clip(out, 0, 6)


def stele_mask():
    """height map of the carved front of stele_a, turned into a mask of its grooves"""
    before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "public/models/rocks.glb")); new = [o for o in bpy.data.objects if o not in before]
    st = next(o for o in new if o.name == "stele_a"); P, T = arrays(st.data); M = np.array(st.matrix_world); P = P @ M[:3, :3].T + M[:3, 3]; b = BVHTree.FromPolygons(P.tolist(), T.tolist())
    W, H = 512, 1024; d = np.zeros((H, W))
    for j in range(H):
        for i in range(W):
            h = b.ray_cast(Vector((-1.25 + 2.5 * (i + .5) / W, -3, 5.25 * (j + .5) / H)), Vector((0, 1, 0)), 3.2); d[j, i] = h[0][1] if h[0] is not None else 9
    for o in new: bpy.data.objects.remove(o)
    solid = d < 5; f = np.where(solid, d, 0)
    def box(a, r):
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in (0, 1)], mode="edge"), axis=ax); n = a.shape[ax]; a = (np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, np.arange(n), ax)) / (2 * r + 1)
        return a
    w = solid.astype(float); m = box(f, 16) / np.maximum(box(w, 16), 1e-3); w2 = w * (f < m + .004); m = box(f * w2, 20) / np.maximum(box(w2, 20), 1e-3)      # average of the raised parts only
    edge = smooth01(.80, .999, box(w, 9)); return np.clip((f - m - .010) / .026, 0, 1) * edge


# ------------------------------------------------------------------ build and export
rock = cave_rock(); print("rock", len(rock["T"]), flush=True)
LB = limbs(); tree = cave_tree(LB); print("tree", len(tree["T"]), rock["P"].min(0), rock["P"].max(0), flush=True)
bvh = BVHTree.FromPolygons(rock["P"].tolist(), rock["T"].tolist())
cr, L1 = crystals(bvh); sh, L2 = shrooms(bvh); dr, (mask, mx, mz) = door()
both = BVHTree.FromPolygons(np.concatenate([rock["P"], tree["P"]]).tolist(), np.concatenate([rock["T"], tree["T"] + len(rock["P"])]).tolist())
warm = [(np.array((TREE[0] + a, TREE[1] - .8 + b, c)), np.array((1., .66, .30)), w) for a, b, c, w in ((0, -2.6, .6, 5.), (3.2, -.6, 1., 3.4), (-3.2, -.6, 1., 3.4), (0, -1.6, -3.2, 2.2))] + [(np.array((-1., 72.5, -.8)), np.array((1., .74, .42)), 4.)]
bake([rock, tree], both, [(a, c, .34 * s) for a, c, s in L1 + L2], warm); print("baked", flush=True)

mats = {}
def add(name, mat, q):
    me = mesh_from(q["P"], q["T"], name); uv = me.uv_layers.new(name="UVMap"); uv.data.foreach_set("uv", np.asarray(q["UV"], F4).ravel()); me.polygons.foreach_set("use_smooth", np.ones(len(q["T"]), bool))
    ca = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT"); c = np.ones((len(q["P"]), 4), F4); c[:, :3] = q["C"]; ca.data.foreach_set("color", c.ravel()); me.color_attributes.active_color_index = me.color_attributes.render_color_index = 0
    for k in ("_COOL", "_WARM"):
        if k in q: a = me.attributes.new(k, "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", np.asarray(q[k], F4).ravel())
    me.normals_split_custom_set(np.asarray(q["N"]).reshape(-1, 3).astype(float).tolist())
    if mat not in mats: mats[mat] = bpy.data.materials.new(mat)
    me.materials.append(mats[mat]); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
M = stele_mask(); img = np.zeros((1024, 1024)); img[:, :512] = M
xs, zs = np.linspace(-1.2, 1.2, 512), np.linspace(-.6, 2.55, 1024); ix = np.clip(np.searchsorted(mx, xs), 0, len(mx) - 1); iz = np.clip(np.searchsorted(mz, zs), 0, len(mz) - 1); img[:, 512:] = np.clip(mask[np.ix_(ix, iz)].T, 0, 1)
im = bpy.data.images.new("runes", 1024, 1024); px = np.ones((1024, 1024, 4), F4); px[..., :3] = img[..., None]; im.colorspace_settings.name = "Non-Color"; im.pixels.foreach_set(px.ravel()); im.filepath_raw = os.path.join(ROOT, "public/textures/runes.jpg"); im.file_format = "JPEG"; im.save()
for lod in (0, 1):
    z = np.load(os.path.join(CACHE, f"cliff_b.{lod}.npz")); add("cliff_b" + ("_lod1" if lod else ""), "cave_cliff", {k: z["0_" + k] for k in ("P", "T", "N", "UV", "C")})
add("cave_rock", "cave_rock", rock); add("cave_tree", "cave_bark", tree); add("cave_crystals", "cave_crystal", cr); add("cave_shrooms", "cave_shroom", sh); add("cave_door", "cave_door", dr)
OUT = os.path.join(ROOT, "public/models/cave.glb")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True, export_apply=False, export_vertex_color="ACTIVE", export_all_vertex_colors=False, export_attributes=True, export_normals=True, export_texcoords=True, export_cameras=False, export_lights=False)
bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "cave.blend"), compress=True)
print("CAVE OK %.2f MB" % (os.path.getsize(OUT) / 1048576), "crystal lights", len(L1), "shroom", len(L2), "door", len(dr["T"]))
