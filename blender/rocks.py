"""Rocks and shrine props -> public/models/rocks.glb + blender/rocks.blend   (quality pass v2: voxel sculpts + LODs)
Run: Blender -b --factory-startup -P blender/rocks.py                       everything
     ... -- only=rock_boulder_a,cairn_a                                     rebuild some assets in the cache, no export
     ... -- export [out=/path/tmp.glb]                                      assemble the cache into a GLB
Sculpts are cached as .npz in $ROCKS_CACHE (default: temp dir). Blender space: Z up, front = -Y (glTF +Z)."""
import bpy, math, os, sys, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import rocks_tex as RT
from rocks_sdf import *

ROOT = os.path.dirname(HERE)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OPT = dict(a.split("=", 1) for a in ARGS if "=" in a)
OUT = OPT.get("out", os.path.join(ROOT, "public", "models", "rocks.glb"))
CACHE = os.environ.get("ROCKS_CACHE") or os.path.join(tempfile.gettempdir(), "sylvaile_rocks_cache")
os.makedirs(CACHE, exist_ok=True)
TILE = 3.0            # world units per 2048 texture tile (683 px / unit)
TILE_CLIFF = 4.0
BUDGET = {"rock_boulder": (14000, 2400, 600), "rock_slab": (10000, 2000, 500), "rock_small": (2000, 300),
          "cairn": (18000, 3000), "stele": (18000, 3000), "lantern": (23600, 3900), "cliff": (36000, 8000),
          "pebbles": (3000, 500)}


def budget(name):
    return next(v for k, v in BUDGET.items() if name.startswith(k))


# --------------------------------------------------------------------------- shapes
def rotm(rx, ry, rz):
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def block(size, rng, center=(0, 0, 0), rot=(0, 0, 0), ncut=7, depth=(0.70, 0.93), jit=0.10, top=None):
    """planes of a broken stone block: leaning box faces plus big corner / edge fractures.
    top: explicit list of (normal, height at centre) replacing the box top"""
    h = np.array(size) / 2
    pl = []
    for ax in range(3):
        for s in (-1, 1):
            if ax == 2 and s == 1 and top:
                continue
            n = np.zeros(3)
            n[ax] = s
            n += rng.uniform(-jit, jit, 3) * (0.35 if ax == 2 else 1)
            n /= np.linalg.norm(n)
            pl.append((n, h[ax] * abs(n[ax]) * rng.uniform(0.94, 1.0)))
    for i in range(ncut):
        while True:
            s = rng.integers(-1, 2, 3)
            if abs(s).sum() >= 2 and not (s[2] < 0 and rng.random() < .7):
                break
        n = s / h * rng.uniform(.55, 1.5, 3)
        n = n / np.linalg.norm(n)
        sup = (abs(n) * h).sum()
        pl.append((n, sup * rng.uniform(*depth)))
    M = rotm(*rot)
    c = np.array(center, float)
    out = [(M @ n, d + (M @ n) @ c) for n, d in pl]
    for n, z in (top or []):
        n = np.array(n, float) / np.linalg.norm(n)
        out.append((n, n @ np.array([c[0], c[1], z])))
    return dict(planes=out, center=c, radius=np.full(3, np.linalg.norm(h) + 0.12))


def ellipsoid(v, c, r, rot=(0, 0, 0), p=2.4, wob=0.06, seed=0, flats=(), wf=1.3):
    """water-worn stone: super-ellipsoid, low frequency wobble, soft flats. returns slices, sdf-ish"""
    r = np.array(r, float)
    sl = v.sub(c, np.full(3, r.max() * 1.25 + .1))
    M = rotm(*rot)
    q = [v.x[sl[0]] - c[0], v.y[:, sl[1]] - c[1], v.z[:, :, sl[2]] - c[2]]
    l = [(M[0, k] * q[0] + M[1, k] * q[1] + M[2, k] * q[2]) / r[k] for k in range(3)]
    k = (abs(l[0]) ** p + abs(l[1]) ** p + abs(l[2]) ** p) ** (1 / p)
    f = (k - 1) * r.min()
    f = f + wob * r.min() * v.noise(wf / r.mean(), seed + 11, sl=sl)
    for n, d in flats:                                    # n in stone space, d as a fraction of the radius
        n = np.array(n, float) / np.linalg.norm(n)
        g = (n[0] * l[0] + n[1] * l[1] + n[2] * l[2] - d) * r.min()
        f = -smin(-f, -g, .22 * r.min())
    return sl, f.astype(F4)


def base_plane(v, z):
    v.d = np.maximum(v.d, z - v.z)


def detail(v, seed, big=(1.45, .12, .06), mid=(.50, .035, .08), chip=(.15, .035), bed=(.9, .03), crack=(.12, .045),
           scoops=0, fine=.0025, calm=None, bedtilt=(.28, .10), bedkeep=.22, keep=.28, wave=.010, midgate=-.75, aniso=(1, 1, 1.15), flake=1.0, shard=.27):
    """geology on top of the block-out: joints -> bedding -> secondary breaks -> chipped arrises -> flakes"""
    ed_r = max(chip[0] * 1.0, v.h * 2.5)
    convex = v.blur(v.blur(v.occ(), ed_r), ed_r)           # <.5 on edges
    idx, P = v.band(-.42 if v.h > .03 else -.30, .10)
    P = P.astype(F4)
    ed = np.clip((.46 - convex[idx]) * 6, 0, 1)
    quiet = calm(P) if calm else np.zeros(len(P), F4)      # 1 = leave alone (landing pad)
    act = 1 - .92 * quiet
    disp = wave * pnoise(P, 1.1, seed + 3) * (1 - .7 * quiet)
    d1, i1 = fracture(P, big[0], big[1], big[2], crack[0], crack[1], seed + 1, keep=keep, aniso=aniso)
    disp += d1 * act
    tint = (hash01(i1, 31) - .5) * .9
    if bed:
        d2, k2, _ = strata(P, bed[0], bed[1], crack[0] * .75, crack[1] * .8, seed + 2, tilt=bedtilt, keep=bedkeep)
        disp += d2 * act
        tint += (hash01(k2, 32) - .5) * 1.1
    gate = smooth01(-.35, .55, pnoise(P, .75, seed + 5) + midgate + ed * .8)
    d3, i3 = fracture(P, mid[0], mid[1], mid[2], crack[0] * .32, crack[1] * .55, seed + 6, keep=.35, aniso=(1, 1, 1.5))
    disp += d3 * act * gate
    tint += (hash01(i3, 33) - .5) * .45 * gate
    # chipped arrises: small cells bite only where the form is convex
    gate2 = ed * smooth01(-.5, .5, pnoise(P, 1.7, seed + 9))
    d4, i4 = fracture(P, chip[0], chip[1], .35, 0, .02, seed + 10, warp=.2)
    disp += np.maximum(d4, 0) * gate2 * (1 - .5 * quiet)
    # spalled flakes: thin shells missing from the faces, crisp outline
    fl = pnoise(P, (1.15, 1.15, .8), seed + 14) + .35 * pnoise(P, 3.4, seed + 15)
    disp += (.022 * smooth01(.62, .70, fl) + .018 * smooth01(1.15, 1.22, fl)) * act * flake
    if fine:
        disp += fine * pnoise(P, 9., seed + 20) + fine * .7 * pnoise(P, 19., seed + 21)
    v.d[idx] += disp.astype(F4)
    rng = np.random.default_rng(seed + 77)
    if scoops:                                             # planar bites on the arrises: flat broken facets, crisp rims
        cand = np.nonzero((np.abs(v.d[idx]) < v.h) & (ed > .25) & (P[:, 2] > .12) & (quiet < .1))[0]
        k = v.h * 3
        for j in rng.choice(cand, min(scoops, len(cand)), replace=False):
            p = P[j].astype(float)
            q = np.concatenate([p + np.eye(3) * k, p - np.eye(3) * k])
            g = v.sample(convex, q)
            n = -(g[:3] - g[3:])
            n = n / (np.linalg.norm(n) + 1e-9) + rng.normal(0, .28, 3)
            n /= np.linalg.norm(n)
            R = chip[0] * rng.uniform(1.4, 4.0)
            dep = R * rng.uniform(.08, .20)
            c = p + n * R * .25
            sl = v.sub(c, np.full(3, R + .05))
            x, y, z = v.x[sl[0]] - p[0], v.y[:, sl[1]] - p[1], v.z[:, :, sl[2]] - p[2]
            pl = n[0] * x + n[1] * y + n[2] * z + dep + .006 * v.noise(5., seed + int(j) % 97, sl=sl)
            s = R - np.sqrt((x - n[0] * R * .25) ** 2 + (y - n[1] * R * .25) ** 2 + (z - n[2] * R * .25) ** 2)
            v.d[sl] = np.maximum(v.d[sl], np.minimum(pl, v.d[sl] + dep * 1.15 * np.clip(s / (R * .45), 0, 1)))
    if shard:                                              # no paper-thin shards
        thin = v.blur(v.blur(v.occ(), v.h * 1.5), v.h * 1.5)
        v.d = np.maximum(v.d, (shard - thin) * v.h * 8)
    v.tint[idx] = tint


# --------------------------------------------------------------------------- finishing
def ao_volumes(v, ground=.55, r=(.055, .17, .55)):
    o = v.occ()
    if ground:
        o = np.maximum(o, ground * (v.z < 0))
    out = []
    for x in r:
        x = max(x, v.h * 1.5)
        out.append(v.blur(v.blur(o, x * .6), x * .6))
    return out


def shade_color(P, n, v, vols, seed, base=.80, warm=.05, bands=.10, streaks=.11, wear=.26, tintk=.11, ground=True, aok=1.0):
    """COLOR_0: AO, cavity dirt, bright worn edges, layer / fragment tone, wash streaks"""
    cav, edge, ao = [v.sample(a, P + n * v.h * .3) for a in vols]
    c = np.clip((cav - .5) / .38, 0, 1)
    a = np.clip((ao - .46) / .46, 0, 1) * aok
    e = np.clip((.47 - edge) / .20, 0, 1) * .75 + np.clip((.46 - cav) / .22, 0, 1) * .45
    val = base * (1 - .58 * a) * (1 - .52 * c) * (1 + wear * np.clip(e, 0, 1) * (1 - a))
    t = v.sample(v.tint, P - n * v.h)
    val *= 1 + tintk * np.clip(t, -1, 1)
    big = pnoise(P, .5, seed + 60)
    s = np.sin(P[:, 2] * 4.1 + 1.6 * pnoise(P, .6, seed + 61)) * .5 + pnoise(P, (.35, .35, 3.2), seed + 62) * .5
    val *= 1 + bands * .5 * np.clip(s, -1.4, 1.4) * np.clip(1.2 - abs(n[:, 2]), 0, 1)
    st = smooth01(.45, 1.35, pnoise(P, (4.2, 4.2, .38), seed + 63)) * np.clip(1.15 - 1.3 * np.abs(n[:, 2]), 0, 1)
    val *= 1 - streaks * st
    val *= 1 - .22 * np.clip(-n[:, 2] - .1, 0, 1)
    w = np.clip(.65 * big + .6 * t, -1.3, 1.3) * warm
    if ground:
        val *= .80 + .20 * smooth01(0, .55, P[:, 2])
    rgb = np.stack([val * (1 + w), val, val * (1 - 1.15 * w)], 1)
    rgb[:, 1] *= 1 + .015 * st
    return np.clip(rgb, .10, 1.0)


