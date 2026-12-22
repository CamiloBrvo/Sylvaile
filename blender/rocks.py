"""Rocks and shrine props -> public/models/rocks.glb + blender/rocks.blend
Run: Blender -b --factory-startup -P blender/rocks.py
Blender space: Z up, front = -Y (glTF +Z)."""
import bpy, bmesh, math, os, random, sys
import numpy as np
from mathutils import Vector, Matrix, Euler, noise
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "public", "models", "rocks.glb")
TILE = 3.0          # world units per texture tile
STELE_SPAN = 5.6    # world units covered by the stele atlas

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --------------------------------------------------------------------------- textures
N = 1024
rng = np.random.default_rng(7)


def fft_noise(beta, lo=1.0, hi=None, stretch=(1.0, 1.0)):
    """tileable noise, amplitude ~ f^-beta, zero mean, unit std. stretch>1 elongates along that axis."""
    fx = np.fft.fftfreq(N) * N * stretch[0]
    fy = np.fft.fftfreq(N) * N * stretch[1]
    f = np.sqrt(fx[None, :] ** 2 + fy[:, None] ** 2)
    amp = np.where(f >= lo, np.maximum(f, 1e-6) ** -beta, 0.0)
    if hi:
        amp *= np.exp(-(f / hi) ** 2)
    spec = np.fft.fft2(rng.standard_normal((N, N))) * amp
    out = np.real(np.fft.ifft2(spec))
    return (out - out.mean()) / (out.std() + 1e-9)


def smooth01(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def warp(img, dx, dy):
    yy, xx = np.mgrid[0:N, 0:N]
    return img[(yy + dy.astype(int)) % N, (xx + dx.astype(int)) % N]


def stamp(canvas_list, cx, cy, rx, ry, ang, soft, fn):
    """wrapped elliptical stamp; fn(index_arrays, mask)"""
    r = int(max(rx, ry)) + 2
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1]
    c, s = math.cos(ang), math.sin(ang)
    u = (xs * c + ys * s) / rx
    v = (-xs * s + ys * c) / ry
    d = np.sqrt(u * u + v * v)
    m = 1 - smooth01(1 - soft, 1.0, d)
    ix = ((xs + int(cx)) % N, (ys + int(cy)) % N)
    fn(ix, m)


def rock_maps(seed):
    global rng
    rng = np.random.default_rng(seed)
    wx = fft_noise(1.8, 2) * 22
    wy = fft_noise(1.8, 2) * 22
    blue = np.array([0.45, 0.49, 0.53])
    grey = np.array([0.52, 0.53, 0.52])
    beige = np.array([0.61, 0.56, 0.48])
    t = smooth01(-0.1, 1.5, fft_noise(2.2, 1))
    s = smooth01(-1.0, 1.0, fft_noise(1.7, 2))
    col = blue + (grey - blue) * s[..., None]
    col = col + (beige - col) * (t * 0.85)[..., None]

    # painterly brush dabs, mostly horizontal
    pal = [blue * 0.86, blue * 1.14, beige * 1.08, beige * 0.86, grey * 1.18, grey * 0.8,
           np.array([0.45, 0.43, 0.50])]
    paint = col.copy()
    height_dab = np.zeros((N, N))
    for i in range(1500):
        cx, cy = rng.integers(0, N, 2)
        rx = rng.uniform(26, 90)
        ry = rx * rng.uniform(0.25, 0.55)
        c = pal[rng.integers(len(pal))]
        a = rng.uniform(0.07, 0.22)

        def f(ix, m, c=c, a=a):
            X, Y = ix
            paint[Y, X] += (c - paint[Y, X]) * (m * a)[..., None]
        stamp(None, cx, cy, rx, ry, rng.normal(0, 0.35), 0.35, f)
    paint = np.stack([warp(paint[..., k], wx * 0.35, wy * 0.35) for k in range(3)], -1)

    strata = warp(fft_noise(1.6, 2, 60, stretch=(5.0, 1.0)), wx * 0.5, wy * 1.4)
    grain = fft_noise(0.7, 40)
    mottle = fft_noise(1.4, 8)

    # cracks: warped periodic voronoi borders, broken by a mask
    pts = rng.uniform(0, N, (34, 2))
    yy, xx = np.mgrid[0:N, 0:N]
    cx = (xx + wx * 1.6 + fft_noise(1.3, 12) * 7) % N
    cy = (yy + wy * 1.6 + fft_noise(1.3, 12) * 7) % N
    d1 = np.full((N, N), 1e9)
    d2 = np.full((N, N), 1e9)
    for px, py in pts:
        dx = np.abs(cx - px)
        dx = np.minimum(dx, N - dx)
        dy = np.abs(cy - py)
        dy = np.minimum(dy, N - dy)
        d = np.sqrt(dx * dx + (dy * 1.5) ** 2)
        m = d < d1
        d2 = np.where(m, d1, np.minimum(d2, d))
        d1 = np.where(m, d, d1)
    edge = d2 - d1
    crack_mask = smooth01(0.15, 1.1, fft_noise(1.8, 3))
    crack = (1 - smooth01(0.6, 4.0, edge)) * crack_mask
    halo = (1 - smooth01(3, 16, edge)) * crack_mask

    col = paint
    col *= (1 + 0.026 * strata + 0.012 * mottle + 0.008 * grain)[..., None]
    col *= (1 - 0.42 * crack)[..., None]
    col += (halo - crack).clip(0, 1)[..., None] * 0.035

    # lichen
    lich = np.zeros((N, N))
    lcols = [np.array([0.66, 0.70, 0.58]), np.array([0.72, 0.70, 0.60]), np.array([0.70, 0.56, 0.30])]
    for k in range(13):
        ccx, ccy = rng.integers(0, N, 2)
        lc = lcols[rng.choice(3, p=[0.55, 0.33, 0.12])]
        for i in range(int(rng.integers(8, 40))):
            px = ccx + rng.normal(0, 22)
            py = ccy + rng.normal(0, 18)
            r = rng.uniform(2.5, 10)

            def f(ix, m, lc=lc):
                X, Y = ix
                rough = np.clip(m * (1 + 0.5 * grain[Y, X]), 0, 1)
                col[Y, X] += (lc - col[Y, X]) * (rough * 0.72)[..., None]
                lich[Y, X] = np.maximum(lich[Y, X], rough)
            stamp(None, px, py, r, r * rng.uniform(0.7, 1), rng.uniform(0, 3), 0.3, f)

    height = (fft_noise(2.0, 3) * 2.2 + strata * 0.7 + mottle * 0.35 + grain * 0.1
              - crack * 6.0 + lich * 0.6 + warp(fft_noise(1.5, 6, 90), wx, wy) * 1.1)
    return np.clip(col, 0, 1), height


