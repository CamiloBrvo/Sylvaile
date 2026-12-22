"""Re-imports flowers.glb and renders neutral previews to docs/renders/flowers_*.png
args after --: shot name prefixes (default all), glb=path out=prefix size=N spp=N"""
import bpy, os, sys, math, random
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
kw = dict(a.split('=', 1) for a in argv if '=' in a); want = [a for a in argv if '=' not in a]; OUT = kw.get('out', os.path.join(ROOT, 'docs/renders/flowers_')); SZ = int(kw.get('size', 900))
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=kw.get('glb', os.path.join(ROOT, 'public/models/flowers.glb')))
import addon_utils; addon_utils.enable('cycles')
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.samples = int(kw.get('spp', 32)); cy.use_denoising = True; cy.transparent_max_bounces = 24; cy.max_bounces = 5
try: p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'METAL'; p.get_devices(); [setattr(d, 'use', True) for d in p.devices]; cy.device = 'GPU'
except Exception as e: print('CPU', e)
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .25
vcn = {m.name: o.data.color_attributes[0].name for o in bpy.data.objects if o.type == 'MESH' and o.data.color_attributes for m in o.data.materials}; print('VC', vcn)
for m in list(bpy.data.materials):                      # texture x COLOR_0, alpha cut at .42 like the engine, a little translucency
    if m.name not in vcn: continue
    N, L = m.node_tree.nodes, m.node_tree.links; b = next(n for n in N if n.type == 'BSDF_PRINCIPLED'); o = next(n for n in N if n.type == 'OUTPUT_MATERIAL'); im = next(n for n in N if n.type == 'TEX_IMAGE')
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = vcn[m.name]; x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1; L.new(im.outputs[0], x.inputs[6]); L.new(vc.outputs[0], x.inputs[7]); c = x.outputs[2]
    L.new(c, b.inputs['Base Color']); b.inputs['Roughness'].default_value = .62; b.inputs['Specular IOR Level'].default_value = .25; b.inputs['Emission Strength'].default_value = 0
    for l in list(b.inputs['Alpha'].links): L.remove(l)
    b.inputs['Alpha'].default_value = 1; s = b
    if not m.name.startswith(('glow', 'plant_stem')): t = N.new('ShaderNodeBsdfTranslucent'); L.new(c, t.inputs[0]); mx = N.new('ShaderNodeMixShader'); mx.inputs[0].default_value = .25; L.new(b.outputs[0], mx.inputs[1]); L.new(t.outputs[0], mx.inputs[2]); s = mx
    if m.name.startswith('leaf'): tr = N.new('ShaderNodeBsdfTransparent'); g = N.new('ShaderNodeMath'); g.operation = 'GREATER_THAN'; g.inputs[1].default_value = .42; L.new(im.outputs[1], g.inputs[0]); m2 = N.new('ShaderNodeMixShader'); L.new(g.outputs[0], m2.inputs[0]); L.new(tr.outputs[0], m2.inputs[1]); L.new(s.outputs[0], m2.inputs[2]); s = m2
    L.new(s.outputs[0], o.inputs[0])
