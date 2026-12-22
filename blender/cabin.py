"""Forest warden's cabin -> public/models/cabin.glb + blender/cabin.blend
Run: Blender -b --factory-startup -P blender/cabin.py -- [out=/path/tmp.glb] [rays=20] [tex=1 (repaint)] [noblend]
Parts: cabin_tex.py (painted textures) cabin_geo.py (modelling kit) cabin_shell.py cabin_props.py; checks: cabin_check.py, renders: cabin_render.py
The GLB is written next to its target and moved into place only when it is complete."""
import bpy, math, os, sys, time
import numpy as np
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import cabin_tex as TX
import cabin_geo as G
import cabin_shell as SH
import cabin_props as PR

ROOT = os.path.dirname(HERE)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OPT = dict(a.split("=", 1) for a in ARGS if "=" in a)
OUT = OPT.get("out", os.path.join(ROOT, "public", "models", "cabin.glb"))
RAYS = int(OPT.get("rays", 20))
MATS = {"wood_logs": "logs", "wood_planks": "planks", "wood_shingles": "shingles", "rock_fieldstone": "stone", "rock_hearth": "stone",
        "fabric_props": "props", "metal_iron": "metal", "glass_pane": None, "glow_fire": "glow"}
ANCHORS = {"anchor_fire": (-4.52, SH.CH_Y, PR.FL + .30), "anchor_lamp": (PR.TABLE[0] - 1.10, PR.TABLE[1] + .46, PR.FL + PR.TABLE[2] + .39),
           "anchor_smoke": (-6.045, SH.CH_Y, 8.86), "anchor_flower": (PR.POT[0], PR.POT[1], PR.FL + PR.TABLE[2] + .355)}


def corner_normals(P, T, part, ang):
    """angle and area weighted normals, only shared between faces of one part that meet below its crease angle"""
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    fn = np.cross(b - a, c - a)
    ar = np.linalg.norm(fn, axis=1)
    fn /= np.maximum(ar, 1e-12)[:, None]
    m = len(T)
    face = np.repeat(np.arange(m), 3)
    key = np.c_[np.round(P[T.ravel()] * 4000).astype(np.int64), part[face]]
    _, g = np.unique(key, axis=0, return_inverse=True)
    g = g.ravel()
    o = np.argsort(g, kind="stable")
    gs, fs = g[o], face[o]
    w = np.sqrt(ar)[fs] * ar[fs] ** .3
    N = fn[fs] * w[:, None]
    lim = np.cos(np.radians(ang[fs]))
    k = 1
    while True:
        same = gs[k:] == gs[:-k]
        if not same.any() or k > 60:
            break
        i = np.nonzero(same)[0]
        d = (fn[fs[i]] * fn[fs[i + k]]).sum(1)
        i = i[d > lim[i]]
        np.add.at(N, i, fn[fs[i + k]] * w[i + k, None])
        np.add.at(N, i + k, fn[fs[i]] * w[i, None])
        k += 1
    N /= np.linalg.norm(N, axis=1)[:, None] + 1e-20
    r = np.empty_like(N)
    r[o] = N
    return r


def merge(ops):
    off, V, T, UV, C, part, ang = 0, [], [], [], [], [], []
    for i, p in enumerate(ops):
        V.append(p["V"])
        T.append(p["T"] + off)
        UV.append(p["UV"])
        C.append(np.c_[p["C"], np.full(len(p["V"]), p["ao"])])
        part.append(np.full(len(p["T"]), i))
        ang.append(np.full(len(p["T"]), p["sm"], float))
        off += len(p["V"])
    return tuple(np.concatenate(x) for x in (V, T, UV, C, part, ang))


def hemi(n):
    i = np.arange(n) + .5
    r, t = np.sqrt(i / n), i * 2.399963
    return np.stack([r * np.cos(t), r * np.sin(t), np.sqrt(1 - r * r)], 1)


def bake_ao(P, N, tree, rays):
    H = hemi(rays)
    out = np.empty(len(P))
    up = np.where(np.abs(N[:, 2:]) < .9, [[0, 0, 1.]], [[1., 0, 0]])
    X = np.cross(up, N)
    X /= np.linalg.norm(X, axis=1)[:, None]
    Y = np.cross(N, X)
    O = P + N * .012
    rc = tree.ray_cast
    R = 2.4
    for i in range(len(P)):
        D = H[:, :1] * X[i] + H[:, 1:2] * Y[i] + H[:, 2:] * N[i]
        o, s = O[i], 0.
        for d in D.tolist():
            h = rc(o, d, R)[3]
            if h is None:
                if d[2] < 0 and o[2] + d[2] * R < 0:               # ground bounce
                    s += .45
                else:
                    s += 1
            else:
                s += (h / R) ** .55 * .9
        out[i] = s / rays
    return out


def image(name, a, data):
    h, w = a.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=False)
    if data:
        im.colorspace_settings.name = "Non-Color"
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = a[::-1].astype(np.float32) / 255
    im.pixels.foreach_set(px.ravel())
    im.pack()
    return im


IM = {}


