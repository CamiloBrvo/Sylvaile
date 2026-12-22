"""Level: terrain mesh, height/mask field, ground textures and the placement of every object.
All coordinates here are glTF/three space (x, y up, z); converted to Blender (x, -z, y) only when meshing.
Run: Blender -b --factory-startup -P blender/level.py"""
import bpy, json, math, os, sys
ONLY = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else ["level", "tex"]     # -- level | -- tex
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, "public")
rng = np.random.default_rng(7)

SIZE, N = 320.0, 321                      # terrain extent and grid resolution
SUN = np.array([0.42, 0.66, -0.62]); SUN /= np.linalg.norm(SUN)
CLEARING, CLEAR_R = np.array([4.0, 8.0]), 15.0
POOL, POOL_R = np.array([2.0, -46.5]), 7.0
STREAM = np.array([[2,-47],[-3,-38],[-11,-28],[-15,-17],[-13,-5],[-18,7],[-29,16],[-40,28],[-52,44],[-74,66],[-100,90],[-150,132]], float)
BROOK = np.array([[2,-55.5],[1,-64],[6,-75],[3,-88],[-8,-104],[-14,-125]], float)      # feeds the waterfall from the plateau
BROOK_Y = 6.3                                                                      # water height up there (just under the lip)
CABIN, CABIN_R, CABIN_ROT = np.array([72.0, 16.0]), 9.5, -.55                        # forest warden's cabin
MEADOW, MEADOW_R = np.array([-58.0, -22.0]), 15.0                                    # poppy meadow
PATH2 = np.array([[5,44],[20,51],[38,50],[54,42],[64,33],[67.5,24.5]], float)          # clearing -> cabin
PATH3 = np.array([[9,0],[-3,-3.5],[-14,-12.5],[-30,-19],[-44,-22],[-58,-22]], float)    # clearing -> meadow (fords the stream)
PATH = np.array([[7,60],[5,44],[2,30],[4,14],[9,0],[10,-14],[6,-28],[8,-40]], float)

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def spline(P, n=24):
    out = []
    Q = np.vstack([2*P[0]-P[1], P, 2*P[-1]-P[-2]])
    for i in range(1, len(Q) - 2):
        for t in np.linspace(0, 1, n, endpoint=False):
            a, b, c, d = Q[i-1:i+3]
            out.append(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    return np.array(out + [P[-1]])
STREAM_S, PATH_S, BROOK_S, PATH2_S, PATH3_S = [spline(q) for q in (STREAM, PATH, BROOK, PATH2, PATH3)]

def dist_poly(x, z, S):
    d = np.full(np.shape(x), 1e9)
    for (ax, az), (bx, bz) in zip(S[:-1], S[1:]):
        ex, ez = bx-ax, bz-az
        t = np.clip(((x-ax)*ex + (z-az)*ez) / (ex*ex+ez*ez+1e-9), 0, 1)
        d = np.minimum(d, np.hypot(x-ax-t*ex, z-az-t*ez))
    return d

_w = [(rng.uniform(0, 2*math.pi), rng.uniform(0, 6.28), f, a) for f, a in
      [(.035,1),(.05,.8),(.07,.6),(.11,.4),(.15,.3),(.23,.18),(.34,.12),(.5,.07),(.8,.04)] for _ in range(2)]
def noise(x, z):
    return sum(a*np.sin((np.cos(d)*x+np.sin(d)*z)*f*2*math.pi/2+p) for d, p, f, a in _w) / 2.2

CABIN_Y = 1.2
def fields_exact(x, z):
    x, z = np.asarray(x, float), np.asarray(z, float)
    r = np.hypot(x, z)
    ds, dp = dist_poly(x, z, STREAM_S), np.minimum(np.minimum(dist_poly(x, z, PATH_S), dist_poly(x, z, PATH2_S)), dist_poly(x, z, PATH3_S)); db = dist_poly(x, z, BROOK_S)
    dcab, dmead = np.hypot(x-CABIN[0], z-CABIN[1]), np.hypot(x-MEADOW[0], z-MEADOW[1])
    dc, dpool = np.hypot(x-CLEARING[0], z-CLEARING[1]), np.hypot(x-POOL[0], z-POOL[1])
    n = noise(x, z)
    flat = np.minimum(np.minimum(smooth(CLEAR_R*.7, CLEAR_R*1.8, dc), smooth(MEADOW_R*.7, MEADOW_R*1.7, dmead)), smooth(3.5, 13, np.minimum(ds, dpool-POOL_R)))
    h = n*1.7*(.18+.82*flat) + .5*flat
    h += smooth(62, 92, r)*n*1.6 + smooth(94, 138, r)*21 + smooth(98, 140, r)*n*4
    # stream mouth stays open through the rim
    h = h - (smooth(94, 138, r)*21)*(1-smooth(4, 30, ds))
    # north plateau above the waterfall
    lateral = 1 - smooth(28, 52, np.abs(x-2))
    h += smooth(-55.2, -58.2, z) * 8.6 * lateral * (1-smooth(94, 138, r)*.8)
    k = (1-smooth(1.2, 6.5, db)) * smooth(-56.6, -58.6, z); h = h*(1-k) + (BROOK_Y - .75 + .55*smooth(.6, 3.0, db))*k
    k = 1-smooth(CABIN_R*.85, CABIN_R*1.7, dcab); h = h*(1-k) + CABIN_Y*k
    bank = np.minimum(ds, np.maximum(dpool-POOL_R+2.6, 0)); wb = np.where(z < -56, db, 99.)
    w = 1.0 + .25*np.sin(x*.7)+.25*np.cos(z*.6)
    h = h*(smooth(2.0, 7, bank/w)*.85+.15) - 1.75*(1-smooth(.8, 3.4, bank/w))
    h -= .12*(1-smooth(.6, 2.0, dp))
    soil = np.clip((1-smooth(.7, 2.6, dp+n*.7)) + .9*(1-smooth(1.4, 3.0, wb+n*.4)) + .75*(1-smooth(6.2, 8.5, dcab+n*.8)) + .95*(1-smooth(2.2, 4.2, bank+n*.5)), 0, 1)
    wet = 1-smooth(1.8, 5.5, np.minimum(bank, wb+1.0))
    return h, soil, wet, np.minimum(ds, wb+.8), np.minimum(dp, dcab-6.8), np.minimum(dc, 1e3), dpool, r

_ax = np.linspace(-SIZE/2, SIZE/2, N); GX, GZ = np.meshgrid(_ax, _ax); GF = np.stack(np.broadcast_arrays(*fields_exact(GX, GZ)), -1)
def fields(x, z):
    """bilinear lookup in the terrain grid: fast, and exactly what the engine and the mesh use"""
    u = np.clip((np.asarray(x, float)/SIZE+.5)*(N-1), 0, N-1.001); v = np.clip((np.asarray(z, float)/SIZE+.5)*(N-1), 0, N-1.001)
    i, j = u.astype(int), v.astype(int); a, b = (u-i)[..., None], (v-j)[..., None]
    o = (GF[j,i]*(1-a)+GF[j,i+1]*a)*(1-b) + (GF[j+1,i]*(1-a)+GF[j+1,i+1]*a)*b
    return [o[..., k] for k in range(o.shape[-1])]
def height(x, z): return float(fields(np.array([x]), np.array([z]))[0][0])

# ---------------------------------------------------------------- placement
L, solid = {}, []      # solid = (x, z, radius) blockers
def put(name, x, z, s=1.0, rot=None, tilt=0.0, dy=0.0, **k):
    rot = rng.uniform(0, 2*math.pi) if rot is None else rot
    if name.startswith('rock_'):   # seat rocks on the lowest ground under their footprint
        q = (1.5 if 'small' not in name else .3)*s
        dy += .6*(min(height(x+a*q, z+b*q) for a, b in ((1,0),(-1,0),(0,1),(0,-1)))-height(x, z)) - .06*s
    L.setdefault(name, []).append([round(float(v), 3) for v in
        (x, height(x, z)+dy, z, rot, s, rng.normal(0, tilt) if tilt else 0, rng.normal(0, tilt) if tilt else 0)])
def free(x, z, r): return all((x-a)**2+(z-b)**2 > (r+c)**2 for a, b, c in solid)
def pick(names): return names[rng.integers(len(names))]

def lerp1(a, b, t): return a+(b-a)*t
# hero composition
put("cliff_b", 2, -55.6, 1.0, rot=0)
for sx, x, z, ry in [("cliff_a", -11.2, -54.6, .16), ("cliff_a", 15.2, -54.6, -.16), ("cliff_a", -23.5, -51.6, .36), ("cliff_a", 27.5, -51.6, -.36)]:
    put(sx, x, z, rng.uniform(.98, 1.1), rot=ry, dy=-.5)
for x in (-26,-15,-3,8,19,30): solid.append((x, -55, 7))
put("cliff_a", -36.5, -50, 1.0, rot=.62, dy=-2.2); put("cliff_a", 40.5, -50, 1.05, rot=-.62, dy=-2.2)
put("cabin", *CABIN, 1.0, rot=CABIN_ROT); solid.append((*CABIN, 8.5))
put("stele_a", 18.5, -1, 1.05, rot=-.75); solid.append((18.5, -1, 2))
put("cairn_a", 14.6, 1.2, 1.0, rot=.6); solid.append((14.6, 1.2, 1.4))
put("lantern_a", -10.5, 15.5, 1.0, rot=.9); solid.append((-10.5, 15.5, 1.5))
put("lantern_a", 13, -37.5, .9, rot=-.6); solid.append((13, -37.5, 1.5))
G = [("a",25,-9),("b",-8,-22+34),("c",24,16),("a",-24,-6),("b",19,-27),("c",-22,-32),("b",-14,31),("a",19,38),("c",36,-32),("a",-37,8),("b",41,5),("c",-33,-20),("a",-9,48)]
G[1] = ("b", -24, 24)
G += [("b",60,2),("a",84,30),("c",82,2),("c",-74,-12),("a",-48,-42),("b",-72,-38),("a",50,62),("b",-20,72),("c",22,76),("a",70,-28),("c",56,-58),("b",22,-78),("a",-24,-80),("c",-84,20),("a",-60,16),("b",88,58)]
for v, x, z in G:
    put("tree_giant_"+v, x, z, rng.uniform(.92, 1.15), tilt=.02); solid.append((x, z, 3.6))
put("root_arch_a", 31, -20.5, 1.25, rot=.5); solid.append((31, -20.5, 3))
put("log_a", -5, 21.5, 1.0, rot=.5, tilt=.03); solid.append((-5, 21.5, 2.6))
put("log_b", -8.5, -14, 1.1, rot=1.2, tilt=.03); solid.append((-8.5, -14, 1.5))
put("stump_a", -30.5, -9, 1.3, rot=1); solid.append((-30.5, -9, 2))
for x, z, v, s in [(-8.5,-9.5,"a",.95),(37,25,"b",1.35),(9.5,-43.5,"c",.8),(-6.5,-43,"d",.9),(21.5,-4,"b",.8),(-20,1.5,"c",.7),(29,-3,"d",1.1),(-47,-13,"b",1.2),(-66,-30,"a",1.1),(58,12,"c",.8),(12,-74,"a",1.2),(-6,-70,"d",1.0),(66,-44,"b",1.5),(-38,60,"a",1.3)]:
    put("rock_boulder_"+v, x, z, s, tilt=.05); solid.append((x, z, 2.2*s))

# objective flowers: [x, z, extra height for the snap ray, label]
FLOWERS = [(4,9,0,"La clairière","coneflower"),(16.5,4.2,0,"La stèle ancienne","coneflower"),(-8.5,-9.5,1,"Le rocher du ruisseau","coneflower"),(5.2,-44.2,0,"Le bassin de la cascade","waterlily"),
           (31,-19,0,"L'arche des racines","poppy"),(-32,25.5,0,"Le ruisseau du couchant","coneflower"),(37,25,1,"Le grand rocher","coneflower"),(-58,-22,0,"La prairie aux coquelicots","poppy"),
           (63.5,20.5,0,"Le jardin de la cabane","sunflower"),(72,16,0,"L'intérieur de la cabane","poppy"),(9,-73,0,"La source sur le plateau","sunflower"),(66,-44,1,"Le rocher de l'est","coneflower")]
for x, z, *_ in FLOWERS: solid.append((x, z, 1.3))
MENU = (10.5, 17.5); solid.append((*MENU, 1.5))

def scatter(names, count, r_obj, rmin, rmax, smin, smax, tilt=0, water=3.0, path=1.8, clear=1.0, sep=1.0, block=True, cond=None, tries=60):
    made = 0
    for _ in range(count*tries):
        if made >= count: break
        a, rr = rng.uniform(0, 2*math.pi), math.sqrt(rng.uniform(rmin**2, rmax**2))
        x, z = rr*math.cos(a), rr*math.sin(a)
        h, soil, wet, ds, dp, dc, dpool, r = [float(v[0]) for v in fields(np.array([x]), np.array([z]))]
        s = rng.uniform(smin, smax)
        if ds < water or dpool < POOL_R+water-1.5 or dp < path or dc < CLEAR_R*clear or (clear > .5 and math.hypot(x-MEADOW[0], z-MEADOW[1]) < MEADOW_R*clear) or math.hypot(x-CABIN[0], z-CABIN[1]) < 8.5: continue
        if z < -52 and abs(x-2) < 34 and h < 7: continue
        if names[0].startswith(('tree','pine','sapling')) and -47 < z < -8 and abs(x-lerp1(6, 2, (-8-z)/39)) < 8: continue   # keep the waterfall vista open
        if cond and not cond(x, z, ds, dp, dc): continue
        if not free(x, z, r_obj*s*sep): continue
        put(pick(names), x, z, s, tilt=tilt)
        if block: solid.append((x, z, r_obj*s))
        made += 1
    return made
scatter(["tree_giant_a","tree_giant_b","tree_giant_c"], 30, 3.4, 40, 98, .85, 1.15, .02, water=5, path=6)
scatter(["tree_mid_a","tree_mid_b"], 105, 1.5, 18, 98, .8, 1.25, .04, water=3.5, path=3, sep=1.6)
scatter(["pine_a","pine_b"], 90, 1.4, 48, 98, .85, 1.3, .02, path=3, sep=1.4)
scatter(["pine_a","pine_b"], 300, 1.6, 99, 146, 1.0, 1.7, .03, path=0, sep=1.2)
scatter(["sapling_a"], 100, .5, 14, 98, .7, 1.4, .06, clear=.95)
scatter(["rock_boulder_a","rock_boulder_b","rock_boulder_c","rock_boulder_d"], 75, 1.9, 16, 98, .45, 1.3, .09, water=1.2, path=2.4)
scatter(["rock_slab_a","rock_slab_b"], 42, 1.6, 12, 96, .6, 1.1, .05, water=.6, path=1.5, clear=.8)
scatter(["log_a","log_b","stump_a"], 28, 2.0, 18, 96, .7, 1.1, .04)
soft = dict(block=False)
near = lambda lo, hi: (lambda x, z, ds, dp, dc: lo < ds < hi)
scatter(["rock_small_a","rock_small_b","rock_small_c"], 190, .3, 0, 96, .5, 1.5, .2, water=0, path=0, clear=0, sep=.6, cond=near(0, 4), **soft)
scatter(["rock_small_a","rock_small_b","rock_small_c"], 280, .3, 0, 98, .4, 1.2, .2, water=1, path=.4, clear=0, sep=.6, **soft)
def clumps(names, n_clump, per, spread, r_obj, smin, smax, **kw):
    """clustered scatter: patches read as beds of flowers instead of noise"""
    c = []
    while len(c) < n_clump:
        a, rr = rng.uniform(0, 6.283), 96*math.sqrt(rng.uniform(.01, 1)); c.append((rr*math.cos(a), rr*math.sin(a)))
    c += kw.pop("fixed", [])
    for cx, cz in c:
        for _ in range(per):
            x, z = rng.normal(cx, spread), rng.normal(cz, spread)
            h, soil, wet, ds, dp, dc, dpool, r = [float(v[0]) for v in fields(np.array([x]), np.array([z]))]
            if ds < kw.get("water", 2.8) or dpool < POOL_R+1.4 or dp < kw.get("path", 1.6) or r > 102 or (z < -52 and h < 7): continue
            s = rng.uniform(smin, smax)
            if free(x, z, r_obj*s*.5): put(pick(names), x, z, s, tilt=.05)
clumps(["lupine_a","lupine_b"], 58, 22, 1.9, .3, .7, 1.25, fixed=[(-7,5),(13,14),(-3,-24),(-24,14),(12,-34),(17,8),(1,27),(-9,-1),(-6,18)])
clumps(["whiteflower_a"], 60, 18, 1.7, .25, .7, 1.3, fixed=[(0,3),(9,4),(8,22),(-4,12),(12,-6),(4,-33),(-26,9)])
clumps(["fern_a","fern_b"], 125, 9, 2.3, .7, .6, 1.4, path=2.2, water=2.6, fixed=[(22,2),(-9,-18),(27,-14),(-13,20),(-7,-40),(12,-46)])
clumps(["broadleaf_a"], 130, 11, 2.0, .3, .6, 1.4)
clumps(["bush_a"], 105, 4, 2.4, .9, .7, 1.4, path=3.2, water=3.4)
clumps(["mushroom_a"], 46, 6, .8, .2, .5, 1.2)
clumps(["clover_a"], 110, 5, 1.6, .5, .7, 1.3)
clumps(["poppywild_a"], 16, 9, 2.0, .4, .7, 1.3, fixed=[(-58+9*math.cos(i*.9)*(.4+.6*(i%3)/2), -22+9*math.sin(i*.9)*(.4+.6*(i%3)/2)) for i in range(14)])
clumps(["daisy_a"], 34, 9, 1.8, .35, .7, 1.3, fixed=[(66,27),(61,15),(-52,-27),(-64,-16),(0,12)])
clumps(["foxglove_a"], 30, 7, 1.3, .3, .8, 1.3, path=2.2, fixed=[(80,24),(64,8),(-45,-30),(25,-5)])
clumps(["forgetmenot_a"], 40, 8, 1.2, .3, .7, 1.4, water=1.6)
clumps(["bluebell_a"], 48, 14, 1.6, .25, .7, 1.2, fixed=[(-15,26),(27,-2),(-27,-14),(18,-20)])
def around(names, hosts, per, r0, r1, smin, smax):
    """small debris gathered at the foot of trees and rocks, where it collects in nature"""
    for h in hosts:
        for x0, _, z0, _, s0, *_ in list(L.get(h, [])):
            if math.hypot(x0, z0) > 98: continue
            for _ in range(rng.poisson(per)):
                a, r = rng.uniform(0, 6.283), rng.uniform(r0, r1)*s0
                x, z = x0+r*math.cos(a), z0+r*math.sin(a)
                _, _, _, ds, dp, _, dpool, _ = [float(v[0]) for v in fields(np.array([x]), np.array([z]))]
                if ds > 3 and dp > 1.2 and dpool > POOL_R+1.5: put(pick(names), x, z, rng.uniform(smin, smax), tilt=.04)
T3 = ["tree_giant_a","tree_giant_b","tree_giant_c"]; T2 = ["tree_mid_a","tree_mid_b"]; RB = ["rock_boulder_a","rock_boulder_b","rock_boulder_c","rock_boulder_d"]
around(["leaflitter_a"], T3, 7, 3, 9, .8, 1.5); around(["leaflitter_a"], T2, 2.5, 1, 4.5, .7, 1.3)
around(["twigs_a"], T3, 4, 3, 8, .8, 1.4); around(["twigs_a"], T2, 1.2, 1, 4, .7, 1.2)
around(["mossclump_a"], T3, 5, 2.6, 6, .6, 1.4); around(["mossclump_a"], RB, 3, 1.4, 2.8, .5, 1.2)
scatter(["pebbles_a"], 110, .6, 0, 96, .7, 1.4, .04, water=0, path=0, clear=0, sep=.4, cond=lambda x, z, ds, dp, dc: 2.2 < ds < 5.5, block=False)
scatter(["pebbles_a"], 90, .6, 0, 96, .6, 1.2, .04, water=2, path=.3, clear=0, sep=.4, cond=lambda x, z, ds, dp, dc: dp < 2.4, block=False)

# floating lily pads in the pool and in calm bends of the stream
for i in range(46):
    if i < 16: a, q = rng.uniform(0, 6.283), rng.uniform(2.6, 5.4); x, z = POOL[0]+q*math.cos(a), POOL[1]+q*math.sin(a)+.6
    else: k = rng.integers(20, len(STREAM_S)-60); x, z = STREAM_S[k]+rng.normal(0, 1.0, 2)
    if height(x, z) < -1.0 and math.hypot(x-5.2, z+44.2) > 1.2 and math.hypot(x-2, z+53) > 5: L.setdefault("lilypad_a", []).append([round(float(x),3), -.64, round(float(z),3), round(rng.uniform(0,6.28),3), round(rng.uniform(.6,1.1),3), 0, 0])

# keep the view of the cabin front open (removed after placement so the rest of the forest does not move)
def blocks_front(x, z): dx, dz = x-CABIN[0], z-CABIN[1]; f = dx*math.sin(CABIN_ROT)+dz*math.cos(CABIN_ROT); r = dx*math.cos(CABIN_ROT)-dz*math.sin(CABIN_ROT); return 0 < f < 24 and abs(r) < 4+f*.42
for nm in list(L):
    if nm.startswith(('tree','pine','sapling','bush')): L[nm] = [o for o in L[nm] if not blocks_front(o[0], o[2])]

# ---------------------------------------------------------------- mesh, fields
xs = np.linspace(-SIZE/2, SIZE/2, N); X, Z = np.meshgrid(xs, xs)       # row = z, col = x
H, SOIL, WET = GF[..., 0], GF[..., 1], GF[..., 2]
AO = np.ones_like(H)
for nm, rad, k in [("tree_giant_a",4.5,.6),("tree_giant_b",4.5,.6),("tree_giant_c",4.5,.6),("tree_mid_a",2.2,.5),("tree_mid_b",2.2,.5),("rock_boulder_a",2.8,.5),("rock_boulder_b",2.8,.5),("rock_boulder_c",2.8,.5),("rock_boulder_d",2.8,.5),("bush_a",1.4,.35)]:
    for x, y, z, _, s, *_ in L.get(nm, []):
        AO *= 1-k*np.exp(-((X-x)**2+(Z-z)**2)/(rad*s)**2)
# no grass or litter light under the cabin floor
SOIL = np.maximum(SOIL, 1-smooth(6.0, 7.2, np.hypot(X-CABIN[0], Z-CABIN[1])))
np.stack([H, SOIL, WET, AO], -1).astype("<f4").tofile(os.path.join(PUB, "field.bin"))

bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new("terrain")
V = np.stack([X, -Z, H], -1).reshape(-1, 3)
i = np.arange(N*N).reshape(N, N); a, b, c, d = i[:-1,:-1], i[:-1,1:], i[1:,1:], i[1:,:-1]
F = np.concatenate([np.stack([a,d,b], -1).reshape(-1,3), np.stack([b,d,c], -1).reshape(-1,3)])
me.from_pydata(V.tolist(), [], F.tolist())
col = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
col.data.foreach_set("color", np.stack([SOIL, WET, AO, np.ones_like(AO)], -1).astype("f4").ravel())
me.shade_smooth()
ob = bpy.data.objects.new("terrain", me); bpy.context.collection.objects.link(ob)
mt = bpy.data.materials.new("ground_terrain"); me.materials.append(mt)
bpy.ops.export_scene.gltf(filepath=os.path.join(PUB, "models/terrain.glb"), export_yup=True, export_apply=True,
    export_vertex_color="ACTIVE", export_all_vertex_colors=True, export_materials="PLACEHOLDER", export_texcoords=False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "blender/level.blend"))