def save(name, lod, parts):
    """parts: list of dict(mat, P, T, N, UV, C)"""
    np.savez_compressed(os.path.join(CACHE, f"{name}.{lod}.npz"),
                        **{f"{i}_{k}": np.asarray(a) for i, p in enumerate(parts) for k, a in p.items()})
    P = np.concatenate([p["P"] for p in parts])
    print("  %-16s lod%d tris %6d  %s .. %s" % (name, lod, sum(len(p["T"]) for p in parts),
                                                np.round(P.min(0), 2), np.round(P.max(0), 2)), flush=True)


def coarse(v, r):
    """closed, half resolution copy for the far LODs (narrow cracks filled so the silhouette can collapse cleanly)"""
    c = Vol(v.lo, v.lo, v.h * 2)
    B = r * 2.5
    d = v.blur(v.blur(np.clip(v.d, -B, B), r * .6), r * .6) + r * .06
    d = d[::2, ::2, ::2]
    c.n = np.array(d.shape)
    c.d = d
    return c


def finish(name, v, seed, tile=TILE, xform=None, sharp=38, col=None, extra=None, mat="rock_stone", vols=None, far=None, split=None):
    P, T = to_mesh(v)
    vols = vols or ao_volumes(v)
    print("  hi", len(T), end=" ", flush=True)
    for lod, b in enumerate(budget(name)):
        if lod and far:
            v = far
            P, T = to_mesh(v)
            vols = ao_volumes(v)
        elif lod and lod == len(budget(name)) - 1:
            P, T = to_mesh(coarse(v, v.h * 1.6))
        p, t = decimate(P, T, b, eps=min(.003, v.h * .12))
        n = vnormals(p, t)
        C = shade_color(p, n, v, vols, seed, **(col or {}))
        uv = region_uv(p, t, tile, seed=seed)
        N = smooth_normals(p, t, sharp + 8 * lod)
        pieces = split(p, t, N, uv) if lod and split else None
        if xform is not None:
            p = p @ xform[:3, :3].T + xform[:3, 3]
            N = N @ xform[:3, :3].T
        r = dict(mat=mat, P=p, T=t, N=N, UV=uv, C=C)
        parts = [r]
        if pieces:
            parts = []
            for mn, m, u in pieces:
                k, inv = np.unique(t[m], return_inverse=True)
                parts.append(dict(mat=mn, P=p[k], T=inv.reshape(-1, 3), N=N[m], UV=u[m], C=C[k]))
        save(name, lod, parts + (extra(lod) if extra else []))


# --------------------------------------------------------------------------- boulders, slabs, small rocks
def sculpt_rock(name, lo, hi, h, blocks, seed, rubble=(), pad=None, sink=-.15, seam=.03, cham=.055, rough=.010, **kw):
    v = Vol(np.array(lo) - .08, np.array(hi) + .08, h)
    for i, b in enumerate(blocks):
        v.add(v.poly(b["planes"], b.get("cham", cham), rough, seed * 31 + i, b["center"], b["radius"]), seam)
    calm = None
    if pad:
        x, y, z, r = pad
        calm = lambda P: smooth01(r * 1.5, r * .8, np.hypot(P[:, 0] - x, P[:, 1] - y)) * smooth01(z - .6, z - .25, P[:, 2])
    detail(v, seed, calm=calm, **kw)
    for i, b in enumerate(rubble):
        w = v.poly(b["planes"], .035, .012, seed * 57 + i, b["center"], b["radius"], rfreq=4.)
        n = v.noise(5., seed + i, sl=w[0]) * .008
        v.add((w[0], w[1] + n), .02)
    base_plane(v, sink)
    finish(name, v, seed)


def rubble_ring(rng, spots):
    """broken pieces leaning at the foot: (x, y, size)"""
    return [block((s * rng.uniform(1.0, 1.5), s * rng.uniform(.8, 1.1), s * rng.uniform(.6, .85)), rng, (x, y, s * .16),
                  tuple(rng.uniform(-.35, .35, 2)) + (rng.uniform(0, 3),), 7, (.66, .9)) for x, y, s in spots]


def rock_boulder_a():
    r = np.random.default_rng(101)
    sculpt_rock("rock_boulder_a", (-2.5, -1.6, -.2), (2.5, 1.6, 3.05), .021, [
        block((3.25, 2.7, 3.1), r, (-.15, .05, 1.35), (.03, -.05, .22), 13, (.70, .92), .16,
              top=[((.02, -.03, 1), 2.90), ((.55, .10, 1), 3.52), ((-.35, .5, 1), 3.45)]),
        block((1.9, 1.7, 1.75), r, (1.42, -.55, .62), (.12, .22, -.4), 7, (.70, .9)),
        block((1.3, 1.5, 1.15), r, (-1.75, -.45, .38), (.05, -.25, .5), 6, (.70, .9)),
        block((1.5, .8, 2.0), r, (.55, -1.05, .8), (.10, .05, .12), 6, (.72, .9)),
    ], 1, rubble_ring(r, [(-.75, -1.38, .5), (-1.15, -1.25, .3), (2.1, .55, .55), (1.95, -1.25, .34), (-2.1, .45, .42), (.2, -1.45, .26)]),
        pad=(0, 0, 2.9, .75), scoops=9)


def rock_boulder_b():
    r = np.random.default_rng(202)
    sculpt_rock("rock_boulder_b", (-2.1, -1.6, -.2), (2.1, 1.6, 4.62), .0225, [
        block((2.3, 1.95, 4.7), r, (.18, 0, 2.05), (.04, .10, -.2), 8, (.70, .88), .14,
              top=[((-.04, .02, 1), 4.12), ((-.5, -.12, 1), 4.62)]),
        block((1.05, 1.5, 4.9), r, (.95, .12, 2.1), (.02, .10, -.1), 6, (.74, .9)),
        block((1.7, 2.0, 2.7), r, (-1.02, .15, 1.0), (-.05, -.1, .35), 7, (.72, .9)),
        block((1.2, 1.1, 1.6), r, (-.45, -.95, .6), (.14, .05, .2), 6, (.70, .9)),
        block((1.2, 1.25, 1.25), r, (1.15, -.75, .4), (.2, .1, .6), 6, (.70, .9)),
    ], 2, rubble_ring(r, [(-1.35, -1.1, .5), (.35, -1.35, .36), (1.75, .5, .42), (-1.8, .75, .36), (-.7, -1.42, .22)]),
        pad=(.05, 0, 4.1, .62), scoops=9, big=(1.05, .085, .16), aniso=(1.15, 1.15, .62), bed=(1.1, .03))


def rock_boulder_c():
    r = np.random.default_rng(303)
    sculpt_rock("rock_boulder_c", (-2.85, -1.85, -.35), (2.85, 1.85, 2.5), .0225, [
        block((2.6, 3.1, 2.7), r, (-1.38, 0, .95), (.02, -.17, .12), 13, (.70, .92), .15),
        block((2.4, 2.7, 2.05), r, (1.42, .12, .62), (-.03, .16, -.22), 12, (.70, .92), .15),
        block((1.0, 2.0, 1.2), r, (.12, .35, .45), (.1, .1, .1), 6, (.75, .92)),
        block((1.3, .9, 1.1), r, (-1.0, -1.35, .35), (.2, -.05, .1), 6, (.70, .9)),
    ], 3, rubble_ring(r, [(.15, -1.2, .6), (.55, -1.5, .36), (-.2, -1.55, .28), (2.3, -1.05, .5), (-2.45, -1.0, .42), (.2, 1.5, .5)]),
        sink=-.3, scoops=9, bedtilt=(.22, .04), bed=(.6, .045))


def rock_boulder_d():
    r = np.random.default_rng(404)
    sculpt_rock("rock_boulder_d", (-2.1, -1.6, -.2), (2.1, 1.6, 3.4), .021, [
        block((2.5, 2.3, 2.2), r, (.1, .05, .7), (.05, .08, .5), 11, (.72, .9), .15),
        block((3.7, 2.9, 1.65), r, (-.12, -.05, 2.25), (-.06, .09, -.1), 12, (.71, .92), .15,
              top=[((-.06, .04, 1), 3.08), ((.45, -.2, 1), 3.40)]),
        block((1.2, 1.4, 1.5), r, (1.35, .3, .4), (.1, -.3, .2), 6, (.70, .9)),
        block((1.0, .9, .9), r, (-1.25, -.6, .25), (.2, .1, .7), 6, (.70, .9)),
    ], 4, rubble_ring(r, [(.75, -1.2, .48), (.25, -1.4, .30), (-1.7, .5, .45), (1.75, -.65, .34)]),
        scoops=9, bed=(.45, .05), bedtilt=(-.08, .05), bedkeep=.4)


def rock_slab_a():
    r = np.random.default_rng(505)
    sculpt_rock("rock_slab_a", (-3.15, -2.3, -.25), (3.15, 2.3, 1.3), .021, [
        block((5.4, 3.8, 1.25), r, (0, 0, .42), (.03, -.05, .1), 7, (.80, .95), top=[((-.02, .03, 1), 1.0), ((.2, -.16, 1), 1.22)]),
        block((2.5, 2.2, .95), r, (1.75, 1.05, .2), (-.05, .08, -.5), 6, (.74, .92)),
        block((1.7, 1.4, .8), r, (-2.25, -1.3, .1), (.1, -.1, .4), 6, (.72, .92)),
        block((2.2, 1.0, .55), r, (.6, -1.75, .1), (.12, .02, .08), 6, (.72, .92)),
    ], 5, rubble_ring(r, [(-.9, -1.95, .42), (-1.3, -2.05, .25), (2.55, -.95, .45), (2.75, -.5, .26), (-2.75, .5, .4)]),
        sink=-.2, big=(1.15, .055, .055), mid=(.42, .022, .09), bed=(.20, .085), bedtilt=(.05, -.03), bedkeep=.55, scoops=40,
        crack=(.12, .045), aniso=(1, 1, .5), wave=.014)


def rock_slab_b():
    r = np.random.default_rng(606)
    sculpt_rock("rock_slab_b", (-2.4, -1.92, -.22), (2.4, 1.92, 1.8), .019, [
        block((4.4, 3.4, 1.0), r, (.05, 0, .3), (0, .02, -.15), 7, (.80, .95), top=[((.03, .02, 1), .74)]),
        block((3.3, 2.6, .8), r, (-.45, .25, .95), (.02, -.03, .2), 7, (.76, .94), top=[((-.03, -.02, 1), 1.26)]),
        block((2.4, 2.1, .7), r, (-.7, .3, 1.42), (-.02, .02, -.12), 6, (.78, .95), top=[((.02, .02, 1), 1.62)]),
    ], 6, rubble_ring(r, [(1.6, -1.1, .42), (1.25, -1.35, .26), (-1.95, -1.15, .42), (1.95, .75, .32)]),
        sink=-.18, big=(1.0, .05, .05), mid=(.38, .022, .09), bed=(.17, .075), bedtilt=(.03, .03), bedkeep=.6, scoops=40,
        crack=(.11, .04), aniso=(1, 1, .5), wave=.012)


