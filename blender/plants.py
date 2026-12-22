"""plants.glb (quality pass v2, LODs) - run: Blender -b --factory-startup -P blender/plants.py [-- only=fern_a,ivy_a out=/tmp/x.glb]
only= builds a subset (goes to out=, default a temp file). Blender space while modelling: +Z up, front = -Y. See docs/CONTRACT.md."""
import bpy, os, sys, math, hashlib, tempfile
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
def uvr(slot, u, v):  # u,v 0..1 inside slot, v up; inset so neighbours never bleed in
    x0, y0, x1, y1 = AT.SLOTS[slot]; x0 += 2; y0 += 2; x1 -= 2; y1 -= 2
    return ((x0 + u * (x1 - x0)) / AT.N, 1 - (y1 - v * (y1 - y0)) / AT.N)
WHITE = Vector((1, 1, 1)); V3 = Vector
polar = lambda a, z=0.: V3((cos(a), sin(a), z))
def rv(r, k): return V3(r.uniform(-k, k, 3))
def tintr(r, lo=.78, hi=1., hue=.10): b = r.uniform(lo, hi); h = r.uniform(-hue, hue); return V3((min(1, b * (1 + h)), b, min(1, b * (1 - h))))

class Geo:
    def __init__(s): s.v = []; s.n = []; s.c = []; s.w = []; s.t = []; s.f = []
    def add(s, p, n, c, w, t=(0, 0)):
        s.v.append(V3(p)); s.n.append(V3(n).normalized()); s.c.append(V3(c)); s.w.append(clamp(w)); s.t.append(t); return len(s.v) - 1
    def tri(s, a, b, c):
        g = (s.v[b] - s.v[a]).cross(s.v[c] - s.v[a])
        if g.length < 1e-9: return
        s.f.append((a, b, c) if g.dot(s.n[a] + s.n[b] + s.n[c]) >= 0 else (a, c, b))
    def quad(s, a, b, c, d): s.tri(a, b, c); s.tri(a, c, d)
    def grid(s, rows, close=False):
        for A, B in zip(rows, rows[1:]):
            if len(A) == 1: A, B = B, A
            n = len(A)
            for i in range(n if close else n - 1):
                j = (i + 1) % n
                if len(B) == 1: s.tri(A[i], A[j], B[0])
                elif i % 2 or close: s.quad(A[i], A[j], B[j], B[i])
                else: s.tri(A[i], A[j], B[i]); s.tri(A[j], B[j], B[i])
    def refine(s, v0, f0, k=1.):
        """replace authored normals (since v0/f0) by area-weighted ones, k = amount"""
        acc = {}
        for a, b, c in s.f[f0:]:
            n = (s.v[b] - s.v[a]).cross(s.v[c] - s.v[a])
            for i in (a, b, c): acc[i] = acc.get(i, V3()) + n
        for i, n in acc.items():
            if i >= v0 and n.length > 1e-14: s.n[i] = s.n[i].lerp(n.normalized(), k).normalized()
    def tube(s, pts, rad, sides, slot, tint, wf, tip=True, nup=0., v=(0, 1), ovl=0.):
        """rad(t), tint(t, a), wf(t); u is mirrored around the tube so there is no seam"""
        T0 = (pts[1] - pts[0]).normalized(); X = T0.orthogonal().normalized(); rows = []; n = len(pts) - 1
        for i, p in enumerate(pts):
            T = (pts[min(i + 1, n)] - pts[max(i - 1, 0)]).normalized(); X = (X - T * X.dot(T)).normalized(); Y = T.cross(X); t = i / n; vv = lerp(*v, t)
            if tip and i == n: rows.append([s.add(p, T, tint(t, 0), wf(t), uvr(slot, .5, vv))]); break
            row = []
            for k in range(sides):
                a = TAU * k / sides; d = X * cos(a) + Y * sin(a); row.append(s.add(p + d * rad(t) * (1 + ovl * sin(a * 3 + i)), d + UP * nup, tint(t, a), wf(t), uvr(slot, 1 - abs(2 * k / sides - 1), vv)))
            rows.append(row)
        s.grid(rows, True)
    def leaf(s, P, T, N, L, hw, slot, seg=2, m=1, fold=.3, bend=.4, tint=WHITE, w=(0, 1), ao=.72, bias=None, twist=0., curl=0., prof=None, uv=(0, 1), pw=1., wave=0., mid=1., nk=1., flip=False):
        """card or shaped strip bent along its length. T = direction, N = upper side, bend>0 curves away from N"""
        T = T.normalized(); S = T.cross(N).normalized(); N = S.cross(T).normalized(); rows = []; p = V3(P)
        for i in range(seg + 1):
            t = i / seg; e = -bend * t ** pw; Ti = T * cos(e) + N * sin(e); Ni = N * cos(e) - T * sin(e); q = twist * t; S2 = S * cos(q) + Ni * sin(q); N2 = Ni * cos(q) - S * sin(q); row = []; wd = hw * (prof(t) if prof else 1)
            if prof and i == seg: row = [s.add(p, N2 + (bias or V3()), tint, w[1], uvr(slot, .5, uv[1]))]
            else:
                for j in range(-m, m + 1):
                    x = j / m; ax = abs(x); pos = p + S2 * (x * wd * cos(fold)) + N2 * (ax * wd * sin(fold) - curl * wd * ax * ax + (wave * wd * sin(t * 9 + j * 1.3) * ax if wave else 0))
                    c = tint * lerp(ao, 1, smooth(0, .55, t)) * (mid if j == 0 else 1)
                    row.append(s.add(pos, N2 * nk - S2 * x * sin(fold) * .8 + (bias or V3()), c, lerp(w[0], w[1], t ** 1.3), uvr(slot, .5 + (-x if flip else x) * .5, lerp(*uv, t))))
            rows.append(row); em = -bend * ((i + .5) / seg) ** pw; p = p + (T * cos(em) + N * sin(em)) * (L / seg)
        s.grid(rows); return p
    def ball(s, c, r, ax, slot, tint, w, sides=6, rings=3, stretch=1.):
        X = ax.orthogonal().normalized(); Y = ax.cross(X); rows = []
        for i in range(rings + 1):
            a = -PI / 2 + PI * i / rings
            if i in (0, rings): rows.append([s.add(c + ax * r * stretch * sin(a), ax * sin(a), tint * (.7 if i == 0 else 1), w, uvr(slot, .5, i / rings))]); continue
            rows.append([s.add(c + (X * cos(b) + Y * sin(b)) * r * cos(a) + ax * r * stretch * sin(a), (X * cos(b) + Y * sin(b)) * cos(a) + ax * sin(a), tint * lerp(.75, 1, i / rings), w, uvr(slot, 1 - abs(2 * k / sides - 1), i / rings)) for k, b in enumerate(TAU * k / sides for k in range(sides))])
        s.grid(rows, True)
    def card(s, c, X, Y, N, slot, tint, w, drop=.0, edge=.85, nb=.35, bias=V3()):
        """square sprite as a shallow 4-sided pyramid"""
        ce = s.add(c, N + bias, tint, w, uvr(slot, .5, .5)); q = [s.add(c + X * u + Y * v - N * drop, N + bias + (X * u + Y * v).normalized() * nb, tint * edge, w, uvr(slot, .5 + u * .5, .5 + v * .5)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for i in range(4): s.tri(ce, q[i], q[(i + 1) % 4])

COUNTS = {}
def obj(name, g, mat, parent, smooth_normals=False):
    c = np.array(g.c, np.float32)
    if mat.name == 'leaf_plants': c = np.maximum(c, .45)          # contract: shaded leaves never turn black
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in g.v], [], g.f); me.validate(clean_customdata=False)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    l = me.uv_layers.new(name='UVMap'); li = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', li); l.data.foreach_set('uv', np.array(g.t, np.float32)[li].ravel())
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.hstack([np.clip(c, 0, 1), np.ones((len(c), 1), np.float32)]).ravel())
    me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
    me.attributes.new('_WIND', 'FLOAT', 'POINT').data.foreach_set('value', np.array(g.w, np.float32))
    if not smooth_normals: me.normals_split_custom_set_from_vertices([tuple(n) for n in g.n])
    me.materials.append(mat); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.parent = parent
    r = parent.name; COUNTS[r] = COUNTS.get(r, 0) + len(me.polygons); return o
def root(name):
    o = bpy.data.objects.new(name, None); o.empty_display_size = .1; bpy.context.scene.collection.objects.link(o); return o
def nm(name, lod): return name + ('' if lod == 0 else f'_lod{lod}')

def material(name, rough, image, cut=False, emit=None):
    m = bpy.data.materials.new(name); m.use_backface_culling = False; nt = m.node_tree; N = nt.nodes; L = nt.links
    b = next(n for n in N if n.type == 'BSDF_PRINCIPLED'); b.inputs['Roughness'].default_value = rough; b.inputs['Specular IOR Level'].default_value = .35
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'Color'
    if image:
        t = N.new('ShaderNodeTexImage'); t.image = image; x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1
        L.new(t.outputs['Color'], x.inputs[6]); L.new(vc.outputs['Color'], x.inputs[7]); L.new(x.outputs[2], b.inputs['Base Color'])
        if cut: r = N.new('ShaderNodeMath'); r.operation = 'GREATER_THAN'; r.inputs[1].default_value = .4; L.new(t.outputs['Alpha'], r.inputs[0]); L.new(r.outputs[0], b.inputs['Alpha'])
    else: L.new(vc.outputs['Color'], b.inputs['Base Color'])
    if emit: b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = 1
    return m

# ---------------------------------------------------------------- curves
def curve(p, az, e0, e1, L, n, pw=1., wob=0., ph=0.):
    """[(p, T, S, N)]; elevation goes e0->e1 (rad), azimuth wobbles"""
    out = []; p = V3(p)
    for i in range(n + 1):
        t = i / n; e = lerp(e0, e1, t ** pw); a = az + wob * sin(t * 3 + ph) * t
        T = V3((cos(a) * cos(e), sin(a) * cos(e), sin(e))); S = V3((-sin(a), cos(a), 0)); out.append((p.copy(), T, S, S.cross(T) * -1)); p = p + T * (L / n)
    return out
def at(fr, t):
    x = clamp(t, 0, .99999) * (len(fr) - 1); i = int(x); f = x - i; return [fr[i][k].lerp(fr[i + 1][k], f) for k in range(4)]
def blade(g, fr, hw, uv, colf, wf, fold=.35, curl=0., m=1, roll=0., nup=.6, nout=.25):
    rows = []; n = len(fr) - 1
    for i, (p, T, S, N) in enumerate(fr):
        t = i / n; r = roll * t; S2 = S * cos(r) + N * sin(r); N2 = N * cos(r) - S * sin(r); row = []; w = hw(t)
        for j in range(-m, m + 1):
            x = abs(j) / m; sg = (j > 0) - (j < 0); pos = p + S2 * (sg * x * w * cos(fold)) + N2 * (x * w * sin(fold) - curl * w * x * x)
            row.append(g.add(pos, N2 + S2 * (-sg * .25 * fold) + UP * nup + V3((p.x, p.y, 0)).normalized() * nout, colf(t, x), wf(t), uv(sg, x, t)))
        rows.append(row)
    g.grid(rows)

