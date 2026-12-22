"""Previews of cabin.glb -> docs/renders/cabin_<shot>.png     Blender -b --factory-startup -P blender/cabin_render.py -- [glb=] [out=] [s=24] [w=1100] shot ...
Imports the exported file, multiplies COLOR_0 like the engine does, one sun + sky, warm points at the fire and lamp anchors."""
import bpy, math, os, sys
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OPT = dict(a.split("=", 1) for a in A if "=" in a)
GLB = OPT.get("glb", os.path.join(ROOT, "public", "models", "cabin.glb"))
REN = OPT.get("out", os.path.join(ROOT, "docs", "renders"))
# eye, target, lens, exposure     (Blender space: front = -y)
SHOTS = {
    "front": ((1.5, -22, 3.4), (.2, 0, 3.7), 38, 0), "threequarter": ((-13.5, -16, 5.0), (-.6, -1, 3.3), 36, 0),
    "right": ((16.5, -11.5, 4.2), (1, -1.0, 3.3), 36, 0), "back": ((11, 17, 6.5), (0, 0, 3.3), 38, 0), "left": ((-17.5, 4, 5.5), (-3, -.5, 3.6), 36, 0),
    "indoor_door": ((1.0, -4.9, 2.6), (-.9, 2.2, 1.75), 21, 1.5), "indoor_hearth": ((-3.5, 1.2, 2.5), (3.2, -1.3, 1.6), 19, 1.5),
    "indoor_front": ((2.2, 3.2, 2.7), (-1.6, -3.6, 1.8), 20, 1.5), "indoor_bed": ((-1.2, -2.6, 2.6), (3.4, 2.8, 1.3), 24, 1.5),
    "close_table": ((-1.25, 1.35, 2.55), (-1.25, 2.95, 1.75), 26, 1.4), "close_wall": ((-4.3, -5.6, 2.2), (-5.0, -4.2, 2.0), 30, .3),
    "close_roof": ((-3.2, -8.3, 6.2), (-3.4, -6.6, 5.4), 28, 0), "close_hearth": ((-2.5, .5, 1.6), (-4.3, .6, 1.35), 24, 1.6),
    "close_shelf": ((3.0, -2.5, 2.4), (4.7, -2.62, 2.15), 22, 1.5), "close_block": ((-4.4, -10.0, 1.6), (-3.5, -8.5, .6), 28, 0),
    "close_coats": ((3.3, -1.9, 2.6), (3.5, -3.7, 2.5), 22, 1.5), "close_tools": ((-3.6, -1.9, 2.3), (-4.4, -3.7, 2.1), 22, 1.5), "close_study": ((-1.25, -2.2, 3.2), (-1.25, -3.7, 3.2), 26, 1.5),
    "close_door": ((3.0, -6.1, 2.1), (3.5, -4.4, 2.0), 24, .4), "close_chimney": ((-8.6, -.6, 3.2), (-6.7, .5, 3.0), 26, 0), "close_bed": ((2.6, .7, 2.3), (3.6, 2.8, 1.2), 24, 1.5),
    "close_floor": ((-1.6, -2.4, 1.7), (-2.6, -.9, .45), 26, 1.4), "roof_in": ((.4, -2.9, 2.6), (-.3, 1.6, 5.6), 20, 1.8), "close_window": ((6.9, -1.6, 3.0), (5.4, -.6, 2.3), 24, .3), "close_ground": ((6.9, 1.2, .9), (5.4, 1.6, .5), 26, .5), "close_bird": ((6.3, 1.2, 3.2), (6.55, 2.75, 3.0), 28, 0), "close_barrel": ((7.2, -4.8, 1.9), (6.1, -3.6, .9), 26, 0), "close_mantel": ((-2.7, .3, 3.2), (-4.2, .7, 3.2), 22, 1.5), "close_porch": ((-1.6, -6.9, 2.0), (-3.2, -5.0, 1.1), 24, .3),
}
SHOTS["lod1"] = SHOTS["threequarter"]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene
for m in bpy.data.materials:
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt else None
    if not b or not b.inputs["Base Color"].is_linked or m.name.startswith("glow"):
        continue
    src = b.inputs["Base Color"].links[0].from_socket
    v = nt.nodes.new("ShaderNodeVertexColor")
    v.layer_name = "Color"
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
    mx.inputs[0].default_value = 1
    nt.links.new(src, mx.inputs[6])
    nt.links.new(v.outputs["Color"], mx.inputs[7])
    nt.links.new(mx.outputs[2], b.inputs["Base Color"])
lod1 = [o for o in sc.objects if "_lod1" in o.name]
lod0 = [o for o in sc.objects if o.name.startswith(("cabin_shell", "cabin_props")) and "_lod1" not in o.name]
for o in sc.objects:
    if o.type == "MESH" and o.data.color_attributes:
        o.data.color_attributes[0].name = "Color"
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (.50, .62, .70, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = .8


def light(kind, loc, e, col, r=.1):
    l = bpy.data.objects.new(kind, bpy.data.lights.new(kind, kind))
    sc.collection.objects.link(l)
    l.location, l.data.energy, l.data.color = loc, e, col
    if kind == "POINT":
        l.data.shadow_soft_size = r
    return l


fill = [light("POINT", p, 60, (.80, .92, 1), 1.) for p in ((-2.6, -1.6, 3.4), (2.6, -1.6, 3.4), (-1, 1.4, 3.4), (3, 1.4, 3.2), (0, 0, 1.6))]
for f in fill:                                         # the engine's sky light goes through walls: unshadowed fill indoors
    f.data.use_shadow = False
    f.data.specular_factor = 0
s = light("SUN", (0, 0, 20), 3.6, (1, .93, .82))
s.data.angle = math.radians(2)
s.rotation_euler = (math.radians(50), 0, math.radians(float(OPT.get("sun", -38))))
for n, e in (("anchor_fire", 90), ("anchor_lamp", 45)):
    if n in bpy.data.objects:
        light("POINT", bpy.data.objects[n].matrix_world.translation + Vector((.25 if n == "anchor_fire" else 0, 0, .25)), e, (1, .60, .28), .12)
bpy.ops.mesh.primitive_plane_add(size=300)
g = bpy.data.materials.new("g")
g.use_nodes = True
g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.09, .11, .06, 1)
g.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
bpy.context.object.data.materials.append(g)
sc.render.engine = "CYCLES"
sc.cycles.samples = int(OPT.get("s", 24))
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.cycles.transparent_max_bounces = 12
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.get_devices()
    for d in p.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception as e:
    print("cpu", e)
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.clip_start = .02
W = int(OPT.get("w", 1100))
sc.render.resolution_x, sc.render.resolution_y = W, round(W * .64)
for n in [a for a in A if "=" not in a] or [k for k in SHOTS if not k.startswith("lod")]:
    eye, tgt, lens, ex = SHOTS[n]
    for o in lod1:
        o.hide_render = n != "lod1"
    for o in lod0:
        o.hide_render = n == "lod1"
    cam.location = eye
    cam.rotation_euler = (Vector(tgt) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    sc.view_settings.exposure = ex * .75
    for f in fill:
        f.hide_render = ex < 1
    sc.render.filepath = f"{REN}/cabin_{n}.png"
    bpy.ops.render.render(write_still=True)
