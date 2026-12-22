"""Level: terrain mesh, height/mask field, ground textures and the placement of every object.
All coordinates here are glTF/three space (x, y up, z); converted to Blender (x, -z, y) only when meshing.
Run: Blender -b --factory-startup -P blender/level.py"""
import bpy, json, math, os
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, "public")
rng = np.random.default_rng(7)

SIZE, N = 220.0, 257                      # terrain extent and grid resolution
SUN = np.array([0.42, 0.66, -0.62]); SUN /= np.linalg.norm(SUN)
CLEARING, CLEAR_R = np.array([4.0, 8.0]), 15.0
POOL, POOL_R = np.array([2.0, -46.5]), 7.0
STREAM = np.array([[2,-47],[-3,-38],[-11,-28],[-15,-17],[-13,-5],[-18,7],[-29,16],[-40,28],[-52,44],[-74,66],[-100,90]], float)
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
STREAM_S, PATH_S = spline(STREAM), spline(PATH)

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

def fields(x, z):
    x, z = np.asarray(x, float), np.asarray(z, float)
    r = np.hypot(x, z)
    ds, dp = dist_poly(x, z, STREAM_S), dist_poly(x, z, PATH_S)
    dc, dpool = np.hypot(x-CLEARING[0], z-CLEARING[1]), np.hypot(x-POOL[0], z-POOL[1])
    n = noise(x, z)
    flat = np.minimum(smooth(CLEAR_R*.7, CLEAR_R*1.8, dc), smooth(3.5, 13, np.minimum(ds, dpool-POOL_R)))
    h = n*1.7*(.18+.82*flat) + .5*flat
    h += smooth(54, 96, r)*19 + smooth(60, 100, r)*n*4
    # stream mouth stays open through the rim
    h = h*(smooth(2, 26, ds)*.9+.1) if False else h - (smooth(54, 96, r)*19)*(1-smooth(4, 30, ds))
    # north plateau above the waterfall
    lateral = 1 - smooth(27, 44, np.abs(x-2))
    h += smooth(-55.2, -58.2, z) * 8.6 * lateral * (1-smooth(54, 96, r)*.8)
    bank = np.minimum(ds, np.maximum(dpool-POOL_R+2.6, 0))
    w = 1.0 + .25*np.sin(x*.7)+.25*np.cos(z*.6)
    h = h*(smooth(2.0, 7, bank/w)*.85+.15) - 1.75*(1-smooth(.8, 3.4, bank/w))
    h -= .12*(1-smooth(.6, 2.0, dp))
    soil = np.clip((1-smooth(.7, 2.6, dp+n*.7)) + .95*(1-smooth(2.2, 4.2, bank+n*.5)), 0, 1)
    wet = 1-smooth(1.8, 5.5, bank)
    return h, soil, wet, ds, dp, dc, dpool, r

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
put("stele_a", 18.5, -1, 1.05, rot=-.75); solid.append((18.5, -1, 2))
put("cairn_a", 14.6, 1.2, 1.0, rot=.6); solid.append((14.6, 1.2, 1.4))
put("lantern_a", -10.5, 15.5, 1.0, rot=.9); solid.append((-10.5, 15.5, 1.5))
put("lantern_a", 13, -37.5, .9, rot=-.6); solid.append((13, -37.5, 1.5))
G = [("a",25,-9),("b",-8,-22+34),("c",24,16),("a",-24,-6),("b",19,-27),("c",-22,-32),("b",-14,31),("a",19,38),("c",36,-32),("a",-37,8),("b",41,5),("c",-33,-20),("a",-9,48)]
G[1] = ("b", -24, 24)
for v, x, z in G:
    put("tree_giant_"+v, x, z, rng.uniform(.92, 1.15), tilt=.02); solid.append((x, z, 3.6))
