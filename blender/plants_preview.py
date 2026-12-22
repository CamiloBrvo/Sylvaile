"""Re-imports the exported GLB and renders neutral sun+sky previews to docs/renders/plants_*.png
args after --: shot name prefixes (default all), glb=path out=prefix size=N"""
import bpy, os, sys, math, random
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
kw = dict(a.split('=', 1) for a in argv if '=' in a); want = [a for a in argv if '=' not in a]
OUT = kw.get('out', os.path.join(ROOT, 'docs/renders/plants_')); SZ = int(kw.get('size', 900))
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=kw.get('glb', os.path.join(ROOT, 'public/models/plants.glb')))
import addon_utils; addon_utils.enable('cycles')
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.samples = int(kw.get('spp', 48)); cy.use_denoising = True; cy.transparent_max_bounces = 32; cy.max_bounces = 6
try:
    p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'METAL'; p.get_devices(); [setattr(d, 'use', True) for d in p.devices]; cy.device = 'GPU'
except Exception as e: print('CPU', e)
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .35
def vc_name(m):
    for o in bpy.data.objects:
        if o.type == 'MESH' and m.name in o.data.materials and o.data.color_attributes: return o.data.color_attributes[0].name
    return 'Color'
for m in list(bpy.data.materials):                      # importer ignores COLOR_0 -> multiply it back, cut alpha at .42 like the engine, add translucency
    if not m.node_tree or not m.name.startswith(('leaf', 'plant', 'glow')): continue
    N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == 'BSDF_PRINCIPLED'); o = next(n for n in N if n.type == 'OUTPUT_MATERIAL'); im = next((n for n in N if n.type == 'TEX_IMAGE'), None)
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = vc_name(m); col = vc.outputs[0]
    if im: x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1; L.new(im.outputs[0], x.inputs[6]); L.new(col, x.inputs[7]); col = x.outputs[2]
    L.new(col, b.inputs['Base Color']); b.inputs['Roughness'].default_value = .65; b.inputs['Specular IOR Level'].default_value = .25
    for l in list(b.inputs['Alpha'].links): L.remove(l)
    b.inputs['Alpha'].default_value = 1; src = b
    if not m.name.startswith(('glow', 'plant_stem', 'plant_flora')): t = N.new('ShaderNodeBsdfTranslucent'); L.new(col, t.inputs[0]); mx = N.new('ShaderNodeMixShader'); mx.inputs[0].default_value = .28; L.new(b.outputs[0], mx.inputs[1]); L.new(t.outputs[0], mx.inputs[2]); src = mx
    if m.name.startswith('leaf'): tr = N.new('ShaderNodeBsdfTransparent'); gt = N.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = .42; L.new(im.outputs[1], gt.inputs[0]); m2 = N.new('ShaderNodeMixShader'); L.new(gt.outputs[0], m2.inputs[0]); L.new(tr.outputs[0], m2.inputs[1]); L.new(src.outputs[0], m2.inputs[2]); src = m2
    L.new(src.outputs[0], o.inputs[0])
w = bpy.data.worlds.new('w'); sc.world = w; w.node_tree.nodes['Background'].inputs[0].default_value = (.42, .52, .60, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .8
sd = bpy.data.lights.new('sun', 'SUN'); sd.energy = 3.6; sd.angle = .03; sd.color = (1, .95, .86); so = bpy.data.objects.new('sun', sd); so.rotation_euler = (.75, .25, .6); sc.collection.objects.link(so)
gm = bpy.data.materials.new('ground'); gb = next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'); gb.inputs['Base Color'].default_value = (.05, .048, .035, 1); gb.inputs['Roughness'].default_value = 1
def plane(nm, vs): me = bpy.data.meshes.new(nm); me.from_pydata(vs, [], [(0, 1, 2, 3)]); me.materials.append(gm); o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); return o
ground = plane('ground', [(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)]); wall = plane('wall', [(-3, 0, -6), (3, 0, -6), (3, 0, 3), (-3, 0, 3)])
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam; cd.clip_start = .02
roots = {o.name: o for o in bpy.data.objects if o.type == 'EMPTY' and o.parent is None}; print('ROOTS', sorted(roots)); INST = []
def show(names):
    for o in INST: bpy.data.objects.remove(o)
    INST.clear()
    for n, r in roots.items():
        for c in r.children: c.hide_render = n not in names
