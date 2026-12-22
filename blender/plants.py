"""plants.glb - run: Blender -b --factory-startup -P blender/plants.py   (see docs/CONTRACT.md)
Blender space while modelling: +Z up, front = -Y."""
import bpy, os, sys, math
import numpy as np
from mathutils import Vector, Matrix
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import plants_atlas as AT
PI = math.pi; TAU = 2 * PI; UP = Vector((0, 0, 1)); GA = PI * (3 - 5 ** .5)
cos, sin = math.cos, math.sin
lerp = lambda a, b, t: a + (b - a) * t
clamp = lambda x, a=0., b=1.: max(a, min(b, x))
def smooth(a, b, x): t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t)
def lin(r, g, b): return Vector([((c / 255 + .055) / 1.055) ** 2.4 if c > 10 else c / 255 / 12.92 for c in (r, g, b)])
def grad(stops, t):
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if t <= b: return ca.lerp(cb, clamp((t - a) / (b - a)))
    return stops[-1][1]
def uvr(slot, u, v):  # u,v 0..1 inside slot, v up
    x0, y0, x1, y1 = AT.SLOTS[slot]; x0 += 2; y0 += 2; x1 -= 2; y1 -= 1      # inset: no bleeding from neighbours / wrap
    return ((x0 + u * (x1 - x0)) / 1024, 1 - (y1 - v * (y1 - y0)) / 1024)
WHITE = Vector((1, 1, 1))

class Geo:
    def __init__(s, uv=False): s.v = []; s.n = []; s.c = []; s.w = []; s.t = []; s.f = []; s.uv = uv
    def add(s, p, n, c, w, t=(0, 0)):
        s.v.append(Vector(p)); s.n.append(Vector(n).normalized()); s.c.append(Vector(c)); s.w.append(clamp(w)); s.t.append(t); return len(s.v) - 1
    def tri(s, a, b, c):
        g = (s.v[b] - s.v[a]).cross(s.v[c] - s.v[a])
        if g.length < 1e-10: return
        s.f.append((a, b, c) if g.dot(s.n[a] + s.n[b] + s.n[c]) >= 0 else (a, c, b))
    def quad(s, a, b, c, d): s.tri(a, b, c); s.tri(a, c, d)
    def grid(s, rows, close=False):
        for A, B in zip(rows, rows[1:]):
            n = len(A)
            for i in range(n if close else n - 1):
                j = (i + 1) % n
                if len(B) == 1: s.tri(A[i], A[j], B[0])
                elif i % 2 or close: s.quad(A[i], A[j], B[j], B[i])
                else: s.tri(A[i], A[j], B[i]); s.tri(A[j], B[j], B[i])
    def tube(s, pts, rad, sides, colf, wf, uv=(0, 0), tip=True, nup=0.):
        T0 = (pts[1] - pts[0]).normalized(); X = T0.orthogonal().normalized(); rows = []
        for i, p in enumerate(pts):
            T = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            X = (X - T * X.dot(T)).normalized(); Y = T.cross(X); t = i / (len(pts) - 1)
            if tip and i == len(pts) - 1: rows.append([s.add(p, T, colf(t, 0), wf(t), uv)]); break
            rows.append([s.add(p + (X * cos(a) + Y * sin(a)) * rad(t), X * cos(a) + Y * sin(a) + UP * nup, colf(t, a), wf(t), uv) for a in [TAU * k / sides for k in range(sides)]])
        s.grid(rows, True)

COUNTS = {}
def obj(name, g, mat, parent, smooth_normals=False):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in g.v], [], g.f); me.validate(clean_customdata=False)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    if g.uv:
        l = me.uv_layers.new(name='UVMap'); li = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', li)
        l.data.foreach_set('uv', np.array(g.t, np.float32)[li].ravel())
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.clip(np.array([(*c, 1) for c in g.c], np.float32), 0, 1).ravel())
    me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
    me.attributes.new('_WIND', 'FLOAT', 'POINT').data.foreach_set('value', np.array(g.w, np.float32))
    if not smooth_normals: me.normals_split_custom_set_from_vertices([tuple(n) for n in g.n])
    me.materials.append(mat); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.parent = parent
    r = parent.name; COUNTS[r] = COUNTS.get(r, 0) + len(me.polygons); return o
def root(name):
    o = bpy.data.objects.new(name, None); o.empty_display_size = .1; bpy.context.scene.collection.objects.link(o); return o

def material(name, rough, image=None, emit=None):
    m = bpy.data.materials.new(name); m.use_backface_culling = False; nt = m.node_tree; N = nt.nodes; L = nt.links
    b = next(n for n in N if n.type == 'BSDF_PRINCIPLED'); b.inputs['Roughness'].default_value = rough; b.inputs['Specular IOR Level'].default_value = .35
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'Color'
    if image:
        t = N.new('ShaderNodeTexImage'); t.image = image
        x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1
        L.new(t.outputs['Color'], x.inputs[6]); L.new(vc.outputs['Color'], x.inputs[7]); L.new(x.outputs[2], b.inputs['Base Color'])
        r = N.new('ShaderNodeMath'); r.operation = 'GREATER_THAN'; r.inputs[1].default_value = .4
        L.new(t.outputs['Alpha'], r.inputs[0]); L.new(r.outputs[0], b.inputs['Alpha'])
    else: L.new(vc.outputs['Color'], b.inputs['Base Color'])
    if emit: b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = 1
    return m

# ---------------------------------------------------------------- generic leaf: strip bent along a curve
def curve(p, az, e0, e1, L, n, pw=1., wob=0., ph=0.):
    """points + frames; elevation goes e0->e1 (rad), az wobbles"""
    out = []; p = Vector(p)
    for i in range(n + 1):
        t = i / n; e = lerp(e0, e1, t ** pw); a = az + wob * sin(t * 3 + ph) * t
        T = Vector((cos(a) * cos(e), sin(a) * cos(e), sin(e))); S = Vector((-sin(a), cos(a), 0)); out.append((p.copy(), T, S, S.cross(T) * -1))
        p = p + T * (L / n)
    return out