def normal_from_height(h, strength):
    du = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dv = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * strength
    n = np.stack([-du, -dv, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def make_image(name, rgb, noncolor=False):
    img = bpy.data.images.new(name, N, N, alpha=False)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    px = np.ones((N, N, 4), np.float32)
    px[..., :3] = rgb
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


def make_material(name, base, nrm, rough=0.88):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = base
    nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def stele_maps(base, height):
    """stele atlas: rock texture re-scaled to the stele density + engravings on the front (u=0.5 centre)."""
    idx = (np.arange(N) * (STELE_SPAN / TILE)).astype(int) % N
    col = base[idx][:, idx].copy()
    h = height[idx][:, idx] * 0.8
    ppu = N / STELE_SPAN
    yy, xx = np.mgrid[0:N, 0:N]
    X = (xx + 0.5) / ppu - STELE_SPAN / 2  # world x on front face
    Z = (yy + 0.5) / ppu                   # world z
    dist = np.full((N, N), 1e9)

    def polyline(pts, w):
        nonlocal dist
        for (ax, az), (bx, bz) in zip(pts[:-1], pts[1:]):
            x0, x1 = min(ax, bx) - 0.2, max(ax, bx) + 0.2
            z0, z1 = min(az, bz) - 0.2, max(az, bz) + 0.2
            i0 = max(int((x0 + STELE_SPAN / 2) * ppu), 0)
            i1 = min(int((x1 + STELE_SPAN / 2) * ppu) + 1, N)
            j0 = max(int(z0 * ppu), 0)
            j1 = min(int(z1 * ppu) + 1, N)
            sx, sz = X[j0:j1, i0:i1], Z[j0:j1, i0:i1]
            vx, vz = bx - ax, bz - az
            t = np.clip(((sx - ax) * vx + (sz - az) * vz) / (vx * vx + vz * vz + 1e-12), 0, 1)
            d = np.hypot(sx - ax - t * vx, sz - az - t * vz) / w
            dist[j0:j1, i0:i1] = np.minimum(dist[j0:j1, i0:i1], d)

    def spiral(cx, cz, r, turns, flip=1, phase=0.0, w=0.055):
        pts = []
        for i in range(120):
            t = i / 119
            a = phase + flip * t * turns * 2 * math.pi
            rr = r * (0.08 + 0.92 * t)
            pts.append((cx + math.cos(a) * rr, cz + math.sin(a) * rr))
        polyline(pts, w)

    # big central spiral, twin spirals under it, framing lines, waves, dots
    spiral(0.0, 3.55, 0.56, 2.6, 1, -math.pi / 2 - 2.6 * 2 * math.pi, 0.06)
    spiral(-0.31, 2.62, 0.27, 1.8, 1, 0.0, 0.048)
    spiral(0.31, 2.62, 0.27, 1.8, -1, math.pi, 0.048)
    polyline([(0.0, 2.99), (0.0, 2.05)], 0.045)
    for z in (2.12, 1.93):
        polyline([(-0.66, z), (-0.22, z + 0.02), (0.22, z - 0.01), (0.66, z)], 0.038)
    for k, z in enumerate((1.62, 1.38)):
        polyline([(x, z + 0.075 * math.sin(x * 9 + k)) for x in np.linspace(-0.6, 0.6, 50)], 0.036)
    for x, s in ((-0.4, 1), (0.0, -1), (0.4, 1)):
        polyline([(x, 1.14), (x, 0.82)], 0.035)
        polyline([(x, 1.0), (x + 0.12 * s, 1.11)], 0.032)
    for a in np.linspace(0.3, math.pi - 0.3, 7):
        px, pz = math.cos(a) * 0.74, 3.55 + math.sin(a) * 0.74
        polyline([(px, pz), (px + 0.001, pz)], 0.058)
    groove = 1 - smooth01(0.45, 1.25, dist)
    lip = smooth01(0.9, 1.4, dist) * (1 - smooth01(1.5, 2.3, dist))
    wear = 1 - 0.2 * smooth01(0.3, 1.6, fft_noise(1.6, 4))
    groove *= wear
    col *= (1 - 0.46 * groove)[..., None]
    col += (lip * 0.07)[..., None]
    h = h - groove * 11.0
    return np.clip(col, 0, 1), h


print("textures...")
base_px, height_px = rock_maps(11)
img_base = make_image("rock_stone_basecolor", base_px)
img_nrm = make_image("rock_stone_normal", normal_from_height(height_px, 0.55), True)
MAT = make_material("rock_stone", img_base, img_nrm)
sb, sh = stele_maps(base_px, height_px)
img_sb = make_image("rock_stele_basecolor", sb)
img_sn = make_image("rock_stele_normal", normal_from_height(sh, 0.55), True)
MAT_STELE = make_material("rock_stele", img_sb, img_sn)

MAT_GLOW = bpy.data.materials.new("glow_lantern")
MAT_GLOW.use_nodes = True
_b = MAT_GLOW.node_tree.nodes["Principled BSDF"]
_b.inputs["Base Color"].default_value = (1.0, 0.55, 0.18, 1)
_b.inputs["Emission Color"].default_value = (1.0, 0.56, 0.2, 1)
_b.inputs["Emission Strength"].default_value = 3.0


# --------------------------------------------------------------------------- geometry
def new_obj(name, me):
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def bm_to_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return new_obj(name, me)


def cut(bm, normal, offset):
    """remove everything beyond plane normal.p = offset and cap the hole"""
    n = Vector(normal).normalized()
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=n * offset, plane_no=n, clear_outer=True, dist=1e-5)
    bnd = [e for e in bm.edges if e.is_boundary]
    if bnd:
        bmesh.ops.holes_fill(bm, edges=bnd, sides=0)


def block(size, rnd, ncuts=8, depth=(0.78, 0.95), flat_top=True, jitter=0.1, center=(0, 0, 0), rot=(0, 0, 0)):
    """convex faceted chunk: jittered box with corners/edges sliced off by big planes"""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0] * (1 + rnd.uniform(-jitter, jitter)),
                       v.co.y * size[1] * (1 + rnd.uniform(-jitter, jitter)),
                       v.co.z * size[2] * (1 + rnd.uniform(-jitter, jitter) * (0.3 if flat_top else 1))))
    for i in range(ncuts):
        # directions toward corners and edges
        while True:
            s = [rnd.choice((-1, 0, 1)) for _ in range(3)]
            if sum(map(abs, s)) >= 2:
                break
        if flat_top and i == 0:
            s = [1, rnd.choice((-1, 0)), 1]
        n = Vector((s[0] / size[0], s[1] / size[1], s[2] / size[2])).normalized()
        n += Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * 0.12
        n.normalize()
        support = max(v.co.dot(n) for v in bm.verts)
        low = min(v.co.dot(n) for v in bm.verts)
        d = rnd.uniform(*depth)
        if s[2] < 0:
            d = 0.9 + 0.1 * d  # keep a broad footing
        cut(bm, n, low + (support - low) * d)
    M = Matrix.Translation(center) @ Euler(rot).to_matrix().to_4x4()
    bm.transform(M)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def merge(bms):
    out = bmesh.new()
    for b in bms:
        me = bpy.data.meshes.new("tmp")
        b.to_mesh(me)
        b.free()
        out.from_mesh(me)
        bpy.data.meshes.remove(me)
    return out