# ---------------------------------------------------------------- ferns
def fern(name, kind, seed, nf, elev, crozier, old, lod):
    ro = root(nm(name, lod)); g = Geo(); F = AT.FERN[kind]; LAY = AT.fern_layout(kind); seg = (13, 7, 4)[lod]; r0 = np.random.default_rng(seed)
    for k in range(nf + old):
        r = np.random.default_rng(seed * 100 + k); dead = k >= nf; inner = not dead and k >= nf * .6; az = k * GA + r.uniform(-.25, .25)
        ln = F['L'] * (r.uniform(.60, .80) if inner else r.uniform(.50, .60) if dead else r.uniform(.86, 1.06))
        e0 = math.radians(r.uniform(76, 86) if inner else r.uniform(30, 45) if dead else r.uniform(*elev)); e1 = math.radians(r.uniform(-20, 20) if inner else r.uniform(-34, -22) if dead else r.uniform(-58, -34))
        tint = V3((.98, 1, .95)) * r.uniform(.9, 1) if inner else WHITE * r.uniform(.8, 1) if dead else tintr(r, .74, .95)
        fr = curve(polar(az) * .035 + UP * -.04, az, e0, e1, ln, 13, 1.45, r.uniform(-.35, .35), r.uniform(0, 3)); hwd = F['hw'] * ln / F['L']; roll = r.uniform(-.5, .5)
        ao = lambda t, x=1.: tint * lerp(.5, 1., smooth(.05, .55, t)) * lerp(.85, 1, x); wf = lambda t: t ** 1.5; stem = V3((.62, .40, .30)) if dead else V3((1, .92, .8)); lay = LAY[::2] if dead else LAY
        if lod == 0:
            for i, (s, kk, a) in enumerate(lay):
                p, T, S, N = at(fr, s); q = roll * s; S, N = S * cos(q) + N * sin(q), N * cos(q) - S * sin(q); L = kk * hwd
                for sg in (-1, 1):
                    aa = a + r.uniform(-.09, .09); l = L * r.uniform(.92, 1.05); d = S * (sg * cos(aa)) + T * sin(aa) + N * (.30 + r.uniform(-.09, .09)); sl = 'pinO' if dead else F['slots'][(i + k) % len(F['slots'])]
                    g.leaf(p + S * sg * .002, d, N, l, l * .135 + .008, sl, 2 if kk > .42 else 1, 1, .32, r.uniform(.45, .85) + (.5 if dead else 0), ao(s), (wf(s), min(1, wf(s) + .16)), .68, UP * .55 + V3((p.x, p.y, 0)).normalized() * .22, r.uniform(-.25, .25), pw=.9)
            p, T, S, N = at(fr, .975); g.leaf(p, T, N, .05, .012, 'pinO' if dead else F['slots'][0], 1, 1, .3, .3, ao(1), (1, 1), bias=UP * .5)
        else:
            f2 = [at(fr, i / seg) for i in range(seg + 1)]; sl = 'fernO' if dead else F['card']
            ta = lambda t: min(1, 1.3 * (1 - t) ** .62 + .05); blade(g, f2, lambda t: hwd * ta(t), lambda sg, x, t: uvr(sl, x * ta(t), t), ao, wf, .24, .22, 2 if lod == 1 else 1, roll, .55, .22)
        if lod < 2: g.tube([f[0] - f[3] * .003 for f in (fr[:-1] if lod == 0 else fr[:-2:3])], lambda t: lerp(.0135, .003, t), 4 if lod == 0 else 3, 'stem', lambda t, a: stem * lerp(.5, 1, smooth(0, .4, t)), lambda t: (t * .92) ** 1.5, True, .3)
    for k in range(crozier if lod < 2 else 0):                       # unrolling fiddleheads
        r = np.random.default_rng(seed * 100 + 50 + k); az = r.uniform(0, 1) + k * TAU / crozier; h = r.uniform(.42, .70); D = polar(az); b = D * r.uniform(.03, .07); R = r.uniform(.045, .06); pts = [b + UP * -.03, b + D * .015 + UP * h * .35, b + D * .03 + UP * h * .7, b + D * .05 + UP * h]; c = pts[-1] + D * R; n = 14 if lod == 0 else 6
        for i in range(1, n + 1): a = PI - i * 9.4 / n; q = R * (1 - .86 * i / n); pts.append(c + D * cos(a) * q + UP * sin(a) * q + D.cross(UP) * .012 * i / n)
        g.tube(pts, lambda t: .0125 * (1 - .5 * t), 5 if lod == 0 else 3, 'stem', lambda t, a: V3((.95, 1, .72)) * lerp(.5, 1, smooth(0, .5, t)), lambda t: t * .4, True, .2)
        if lod == 0:
            X = D.cross(UP)
            for i in range(3, len(pts) - 2):
                T = (pts[i + 1] - pts[i - 1]).normalized(); O = X.cross(T); O = O if O.dot(pts[i] - c) > 0 else -O
                for sg in (-1, 1): g.leaf(pts[i] + O * .004, T * .5 + X * sg * .8 + O * .5, O, .034, .011, 'pinA', 1, 1, .4, 1.2, V3((.95, 1, .7)), (.3, .4), .8)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- bush: woody stems, layered sprigs, berries
def bush(lod):
    ro = root(nm('bush_a', lod)); g = Geo(); Ce = V3((0, 0, .30)); n = 92; r = np.random.default_rng(5); SP = []; stems = []
    def lump(d): return 1 + .15 * sin(d.x * 4 + 1) * cos(d.y * 5) + .10 * sin(d.z * 7 + d.x * 3)
    for k in range(8):
        a = k * GA + .3; d = V3((cos(a) * .8, sin(a) * .8, r.uniform(.45, 1.1))).normalized(); e = Ce + V3((d.x * .60, d.y * .60, d.z * .52)) * lump(d); b = polar(a) * .05 + UP * -.06; kn = rv(r, .05)
        stems.append([b, b.lerp(e, .3) + UP * .05 + kn, b.lerp(e, .62) + UP * .07 - kn * .6, e])
    for i in range(n):
        z = 1 - (i + .5) / n * 1.16; a = i * GA; q = math.sqrt(max(0, 1 - z * z)); d = (V3((q * cos(a), q * sin(a), z)) + rv(r, .15)).normalized(); c = Ce + V3((d.x * .63, d.y * .63, d.z * .57)) * lump(d) * (1 if i % 4 else .74)
        ln = r.uniform(.33, .45); T = (d + UP * .30 + rv(r, .38)).normalized(); c.z = max(c.z, .15); S = T.cross(d + UP * .5 + rv(r, .3)).normalized(); N = S.cross(T); N = N if N.dot(d + UP * .3) > 0 else -N; SP.append((c - T * ln * .62, T, N, S, ln, d))
    def shade(p):
        q = p - Ce; dp = clamp(V3((q.x / .72, q.y / .72, q.z / .66)).length); return lerp(.45, 1, dp ** 2) * lerp(.62, 1, smooth(0, .55, p.z)), dp
    if lod < 2:
        for st in stems: g.tube(st if lod == 0 else [st[0], st[2], st[3]], lambda t: lerp(.026, .007, t), 5 if lod == 0 else 3, 'wood', lambda t, a: WHITE * lerp(.55, .95, t), lambda t: t * .4, ovl=.12)
        for i, (b, T, N, S, ln, d) in enumerate(SP):
            r = np.random.default_rng(700 + i); h = clamp(b.z / .8); tn = tintr(r, .82, 1, .08).lerp(WHITE, h * .4); wa = .15 + .5 * h; bias = d * .55 + UP * .25; ax = lambda t: b + T * ln * .78 * t + S * .035 * sin(t * 3 + i) - N * .02 * t * t
            if lod == 1: g.leaf(b, T, N, ln, ln * .40, 'sprigA' if i % 2 else 'sprigB', 2, 1, .28, .35, tn * shade(b + T * ln * .5)[0], (wa, wa + .3), .6, bias); continue
            st = min(stems, key=lambda s: min((s[2] - b).length, (s[3] - b).length)); q = min(st[1:], key=lambda p: (p - b).length)
            g.tube([q, ax(.12), ax(.6), ax(1)], lambda t: lerp(.007, .003, t), 3, 'wood', lambda t, a: WHITE * .85, lambda t: wa * t)
            for j in range(6):
                t = .14 + .80 * j / 5; sg = 1 if j % 2 else -1; an = math.radians(66 - 28 * t + r.uniform(-12, 12)); l = ln * .40 * (1 - .22 * t) * r.uniform(.85, 1.12); p = ax(t); dr = T * cos(an) + S * sg * sin(an) + N * r.uniform(-.05, .30)
                g.leaf(p, dr, N + rv(r, .28), l, l * .305, ('leafA', 'leafB', 'leafC')[(i + j) % 3], 2, 1, .38, r.uniform(.4, .9), tn * shade(p + dr * l * .6)[0] * r.uniform(.88, 1.04), (wa + .3 * t, wa + .3 * t + .12), .62, bias, r.uniform(-.3, .3))
            g.leaf(ax(1), T + N * .1, N, ln * .36, ln * .108, 'leafB', 2, 1, .4, .5, tn * shade(b + T * ln)[0] * 1.05, (wa + .3, wa + .42), .7, bias)
        for i in range(0, n, 4) if lod == 0 else ():                    # shaded filler sprays inside the crown
            b, T, N, S, ln, d = SP[i]; q = b.lerp(Ce, .38); q.z = max(q.z, .12); g.leaf(q, (T + S * .5).normalized(), N, ln * .9, ln * .36, 'sprigA', 1, 1, .3, .3, WHITE * .62, (.1, .3), .7, d * .5 + UP * .2)
        for i in range(11 if lod else 9):
            r = np.random.default_rng(900 + i); b, T, N, S, ln, d = SP[(i * 7 + 3) % 70]; c = b + T * ln * .55 + N * .05
            for j in range(3):
                p = c + polar(j * 2.1 + i) * .024 - UP * (.02 + .012 * j) + d * .02; g.ball(p, .0165 * r.uniform(.85, 1.1), (UP * .8 + d * .5).normalized(), 'berry', WHITE.lerp(V3((1, .75, .55)), .6 * r.random()) * .85, .5, 6 if lod == 0 else 4, 4 if lod == 0 else 2)
                if lod == 0: g.tri(g.add(c + d * .01, d, WHITE * .8, .5, uvr('green', .5, .3)), g.add(p + UP * .012 + S * .002, d, WHITE * .8, .5, uvr('green', .5, .5)), g.add(p + UP * .012 - S * .002, d, WHITE * .8, .5, uvr('green', .5, .7)))
    else:
        for i in range(0, n, 2):
            b, T, N, S, ln, d = SP[i]; g.leaf(b - T * ln * .15, T, N, ln * 1.38, ln * .55, 'sprigA' if i % 4 else 'sprigB', 1, 1, .28, .2, WHITE * .92 * shade(b + T * ln * .5)[0], (.3, .6), .62, d * .55 + UP * .25)
        for i in range(0, n, 7):
            b, T, N, S, ln, d = SP[i]; q = Ce + V3((d.x * .30, d.y * .30, d.z * .28)) * lump(d); q.z = max(q.z, .30); T = (UP - d * d.z * .9 + S * .3).normalized(); s = .30; g.leaf(q - T * s, T, d, s * 2, s, 'bushfar', 1, 1, -.12, .5, WHITE * lerp(.50, .70, smooth(0, .7, q.z)), (.3, .6), .75, d * .8 + UP * .2)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- lupine
