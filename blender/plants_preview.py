"""Re-imports plants.glb and renders previews. args after --: subset names (default all)"""
import bpy, os, sys, math, random
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(ROOT, 'docs/renders/plants_')
want = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'public/models/plants.glb'))
import addon_utils; addon_utils.enable('cycles')
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.samples = 48; cy.use_denoising = True; cy.transparent_max_bounces = 24; cy.max_bounces = 6
try:
    p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'METAL'; p.get_devices(); [setattr(d, 'use', True) for d in p.devices]; cy.device = 'GPU'
except Exception as e: print('CPU', e)
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .35
for m in bpy.data.materials:                      # importer ignores COLOR_0 -> multiply it back, add translucency
    if not m.node_tree: continue
    N, L = m.node_tree.nodes, m.node_tree.links; b = next((n for n in N if n.type == 'BSDF_PRINCIPLED'), None); o = next(n for n in N if n.type == 'OUTPUT_MATERIAL')
    if not b: continue
    s = b.inputs['Base Color']; vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'COLOR_0' if any('COLOR_0' in me.color_attributes for me in bpy.data.meshes) else 'Color'; col = vc.outputs[0]
    if s.is_linked:
        if s.links[0].from_node.type == 'TEX_IMAGE':
            x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1; L.new(s.links[0].from_socket, x.inputs[6]); L.new(col, x.inputs[7]); col = x.outputs[2]
        else: col = s.links[0].from_socket
    L.new(col, s)
    if m.name.startswith(('leaf', 'plant_grass', 'plant_petal')):
        t = N.new('ShaderNodeBsdfTranslucent'); L.new(col, t.inputs[0]); mx = N.new('ShaderNodeMixShader'); mx.inputs[0].default_value = .3
        if b.inputs['Alpha'].is_linked:
            tr = N.new('ShaderNodeBsdfTransparent'); m2 = N.new('ShaderNodeMixShader'); L.new(b.inputs['Alpha'].links[0].from_socket, m2.inputs[0]); L.new(tr.outputs[0], m2.inputs[1]); L.new(t.outputs[0], m2.inputs[2]); src = m2
        else: src = t
        L.new(b.outputs[0], mx.inputs[1]); L.new(src.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], o.inputs[0])
w = bpy.data.worlds.new('w'); sc.world = w; w.node_tree.nodes['Background'].inputs[0].default_value = (.30, .42, .46, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .75
sd = bpy.data.lights.new('sun', 'SUN'); sd.energy = 4.2; sd.angle = .04; sd.color = (1, .92, .74); so = bpy.data.objects.new('sun', sd); so.rotation_euler = (.75, .25, .6); sc.collection.objects.link(so)
gm = bpy.data.materials.new('ground'); gb = next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'); gb.inputs['Base Color'].default_value = (.035, .035, .018, 1); gb.inputs['Roughness'].default_value = 1
me = bpy.data.meshes.new('g'); me.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)]); me.materials.append(gm); ground = bpy.data.objects.new('ground', me); sc.collection.objects.link(ground)
me = bpy.data.meshes.new('b'); me.from_pydata([(-3, .0, -3), (3, .0, -3), (3, .0, 3), (-3, .0, 3)], [], [(0, 1, 2, 3)]); me.materials.append(gm); wall = bpy.data.objects.new('wall', me); sc.collection.objects.link(wall)
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
roots = {o.name: o for o in bpy.data.objects if o.type == 'EMPTY'}; print('ROOTS', sorted(roots))
def show(names):
    for n, r in roots.items():
        for c in r.children: c.hide_render = n not in names
def bloom(k):
    p = bpy.data.objects['petals'].data.shape_keys.key_blocks; p['closed'].value = k; p['mid'].value = 4 * k * (1 - k) if MID else 0
