"""Verify public/models/rocks.glb by re-import, then render previews to docs/renders/rocks_*.png
Run: Blender -b --factory-startup -P blender/rocks_render.py [-- name name group ...]"""
import bpy, math, os, sys
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GLB = os.path.join(ROOT, "public", "models", "rocks.glb")
REN = os.path.join(ROOT, "docs", "renders")
ORDER = ["rock_boulder_a", "rock_boulder_b", "rock_boulder_c", "rock_boulder_d", "rock_slab_a", "rock_slab_b",
         "rock_small_a", "rock_small_b", "rock_small_c", "cairn_a", "stele_a", "lantern_a", "cliff_a", "cliff_b"]
want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ORDER + ["group", "cliffs"]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene
tops = {o.name: o for o in sc.objects if o.parent is None}
print("TOP", sorted(tops))
print("missing", [n for n in ORDER if n not in tops], "extra", [n for n in tops if n not in ORDER])


def meshes(o):
    return [c for c in [o] + list(o.children_recursive) if c.type == "MESH"]


for n in ORDER:
    for m in meshes(tops[n]):
        me = m.data
        me.calc_loop_triangles()
        col = me.color_attributes[0] if me.color_attributes else None
        vals = [c.color[1] for c in col.data] if col else [0]
        print("CHK %-16s %-22s tris %5d uv %s color %s (%.2f..%.2f mean %.2f) mats %s" % (
            n, m.name, len(me.loop_triangles), [u.name for u in me.uv_layers], bool(col), min(vals), max(vals),
            sum(vals) / len(vals), [x.name for x in me.materials]))
print("IMAGES", [(i.name, tuple(i.size)) for i in bpy.data.images if i.size[0]])
print("loc/rot identity:", all(o.location.length < 1e-6 and abs(o.rotation_quaternion.angle) < 1e-5 for o in tops.values()))

# ---- lighting
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.36, 0.52, 0.66, 1)
bg.inputs["Strength"].default_value = 0.75
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sc.collection.objects.link(sun)
sun.data.energy = 3.6
sun.data.color = (1.0, 0.9, 0.74)
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(46), 0, math.radians(-42))
bpy.ops.mesh.primitive_plane_add(size=200)
ground = bpy.context.object
gm = bpy.data.materials.new("ground")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.07, 0.10, 0.045, 1)
gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
ground.data.materials.append(gm)

sc.render.engine = "CYCLES"
sc.cycles.samples = 24
sc.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception as e:
    print("cpu render", e)
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = 60


def bounds(objs):
    pts = [m.matrix_world @ Vector(c) for o in objs for m in meshes(o) for c in m.bound_box]
    return (Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)]))


def shoot(path, objs, az, el, res, pad=1.08):
    mn, mx = bounds(objs)
    c = (mn + mx) / 2
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    sc.render.resolution_x, sc.render.resolution_y = res
    rot = (-d).to_track_quat("-Z", "Y")
    right, up = rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
    tx = 18 / cam.data.lens
    ty = tx * res[1] / res[0]
    if res[1] > res[0]:
        ty = 18 / cam.data.lens
        tx = ty * res[0] / res[1]
    dist = 0
    for i in range(8):
        p = Vector((mx[0] if i & 1 else mn[0], mx[1] if i & 2 else mn[1], mx[2] if i & 4 else mn[2])) - c
        dist = max(dist, p.dot(d) + abs(p.dot(right)) * pad / tx, p.dot(d) + abs(p.dot(up)) * pad / ty)
    cam.location = c + d * dist
    cam.rotation_euler = rot.to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def show(names):
    for n, o in tops.items():
        for m in meshes(o):
            m.hide_render = n not in names


os.makedirs(REN, exist_ok=True)
for n in want:
    if n in ("group", "cliffs"):
        continue
    show([n])
    big = n.startswith("cliff")
    shoot(os.path.join(REN, f"rocks_{n}.png"), [tops[n]], math.radians(16 if big else 24),
          math.radians(10 if big else 18), (900, 650) if big else (640, 640))

home = {n: tops[n].location.copy() for n in ORDER}
if "group" in want:
    layout = {"rock_boulder_a": (-9, 2), "rock_boulder_b": (-3.5, 3), "rock_boulder_c": (2.8, 2.6),
              "rock_boulder_d": (8.5, 2), "rock_slab_a": (-8, -4), "rock_slab_b": (7.5, -4),
              "rock_small_a": (-3.6, -4.8), "rock_small_b": (-2, -5.2), "rock_small_c": (-.3, -4.8),
              "cairn_a": (-1.8, -1.5), "stele_a": (1.6, -1.6), "lantern_a": (4.3, -2.6)}
    show(list(layout))
    for n, (x, y) in layout.items():
        tops[n].location = (x, y, 0)
    bpy.context.view_layer.update()
    shoot(os.path.join(REN, "rocks_group.png"), [tops[n] for n in layout], math.radians(6), math.radians(17),
          (1600, 800), 1.02)
if "cliffs" in want:
    show(["cliff_a", "cliff_b", "rock_boulder_a", "cairn_a"])
    tops["cliff_a"].location = (-14, 0, 0)
    tops["cliff_b"].location = (0, 0, 0)
    tops["rock_boulder_a"].location = (-9, -6, 0)
    tops["cairn_a"].location = (4, -6, 0)
    bpy.context.view_layer.update()
    shoot(os.path.join(REN, "rocks_cliffs.png"), [tops["cliff_a"], tops["cliff_b"]], math.radians(9),
          math.radians(8), (1600, 700), 1.02)