put("root_arch_a", 31, -20.5, 1.25, rot=.5); solid.append((31, -20.5, 3))
put("log_a", -5, 21.5, 1.0, rot=.5, tilt=.03); solid.append((-5, 21.5, 2.6))
put("log_b", -8.5, -14, 1.1, rot=1.2, tilt=.03); solid.append((-8.5, -14, 1.5))
put("stump_a", -30.5, -9, 1.3, rot=1); solid.append((-30.5, -9, 2))
for x, z, v, s in [(-8.5,-9.5,"a",.95),(37,25,"b",1.35),(9.5,-43.5,"c",.8),(-6.5,-43,"d",.9),(21.5,-4,"b",.8),(-20,1.5,"c",.7),(29,-3,"d",1.1)]:
    put("rock_boulder_"+v, x, z, s, tilt=.05); solid.append((x, z, 2.2*s))

# objective flowers: [x, z, extra height for the snap ray, label]
FLOWERS = [(4,9,0,"La clairière"),(16.5,4.2,0,"La stèle ancienne"),(-8.5,-9.5,1,"Le rocher du ruisseau"),(8.5,-39.5,0,"La cascade"),
           (31,-19,0,"L'arche des racines"),(-27.2,-5.6,0,"La vieille souche"),(-32,25.5,0,"Le ruisseau du couchant"),(37,25,1,"Le grand rocher")]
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
        if ds < water or dpool < POOL_R+water-1.5 or dp < path or dc < CLEAR_R*clear: continue
        if z < -52 and abs(x-2) < 34 and h < 7: continue
        if names[0].startswith(('tree','pine','sapling')) and -47 < z < -8 and abs(x-lerp1(6, 2, (-8-z)/39)) < 8: continue   # keep the waterfall vista open
        if cond and not cond(x, z, ds, dp, dc): continue
        if not free(x, z, r_obj*s*sep): continue
        put(pick(names), x, z, s, tilt=tilt)
        if block: solid.append((x, z, r_obj*s))
        made += 1
    return made
scatter(["tree_giant_a","tree_giant_b","tree_giant_c"], 14, 3.4, 40, 62, .85, 1.15, .02, water=5, path=6)
scatter(["tree_mid_a","tree_mid_b"], 52, 1.5, 18, 66, .8, 1.25, .04, water=3.5, path=3, sep=1.6)
scatter(["pine_a","pine_b"], 34, 1.4, 46, 66, .85, 1.3, .02, path=3, sep=1.4)
scatter(["pine_a","pine_b"], 170, 1.5, 66, 104, 1.0, 1.7, .03, path=0, sep=1.2)
scatter(["sapling_a"], 46, .5, 14, 62, .7, 1.4, .06, clear=.95)
scatter(["rock_boulder_a","rock_boulder_b","rock_boulder_c","rock_boulder_d"], 34, 1.9, 16, 64, .45, 1.3, .09, water=1.2, path=2.4)
scatter(["rock_slab_a","rock_slab_b"], 20, 1.6, 12, 60, .6, 1.1, .05, water=.6, path=1.5, clear=.8)
scatter(["log_a","log_b","stump_a"], 12, 2.0, 18, 60, .7, 1.1, .04)
soft = dict(block=False)
near = lambda lo, hi: (lambda x, z, ds, dp, dc: lo < ds < hi)
scatter(["rock_small_a","rock_small_b","rock_small_c"], 130, .3, 0, 60, .5, 1.5, .2, water=0, path=0, clear=0, sep=.6, cond=near(0, 4), **soft)
scatter(["rock_small_a","rock_small_b","rock_small_c"], 140, .3, 0, 62, .4, 1.2, .2, water=1, path=.4, clear=0, sep=.6, **soft)
def clumps(names, n_clump, per, spread, r_obj, smin, smax, **kw):
    """clustered scatter: patches read as beds of flowers instead of noise"""
    c = []
    while len(c) < n_clump:
        a, rr = rng.uniform(0, 6.283), 60*math.sqrt(rng.uniform(.01, 1)); c.append((rr*math.cos(a), rr*math.sin(a)))
    c += kw.pop("fixed", [])
    for cx, cz in c:
        for _ in range(per):
            x, z = rng.normal(cx, spread), rng.normal(cz, spread)
            h, soil, wet, ds, dp, dc, dpool, r = [float(v[0]) for v in fields(np.array([x]), np.array([z]))]
            if ds < kw.get("water", 2.8) or dpool < POOL_R+1.4 or dp < kw.get("path", 1.6) or r > 66 or (z < -52 and h < 7): continue
            s = rng.uniform(smin, smax)
            if free(x, z, r_obj*s*.5): put(pick(names), x, z, s, tilt=.05)