json.dump(dict(size=SIZE, n=N, sun=SUN.tolist(), spawn=[5, 41], menu=list(MENU), clearing=CLEARING.tolist(),
    pool=[*POOL.tolist(), POOL_R], stream=STREAM_S[::4].round(2).tolist(), brook=BROOK_S[::4].round(2).tolist(), brookY=BROOK_Y, radius=100,
    paths=[q[::6].round(1).tolist() for q in (PATH_S, PATH2_S, PATH3_S)], cabin=[*CABIN.tolist(), CABIN_ROT], flowers=[list(f) for f in FLOWERS], objects=L),
    open(os.path.join(PUB, "layout.json"), "w"), ensure_ascii=False, separators=(",", ":"))

# ---------------------------------------------------------------- tileable ground textures
if "tex" not in ONLY:
    print("LEVEL OK", {k: len(v) for k, v in L.items()}); sys.exit(0)
T = 1024
fy, fx = np.meshgrid(np.fft.fftfreq(T)*T, np.fft.rfftfreq(T)*T, indexing="ij"); FR = np.hypot(fx, fy); FR[0,0] = 1
def tex_noise(beta, lo=1, hi=400):
    s = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(T, T))) * FR**(-beta/2-.5) * (FR >= lo) * (FR <= hi), s=(T, T))
    s = (s-s.mean())/s.std(); return np.clip(s*.22+.5, 0, 1)