def small(name, seed, lo, hi, parts):
    r = np.random.default_rng(seed)
    v = Vol(np.array(lo) - .05, np.array(hi) + .05, .0105)
    for i, (s, c, ro) in enumerate(parts):
        b = block(s, r, c, ro, 8, (.68, .90), .16)
        v.add(v.poly(b["planes"], .035, .012, seed + i, b["center"], b["radius"], rfreq=3.5), .012)
    detail(v, seed, big=(.46, .030, .10), mid=(.20, .010, .10), chip=(.07, .012), bed=(.22, .010), crack=(.022, .022), scoops=9,
           fine=.0012, wave=.008, flake=.4)
    base_plane(v, -.06)
    finish(name, v, seed, tile=TILE * .8, col=dict(ground=False))


def rock_small_a():
    small("rock_small_a", 707, (-.72, -.54, -.08), (.72, .54, .78), [((1.25, 1.0, .85), (-.05, 0, .28), (.05, .1, .3)), ((.6, .5, .4), (.45, -.25, .1), (.2, .1, .8))])


def rock_small_b():
    small("rock_small_b", 808, (-.5, -.4, -.08), (.5, .4, 1.1), [((.75, .68, 1.2), (.02, 0, .42), (.08, .2, -.4)), ((.45, .5, .5), (-.22, -.08, .12), (.1, -.2, .3))])


def rock_small_c():
    small("rock_small_c", 909, (-.7, -.48, -.08), (.7, .48, .56), [((.95, .8, .58), (-.2, 0, .17), (0, -.1, .2)), ((.55, .5, .42), (.42, -.13, .12), (.1, .15, .8)), ((.3, .3, .24), (.1, -.36, .05), (.3, .1, .5))])


# --------------------------------------------------------------------------- river stones: cairn + pebbles share one baked atlas
ATLAS = 2048
CAIRN = [   # rx ry rz  x y  tilt xyz  power  flats                                 (stacked bottom to top)
    (.86, .74, .50, .00, .00, .03, -.05, .3, 2.9, [((.2, -1, .3), .86), ((0, 0, 1), .84)]),
    (.70, .62, .42, .10, -.04, -.06, .08, 1.2, 2.3, [((1, .3, .2), .84), ((0, .1, 1), .88)]),
    (.60, .50, .40, -.09, .04, .07, -.10, 2.4, 2.7, [((-.6, -.8, .5), .80), ((0, 0, 1), .86)]),
    (.48, .43, .28, .07, .00, -.05, .12, .7, 2.2, [((0, 0, 1), .88)]),
    (.36, .32, .28, -.03, -.02, .08, -.07, 2.0, 2.6, [((.7, -.7, .2), .82), ((0, 0, 1), .9)]),
    (.22, .19, .28, .02, .01, .03, .09, .4, 2.0, [((.6, -.5, .3), .84)]),
]
FOOT = [(.36, .27, .21, 1.02, -.34, .1, .12, .5, 2.3), (.25, .21, .16, -.93, -.50, -.1, .1, 1.7, 2.5), (.30, .24, .2, -.80, .52, .1, -.12, 2.6, 2.3),
        (.19, .15, .12, .62, -.72, .12, 0, .9, 2.2), (.15, .12, .10, -.50, -.80, 0, .15, .2, 2.4)]


def surf_volume(fn, c, r, h):
    """one stone in its own small volume"""
    R = np.array(r)
    v = Vol(np.array(c) - R * 1.0, np.array(c) + R * 1.0, h)
    v.d = fn(v)
    return v


def lay_stones():
    """drop every stone on the previous one, then fit its underside to it: true contact, no overlap"""
    h = .0145
    W = Vol((-1.35, -1.1, -.2), (1.45, 1.05, 3.75), h)
    stones = []

    def field(S, z, seed):
        rx, ry, rz, x, y, tx, ty, tz, p = S[:9]
        return ellipsoid(W, (x, y, z), (rx, ry, rz), (tx, ty, tz), p, .085, seed, S[9] if len(S) > 9 else (), 1.15)

    top = np.full(W.n[:2], -9.0)
    top0 = None
    for i, S in enumerate(CAIRN):
        z = S[2] - .13
        if i:
            sl, f = field(S, 2.0, 20 + i)
            ins = f < 0
            zz = W.ax[2][sl[2]]
            bot = np.where(ins.any(2), zz[ins.argmax(2)], 99.0)
            gap = (bot - top[sl[0], sl[1]]).min()
            z = 2.0 - gap - .055                                  # settle, the overlap is carved away below
        sl, f = field(S, z, 20 + i)
        f = f + .004 * W.noise(6., i, sl=sl) + .010 * np.maximum(W.noise(2.6, i + 3, sl=sl) - 1.0, 0)
        if i:
            f = np.maximum(f, .003 - W.d[sl])
        stones.append((i, sl, f, np.array([S[3], S[4], z]), np.array(S[:3])))
        W.d[sl] = np.minimum(W.d[sl], f)
        ins = f < 0
        zz = W.ax[2][sl[2]]
        hi = np.where(ins.any(2), zz[::-1][ins[:, :, ::-1].argmax(2)], -9.0)
        top[sl[0], sl[1]] = np.maximum(top[sl[0], sl[1]], hi)
    for j, S in enumerate(FOOT):
        z = S[2] * .52
        sl, f = field(S, z, 40 + j)
        f = np.maximum(f + .003 * W.noise(7., j, sl=sl), .003 - W.d[sl])
        stones.append((len(CAIRN) + j, sl, f, np.array([S[3], S[4], z]), np.array(S[:3])))
        W.d[sl] = np.minimum(W.d[sl], f)
    return W, stones