clumps(["lupine_a","lupine_b"], 30, 24, 1.9, .3, .7, 1.25, fixed=[(-7,5),(13,14),(-3,-24),(-24,14),(12,-34),(17,8),(1,27),(-9,-1),(-6,18)])
clumps(["whiteflower_a"], 34, 20, 1.7, .25, .7, 1.3, fixed=[(0,3),(9,4),(8,22),(-4,12),(12,-6),(4,-33),(-26,9)])
clumps(["fern_a","fern_b"], 56, 9, 2.3, .7, .6, 1.4, path=2.2, water=2.6, fixed=[(22,2),(-9,-18),(27,-14),(-13,20),(-7,-40),(12,-46)])
clumps(["broadleaf_a"], 70, 13, 2.0, .3, .6, 1.4)
clumps(["bush_a"], 50, 4, 2.4, .9, .7, 1.4, path=3.2, water=3.4)
clumps(["mushroom_a"], 22, 6, .8, .2, .5, 1.2)

# ---------------------------------------------------------------- mesh, fields
xs = np.linspace(-SIZE/2, SIZE/2, N); X, Z = np.meshgrid(xs, xs)       # row = z, col = x
H, SOIL, WET, *_ = fields(X, Z)
AO = np.ones_like(H)
for nm, rad, k in [("tree_giant_a",4.5,.6),("tree_giant_b",4.5,.6),("tree_giant_c",4.5,.6),("tree_mid_a",2.2,.5),("tree_mid_b",2.2,.5),("rock_boulder_a",2.8,.5),("rock_boulder_b",2.8,.5),("rock_boulder_c",2.8,.5),("rock_boulder_d",2.8,.5),("bush_a",1.4,.35)]:
    for x, y, z, _, s, *_ in L.get(nm, []):
        AO *= 1-k*np.exp(-((X-x)**2+(Z-z)**2)/(rad*s)**2)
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
    pool=[*POOL.tolist(), POOL_R], stream=STREAM_S[::4].round(2).tolist(), flowers=[list(f) for f in FLOWERS], objects=L),
    open(os.path.join(PUB, "layout.json"), "w"), ensure_ascii=False, separators=(",", ":"))

# ---------------------------------------------------------------- tileable ground textures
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
stamp(g, gh, 5200, 12, 34, .11, [(.30,.42,.14),(.40,.50,.18),(.22,.34,.12),(.47,.52,.22)], .5, True)
save(g, "grass"); save(normal(gh, 2.4), "grass_n", True)
s = lerp((.33,.25,.17), (.60,.49,.35), big*.7+mid*.4-.05)*(.84+.32*fine[..., None]); sh = mid*.55+fine*.25
stamp(s, sh, 700, 5, 17, .75, [(.56,.50,.42),(.45,.41,.36),(.66,.58,.46),(.38,.31,.25)], .7)
stamp(s, sh, 160, 14, 36, .06, [(.34,.25,.17),(.45,.34,.22)], .7, True)
save(s, "soil"); save(normal(sh, 3.0), "soil_n", True)
q = lerp((.19,.17,.09), (.35,.30,.15), big*.6+mid*.5)*(.8+.4*fine[..., None]); qh = mid*.3+fine*.2
stamp(q, qh, 2600, 14, 36, .42, [(.42,.27,.13),(.52,.36,.17),(.34,.33,.14),(.26,.30,.12),(.30,.20,.12),(.48,.42,.20)], .5)
save(q, "litter"); save(normal(qh, 2.6), "litter_n", True)
print("LEVEL OK", {k: len(v) for k, v in L.items()})
