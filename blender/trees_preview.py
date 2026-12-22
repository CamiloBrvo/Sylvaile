"""Re-imports trees.glb, verifies it against the contract, renders previews to docs/renders/trees_*.png
  Blender -b --factory-startup -P blender/trees_preview.py -- [glb=path] [shots=name,name] [res=1100]"""
import bpy, os, sys, math, json, struct
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = dict(a.split('=', 1) for a in (sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []) if '=' in a)
glb = A.get('glb', ROOT + '/public/models/trees.glb'); RES = int(A.get('res', 1100))
BUD = dict(tree_giant_a=16000, tree_giant_b=16000, tree_giant_c=16000, tree_mid_a=8000, tree_mid_b=8000, sapling_a=2000, pine_a=4000, pine_b=4000, stump_a=3000, log_a=3000, log_b=3000, root_arch_a=3000)
d = open(glb, 'rb').read(); js = json.loads(d[20:20 + struct.unpack('<I', d[12:16])[0]])
acc = js['accessors']; roots = [js['nodes'][i] for i in js['scenes'][0]['nodes']]
print(f'== {len(d) / 1e6:.2f} MB  missing: {sorted(set(BUD) - {r["name"] for r in roots})}  extra: {sorted({r["name"] for r in roots} - set(BUD))}')
for r in roots:
    t = 0; info = []; lo, hi = [9e9] * 3, [-9e9] * 3; tr = [k for k in ('translation', 'rotation', 'scale', 'matrix') if k in r]
    for c in r.get('children', []):
        n = js['nodes'][c]; tr += [k for k in ('translation', 'rotation', 'scale', 'matrix') if k in n]
        for p in js['meshes'][n['mesh']]['primitives']:
            k = acc[p['indices']]['count'] // 3; t += k; a = acc[p['attributes']['POSITION']]
            lo = [min(x, y) for x, y in zip(lo, a['min'])]; hi = [max(x, y) for x, y in zip(hi, a['max'])]
            m = js['materials'][p['material']]; info.append(f"{n['name']}[{m['name']},{m.get('alphaMode', 'OPAQUE')},{k}t,{a['count']}v,{'/'.join(p['attributes'])}]")
    print(f"{r['name']}: {t}/{BUD.get(r['name'])}{' OVER' if t > BUD.get(r['name'], 0) else ''} size {[round(h - l, 1) for l, h in zip(lo, hi)]} ymin {lo[1]:.2f} xf={tr}\n    " + '\n    '.join(info))