def lerp(a, b, t): return np.asarray(a)*(1-t[..., None]) + np.asarray(b)*t[..., None]
def stamp(img, hgt, n, lmin, lmax, asp, cols, lift, blade=False):
    for _ in range(n):
        l = rng.uniform(lmin, lmax); w = l*asp*rng.uniform(.7, 1.2); a = rng.uniform(0, 6.283); cx, cy = rng.integers(0, T, 2)
        R = int(l)+2; g = np.arange(-R, R+1); gx, gy = np.meshgrid(g, g)
        u, v = (gx*math.cos(a)+gy*math.sin(a))/l, (-gx*math.sin(a)+gy*math.cos(a))/w
        prof = np.clip(1-u*u, 0, 1)**(1.0 if not blade else .7); m = np.clip((prof-np.abs(v))*w*.8, 0, 1)
        iy, ix = np.ix_((cy+g) % T, (cx+g) % T)
        c = np.array(cols[rng.integers(len(cols))])*rng.uniform(.75, 1.2)
        shade = (.82+.3*np.clip(v*.5+.5, 0, 1)) * (1-.18*np.exp(-(v*6)**2))
        img[iy, ix] = img[iy, ix]*(1-m[..., None]) + (c*shade[..., None])*m[..., None]
        hgt[iy, ix] = np.maximum(hgt[iy, ix]*(1-m*.4), m*(lift+.25*prof))