def blade(g, fr, hw, uv, colf, wf, fold=.35, curl=0., m=1, roll=0., nup=.6, nout=.25):
    """strip with midrib; uv(side,x,t)->uv ; hw(t) half width"""
    rows = []; n = len(fr) - 1
    for i, (p, T, S, N) in enumerate(fr):
        t = i / n; r = roll * t; S2 = S * cos(r) + N * sin(r); N2 = N * cos(r) - S * sin(r); row = []
        for j in range(-m, m + 1):
            x = abs(j) / m; sg = (j > 0) - (j < 0); w = hw(t)
            pos = p + S2 * (sg * x * w * cos(fold)) + N2 * (x * w * sin(fold) - curl * w * x * x)
            nn = N2 + S2 * (-sg * .25 * fold) + UP * nup + Vector((p.x, p.y, 0)).normalized() * nout
            row.append(g.add(pos, nn, colf(t, x), wf(t), uv(sg, x, t)))
        rows.append(row)
    g.grid(rows)

# ---------------------------------------------------------------- ferns
def fern(name, slot, seed, nf, L, hw, elev, seg, crozier):
    r = np.random.default_rng(seed); ro = root(name); g = Geo(True)
    x0, x1 = AT.SLOTS[slot][0] / 1024, AT.SLOTS[slot][2] / 1024
    for k in range(nf):
        inner = k >= nf * .62; az = k * GA + r.uniform(-.2, .2)
        ln = L * (r.uniform(.62, .78) if inner else r.uniform(.88, 1.08)); e0 = math.radians(r.uniform(74, 84) if inner else r.uniform(*elev)); e1 = math.radians(r.uniform(-5, 25) if inner else r.uniform(-52, -30))
        tint = grad([(0, Vector((.60, .74, .62))), (.5, Vector((.8, .9, .66))), (1, Vector((1, 1, .72)))], (.55 if inner else 0) + r.uniform(0, .45))
        fr = curve((cos(az) * .035, sin(az) * .035, -.04), az, e0, e1, ln, seg, 1.15, r.uniform(-.35, .35), r.uniform(0, 3))
        ao = lambda t, x: tint * lerp(.26, 1., smooth(0, .5, t)) * lerp(.78, 1, x)
        wf = lambda t: t ** 1.5
        blade(g, fr, lambda t: hw * ln / L * (1 - .1 * t), lambda s, x, t: (x0 + .0018 + x * (x1 - x0 - .003), .003 + t * .993), ao, wf, .42, .42, 2, r.uniform(-.5, .5))
        pts = [f[0] - f[3] * .003 for f in fr[:-2]][::1]
        g.tube(pts, lambda t: lerp(.0125, .004, t), 3, lambda t, a: Vector((.9, .82, .6)) * lerp(.3, .95, smooth(0, .4, t)), lambda t: (t * (len(pts) - 1) / seg) ** 1.5, uvr('green', .5, .5), True, .3)
    for k in range(crozier):                                   # unrolling fiddleheads
        az = r.uniform(0, TAU); h = r.uniform(.34, .5); D = Vector((cos(az), sin(az), 0)); b = D * .05; pts = [b + UP * -.03, b + D * .02 + UP * h * .5, b + D * .05 + UP * h]
        R = .055; c = pts[-1] + D * R
        for i in range(1, 11): a = PI - i * .78; q = R * (1 - i / 12.5); pts.append(c + D * cos(a) * q + UP * sin(a) * q)
        g.tube(pts, lambda t: .013 * (1 - .45 * t), 3, lambda t, a: Vector((.82, .95, .5)) * lerp(.35, 1, smooth(0, .5, t)), lambda t: t * .5, uvr('green', .5, .6))
    obj(name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- bush: sprig cards on a mounded crown, spherical normals
def bush():
    r = np.random.default_rng(5); ro = root('bush_a'); g = Geo(True); C = Vector((0, 0, .32)); n = 132
    dirs = []
    for i in range(n):
        z = 1 - (i + .5) / n * 1.22; a = i * GA; q = math.sqrt(max(0, 1 - z * z)); dirs.append(Vector((q * cos(a), q * sin(a), z)))
    for i, d in enumerate(dirs):
        d = (d + Vector(r.uniform(-.16, .16, 3))).normalized(); lump = 1 + .16 * sin(d.x * 4 + 1) * cos(d.y * 5) + .1 * sin(d.z * 7 + d.x * 3)
        shell = 1 if i % 4 else .72
        c = C + Vector((d.x * .66, d.y * .66, d.z * .60)) * lump * shell
        ln = r.uniform(.33, .45); T = (d + UP * .38 + Vector(r.uniform(-.35, .35, 3))).normalized()
        if c.z < .16: c.z = .16
        S = T.cross(d + UP * .5 + Vector(r.uniform(-.3, .3, 3))).normalized(); N = S.cross(T); N = N if N.dot(d + UP * .3) > 0 else -N
        base = c - T * ln * .62; slot = 'sprigA' if i % 3 else 'sprigB'
        h = clamp((c.z) / .95); tint = Vector((.62, .78, .66)).lerp(Vector((1, 1, .8)), clamp(h * .8 + r.uniform(-.25, .25)))
        fr = [(base, T, S, N), (base + T * ln * .55 + N * .025, T, S, N), (base + T * ln - N * .035, T, S, N)]
        rows = []
        for t, (p, *_) in zip((0, .55, 1), fr):
            row = []
            for x in (-1, 0, 1):
                pos = p + S * x * ln * .40 + N * (.05 * abs(x) * (1 - t * .5)); pos.z = max(pos.z, .015)
                rad = (pos - C); depth = clamp(Vector((rad.x / .7, rad.y / .7, rad.z / .66)).length)
                ao = lerp(.16, 1, depth ** 2.2) * lerp(.42, 1, smooth(-.05, .55, pos.z))
                row.append(g.add(pos, rad.normalized() + N * .25 + UP * .15, tint * ao, .15 + .6 * h * depth + .25 * t, uvr(slot, .5 + x * .5, t)))
            rows.append(row)
        g.grid(rows)
    for k in range(9):
        a = k * GA; d = Vector((cos(a) * .5, sin(a) * .5, r.uniform(.45, .8))); g.tube([Vector((cos(a) * .05, sin(a) * .05, -.06)), d * .45 + UP * .02, d], lambda t: lerp(.022, .006, t), 3, lambda t, a: WHITE * lerp(.3, .6, t), lambda t: t * .4, uvr('wood', .5, .5))
    obj('bush_a_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- lupine
def lupine(name, seed, spikes, pal, nl):
    r = np.random.default_rng(seed); ro = root(name); g = Geo(); lf = Geo(True)
    stemc = lambda t, a: lin(86, 108, 48).lerp(lin(112, 92, 104), t * .6) * lerp(.35, 1, smooth(0, .4, t))
    for x, y, H, fl, nw in spikes:
        lean = Vector((x, y, 0)) * .8 + Vector(r.uniform(-.03, .03, 3)); ax = lambda z: Vector((x, y, 0)) + lean * (z / H) ** 2 + UP * z
        g.tube([ax(H * (i / 6) * .97 - .04 * (i == 0)) for i in range(7)], lambda t: lerp(.017, .006, t), 4, stemc, lambda t: .7 * t ** 1.6)
        for k in range(nw):
            wh = 7; t = (k // wh + .5 + r.uniform(-.12, .12)) / (nw / wh); t = clamp(t); z = H * (1 - fl) + H * fl * t ** .86 * .985; c = ax(z); q = lerp(.078, .026, t ** 1.1) * r.uniform(.88, 1.12) * smooth(-.06, .04, t); R = lerp(.030, .003, t ** .9) * r.uniform(.8, 1.15)
            a = (k % wh + (k // wh) * .5) / wh * TAU + r.uniform(-.16, .16); D = Vector((cos(a), sin(a), 0)); S = Vector((-sin(a), cos(a), 0))
            el = lerp(-.25, .55, t ** 1.2) + r.uniform(-.22, .22); F = D * cos(el) + UP * sin(el); U = UP * cos(el) - D * sin(el); p = c + D * R; j = r.uniform(-.16, .12)
            tint = pal[0].lerp(pal[1], clamp(t * 1.25 - .1)) * (1 + j) * lerp(1, .9, t); W = .7 * t ** 2 + .2; nb = D * .9 + UP * .45; q *= 1.02
            rows = []                                                    # painted pea-flower card, wrapped forward along its centre line
            for v, out, wd in ((0, .98, .46), (1, .30, .60)):
                rows.append([lf.add(p + U * q * (v * 1.0 - .30) + F * q * (out - (.30 if x else 0)) + S * x * q * wd, nb + S * x * .8 + U * (v - .4) * .5, tint * (.42 if v == 0 and x == 0 else .8 if v == 0 else 1) * (1 if x == 0 else .92), W + .05 * v, uvr('pea', .5 + x * .5, v)) for x in (-1, 0, 1)])
            lf.grid(rows)
    for k in range(nl):
        a = k * GA + .5; h = (.08 + .36 * ((k * .618) % 1)) * spikes[k % len(spikes)][2]; L = r.uniform(.2, .34); D = Vector((cos(a), sin(a), 0)); x, y, H = spikes[k % len(spikes)][:3]
        b = Vector((x, y, h * .55)); e = b + D * L + UP * (h * .55 + .08); s = r.uniform(.15, .2)
        g.tube([b, b.lerp(e, .5) + UP * .03, e], lambda t: .007, 3, lambda t, a: lin(104, 130, 60) * lerp(.5, .9, t), lambda t: t * .5, tip=False)
        N = (UP + D * r.uniform(.1, .5)).normalized(); X = N.cross(D).normalized(); Y = X.cross(N); tint = Vector((.72, .86, .8)).lerp(Vector((1, 1, .85)), r.random())
        ci = lf.add(e, N + UP * .5, tint * .55, .5, uvr('palm', .5, .5)); ring = []
        for i in range(8): 
            q = TAU * i / 8 + PI / 4; m = 1 if i % 2 else math.sqrt(2); u, v = cos(q) * m, sin(q) * m
            ring.append(lf.add(e + (X * u + Y * v) * s + N * (.055 - .02 * (i % 2)), N * .6 + UP * .5 + (X * u + Y * v) * .35, tint * lerp(.62, 1, smooth(.0, .45, e.z)), .7, uvr('palm', .5 + u * .5, .5 + v * .5)))
        for i in range(8): lf.tri(ci, ring[i], ring[(i + 1) % 8])
    obj(name + '_plant', g, M['plant'], ro); obj(name + '_leaf', lf, M['leaf'], ro)

# ---------------------------------------------------------------- white umbels
def whiteflower():
    r = np.random.default_rng(8); ro = root('whiteflower_a'); g = Geo(True)
    for k in range(6):
        a = k * GA; H = (.62, .5, .56, .4, .46, .34)[k]; o = .05 + .15 * (k / 6); D = Vector((cos(a), sin(a), 0)); top = D * (o * 1.7) + UP * H; b = D * .02
        P = [b - UP * .03, b.lerp(top, .5) - D * .02, top]
        g.tube(P, lambda t: lerp(.0085, .005, t), 3, lambda t, a: Vector((.9, 1, .75)) * lerp(.3, 1, smooth(0, .6, t)), lambda t: t ** 1.5 * .7, uvr('green', .5, .5), False)
        R = lerp(.135, .095, k / 5); n = 7
        for i in range(n):
            q = i * TAU / (n - 1) + k; m = 0 if i == n - 1 else 1
            d = Vector((cos(q) * m, sin(q) * m, 0)); tilt = (UP + d * .55 + D * .12).normalized(); c = top + d * R * .80 * r.uniform(.85, 1.1) + UP * (R * (.62 - .3 * m) + r.uniform(-.014, .014)); s = R * r.uniform(.37, .47)
            X = tilt.cross(Vector((cos(q * 3), sin(q * 3), .1))).normalized(); Y = tilt.cross(X); tint = WHITE.lerp(Vector((.93, .95, .86)), r.random())
            pd = g.add(top, d + UP * .3, Vector((.9, 1, .75)) * .8, .7, uvr('green', .5, .5)); sd = Vector((-d.y, d.x, 0)) if m else Vector((1, 0, 0))
            e1 = g.add(c - tilt * .012 + sd * .004, d + UP * .3, WHITE * .8, .8, uvr('green', .5, .7)); e2 = g.add(c - tilt * .012 - sd * .004, d + UP * .3, WHITE * .8, .8, uvr('green', .5, .3)); g.tri(pd, e1, e2)
            sl = 'umbel' if i % 3 else 'umbel'
            ce = g.add(c + tilt * .012, tilt + UP * .4, tint, .85, uvr(sl, .5, .5))
            ring = [g.add(c + X * u * s * 1.15 + Y * v * s - tilt * .012, tilt + UP * .4 + (X * u + Y * v) * .3, tint * .93, .9, uvr(sl, .5 + u * .5, .5 + v * .5)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            for i2 in range(4): g.tri(ce, ring[i2], ring[(i2 + 1) % 4])
    for k in range(7):
        a = k * GA + 1; fr = curve((0, 0, 0.0), a, r.uniform(.6, 1.1), r.uniform(-.5, 0), r.uniform(.26, .36), 3); tint = Vector((.75, .9, .8)).lerp(WHITE, r.random())
        blade(g, fr, lambda t: .085, lambda s, x, t: uvr('lace', .01 + t * .98, .5 + s * x * .5), lambda t, x: tint * lerp(.3, 1, smooth(0, .5, t)), lambda t: t * .6, .3)
    obj('whiteflower_a_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- grass
def grass(name, seed, n, H, W, spread, seeds):
    r = np.random.default_rng(seed); ro = root(name); g = Geo()
    A, B, Cc = lin(34, 58, 22), lin(88, 134, 42), lin(158, 186, 78)
    for k in range(n):
        a = k * GA + r.uniform(-.3, .3); rr = spread * math.sqrt((k + .5) / n); h = H * r.uniform(.6, 1.1) * (1.1 - .35 * k / n); fr = curve((cos(a) * rr, sin(a) * rr, -.03), a + r.uniform(-.7, .7), r.uniform(1.2, 1.5), r.uniform(-.3, .8), h * 1.25, 4, 1.05, r.uniform(-.5, .5))
        hue = r.uniform(-.12, .16); w = W * r.uniform(.75, 1.2); rows = []; tw = r.uniform(-.9, .9); f = r.uniform(-.8, .8)
        for i, (p, T, S, N) in enumerate(fr):
            t = i / 4; q = f + tw * t; S2 = S * cos(q) + N * sin(q); c = grad([(0, A), (.45, B), (1, Cc)], t); c = Vector((c.x * (1 + hue * 1.6), c.y * (1 + hue * .5), c.z)) ; nn = UP + N * .35 + Vector((cos(a), sin(a), 0)) * .25; c = c * lerp(.8, 1, smooth(0, .3, t))
            ww = w * (.55 + 1.3 * t - 1.85 * t * t)
            rows.append([g.add(p, nn, c, t ** 1.4)] if i == 4 else [g.add(p - S2 * ww, nn - S2 * .3, c * .84, t ** 1.4), g.add(p + S2 * ww, nn + S2 * .3, c, t ** 1.4)])
        g.grid(rows)
    for k in range(seeds):
        a = k * 2.3 + .4; fr = curve((cos(a) * .02, sin(a) * .02, -.02), a, 1.45, .75, H * r.uniform(1.25, 1.5), 4, 1.5); w = .0045
        S = [f[2] for f in fr]; rows = [[g.add(p - s * w, UP + s * .2, lin(122, 138, 66) * lerp(.4, 1, i / 4), (i / 4) ** 1.4), g.add(p + s * w, UP - s * .2, lin(140, 150, 76) * lerp(.4, 1, i / 4), (i / 4) ** 1.4)] for i, (p, T, s, N) in enumerate(fr)]; g.grid(rows)
        p, T, s, N = fr[-1]; b = [g.add(p - T * .13, UP - T, lin(120, 104, 62), .9)]; m = [g.add(p - T * .05 + (s * cos(q) + N * sin(q)) * .013, s * cos(q) + N * sin(q) + UP * .5, lin(160, 150, 88), .95) for q in (0, 2.09, 4.19)]; e = g.add(p + T * .05, T, lin(190, 180, 116), 1)
        for i in range(3): g.tri(b[0], m[i], m[(i + 1) % 3]); g.tri(e, m[i], m[(i + 1) % 3])
    obj(name + '_plant', g, M['grass'], ro)

# ---------------------------------------------------------------- broadleaf ground cover
def broadleaf():
    r = np.random.default_rng(21); ro = root('broadleaf_a'); g = Geo(True); n = 11
    for k in range(n):
        inner = k / (n - 1); a = k * GA + r.uniform(-.15, .15); D = Vector((cos(a), sin(a), 0)); L = lerp(.44, .25, inner) * r.uniform(.9, 1.1); st = lerp(.17, .12, inner); e = lerp(.75, 1.3, inner)
        b = D * .03 - UP * .03; tip = b + (D * cos(e) + UP * sin(e)) * (st + .03); slot = 'broadA' if k % 3 else 'broadB'
        g.tube([b, b.lerp(tip, .5) + UP * .01, tip], lambda t: lerp(.012, .008, t), 3, lambda t, a: WHITE * lerp(.3, .85, t), lambda t: t * .3, uvr('green', .5, .5), False)
        fr = curve(tip, a, e - .1, lerp(-.75, -.1, inner), L, 5, .8, r.uniform(-.3, .3)); tint = Vector((.6, .8, .76)).lerp(Vector((1, 1, .76)), clamp(inner * .8 + r.uniform(-.1, .3)))
        blade(g, fr, lambda t: L * (.33 if slot == 'broadA' else .29), lambda s, x, t: uvr(slot, .5 + s * x * .5, .004 + t * .99), lambda t, x: tint * lerp(.45, 1, smooth(0, .6, t)) * lerp(.85, 1, x), lambda t: .25 + .75 * t ** 1.3, .34, .30, 2 if k < 7 else 1, r.uniform(-.35, .35), .5)
    obj('broadleaf_a_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- ivy curtain, front = -Y
def ivy():
    r = np.random.default_rng(13); ro = root('ivy_a'); g = Geo(True)
    for k, (x, L) in enumerate(((-.62, 3.7), (-.28, 5.0), (.06, 4.3), (.36, 4.8), (.68, 3.1))):
        y0 = r.uniform(-.1, .1); ph = r.uniform(0, 6); am = r.uniform(.05, .11)
        f = lambda t: Vector((x + am * sin(t * 5 + ph) * (.3 + t), y0 + .07 * cos(t * 6 + ph) * (.3 + t), .05 - t * (L + .05)))
        g.tube([f(i / 7) for i in range(8)], lambda t: lerp(.014, .004, t), 3, lambda t, a: WHITE.lerp(Vector((1, .95, .7)), t) * .75, lambda t: t ** 1.2, uvr('wood', .5, .5) if k % 2 else uvr('green', .5, .5))
        n = int(L * 6.8)
        for i in range(n):
            t = (i + .6) / n; p = f(t); a = i * 2.4 + r.uniform(-.5, .5) + k; D = Vector((cos(a), sin(a), 0)); s = lerp(.30, .13, t ** 1.4) * r.uniform(.78, 1.15)
            dn = r.uniform(.5, 1.2); T = (D * .75 - UP * dn).normalized(); S = Vector((-sin(a), cos(a), 0)); S = (S + UP * r.uniform(-.35, .35)); S = (S - T * S.dot(T)).normalized(); N = S.cross(T); N = N if N.z > 0 else -N
            tint = Vector((.62, .8, .74)).lerp(Vector((1, 1, .72)), clamp(t * .75 + r.uniform(-.2, .3))); slot = 'ivyA' if i % 5 in (1, 3) else 'ivyB'; s *= 1.0 if slot == 'ivyA' else 1.75; b = p + D * .012; W = clamp(t ** 1.1 + .06); nn = N * .5 + D * .8 + UP * .3
            c0 = g.add(b, nn, tint * .55, W, uvr(slot, .5, .0)); c1 = g.add(b + T * s - N * s * .12, nn, tint, W + .08, uvr(slot, .5, 1))
            for sg in (-1, 1):
                e0 = g.add(b + S * sg * s * .5 - N * s * .10, nn + S * sg * .4, tint * .8, W + .04, uvr(slot, .5 + sg * .5, 0)); e1 = g.add(b + T * s + S * sg * s * .5 - N * s * .22, nn + S * sg * .4, tint, W + .08, uvr(slot, .5 + sg * .5, 1))
                g.quad(c0, e0, e1, c1)
    obj('ivy_a_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- mushrooms
def shelf():
    r = np.random.default_rng(31); ro = root('mushroom_shelf_a'); g = Geo(); AN = 13
    band = [(0, lin(92, 54, 30)), (.38, lin(176, 104, 44)), (.56, lin(112, 62, 30)), (.74, lin(208, 142, 66)), (.88, lin(228, 184, 108)), (1, lin(246, 226, 176))]
    for x, z, R, yaw, dep in ((-.02, .0, .36, .0, .8), (.17, .23, .27, .3, .85), (-.19, .27, .22, -.35, .85), (.02, .44, .17, .1, .9), (.26, -.17, .16, .45, .9)):
        prof = [(0, .20, 0), (.38, .185, .38), (.56, .155, .56), (.74, .10, .74), (.90, .035, .88), (1.0, -.03, 1.), (.95, -.065, 1.2), (.5, -.14, 1.5), (0, -.30, 2)]
        rows = []; ph = r.uniform(0, 6)
        for q, h, b in prof:
            row = []
            for i in range(AN):
                a = lerp(-.06, PI + .06, i / (AN - 1)); wv = 1 + (.05 * sin(a * 5 + ph) + .03 * sin(a * 9 + ph)) * q; rx = R * q * wv; ry = R * dep * q * wv
                d = Vector((cos(a), -sin(a), 0)); d = Matrix.Rotation(yaw, 3, 'Z') @ d; p = Vector((x, .035, z)) + Vector((d.x * rx, d.y * ry, R * (h + .05 * sin(a * 5 + ph) * q)))
                if b <= 1: c = grad(band, clamp(b + .025 * sin(a * 7 + ph))); nn = UP * (1.1 - b * .55) + d * b; k = lerp(.5, 1, smooth(0, .5, q))
                else: c = lin(250, 232, 190).lerp(lin(150, 108, 70), (b - 1.2) / .8) * (1 if i % 2 else .80); nn = d * .5 - UP; k = lerp(.8, .4, (b - 1.2) / .8)
                row.append(g.add(p, nn, c * k * r.uniform(.94, 1), 0))
            rows.append(row)
        g.grid(rows)
    obj('mushroom_shelf_a_plant', g, M['plant'], ro)

def mushroom():
    r = np.random.default_rng(41); ro = root('mushroom_a'); g = Geo(); SD = 13
    capc = [(0, lin(196, 70, 28)), (.45, lin(176, 52, 24)), (.8, lin(196, 86, 38)), (1, lin(230, 168, 104))]
    for x, y, H, R, lean, op in ((0, 0, .36, .17, (.03, .02), 1), (.15, -.09, .23, .115, (.06, -.05), .75), (-.12, -.10, .15, .075, (-.04, -.03), .4)):
        b = Vector((x, y, -.03)); top = Vector((x + lean[0], y + lean[1], H)); f = lambda t: b.lerp(top, t) + Vector((lean[0], lean[1], 0)) * -(sin(t * PI) * .4)
        ax = (top - f(.8)).normalized(); X = ax.orthogonal().normalized(); Y = ax.cross(X); rad = R * .19
        g.tube([f(i / 4) for i in range(5)], lambda t: rad * (1.5 - 1.6 * t + 1.0 * t * t), 7, lambda t, a: lin(196, 168, 128).lerp(lin(250, 238, 212), t) * lerp(.45, 1, smooth(0, .45, t)) * (.62 if t > .9 else 1), lambda t: .15 * t, tip=False)
        hh = lerp(.95, .62, op)
        prof = [(.0, hh, 0), (.34, hh * .93, .3), (.65, hh * .72, .6), (.88, hh * .38, .85), (1., .02, 1), (.94, -.05, 1.2), (.55, .06, 1.6), (.16, .12, 2)]; rows = []
        for q, h, k in prof:
            if k == 0: rows.append([g.add(top + ax * R * h, ax, capc[0][1], .2)]); continue
            row = []
            for i in range(SD):
                a = TAU * i / SD; wv = 1 + .035 * sin(a * 3 + x * 30) * q; d = X * cos(a) + Y * sin(a); p = top + d * R * q * wv + ax * R * (h + .03 * sin(a * 2 + y * 30) * q)
                if k <= 1: c = grad(capc, k) * r.uniform(.93, 1.); nn = ax * (1.15 - k * .75) + d * k
                else: c = lin(250, 226, 178).lerp(lin(128, 82, 52), (k - 1.2) / .8) * (1 if i % 2 else .74); nn = d * .4 - ax
                row.append(g.add(p, nn, c, .2))
            rows.append(row)
        for A, B in zip(rows, rows[1:]):
            if len(A) == 1:
                for i in range(SD): g.tri(A[0], B[i], B[(i + 1) % SD])
            else: g.grid([A, B], True)
        for i in range(int(10 * op) if op > .5 else 4):                          # cream warts
            q = .22 + .6 * ((i * .618) % 1); a = i * GA; h = hh * (1 - q ** 2.1 * .87); d = X * cos(a) + Y * sin(a); nn = (ax * (1.1 - q * .7) + d * q).normalized(); c = top + d * R * q + ax * R * h; s = R * r.uniform(.08, .15); u = nn.orthogonal().normalized(); v = nn.cross(u)
            ap = g.add(c + nn * s * .5, nn, lin(255, 244, 220), .2); rg = [g.add(c + (u * cos(TAU * j / 5) + v * sin(TAU * j / 5)) * s - nn * .004, nn + (u * cos(TAU * j / 5) + v * sin(TAU * j / 5)) * .7, lin(232, 196, 150), .2) for j in range(5)]
            for j in range(5): g.tri(ap, rg[j], rg[(j + 1) % 5])
    obj('mushroom_a_plant', g, M['plant'], ro)

# ---------------------------------------------------------------- coneflower
CZ = 1.36                       # cone equator height
def coneflower():
    r = np.random.default_rng(77); ro = root('coneflower')
    # --- cone: dome + golden-angle spikes
    g = Geo(); rx, rz = .188, .195; rows = []
    dome = lambda ph: (rx * cos(ph) ** .9 if ph < PI / 2 - 1e-3 else 0, CZ + rz * sin(ph) if ph > 0 else CZ + .11 * sin(ph))
    A = 16
    for i in range(8):
        ph = lerp(-PI / 2 * .85, PI / 2, i / 7); q, z = dome(ph)
        cc = grad([(0, lin(60, 84, 34)), (.28, lin(46, 52, 22)), (.45, lin(44, 16, 12)), (1, lin(74, 26, 8))], i / 7)
        rows.append([g.add((0, 0, z), UP, cc, .3)] if i == 7 else [g.add((q * cos(TAU * j / A), q * sin(TAU * j / A), z), (cos(TAU * j / A) * cos(ph), sin(TAU * j / A) * cos(ph), sin(ph)), cc, .3) for j in range(A)])
    g.grid(rows, True)
    NS = 345; base = [(0, lin(48, 20, 14)), (.45, lin(70, 16, 10)), (1, lin(104, 30, 6))]; mids = [(0, lin(128, 26, 34)), (.35, lin(176, 36, 14)), (1, lin(224, 84, 6))]; tips = [(0, lin(226, 62, 62)), (.3, lin(250, 98, 22)), (.7, lin(255, 142, 16)), (1, lin(255, 178, 30))]
    for i in range(NS):
        sz = 1 - ((i + .5) / NS) ** 1.12 * 1.17; ph = math.asin(clamp(sz, -1, 1)); a = i * GA; q, z = dome(ph); k = clamp((sz + .2) / 1.2)
        D = Vector((cos(a) * cos(ph), sin(a) * cos(ph), sin(ph))); D = (D + UP * (.22 * (1 - k)) + Vector(r.uniform(-.05, .05, 3))).normalized(); p = Vector((q * cos(a), q * sin(a), z)) - D * .008
        L = lerp(.056, .040, k ** 2) * r.uniform(.88, 1.12); w = lerp(.0122, .0098, k); X = D.orthogonal().normalized(); Y = D.cross(X); o = r.uniform(0, 6); jj = r.uniform(.88, 1.0)
        R0 = [g.add(p + (X * cos(o + t) + Y * sin(o + t)) * w * .75, D + (X * cos(o + t) + Y * sin(o + t)) * 1.1, grad(base, k) * .8, .3) for t in (0, 2.094, 4.189)]
        R1 = [g.add(p + D * L * .52 + (X * cos(o + t) + Y * sin(o + t)) * w, D + (X * cos(o + t) + Y * sin(o + t)) * 1.1, grad(mids, k) * jj, .32) for t in (0, 2.094, 4.189)]
        e = g.add(p + D * L * 1.1, D, grad(tips, k) * jj, .34); g.grid([R0, R1, [e]], True)
    obj('cone', g, M['cone'], ro)
    # --- petals: three poses share one topology
    NP, VC, NS2 = 14, 8, 8; dl = TAU / NP; g = Geo(); closed = []; mid = []; par = [(lerp(-1, 1, j / VC)) for j in range(VC + 1)]
    groove = [0, .5, -.35, .45, .1, .45, -.35, .5, 0]; notch = [.90, .965, .985, .945, .995, .95, .99, .96, .895]
    hw = lambda s: .021 + .062 * smooth(0, .62, s) - .03 * smooth(.78, 1.05, s) + .004 * sin(s * PI)
    pal = [(0, lin(176, 40, 104)), (.2, lin(210, 72, 138)), (.55, lin(234, 116, 176)), (.85, lin(244, 148, 198)), (1, lin(255, 196, 216))]
    for k in range(NP):
        az = k * dl + r.uniform(-.05, .05); az0 = k * dl; ln = .47 * r.uniform(.92, 1.06); eo0 = math.radians(r.uniform(-12, -2)); eo1 = math.radians(r.uniform(-74, -58)); lay = .012 * (k % 2); tw = r.uniform(-.22, .22); jit = r.uniform(.93, 1.0); wo = r.uniform(.94, 1.05)
        def flat(s, v, e0, e1, pw, cup, l):
            n = 14; p = Vector((.142, 0, CZ - .030 - lay)); 
            for i in range(n): e = lerp(e0, e1, clamp((i + .5) / n * s) ** pw); p += Vector((cos(e), 0, sin(e))) * (l * s / n)
            e = lerp(e0, e1, s ** pw); N = Vector((-sin(e), 0, cos(e))); return p, N
        rows = []
        for i in range(NS2 + 1):
            row = []
            for j, v in enumerate(par):
                s = i / NS2 * lerp(1, notch[j], (i / NS2) ** 3); w = hw(s) * wo; gr = groove[j] * smooth(.02, .25, s) * (1 - .4 * smooth(.85, 1, s))
                def pose(e0, e1, pw, cup, l, a, twist):
                    p, N = flat(s, v, e0, e1, pw, cup, l); S = Vector((0, 1, 0)); q = twist * s; S2 = S * cos(q) + N * sin(q); N2 = N * cos(q) - S * sin(q)
                    p = p + S2 * v * w + N2 * (.0075 * gr + cup * v * v * w); return Matrix.Rotation(a, 3, 'Z') @ p
                po = pose(eo0, eo1, .62, -.22, ln, az, tw); pm = pose(-.2, 1.0, .75, .32, ln * .95, lerp(az, az0, .5), tw * .4)
                # closed: imbricate bud, r offset is linear in angle so neighbours can never cross
                if s < .2: q = s / .2; R = lerp(.142, .262, sin(q * PI / 2)); z = CZ + .02 - .065 * cos(q * PI / 2)
                else: q = ((s - .2) / .8) ** .95; R = max(.262 * (1 - q ** 1.9), .014); z = CZ + .02 + .43 * q
                ha = clamp(w * 1.05 / max(R, .02), dl * lerp(.42, .62, smooth(.05, .25, s)), dl * .95); da = v * ha; tt = az0 + da + .62 * s ** 1.6
                R2 = R + (.055 * da) * smooth(.03, .2, s) * lerp(1, .4, smooth(.75, 1, s)) - .0016 * gr
                pc = Vector((R2 * cos(tt), R2 * sin(tt), z))
                c = grad(pal, s) * jit; c = c * (1 + .62 * min(0, groove[j]) + .06 * max(0, groove[j]) + .06 * v) * lerp(.62, 1, smooth(0, .22, s)); c = Vector((c.x, c.y * (1 - .05 * abs(v)), c.z))
                row.append(g.add(po, UP * .01 + Vector((0, 0, 1)), c, .3 + .7 * s ** 1.4)); closed.append(pc); mid.append(pm)
            rows.append(row)
        for A_, B_ in zip(rows, rows[1:]):
            for j in range(VC): a, b, c_, d = A_[j], A_[j + 1], B_[j + 1], B_[j]; g.f += [(a, b, c_), (a, c_, d)] if (j < VC // 2) else [(a, b, d), (b, c_, d)]
    # winding: upper side is front
    v0 = [g.v[i] for i in g.f[40]]; 
    if (v0[1] - v0[0]).cross(v0[2] - v0[0]).z < 0: g.f = [(a, c, b) for a, b, c in g.f]
    pet = obj('petals', g, M['petal'], ro, smooth_normals=True)
    pet.shape_key_add(name='Basis'); kc = pet.shape_key_add(name='closed'); km = pet.shape_key_add(name='mid')
    for i in range(len(g.v)): kc.data[i].co = closed[i]; km.data[i].co = g.v[i] + (mid[i] - (g.v[i] + closed[i]) * .5)
    kc.value = 0; km.value = 0
    # --- stem, sepals, leaves
    g = Geo(); sp = lambda t: Vector((.055 * sin(t * PI) * (1 - .2 * t), .03 * sin(t * TAU), lerp(-.06, CZ - .085, t)))
    def sc(t, a): return lin(78, 112, 44).lerp(lin(120, 104, 62), .35 * (1 + cos(a * 3)) * .5 + .25 * smooth(.7, 1, t)) * lerp(.32, 1, smooth(0, .35, t)) * (1 - .35 * smooth(.9, 1, t))
    g.tube([sp(i / 11) for i in range(12)], lambda t: lerp(.030, .020, t) + .012 * smooth(.92, 1, t), 8, sc, lambda t: .3 * t ** 1.5, tip=False)
    rec = [(.031, CZ - .087), (.10, CZ - .068), (.150, CZ - .040), (.165, CZ - .018)]; rows = [[g.add((q * cos(TAU * j / 14), q * sin(TAU * j / 14), z), (cos(TAU * j / 14) * .6, sin(TAU * j / 14) * .6, -1), lin(74, 106, 42) * (.6 + .1 * i), .3) for j in range(14)] for i, (q, z) in enumerate(rec)]; g.grid(rows, True)
    for ring, (nb, q0, z0, L, el) in enumerate(((13, .118, CZ - .058, .105, -.95), (13, .085, CZ - .072, .085, -1.15))):
        for k in range(nb):
            a = TAU * (k + .5 * ring) / nb; fr = curve((q0 * cos(a), q0 * sin(a), z0), a, -.25, el * r.uniform(.8, 1.2), L * r.uniform(.8, 1.1), 2); rows = []
            for i, (p, T, S, N) in enumerate(fr): w = (.016, .017, 0)[i]; c = lin(92, 128, 50).lerp(lin(140, 160, 80), i / 2) * (.65 + .15 * i); n = Vector((cos(a), sin(a), 0)) + N * .3; rows.append([g.add(p, n, c, .3)] if i == 2 else [g.add(p - S * w, n - S * .5, c, .3), g.add(p + S * w, n + S * .5, c, .3)])
            g.grid(rows)
    for z, a, L, W, e0, e1 in ((.20, .5, .50, .078, .95, -.5), (.46, 2.9, .44, .066, .9, -.35), (.82, 5.75, .27, .036, .85, -.1)):
        t = (z + .06) / (CZ - .025); b = sp(t) ; fr = curve(b, a, e0, e1, L, 8, .9, .2); rows = []
        prof = lambda t: W * max(.12 * (1 - t), (sin(PI * clamp((t - .08) / .92) ** .72)) ** .9 if .08 < t < 1 else 0)
        for i, (p, T, S, N) in enumerate(fr):
            t = i / 8; row = []
            for j in range(-3, 4):
                x = j / 3; w = prof(t); h = (.42 * abs(x) - .30 * x * x) * w + (.10 * w if abs(j) == 2 else 0) + .012 * sin(t * 9 + j) * abs(x)
                c = lin(70, 118, 46).lerp(lin(116, 154, 66), t * .7 + .2 * (abs(j) == 2)); c = lin(152, 178, 100) if j == 0 else c * (.80 if abs(j) == 1 else 1) * (1.05 if j > 0 else .92)
                row.append(g.add(p + S * x * w + N * h, N + UP * .4 - S * x * .5, c * lerp(.45, 1, smooth(0, .3, t)), .3 * z + .6 * t ** 1.4))
            rows.append(row)
        g.grid(rows)
    obj('stem', g, M['stem'], ro)

# ---------------------------------------------------------------- main
bpy.ops.wm.read_factory_settings(use_empty=True)
a = AT.build(); img = bpy.data.images.new('leaf_atlas', 1024, 1024, alpha=True); img.alpha_mode = 'CHANNEL_PACKED'; img.pixels.foreach_set(a[::-1].ravel()); img.update(); img.pack()
M = dict(leaf=material('leaf_plants', .62, img), plant=material('plant_flora', .6), grass=material('plant_grass', .65), petal=material('plant_petal', .5), stem=material('plant_stem', .6), cone=material('glow_cone', .55, emit=(.03, .009, .0015)))
fern('fern_a', 'fernA', 1, 11, 1.45, .30, (62, 78), 9, 1); fern('fern_b', 'fernB', 2, 11, 1.25, .20, (64, 80), 9, 1)
bush()
V = lin(255, 232, 255), lin(214, 176, 240); V2 = lin(196, 210, 255), lin(168, 178, 238)
lupine('lupine_a', 3, [(0, 0, 1.18, .58, 154)], V, 7); lupine('lupine_b', 4, [(.04, .02, .92, .53, 91), (-.09, -.05, .68, .5, 63)], V2, 5)
whiteflower(); grass('grass_a', 6, 21, .42, .014, .13, 0); grass('grass_b', 7, 17, .66, .014, .11, 2)
broadleaf(); ivy(); shelf(); mushroom(); coneflower()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'plants.blend'))
out = os.path.join(ROOT, 'public/models/plants.glb'); tmp = out[:-4] + '.tmp.glb'; os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_yup=True, export_apply=False, export_attributes=True, export_draco_mesh_compression_enable=False, export_lights=False, export_cameras=False,
    export_vertex_color='ACTIVE', export_morph=True, export_morph_normal=True, export_animations=False, export_image_format='AUTO', export_tangents=False)
os.replace(tmp, out)
BUD = dict(fern_a=1500, fern_b=1500, bush_a=1500, lupine_a=900, lupine_b=900, whiteflower_a=500, grass_a=150, grass_b=150, broadleaf_a=500, ivy_a=800, mushroom_shelf_a=1000, mushroom_a=800, coneflower=6000)
for k, v in COUNTS.items(): print('TRIS', k, v, '/', BUD[k], '' if v <= BUD[k] else '  <<<< OVER')
print('GLB', os.path.getsize(out) // 1024, 'KB')