def pebble_specs():
    r = np.random.default_rng(66)
    out = []
    tries = 0
    while len(out) < 27 and tries < 9000:
        tries += 1
        s = [.15, .115, .085, .06][min(3, len(out) // 5)] * r.uniform(.85, 1.15)
        a, d = r.uniform(0, 6.28), .60 * math.sqrt(r.uniform(0, 1))
        x, y = d * math.cos(a), d * math.sin(a)
        if d + s > .66 or any(math.hypot(x - q[3], y - q[4]) < (s + max(q[0], q[1])) * .93 for q in out):
            continue
        out.append((s, s * r.uniform(.68, .95), s * r.uniform(.5, .72), x, y, r.uniform(-.25, .25), r.uniform(-.25, .25), r.uniform(0, 6), r.uniform(2.0, 2.8)))
    return out


def pack_discs(rad, n, pad=5):
    """shelf-pack squares around discs; returns centres and scale (px per unit radius)"""
    o = np.argsort(-np.array(rad))
    lo, hi = 1.0, 5000.0
    best = None
    for _ in range(40):
        s = (lo + hi) / 2
        x = y = 0
        row = 0
        pos = {}
        ok = True
        for i in o:
            w = 2 * rad[i] * s + 2 * pad
            if x + w > n:
                x, y, row = 0, y + row, 0
            if y + w > n or w > n:
                ok = False
                break
            pos[i] = (x + w / 2, y + w / 2)
            x += w
            row = max(row, w)
        if ok:
            best, lo = (pos, s), s
        else:
            hi = s
    return best


RMAX = 1.75           # Lambert radius kept per half: overlaps 30 degrees past the equator


def disc_uv(P, T, c, r, islands, half_only=False):
    """analytic unwrap (same for every LOD): Lambert azimuthal projection of the direction from the stone centre"""
    q = (P - c) / r
    q /= np.linalg.norm(q, axis=1)[:, None]
    up = q[T].mean(1)[:, 2] >= (-2 if half_only else 0)
    uv = np.zeros((len(T), 3, 2))
    for s, isl in ((1, islands[0]), (-1, islands[-1])):
        m = up if s == 1 else ~up
        if not m.any():
            continue
        k = q[T[m]]
        z = np.clip(k[..., 2] * s, -.98, 1)
        f = np.sqrt(2 / (1 + z))
        rr = np.minimum(1, (RMAX + .04) / np.maximum(np.hypot(k[..., 0] * f, k[..., 1] * f), 1e-6))
        uv[m, :, 0] = (isl[0] + k[..., 0] * f * rr * isl[2]) / ATLAS
        uv[m, :, 1] = (isl[1] + s * k[..., 1] * f * rr * isl[2]) / ATLAS
    return uv


STONE_TINT = [(.60, .605, .60), (.665, .63, .575), (.52, .545, .555), (.68, .665, .635), (.585, .555, .51), (.62, .635, .64),
              (.56, .575, .565), (.67, .64, .60), (.53, .54, .55), (.64, .60, .54), (.60, .61, .59)]


def stone_paint(P, sid, seed, scale=1.0):
    """3D procedural river stone at world points: colour (sRGB), height (units), roughness"""
    r = np.random.default_rng(seed * 7 + 5)
    P = P * scale                                                # pebbles: finer pattern
    W = P + .0055 * np.stack([pnoise(P, 45., seed + 90 + k) for k in range(3)], -1)
    base = np.array(STONE_TINT[sid % len(STONE_TINT)]) * r.uniform(.95, 1.05)
    big = pnoise(P, 2.2, seed)
    mid = pnoise(P, 7.0, seed + 1)
    f1 = pnoise(P, 34.0, seed + 2)
    f2 = pnoise(P, 95.0, seed + 3)
    f3 = pnoise(P, 190.0, seed + 4)
    col = base[None] * (1 + .05 * big + .045 * mid + .035 * f1 + .035 * f2 + .03 * f3)[:, None]
    col = col * (1 + np.array([.03, 0, -.045])[None] * np.clip(big + .4 * mid, -1.5, 1.5)[:, None])
    h = .0022 * mid + .0010 * f1 + .00050 * f2 + .00022 * f3
    # metamorphic banding on some stones
    n = r.normal(size=3)
    n /= np.linalg.norm(n)
    s = P @ n + .035 * big + .012 * mid
    if sid % 3 == 0:
        b = np.sin(s * 46) * .6 + np.sin(s * 101 + 1) * .4
        col *= (1 + .085 * np.clip(b * 1.6, -1, 1))[:, None]
        h += .0007 * b
    # dark / light mineral specks
    sp = pnoise(W, 60.0, seed + 7) + .3 * pnoise(W, 130., seed + 9)
    m = smooth01(1.75, 2.1, sp)
    col = col * (1 - .30 * m[:, None])
    m = smooth01(1.7, 2.0, pnoise(W, 48.0, seed + 8) + .3 * pnoise(W, 110., seed + 10))
    col = col + (np.array([.76, .75, .72]) - col) * (.40 * m)[:, None]
    # quartz veins: sheets through the stone, pinching and swelling, standing slightly proud
    rough = .80 + .04 * mid
    R = np.abs(P - P.mean(0)).max()
    for k in range(int(r.integers(1, 4)) if scale == 1 else int(r.random() < .45)):
        a = r.normal(size=3)
        a /= np.linalg.norm(a)
        w = P @ a - P.mean(0) @ a - r.uniform(-.45, .45) * R + .05 * R * pnoise(P, 1.6 / R, seed + 20 + k) + .006 * f1 + .010 * mid
        wd = R * r.uniform(.010, .034) * np.clip(.75 + .55 * pnoise(P, 2.2 / R, seed + 30 + k), .0, 2)
        d = np.abs(w)
        v = smooth01(wd + .0035, wd, d)
        q = np.array([.80, .79, .765]) * (1 + .03 * f1 - .05 * smooth01(.6, 1.4, f2))[:, None]
        rim = smooth01(wd + .016, wd + .003, d) * (1 - v)
        col = col * (1 - .20 * rim[:, None])
        col = col + (q - col) * (.92 * v)[:, None]
        h = h + .0030 * v * (1 + .3 * f1) - .0012 * rim
        rough = rough - .22 * v
    # hairline crack + pits
    a = r.normal(size=3)
    a /= np.linalg.norm(a)
    w = np.abs(P @ a - P.mean(0) @ a - .3 * R + .04 * pnoise(P, 4., seed + 41) + .012 * pnoise(P, 16., seed + 42))
    g = smooth01(.0045, .0008, w) * smooth01(.0, .8, pnoise(P, 2.2, seed + 43))
    col *= (1 - .55 * g)[:, None]
    h -= .004 * g
    pt = smooth01(1.35, 1.75, pnoise(P, 26., seed + 44)) * smooth01(-.2, .9, pnoise(P, 3., seed + 45))
    col *= (1 - .25 * pt)[:, None]
    h -= .0035 * pt
    # a little crisp lichen
    lf = pnoise(P, 5.5, seed + 50) + .30 * f1 + .16 * pnoise(P, 15., seed + 51)
    l = smooth01(1.95, 2.0, lf)
    lc = np.array([(.66, .69, .61), (.73, .73, .70)][sid % 2])
    col = col * (1 - .22 * (smooth01(1.86, 1.95, lf) * (1 - l)))[:, None]
    col = col + (lc * (1 + .05 * f2 + .10 * smooth01(2.25, 1.98, lf))[:, None] - col) * (.92 * l)[:, None]
    h += .0022 * l * (1 + .35 * f2)
    rough = rough + (.94 - rough) * l
    return col, h / scale, rough


def bake_stones(stones, islands):
    """stones: (vol, centre, radii, seed, half_only); positions found by marching the sdf along each texel direction"""
    n = ATLAS
    col = np.full((n, n, 3), .56, F4)
    nrm = np.zeros((n, n, 3), F4) + np.array([.5, .5, 1], F4)
    orm = np.zeros((n, n, 3), F4) + np.array([1, .82, 0], F4)
    for sid, (v, c, r, seed, half) in enumerate(stones):
        for s, isl in list(zip((1, -1), islands[sid]))[:1 if half else 2]:
            R = int((RMAX + .06) * isl[2]) + 2
            cx, cy = int(round(isl[0])), int(round(isl[1]))
            ys, xs = np.mgrid[max(cy - R, 0):min(cy + R, n), max(cx - R, 0):min(cx + R, n)]
            a = (xs + .5 - isl[0]) / isl[2]
            b = (ys + .5 - isl[1]) / isl[2] * s
            q = a * a + b * b
            m = q < (RMAX + .06) ** 2
            q = np.minimum(q, 3.9)
            f = np.sqrt(np.maximum(1 - q / 4, 1e-4))
            D = np.stack([a * f, b * f, s * (1 - q / 2)], -1)
            D = D / np.linalg.norm(D, axis=-1)[..., None] * r
            lo, hi = np.full(q.shape, .55), np.full(q.shape, 1.45)
            sh = q.shape
            Df = D.reshape(-1, 3)
            for _ in range(9):
                t = (lo + hi) / 2
                ins = v.sample(v.d, c + Df * t.reshape(-1, 1)).reshape(sh) < 0
                lo, hi = np.where(ins, t, lo), np.where(ins, hi, t)
            t = (lo + hi) / 2
            P = c + D * t[..., None]
            C, h, ro = stone_paint((P.reshape(-1, 3)).astype(np.float64), sid, seed, 2.3 if half else 1.0)
            C, h, ro = C.reshape(sh + (3,)), h.reshape(sh), ro.reshape(sh)
            du = np.linalg.norm(np.gradient(P, axis=1), axis=-1)
            dv = np.linalg.norm(np.gradient(P, axis=0), axis=-1)
            px = max(1e-6, np.median((du + dv)[m]) / 2)
            du, dv = np.clip(du, px * .4, px * 3), np.clip(dv, px * .4, px * 3)
            N = np.stack([-np.gradient(h, axis=1) / du * .9, -np.gradient(h, axis=0) / dv * .9, np.ones(sh)], -1)
            N /= np.linalg.norm(N, axis=-1)[..., None]
            sl = (slice(ys[0, 0], ys[-1, 0] + 1), slice(xs[0, 0], xs[0, -1] + 1))
            col[sl][m] = C[m]
            nrm[sl][m] = (N * .5 + .5)[m]
            k = np.clip((RT.blur(np.pad(h, 0), 4 / 1.0) if sh[0] == sh[1] else h) - h, 0, .003) / .003
            orm[sl][m] = np.stack([1 - .55 * k, np.clip(ro, .45, 1), 0 * ro], -1)[m]
    return np.clip(col, .22, .86), nrm, orm


def river_setup():
    W, st = lay_stones()
    pb = pebble_specs()
    rad = []
    for _, _, _, _, r in st:
        rad += [r.mean()] * 2
    rad += [np.mean(p[:3]) * 1.5 for p in pb]
    pos, s = pack_discs([x * (RMAX + .08) for x in rad], ATLAS)
    isl = [(pos[i][0], pos[i][1], rad[i] * s) for i in range(len(rad))]
    k = len(st)
    return W, st, pb, [isl[2 * i:2 * i + 2] for i in range(k)], [[x] for x in isl[2 * k:]], s


def stone_part(P, T, target, vols, W, c, r, isl, seed, half=False, sharp=60, tone=1.0):
    p, t = decimate(P, T, target, eps=.0012)
    n = vnormals(p, t)
    C = shade_color(p, n, W, vols, seed, base=.86, bands=0, streaks=.05, wear=.14, tintk=0, warm=.03) * tone
    return dict(mat="rock_river", P=p, T=t, N=smooth_normals(p, t, sharp), UV=disc_uv(p, t, c, r, isl, half), C=np.clip(C, .1, 1))


def merge_parts(ps):
    o = np.cumsum([0] + [len(p["P"]) for p in ps])
    return dict(mat=ps[0]["mat"], P=np.concatenate([p["P"] for p in ps]), T=np.concatenate([p["T"] + k for p, k in zip(ps, o)]),
                **{k: np.concatenate([p[k] for p in ps]) for k in ("N", "UV", "C")})


def cairn_a():
    W, st, pb, isl, ipb, s = river_setup()
    print("  atlas %.0f px/unit" % s)
    vols = ao_volumes(W, r=(.05, .15, .5))
    sub = []
    for i, sl, f, c, r in st:
        v = Vol((0, 0, 0), (0, 0, 0), W.h)
        v.lo = np.array([W.ax[k][sl[k]][0] for k in range(3)], float)
        v.n = np.array(f.shape)
        v.d = f
        sub.append(v)
    ms = [to_mesh(v) for v in sub]
    ar = np.array([fnormals(*m)[1].sum() ** .75 for m in ms])
    for lod, b in enumerate(budget("cairn_a")):
        ps = [stone_part(m[0], m[1], int(b * a / ar.sum()), vols, W, st[i][3], st[i][4], isl[i], 300 + i, sharp=62 + 10 * lod)
              for i, (m, a) in enumerate(zip(ms, ar))]
        save("cairn_a", lod, [merge_parts(ps)])
    bake = [(sub[i], st[i][3], st[i][4], 300 + i, False) for i in range(len(st))]
    pv = pebble_vols(pb)
    bake += [(v, np.array([p[3], p[4], p[2] * .30]), np.array(p[:3]), 400 + j, True) for j, (v, p) in enumerate(zip(pv, pb))]
    t = time.time()
    c, n, o = bake_stones(bake, isl + ipb)
    print("  bake %.1fs" % (time.time() - t))
    np.savez(os.path.join(CACHE, "tex_river.npz"), **{k: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8) for k, a in zip("cno", (c, n, o))})


def pebble_vols(pb):
    out = []
    for j, p in enumerate(pb):
        z = p[2] * .30
        c = np.array([p[3], p[4], z])
        v = Vol(c - max(p[:3]) * 1.3, c + max(p[:3]) * 1.3, max(p[:3]) / 17)
        sl, f = ellipsoid(v, c, p[:3], p[5:8], p[8], .11, 90 + j, [((.4, -.6, .7), .86)] if j % 3 == 0 else (), 1.1)
        v.d[sl] = np.minimum(v.d[sl], f)
        out.append(v)
    return out


def pebbles_a():
    _, st, pb, _, ipb, _ = river_setup()
    vs = pebble_vols(pb)
    W = Vol((-.78, -.78, -.12), (.78, .78, .3), .012)
    g = np.stack(np.meshgrid(*W.ax, indexing="ij"), -1).reshape(-1, 3)
    for p, v in zip(pb, vs):
        m = (np.abs(g - v.lo - (v.n - 1) * v.h / 2) < (v.n - 1) * v.h / 2).all(1)
        d = W.d.reshape(-1)
        d[m] = np.minimum(d[m], v.sample(v.d, g[m]))
    vols = ao_volumes(W, ground=1.0, r=(.02, .05, .12))
    ar = np.array([max(p[:3]) for p in pb]) ** 1.3
    for lod, b in enumerate(budget("pebbles_a")):
        ps = []
        for j, (p, v, a) in enumerate(zip(pb, vs, ar)):
            vv = Vol(v.lo, v.lo, v.h)
            vv.n = v.n
            vv.d = np.maximum(v.d, -.035 - v.ax[2][None, None, :])          # nothing wasted deep under the soil
            P, T = to_mesh(vv)
            q = stone_part(P, T, max(12, int(b * a / ar.sum())), vols, W, np.array([p[3], p[4], p[2] * .30]), np.array(p[:3]), ipb[j], 400 + j, True, 70, 1.0)
            fn, _ = fnormals(q["P"], q["T"])
            keep = ~((fn[:, 2] < -.9) & (q["P"][q["T"]][:, :, 2].max(1) < -.03))      # flat cut underneath, never visible
            for k in ("T", "N", "UV"):
                q[k] = q[k][keep]
            ps.append(q)
        save("pebbles_a", lod, [merge_parts(ps)])


# --------------------------------------------------------------------------- 2D line art -> carving depth
class Carve:
    def __init__(s, xs, zs):
        s.X, s.Z = np.meshgrid(xs, zs, indexing="ij")
        s.depth = np.zeros_like(s.X, F4)

    def cut(s, d, w, depth):
        """U-shaped groove of half width w around distance field d"""
        s.depth = np.maximum(s.depth, depth * np.clip(1.25 * (1 - (d / w) ** 2), 0, 1))

    def line(s, pts, w, depth):
        pts = np.array(pts, float)
        lo, hi = pts.min(0) - w * 1.5, pts.max(0) + w * 1.5
        i = np.nonzero((s.X[:, 0] > lo[0]) & (s.X[:, 0] < hi[0]))[0]
        j = np.nonzero((s.Z[0] > lo[1]) & (s.Z[0] < hi[1]))[0]
        if not len(i) or not len(j):
            return
        sl = (slice(i[0], i[-1] + 1), slice(j[0], j[-1] + 1))
        x, z = s.X[sl], s.Z[sl]
        d = np.full(x.shape, 9.0)
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            vx, vz = bx - ax, bz - az
            t = np.clip(((x - ax) * vx + (z - az) * vz) / (vx * vx + vz * vz + 1e-12), 0, 1)
            d = np.minimum(d, np.hypot(x - ax - t * vx, z - az - t * vz))
        s.depth[sl] = np.maximum(s.depth[sl], depth * np.clip(1.25 * (1 - (d / w) ** 2), 0, 1))

    def dot(s, x, z, r, depth):
        s.cut(np.hypot(s.X - x, s.Z - z), r, depth)

    def spiral(s, cx, cz, r, turns, flip=1, end=0.0, w=.036, depth=.05, tail=()):
        a = np.linspace(0, 1, int(46 * turns))
        an = end - flip * (1 - a) * turns * 2 * math.pi
        rr = r * (.05 + .95 * a)
        s.line(list(zip(cx + np.cos(an) * rr, cz + np.sin(an) * rr)) + list(tail), w, depth)


def poly_sdf(pts, X, Z):
    """signed distance to a closed 2D polygon"""
    pts = np.array(pts, float)
    d = np.full(X.shape, 9.0)
    ins = np.zeros(X.shape, bool)
    for (ax, az), (bx, bz) in zip(pts, np.roll(pts, -1, 0)):
        vx, vz = bx - ax, bz - az
        t = np.clip(((X - ax) * vx + (Z - az) * vz) / (vx * vx + vz * vz + 1e-12), 0, 1)
        d = np.minimum(d, np.hypot(X - ax - t * vx, Z - az - t * vz))
        c = ((az > Z) != (bz > Z)) & (X < vx * (Z - az) / (vz if vz else 1e-12) + ax)
        ins ^= c
    return np.where(ins, -d, d)


def spline(pts, n=10, closed=True):
    """Catmull-Rom through points"""
    p = np.array(pts, float)
    out = []
    k = len(p)
    for i in range(k if closed else k - 1):
        a, b, c, d = (p[(i - 1) % k], p[i], p[(i + 1) % k], p[(i + 2) % k]) if closed else \
            (p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, k - 1)])
        for t in np.arange(n) / n:
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