def bloom(k): p = bpy.data.objects['petals'].data.shape_keys.key_blocks; p['closed'].value = k; p['mid'].value = 4 * k * (1 - k)
def put(n, x, y, s=1, rot=0., z=0):
    if n not in roots: return
    rt = bpy.data.objects.new('i', None); sc.collection.objects.link(rt); rt.location = (x, y, z); rt.scale = (s,) * 3; rt.rotation_euler.z = rot; INST.append(rt)
    for c in roots[n].children: q = c.copy(); q.parent = rt; q.matrix_parent_inverse.identity(); q.hide_render = False; sc.collection.objects.link(q); INST.append(q)
def shot(fn, pos, look, lens=50, size=None):
    cam.location = pos; cam.rotation_euler = (Vector(look) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler(); cd.lens = lens; sc.render.resolution_x, sc.render.resolution_y = size or (SZ, SZ); sc.render.filepath = OUT + fn + '.png'; bpy.ops.render.render(write_still=True)
ok = lambda fn, n=None: (not want or any(fn.startswith(x) for x in want)) and (n is None or n in roots)
wall.hide_render = True
for n, pos, look, ln in (('fern_a', (.6, -3.0, 1.2), (0, 0, .5), 42), ('fern_b', (.6, -2.9, 1.1), (0, 0, .5), 45), ('bush_a', (.5, -2.9, 1.1), (0, 0, .45), 50), ('lupine_a', (.3, -2.0, .8), (0, 0, .6), 45), ('lupine_b', (.3, -1.7, .7), (0, 0, .47), 45),
        ('whiteflower_a', (.2, -1.4, .8), (0, 0, .33), 45), ('grass_a', (.1, -1.1, .35), (0, 0, .25), 42), ('grass_b', (.1, -1.7, .5), (0, 0, .42), 42), ('broadleaf_a', (.2, -1.35, .7), (0, 0, .17), 42), ('mushroom_a', (.12, -.95, .30), (.01, 0, .17), 50), ('clover_a', (.1, -1.2, .6), (0, 0, .08), 45), ('mossclump_a', (.1, -1.0, .5), (0, 0, .08), 45), ('bluebell_a', (.2, -1.5, .6), (0, 0, .33), 45)):
    if ok(n, n): show([n]); shot(n, pos, look, ln)
for fn, n, pos, look, ln in (('close_fern', 'fern_a', (.35, -1.35, .95), (.05, -.35, .70), 50), ('close_fernb', 'fern_b', (.3, -.9, .75), (0, 0, .45), 45), ('close_bush', 'bush_a', (.3, -1.5, .8), (.05, -.4, .55), 50), ('close_lupine', 'lupine_a', (.1, -.75, .95), (0, 0, .82), 50), ('close_palm', 'lupine_a', (.35, -.7, .75), (.1, -.1, .3), 45), ('close_umbel', 'whiteflower_a', (.05, -.62, .75), (.02, 0, .52), 50),
        ('close_mush', 'mushroom_a', (.1, -.62, .10), (0, 0, .2), 45), ('close_bell', 'bluebell_a', (.15, -.65, .5), (.02, 0, .48), 45), ('close_broad', 'broadleaf_a', (.1, -.75, .5), (0, -.1, .15), 45), ('close_clover', 'clover_a', (0, -.65, .35), (0, 0, .1), 50), ('close_moss', 'mossclump_a', (0, -.55, .22), (0, 0, .12), 45)):
    if ok(fn, n): show([n]); shot(fn, pos, look, ln)
for k, t in ((0, 'open'), (.25, 'q25'), (.5, 'half'), (.75, 'q75'), (1, 'closed')):
    if ok('coneflower_' + t, 'coneflower'): show(['coneflower']); bloom(k); shot('coneflower_' + t, (.35, -1.75, 1.62), (0, 0, 1.28), 50, (SZ * 7 // 9,) * 2)
if 'coneflower' in roots: bloom(0)
for fn, pos, look, ln in (('coneflower_full', (.6, -3.1, 1.3), (0, 0, .8), 50), ('coneflower_top', (.2, -.75, 1.95), (0, 0, 1.45), 45), ('coneflower_side', (.1, -.95, 1.42), (0, 0, 1.36), 42), ('coneflower_under', (.4, -.9, .85), (0, 0, 1.22), 42), ('coneflower_leaf', (.7, -1.0, .75), (.1, -.05, .35), 42)):
    if ok(fn, 'coneflower'): show(['coneflower']); shot(fn, pos, look, ln)
if ok('grass_close', 'grass_b'): show(['grass_b']); shot('grass_close', (.1, -.8, .75), (.05, 0, .65), 42)
# LODs side by side, at the swap distances (14 and 34 units) seen through a long lens
for n in [r for r in roots if '_lod' not in r and r + '_lod1' in roots]:
    if not ok('lod_' + n): continue
    show([]); L = [x for x in (n, n + '_lod1', n + '_lod2') if x in roots]; r = max(max(abs(v) for v in c.bound_box[i][:2]) for c in roots[n].children for i in range(8)) * 1.7; r = max(r, .35); top = max(c.bound_box[i][2] for c in roots[n].children for i in range(8))
    hang = n.startswith(('ivy', 'mushroom_shelf')); ground.hide_render = hang; zc = -2.4 if n.startswith('ivy') else .1 if hang else top * .45
    for i, x in enumerate(L): put(x, (i - (len(L) - 1) / 2) * r * 1.25, 0)
    shot('lod_' + n, (0, -14, zc + (0 if hang else 2.5)), (0, 0, zc), 36 * 14 / (r * 1.25 * len(L) + .3) / (1.0 if not n.startswith('ivy') else 2.0), (1500, 1100 if n.startswith('ivy') else 560)); ground.hide_render = False
show([]); ground.hide_render = True; wall.hide_render = False
if ok('mushroom_shelf_a', 'mushroom_shelf_a'): show(['mushroom_shelf_a']); shot('mushroom_shelf_a', (.5, -1.5, .5), (.03, 0, .12), 50); shot('mushroom_shelf_under', (.3, -1.0, -.25), (.0, 0, .1), 45)
wall.location = (0, .5, 0)
if ok('ivy_a', 'ivy_a'): show(['ivy_a']); shot('ivy_a', (1.2, -6.8, -2.2), (0, 0, -2.5), 42, (SZ * 7 // 9, SZ))
if ok('ivy_close', 'ivy_a'): show(['ivy_a']); shot('ivy_close', (.3, -1.5, -1.6), (0, 0, -1.75), 42)
wall.hide_render = True; ground.hide_render = False
if ok('group'):                                   # mixed bed
    show([]); R = random.Random(4); bloom(0); rnd = lambda: R.uniform(0, 6.28)
    for i in range(330): put(R.choice(['grass_a', 'grass_a', 'grass_b']), R.uniform(-4, 4), R.uniform(-1.6, 6), R.uniform(.6, 1.05), rnd())
    for x, y in ((-1.5, 1.4), (-1.9, 2.1), (-1.1, 2.0), (-2.6, 1.6), (-.6, 2.7), (1.9, 2.8), (2.3, 2.5)): put(R.choice(['lupine_a', 'lupine_b']), x, y, R.uniform(.9, 1.15), rnd()); put(R.choice(['lupine_a', 'lupine_b']), x + .3, y + .25, R.uniform(.8, 1.1), rnd())
    for x, y in ((-2.4, .5), (-3.2, 2.8), (3.3, 2.2), (.4, 4.2)): put('bush_a', x, y, R.uniform(.9, 1.2), rnd())
    for n, x, y in (('fern_a', 1.7, 1.0), ('fern_b', 2.7, .9), ('fern_a', -.2, 3.4), ('fern_b', -1.2, .5), ('fern_a', 2.6, 3.6)): put(n, x, y, 1, rnd())
    for i in range(13): put('whiteflower_a', R.uniform(-1.3, 1.1), R.uniform(-.7, 1.2), R.uniform(.7, 1), rnd())
    for i in range(9): put('broadleaf_a', R.uniform(-2.5, 2.5), R.uniform(-.8, 1.8), R.uniform(.7, 1), rnd())
    for i in range(10): put('clover_a', R.uniform(-2, 2), R.uniform(-1.6, .4), R.uniform(.8, 1.1), rnd()); put('bluebell_a', R.uniform(-.9, 2.2), R.uniform(-.6, 1.6), R.uniform(.7, 1), rnd())
    put('mossclump_a', .55, -1.1, 1); put('mossclump_a', -.7, -1.2, .8, 2); put('mushroom_a', 1.0, -.6, 1.1); put('coneflower', .45, .9); put('coneflower', 1.1, 2.4, 1, 2)
    shot('group', (.1, -3.3, 1.25), (.05, 1, .70), 34, (1700, 1000))