def evaluated(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    bpy.data.meshes.remove(old)


def tri_count(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def sculpt(name, bm, tris, voxel, amp=(0.065, 0.018, 0.009), freq=0.7, smooth=1, seed=0, chip=0.05, ledges=0.0):
    """remesh the union, add multi-scale noise, decimate to budget"""
    ob = bm_to_obj(name, bm)
    m = ob.modifiers.new("r", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    evaluated(ob)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    off = Vector((seed * 3.17, seed * 1.71, seed * 5.3))
    disp = []
    for v in bm.verts:
        p = v.co + off
        d = amp[0] * noise.noise(p * freq)
        d += amp[1] * noise.noise(p * freq * 2.7)
        d += amp[2] * noise.noise(p * freq * 7.0)
        # sparse chips: scoops where a second noise peaks
        c = noise.noise(p * freq * 2.1 + Vector((9.1, 2.2, 4.4)))
        d -= chip * max(0.0, c - 0.28) * 2.5
        dv = v.normal * d
        if ledges:
            z = v.co.z * 1.5 + 0.55 * noise.noise(p * 0.3) + 0.12 * v.co.x
            k = math.floor(z)
            f = float(smooth01(0.72, 1.0, z - k))
            a = noise.noise(Vector((k * 7.31 + 0.5, seed, 0.3)))
            b = noise.noise(Vector(((k + 1) * 7.31 + 0.5, seed, 0.3)))
            side = Vector((v.normal.x, v.normal.y, 0.0))
            dv += side * ledges * (a + (b - a) * f) * 1.8
        disp.append(dv)
    for v, d in zip(bm.verts, disp):
        v.co += d
    bm.to_mesh(ob.data)
    bm.free()
    m = ob.modifiers.new("d", "DECIMATE")
    m.ratio = min(1.0, tris / tri_count(ob.data))
    m.use_collapse_triangulate = True
    evaluated(ob)
    return ob


def clean(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.004)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.004)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def shade(ob, sharp_deg=50):
    """face-area weighted normals, keep very hard edges crisp"""
    clean(ob)
    me = ob.data
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    m = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
    m.mode = "FACE_AREA"
    m.weight = 80
    m.keep_sharp = True
    evaluated(ob)


def box_uv(ob):
    me = ob.data
    uv = me.uv_layers.new(name="UVMap") if not me.uv_layers else me.uv_layers[0]
    for p in me.polygons:
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        s = 1 if n[ax] >= 0 else -1
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co
            if ax == 0:
                u, v = s * c.y, c.z
            elif ax == 1:
                u, v = -s * c.x, c.z
            else:
                u, v = s * c.x, c.y
            uv.data[li].uv = (u / TILE + ax * 0.37, v / TILE + ax * 0.19)


def hemi_dirs(k):
    out = []
    for i in range(k):
        z = 1 - (i + 0.5) / k * 2
        r = math.sqrt(1 - z * z)
        a = i * 2.39996
        out.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    return out


DIRS = hemi_dirs(96)


def vertex_colors(objs, height, ao_dist=1.8, strata=0.07, seed=0, ground=True):
    """COLOR_0 = AO * base darkening * convex-edge highlight * strata tint (all <= 1)"""
    verts, polys = [], []
    for ob in objs:
        o = len(verts)
        verts += [ob.matrix_world @ v.co for v in ob.data.vertices]
        polys += [[o + i for i in p.vertices] for p in ob.data.polygons]
    if ground:
        o = len(verts)
        verts += [Vector((-40, -40, 0)), Vector((40, -40, 0)), Vector((40, 40, 0)), Vector((-40, 40, 0))]
        polys.append([o, o + 1, o + 2, o + 3])
    tree = BVHTree.FromPolygons(verts, polys)
    for ob in objs:
        me = ob.data
        nv = len(me.vertices)
        nrm = [Vector() for _ in range(nv)]
        for p in me.polygons:
            for i in p.vertices:
                nrm[i] += p.normal * p.area
        nb = [set() for _ in range(nv)]
        for e in me.edges:
            a, b = e.vertices
            nb[a].add(b)
            nb[b].add(a)
        ao = np.ones(nv)
        conv = np.zeros(nv)
        for i, v in enumerate(me.vertices):
            n = nrm[i].normalized()
            p = v.co + n * 0.025
            occ, tot = 0.0, 0.0
            for d in DIRS:
                w = d.dot(n)
                if w <= 0.05:
                    continue
                tot += w
                hit = tree.ray_cast(p, d, ao_dist)
                if hit[0] is not None:
                    occ += w * (1 - 0.6 * hit[3] / ao_dist)
            ao[i] = 1 - occ / max(tot, 1e-6)
            if nb[i]:
                conv[i] = sum(n.dot((v.co - me.vertices[j].co).normalized()) for j in nb[i]) / len(nb[i])
        ca = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        for i, v in enumerate(me.vertices):
            z = v.co.z
            a = 0.3 + 0.7 * min(1.0, max(0.0, ao[i])) ** 1.25
            base = 0.58 + 0.42 * float(smooth01(0.0, max(0.35, min(1.3, height * 0.4)), z))
            edge = float(np.clip(conv[i] * 3.6, -0.5, 1.0))
            val = a * base * (0.8 + 0.22 * edge if edge > 0 else 0.8 + 0.3 * edge)
            # strata bands: warm / cool alternation, world-space
            zz = z * 1.9 + noise.noise(v.co * 0.35 + Vector((seed, 0, 0))) * 1.3
            band = noise.noise(Vector((zz, seed * 2.3, 0.5)))
            big = noise.noise(v.co * 0.55 + Vector((0, seed * 1.9, 3.0)))
            val *= 1 + strata * band * 2.0 - 0.02
            warm = max(-1.0, min(1.0, band * 1.5 + big))
            rgb = [val * (1 + 0.05 * warm), val, val * (1 - 0.06 * warm)]
            top = max(0.0, nrm[i].normalized().z)
            rgb = [c * (1 + 0.07 * top * (1 if k < 2 else 0.6)) for k, c in enumerate(rgb)]
            ca.data[i].color = [min(1.0, max(0.05, c)) for c in rgb] + [1.0]
        me.color_attributes.active_color_index = 0
        me.color_attributes.render_color_index = 0


def settle(ob, sink=0.12):
    """drop so the base sits slightly under z=0, centred on xy"""
    me = ob.data
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zmin = min(v.co.z for v in me.vertices)
    me.transform(Matrix.Translation((-(max(xs) + min(xs)) / 2, -(max(ys) + min(ys)) / 2, -zmin - sink)))


def finish(ob, mat=None, sharp=50):
    shade(ob, sharp)
    box_uv(ob)
    ob.data.materials.clear()
    ob.data.materials.append(mat or MAT)


def height_of(ob):
    return max(v.co.z for v in ob.data.vertices)


def rock(name, chunks, tris, voxel=0.045, sink=0.15, strata=0.07, seed=1, **kw):
    ob = sculpt(name, merge(chunks), tris, voxel, seed=seed, **{"ledges": 0.035, **kw})
    settle(ob, sink)
    finish(ob)
    vertex_colors([ob], height_of(ob), strata=strata, seed=seed)
    return ob


R = random.Random
ASSETS = []


def boulders():
    r = R(101)
    ASSETS.append(rock("rock_boulder_a", [
        block((3.1, 2.6, 2.7), r, 9, (0.76, 0.93), center=(0, 0, 1.3), rot=(0.03, -0.05, 0.25)),
        block((1.8, 1.7, 1.5), r, 7, (0.72, 0.9), center=(1.45, -0.55, 0.6), rot=(0.12, 0.2, -0.4)),
        block((1.0, 1.0, 0.7), r, 5, (0.7, 0.9), center=(-1.6, -0.8, 0.25), rot=(0, -0.2, 0.7)),
    ], 2450, seed=1))
    r = R(202)
    ASSETS.append(rock("rock_boulder_b", [
        block((2.2, 1.8, 4.4), r, 9, (0.77, 0.92), center=(0, 0, 2.0), rot=(0.05, 0.17, -0.2)),
        block((1.7, 2.0, 2.4), r, 7, (0.74, 0.92), center=(-1.05, 0.15, 0.95), rot=(-0.05, -0.1, 0.35)),
        block((1.2, 1.2, 1.2), r, 6, (0.72, 0.9), center=(0.95, -0.7, 0.4), rot=(0.2, 0.1, 0.6)),
    ], 2450, seed=2))
    r = R(303)
    # split hump: two halves separated by a cleft
    ASSETS.append(rock("rock_boulder_c", [
        block((2.6, 3.0, 2.3), r, 10, (0.74, 0.92), center=(-1.35, 0, 0.9), rot=(0.02, -0.16, 0.12)),
        block((2.3, 2.6, 1.8), r, 9, (0.74, 0.92), center=(1.35, 0.15, 0.62), rot=(-0.03, 0.14, -0.22)),
        block((2.0, 1.6, 0.9), r, 6, (0.75, 0.92), center=(0.1, 0.4, 0.2), rot=(0, 0, 0.3)),
    ], 2450, seed=3, sink=0.3))
    r = R(404)
    # perched: cap stone sitting on a narrower foot
    ASSETS.append(rock("rock_boulder_d", [
        block((2.7, 2.4, 1.9), r, 9, (0.76, 0.92), flat_top=False, center=(0.0, 0, 0.75), rot=(0.05, 0.08, 0.5)),
        block((3.3, 2.6, 1.55), r, 8, (0.76, 0.93), center=(-0.15, -0.05, 2.05), rot=(-0.07, 0.1, -0.1)),
        block((1.1, 1.3, 1.3), r, 6, (0.72, 0.9), center=(1.4, 0.3, 0.35), rot=(0.1, -0.3, 0.2)),
    ], 2450, seed=4, voxel=0.05))


def slabs():
    r = R(505)
    ASSETS.append(rock("rock_slab_a", [
        block((5.0, 3.6, 0.95), r, 9, (0.8, 0.95), center=(0, 0, 0.42), rot=(0.035, -0.075, 0.1)),
        block((2.2, 2.0, 0.7), r, 6, (0.76, 0.92), center=(1.6, 1.0, 0.2), rot=(-0.05, 0.08, -0.5)),
        block((1.4, 1.2, 0.5), r, 5, (0.75, 0.92), center=(-2.3, -1.3, 0.12), rot=(0.1, -0.1, 0.4)),
    ], 1950, sink=0.2, seed=5, amp=(0.05, 0.025, 0.01), strata=0.1))
    r = R(606)
    ASSETS.append(rock("rock_slab_b", [
        block((4.2, 3.2, 0.8), r, 8, (0.8, 0.95), center=(0, 0, 0.35), rot=(0, 0.02, -0.15)),
        block((3.0, 2.4, 0.72), r, 8, (0.78, 0.94), center=(-0.5, 0.25, 0.99), rot=(0.02, -0.05, 0.2)),
        block((2.1, 1.9, 0.5), r, 5, (0.82, 0.95), center=(-0.75, 0.35, 1.45), rot=(-0.02, 0.02, -0.1)),
    ], 1950, sink=0.18, seed=6, amp=(0.045, 0.022, 0.01), strata=0.1, voxel=0.045, smooth=1))


def smalls():
    specs = [("rock_small_a", 707, [((1.1, 0.9, 0.7), (0, 0, 0.28), (0.05, 0.1, 0.3))]),
             ("rock_small_b", 808, [((0.7, 0.65, 0.95), (0, 0, 0.35), (0.1, 0.25, -0.4))]),
             ("rock_small_c", 909, [((0.85, 0.7, 0.45), (-0.2, 0, 0.17), (0, -0.1, 0.2)),
                                    ((0.5, 0.45, 0.35), (0.42, -0.15, 0.12), (0.1, 0.15, 0.8))])]
    for name, seed, parts in specs:
        r = R(seed)
        ASSETS.append(rock(name, [block(s, r, 8, (0.74, 0.92), center=c, rot=ro) for s, c, ro in parts],
                           396, voxel=0.028, sink=0.06, seed=seed % 17, amp=(0.03, 0.012, 0.004),
                           freq=1.8, chip=0.025, ledges=0.0))


def ellipsoid(sx, sy, sz, rnd, ncuts=3, power=2.6):
    """river stone: super-ellipsoid with a couple of soft flats"""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    off = Vector((rnd.random() * 9, rnd.random() * 9, rnd.random() * 9))
    for v in bm.verts:
        d = v.co.normalized()
        k = (abs(d.x) ** power + abs(d.y) ** power + abs(d.z) ** power) ** (-1 / power)
        k *= 1 + 0.13 * noise.noise(d * 1.3 + off)
        v.co = Vector((d.x * k * sx / 2, d.y * k * sy / 2, d.z * k * sz / 2))
    for i in range(ncuts):
        n = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.6, 1))).normalized()
        sup = max(v.co.dot(n) for v in bm.verts)
        cut(bm, n, sup * rnd.uniform(0.8, 0.9))
    return bm


