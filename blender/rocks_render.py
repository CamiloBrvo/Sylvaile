"""Preview renders of a rocks GLB (default public/models/rocks.glb) to docs/renders/rocks_*.png
Run: Blender -b --factory-startup -P blender/rocks_render.py -- [glb=path] [out=dir] [s=samples] shot shot ...
shot = <node>            three-quarter view of one asset
       <node>@az,el,dist[,x,y,z]   camera at dist from a surface point seen from azimuth/elevation (close-up); z = aim height
       lod:<node>        LOD0 | LOD1 (| LOD2) side by side at their real switch distances + magnified
       far:<node>:<dist>  each LOD from the same camera
       group | cliffs | cliffs1 (far LOD)"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OPT = dict(a.split("=", 1) for a in A if "=" in a)
SHOTS = [a for a in A if "=" not in a]
GLB = OPT.get("glb", os.path.join(ROOT, "public", "models", "rocks.glb"))
REN = OPT.get("out", os.path.join(ROOT, "docs", "renders"))
os.makedirs(REN, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene
tops = {o.name: o for o in sc.objects if o.parent is None}


def meshes(o):
    return [c for c in [o] + list(o.children_recursive) if c.type == "MESH"]


for m in bpy.data.materials:                          # the engine multiplies COLOR_0; the importer leaves it unlinked
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not b or not b.inputs["Base Color"].is_linked:
        continue
    src = b.inputs["Base Color"].links[0].from_socket
    if any(n.type in ("VERTEX_COLOR", "ATTRIBUTE") for n in nt.nodes):
        continue
    v = nt.nodes.new("ShaderNodeVertexColor")
    v.layer_name = "Color"
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 1
    nt.links.new(src, mx.inputs[6])
    nt.links.new(v.outputs["Color"], mx.inputs[7])
    nt.links.new(mx.outputs[2], b.inputs["Base Color"])
for o in sc.objects:
    if o.type == "MESH" and o.data.color_attributes:
        o.data.color_attributes[0].name = "Color"

w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.50, 0.60, 0.70, 1)
bg.inputs["Strength"].default_value = 0.7
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sc.collection.objects.link(sun)
sun.data.energy = 3.4
sun.data.color = (1.0, 0.95, 0.87)
sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(50), 0, math.radians(float(OPT.get("sun", -48))))
bpy.ops.mesh.primitive_plane_add(size=300)
ground = bpy.context.object
gm = bpy.data.materials.new("ground")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.10, 0.11, 0.07, 1)
gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
ground.data.materials.append(gm)
if OPT.get("clay"):
    for m in bpy.data.materials:
        if m.name.startswith("rock_"):
            b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            for s in ("Base Color", "Normal"):
                for l in list(b.inputs[s].links):
                    m.node_tree.links.remove(l)
            b.inputs["Base Color"].default_value = (.4, .4, .4, 1)
sc.render.engine = "CYCLES"
sc.cycles.samples = int(OPT.get("s", 32))
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
try:
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "METAL"
    pr.get_devices()
    for d in pr.devices:
        d.use = d.type == "METAL"
    sc.cycles.device = "GPU"
except Exception as e:
    print("cpu", e)
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.clip_start = .02


def bounds(objs):
    pts = [m.matrix_world @ v for o in objs for m in meshes(o) for v in map(Vector, m.bound_box)]
    a = np.array(pts)
    return Vector(a.min(0)), Vector(a.max(0))


def show(names):
    for n, o in tops.items():
        for m in meshes(o):
            m.hide_render = n not in names


def render(path, res):
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def vec(az, el):
    az, el = math.radians(az), math.radians(el)
    return Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))


def frame(objs, az, el, res, pad=1.05, lens=60):
    cam.data.lens = lens
    mn, mx = bounds(objs)
    c = (mn + mx) / 2
    d = vec(az, el)
    rot = (-d).to_track_quat("-Z", "Y")
    r, u = rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
    tx = 18 / lens * min(1, res[0] / res[1])
    ty = 18 / lens * min(1, res[1] / res[0])
    dist = 0
    for i in range(8):
        p = Vector((mx[0] if i & 1 else mn[0], mx[1] if i & 2 else mn[1], mx[2] if i & 4 else mn[2])) - c
        dist = max(dist, p.dot(d) + abs(p.dot(r)) * pad / tx, p.dot(d) + abs(p.dot(u)) * pad / ty)
    cam.location = c + d * dist
    cam.rotation_euler = rot.to_euler()


def close(name, a):
    """a = az, el, dist, [x, y, z] aim"""
    az, el, dist = a[:3]
    mn, mx = bounds([tops[name]])
    aim = Vector(a[3:6]) if len(a) >= 6 else (mn + mx) / 2
    d = vec(az, el)
    hit = None
    for m in meshes(tops[name]):
        h = m.ray_cast(aim + d * 30, -d)
        if h[0] and (hit is None or (h[1] - aim).dot(d) > (hit - aim).dot(d)):
            hit = h[1]
    p = hit or aim
    cam.data.lens = 34
    cam.location = p + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()


GROUP = {"rock_boulder_a": (-9, 2), "rock_boulder_b": (-3.5, 3), "rock_boulder_c": (2.8, 3), "rock_boulder_d": (8.5, 2),
         "rock_slab_a": (-8, -4), "rock_slab_b": (7.5, -4), "rock_small_a": (-3.6, -4.8), "rock_small_b": (-2, -5.2),
         "rock_small_c": (-.3, -4.8), "cairn_a": (-1.8, -1.5), "stele_a": (1.6, -1.6), "lantern_a": (4.3, -2.6), "pebbles_a": (1.5, -5)}
for i, s in enumerate(SHOTS):
    for o in tops.values():
        o.location = (0, 0, 0)
    tag = s.replace(":", "_").split("@")[0]
    if s == "group":
        L = {n: p for n, p in GROUP.items() if n in tops}
        show(L)
        for n, (x, y) in L.items():
            tops[n].location = (x, y, 0)
        bpy.context.view_layer.update()
        frame([tops[n] for n in L], 6, 17, (1800, 900), 1.0)
        render(f"{REN}/rocks_group.png", (1800, 900))
    elif s in ("cliffs", "cliffs1"):
        k = "_lod1" if s[-1] == "1" else ""
        L = {"cliff_a" + k: (-14, 0), "cliff_b" + k: (0, 0), "rock_boulder_a": (-9, -6), "cairn_a": (4, -6)}
        L = {n: p for n, p in L.items() if n in tops}
        show(L)
        for n, (x, y) in L.items():
            tops[n].location = (x, y, 0)
        bpy.context.view_layer.update()
        frame([tops[n] for n in L if n[0] == "c" and n[1] == "l"], 9, 8, (1800, 800), 1.0)
        render(f"{REN}/rocks_{s}.png", (1800, 800))
    elif s.startswith("lod:"):
        n = s[4:]
        names = [x for x in (n, n + "_lod1", n + "_lod2") if x in tops]
        mn, mx = bounds([tops[n]])
        wd = (mx - mn).length * .85
        show(names)
        for j, x in enumerate(names):
            tops[x].location = (j * wd, 0, 0)
        bpy.context.view_layer.update()
        frame([tops[x] for x in names], 14, 12, (1500, 620), 1.0)
        render(f"{REN}/rocks_lod_{n}.png", (1500, 620))
    elif s.startswith("far:"):                         # far:<node>:<dist>  every LOD from the same camera at a real switch distance
        _, n, dist = s.split(":")
        mn, mx = bounds([tops[n]])
        for k in ("", "_lod1", "_lod2"):
            if n + k in tops:
                show([n + k])
                cam.data.lens = 43
                d = vec(20, 8)
                cam.location = (mn + mx) / 2 + d * float(dist)
                cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
                render(f"{REN}/rocks_far_{n}{k}.png", (960, 640))
    else:
        n = s.split("@")[0]
        show([n])
        bpy.context.view_layer.update()
        if "@" in s:
            close(n, [float(x) for x in s.split("@")[1].split(",")])
            render(f"{REN}/rocks_{n}_close{i if OPT.get('num') else ''}.png", (1100, 800))
        else:
            big = n.startswith("cliff")
            r = (1500, 1000) if big else (900, 900)
            frame([tops[n]], *([12, 6] if big else [float(OPT.get("az", 24)), float(OPT.get("el", 16))]), r)
            render(f"{REN}/rocks_{n}.png", r)