print('images', [(i.get('name'), i.get('mimeType'), js['bufferViews'][i['bufferView']]['byteLength'] // 1024) for i in js['images']])
if A.get('shots') == 'none': sys.exit()

for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene; R = {o.name: o for o in bpy.data.objects if not o.parent}
FOG = (.42, .58, .60)
def patch(m):
    nt = m.node_tree; T = [n for n in nt.nodes if n.type == 'TEX_IMAGE']; col = [n for n in T if n.image.colorspace_settings.name == 'sRGB'][0].image
    nrm = ([n for n in T if n.image.colorspace_settings.name != 'sRGB'] or [None])[0]; nrm = nrm.image if nrm else None; nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new; t = N('ShaderNodeTexImage'); t.image = col; vc = N('ShaderNodeVertexColor'); vc.layer_name = 'Color'
    mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1; L(t.outputs[0], mx.inputs[6]); L(vc.outputs[0], mx.inputs[7]); c = mx.outputs[2]
    b = N('ShaderNodeBsdfPrincipled'); L(c, b.inputs['Base Color']); b.inputs['Roughness'].default_value = .8; sh = b.outputs[0]
    if nrm:
        i = N('ShaderNodeTexImage'); i.image = nrm; nm = N('ShaderNodeNormalMap'); L(i.outputs[0], nm.inputs['Color']); L(nm.outputs[0], b.inputs['Normal'])
    if m.name.startswith('leaf'):
        tl = N('ShaderNodeBsdfTranslucent'); L(c, tl.inputs[0]); a = N('ShaderNodeMixShader'); a.inputs[0].default_value = .35; L(sh, a.inputs[1]); L(tl.outputs[0], a.inputs[2])
        g = N('ShaderNodeMath'); g.operation = 'GREATER_THAN'; g.inputs[1].default_value = .4; L(t.outputs[1], g.inputs[0])
        tp = N('ShaderNodeBsdfTransparent'); q = N('ShaderNodeMixShader'); L(g.outputs[0], q.inputs[0]); L(tp.outputs[0], q.inputs[1]); L(a.outputs[0], q.inputs[2]); sh = q.outputs[0]
    fog(nt, sh)
def fog(nt, sh):
    N, L = nt.nodes.new, nt.links.new; cd = N('ShaderNodeCameraData'); mr = N('ShaderNodeMapRange'); mr.inputs[1].default_value = 25; mr.inputs[2].default_value = 170; mr.inputs[4].default_value = .8; L(cd.outputs[2], mr.inputs[0])
    e = N('ShaderNodeEmission'); e.inputs[0].default_value = (*FOG, 1); e.inputs[1].default_value = .8; f = N('ShaderNodeMixShader'); L(mr.outputs[0], f.inputs[0]); L(sh, f.inputs[1]); L(e.outputs[0], f.inputs[2])
    if any(n.type == 'BSDF_TRANSPARENT' for n in nt.nodes):   # keep cut-out texels clear of fog
        q = [n for n in nt.nodes if n.type == 'MIX_SHADER' and n.inputs[1].is_linked and n.inputs[1].links[0].from_node.type == 'BSDF_TRANSPARENT'][0]
        s2 = q.inputs[2].links[0].from_socket; L(s2, f.inputs[1]); L(f.outputs[0], q.inputs[2]); f = q
    o = N('ShaderNodeOutputMaterial'); L(f.outputs[0], o.inputs[0])
for m in bpy.data.materials:
    if m.node_tree and any(n.type == 'TEX_IMAGE' for n in m.node_tree.nodes): patch(m)
g = bpy.data.materials.new('ground'); g.use_nodes = True; g.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.045, .075, .025, 1); g.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1
fog(g.node_tree, g.node_tree.nodes['Principled BSDF'].outputs[0])
bpy.ops.mesh.primitive_plane_add(size=600); gp = bpy.context.object; gp.data.materials.append(g)
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 5; sun.data.color = (1, .86, .66); sun.data.angle = .02; sun.rotation_euler = (math.radians(48), 0, math.radians(38)); sc.collection.objects.link(sun)
w = bpy.data.worlds.new('w'); w.use_nodes = True; sc.world = w; w.node_tree.nodes['Background'].inputs[0].default_value = (*FOG, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .8
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
sc.render.engine = 'BLENDER_EEVEE'; sc.eevee.taa_render_samples = 32; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
sc.render.image_settings.file_format = 'PNG'
def show(places):
    for n, o in R.items(): 
        v = n in places
        for x in [o] + list(o.children): x.hide_render = not v
        if v: x, y, rot = places[n]; o.location = (x, y, 0); o.rotation_mode = 'XYZ'; o.rotation_euler = (0, 0, rot)
def shot(name, loc, tgt, lens=35, res=(RES, RES)):
    cam.location = loc; cam.data.lens = lens; cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); cam.data.clip_start = .05
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.filepath = f'{ROOT}/docs/renders/trees_{name}.png'; bpy.ops.render.render(write_still=True)
Z = (0, 0, 0)
def one(n, d, h, th, lens=35): return lambda: (show({n: Z}), shot(n, (d * .35, -d, h), (0, 0, th), lens))
SH = {n: one(n, 31, 5, 9.6) for n in ('tree_giant_a', 'tree_giant_b', 'tree_giant_c', 'pine_a')}
SH |= dict(tree_mid_a=one('tree_mid_a', 19, 3, 6), tree_mid_b=one('tree_mid_b', 17, 3, 5.2), sapling_a=one('sapling_a', 8, 1.6, 2.6), pine_b=one('pine_b', 25, 4, 8),
    stump_a=one('stump_a', 8.5, 4, 1.2), log_a=lambda: (show({'log_a': Z}), shot('log_a', (-8.5, -6.5, 3.2), (-.6, 0, .6))), log_b=lambda: (show({'log_b': Z}), shot('log_b', (-5, -6, 2.6), (0, 0, .5))), root_arch_a=one('root_arch_a', 10, 2.2, 1.5))
SH['close_trunk'] = lambda: (show({'tree_giant_a': Z}), shot('close_trunk', (1.4, -4.0, 3.0), (.1, 0, 3.4), 32))
SH['close_root'] = lambda: (show({'tree_giant_b': Z}), shot('close_root', (3.0, -6.2, 1.0), (.2, 0, 1.8), 28))
SH['close_leaves'] = lambda: (show({'tree_giant_a': Z}), shot('close_leaves', (3, -14, 13), (0, -2, 13.5), 35))
SH['under'] = lambda: (show({'tree_giant_a': Z}), shot('under', (4, -8, 1.2), (0, 0, 9), 22))
SH['close_pine'] = lambda: (show({'pine_b': Z}), shot('close_pine', (3, -9, 6), (0, 0, 7), 32))
SH['group'] = lambda: (show(dict(tree_giant_a=(-7, 4, .5), tree_giant_b=(12, 12, 2), tree_giant_c=(1, 27, 1), tree_mid_a=(-17, 14, 0), tree_mid_b=(6, 3, 1), sapling_a=(-1.5, -2, 0), pine_a=(-12, 34, 0), pine_b=(20, 28, 0), stump_a=(-3.5, -7, .6), log_a=(8.5, -5, -.5), log_b=(-10, -7, .9), root_arch_a=(1.5, 11, .3))), shot('group', (0, -23, 3.2), (0, 6, 6.4), 26, (1600, 900)))
for n in (A['shots'].split(',') if 'shots' in A else SH): SH[n]()