def material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = MATS[name]
    if name.startswith("glass_"):
        b.inputs["Base Color"].default_value = (.62, .74, .70, 1)
        b.inputs["Alpha"].default_value = .22
        b.inputs["Roughness"].default_value = .08
        m.surface_render_method = "BLENDED"
        return m
    if t not in IM:
        d = TX.get(t, bool(OPT.get("tex")))
        IM[t] = {k: image(f"cabin_{t}_{ {'c': 'basecolor', 'n': 'normal', 'o': 'orm'}[k]}", d[k], k != "c") for k in d}
    im = IM[t]
    tx = {}
    for k in im:
        tx[k] = nt.nodes.new("ShaderNodeTexImage")
        tx[k].image = im[k]
    L = nt.links.new
    L(tx["c"].outputs["Color"], b.inputs["Base Color"])
    if name.startswith("glow_"):
        L(tx["c"].outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 1.6
        return m
    nm = nt.nodes.new("ShaderNodeNormalMap")
    L(tx["n"].outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], b.inputs["Normal"])
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    L(tx["o"].outputs["Color"], sp.inputs["Color"])
    L(sp.outputs["Green"], b.inputs["Roughness"])
    L(sp.outputs["Blue"], b.inputs["Metallic"])
    g = bpy.data.node_groups.get("glTF Material Output")
    if not g:
        g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup")
    gn.node_tree = g
    L(sp.outputs["Red"], gn.inputs["Occlusion"])
    return m


MAT = {}


def emit(name, ops, tree):
    """one top node, one child mesh per material"""
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    total = 0
    for mn in sorted({o["mat"] for o in ops}):
        V, T, UV, C, part, ang = merge([o for o in ops if o["mat"] == mn])
        N = corner_normals(V, T, part, ang)
        ci = T.ravel()
        P, U, K = V[ci], UV.reshape(-1, 2), C[ci]
        key = np.c_[np.round(P * 5000), np.round(N * 200), np.round(U * 20000), np.round(K * 200)].astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.ravel()
        P, N, U, K = P[first], N[first], U[first], K[first]
        F = inv.reshape(-1, 3)
        F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]
        if mn.startswith("glow_"):
            col = np.ones((len(P), 3))
        else:
            if mn.startswith("glass_"):
                a = np.ones(len(P))
            else:
                a = bake_ao(P, N, tree, RAYS)
                a = np.clip(.40 + .86 * np.clip(a, 0, 1) ** 1.2, .35, 1.0)
            a = 1 - (1 - a) * K[:, 3]
            col = K[:, :3] * a[:, None]
            col /= np.maximum(1, col.max(1))[:, None]              # COLOR_0 is stored normalised: keep the hue of strong tints
            lo = col.max(1)
            col *= np.maximum(1, .35 / np.maximum(lo, 1e-3))[:, None]
        me = bpy.data.meshes.new(f"{name}_{mn}")
        me.from_pydata(P.tolist(), [], F.tolist())
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", U[F.ravel()].astype(np.float32).ravel())
        ca = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        rgba = np.ones((len(P), 4), np.float32)
        rgba[:, :3] = col
        ca.data.foreach_set("color", rgba.ravel())
        me.color_attributes.active_color_index = me.color_attributes.render_color_index = 0
        me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
        me.normals_split_custom_set_from_vertices(N.tolist())
        if mn not in MAT:
            MAT[mn] = material(mn)
        me.materials.append(MAT[mn])
        ob = bpy.data.objects.new(f"{name}_{mn.split('_', 1)[0]}_{mn.split('_', 1)[1]}", me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = root
        total += len(F)
        print("  %-18s %-16s tris %6d verts %6d" % (name, mn, len(F), len(P)), flush=True)
    print("%-20s %6d tris" % (name, total), flush=True)


def build(lod):
    G.LOD = lod
    for v in G.OPS.values():
        v.clear()
    SH.build()
    PR.build()
    V, T = [], []
    off = 0
    for n in ("shell", "props"):
        for o in G.OPS[n]:
            if o["mat"] != "glass_pane":
                V.append(o["V"])
                T.append(o["T"] + off)
                off += len(o["V"])
    tree = BVHTree.FromPolygons(np.concatenate(V).tolist(), np.concatenate(T).tolist(), all_triangles=True)
    s = "_lod1" if lod else ""
    emit("cabin_shell" + s, G.OPS["shell"], tree)
    emit("cabin_props" + s, G.OPS["props"], tree)
    if not lod:
        emit("cabin_glow", G.OPS["glow"], tree)


t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
for lod in (0, 1):
    build(lod)
    print("  lod%d %.0fs" % (lod, time.time() - t0), flush=True)
for k, p in ANCHORS.items():
    e = bpy.data.objects.new(k, None)
    e.location = p
    e.empty_display_size = .2
    bpy.context.scene.collection.objects.link(e)
tmp = OUT[:-4] + ".tmp.glb"
bpy.ops.export_scene.gltf(filepath=tmp, export_format="GLB", export_yup=True, export_apply=False, export_vertex_color="ACTIVE", export_all_vertex_colors=False,
                          export_attributes=False, export_normals=True, export_texcoords=True, export_tangents=False, export_image_format="WEBP", export_image_quality=84,
                          export_cameras=False, export_lights=False, export_draco_mesh_compression_enable=False)
assert open(tmp, "rb").read(4) == b"glTF"
os.replace(tmp, OUT)
print("GLB %.2f MB -> %s  (%.0fs)" % (os.path.getsize(OUT) / 1048576, OUT, time.time() - t0))
if "noblend" not in ARGS:                                  # the .blend keeps the compressed textures of the export
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=OUT)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "cabin.blend"), compress=True)
    if os.path.exists(os.path.join(HERE, "cabin.blend1")):
        os.remove(os.path.join(HERE, "cabin.blend1"))