def peaflower(g, p, D, S, el, q, op, tint, w, r):
    """pea flower: reflexed banner, two joined wings around the keel, calyx. op = 1 open .. 0 bud"""
    F = D * cos(el) + UP * sin(el); U = UP * cos(el) - D * sin(el); v0, f0 = len(g.v), len(g.f); W = lambda a: w + a
    big = op > .35; rows = []                                                                # banner: round, notched, side lobes swept back
    for v, f, u, hw, bk in ((0, .18, -.02, .47, .08), (.5, .40, .42, .47, .26), (1., .30, .86, .47, .36)) if big else ((.0, .10, .0, .30, .05), (.55, .32, .46, .32, .12), (1., .48, .90, .32, .05)):
        rows.append([g.add(p + F * q * (f - bk * x * x * lerp(.5, 1, op)) + U * q * u + S * x * hw * q * lerp(.6, 1, op), F * .7 + U * .4 + S * x * .8, tint * lerp(.50, 1, smooth(.0, .6, v)), W(.03 * v), uvr('pban', .5 + x * .5, v)) for x in ((-1, -.5, 0, .5, 1) if big else (-1, 0, 1))])
    g.grid(rows)
    base = g.add(p + F * q * .04, -F, tint * .6, w, uvr('pv', .5, .9)); R = []; ks = 5; dk = tint * V3((.92, .80, .94))       # wings puffed around the keel
    for f, u, rs, ru, sh in ((.22, -.04, .13, .13, .75), (.46, -.07, .185, .175, .95), (.66, -.05, .13, .12, .92)) if big else ((.30, -.02, .19, .19, .85), (.62, .02, .17, .16, 1)): R.append([g.add(p + F * q * f + U * q * u + (S * cos(a) * rs + U * sin(a) * ru) * q * lerp(.75, 1, op), S * cos(a) + U * sin(a), dk * sh * (.78 + .22 * sin(a)), W(.02), uvr('pv', .5 + .4 * cos(a), .86 + .10 * sin(a))) for a in (TAU * k / ks + PI / 2 for k in range(ks))])
    tip = g.add(p + F * q * lerp(.80, .80, op) + U * q * lerp(.10, .02, op), F, dk * lerp(1.1, .9, op), W(.04), uvr('pv', .5, .97)); g.grid([[base], *R, [tip]], True); g.refine(v0, f0, .5)
    a = g.add(p - F * q * .1 - U * q * .02, -U, WHITE * .75, w, uvr('stem', .5, .5)); b = [g.add(p + F * q * .24 + S * x * q * .15 + U * q * y, -U * .4 + S * x + F * .2, V3((.85, .8, .85)), w, uvr('stem', .3 + .2 * x, .6)) for x, y in ((-1, .06), (0, -.20), (1, .06))]; g.tri(a, b[0], b[1]); g.tri(a, b[1], b[2])