def join(objs, name):
    bm = bmesh.new()
    for o in objs:
        me = o.data.copy()
        me.transform(o.matrix_world)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    out = bm_to_obj(name + "_j", bm)
    for m in objs[0].data.materials:
        out.data.materials.append(m)
    for o in objs:
        me = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
    out.name = name
    out.data.name = name
    out.data.color_attributes.active_color_index = 0
    out.data.color_attributes.render_color_index = 0
    return out


def cairn():
    r = R(1212)
    #        width depth height  x      y     tiltx  tilty
    stones = [(1.65, 1.45, 0.90, 0.00, 0.00, 0.03, -0.04),
              (1.34, 1.20, 0.72, 0.09, -0.03, -0.07, 0.09),
              (1.10, 1.02, 0.66, -0.08, 0.04, 0.06, -0.12),
              (0.90, 0.80, 0.52, 0.07, 0.00, -0.04, 0.13),
              (0.66, 0.62, 0.46, -0.04, -0.02, 0.09, -0.08),
              (0.40, 0.38, 0.50, 0.03, 0.01, 0.00, 0.07)]
    parts = []
    z = -0.14
    for i, (w, d, h, x, y, tx, ty) in enumerate(stones):
        bm = ellipsoid(w, d, h, r, 3, 2.7 if i < 5 else 2.2)
        M = Euler((tx, ty, r.uniform(0, 6.3))).to_matrix().to_4x4()
        bm.transform(M)
        ob = sculpt(f"c{i}", bm, [640, 540, 500, 420, 340, 260][i], 0.035, seed=20 + i,
                    amp=(0.025, 0.01, 0.004), freq=1.6, chip=0.02, smooth=1)
        lo = min(v.co.z for v in ob.data.vertices)
        hi = max(v.co.z for v in ob.data.vertices)
        ob.data.transform(Matrix.Translation((x, y, z - lo)))
        z += (hi - lo) - 0.055
        parts.append(ob)
    for j, (x, y, s) in enumerate([(0.95, -0.35, 0.55), (-0.85, -0.5, 0.42), (-0.7, 0.55, 0.5)]):
        bm = ellipsoid(s, s * 0.85, s * 0.6, r, 2)
        ob = sculpt(f"p{j}", bm, 90, 0.035, seed=40 + j, amp=(0.015, 0.006, 0), chip=0, smooth=1)
        ob.data.transform(Matrix.Translation((x, y, s * 0.14)))
        parts.append(ob)
    for o in parts:
        finish(o)
    for i, o in enumerate(parts):
        vertex_colors([o], 3.5, ao_dist=0.6, strata=0.03, seed=i + 3)
    # contact AO between stones, computed analytically (keeps hidden verts from bleeding black)
    zs = [(min(v.co.z for v in o.data.vertices), max(v.co.z for v in o.data.vertices)) for o in parts[:6]]
    for i, o in enumerate(parts[:6]):
        tint = [(0.95, 0.97, 1.0), (1.0, 0.98, 0.93), (0.88, 0.93, 0.96), (1.0, 1.0, 0.98),
                (0.97, 0.93, 0.87), (0.94, 0.98, 1.0)][i]
        ca = o.data.color_attributes["Color"]
        lo, hi = zs[i]
        for k, v in enumerate(o.data.vertices):
            t = (v.co.z - lo) / (hi - lo)
            f = 0.62 + 0.38 * float(smooth01(0.0, 0.45, t))
            if i < 5:
                f *= 1 - 0.2 * float(smooth01(0.8, 1.0, t))
            c = ca.data[k].color
            ca.data[k].color = [c[0] * f * tint[0], c[1] * f * tint[1], c[2] * f * tint[2], 1]
    ASSETS.append(join(parts, "cairn_a"))