MID = True
def shot(fn, pos, at, lens=50, size=(900, 900)):
    if want and not any(fn.startswith(x) for x in want): return
    cam.location = pos; cam.rotation_euler = (Vector(at) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler(); cd.lens = lens; sc.render.resolution_x, sc.render.resolution_y = size; sc.render.filepath = OUT + fn + '.png'; bpy.ops.render.render(write_still=True)
wall.hide_render = True
for n, pos, at, ln in (('fern_a', (.6, -2.7, 1.1), (0, 0, .42), 42), ('fern_b', (.6, -2.6, 1.0), (0, 0, .42), 45), ('bush_a', (.5, -2.9, 1.1), (0, 0, .45), 50), ('lupine_a', (.3, -2.0, .8), (0, 0, .6), 45), ('lupine_b', (.3, -1.7, .7), (0, 0, .47), 45),
        ('whiteflower_a', (.2, -1.3, .75), (0, 0, .33), 45), ('grass_a', (.1, -1.1, .35), (0, 0, .22), 42), ('grass_b', (.1, -1.6, .45), (0, 0, .4), 42), ('broadleaf_a', (.2, -1.35, .7), (0, 0, .17), 42), ('mushroom_a', (.1, -.95, .33), (.01, 0, .2), 50)):
    show([n]); shot(n, pos, at, ln)
show(['coneflower'])
for k, t in ((0, 'open'), (.25, 'q25'), (.5, 'half'), (.75, 'q75'), (1, 'closed')): bloom(k); shot('coneflower_' + t, (.35, -1.75, 1.62), (0, 0, 1.28), 50, (700, 700))
bloom(0); shot('coneflower_full', (.6, -3.1, 1.3), (0, 0, .8), 50); shot('coneflower_top', (.2, -.75, 2.05), (0, 0, 1.45), 45)
ground.hide_render = True; wall.hide_render = False
show(['mushroom_shelf_a']); shot('mushroom_shelf_a', (.5, -1.9, .5), (.03, 0, .1), 50)
wall.location = (0, .5, -2.5); show(['ivy_a']); shot('ivy_a', (1.2, -6.8, -2.2), (0, 0, -2.5), 42, (700, 900)); shot('ivy_close', (.3, -2.0, -1.6), (0, 0, -1.9), 42)
wall.hide_render = True; ground.hide_render = False
# mixed bed
if not want or 'group' in want:
    show([]); R = random.Random(4); bloom(0)
    def put(n, x, y, s=1, rot=None):
        rt = bpy.data.objects.new('i', None); sc.collection.objects.link(rt); rt.location = (x, y, 0); rt.scale = (s,) * 3; rt.rotation_euler.z = R.uniform(0, 6.28) if rot is None else rot
        for c in roots[n].children: q = c.copy(); q.parent = rt; q.hide_render = False; sc.collection.objects.link(q)
    for i in range(420): put(R.choice(['grass_a', 'grass_a', 'grass_b']), R.uniform(-4, 4), R.uniform(-1.8, 6), R.uniform(.7, 1.2))
    for x, y in ((-1.5, 1.4), (-1.9, 2.1), (-1.1, 2.0), (-2.6, 1.6), (-.6, 2.7), (1.9, 2.8), (2.3, 2.5)): put(R.choice(['lupine_a', 'lupine_b']), x, y, R.uniform(.9, 1.15)); put(R.choice(['lupine_a', 'lupine_b']), x + .3, y + .25, R.uniform(.8, 1.1))
    for x, y in ((-2.4, .5), (-3.2, 2.8), (3.3, 2.2), (.4, 4.2)): put('bush_a', x, y, R.uniform(.9, 1.2))
    for n, x, y in (('fern_a', 1.7, 1.0), ('fern_b', 2.7, .9), ('fern_a', -.2, 3.4), ('fern_b', -1.2, .5), ('fern_a', 2.6, 3.6)): put(n, x, y)
    for i in range(16): put('whiteflower_a', R.uniform(-1.3, 1.1), R.uniform(-.7, 1.2), R.uniform(.7, 1))
    for i in range(10): put('broadleaf_a', R.uniform(-2.5, 2.5), R.uniform(-.8, 1.8), R.uniform(.7, 1))
    put('mushroom_a', 1.0, -.3, 1.1); put('coneflower', .45, .9); put('coneflower', 1.1, 2.4)
    w.node_tree.nodes['Background'].inputs[1].default_value = .5; shot('group', (.1, -3.3, 1.35), (.05, 1, .75), 34, (1500, 900))
