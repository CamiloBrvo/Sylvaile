"""Preview renders of trees.glb (neutral sun + sky) to docs/renders/trees_<shot>.png
  Blender -b --factory-startup -P blender/trees_preview.py -- [glb=path] [shots=name,name] [res=1100] [out=dir]
Shots: every asset name, close_* (camera 1.5-2 units away), lod_<asset> (LOD0 | lod1 | lod2 side by side at the distance where each takes over), group."""
import bpy, os, sys, math
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = dict(a.split('=', 1) for a in (sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []) if '=' in a)
glb = A.get('glb', ROOT + '/public/models/trees.glb'); RES = int(A.get('res', 1100)); OUT = A.get('out', ROOT + '/docs/renders')
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene; R = {o.name: o for o in bpy.data.objects if not o.parent}
def patch(m):       # multiply by COLOR_0, add leaf translucency
    nt = m.node_tree; L = nt.links.new; N = nt.nodes.new; b = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]; c = b.inputs['Base Color'].links[0].from_socket if b.inputs['Base Color'].is_linked else None
    if c is None or c.node.type == 'MIX': return
    v = N('ShaderNodeVertexColor'); v.layer_name = 'Color'; mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1; L(c, mx.inputs[6]); L(v.outputs[0], mx.inputs[7]); L(mx.outputs[2], b.inputs['Base Color'])
    b.inputs['Specular IOR Level'].default_value = .3
    if m.name.startswith('leaf'):
        o = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]; sh = o.inputs[0].links[0].from_socket; t = N('ShaderNodeBsdfTranslucent'); L(mx.outputs[2], t.inputs[0]); a = c.node.outputs[1]; g = N('ShaderNodeMath'); g.operation = 'GREATER_THAN'; g.inputs[1].default_value = .42; L(a, g.inputs[0])
        for l in list(b.inputs['Alpha'].links): nt.links.remove(l)
        b.inputs['Alpha'].default_value = 1; m1 = N('ShaderNodeMixShader'); m1.inputs[0].default_value = .35; L(b.outputs[0], m1.inputs[1]); L(t.outputs[0], m1.inputs[2]); tp = N('ShaderNodeBsdfTransparent'); m2 = N('ShaderNodeMixShader'); L(g.outputs[0], m2.inputs[0]); L(tp.outputs[0], m2.inputs[1]); L(m1.outputs[0], m2.inputs[2]); L(m2.outputs[0], o.inputs[0])
for m in bpy.data.materials:
    if m.node_tree and any(n.type == 'TEX_IMAGE' for n in m.node_tree.nodes): patch(m)
g = bpy.data.materials.new('ground'); g.use_nodes = True; gb = g.node_tree.nodes['Principled BSDF']; gb.inputs['Base Color'].default_value = (.09, .10, .06, 1); gb.inputs['Roughness'].default_value = 1
bpy.ops.mesh.primitive_plane_add(size=900); bpy.context.object.data.materials.append(g)
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 3.6; sun.data.color = (1, .96, .90); sun.data.angle = .02; sun.rotation_euler = (math.radians(46), 0, math.radians(-42)); sc.collection.objects.link(sun)
w = bpy.data.worlds.new('w'); w.use_nodes = True; sc.world = w; w.node_tree.nodes['Background'].inputs[0].default_value = (.60, .72, .86, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .75
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
sc.render.engine = 'BLENDER_EEVEE'; sc.eevee.taa_render_samples = int(A.get('spp', 32)); sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.render.image_settings.file_format = 'PNG'
def show(places):
    for n, o in R.items():
        v = n in places
        for x in [o] + list(o.children): x.hide_render = not v
        if v: x, y, rot = places[n]; o.location = (x, y, 0); o.rotation_mode = 'XYZ'; o.rotation_euler = (0, 0, rot)
def shot(name, loc, tgt, lens=35, res=(RES, RES)):
    cam.location = loc; cam.data.lens = lens; cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); cam.data.clip_start = .03; cam.data.clip_end = 900
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.filepath = f'{OUT}/trees_{name}.png'; bpy.ops.render.render(write_still=True)
Z = (0, 0, 0)
def one(n, d, h, th, lens=35, k=.35): return lambda: (show({n: Z}), shot(n, (d * k, -d, h), (0, 0, th), lens))
SH = {n: one(n, 31, 5, 9.6) for n in ('tree_giant_a', 'tree_giant_b', 'tree_giant_c', 'pine_a')}
SH |= dict(tree_mid_a=one('tree_mid_a', 19, 3, 6), tree_mid_b=one('tree_mid_b', 17, 3, 5.2), sapling_a=one('sapling_a', 8, 1.6, 2.6), pine_b=one('pine_b', 25, 4, 8), stump_a=one('stump_a', 6.5, 3.6, .9), root_arch_a=one('root_arch_a', 10, 2.2, 1.5),
    log_a=lambda: (show({'log_a': Z}), shot('log_a', (-7.5, -5.5, 2.8), (-.8, 0, .6))), log_b=lambda: (show({'log_b': Z}), shot('log_b', (5, -5, 2.4), (0, 0, .5))), twigs_a=one('twigs_a', 1.7, 1.3, 0), leaflitter_a=one('leaflitter_a', 1.8, 1.4, 0))