def lupine(name, seed, spikes, pal, nl, lod):
    r = np.random.default_rng(seed); ro = root(nm(name, lod)); g = Geo()
    for si, (x, y, H, fl, nw) in enumerate(spikes):
        lean = V3((x, y, 0)) * .8 + rv(r, .03); ax = lambda z: V3((x, y, 0)) + lean * (z / H) ** 2 + UP * z; seg = (10, 4, 2)[lod]; wind = lambda t: .7 * t ** 1.6
        g.tube([ax(H * (i / seg) * .97 - .04 * (i == 0)) for i in range(seg + 1)], lambda t: lerp(.0165, .006, t), (6, 3, 3)[lod], 'stem', lambda t, a: WHITE.lerp(V3((.95, .78, .95)), t) * lerp(.5, 1, smooth(0, .4, t)), wind)
        if lod == 2:
            for k in range(3):
                a = k * PI / 3 + .3; S = polar(a); N = polar(a + PI / 2); z0, z1 = H * (1 - fl) - .05, H * 1.0; hw = .088; rows = []
                for t in (0, .5, 1):
                    c = ax(lerp(z0, z1, t)); rows.append([g.add(c + S * hw * s, (S * s + N * (.4 if s == 0 else 0) + UP * .4), pal[0].lerp(pal[1], t), wind(lerp(1 - fl, 1, t)), uvr('lupspike', .5 + s * .5, t)) for s in (-1, 0, 1)])
                g.grid(rows)
        else:
            wh = 7; rings = nw // wh; rr = np.random.default_rng(seed * 10 + si)
            for k in range(nw):
                t = clamp((k // wh + .5 + rr.uniform(-.26, .26)) / rings); z = H * (1 - fl) + H * fl * t ** .84 * .985; c = ax(z); q = lerp(.080, .024, t ** 1.15) * rr.uniform(.9, 1.12); R = lerp(.027, .004, t ** .9) * rr.uniform(.85, 1.15)
                a = (k % wh + (k // wh) * .5) / wh * TAU + rr.uniform(-.15, .15); D = polar(a); S = V3((-sin(a), cos(a), 0)); op = 1 - smooth(.50, .86, t); el = lerp(-.10, .95, t ** 1.5) + rr.uniform(-.18, .18)
                tint = pal[0].lerp(pal[1], clamp(t * 1.2 - .1)).lerp(V3((.78, 1, .62)), smooth(.80, 1, t) * .6) * rr.uniform(.84, 1.04) * lerp(.86, 1, smooth(0, .25, t)); w = wind(1 - fl + fl * t)
                if lod == 0: peaflower(g, c + D * R, D, S, el + .12, q * 1.16, op, tint, w, rr); continue
                F = D * cos(el) + UP * sin(el); U = UP * cos(el) - D * sin(el); p = c + D * R; q *= 1.05; i0 = [g.add(p + F * q * o + U * q * u + S * s * q * .50, D * .9 + UP * .4 + S * s * .7, tint * m * V3((.94, .87, .97)), w, uvr('pea', .5 + s * .5, v)) for v, u, o, m in ((0, -.30, .95, .8), (1, .74, .30, 1)) for s in (-1, 1)]; g.quad(i0[0], i0[1], i0[3], i0[2])
        if lod == 0:                                                                          # fuzz
            for i in range(110): z = H * (1 - fl) * (i + .5) / 110 + .02; a = i * GA; D = polar(a); c = ax(z) + D * .013; T = (D + UP * .3 + rv(r, .3)).normalized(); S = T.cross(UP).normalized(); g.tri(g.add(c + S * .0016, D, WHITE * .9, wind(z / H), uvr('strap', .5, .85)), g.add(c - S * .0016, D, WHITE * .9, wind(z / H), uvr('strap', .5, .85)), g.add(c + T * .017, D + UP * .3, WHITE, wind(z / H), uvr('strap', .5, .95)))
    r = np.random.default_rng(seed + 40)
    for k in range(nl):
        x, y, H = spikes[k % len(spikes)][:3]; a = k * GA + .5; h = (.08 + .36 * ((k * .618) % 1)) * H; L = r.uniform(.2, .34); D = polar(a); b = V3((x, y, h * .55)); e = b + D * L + UP * (h * .55 + .08); s = r.uniform(.155, .20); N = (UP + D * r.uniform(.1, .5) + rv(r, .1)).normalized(); X = N.cross(D).normalized(); Y = X.cross(N); tn = tintr(r, .8, 1); tn = tn * lerp(.78, 1, smooth(0, .45, e.z))
        rj = [r.uniform(-1, 1, 4) for _ in range(9)]
        if lod < 2: g.tube([b, b.lerp(e, .5) + UP * .03, e] if lod == 0 else [b, e], lambda t: lerp(.0075, .005, t), 4 if lod == 0 else 3, 'stem', lambda t, a: V3((1, .95, .9)) * lerp(.6, .95, t), lambda t: t * .5, False)
        if lod == 0:
            for i in range(9):
                q = TAU * (i + .5) / 9 + rj[i][0] * .07; d = X * cos(q) + Y * sin(q); g.leaf(e, d + N * .42, N, s * (1 + .08 * rj[i][1]), s * .160, 'leaflet', 3, 1, .50, .95 + .2 * rj[i][2], tn * (.94 + .06 * rj[i][3]), (.5, .74), .62, UP * .4 + d * .2, .15 * rj[i][3])
        else:
            ci = g.add(e, N + UP * .5, tn * .7, .5, uvr('palm', .5, .5)); m = 8 if lod == 1 else 6; ring = []
            for i in range(m):
                q = TAU * i / m + PI / 4; kq = .99; u, v = cos(q) * kq, sin(q) * kq; ring.append(g.add(e + (X * u + Y * v) * s * .97 + N * .028, N * .6 + UP * .5 + (X * u + Y * v) * .35, tn, .74, uvr('palm', .5 + u * .5, .5 + v * .5)))
            for i in range(m): g.tri(ci, ring[i], ring[(i + 1) % m])
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- compound umbels
def whiteflower(lod):
    ro = root(nm('whiteflower_a', lod)); g = Geo()
    for k in range(8):
        r = np.random.default_rng(80 + k); bud = k > 5; a = k * GA; H = (.60, .49, .55, .39, .45, .33, .29, .37)[k]; o = .05 + .15 * (min(k, 5) / 6); D = polar(a); top = D * (o * 1.7) + UP * H; b = D * .02; R = .045 if bud else lerp(.142, .098, k / 5); wk = lambda t: t ** 1.5 * .7
        if bud and lod == 2: continue
        P = [b - UP * .03, b.lerp(top, .35) - D * .02, b.lerp(top, .7) - D * .014, top]; g.tube(P if lod == 0 else [P[0], P[2], P[3]] if lod == 1 else [P[0], P[3]], lambda t: lerp(.0085, .0048, t), 5 if lod == 0 else 3, 'stem', lambda t, a: V3((.98, .92, .9)) * lerp(.5, 1, smooth(0, .6, t)), wk, False)
        tl = (UP + D * .16 + rv(r, .05)).normalized(); X = tl.orthogonal().normalized(); Y = tl.cross(X); U = AT.umbel_layout(4 + k % 3)
        if bud: U = U[:7]
        dome = lambda q: R * (.66 - .34 * q * q)
        if lod > 0 and not bud:
            nn = 8; ce = g.add(top + tl * (dome(0) * (.93 if lod == 1 else .84)), tl, WHITE * .95, .85, uvr('umbel', .5, .5)); ring = []
            for i in range(nn): q = TAU * i / nn; d = X * cos(q) + Y * sin(q); ring.append(g.add(top + d * R * 1.12 + tl * (dome(1.0) - .008), tl + d * .7, WHITE * .74, .9, uvr('umbel', .5 + .5 * cos(q) * .99, .5 + .5 * sin(q) * .99)))
            for i in range(nn): g.tri(ce, ring[i], ring[(i + 1) % nn])
            for j in range(2): S = X if j else Y; q = [g.add(top + S * s * R * .98 + tl * (dome(.9) * v), S * s + UP * .2, WHITE * .75, .8, uvr('rays', .5 + s * .5, v)) for v in (0, 1) for s in (-1, 1)]; g.quad(q[0], q[1], q[3], q[2]) if lod == 1 or j else None
            if lod == 2: continue
        for i, (u, v, s) in enumerate(U):
            q = math.hypot(u, v); d = X * u + Y * v; c = top + d * R + tl * (dome(q) + r.uniform(-.05, .05) * R); n = (tl + d * .62 + rv(r, .08)).normalized(); s *= R * (1 if not bud else 1.5); shu = lerp(1, .86, q)
            if lod == 1 and not bud:
                if i % 2 == 0: e1 = n.orthogonal().normalized(); g.card(c + n * .006, e1 * s * 1.0, n.cross(e1) * s * 1.0, n, 'floretC', WHITE * shu * .94, .88, s * .3, .84, .5, UP * .25)
                continue
            m = c - n * s * .55
            g.tube([top - tl * .002, top.lerp(m, .55) + d * R * .10, m], lambda t: lerp(.0022, .0016, t), 3, 'stem', lambda t, a: WHITE * lerp(.7, .95, t), lambda t: .7 + .1 * t, False) if lod == 0 and i % 2 == 0 else g.tube([top - tl * .002, m], lambda t: .0019, 3, 'stem', lambda t, a: WHITE * lerp(.7, .95, t), lambda t: .7 + .1 * t, False)
            e1 = n.orthogonal().normalized(); e2 = n.cross(e1); nf = 5 if bud else 7
            for j in range(nf if lod == 0 else 1):
                qa = j * TAU / (nf - 1) + i * 1.7; of = 0 if j == nf - 1 else 1; dd = e1 * cos(qa) + e2 * sin(qa); nn = (n + dd * .65 * of + rv(r, .12)).normalized(); cc = c + dd * s * .68 * of - n * s * .20 * of + n * s * r.uniform(-.05, .10); sz = s * (.50 if of else .58) * r.uniform(.88, 1.12); rot = r.uniform(0, 6)
                f1 = nn.orthogonal().normalized(); f2 = nn.cross(f1); f1, f2 = f1 * cos(rot) + f2 * sin(rot), f2 * cos(rot) - f1 * sin(rot); out = clamp(dd.dot(X * u + Y * v)) if of else 0
                sh = shu * (1 if not of else lerp(.86, .98, out)) * r.uniform(.93, 1); tn = V3((sh, sh, sh * .97)); sl = 'bud' if bud or (i > 7 and j == (i % 6)) else 'floretC' if (i + j) % 3 else 'floret'
                g.card(cc, f1 * sz, f2 * sz, nn, sl, tn, .88, sz * .30, .80, .45, UP * .25)
        if lod == 0:
            for j in range(6): d = polar(j * TAU / 6 + k); g.leaf(top - tl * .004, d * .8 - tl * .4, tl, R * .30, .004, 'strap', 1, 1, .2, .6, WHITE * .8, (.7, .72), prof=lambda t: 1 - t)
    for k in range(8 if lod < 2 else 6):
        r = np.random.default_rng(180 + k); a = k * GA + 1; e = r.uniform(.55, 1.25); L = r.uniform(.27, .37); T = polar(a) * cos(e) + UP * sin(e); N = UP * cos(e) - polar(a) * sin(e); tn = tintr(r, .82, 1); fr = curve(polar(a) * .015, a, e, r.uniform(-.6, -.1), L, 4)[::(1, 2, 2)[lod]]
        blade(g, fr, lambda t: L * .30, lambda s, x, t: uvr('lace', .01 + t * .98, .5 + s * x * .5), lambda t, x: tn * lerp(.55, 1, smooth(0, .5, t)), lambda t: t * .6, .28, .2, 1 if lod else 2)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- wild grasses
def grass(name, seed, n, H, W, spread, seeds):
    r = np.random.default_rng(seed); ro = root(name); g = Geo()
    for k in range(n):
        a = k * GA + r.uniform(-.3, .3); rr = spread * math.sqrt((k + .5) / n); h = H * r.uniform(.6, 1.1) * (1.1 - .35 * k / n); fr = curve(polar(a) * rr - UP * .03, a + r.uniform(-.7, .7), r.uniform(1.2, 1.5), r.uniform(-.7, .8), h * 1.25, 5, 1.2, r.uniform(-.5, .5)); dry = r.random() < .14
        tn = V3((1, .82, .75)) if dry else tintr(r, .74, 1, .12); w = W * r.uniform(.7, 1.15); tw = r.uniform(-.9, .9); f = r.uniform(-.8, .8); rows = []
        for i, (p, T, S, N) in enumerate(fr):
            t = i / 5; q = f + tw * t; S2 = S * cos(q) + N * sin(q); N2 = N * cos(q) - S * sin(q); nn = UP + N2 * .5 + polar(a) * .25; c = tn * lerp(.45, 1, smooth(0, .5, t)); ww = w * (.6 + 1.2 * t - 1.75 * t * t)
            rows.append([g.add(p, nn, c, t ** 1.4, uvr('strap', .5, 1))] if i == 5 else [g.add(p + S2 * ww * x + N2 * abs(x) * ww * .45, nn - S2 * x * .45, c * (.82 if x == 0 else 1), t ** 1.4, uvr('strap', .5 + x * .48, t)) for x in (-1, 0, 1)])
        g.grid(rows)
    for k in range(seeds):
        a = k * 2.3 + .4; L = H * r.uniform(1.15, 1.5); fr = curve(polar(a) * .02 - UP * .02, a, 1.47, r.uniform(.3, .85), L, 8, 2.2); wf = lambda t: t ** 1.4; g.tube([f[0] for f in fr[::2]], lambda t: lerp(.0036, .0016, t), 3, 'strap', lambda t, a: V3((1, .95, .8)) * lerp(.5, 1, t), wf, v=(.3, 1))
        ns = 15
        for i in range(ns):
            t = .66 + .335 * i / (ns - 1); p, T, S, N = at(fr, t); q = i * 2.4; d = S * cos(q) + N * sin(q); l = lerp(.040, .021, i / ns) * (H / .5) ** .5; tn = V3((1, 1, 1)) * r.uniform(.8, 1.1); st = p + d * .003; dr = (T + d * lerp(.62, .25, i / ns)).normalized(); X = dr.orthogonal().normalized(); Y = dr.cross(X); bw = l * .15     # spikelet: 3-sided spindle
            b = g.add(st, -dr, tn * .7, wf(t), uvr('tan', .5, .1)); m = [g.add(st + dr * l * .42 + (X * cos(u) + Y * sin(u)) * bw, X * cos(u) + Y * sin(u) + UP * .4, tn, wf(t), uvr('tan', .3 + .2 * j, .5)) for j, u in enumerate((0, 2.09, 4.19))]; e = g.add(st + dr * l, dr, tn * V3((1, 1.05, .95)), wf(t), uvr('tan', .5, .95))
            for j in range(3): g.tri(b, m[j], m[(j + 1) % 3]); g.tri(e, m[j], m[(j + 1) % 3])
    obj(name + '_plant', g, M['grass'], ro)

# ---------------------------------------------------------------- broadleaf ground cover
def broadleaf(lod):
    ro = root(nm('broadleaf_a', lod)); g = Geo(); n = 11
    for k in range(n):
        r = np.random.default_rng(210 + k); inner = k / (n - 1); a = k * GA + r.uniform(-.15, .15); D = polar(a); L = lerp(.45, .23, inner) * r.uniform(.9, 1.1); st = lerp(.17, .12, inner); e = lerp(.75, 1.32, inner); b = D * .03 - UP * .03; tip = b + (D * cos(e) + UP * sin(e)) * (st + .03); sl = 'broadA' if k % 3 else 'broadB'
        g.tube([b, b.lerp(tip, .5) + UP * .01, tip] if lod == 0 else [b, tip], lambda t: lerp(.013, .008, t), 5 if lod == 0 else 3, 'stem', lambda t, a: V3((1, .85, .85)) * lerp(.5, .9, t), lambda t: t * .3, False)
        sg, m = ((11, 4) if k < 7 else (9, 3)) if lod == 0 else (4, 2 if k < 7 else 1); fr = curve(tip, a, e - .1, lerp(-.80, -.05, inner), L, sg, .8, r.uniform(-.3, .3)); tn = tintr(r, .78, .96).lerp(WHITE, inner * .7); v0, f0 = len(g.v), len(g.f); hw = L * (.33 if sl == 'broadA' else .295); rl = r.uniform(-.35, .35); ph = r.uniform(0, 6); rows = []; nv = 11 if sl == 'broadA' else 12
        for i, (p, T, S, N) in enumerate(fr):
            t = i / sg; q = rl * t; S2 = S * cos(q) + N * sin(q); N2 = N * cos(q) - S * sin(q); row = []
            for j in range(-m, m + 1):
                x = j / m; ax = abs(x); h = ax * hw * .36 - .32 * hw * ax * ax + hw * .07 * ax * sin(t * 8 + ph + x * 2) + (hw * .045 * (1 if (i + abs(j)) % 2 else -1) * (j != 0) * sin(PI * t) if lod == 0 else 0)
                row.append(g.add(p + S2 * x * hw * cos(.34) + N2 * h, N2 - S2 * x * .15 + UP * .5 + D * .2, tn * lerp(.58, 1, smooth(0, .6, t)) * (.86 if j == 0 else 1), .25 + .75 * t ** 1.3, uvr(sl, .5 + x * .5, .003 + t * .994)))
            rows.append(row)
        g.grid(rows); g.refine(v0, f0, .4)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- ivy curtain, front = -Y
def ivy(lod):
    ro = root(nm('ivy_a', lod)); g = Geo()
    for k, (x, L) in enumerate(((-.62, 3.7), (-.28, 5.0), (.06, 4.3), (.36, 4.8), (.68, 3.1))):
        r = np.random.default_rng(130 + k); y0 = r.uniform(-.1, .1); ph = r.uniform(0, 6); am = r.uniform(.05, .11)
        f = lambda t: V3((x + am * sin(t * 5 + ph) * (.3 + t), y0 + .07 * cos(t * 6 + ph) * (.3 + t), .05 - t * (L + .05)))
        tw = lambda t, o: f(t) + polar(t * L * 5.2 + o) * lerp(.030, .008, t); ns = int(L * 4.4)
        for o, rad in ((0, .016), (PI, .011)) if lod == 0 else ((0, .019),): g.tube([(tw(i / ns, o) if lod == 0 else f(i / 6)) for i in range(ns + 1 if lod == 0 else 7)], lambda t: lerp(rad, rad * .3, t), 4 if lod == 0 else 3, 'wood', lambda t, a: WHITE.lerp(V3((.9, 1, .7)), t) * .9, lambda t: t ** 1.2, v=(0, 1), ovl=.1)
        n = int(L * (15.5 if lod == 0 else 7.6))
        for i in range(n):
            t = (i + .6) / n; p = f(t) if lod else tw(t, 0 if i % 2 else PI); a = i * 2.4 + r.uniform(-.5, .5) + k; D = polar(a); s = lerp(.255, .115, t ** 1.3) * r.uniform(.72, 1.18); W = clamp(t ** 1.1 + .05); tn = tintr(r, .74, 1).lerp(WHITE, t * .5); dn = r.uniform(.45, 1.2); T = (D * .8 - UP * dn + rv(r, .2)).normalized(); N = (D * dn + UP * .8 + rv(r, .15)).normalized()
            if lod: g.leaf(p + UP * .1, (D * .45 - UP).normalized(), D + UP * .45, s * 1.5, s * .75, 'ivyC', 1, 1, -.25, .1, tn * .95, (W, W + .08), .85, D * .4 + UP * .2, uv=(1, 0)); continue
            j = p + D * s * r.uniform(.25, .5) + UP * s * .08; q0 = V3((-D.y, D.x, 0)) * .0028; v = [g.add(c, D + UP * .4, V3((1, .8, .75)) * .9, W, uvr('stem', .5 + u, .5)) for c, u in ((p - q0, -.1), (p + q0, .1), (j + q0, .1), (j - q0, -.1))]; g.quad(*v)
            g.leaf(j - T * s * .26, T, N, s, s * .5, 'ivyA' if i % 4 else 'ivyB', 2, 1, .30, r.uniform(.2, .8), tn, (W, min(1, W + .08)), .84, D * .35 + UP * .3, r.uniform(-.3, .3), flip=i % 2 == 0)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- mushrooms
def shelf(lod):
    ro = root(nm('mushroom_shelf_a', lod)); g = Geo(); AN = 22 if lod == 0 else 9
    band = [(0, lin(96, 66, 46)), (.20, lin(134, 88, 54)), (.30, lin(92, 60, 42)), (.42, lin(178, 122, 70)), (.52, lin(190, 138, 82)), (.60, lin(118, 74, 46)), (.68, lin(196, 138, 80)), (.76, lin(150, 98, 58)), (.86, lin(212, 162, 102)), (.95, lin(238, 212, 164)), (1, lin(248, 232, 196))]
    B = ((-.02, .0, .36, .0, .8), (.17, .23, .27, .3, .85), (-.19, .27, .22, -.35, .85), (.02, .44, .17, .1, .9), (.26, -.17, .16, .45, .9), (-.27, -.13, .115, -.4, .9), (.27, .43, .085, .3, .95), (.08, -.10, .13, .15, .95), (-.05, .19, .10, -.1, .95), (.02, -.24, .10, .0, .95))
    for bi, (x, z, R, yaw, dep) in enumerate(B[:10 if lod == 0 else 6]):
        r = np.random.default_rng(310 + bi); ph = r.uniform(0, 6); v0, f0 = len(g.v), len(g.f)
        top = [(0, .20), (.18, .198), (.30, .178), (.42, .172), (.52, .150), (.60, .122), (.70, .108), (.80, .076), (.90, .046), (.965, .020), (1., -.018), (.985, -.052), (.93, -.070), (.86, -.066), (.45, -.115), (0, -.17)] if lod == 0 else [(0, .20), (.42, .172), (.70, .108), (.92, .040), (1., -.022), (.93, -.070), (0, -.17)]
        ir = 10 if lod == 0 else 4; rows = []; rm = Matrix.Rotation(yaw, 3, 'Z')
        for i, (q, h) in enumerate(top):
            row = []
            for j in range(AN):
                a = lerp(-.06, PI + .06, j / (AN - 1)); wv = 1 + (.030 * sin(a * 3 + ph) + .022 * sin(a * 8 + ph * 2) + .010 * sin(a * 17 + ph)) * q; rx = R * q * wv; ry = R * dep * q * wv; d = rm @ V3((cos(a), -sin(a), 0)); p = V3((x, .035, z)) + V3((d.x * rx, d.y * ry, R * (h * 1.15 + (.035 * sin(a * 3 + ph) + .014 * sin(a * 8 + ph * 2)) * q)))
                if i <= ir: c = grad(band, clamp(q + .03 * sin(a * 7 + ph) * (q < .95))); nn = UP * (1.1 - q * .6) + d * q; c = c * lerp(.55, 1, smooth(0, .45, q)); uv = uvr('zone', .5 + .5 * cos(a * 2 + bi), .02 + .96 * q)
                else: c = lin(250, 236, 204).lerp(lin(186, 150, 108), smooth(1, 0, q)) * lerp(.55, .92, q); nn = d * .4 - UP; uv = uvr('pore', .5 + .5 * d.x * q, .5 + .5 * d.y * q)
                row.append(g.add(p, nn, c * r.uniform(.96, 1), 0, uv))
            rows.append(row)
            if i == ir: g.grid(rows); rows = [[g.add(g.v[m], g.n[m], g.c[m], 0, uvr('pore', .5 + .49 * cos(PI * j / (AN - 1)), .5 - .49 * sin(PI * j / (AN - 1)))) for j, m in enumerate(row)]]       # split ring: new texture tile
        g.grid(rows); g.refine(v0, f0, .9)
    obj(ro.name + '_plant', g, M['plant'], ro)

def mushroom(lod):
    ro = root(nm('mushroom_a', lod)); g = Geo(); capc = [(0, lin(206, 98, 52)), (.35, lin(190, 72, 38)), (.70, lin(182, 66, 36)), (.90, lin(212, 116, 66)), (1, lin(240, 196, 142))]
    for mi, (x, y, H, R, lean, op) in enumerate(((0, .01, .36, .17, (.03, .02), 1), (.155, -.09, .235, .115, (.06, -.05), .8), (-.13, -.10, .16, .078, (-.04, -.03), .45), (.07, -.155, .10, .044, (.01, -.02), .15), (-.13, .09, .20, .085, (-.06, .04), .6))[:5 if lod == 0 else 4]):
        r = np.random.default_rng(410 + mi); SD = (24 if R > .1 else 16) if lod == 0 else (10 if R > .1 else 7); ph = r.uniform(0, 6)
        b = V3((x, y, -.03)); top = V3((x + lean[0], y + lean[1], H)); ln = V3((*lean, 0)); f = lambda t: b.lerp(top, t) - ln * (sin(t * PI) * .55); ax = (top - f(.8)).normalized(); X = ax.orthogonal().normalized(); Y = ax.cross(X); rad = R * .17
        ns = 9 if lod == 0 else 3; g.tube([f(i / ns) for i in range(ns + 1)], lambda t: rad * (1.75 - 2.2 * t + 1.35 * t * t), 10 if lod == 0 else 6, 'cap', lambda t, a: lin(206, 184, 150).lerp(lin(250, 242, 222), smooth(0, .6, t)) * lerp(.5, 1, smooth(.02, .45, t)) * (.70 if t > .92 else 1), lambda t: .15 * t, False, v=(.95, .1), ovl=.05 if lod == 0 else 0)
        hh = lerp(1.05, .62, op); P = [(.0, 1., 0), (.14, .985, .13), (.30, .945, .28), (.46, .87, .44), (.62, .74, .60), (.76, .575, .74), (.88, .37, .87), (.965, .17, .96), (1., .03, 1), (.985, -.055, 1.05), (.93, -.075, 1.1)] if lod == 0 else [(.0, 1., 0), (.34, .93, .3), (.72, .64, .7), (.95, .22, .93), (1., -.03, 1)]
        wv = lambda a, q: (1 + (.035 * sin(a * 3 + ph) + .022 * sin(a * 7 + ph * 2) * smooth(.6, 1, q)) * q, (.045 * sin(a * 2 + ph) + .035 * sin(a * 5 + ph) * smooth(.6, 1, q)) * q); v0, f0 = len(g.v), len(g.f); rows = []
        def pt(a, q, h): w1, w2 = wv(a, q); return top + (X * cos(a) + Y * sin(a)) * R * q * w1 + ax * R * (h * hh + w2)
        for q, h, k in P:
            if q == 0: rows.append([g.add(top + ax * R * hh, ax, capc[0][1], .2, uvr('cap', .5, .02))]); continue
            rows.append([g.add(pt(a, q, h), ax * (1.15 - k * .8) + (X * cos(a) + Y * sin(a)) * k, grad(capc, min(k, 1)) * (1 if k <= 1 else .9), .2, uvr('cap', 1 - abs(2 * i / SD - 1), k * .92)) for i, a in enumerate(TAU * i / SD for i in range(SD))])
        g.grid(rows, True); g.refine(v0, f0, .9); v0, f0 = len(g.v), len(g.f)
        q0, h0, _ = P[-1]; cr = [(q0, h0, .92), (.60, .16, .8), (.15, .26, .5)] if lod == 0 else [(q0, h0, .9), (.15, .2, .5)]; gl = lin(255, 244, 216)                     # underside + real lamellae
        g.grid([[g.add(pt(a, q, h), -ax + (X * cos(a) + Y * sin(a)) * .3, gl * s * (.55 if q < .3 else .85), .2, uvr('gill', 1 - abs(2 * i / SD - 1), q)) for i, a in enumerate(TAU * i / SD for i in range(SD))] for q, h, s in cr], True)
        if lod == 0 and op > .3:
            ng = 40 if R > .1 else 26
            for i in range(ng):
                a = TAU * i / ng + r.uniform(-.03, .03); T = X * -sin(a) + Y * cos(a); u = [g.add(pt(a, q, h), T + ax * -.5, gl * s, .2, uvr('gill', .35, v)) for q, h, s, v in ((.95, -.06, .95, 1), (.60, .16, .68, .6), (.18, .25, .55, .2), (.20, .06, .92, .2), (.62, -.05, 1, .6))]; g.quad(u[0], u[1], u[4], u[4]) if 0 else (g.tri(u[0], u[1], u[4]), g.quad(u[1], u[2], u[3], u[4]))
        if op > .5 and R > .08:                                                                 # hanging ring
            t0 = .72; c = f(t0); Tx = (f(.8) - f(.64)).normalized(); A = Tx.orthogonal().normalized(); Bx = Tx.cross(A); sd = 18 if lod == 0 else 6; rr = rad * 1.02; v0, f0 = len(g.v), len(g.f)
            g.grid([[g.add(c + (A * cos(a) + Bx * sin(a)) * rr * q * (1 + .10 * sin(a * 5 + ph) * (q > 1.5)) + Tx * rr * h * (1 + .12 * sin(a * 4 + ph)), (A * cos(a) + Bx * sin(a)) + Tx * nz, lin(255, 250, 232) * s, .1, uvr('gill', 1 - abs(2 * i / sd - 1), .2 + .3 * q)) for i, a in enumerate(TAU * i / sd for i in range(sd))] for q, h, s, nz in ([(.95, .35, .8, .5), (1.5, .05, 1, .6), (1.95, -.45, 1, .2), (1.85, -.50, .8, -.6), (1.05, -.02, .6, -.6)] if lod == 0 else [(.95, .35, .8, .5), (1.9, -.45, 1, .3)])], True); g.refine(v0, f0, .6)
        nwt = int((26 if lod == 0 else 5) * (R / .17) * (op > .1)) if R > .06 else 5 if lod == 0 else 0
        for i in range(nwt):                                                                    # raised flecks
            q = .10 + .78 * ((i * .618) % 1) ** .8; a = i * GA + r.uniform(-.3, .3); h = np.interp(q, [p[0] for p in P[:9]], [p[1] for p in P[:9]]); c = pt(a, q, h); d = X * cos(a) + Y * sin(a); nn = (ax * (1.15 - q * .8) + d * q).normalized(); s = R * r.uniform(.045, .135) * (1.1 - .5 * q); u = nn.orthogonal().normalized(); v = nn.cross(u); m = 6 if lod == 0 else 4; tn = lin(252, 238, 208)
            ap = g.add(c + nn * s * .55, nn, tn, .2, uvr('cap', .5, .1)); r1 = [g.add(c + (u * cos(TAU * j / m) + v * sin(TAU * j / m)) * s * (jj := r.uniform(.7, 1.15)) * .72 + nn * s * .42, nn + (u * cos(TAU * j / m) + v * sin(TAU * j / m)) * .5, tn, .2, uvr('cap', .45 + .02 * j, .15)) for j in range(m)] if lod == 0 else None
            r2 = [g.add(c + (u * cos(TAU * j / m) + v * sin(TAU * j / m)) * s * r.uniform(.85, 1.15) - nn * R * .012, nn * .3 + (u * cos(TAU * j / m) + v * sin(TAU * j / m)), tn * V3((.82, .70, .56)), .2, uvr('cap', .45 + .02 * j, .2)) for j in range(m)]
            g.grid([r2, r1, [ap]] if r1 else [r2, [ap]], True)
    obj(ro.name + '_plant', g, M['plant'], ro)

# ---------------------------------------------------------------- clover patch
def clover(lod):
    ro = root(nm('clover_a', lod)); g = Geo(); n = 62
    for k in range(n):
        r = np.random.default_rng(510 + k); a = k * GA; q = .46 * math.sqrt((k + .5) / n); b = polar(a) * q + rv(r, .02); b.z = -.02; h = lerp(.17, .08, q / .46) * r.uniform(.7, 1.25); e = b + polar(a) * h * .35 + UP * h; s = r.uniform(.056, .084); tn = tintr(r, .78, 1) * lerp(.8, 1, smooth(.05, .16, h)); N = (UP + polar(a) * r.uniform(0, .5) + rv(r, .15)).normalized(); X = N.orthogonal().normalized(); Y = N.cross(X); a0 = r.uniform(0, 6); j = [r.uniform(-1, 1, 3) for _ in range(4)]
        if k % 5 == 4: s *= .8
        if lod: g.card(e, (X * cos(a0) + Y * sin(a0)) * s * 1.04, (Y * cos(a0) - X * sin(a0)) * s * 1.04, N, 'clover3', tn, .6, -s * .12, 1, .3, UP * .4); continue
        g.tube([b, e], lambda t: .0026, 3, 'stem', lambda t, a: V3((1, .9, .85)) * lerp(.55, .9, t), lambda t: t * .5, False)
        for i in range(4 if k == 17 else 3):
            t = a0 + i * TAU / (4 if k == 17 else 3) + j[i][0] * .12; d = X * cos(t) + Y * sin(t); g.leaf(e, d + N * (.45 + .2 * j[i][1]), N, s, s * .50, 'clover', 2, 1, .28, .75, tn * (.95 + .05 * j[i][2]), (.5, .62), .74, UP * .4)
    for k in range(4):
        r = np.random.default_rng(560 + k); a = k * GA * 1.7 + .6; b = polar(a) * (.10 + .26 * (k / 5)); b.z = -.02; h = r.uniform(.15, .23); c = b + polar(a) * .03 + UP * h; R = r.uniform(.030, .038); g.tube([b, b.lerp(c, .5) + UP * .01, c] if lod == 0 else [b, c], lambda t: .0036, 4 if lod == 0 else 3, 'stem', lambda t, a: V3((1, .9, .9)) * lerp(.5, .95, t), lambda t: t * .6, False)
        if lod:
            for d in (UP, polar(a), polar(a + 2.1), polar(a + 4.2)): X = d.orthogonal().normalized(); g.card(c + d * R * .35, X * R * 1.05, d.cross(X) * R * 1.05, d, 'chead', WHITE * (.95 if d is UP else .8), .62, R * .35, .8, .5)
            continue
        nf = 42
        for i in range(nf):
            z = 1 - (i + .5) / nf * 1.62; ang = i * GA; q = math.sqrt(1 - z * z); d = V3((q * cos(ang), q * sin(ang), z)); dr = (d + UP * .35).normalized(); tn = V3((.96, .84, .86)).lerp(WHITE, clamp(z * .7 + .6)) * lerp(.74, 1, clamp(z * .5 + .5)); g.leaf(c + d * R * .25, dr, d.cross(polar(ang + PI / 2)) if abs(z) < .95 else polar(ang), R * r.uniform(.72, .88), R * .20, 'cfl', 1, 1, .55, .2, tn, (.6, .64), .62, d * 1.2)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- moss cushion with sporophytes
def mossclump(lod):
    ro = root(nm('mossclump_a', lod)); g = Geo(); LB = ((0, 0, .30, .20), (.25, .10, .19, .135), (-.22, .13, .20, .12), (.06, -.24, .20, .13), (-.21, -.14, .15, .09), (.24, -.15, .13, .075))
    def hgt(x, y): return max(h * math.sqrt(max(0, 1 - ((x - a) ** 2 + (y - b) ** 2) / R ** 2)) for a, b, R, h in LB)
    A, K = (30, 9) if lod == 0 else (12, 3); rows = []; v0, f0 = len(g.v), len(g.f); lim = []
    for i in range(A):
        a = TAU * i / A; q = .05
        while hgt(q * cos(a), q * sin(a)) > .012 and q < .6: q += .004
        lim.append(q)
    lim = [(lim[i - 1] + 2 * lim[i] + lim[(i + 1) % A]) / 4 for i in range(A)]
    for k in range(K + 1):
        s = (k / K) ** .8
        if k == 0: rows.append([g.add((0, 0, hgt(0, 0)), UP, WHITE, 0, uvr('mossT', .4, .02))]); continue
        row = []
        for i in range(A):
            a = TAU * i / A; q = lim[i] * s; x, y = q * cos(a), q * sin(a); z = hgt(x, y) if k < K else -.03; av = sum(hgt(x + .03 * cos(b), y + .03 * sin(b)) for b in (0, 1.57, 3.14, 4.71)) / 4; c = WHITE * clamp(.92 + (z - av) * 12, .5, 1) * lerp(.55, 1, smooth(-.02, .09, z)); row.append(g.add((x, y, z), UP + polar(a) * s, c, 0, uvr('mossT', .02 + .8 * (i % 2), .02 + .5 * (k % 2))))
        rows.append(row)
    g.grid(rows, True); g.refine(v0, f0, .8); r = np.random.default_rng(61); n = 440 if lod == 0 else 78; sp = []
    def spot(i, n, k=.94):
        a = i * GA; q = math.sqrt((i + .5) / n) * k; x = a % TAU / TAU * A; j = int(x) % A; L = lerp(lim[j], lim[(j + 1) % A], x - int(x)); x, y = q * L * cos(a), q * L * sin(a); z = hgt(x, y); e = .012; return V3((x, y, z)), V3((hgt(x - e, y) - hgt(x + e, y), hgt(x, y - e) - hgt(x, y + e), e * 2.6)).normalized()
    for i in range(n):
        p, nn = spot(i, n, .94 if lod == 0 else .80); s = r.uniform(.036, .058) * (1 if lod == 0 else 1.55); d = (nn + UP * .25 + rv(r, .4 if lod == 0 else .2)).normalized(); X = d.orthogonal().normalized(); q = r.uniform(0, 6); X = X * cos(q) + d.cross(X) * sin(q); tn = tintr(r, .72, 1, .12) * lerp(.7, 1, smooth(0, .1, p.z))
        g.leaf(p - nn * s * (.22 if lod == 0 else .38), d, X, s, s * .70, 'mossK', 1, 1, .5, .3, tn, (0, .05), .62, nn * 1.8)
    for i in range(20 if lod == 0 else 8):
        p, nn = spot(i * (1 if lod == 0 else 2) + 2, 30, .8); h = r.uniform(.07, .12); a = r.uniform(0, 6); D = polar(a); P = [p - nn * .01, p + UP * h * .6 + D * .006, p + UP * h + D * .018, p + UP * h * .97 + D * .032]; g.tube([P[0], P[1], P[2]] if lod == 0 else [P[0], P[2]], lambda t: .0021, 3, 'tan', lambda t, a: V3((1, .55, .45)), lambda t: t * .25, False)
        g.ball(P[2].lerp(P[3], .6) - UP * .002, .0072, (P[3] - P[2] - UP * .012).normalized(), 'tan', V3((1, .92, .62)) * r.uniform(.8, 1), .25, 4, 3 if lod == 0 else 2, 1.8)
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- bluebell
def bell(g, p, D, L, R, tint, w, ph):
    X = D.orthogonal().normalized(); Y = D.cross(X); v0, f0 = len(g.v), len(g.f); rows = [[g.add(p, -D, tint * .75, w, uvr('bell', .5, 0))]]; n = 12
    for z, r0, tz, tr in ((.10, .52, 0, 0), (.42, .86, 0, 0), (.76, .92, .02, .04), (.93, 1.05, .17, .62)):
        rows.append([g.add(p + D * L * (z + (tz if k % 2 == 0 else -tz * .35)) + (X * cos(a) + Y * sin(a)) * R * (r0 + (tr if k % 2 == 0 else -.04)), X * cos(a) + Y * sin(a) - D * .2, tint * lerp(.8, 1, z) * (1 if k % 2 == 0 else .88), w + .05 * z, uvr('bell', .5 if k % 2 == 0 else .02, z)) for k, a in enumerate(TAU * k / n + ph for k in range(n))])
    g.grid(rows, True); g.refine(v0, f0, .7)
    q = [g.add(p + D * L * z + X * s * R * .10, X * s + D * .4, V3((1, 1, .85)), w, uvr('cfl', .5, .6)) for z, s in ((.3, -1), (.3, 1), (.98, 1), (.98, -1))]; g.quad(*q)
def bluebell(lod):
    ro = root(nm('bluebell_a', lod)); g = Geo()
    for si, (x, y, H, az, nb) in enumerate(((0, 0, .66, .3, 11), (-.07, .05, .54, 2.6, 9), (.06, .07, .47, 4.5, 8))):
        r = np.random.default_rng(620 + si); fr = curve((x, y, -.03), az, 1.50, .1, H * 1.16, 14, 3.2); D = polar(az); wf = lambda t: .8 * t ** 1.6
        g.tube([f[0] for f in (fr if lod == 0 else fr[::4] if lod == 1 else fr[::7])], lambda t: lerp(.0085, .0032, t), 6 if lod == 0 else 3, 'stem', lambda t, a: WHITE.lerp(V3((.78, .72, 1)), smooth(.4, 1, t)) * lerp(.5, .95, smooth(0, .4, t)), wf)
        if lod == 2:
            for q in (0, PI / 2):
                S = D * cos(q) + V3((-D.y, D.x, 0)) * sin(q); Nn = V3((-S.y, S.x, 0)); z0 = -.02; zt = fr[-1][0].z + .03; bx = V3((x, y, 0)); w = H * .19; v = [g.add(bx + S * (o + w * (1.25 if s > 0 else -.45)) + UP * z, Nn * .5 + UP * .5 + S * s * .5, WHITE * .95, wf(t), uvr('raceme', .5 + s * .5, t)) for t, z, o in ((0, z0, 0), (1, zt, 0)) for s in (-1, 1)]; g.quad(v[0], v[1], v[3], v[2])
            continue
        for i in range(nb):
            t = .52 + .475 * i / (nb - 1); p, T, S, N = at(fr, t); sd = (1 if i % 2 else -1) * (.95 - .5 * i / nb); k = 1 - i / (nb - 1); L = lerp(.044, .078, k ** .7) * r.uniform(.94, 1.06); d = (D * .75 + S * sd + UP * .15).normalized(); j = p + d * .032 + UP * .004; hd = (UP * -1 + d * lerp(.35, .55, r.random()) + D * .12).normalized(); op = smooth(.02, .3, k); w = wf(t)
            tn = V3((1, .96, 1)).lerp(V3((.86, 1, 1)), r.random()) * r.uniform(.86, 1)
            if lod == 0:
                g.tube([p, j - UP * .001, j + hd * .010], lambda t: .0022, 3, 'stem', lambda t, a: V3((.8, .75, 1)), lambda t: w, False); g.leaf(p, d + UP * .1, UP, .034, .005, 'bell', 1, 1, .3, .5, V3((.9, .85, .95)), (w, w), prof=lambda t: 1 - t)
                if op > .3: bell(g, j + hd * .006, hd, L, L * .285, tn, w, i)
                else: g.ball(j + hd * L * .45, L * .20, hd, 'bell', tn * V3((.82, .92, .95)), w, 6, 4, 2.2)
            else:
                X = hd.cross(UP).normalized() if abs(hd.z) < .98 else D.cross(UP)
                for q in (0, PI / 2): S2 = X * cos(q) + hd.cross(X) * sin(q); Nn = S2.cross(hd); v = [g.add(j + hd * L * 1.12 * t + S2 * s * L * .52, d + S2 * s * .5 + UP * .2, tn * .95, w, uvr('bellC', .5 + s * .5, 1 - t)) for t in (0, 1) for s in (-1, 1)]; g.quad(v[0], v[1], v[3], v[2])
    for k in range(9):
        r = np.random.default_rng(640 + k); a = k * GA + .8; L = r.uniform(.34, .50); w = r.uniform(.013, .019); e0 = r.uniform(.9, 1.35); fr = curve(polar(a) * .025 - UP * .03, a, e0, r.uniform(-.9, -.2), L, 8, 1.3, r.uniform(-.3, .3))[::(1, 2, 4)[lod]]; tn = tintr(r, .74, .95); m = 2 if lod == 0 else 1
        blade(g, fr, lambda t: w * (min(1, .55 + t * 1.6)) * (1 - t ** 4 * .97), lambda s, x, t: uvr('strap', .5 + s * x * .48, t * .85), lambda t, x: tn * lerp(.5, 1, smooth(0, .5, t)) * (.86 if x == 0 else 1), lambda t: .6 * t ** 1.4, .55, .25, m, r.uniform(-.7, .7))
    obj(ro.name + '_leaf', g, M['leaf'], ro)

# ---------------------------------------------------------------- coneflower
CZ = 1.36                       # cone equator height
def coneflower():
    r = np.random.default_rng(77); ro = root('coneflower')
    # --- cone: dome + golden-angle spikes (chaff) + pollen
    g = Geo(); rx, rz = .184, .190; rows = []; A = 20
    dome = lambda ph: (rx * cos(ph) ** .9 if ph < PI / 2 - 1e-3 else 0, CZ + rz * sin(ph) if ph > 0 else CZ + .11 * sin(ph))
    for i in range(9):
        ph = lerp(-PI / 2 * .85, PI / 2, i / 8); q, z = dome(ph); cc = grad([(0, lin(60, 84, 34)), (.3, lin(46, 54, 24)), (.5, lin(38, 26, 16)), (1, lin(50, 50, 20))], i / 8)
        rows.append([g.add((0, 0, z), UP, cc, .3)] if i == 8 else [g.add((q * cos(TAU * j / A), q * sin(TAU * j / A), z), (cos(TAU * j / A) * cos(ph), sin(TAU * j / A) * cos(ph), sin(ph)), cc, .3) for j in range(A)])
    g.grid(rows, True); NS = 540
    c0 = [(0, lin(44, 46, 22)), (.5, lin(56, 58, 24)), (1, lin(84, 88, 30))]; c1 = [(0, lin(78, 26, 28)), (.35, lin(104, 34, 24)), (.7, lin(128, 54, 22)), (1, lin(126, 104, 34))]; c2 = [(0, lin(156, 46, 40)), (.35, lin(214, 84, 26)), (.7, lin(244, 138, 26)), (1, lin(246, 164, 40))]; c3 = [(0, lin(214, 84, 66)), (.35, lin(236, 96, 44)), (.7, lin(240, 104, 36)), (1, lin(238, 120, 40))]; pol = []
    for i in range(NS):
        sz = 1 - ((i + .5) / NS) ** 1.10 * 1.16; ph = math.asin(clamp(sz, -1, 1)); a = i * GA; q, z = dome(ph); k = clamp((sz + .16) / 1.16); D = V3((cos(a) * cos(ph), sin(a) * cos(ph), sin(ph))); D = (D + UP * (.26 * (1 - k)) + rv(r, .055)).normalized(); p = V3((q * cos(a), q * sin(a), z)) - D * .008
        L = lerp(.068, .050, k ** 2) * r.uniform(.86, 1.14) * (1 - .35 * smooth(.93, 1, k)); w = lerp(.0080, .0064, k); X = D.orthogonal().normalized(); Y = D.cross(X); o = r.uniform(0, 6); jj = r.uniform(.84, 1.06); bend = (UP * .10 + rv(r, .05)) * L; v0, f0 = len(g.v), len(g.f); R = []
        for t, wd, cs in ((0, .85, c0), (.46, 1., c1), (.76, .66, c2)): R.append([g.add(p + D * L * 1.12 * t + bend * t * t + (X * cos(o + u) + Y * sin(o + u)) * w * wd, D * .5 + X * cos(o + u) + Y * sin(o + u), grad(cs, k) * jj * (1 if t else .75), .3 + .02 * t) for u in (0, PI / 2, PI, 1.5 * PI)])
        g.grid(R + [[g.add(p + D * L * 1.12 + bend, D, grad(c3, k) * jj, .33)]], True)
        if .08 < k < .62 and i % 2: pol.append((p, D, L, X, Y))
    for i in range(330):                                              # pollen grains caught between the lower spikes
        p, D, L, X, Y = pol[i % len(pol)]; a = r.uniform(0, 6); d = X * cos(a) + Y * sin(a); c = p + D * L * r.uniform(.55, 1.0) + d * .0085; s = r.uniform(.0018, .0036); cc = lin(248, 200, 92) * r.uniform(.8, 1); t = [g.add(c + v * s, v, cc, .32) for v in (D, d * .9 - D * .4, D.cross(d) * .9 - D * .4 - d * .3, D.cross(d) * -.9 - D * .4 - d * .3)]
        for q in ((0, 1, 2), (0, 2, 3), (0, 3, 1)): g.tri(*[t[x] for x in q])
    obj('cone', g, M['cone'], ro)
    # --- petals: three poses share one topology; top + bottom sheets meet at the rim (lens-shaped thickness)
    NP, VC, NS2 = 14, 10, 13; dl = TAU / NP; g = Geo(); closed = []; mid = []; par = [lerp(-1, 1, j / VC) for j in range(VC + 1)]
    groove = [0, .30, .55, -.45, .35, .02, .35, -.45, .55, .30, 0]; NOT = ([.88, .935, .985, .945, .975, 1., .965, .94, .99, .94, .88], [.89, .95, .98, .99, .935, .955, .99, .995, .95, .92, .87], [.87, .92, .955, .985, .99, .945, .985, .97, .935, .945, .89])
    hw = lambda s: .021 + .062 * smooth(0, .62, s) - .030 * smooth(.78, 1.05, s) + .004 * sin(s * PI)
    pal = [(0, lin(158, 40, 98)), (.16, lin(204, 70, 138)), (.45, lin(238, 118, 182)), (.8, lin(248, 144, 198)), (1, lin(250, 184, 210))]
    for k in range(NP):
        az = k * dl + r.uniform(-.06, .06); az0 = k * dl; ln = .47 * r.uniform(.88, 1.06); eo0 = math.radians(r.uniform(-14, 2)); eo1 = math.radians(r.uniform(-78, -52)); lay = .012 * (k % 2); tw = r.uniform(-.34, .34); jit = r.uniform(.90, 1.0); wo = r.uniform(.92, 1.05); cup = r.uniform(-.34, -.10); rip = r.uniform(.003, .008); rp = r.uniform(0, 6); nt = NOT[k % 3]; nt = nt[::-1] if r.random() < .5 else nt; sb = r.uniform(-.05, .05)
        def flat(s, e0, e1, pw, l):
            n = 14; p = V3((.142, 0, CZ - .030 - lay))
            for i in range(n): e = lerp(e0, e1, clamp((i + .5) / n * s) ** pw); p += V3((cos(e), 0, sin(e))) * (l * s / n)
            e = lerp(e0, e1, s ** pw); return p, V3((-sin(e), 0, cos(e)))
        grid_ = []
        for i in range(NS2 + 1):
            row = []
            for j, v in enumerate(par):
                s = i / NS2 * lerp(1, nt[j], (i / NS2) ** 4); w = hw(s) * wo; gr = groove[j] * smooth(.02, .25, s) * (1 - .4 * smooth(.85, 1, s))
                def pose(e0, e1, pw, cup, l, a, twist, rk):
                    p, N = flat(s, e0, e1, pw, l); S = V3((0, 1, 0)); q = twist * s; S2 = S * cos(q) + N * sin(q); N2 = N * cos(q) - S * sin(q)
                    return Matrix.Rotation(a, 3, 'Z') @ (p + S2 * (v * w + sb * s * s * rk) + N2 * (.0075 * gr + cup * v * v * w + rip * rk * sin(s * 7 + rp + v * 1.5) * abs(v) * s))
                po = pose(eo0, eo1, .62, cup, ln, az, tw, 1); pm = pose(-.2, 1.0, .75, .32, ln * .95, lerp(az, az0, .5), tw * .3, .4)
                if s < .2: q = s / .2; R = lerp(.142, .262, sin(q * PI / 2)); z = CZ + .02 - .065 * cos(q * PI / 2)        # closed: imbricate bud, offset linear in angle so neighbours never cross
                else: q = ((s - .2) / .8) ** .95; R = max(.262 * (1 - q ** 1.9), .014); z = CZ + .02 + .43 * q
                ha = clamp(w * 1.05 / max(R, .02), dl * lerp(.42, .62, smooth(.05, .25, s)), dl * .95); da = v * ha; tt = az0 + da + .62 * s ** 1.6
                R2 = R + (.040 * da) * smooth(.03, .2, s) * lerp(1, .4, smooth(.75, 1, s)) - .0016 * gr; pc = V3((R2 * cos(tt), R2 * sin(tt), z))
                c = grad(pal, s) * jit; c = c * (1 + .42 * min(0, groove[j]) + .06 * max(0, groove[j]) + .05 * v) * lerp(.60, 1, smooth(0, .22, s)); row.append((po, pc, pm, c, s, v))
            grid_.append(row)
        def norms(pi):
            G = [[grid_[i][j][pi] for j in range(VC + 1)] for i in range(NS2 + 1)]; return [[((G[min(i + 1, NS2)][j] - G[max(i - 1, 0)][j]).cross(G[i][min(j + 1, VC)] - G[i][max(j - 1, 0)])).normalized() for j in range(VC + 1)] for i in range(NS2 + 1)]
        Nn = [norms(0), norms(1), norms(2)]; sgn = [-1 if Nn[0][3][5].z > 0 else 1, 1 if Nn[1][6][5].dot(V3((grid_[6][5][1].x, grid_[6][5][1].y, 0))) > 0 else -1, 0]; sgn[0] = -1 if Nn[0][3][5].z > 0 else 1
        # bottom offset must go to the same material side in every pose: side = sign of (dS x dV); identical by construction
        side = -1 if Nn[0][3][5].z > 0 else 1; T_ = []; B_ = []
        for i in range(NS2 + 1):
            tr, br = [], []
            for j in range(VC + 1):
                po, pc, pm, c, s, v = grid_[i][j]; uv = uvr('petal', .5 + .5 * v * .97, s); w = .3 + .7 * s ** 1.4; rim = j in (0, VC) or i in (0, NS2); tr.append(g.add(po, UP, c, w, uv)); closed.append(pc); mid.append(pm)
                th = 0 if rim else .0052 * (1 - abs(v) ** 3) * lerp(1, .5, s); br.append(g.add(po + Nn[0][i][j] * side * th, -UP, c.lerp(V3((c.length / 1.732,) * 3), .10) * V3((.92, .90, .90)), w, uv)); closed.append(pc + Nn[1][i][j] * side * th * .8); mid.append(pm + Nn[2][i][j] * side * th)
            T_.append(tr); B_.append(br)
        up = side < 0
        for R_, fl in ((T_, up), (B_, not up)):
            for A_, B2 in zip(R_, R_[1:]):
                for j in range(VC):
                    a, b, c_, d = A_[j], A_[j + 1], B2[j + 1], B2[j]
                    for t in (((a, b, c_), (a, c_, d)) if j < VC // 2 else ((a, b, d), (b, c_, d))): g.f.append(t[::-1] if fl else t)
    pet = obj('petals', g, M['petal'], ro, smooth_normals=True)
    a, b, c = g.f[2 * 5 * VC + 8]; print('petal top up:', (g.v[b] - g.v[a]).cross(g.v[c] - g.v[a]).z > 0)
    pet.shape_key_add(name='Basis'); kc = pet.shape_key_add(name='closed'); km = pet.shape_key_add(name='mid')
    for i in range(len(g.v)): kc.data[i].co = closed[i]; km.data[i].co = g.v[i] + (mid[i] - (g.v[i] + closed[i]) * .5)
    kc.value = 0; km.value = 0
    # --- stem, hairs, sepals, leaves
    g = Geo(); sp = lambda t: V3((.055 * sin(t * PI) * (1 - .2 * t), .03 * sin(t * TAU), lerp(-.06, CZ - .085, t))); srad = lambda t: lerp(.030, .020, t) + .012 * smooth(.92, 1, t); swf = lambda t: .3 * t ** 1.5
    g.tube([sp(i / 22) for i in range(23)], srad, 12, 'stem', lambda t, a: WHITE.lerp(V3((1, .70, .72)), .30 * (1 + cos(a * 3)) * .5 + .2 * smooth(.7, 1, t)) * lerp(.45, 1, smooth(0, .3, t)) * (1 - .3 * smooth(.92, 1, t)), swf, False, ovl=.03)
    for i in range(620):
        t = .02 + .95 * (i + .5) / 620; a = i * GA; T = (sp(t + .01) - sp(t - .01)).normalized(); d = polar(a); d = (d - T * d.dot(T)).normalized(); c = sp(t) + d * srad(t) * .97; h = (d + UP * r.uniform(-.1, .6) + rv(r, .25)).normalized(); S = h.cross(T).normalized() * .0014; l = r.uniform(.010, .021); g.tri(g.add(c + S, d, WHITE * .85, swf(t), uvr('strap', .5, .8)), g.add(c - S, d, WHITE * .85, swf(t), uvr('strap', .5, .8)), g.add(c + h * l, d + UP * .3, WHITE, swf(t), uvr('strap', .5, .97)))
    rec = [(.031, CZ - .087), (.10, CZ - .068), (.150, CZ - .040), (.165, CZ - .018)]; g.grid([[g.add((q * cos(TAU * j / 20), q * sin(TAU * j / 20), z), (cos(TAU * j / 20) * .6, sin(TAU * j / 20) * .6, -1), WHITE * (.55 + .1 * i), .3, uvr('green', 1 - abs(2 * j / 20 - 1), i / 3)) for j in range(20)] for i, (q, z) in enumerate(rec)], True)
    for ring, (nb, q0, z0, L, el) in enumerate(((15, .120, CZ - .057, .110, -.95), (13, .098, CZ - .070, .092, -1.15), (10, .070, CZ - .079, .070, -1.3))):
        for k in range(nb):
            a = TAU * (k + .5 * ring) / nb + r.uniform(-.06, .06); e = -.2; D = polar(a); T = D * cos(e) + UP * sin(e); g.leaf(D * q0 + UP * z0, T, UP * cos(e) - D * sin(e), L * r.uniform(.8, 1.12), .0165, 'strap', 4, 1, .35, -el * r.uniform(.8, 1.35), WHITE * r.uniform(.7, .95), (.3, .3), .62, twist=r.uniform(-.4, .4), prof=lambda t: (.75 + .9 * t - 1.6 * t * t), uv=(.1, .7), pw=.8)
    TP = lambda t: float(AT.PROF['heart'](clamp(t, .0001, .9999))) * .955
    for z, a, L, W, e0, e1 in ((.20, .5, .50, .078, .95, -.5), (.46, 2.9, .44, .066, .9, -.35), (.82, 5.75, .27, .036, .85, -.1), (.10, 4.2, .30, .055, .9, -.6)):
        b = sp((z + .06) / (CZ - .025)); fr = curve(b, a, e0, e1, L, 16, .9, .2); prof = lambda t: W * max(.10 * (1 - t), (sin(PI * clamp((t - .08) / .92) ** .72)) ** .9 * (1 - .75 * t ** 5) if .08 < t < 1 else 0); ph = r.uniform(0, 6)
        for sd in (1, -1):
            rows = []; v0, f0 = len(g.v), len(g.f)
            for i, (p, T, S, N) in enumerate(fr):
                t = i / 16; row = []
                for j in range(-4, 5):
                    x = j / 4; w = prof(t); h = (.42 * abs(x) - .30 * x * x) * w + .05 * w * (1 if (i + abs(j)) % 2 else -1) * (j != 0) + .014 * sin(t * 9 + ph + x) * abs(x) - (.0025 * (1 - abs(x) ** 3) if sd < 0 else 0)
                    c = tn = WHITE * lerp(.5, 1, smooth(0, .3, t)) * (1 if sd > 0 else .9) * (.9 if j == 0 else 1); row.append(g.add(p + S * x * w + N * h, (N + UP * .4) * sd, c, .3 * z + .6 * t ** 1.4, uvr('broadA', .5 + .5 * x * TP(t) * .96, clamp((t - .05) / .95) * .985)))
                rows.append(row)
            g.grid(rows); g.refine(v0, f0, .6)
    obj('stem', g, M['stem'], ro)

# ---------------------------------------------------------------- main
if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in (sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []) if '=' in a); only = [x for x in args.get('only', '').split(',') if x]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    key = hashlib.md5(open(AT.__file__, 'rb').read()).hexdigest()[:12]; cache = os.path.join(tempfile.gettempdir(), f'sylvaile_plants_atlas_{key}.npy')      # repainted only when plants_atlas.py changes
    if os.path.exists(cache): a = np.load(cache)
    else: a = AT.build(); np.save(cache, a)
    img = bpy.data.images.new('leaf_atlas', AT.N, AT.N, alpha=True); img.alpha_mode = 'CHANNEL_PACKED'; img.pixels.foreach_set(a[::-1].ravel()); img.update(); img.pack()
    M = dict(leaf=material('leaf_plants', .62, img, True), plant=material('plant_flora', .6, img), grass=material('plant_grass', .65, img), petal=material('plant_petal', .5, img), stem=material('plant_stem', .6, img), cone=material('glow_cone', .55, None, emit=(.03, .009, .0015)))
    PA = V3((1, .92, 1)), V3((.86, .92, 1)); PB = V3((.72, .86, 1)), V3((.66, .82, 1))
    BUD = dict(fern_a=(6000, 1300, 300), fern_b=(6000, 1300, 300), bush_a=(8000, 1400, 350), lupine_a=(6000, 900, 200), lupine_b=(6000, 900, 200), whiteflower_a=(5000, 600, 150), grass_a=(900,), grass_b=(900,), broadleaf_a=(2500, 500), ivy_a=(5000, 900), mushroom_shelf_a=(6000, 900), mushroom_a=(6000, 700),
               coneflower=(24000,), clover_a=(3000, 500), mossclump_a=(3000, 500), bluebell_a=(4000, 600, 150))
    MAKE = dict(fern_a=lambda l: fern('fern_a', 'A', 1, 9, (72, 83), 3, 2, l), fern_b=lambda l: fern('fern_b', 'B', 2, 9, (72, 84), 3, 1, l), bush_a=bush, lupine_a=lambda l: lupine('lupine_a', 3, [(0, 0, 1.18, .58, 98)], PA, 7, l), lupine_b=lambda l: lupine('lupine_b', 4, [(.04, .02, .92, .53, 63), (-.09, -.05, .68, .5, 42)], PB, 5, l),
                whiteflower_a=whiteflower, grass_a=lambda l: grass('grass_a', 6, 32, .42, .012, .13, 2), grass_b=lambda l: grass('grass_b', 7, 20, .62, .012, .11, 4), broadleaf_a=broadleaf, ivy_a=ivy, mushroom_shelf_a=shelf, mushroom_a=mushroom, coneflower=lambda l: coneflower(), clover_a=clover, mossclump_a=mossclump, bluebell_a=bluebell)
    for k, fn in MAKE.items():
        if only and k not in only: continue
        for l in range(len(BUD[k])): fn(l)
    if not only: bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'plants.blend'))
    out = args.get('out') or (os.path.join(tempfile.gettempdir(), 'plants_part.glb') if only else os.path.join(ROOT, 'public/models/plants.glb')); tmp = out[:-4] + '.tmp.glb'
    bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_yup=True, export_apply=False, export_attributes=True, export_draco_mesh_compression_enable=False, export_lights=False, export_cameras=False,
        export_vertex_color='ACTIVE', export_morph=True, export_morph_normal=True, export_animations=False, export_image_format='WEBP', export_image_quality=90, export_tangents=False)
    os.replace(tmp, out)
    for k, v in COUNTS.items(): b, l = (k[:-5], int(k[-1])) if '_lod' in k else (k, 0); print('TRIS', k, v, '/', BUD[b][l], '' if v <= BUD[b][l] else '  <<<< OVER')
    print('GLB', out, os.path.getsize(out) // 1024, 'KB')