def normal(h, k):
    gx = (np.roll(h, -1, 1)-np.roll(h, 1, 1))*k; gy = (np.roll(h, -1, 0)-np.roll(h, 1, 0))*k
    n = np.stack([-gx, -gy, np.ones_like(h)], -1); return n/np.linalg.norm(n, axis=-1, keepdims=True)*.5+.5
def save(a, name, linear=False):
    im = bpy.data.images.new(name, T, T, alpha=False, float_buffer=False)
    im.colorspace_settings.name = "Non-Color" if linear else "sRGB"
    im.pixels.foreach_set(np.dstack([np.clip(a, 0, 1), np.ones((T, T))]).astype("f4").ravel())
    im.filepath_raw = os.path.join(PUB, "textures", name+".jpg"); im.file_format = "JPEG"; im.save()
# values below are display-referred sRGB
big, mid, fine = tex_noise(2.2, 1, 40), tex_noise(1.4, 6, 200), tex_noise(.4, 60)
g = lerp((.17,.25,.09), (.36,.45,.16), big*.6+mid*.5-.05)*(.8+.4*fine[..., None]); gh = mid*.3+fine*.2
g *= .72
stamp(g, gh, 9000, 8, 20, .09, [(.22,.31,.10),(.29,.37,.13),(.17,.26,.09),(.35,.38,.17)], .4, True)
save(g, "grass"); save(normal(gh, 2.4), "grass_n", True)
s = lerp((.33,.25,.17), (.60,.49,.35), big*.7+mid*.4-.05)*(.84+.32*fine[..., None]); sh = mid*.55+fine*.25
stamp(s, sh, 700, 5, 17, .75, [(.56,.50,.42),(.45,.41,.36),(.66,.58,.46),(.38,.31,.25)], .7)
stamp(s, sh, 160, 14, 36, .06, [(.34,.25,.17),(.45,.34,.22)], .7, True)
save(s, "soil"); save(normal(sh, 3.0), "soil_n", True)
q = lerp((.19,.17,.09), (.35,.30,.15), big*.6+mid*.5)*(.8+.4*fine[..., None]); qh = mid*.3+fine*.2
stamp(q, qh, 2600, 14, 36, .42, [(.42,.27,.13),(.52,.36,.17),(.34,.33,.14),(.26,.30,.12),(.30,.20,.12),(.48,.42,.20)], .5)
save(q, "litter")
# moss: thousands of tiny feathery stars over soft cushions, height kept in the albedo so edges break up organically
cush = tex_noise(1.8, 5, 30); m = lerp((.10,.15,.04), (.27,.35,.10), cush*.9+fine*.2); mh = cush*.7+fine*.1
def star(n, rmin, rmax):
    for _ in range(n):
        r = rng.uniform(rmin, rmax); R = int(r)+2; k = rng.integers(5, 8); ph = rng.uniform(0, 6.283); cx, cy = rng.integers(0, T, 2)
        gg = np.arange(-R, R+1); gx, gy = np.meshgrid(gg, gg); d = np.hypot(gx, gy)/r; an = np.arctan2(gy, gx)*k+ph
        w = np.clip((1-d)*1.6, 0, 1)*np.clip(np.cos(an)*1.4+.75-d*.5, 0, 1); iy, ix = np.ix_((cy+gg) % T, (cx+gg) % T)
        base = cush[cy, cx]; c = np.array((.30,.40,.10))*(.55+.75*base)*rng.uniform(.8, 1.25)*np.array((rng.uniform(.85, 1.3), 1, rng.uniform(.7, 1.1)))
        tip = (.72+.5*np.exp(-(d*2.2)**2))[..., None]
        m[iy, ix] = m[iy, ix]*(1-w[..., None]*.9) + c*tip*w[..., None]*.9
        mh[iy, ix] = np.maximum(mh[iy, ix], w*(.35+.5*base)*(1.15-d*.6))
star(16000, 5, 11)
save(m, "moss"); save(normal(mh, 3.2), "moss_n", True); save(normal(qh, 2.6), "litter_n", True)
print("LEVEL OK", {k: len(v) for k, v in L.items()})