def close(name, asset, side, az, z, dist=1.8, r0=6., lens=30, up=.15):
    """camera `dist` units from the first wood surface met at height z, azimuth az (degrees, 0 = +x, -90 = towards the viewer)"""
    def f():
        show({asset: Z}); bpy.context.view_layer.update(); d = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0)); best = r0
        for o in R[asset].children:
            if not o.name.split('.')[0].endswith(('bark', 'wood', 'rings')): continue
            h = o.ray_cast(d * r0 + Vector((side, 0, z)), -d)
            if h[0]: best = min(best, (d * r0 + Vector((side, 0, z)) - h[1]).length)
        p = d * (r0 - best) + Vector((side, 0, z)); shot(name, p + d * dist * .94 + Vector((-d.y, d.x, 0)) * dist * .3 + Vector((0, 0, up)), p, lens)
    return f
SH |= dict(close_giant_a=close('close_giant_a', 'tree_giant_a', 0, -70, 2.2), close_giant_a2=close('close_giant_a2', 'tree_giant_a', 0, -120, 3.4, 2.), close_giant_b=close('close_giant_b', 'tree_giant_b', 0, -60, 1.6, 2.), close_giant_c=close('close_giant_c', 'tree_giant_c', 0, -80, 2.8, 2.),
    close_hollow=close('close_hollow', 'tree_giant_a', 0, math.degrees(5.0), 2.5, 2.2), close_mid=close('close_mid', 'tree_mid_a', 0, -80, 1.7, 1.6), close_mid_b=close('close_mid_b', 'tree_mid_b', 0, -60, 1.2, 1.6), close_pine=close('close_pine', 'pine_a', 0, -80, 2., 1.5),
    close_root=lambda: (show({'tree_giant_b': Z}), shot('close_root', (3.0, -6.2, 1.0), (.2, 0, 1.6), 28)), close_leaves=lambda: (show({'tree_mid_b': Z}), shot('close_leaves', (2.2, -7.2, 7.2), (.6, -3.0, 7.4), 32)), close_leaves2=lambda: (show({'tree_giant_a': Z}), shot('close_leaves2', (3, -14, 12), (0, -4, 13.2), 35)),
    under=lambda: (show({'tree_giant_a': Z}), shot('under', (4, -8, 1.2), (0, 0, 9), 22)), close_needles=lambda: (show({'pine_b': Z}), shot('close_needles', (1.6, -6.2, 6.4), (.2, 0, 6.6), 32)), close_stump=lambda: (show({'stump_a': Z}), shot('close_stump', (1.6, -2.6, 2.5), (0, 0, 1.1), 28)),
    close_log=lambda: (show({'log_a': Z}), shot('close_log', (-6.2, -1.5, 1.5), (-4.0, .1, .75), 28)), close_log2=lambda: (show({'log_a': Z}), shot('close_log2', (1.8, -2.6, 1.6), (.6, 0, .8), 28)), close_logb=lambda: (show({'log_b': Z}), shot('close_logb', (4.6, -1.5, 1.3), (2.4, 0, .5), 28)), close_arch=lambda: (show({'root_arch_a': Z}), shot('close_arch', (1.0, -2.6, 2.3), (-.4, 0, 2.7), 28)))
SH['close_trunk'] = SH['close_giant_a2'] = close('close_trunk', 'tree_giant_a', 0, -40, 3.0, 2.)
SH['group'] = lambda: (show(dict(tree_giant_a=(-7, 4, .5), tree_giant_b=(12, 12, 2), tree_giant_c=(1, 27, 1), tree_mid_a=(-17, 14, 0), tree_mid_b=(6, 3, 1), sapling_a=(-1.5, -2, 0), pine_a=(-12, 34, 0), pine_b=(20, 28, 0), stump_a=(-3.5, -7, .6), log_a=(8.5, -5, -.5), log_b=(-10, -7, .9), root_arch_a=(1.5, 11, .3), twigs_a=(1.2, -12, 0), leaflitter_a=(-.6, -13, 0))), shot('group', (0, -23, 3.2), (0, 6, 6.4), 26, (1600, 900)))
def lod(n, dist, w):    # each pair is seen at its switch distance
    ids = [n] + [f'{n}_lod{i}' for i in (1, 2) if f'{n}_lod{i}' in R]
    def f():
        h = dict(tree_giant_a=10.4, tree_mid_b=5.8, pine_a=11.5, sapling_a=3.2, root_arch_a=2, log_a=1.2, stump_a=1.6).get(n, .2); show({k: ((i - (len(ids) - 1) / 2) * w, 0, 0) for i, k in enumerate(ids)}); shot('lod_' + n, (0, -dist, h * .6 + .08 * dist), (0, 0, h), 34 * dist / (w * len(ids)), (1800, 1000 if n[:4] in ('tree', 'pine', 'sapl') else 600))
    return f
for n, (d, w) in dict(tree_giant_a=(45, 19), tree_mid_b=(30, 11), pine_a=(40, 11), stump_a=(14, 8), log_a=(16, 10), root_arch_a=(16, 13), sapling_a=(20, 4), twigs_a=(8, 2.4), leaflitter_a=(8, 2.4)).items(): SH['lod_' + n] = lod(n, d, w)
for n in (A['shots'].split(',') if 'shots' in A else SH): SH[n]()