w = bpy.data.worlds.new('w'); sc.world = w; w.node_tree.nodes['Background'].inputs[0].default_value = (.42, .52, .60, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .8
sd = bpy.data.lights.new('sun', 'SUN'); sd.energy = 3.4; sd.angle = .03; sd.color = (1, .95, .86); so = bpy.data.objects.new('sun', sd); so.rotation_euler = (.75, .25, .6); sc.collection.objects.link(so)
def plane(nm, z, col, rough): gm = bpy.data.materials.new(nm); gb = next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'); gb.inputs['Base Color'].default_value = (*col, 1); gb.inputs['Roughness'].default_value = rough; me = bpy.data.meshes.new(nm); me.from_pydata([(-40, -40, z), (40, -40, z), (40, 40, z), (-40, 40, z)], [], [(0, 1, 2, 3)]); me.materials.append(gm); o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); return o
ground = plane('ground', 0, (.05, .048, .035), 1); water = plane('water', 0, (.012, .028, .026), .08)
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam; cd.clip_start = .02
roots = {o.name: o for o in bpy.data.objects if o.type == 'EMPTY' and o.parent is None}; INST = []; [setattr(c, 'hide_render', True) for r in roots.values() for c in r.children]
def clear():
    for o in INST: bpy.data.objects.remove(o)
    INST.clear()
def put(n, x=0, y=0, s=1, rot=0., z=0, k=0.):
    if n not in roots: return
    rt = bpy.data.objects.new('i', None); sc.collection.objects.link(rt); rt.location = (x, y, z); rt.scale = (s,) * 3; rt.rotation_euler.z = rot; INST.append(rt)
    for c in roots[n].children:
        q = c.copy(); q.parent = rt; q.matrix_parent_inverse.identity(); q.hide_render = False; sc.collection.objects.link(q); INST.append(q)
        if c.data.shape_keys:
            if k: q.data = c.data.copy()
            b = q.data.shape_keys.key_blocks; b['closed'].value = k; b['mid'].value = 4 * k * (1 - k)
def shot(fn, pos, look, lens=50, size=None, wet=False):
    ground.hide_render = wet; water.hide_render = not wet; cam.location = pos; cam.rotation_euler = (Vector(look) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler(); cd.lens = lens; sc.render.resolution_x, sc.render.resolution_y = size or (SZ, SZ); sc.render.filepath = OUT + fn + '.png'; bpy.ops.render.render(write_still=True)
ok = lambda fn, n=None: (not want or any(fn.startswith(x) for x in want)) and (n is None or n in roots)
for n, dx, full, seq, close in (('poppy', 1.25, ((.5, -2.6, 1.5), (0, 0, .78)), ((0, -5.2, 2.0), (0, 0, 1.22)), ((.12, -.95, 1.75), (0, 0, 1.27))), ('sunflower', 1.75, ((.6, -4.4, 2.3), (0, 0, 1.25)), ((0, -7.2, 3.1), (0, 0, 2.25)), ((.15, -1.15, 2.95), (0, 0, 2.27))), ('waterlily', 1.75, ((.3, -2.6, 1.3), (0, 0, .1)), ((0, -7.2, 1.7), (0, 0, .22)), ((.1, -1.15, .72), (0, 0, .22)))):
    wet = n == 'waterlily'
    if ok(n + '_full', n): clear(); put(n); shot(n + '_full', *full, 46, None, wet)
    if ok(n + '_seq', n):
        clear(); [put(n, (i - 2) * dx, 0, 1, 0, 0, k) for i, k in enumerate((1, .75, .5, .25, 0))]; shot(n + '_seq', *seq, 36 * math.dist(*seq) / (5.2 * dx), (1800, 520), wet)
    if ok(n + '_close', n): clear(); put(n); shot(n + '_close', *close, 44, None, wet)
    if ok(n + '_top', n): clear(); put(n); p = close[1]; shot(n + '_top', (.05, -.30, p[2] + 1.15), p, 40, None, wet)
    if ok(n + '_under', n) and not wet: clear(); put(n); p = close[1]; shot(n + '_under', (.45, -1.0, p[2] - .55), (0, 0, p[2] - .08), 40, None, wet)
    for k, t in ((1, 'bud'), (.5, 'half')):
        if ok(n + '_' + t, n): clear(); put(n, k=k); p = close[1]; shot(n + '_' + t, (.15, -1.25, p[2] + .35), (0, 0, p[2] + .06), 46, None, wet)
if ok('sunflower_leaf', 'sunflower'): clear(); put('sunflower'); shot('sunflower_leaf', (.75, -1.35, 1.55), (.1, 0, 1.05), 42)
if ok('sunflower_plan', 'sunflower'): clear(); put('sunflower'); [setattr(o, 'hide_render', not o.name.startswith('stem')) for o in INST if o.type == 'MESH']; shot('sunflower_plan', (.3, -.6, 3.6), (0, 0, 1.0), 40)
if ok('poppy_leaf', 'poppy'): clear(); put('poppy'); shot('poppy_leaf', (.4, -1.2, .75), (0, 0, .3), 42)
for n, pos, look, c0, c1 in (('foxglove_a', (.3, -2.6, 1.2), (0, 0, .72), (.15, -.85, 1.0), (0, 0, .92)), ('daisy_a', (.2, -1.4, .85), (0, 0, .28), (.05, -.62, .82), (0, -.05, .48)), ('poppywild_a', (.2, -1.5, .9), (0, 0, .34), (.05, -.68, .92), (0, -.02, .58)), ('forgetmenot_a', (.1, -1.15, .75), (0, 0, .12), (.05, -.48, .55), (0, -.06, .22)), ('lilypad_a', (.2, -2.3, 1.3), (.1, .1, 0), (.1, -.9, .5), (0, -.1, .02))):
    wet = n == 'lilypad_a'
    if ok(n, n): clear(); put(n); shot(n, pos, look, 46, None, wet)
    if ok('close_' + n, n): clear(); put(n); shot('close_' + n, c0, c1, 46, None, wet)
    if ok('lod_' + n, n):       # LOD0 | lod1 at 14 units, then lod1 | lod2 at 34 units: same pixel size as in the game (1080p, 60 deg), zoomed x3
        top = max(v[2] for c in roots[n].children for v in c.bound_box); W = max(abs(v[0]) for c in roots[n].children for v in c.bound_box) * 2.2; clear(); L = [x for x in (n, n + '_lod1', n + '_lod2') if x in roots]; [put(x, (i - (len(L) - 1) / 2) * W) for i, x in enumerate(L)]
        shot('lod_' + n, (0, -14, 3.2), (0, 0, top * .45), 36 * 14 / (W * len(L) + .1), (1400, 560), wet); tot = 934 * W * len(L)
        for t, d in (('d14', 14), ('d34', 34)): shot(f'lod_{n}_{t}', (0, -d, 1.7 + d * .1), (0, 0, top * .45), 36 * d / (W * len(L) + .1), (max(32, int(tot / d)), max(20, int(tot / d * .4))), wet)
if ok('group'):
    clear(); R = random.Random(4); rn = lambda: R.uniform(0, 6.28)
    for n, x, y, s in (('foxglove_a', -1.35, .9, 1), ('foxglove_a', -.75, 1.6, 1.1), ('foxglove_a', 1.9, 1.7, 1.05), ('foxglove_a', -2.2, 1.7, .95), ('sunflower', 1.15, 1.0, 1), ('poppy', -.15, .35, 1)): put(n, x, y, s, R.uniform(-.5, .5))
    for i in range(12): put('poppywild_a', R.uniform(-1.8, 2.2), R.uniform(-.6, 2.2), R.uniform(.8, 1.1), rn())
    for i in range(13): put('daisy_a', R.uniform(-1.9, 1.9), R.uniform(-1.0, 1.6), R.uniform(.8, 1.1), rn())
    for i in range(26): put('forgetmenot_a', R.uniform(-1.9, 2.0), R.uniform(-1.25, 1.5), R.uniform(.8, 1.1), rn())
    shot('group', (.1, -3.1, 1.75), (.0, .6, .82), 32, (1700, 1000))
if ok('pond'):
    clear(); put('waterlily'); put('waterlily', 1.75, .9, .9, 2, 0, 1); put('waterlily', -1.7, 1.2, .95, 4, 0, .45); put('lilypad_a', -1.4, -.3, 1, 1); put('lilypad_a', 1.5, -.6, .9, 3); put('lilypad_a', .4, 2.2, 1.1, 5); shot('pond', (.1, -3.0, 1.35), (0, .4, .12), 34, (1700, 900), True)