GLYPHS = [[[(0, 0), (0, 1)], [(0, 1), (.6, .7)], [(0, .55), (.6, .25)]], [[(0, 0), (.3, 1), (.6, 0)], [(.12, .4), (.48, .4)]],
          [[(.3, 0), (.3, 1)], [(0, .75), (.3, .45), (.6, .75)]], [[(0, 1), (.6, 1), (0, 0), (.6, 0)]],
          [[(0, .5), (.3, 1), (.6, .5), (.3, 0), (0, .5)], [(.29, .5), (.31, .5)]], [[(0, 0), (0, 1), (.6, 0), (.6, 1)]],
          [[(.3, 0), (.3, 1)], [(0, .3), (.6, .7)], [(0, .7), (.6, .3)]], [[(0, 1), (0, .4), (.3, 0), (.6, .4), (.6, 1)], [(.29, .7), (.31, .7)]]]


def glyph(c, k, x, z, h, w=.022, depth=.035):
    for st in GLYPHS[k % len(GLYPHS)]:
        c.line([(x + (px - .3) * h * .8, z + pz * h) for px, pz in st], w, depth)


def stele_far_maps(v, front, back, seed, tile):
    """1024 maps for the far stele: tiling stone resampled at the same place as LOD0 plus the carving (front = left half)"""
    n, W, H = 1024, 2.75, 5.5
    st = np.load(textures())
    out = {k: np.zeros((n, n, 3), F4) for k in "cno"}
    zz, uu = np.meshgrid((np.arange(n) + .5) / n * H - .4, (np.arange(n // 2) + .5) / (n // 2) * W - W / 2, indexing="ij")
    for half, dep, ny in ((0, front, -1), (1, back, 1)):
        xx = uu if ny < 0 else -uu
        P = np.stack([xx.ravel(), np.full(xx.size, ny * .4), zz.ravel()], 1)
        tri = np.array([[0, 1, 2]] if ny < 0 else [[0, 2, 1]])
        q = np.array([[0, ny * .4, 0], [1, ny * .4, 0], [0, ny * .4, 1.]])
        uv = region_uv(q, tri, tile, seed=seed)[0]                     # reads the exact offsets of this direction
        o = uv[0]
        u = (o[0] + (-ny) * P[:, 0] / tile) % 1
        w = (o[1] + P[:, 2] / tile) % 1
        px = {k: st[k].astype(F4).reshape(1024, 2, 1024, 2, 3).mean((1, 3)) / 255 for k in "cno"}
        I = ((w * 1024).astype(int) % 1024, (u * 1024).astype(int) % 1024)
        a = {k: px[k][I].reshape(n, n // 2, 3) for k in "cno"}
        D = np.repeat(np.repeat(dep, 1, 0), 1, 1)[:, None, :]
        i = np.clip((xx - v.lo[0]) / v.h, 0, dep.shape[0] - 1.001)
        j = np.clip((zz - v.lo[2]) / v.h, 0, dep.shape[1] - 1.001)
        i0, j0 = i.astype(int), j.astype(int)
        fi, fj = i - i0, j - j0
        D = dep[i0, j0] * (1 - fi) * (1 - fj) + dep[i0 + 1, j0] * fi * (1 - fj) + dep[i0, j0 + 1] * (1 - fi) * fj + dep[i0 + 1, j0 + 1] * fi * fj
        k = np.clip(D / .05, 0, 1)
        c = a["c"] ** 2.2 * (1 - .50 * k)[..., None]
        N = a["n"] * 2 - 1
        N[..., 0] += np.gradient(D, axis=1) / (W / (n // 2)) * .9
        N[..., 1] += np.gradient(D, axis=0) / (H / n) * .9
        N /= np.linalg.norm(N, axis=-1)[..., None]
        s = (slice(None), slice(half * n // 2, (half + 1) * n // 2))
        out["c"][s], out["n"][s] = c ** (1 / 2.2), N * .5 + .5
        a["o"][..., 0] *= 1 - .4 * k
        out["o"][s] = a["o"]
    np.savez(os.path.join(CACHE, "tex_stele_far.npz"), **{k: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8) for k, x in out.items()})

    def split(p, t, N, uv):
        fn, _ = fnormals(p, t)
        C = p[t]
        inside = (np.abs(C[:, :, 0]).max(1) < W / 2 - .02) & (np.abs(C[:, :, 1]).max(1) < .47)
        m = (np.abs(fn[:, 1]) > .72) & inside
        f = fn[:, 1] < 0
        u = np.where(f[:, None], C[:, :, 0], -C[:, :, 0]) / W / 2 + np.where(f, .25, .75)[:, None]
        q = np.stack([u, (C[:, :, 2] + .4) / H], 2).astype(F4)
        return [("rock_stele_far", m, q), ("rock_stone", ~m, uv)]
    return split


def stele_a():
    h = .0135
    v = Vol((-1.5, -.86, -.4), (1.55, .66, 5.3), h)
    out = [(1.05, -.5), (1.07, .5), (1.02, 1.8), (.98, 3.0), (.93, 3.9), (.80, 4.45), (.58, 4.84), (.28, 5.05), (-.05, 5.12),
           (-.38, 5.02), (-.66, 4.77), (-.85, 4.35), (-.94, 3.6), (-.97, 2.4), (-1.03, 1.2), (-1.1, -.5)]
    X, Z = np.meshgrid(v.ax[0], v.ax[2], indexing="ij")
    O = poly_sdf(out, X, Z).astype(F4)
    f = Carve(v.ax[0], v.ax[2])
    D = .058
    # frame: two lines and a bead row between them, all the way round
    for o, w in ((-.115, .024), (-.245, .024)):
        f.cut(np.where(Z > .42, np.abs(O - o), 9), w, .036)
    ring = []
    P = np.array(out)
    P = np.concatenate([np.linspace(P[i], P[(i + 1) % len(P)], 40, endpoint=False) for i in range(len(P) - 1)])
    cen = np.array([0, 2.6])
    last = None
    for p in P:
        for _ in range(3):                                       # walk inwards onto the -0.18 contour
            i, j = [int(np.clip((p[k] - v.lo[(0, 2)[k]]) / h, 1, v.n[(0, 2)[k]] - 2)) for k in (0, 1)]
            g = np.array([O[i + 1, j] - O[i - 1, j], O[i, j + 1] - O[i, j - 1]]) / (2 * h)
            p = p - g / (np.linalg.norm(g) + 1e-6) * (O[i, j] + .18)
        if p[1] > .5 and (last is None or np.hypot(*(p - last)) > .150):
            ring.append(p)
            last = p
    for p in ring:
        f.dot(p[0], p[1], .037, .040)
    f.line([(-.80, .46), (.80, .44)], .024, .036)
    # butterfly in a sunken medallion
    bx, bz, br = -.02, 4.12, .50
    med = np.hypot(X - bx, Z - bz)
    fw = spline([(.035, .06), (.12, .22), (.30, .36), (.415, .33), (.40, .20), (.33, .07), (.20, .0), (.06, -.01)])
    hw = spline([(.04, -.01), (.20, -.03), (.32, -.06), (.33, -.17), (.25, -.28), (.17, -.36), (.13, -.27), (.06, -.16)])
    ax = np.abs(X - bx)
    but = np.minimum(poly_sdf(fw, ax, Z - bz), poly_sdf(hw, ax, Z - bz))
    but = np.minimum(but, np.sqrt((ax / .042) ** 2 + ((Z - bz + .01) / .20) ** 2) * .042 - .042)
    f.depth = np.maximum(f.depth, D * smooth01(br, br - .035, med) * smooth01(-.004, .024, but))
    f.cut(np.abs(med - br - .045), .020, .034)
    for s in (-1, 1):                                            # wing cells, eye spots, antennae
        for a, b in (((.07, .06), (.33, .27)), ((.07, .03), (.35, .16)), ((.07, -.05), (.26, -.10)), ((.07, -.08), (.21, -.22))):
            f.line([(bx + s * a[0], bz + a[1]), (bx + s * b[0], bz + b[1])], .012, .022)
        f.dot(bx + s * .345, bz + .265, .026, .03)
        f.dot(bx + s * .255, bz - .155, .030, .03)
        an = spline([(.012, .17), (.05, .30), (.13, .395), (.185, .40)], 8, False)
        q = np.full(X.shape, 9.0)
        for a, b in zip(an[:-1], an[1:]):
            vx, vz = b - a
            t = np.clip(((s * (X - bx) - a[0]) * vx + (Z - bz - a[1]) * vz) / (vx * vx + vz * vz), 0, 1)
            q = np.minimum(q, np.hypot(s * (X - bx) - a[0] - t * vx, Z - bz - a[1] - t * vz))
        f.depth *= 1 - .9 * smooth01(.024, .012, q)              # raised antennae
    # triple spiral
    cz = 2.98
    for k in range(3):
        a = math.pi / 2 + k * 2 * math.pi / 3
        x, z = math.cos(a) * .315, cz + math.sin(a) * .300
        f.spiral(x, z, .262, 2.6, 1, a + math.pi * .5, .034, D, [(math.cos(a + 1.02) * .16, cz + math.sin(a + 1.02) * .16), (0, cz)])
    f.dot(0, cz, .062, D)
    # facing scrolls over a wave band
    for s in (-1, 1):
        f.spiral(s * .33, 2.10, .205, 2.1, s, -math.pi / 2 if s > 0 else -math.pi / 2, .030, .05, [(0, 1.86)])
    f.line([(0, 1.86), (0, 2.34)], .028, .045)
    for k, z in enumerate((1.70, 1.60)):
        f.line([(x, z + .035 * math.sin(x * 15 + k * .6)) for x in np.linspace(-.66, .66, 60)], .020, .036)
    r = np.random.default_rng(12)
    for row, z in enumerate((1.24, .92, .60)):                   # three lines of script
        for i, x in enumerate(np.linspace(-.56, .56, 6)):
            glyph(f, int(r.integers(0, 8)), x + r.uniform(-.015, .015), z, .20)
    # back: sun spiral with rays, moons, a column of script
    b = Carve(v.ax[0], v.ax[2])
    for o, w in ((-.13, .026),):
        b.cut(np.where(Z > .42, np.abs(O - o), 9), w, .036)
    b.spiral(0, 3.72, .50, 4.1, -1, -math.pi / 2, .036, D, [(0, 2.62)])
    for a in np.linspace(0, 2 * math.pi, 17)[:-1]:
        if abs((a - 1.5 * math.pi + math.pi) % (2 * math.pi) - math.pi) > .2:
            b.line([(math.cos(a) * .57, 3.72 + math.sin(a) * .57), (math.cos(a) * .67, 3.72 + math.sin(a) * .67)], .022, .042)
    for x, k in ((-.48, -1), (.48, 1)):
        m = np.maximum(np.hypot(X - x, Z - 2.62) - .15, .13 - np.hypot(X - x - k * .07, Z - 2.62))
        b.depth = np.maximum(b.depth, .045 * smooth01(.008, -.016, m))
    b.cut(np.abs(np.hypot(X, Z - 2.50) - .12), .024, .042)
    for i, z in enumerate((2.02, 1.68, 1.34, 1.0, .66)):
        for x in (-.36, 0, .36):
            glyph(b, int(r.integers(0, 8)), x, z, .22, .023, .036)
    # body: outline x thickness, dished faces, heavy chamfer that comes and goes
    yy = v.y
    th = .40 - .035 * np.clip((Z - 2.5) / 2.5, -1, 1)
    face = np.abs(yy + .008 * v.noise(.9, 4)) - th[:, None, :] - .008 * v.noise(1.6, 5)
    side = np.broadcast_to(O[:, None, :], v.n) + .012 * v.noise(1.4, 6)
    v.d = cmax(face, side, .055 * np.clip(.8 + .6 * v.noise(2.2, 8), .2, 2.4)).astype(F4)
    for n, d in (((.80, -.18, .57), 3.205), ((-.72, .35, .60), 3.50), ((.55, -.80, .10), 1.02)):      # broken corners
        n = np.array(n) / np.linalg.norm(n)
        v.d = np.maximum(v.d, n[0] * v.x + n[1] * v.y + n[2] * v.z - d + .018 * v.noise(2.5, 31))
    detail(v, 8, big=(1.1, .010, .012), mid=(.42, .010, .03), chip=(.13, .035), bed=None, crack=(.03, .02), scoops=16, fine=.0006,
           keep=.10, wave=.006, midgate=-.7, flake=.35)
    wear = np.clip(1 - .55 * np.maximum(v.noise((1.3, 1., 1.3), 44) - .55, 0), .25, 1)
    clean = v.d.copy()
    dep = np.where(v.y < 0, f.depth[:, None, :], b.depth[:, None, :]) * wear
    v.d = np.maximum(v.d, np.where(np.abs(v.d) < .12, v.d + dep, v.d))
    v.tint = np.where(dep > .012, -1.0, v.tint * .4).astype(F4)
    # one real crack running down from the broken corner
    pts = [(1.0, 3.62), (.72, 3.46), (.60, 3.30), (.36, 3.24), (.22, 3.02), (.02, 2.93), (-.12, 2.70), (-.30, 2.62)]
    c = Carve(v.ax[0], v.ax[2])
    for i, (a, q) in enumerate(zip(pts[:-1], pts[1:])):
        c.line([a, q], .034 - .003 * i, .15 - .017 * i)
    c.line([(.36, 3.24), (.42, 3.02), (.34, 2.86)], .017, .05)
    crack = c.depth[:, None, :] * smooth01(.1, -.25, v.y)
    v.d = np.where(np.abs(v.d) < .2, v.d + crack, v.d).astype(F4)
    far = Vol(v.lo, v.lo, h)                                      # far LOD: plain body, the carving lives in its own maps
    far.n, far.ax, far.x, far.y, far.z = v.n, v.ax, v.x, v.y, v.z
    far.d = np.where(np.abs(clean) < .2, clean + crack, clean).astype(F4)
    far.tint = v.tint * 0
    rr = np.random.default_rng(77)
    for i, q in enumerate(rubble_ring(rr, [(1.02, -.42, .52), (-1.08, -.30, .46), (-.60, -.56, .30), (.55, -.60, .24), (.9, .42, .40), (-.85, .42, .34)])):
        w = v.poly(q["planes"], .035, .012, 800 + i, q["center"], q["radius"], rfreq=4.)
        v.add(w, .015)
        far.add(w, .015)
    base_plane(v, -.30)
    base_plane(far, -.30)
    split = stele_far_maps(v, f.depth, b.depth, 9, 2.6)
    M = np.eye(4)
    M[:3, :3] = rotm(-.03, .045, 0)
    finish("stele_a", v, 9, tile=2.6, xform=M, sharp=34, far=far, split=split, col=dict(base=.82, bands=.05, streaks=.26, wear=.30, tintk=.24, warm=.04))


# --------------------------------------------------------------------------- lantern
def lantern_a():
    h = .0135
    v = Vol((-1.26, -1.26, -.2), (1.26, 1.26, 4.86), h)
    x, y, z = v.x, v.y, v.z
    r = np.sqrt(x * x + y * y)
    th = np.arctan2(y, x)
    q = np.zeros(np.broadcast_shapes(x.shape, y.shape), F4) - 9
    for a in (0, 60, 120):
        a = math.radians(a)
        q = np.maximum(q, np.abs(math.cos(a) * x + math.sin(a) * y))
    nz = v.noise(1.9, 3)
    ch = .022 * np.clip(.8 + .7 * v.noise(3.2, 9), .25, 2.6)         # worn arrises

    def slab(k, a, b, c=1.0):
        return cmax(cmax(k, z - b, ch * c), a - z, ch * c)

    def rev(pts):
        """turned profile (z, radius)"""
        p = np.array(pts)
        rz = np.interp(v.ax[2], p[:, 0], p[:, 1])[None, None, :]
        return np.maximum((r - rz) * .85, np.maximum(p[0, 0] - z, z - p[-1, 0]))

    def petals(n, z0, z1, r0, r1, bulge, flip=False, phase=0.0, pw=1.0):
        """ring of lotus petals between two radii; tips towards z1"""
        t = np.clip((z - z0) / (z1 - z0), 0, 1)
        prof = r0 + (r1 - r0) * (np.sin(t * math.pi / 2) if pw == 1 else t ** pw)
        out = None
        for lay, (off, dr, sc) in enumerate(((.5, -.055, 1.0), (.0, 0.0, .90))):
            u = np.abs(((th / (2 * math.pi) + phase) * n + off) % 1 - .5) * 2           # 0 at petal centre
            w = np.clip(1.04 * (1 - np.clip((t / sc - .30) / .70, 0, 1) ** 2.4), .001, 1.04)
            b = np.clip(1 - (u / w) ** 2, 0, 1)
            rim = np.exp(-((1 - u / w) / .16) ** 2) * (u < w) * .35
            rp = prof + dr + bulge * (np.sqrt(b) - .16 * np.exp(-(u / .10) ** 2) * (t < .8 * sc) + rim * .3) - (b <= 0) * .10
            ze = z0 + (z1 - z0) * sc
            f = np.maximum((r - rp) * .8, np.maximum(min(z0, ze) - z, z - max(z0, ze)))
            out = f if out is None else np.minimum(out, f)
        core = np.maximum((r - (prof - .075)) * .8, np.maximum(min(z0, z1) - .01 - z, z - max(z0, z1) - .01))
        return np.minimum(out, core)

    d = slab(q - .955, -.3, .17)
    d = np.minimum(d, slab(q - .80, .1, .31))
    # carved cartouches on the plinth sides
    P6 = [math.radians(a) for a in range(0, 360, 60)]

    def panel(a, w, z0, z1, depth, ap):
        """rectangular recess on the hex face whose normal is at angle a"""
        s = -math.sin(a) * x + math.cos(a) * y
        nn = math.cos(a) * x + math.sin(a) * y
        e = np.maximum(np.abs(s) - w, np.maximum(z0 - z, z - z1))
        return np.minimum(-e, nn - (ap - depth)), s, nn

    for a in P6:
        e, s, nn = panel(a, .36, .0, .115, .022, .955)
        d = np.maximum(d, np.minimum(e, 1))
    d = np.minimum(d, petals(12, .60, .29, .37, .72, .085, pw=.62))
    col = rev([(.50, .40), (.60, .385), (.63, .345), (.70, .33), (.74, .305), (1.10, .290), (1.36, .295), (1.385, .345), (1.41, .372), (1.44, .345),
               (1.455, .335), (1.47, .365), (1.52, .392), (1.57, .365), (1.585, .335), (1.60, .345), (1.63, .372), (1.655, .345), (1.68, .295),
               (1.95, .290), (2.22, .305), (2.25, .335), (2.31, .35), (2.34, .385), (2.42, .42)])
    d = np.minimum(d, col)
    d = np.minimum(d, petals(12, 2.33, 2.62, .34, .765, .085, phase=1 / 24))
    d = np.minimum(d, slab(q - .775, 2.585, 2.80))
    for i, a in enumerate(P6):
        for side in (-1, 1):
            s = -math.sin(a) * x + math.cos(a) * y - side * .205
            nn = math.cos(a) * x + math.sin(a) * y
            e = np.maximum(np.abs(s) - .165, np.maximum(2.635 - z, z - 2.75))
            d = np.maximum(d, np.minimum(-e, nn - .755))
    d = np.minimum(d, slab(q - .60, 2.74, 2.88))
    # fire chamber: hollow hexagon, framed openings
    box = slab(q - .495, 2.84, 3.54)
    box = np.maximum(box, np.minimum(np.minimum(.400 - q, z - 2.90), 3.50 - z))
    for i, a in enumerate(P6):
        s = -math.sin(a) * x + math.cos(a) * y
        nn = math.cos(a) * x + math.sin(a) * y
        out = nn - .30
        zc = z - 3.195
        frame = np.maximum(np.abs(s) - .205, np.abs(zc) - .245)
        box = np.maximum(box, np.minimum(-frame, nn - .473))                              # sunk panel
        if i % 3 == 0:                                                                    # lattice window
            o = np.maximum(np.abs(s) - .165, np.abs(zc) - .205)
            bars = np.minimum(np.abs(np.abs(s) - .055) - .016, np.abs(np.abs(zc) - .070) - .016)
            o = np.maximum(o, -bars)
        elif i % 3 == 1:                                                                  # full moon with a cross lattice
            rr = np.sqrt(s * s + zc * zc)
            o = np.maximum(rr - .165, -np.minimum(np.abs(s) - .016, np.abs(zc) - .016))
        else:                                                                             # crescent + star hole
            rr = np.sqrt(s * s + zc * zc)
            o = np.maximum(rr - .165, .118 - np.sqrt((s - .062) ** 2 + (zc - .035) ** 2))
            o = np.minimum(o, np.sqrt((s - .075) ** 2 + (zc - .045) ** 2) - .050)
        box = np.maximum(box, np.minimum(-o, out))
    for k in range(6):                                                                    # corner posts
        a = math.radians(30 + 60 * k)
        c = np.sqrt((x - math.cos(a) * .545) ** 2 + (y - math.sin(a) * .545) ** 2) - .052
        box = np.minimum(box, np.maximum(c, np.maximum(2.86 - z, z - 3.53)))
    d = np.minimum(d, box)
    d = np.minimum(d, slab(q - .575, 3.49, 3.60))
    # roof: concave sweep, lifted corners, hip ridges, thick eave with a drip groove
    A = 1.02
    s = np.clip(q / A, 0, 1.1)
    c = np.clip((r / np.maximum(q, 1e-3) - 1) / (1 / math.cos(math.pi / 6) - 1), 0, 1)
    lift = .20 * c ** 2.6 * np.clip(s, 0, 1.1) ** 3
    top = 3.775 + .60 * np.clip(1 - s, 0, 1) ** 1.75 + lift
    u6 = ((th - math.radians(30)) / (math.pi / 3) + .5) % 1 - .5                           # 0 on the hips
    hip = np.abs(np.sin(u6 * math.pi / 3)) * r
    top = top + .034 * np.clip(1.3 * (1 - (hip / .062) ** 2), 0, 1) * (s < .975)
    top = top - .016 * np.exp(-((s - .885) / .016) ** 2)
    bot = 3.585 + .045 * s + lift - .05 * np.clip(1 - (hip / .05) ** 2, 0, 1) * (s < .86) * (s > .55) + .030 * (s > .60) * (s < .90)
    roof = cmax(cmax((z - top) * .82, (bot - z) * .9, .0), q - A - .02 * c * c, ch * 1.3)
    d = np.minimum(d, roof)
    for k in range(6):                                                                    # curled hip ends
        a = math.radians(30 + 60 * k)
        ex, ey = math.cos(a), math.sin(a)
        al = ex * x + ey * y - 1.055
        ac = -ey * x + ex * y
        zz = z - 4.005
        rr = np.sqrt(al * al + zz * zz)
        an = np.arctan2(zz, al)
        curl = np.maximum(rr - .088 - .012 * np.cos(an), np.abs(ac) - .050)
        groove = np.abs(((rr / .034 - an / (2 * math.pi)) % 1) - .5) * .034 - .006
        curl = np.maximum(curl, np.minimum(-groove, np.abs(ac) - .036))
        d = cmin(d, curl, .03)
    # finial: collar, lotus cup, flaming jewel
    d = np.minimum(d, rev([(4.20, .30), (4.32, .235), (4.345, .20), (4.37, .15), (4.40, .14)]))
    d = np.minimum(d, petals(8, 4.36, 4.485, .115, .215, .040))
    d = np.minimum(d, rev([(4.40, .10), (4.44, .15), (4.49, .183), (4.55, .185), (4.61, .155), (4.67, .098), (4.71, .058), (4.745, .030), (4.79, .006)]))
    v.d = np.broadcast_to(d, v.n).astype(F4).copy() + .0030 * nz
    # age: two broken roof corners, a bite in the platform and the plinth
    for n, p in (((-.45, -.80, .32), (-.52, -.93, 3.95)), ((.95, .30, -.15), (1.085, .55, 3.92)), ((.62, -.66, .42), (.52, -.66, 2.79)), ((-.88, .28, .46), (-.90, .30, .13)),
                 ((.3, -.9, .5), (.42, -.86, .15))):
        n = np.array(n) / np.linalg.norm(n)
        pl = n[0] * (x - p[0]) + n[1] * (y - p[1]) + n[2] * (z - p[2]) + .02 * v.noise(4.5, 71) + .008 * v.noise(13., 72)
        ball = .30 - np.sqrt((x - p[0]) ** 2 + (y - p[1]) ** 2 + (z - p[2]) ** 2)
        v.d = np.maximum(v.d, np.minimum(pl, ball)).astype(F4)
    inner = lambda P: ((np.hypot(P[:, 0], P[:, 1]) < .56) & (P[:, 2] > 2.86) & (P[:, 2] < 3.56) | (P[:, 2] > 4.36)).astype(F4)
    detail(v, 61, big=(.9, .004, .006), mid=(.30, .005, .02), chip=(.075, .007), bed=None, crack=(.022, .016), scoops=12, fine=.0005, keep=.12,
           wave=.002, midgate=-.6, calm=inner, flake=.12, shard=0)
    base_plane(v, -.15)

    def glow(lod):
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3 - lod, radius=1.0)
        me = bpy.data.meshes.new("g")
        bm.to_mesh(me)
        bm.free()
        P, T = arrays(me)
        P = P.astype(float)
        N = P[T].copy()
        k = 1 - .30 * np.clip(P[:, 2], 0, 1) ** 1.5                                        # flame-like drop
        P = np.stack([P[:, 0] * .235 * k, P[:, 1] * .235 * k, 3.16 + P[:, 2] * .27], 1)
        return [dict(mat="glow_lantern", P=P, T=T, N=N, UV=np.zeros((len(T), 3, 2)), C=np.ones((len(P), 3)))]

    finish("lantern_a", v, 13, tile=2.4, sharp=36, extra=glow, vols=ao_volumes(v, r=(.035, .10, .34)),
           col=dict(base=.82, bands=.04, streaks=.24, wear=.30, tintk=.08, warm=.045))


# --------------------------------------------------------------------------- cliffs
HALF = 7.0
LAY = np.cumsum([-1.6, 1.15, .85, 1.35, .60, 1.05, 1.45, .55, .95, 1.25, .70, 1.0, 1.2, .9])           # bedding shared by both cliffs
LREC = np.array([0, -.10, .16, -.12, .30, -.06, .10, .38, -.16, .12, .34, -.04, .15, .1, .1])          # >0 = soft, recessed bed


ARCH_W, ARCH_Z0, ARCH_Z1 = 1.15, -.55, 1.35                              # half width, sill, spring line (cliff_b space); cave.py uses the same


def arch(x, z, grow=0.):
    """signed distance to the doorway outline, negative inside"""
    d = np.where(z > ARCH_Z1, np.hypot(x, z - ARCH_Z1) - ARCH_W, np.maximum(np.abs(x) - ARCH_W, ARCH_Z0 - z))
    return d - grow


def cliff(name, seed, notch=False):
    r = np.random.default_rng(seed)
    e = np.random.default_rng(99)                                       # the end columns are common to both cliffs
    v = Vol((-7.45, -3.75, -1.05), (7.45, 1.75, 9.75), .047)
    # columns: uneven widths, leaning joints
    b = [-8.3, -6.15]
    while b[-1] < 5.0:
        b.append(b[-1] + r.uniform(.75, 2.3))
    b[-1] = 5.7 if b[-1] < 6.0 else 5.7
    b += [5.7 + 2.15]
    b = np.unique(np.round(b, 3))
    if notch:
        b = np.array(sorted([k for k in b if abs(k) > 2.7] + [-2.62, -1.62, 1.62, 2.55]))
    n = len(b) - 1
    ex = np.array([e.uniform(-1, 1, 6)])
    U = r.uniform(-1, 1, (n, 6))
    U[0] = U[-1] = ex[0]
    lean = U[:, 4]
    x, y, z = v.x, v.y, v.z
    xs = x + .16 * v.noise((.45, .3, .30), 5) + .035 * v.noise(1.7, 6) + .115 * (z - 4) * np.sin(x * .8 + seed) * np.clip((6.2 - np.abs(x)) / 1.5, 0, 1)
    # masonry-free look: columns end at different bedding planes, blocks slide in and out
    k = np.clip(np.searchsorted(b, xs) - 1, 0, n - 1)
    zs = z + .10 * v.noise((.35, .35, .2), 15) + .03 * v.noise(1.5, 16) + .42 * np.sin(2 * math.pi * x / 14 + .8)
    j = np.clip(np.searchsorted(LAY, zs) - 1, 0, len(LAY) - 1)
    mid = (b[k] + b[np.minimum(k + 1, n)]) / 2
    B = hash01(ihash(k, j, j * 0, seed), 3) * 2 - 1
    B2 = hash01(ihash(k, j, j * 0, seed), 4) * 2 - 1
    miss = (hash01(ihash(k, j, j * 0, seed), 6) < .09) * .38
    end = np.clip((np.abs(x) - 5.6) / .6, 0, 1)
    B, B2, miss = B * (1 - end), B2 * (1 - end), miss * (1 - end)
    macro = .50 * np.sin(x * .62 + seed) * np.cos(x * .23 + seed * .7) * (1 - end)
    yf = (-1.05 + .062 * z + macro + .46 * U[k, 0] + (xs - mid) * (.34 * U[k, 1] + .34 * B2) + .24 * B + LREC[j] * (1 - .5 * end)
          + miss + (zs - LAY[j]) * (.04 + .24 * B2))
    yf = np.minimum(yf, .85)
    if notch:
        yf = np.where(np.abs(xs) < 1.62, np.minimum(-.95 + .10 * B + LREC[j] * .8, -.2), yf)
    d = (yf - y) * .85
    # skyline: broken column heads, each sloping its own way
    H = 7.75 + .9 * np.sin(x * .55 + seed * 1.3) + 1.15 * U[k, 2] + (xs - mid) * .55 * U[k, 3] - .35 * (y - .5) * (.3 + U[k, 5])
    H = H * (1 - end) + (7.9 + .5 * U[k, 2]) * end
    H = np.maximum(H, 6.7)
    H = np.minimum(H + .22 * v.noise((1.2, 1.2, .1), 25), 9.55)
    if notch:
        H = np.where(np.abs(xs) < 1.62, 6.9 + .25 * v.noise((1.4, 1.4, .1), 26), np.where(np.abs(xs) < 2.7, np.maximum(H, 7.6), H))
    d = np.maximum(d, (z - H) * .8)
    v.d = np.broadcast_to(np.maximum(d, y - 1.55), v.n).astype(F4).copy()
    back = np.maximum(np.maximum(.62 - y + .05 * v.noise(.8, 33), (z - H + .35) * .8), y - 1.55)
    # leaning slabs and pillars bonded to the face, overhanging hoods
    fused = [((-4.7, -1.15, 3.1), (1.5, 1.5, 6.4), (.05, .07, .3)), ((3.7, -1.2, 2.4), (1.9, 1.5, 5.2), (.04, -.09, -.25)), ((-2.9, -.95, 6.3), (2.3, 1.8, 1.5), (-.10, .10, .2)),
             ((5.0, -1.0, 6.6), (1.8, 1.7, 1.6), (-.12, -.06, -.2)), ((.6, -1.25, 1.7), (2.4, 1.3, 3.6), (.09, .03, .1)), ((1.0, -.55, 7.0), (2.3, 1.9, 2.6), (-.05, .12, -.3))]
    if notch:
        fused = [((-4.4, -1.2, 2.6), (2.1, 1.6, 5.6), (.05, .08, -.25)), ((-2.35, -1.05, 4.0), (1.25, 1.7, 8.2), (.03, -.03, .3)), ((2.4, -1.05, 3.8), (1.35, 1.7, 8.6), (.03, .04, -.25)),
                 ((4.5, -1.05, 5.9), (2.3, 1.9, 1.7), (-.12, -.08, .15)), ((4.9, -1.3, 1.6), (1.6, 1.4, 3.6), (.08, .06, .3)), ((-4.9, -.8, 7.1), (1.9, 1.7, 1.7), (-.08, .10, .2))]
    for i, (c, s, ro) in enumerate(fused):
        q = block(s, r, c, ro, 9, (.68, .90), .14)
        v.add(v.poly(q["planes"], .10, .03, seed + i * 3, q["center"], q["radius"] + .1, rfreq=.9), .08)
    for i in range(15):                                                  # big oblique breaks running across the columns
        cx, cz, R = r.uniform(-5.6, 5.6), r.uniform(.8, 8.2), r.uniform(1.0, 2.1)
        a, c = int((cx - v.lo[0]) / v.h), int((cz - v.lo[2]) / v.h)
        hit = np.nonzero(v.d[a, :, c] < 0)[0]
        if not len(hit):
            continue
        p0 = np.array([cx, v.ax[1][hit[0]], cz])
        nn = np.array([r.uniform(-.75, .75), -1, r.uniform(-.35, .75)])
        nn /= np.linalg.norm(nn)
        dep = R * r.uniform(.16, .26)
        sl = v.sub(p0, np.full(3, R))
        X, Y, Z = v.x[sl[0]] - cx, v.y[:, sl[1]] - p0[1], v.z[:, :, sl[2]] - cz
        s = np.clip((R - np.sqrt(X * X + Y * Y + Z * Z)) / (R * .35), 0, 1)
        v.d[sl] = np.maximum(v.d[sl], np.minimum(nn[0] * X + nn[1] * Y + nn[2] * Z + dep, v.d[sl] + dep * 1.6 * s))
    v.d = np.minimum(v.d, back).astype(F4)                               # solid core: breaks never pierce the wall
    calm = None
    if notch:
        lip = v.poly([(np.array(p, float) / np.linalg.norm(p), dd) for p, dd in
                      (((0, 0, 1), 5.80), ((0, -1, .0), 1.70), ((1, 0, 0), 1.72), ((-1, 0, 0), 1.72), ((0, 1, 0), 1.3), ((0, -.62, -1), -3.62), ((0, 0, -1), -4.7))], .07, .008, 5)
        v.add(lip, .06)
        calm = lambda P: smooth01(1.75, 1.5, np.abs(P[:, 0])) * smooth01(5.15, 5.45, P[:, 2]) * smooth01(6.3, 6.0, P[:, 2]) * smooth01(.95, .8, P[:, 1])
    for i in range(11):                                                  # fallen chunks at the foot
        s = r.uniform(.45, 1.55) if i % 3 else r.uniform(1.2, 1.9)
        cx = -6.0 + 12.0 * (i + r.uniform(.1, .9)) / 11
        if notch and abs(cx) < 2.1:
            cx = math.copysign(2.1 + abs(cx) * .6, cx)
        q = block((s * 1.35, s, s * .95), r, (cx, -1.75 - r.uniform(0, .75), s * .2), (r.uniform(-.35, .35), r.uniform(-.35, .35), r.uniform(0, 3)), 8, (.66, .90), .14)
        v.add(v.poly(q["planes"], .06, .015, seed + 50 + i, q["center"], q["radius"], rfreq=2.), .03)
    detail(v, seed % 97, big=(2.5, .12, .05), mid=(.85, .06, .08), chip=(.30, .070), bed=(.62, .06), crack=(.20, .08), scoops=40, fine=.006,
           calm=calm, bedtilt=(.02, .02), bedkeep=.12, keep=.26, midgate=-.7, wave=.025, aniso=(1.2, 1.2, .7))
    if notch:                                                            # keep the spillway clear and level
        chn = np.minimum(np.minimum(1.53 - np.abs(x) + .03 * v.noise(2., 3), .84 - y + .04 * v.noise(1.6, 4)), z - 5.80 - .004 * v.noise(2.4, 8))
        v.d = np.maximum(v.d, chn).astype(F4)
        v.d = np.maximum(v.d, np.where((np.abs(x) < 1.62) & (z > 4.9), -1.70 - y + .004 * v.noise(2., 9), -9)).astype(F4)
    v.d = np.maximum(v.d, np.maximum(np.abs(x) - 7.30, (np.abs(x) - 6.98) * .8 + (yf - y) * .55)).astype(F4)       # ends taper behind the neighbour
    v.d = np.maximum(v.d, y - 1.55)
    if notch:                                                            # doorway of the hidden cave, behind the waterfall
        # a ragged mouth; the piece taken out becomes the stone that closes it, so the closed wall looks untouched
        whole = v.d.copy(); base_plane(v, -.95); wd = v.d; v.d = whole.copy()
        sl = np.array([[0, 0, 0]]); nx, nz = v.noise((.75, 40., .75), 71), v.noise((.75, 40., .75), 72)
        mid = v.n[1] // 2; wob = lambda n: np.broadcast_to(n[:, mid:mid + 1, :], v.n)
        A = arch(x + .20 * wob(nx) + .05 * wob(v.noise((2.6, 40., 2.6), 73)), z + .16 * wob(nz) + .05 * wob(v.noise((2.6, 40., 2.6), 74))).astype(F4)
        A = np.broadcast_to(A, v.n)
        v.d = wd; vv = ao_volumes(v, r=(.10, .32, 1.1))
        v.d = np.maximum(np.maximum(whole, A + np.where(y > .15, -.05, .018)), y - .95).astype(F4)
        P, T = to_mesh(v); p, t = decimate(P, T, 16000, eps=.003); n = vnormals(p, t)
        C = shade_color(p, n, v, vv, seed % 7, bands=.20, streaks=.24, tintk=.15, warm=.06)
        ijk = np.clip(np.round((p - v.lo) / v.h).astype(int), 0, np.array(v.n) - 1)
        save("cliff_plug", 0, [dict(mat="rock_stone", P=p, T=t, N=smooth_normals(p, t, 36), UV=region_uv(p, t, TILE_CLIFF, seed=seed % 7), C=C, SEAM=np.exp(-np.maximum(-A[ijk[:, 0], ijk[:, 1], ijk[:, 2]] - .03, 0) / .09))])
        v.d = np.maximum(whole, -A).astype(F4)
    base_plane(v, -.95)
    finish(name, v, seed % 7, tile=TILE_CLIFF, sharp=36, vols=ao_volumes(v, r=(.10, .32, 1.1)),
           col=dict(bands=.20, streaks=.24, tintk=.15, warm=.06))


def cliff_a():
    cliff("cliff_a", 3131)


def cliff_b():
    cliff("cliff_b", 4242, True)


# --------------------------------------------------------------------------- export
ALL = ["rock_boulder_a", "rock_boulder_b", "rock_boulder_c", "rock_boulder_d", "rock_slab_a", "rock_slab_b",
       "rock_small_a", "rock_small_b", "rock_small_c", "cairn_a", "stele_a", "lantern_a", "cliff_a", "cliff_b", "pebbles_a"]


def image(name, a, noncolor=False):
    h, w = a.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    px = np.ones((h, w, 4), F4)
    px[..., :3] = a.astype(F4) / 255
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


def material(name, tex):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Metallic"].default_value = 0
    im = {k: nt.nodes.new("ShaderNodeTexImage") for k in ("c", "n", "o")}
    im["c"].image = image(name + "_basecolor", tex["c"])
    im["n"].image = image(name + "_normal", tex["n"], True)
    im["o"].image = image(name + "_orm", tex["o"], True)
    nt.links.new(im["c"].outputs["Color"], b.inputs["Base Color"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(im["n"].outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(im["o"].outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], b.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], b.inputs["Metallic"])
    g = bpy.data.node_groups.get("glTF Material Output")
    if not g:
        g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup")
    gn.node_tree = g
    nt.links.new(sep.outputs["Red"], gn.inputs["Occlusion"])
    return m


def glow_material():
    m = bpy.data.materials.new("glow_lantern")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (1.0, 0.55, 0.18, 1)
    b.inputs["Emission Color"].default_value = (1.0, 0.56, 0.2, 1)
    b.inputs["Emission Strength"].default_value = 3.0
    return m


def textures():
    f = os.path.join(CACHE, "tex_stone.npz")
    if not os.path.exists(f) or "tex" in OPT.get("only", "").split(","):
        c, n, o, _ = RT.stone_maps()
        np.savez(f, **{k: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8) for k, a in zip("cno", (c, n, o))})
    return f


def export(names):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    mats = {}

    def mat(n):
        if n not in mats:
            mats[n] = glow_material() if n.startswith("glow") else material(
                n, np.load(textures() if n == "rock_stone" else os.path.join(CACHE, f"tex_{n[5:]}.npz")))
        return mats[n]

    for name in names:
        for lod in range(len(budget(name))):
            f = os.path.join(CACHE, f"{name}.{lod}.npz")
            z = np.load(f)
            parts = sorted({k.split("_")[0] for k in z.files})
            nm = name + (f"_lod{lod}" if lod else "")
            root = None
            if len(parts) > 1:
                root = bpy.data.objects.new(nm, None)
                sc.collection.objects.link(root)
            for i in parts:
                g = {k.split("_", 1)[1]: z[k] for k in z.files if k.startswith(i + "_")}
                mn = str(g["mat"])
                on = nm if root is None else nm + "_" + mn.split("_", 1)[mn[0] == "r"]
                me = mesh_from(g["P"], g["T"], on)
                uv = me.uv_layers.new(name="UVMap")
                uv.data.foreach_set("uv", g["UV"].astype(F4).ravel())
                me.polygons.foreach_set("use_smooth", np.ones(len(g["T"]), bool))
                ca = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
                rgba = np.ones((len(g["P"]), 4), F4)
                rgba[:, :3] = g["C"]
                ca.data.foreach_set("color", rgba.ravel())
                me.color_attributes.active_color_index = 0
                me.color_attributes.render_color_index = 0
                me.normals_split_custom_set(g["N"].reshape(-1, 3).astype(float).tolist())
                me.materials.append(mat(mn))
                ob = bpy.data.objects.new(on, me)
                sc.collection.objects.link(ob)
                ob.parent = root
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True, export_apply=False,
                              export_vertex_color="ACTIVE", export_all_vertex_colors=False,
                              export_attributes=False, export_normals=True, export_texcoords=True, export_tangents=False,
                              export_image_format="WEBP", export_image_quality=88,
                              export_cameras=False, export_lights=False, export_draco_mesh_compression_enable=False)
    print("GLB %.2f MB" % (os.path.getsize(OUT) / 1048576))
    if OUT.endswith("public/models/rocks.glb"):
        sc.render.image_settings.file_format = "WEBP"                       # repack the maps small: the .blend stays light
        sc.render.image_settings.quality = 92
        sc.view_settings.view_transform = "Standard"
        for img in [i for i in bpy.data.images if i.size[0]]:
            f = os.path.join(CACHE, img.name + ".webp")
            cs = img.colorspace_settings.name
            img.file_format = "WEBP"
            img.save(filepath=f, quality=92)
            img.unpack(method="REMOVE") if img.packed_file else None
            img.source = "FILE"
            img.filepath = f
            img.reload()
            img.colorspace_settings.name = cs
            img.pack()
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "rocks.blend"), compress=True)


only = [n for n in OPT.get("only", "").split(",") if n]
if "tex" in only:
    textures()
if only or "export" not in ARGS:
    for n in ALL:
        if not only or n in only:
            t = time.time()
            globals()[n]()
            print("built %s %.1fs" % (n, time.time() - t), flush=True)
if "export" in ARGS or not only:
    names = [n for n in OPT.get("names", ",".join(ALL)).split(",")]
    export([n for n in names if os.path.exists(os.path.join(CACHE, n + ".0.npz"))])