def extrude_outline(pts, depth):
    """pts in XZ, extruded along Y (+-depth/2)"""
    bm = bmesh.new()
    front = [bm.verts.new((x, -depth / 2, z)) for x, z in pts]
    back = [bm.verts.new((x, depth / 2, z)) for x, z in pts]
    n = len(pts)
    bm.faces.new(front)
    bm.faces.new(back[::-1])
    for i in range(n):
        bm.faces.new((front[i], back[i], back[(i + 1) % n], front[(i + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def stele():
    right = [(1.05, -0.3), (1.07, 0.5), (1.01, 1.8), (0.97, 3.0), (0.93, 3.9), (0.82, 4.45),
             (0.6, 4.85), (0.3, 5.08), (-0.05, 5.17)]
    left = [(-0.4, 5.05), (-0.68, 4.78), (-0.86, 4.35), (-0.94, 3.6), (-0.96, 2.4), (-1.03, 1.2), (-1.1, -0.3)]
    bm = extrude_outline(right + left, 0.82)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.13, segments=1, affect="EDGES", clamp_overlap=True)
    ob = sculpt("stele_body", bm, 1750, 0.045, seed=8, amp=(0.022, 0.014, 0.005), freq=1.0,
                chip=0.045, smooth=2)
    shade(ob, 55)
    me = ob.data
    me.materials.append(MAT_STELE)
    uv = me.uv_layers.new(name="UVMap") if not me.uv_layers else me.uv_layers[0]
    # half-width as a function of height, for the wrap-around unwrap
    zb = np.linspace(-0.3, 5.2, 24)
    hw = np.full(24, 0.0)
    for v in me.vertices:
        i = int(np.clip((v.co.z + 0.3) / 5.5 * 23 + 0.5, 0, 23))
        hw[i] = max(hw[i], abs(v.co.x))
    hw = np.maximum(hw, 0.3)
    b = 0.41
    for p in me.polygons:
        n = p.normal
        side = abs(n.x) > abs(n.y) * 1.2 and abs(n.x) > abs(n.z) * 0.8
        for li in p.loop_indices:
            c = me.vertices[me.loops[li].vertex_index].co
            a = float(np.interp(c.z, zb, hw))
            if side:
                s = math.copysign(a + max(0.0, c.y + b), n.x)
                v = c.z
            elif n.y < 0.15:
                s = c.x
                v = c.z + (max(0.0, c.y + b) if n.z > 0.5 else 0)
            else:
                s = STELE_SPAN / 2 - c.x  # back face, centred on the atlas edge
                v = c.z
            uv.data[li].uv = (0.5 + s / STELE_SPAN, v / STELE_SPAN)
    me.transform(Euler((-0.035, 0.065, 0)).to_matrix().to_4x4())
    vertex_colors([ob], 5.0, ao_dist=1.0, strata=0.04, seed=9)
    # a ring of half-buried stones wedging the foot
    r = R(77)
    stones = []
    for j, (x, y, s) in enumerate([(1.05, -0.35, 0.75), (-1.1, -0.2, 0.6), (-0.55, -0.55, 0.38)]):
        sbm = ellipsoid(s, s * 0.8, s * 0.7, r, 3)
        so = sculpt(f"s{j}", sbm, 80, 0.035, seed=50 + j, amp=(0.02, 0.008, 0), chip=0, smooth=1)
        so.data.transform(Matrix.Translation((x, y, s * 0.12)))
        finish(so)
        vertex_colors([so], 1.0, ao_dist=0.5, strata=0.02, seed=j)
        stones.append(so)
    # two materials -> parent + children
    root = bpy.data.objects.new("stele_a", None)
    scene.collection.objects.link(root)
    ob.name = ob.data.name = "stele_a_carved"
    foot = join(stones, "stele_a_foot")
    ob.parent = root
    foot.parent = root
    ASSETS.append(root)


def ngon_prism(sides, profile, rot=0.0, lift=0.0):
    """stack of rings (z, radius); corners of rings can be lifted (roof upturn)"""
    bm = bmesh.new()
    rings = []
    for z, rad, up in profile:
        ring = []
        for i in range(sides * 2):
            a = rot + i * math.pi / sides
            corner = i % 2 == 0
            k = 1.0 if corner else math.cos(math.pi / sides)
            ring.append(bm.verts.new((math.cos(a) * rad * k, math.sin(a) * rad * k,
                                      z + (up if corner else up * 0.12))))
        rings.append(ring)
    for A, B in zip(rings[:-1], rings[1:]):
        for i in range(len(A)):
            j = (i + 1) % len(A)
            bm.faces.new((A[i], A[j], B[j], B[i]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def lantern():
    rot = -math.pi / 2  # a corner faces the front
    parts = []

    def part(name, bm, tris, voxel=0.028, chip=0.04, amp=(0.014, 0.008, 0.003), seed=0, smooth=1):
        ob = sculpt(name, bm, tris, voxel, seed=seed, amp=amp, freq=1.7, chip=chip, smooth=smooth)
        finish(ob, sharp=42)
        parts.append(ob)
        return ob

    part("base", ngon_prism(6, [(-0.15, 1.02, 0), (0.28, 0.98, 0), (0.34, 0.9, 0), (0.34, 0.72, 0),
                                (0.46, 0.7, 0), (0.66, 0.46, 0)], rot), 440, seed=61)
    part("shaft", ngon_prism(8, [(0.55, 0.42, 0), (0.75, 0.33, 0), (1.45, 0.29, 0), (1.53, 0.37, 0),
                                 (1.67, 0.37, 0), (1.75, 0.29, 0), (2.3, 0.33, 0), (2.42, 0.42, 0)], rot),
         420, voxel=0.022, chip=0.025, seed=62)
    part("platform", ngon_prism(6, [(2.34, 0.45, 0), (2.56, 0.84, 0), (2.76, 0.86, 0), (2.8, 0.7, 0)], rot),
         350, seed=63)
    # firebox: sill, six posts, lintel -> open windows
    part("sill", ngon_prism(6, [(2.76, 0.6, 0), (2.93, 0.58, 0)], rot), 110, chip=0.01, seed=64)
    for i in range(6):
        a = rot + i * math.pi / 3
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=(0.17, 0.17, 0.62), verts=bm.verts)
        bm.transform(Matrix.Translation((math.cos(a) * 0.49, math.sin(a) * 0.49, 3.19)) @
                     Matrix.Rotation(a, 4, "Z"))
        part(f"post{i}", bm, 56, voxel=0.022, chip=0.0, amp=(0.006, 0.003, 0), seed=65 + i)
    part("lintel", ngon_prism(6, [(3.45, 0.62, 0), (3.62, 0.66, 0)], rot), 110, chip=0.01, seed=72)
    # roof with upturned corners and a thick eave
    part("roof", ngon_prism(6, [(3.60, 0.62, 0), (3.66, 1.18, 0.13), (3.82, 1.17, 0.16), (3.98, 0.82, 0.07),
                                (4.16, 0.5, 0.02), (4.26, 0.27, 0)], rot), 640, voxel=0.028, chip=0.05, seed=73)
    part("neck", ngon_prism(8, [(4.16, 0.25, 0), (4.27, 0.16, 0), (4.33, 0.22, 0)], rot), 90, voxel=0.02,
         chip=0, amp=(0.006, 0, 0), seed=74)
    part("jewel", ngon_prism(8, [(4.31, 0.16, 0), (4.42, 0.24, 0), (4.54, 0.19, 0), (4.63, 0.09, 0),
                                 (4.73, 0.015, 0)], rot), 150, voxel=0.018, chip=0, amp=(0.006, 0, 0), seed=75,
         smooth=2)
    vertex_colors(parts, 3.0, ao_dist=0.7, strata=0.025, seed=13)
    stone = join(parts, "lantern_a_stone")

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    bmesh.ops.scale(bm, vec=(0.27, 0.27, 0.29), verts=bm.verts)
    bm.transform(Matrix.Translation((0, 0, 3.17)))
    glow = bm_to_obj("glow_lantern_core", bm)
    for p in glow.data.polygons:
        p.use_smooth = True
    glow.data.materials.append(MAT_GLOW)
    ca = glow.data.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    for d in ca.data:
        d.color = (1, 1, 1, 1)
    root = bpy.data.objects.new("lantern_a", None)
    scene.collection.objects.link(root)
    stone.parent = root
    glow.parent = root
    ASSETS.append(root)


HALF = 7.0


def cliff(name, seed, notch=False):
    """overlapping tall leaning pillars cut by diagonal planes, a few long strata shelves, rubble"""
    r = R(seed)
    blocks = []
    BACK = 1.5
    # end pillars: identical footprint on every cliff so neighbours meet cleanly
    for sx in (-1, 1):
        for z0, z1, fy in ((-0.4, 3.0, -1.35), (2.7, 6.3, -0.85), (6.0, 8.8, -0.35)):
            blocks.append(block((1.9, BACK - fy, z1 - z0), r, 2, (0.9, 0.97), flat_top=False, jitter=0.02,
                                center=(sx * (HALF - 0.75), (BACK + fy) / 2, (z0 + z1) / 2)))
    # continuous core so no holes show
    for x0, x1, top in ((-6.6, -1.5, 7.3), (-1.7, 1.7, 5.2 if notch else 7.6), (1.5, 6.6, 7.0)):
        blocks.append(block((x1 - x0, 1.7, top + 0.4), r, 3, (0.9, 0.97), jitter=0.02,
                            center=((x0 + x1) / 2, 0.65, (top - 0.4) / 2)))
    # pillars
    x = -5.9
    i = 0
    while x < 5.9:
        w = r.uniform(2.0, 3.6)
        cx = min(x + w / 2, 5.9)
        h = r.uniform(6.6, 9.3) if i % 3 != 1 else r.uniform(4.2, 6.0)
        if notch and abs(cx) - w / 2 < 1.4:
            cx = math.copysign(1.55 + w / 2, cx if cx else 1)
            h = max(h, 7.4)
        fy = r.uniform(-1.45, -0.45)
        blocks.append(block((w, BACK - fy, h + 0.4), r, 8, (0.74, 0.93), flat_top=(i % 2 == 0), jitter=0.1,
                            center=(cx, (BACK + fy) / 2, h / 2 - 0.4),
                            rot=(r.uniform(-0.03, 0.02), r.uniform(-0.09, 0.09), r.uniform(-0.25, 0.25))))
        # upper stage, set back, to break the skyline
        if h < 6.5:
            blocks.append(block((w * 1.05, 2.1, 9.0 - h), r, 8, (0.76, 0.93), center=(cx + r.uniform(-.4, .4), 0.55,
                                h + (8.6 - h) / 2 - 0.3), rot=(0, r.uniform(-0.12, 0.12), r.uniform(-0.2, 0.2))))
        x += w * 0.82
        i += 1
    # strata shelves (landing ledges): thick wedges bedded in the wall
    shelves = ((1.6, -5.8, -2.0), (3.9, 2.2, 6.0), (5.5, -5.0, -2.2), (2.0, 2.3, 4.8), (0.6, -2.4, 0.8)) if not notch \
        else ((1.8, -5.8, -2.2), (4.1, 2.1, 6.0), (6.0, -5.4, -2.0), (1.3, 1.9, 4.6))
    for z, xa, xb in shelves:
        xa += r.uniform(-.3, .3)
        xb += r.uniform(-.3, .3)
        blocks.append(block((xb - xa, 2.0, r.uniform(0.95, 1.4)), r, 9, (0.74, 0.92),
                            center=((xa + xb) / 2, -0.45, z), rot=(0, r.uniform(-0.09, 0.09), r.uniform(-0.09, 0.09))))
    if notch:
        blocks.append(block((3.3, 1.9, 5.6), r, 4, (0.88, 0.96), center=(0, 0.0, 2.3)))      # apron under the lip
        blocks.append(block((3.3, 3.0, 1.0), r, 3, (0.9, 0.97), center=(0, -0.2, 5.3)))      # lip / spout shelf
        blocks.append(block((3.3, 0.9, 2.0), r, 3, (0.9, 0.97), center=(0, 1.15, 6.0)))      # channel back wall
        for sx in (-1, 1):                                                                   # notch jambs
            blocks.append(block((1.5, 2.5, 8.9), r, 7, (0.78, 0.94), center=(sx * 2.25, 0.2, 4.0),
                                rot=(0, sx * 0.05, sx * 0.1)))
    # fallen rubble at the foot
    for i in range(7):
        bx = r.uniform(-6.0, 6.0)
        if notch and abs(bx) < 2.0:
            bx += 3.4 if bx > 0 else -3.4
        s = r.uniform(0.7, 1.7)
        blocks.append(block((s * 1.3, s, s * 0.9), r, 7, (0.72, 0.92), center=(bx, -1.7 - r.uniform(0, 0.4), s * 0.22),
                            rot=(r.uniform(-.3, .3), r.uniform(-.3, .3), r.uniform(0, 3))))
    ob = sculpt(name, merge(blocks), 4900, 0.085, seed=seed % 23, amp=(0.14, 0.05, 0.015), freq=0.55,
                chip=0.08, smooth=1, ledges=0.11)
    finish(ob, sharp=48)
    vertex_colors([ob], 9.0, ao_dist=2.2, strata=0.12, seed=seed % 7)
    ASSETS.append(ob)


print("geometry...")
boulders()
slabs()
smalls()
cairn()
stele()
lantern()
cliff("cliff_a", 3131)
cliff("cliff_b", 4242, notch=True)


# --------------------------------------------------------------------------- export
def meshes_of(o):
    return [o] if o.type == "MESH" else list(o.children)


for o in ASSETS:
    ms = meshes_of(o)
    pts = [v.co for m in ms for v in m.data.vertices]
    mn = [min(p[i] for p in pts) for i in range(3)]
    mx = [max(p[i] for p in pts) for i in range(3)]
    print("ASSET %-16s tris %5d  size %.2f x %.2f x %.2f  zmin %.2f" % (
        o.name, sum(tri_count(m.data) for m in ms), mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2], mn[2]))

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "rocks.blend"), compress=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True, export_apply=True,
                          export_vertex_color="ACTIVE", export_all_vertex_colors=False,
                          export_attributes=True, export_normals=True, export_texcoords=True,
                          export_image_format="JPEG", export_image_quality=88,
                          export_cameras=False, export_lights=False, export_draco_mesh_compression_enable=False)
print("GLB %.2f MB" % (os.path.getsize(OUT) / 1e6))
