"""Previews and checks from the exported GLB (fox, rabbit).
Blender -b --factory-startup -P blender/fox_render.py -- fox still|face|clip:<name>[:frames]|check"""
import bpy, bmesh, sys, os, math, json, struct
import numpy as np
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); A = sys.argv[sys.argv.index('--') + 1:]; name = A[0]; modes = A[1:]
path = os.path.join(ROOT, 'public', 'models', name + '.glb'); R = os.path.join(ROOT, 'docs', 'renders')
SC = dict(fox=(V := 1., .55, -.12, 2.75), rabbit=(1., .30, 0., 1.35))[name]; _, CY, CZ, SPAN = SC
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.context.scene.render.fps = 30; bpy.ops.import_scene.gltf(filepath=path); sc = bpy.context.scene; sc.render.fps = 30
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); mesh = next(o for o in bpy.data.objects if o.type == 'MESH' and o.find_armature())
acts = {a.name.split('_' + name)[0]: a for a in bpy.data.actions}


def shells(n=20, dens=42):
    """rough stand-in for the game's fur shader: n displaced copies with strands cut by a 3D cell pattern on the root position"""
    me = mesh.data; k = dict(fox=.11, rabbit=.06)[name]; co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3); no = np.empty(len(me.vertices) * 3); me.vertex_normals.foreach_get('vector', no); no = no.reshape(-1, 3)
    cn = np.array([d.vector[:] for d in me.corner_normals]); li = np.array([l.vertex_index for l in me.loops]); no[li] = cn; fu = np.empty(len(co)); me.attributes['_FUR'].data.foreach_get('value', fu); m = bpy.data.materials.new('shell'); m.use_nodes = True; nt = m.node_tree; src = next(x for x in me.materials if x.name.startswith('fur')); tex = next(q for q in src.node_tree.nodes if q.type == 'TEX_IMAGE').image
    N = nt.nodes; L = nt.links; b = N['Principled BSDF']; b.inputs['Roughness'].default_value = .9; b.inputs['Specular IOR Level'].default_value = .15; t = N.new('ShaderNodeTexImage'); t.image = tex; vc = N.new('ShaderNodeVertexColor'); vc.layer_name = me.color_attributes[0].name; root = N.new('ShaderNodeAttribute'); root.attribute_name = 'root'; h = N.new('ShaderNodeAttribute'); h.attribute_name = 'h'
    vo = N.new('ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = dens * (1 if name == 'fox' else 1.6); L.new(root.outputs['Vector'], vo.inputs['Vector']); sp = N.new('ShaderNodeSeparateColor'); L.new(vo.outputs['Color'], sp.inputs[0])
    def ma(op, a, b_): q = N.new('ShaderNodeMath'); q.operation = op; [L.new(v, q.inputs[i]) if hasattr(v, 'links') else setattr(q.inputs[i], 'default_value', v) for i, v in enumerate((a, b_))]; return q.outputs[0]
    hh = ma('DIVIDE', h.outputs['Fac'], ma('ADD', ma('MULTIPLY', sp.outputs[0], .75), .4)); L.new(ma('LESS_THAN', vo.outputs['Distance'], ma('MULTIPLY', ma('SUBTRACT', 1., hh), .62)), b.inputs['Alpha'])
    mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1; L.new(t.outputs[0], mx.inputs[6]); L.new(vc.outputs[0], mx.inputs[7]); m2 = N.new('ShaderNodeMix'); m2.data_type = 'RGBA'; m2.blend_type = 'MULTIPLY'; m2.inputs[0].default_value = 1; L.new(mx.outputs[2], m2.inputs[6]); L.new(ma('ADD', ma('MULTIPLY', h.outputs['Fac'], .8), .42), m2.inputs[7]); L.new(m2.outputs[2], b.inputs['Base Color']); m.surface_render_method = 'DITHERED'
    comb = np.array([0, .75, -.45]) if name == 'fox' else np.array([0, .6, -.5]); fl = comb - no * (no @ comb)[:, None]
    for i in range(1, n + 1):
        q = i / n; o = mesh.copy(); d = me.copy(); o.data = d; sc.collection.objects.link(o); nc = co + (no * (q - .25 * q * q) + fl * q * q * .8)[:] * (fu * k)[:, None]
        d.vertices.foreach_set('co', nc.ravel()); d.attributes.new('root', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', co.ravel()); d.attributes.new('h', 'FLOAT', 'POINT').data.foreach_set('value', np.full(len(co), q)); d.normals_split_custom_set_from_vertices(no.tolist())
        d.materials[0] = m; bm = bmesh.new(); bm.from_mesh(d); lay = bm.verts.layers.float['_FUR']; bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index or max(v[lay] for v in f.verts) < .02], context='FACES'); bm.to_mesh(d); bm.free()


def play(clip):
    ad = arm.animation_data_create()
    for t in ad.nla_tracks: t.mute = True
    a = acts[clip]; ad.action = a
    if hasattr(a, 'slots') and len(a.slots): ad.action_slot = a.slots[0]
    return int(round(a.frame_range[0])), int(round(a.frame_range[1]))


def verts():
    dg = bpy.context.evaluated_depsgraph_get(); e = mesh.evaluated_get(dg); m = e.to_mesh(); c = np.empty(len(m.vertices) * 3); m.vertices.foreach_get('co', c); c = c.reshape(-1, 3); M = np.array(e.matrix_world); e.to_mesh_clear(); return c @ M[:3, :3].T + M[:3, 3]


def setup():
    sc.render.engine = 'BLENDER_EEVEE'; sc.eevee.taa_render_samples = 24; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.50, .62, .60, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .75
    l = bpy.data.lights.new('s', 'SUN'); l.energy = 3.6; l.angle = .05; l.color = (1, .93, .8); o = bpy.data.objects.new('s', l); o.rotation_euler = (math.radians(48), math.radians(12), math.radians(35)); sc.collection.objects.link(o)
    bpy.ops.mesh.primitive_plane_add(size=60); p = bpy.context.object; m = bpy.data.materials.new('g'); m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs[0].default_value = (.10, .15, .07, 1); m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1; p.data.materials.append(m)
    c = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', c); sc.collection.objects.link(co); sc.camera = co; return co


def shot(co, az, el, dist, tgt, lens, w, h):
    """az 0 = in front (+Z), 90 = from its left (+X)"""
    a, e = math.radians(az), math.radians(el); d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))); t = Vector((tgt[0], -tgt[2], tgt[1])); co.location = t + d * dist
    co.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); co.data.lens = lens; sc.render.resolution_x = w; sc.render.resolution_y = h; f = os.path.join(bpy.app.tempdir, 'x.png'); sc.render.filepath = f; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(f, check_existing=False); px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); bpy.data.images.remove(im); return px.reshape(h, w, 4)


def sheet(tiles, cols, out):
    while len(tiles) % cols: tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]; im = np.vstack(rows[::-1]); h, w = im.shape[:2]; I = bpy.data.images.new('o', w, h); I.pixels.foreach_set(im.ravel()); I.filepath_raw = out; I.file_format = 'JPEG' if out.endswith('jpg') else 'PNG'; I.save(); print('wrote', out)


D = SPAN * 2.2; c0 = (0, CY, CZ)
if any(m != 'check' for m in modes): co = setup()
if 'bare' not in modes and any(m != 'check' for m in modes): shells()
for m in modes:
    if m == 'still':
        play('idle'); sc.frame_set(0); sheet([shot(co, a, e, D, c0, 75, 800, 560) for a, e in ((90, 4), (0, 5), (40, 14), (180, 8), (140, 20), (65, 50))], 2, os.path.join(R, name + '_still.jpg'))
    elif m == 'face':
        play('idle'); sc.frame_set(0); b = arm.pose.bones['head']; h = arm.matrix_world @ ((b.head * .35 + b.tail * .65)); t = (0, h.z, -h.y); q = SPAN * (.62 if name == 'fox' else .8)
        sheet([shot(co, a, e, q, t, 60, 640, 560) for a, e in ((90, 2), (0, 2), (38, 10), (150, 20))], 2, os.path.join(R, name + '_face.jpg'))
    elif m == 'hero':
        play('idle'); sc.frame_set(0); sc.eevee.taa_render_samples = 64; sheet([shot(co, 48, 6, D * .92, c0, 85, 1400, 900)], 1, os.path.join(R, name + '_hero.jpg'))
    elif m.startswith('clip:'):
        _, c, *n = m.split(':'); n = int(n[0]) if n else 8; az = float(m.split(':')[3]) if m.count(':') > 2 else 90; f0, f1 = play(c); t = []
        for i in range(n): sc.frame_set(round(f0 + (f1 - f0) * i / n)); t.append(shot(co, az, 6 if az == 90 else 12, D, c0, 75, *((900, 620) if n <= 2 else (520, 360))))
        sheet(t, 4 if n > 2 else n, os.path.join(R, f'{name}_clip_{c}{int(az) if az != 90 else ""}.jpg'))
    elif m == 'check':
        raw = open(path, 'rb').read(); n = struct.unpack('<I', raw[12:16])[0]; J = json.loads(raw[20:20 + n]); B = raw[20 + n + 8:]; pr = J['meshes'][0]['primitives']
        def acc(i):
            a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]; ty = {5126: 'f4', 5123: 'u2', 5121: 'u1', 5125: 'u4'}[a['componentType']]; k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
            return np.frombuffer(B, '<' + ty, a['count'] * k, bv.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, k)
        at = {k: acc(v) for k, v in pr[0]['attributes'].items()}; P, N = at['POSITION'], at['NORMAL']; print('fur', at['_FUR'].min(), at['_FUR'].max(), 'all prims', [J['accessors'][q['indices']]['count'] // 3 for q in pr]); print('meshes', len(J['meshes']), 'prims', len(pr), 'attrs', {k: (v.shape, str(v.dtype)) for k, v in at.items()}); print('triangles', J['accessors'][pr[0]['indices']]['count'] // 3, 'bones', len(J['skins'][0]['joints']), 'materials', [x['name'] for x in J['materials']], 'images', [(x['name'], x['mimeType']) for x in J['images']])
        print('normal length', np.linalg.norm(N, axis=1).min(), np.linalg.norm(N, axis=1).max(), 'nan', any(np.isnan(v).any() for v in at.values()), 'bbox', P.min(0), P.max(0), 'weight sum', at['WEIGHTS_0'].sum(1).min(), at['WEIGHTS_0'].sum(1).max())
        for a in J['animations']:
            nan = any(np.isnan(acc(s['output'])).any() for s in a['samplers']); f0, f1 = play(a['name']); lo = []; vs = []; jump = 0
            for f in range(f0, f1 + 1): sc.frame_set(f); v = verts(); lo.append(v[:, 2].min()); vs.append(v)
            k = np.argmax(np.abs(vs[0] - vs[-1]).max(1)); li = int(np.argmin(vs[0][:, 2])); print('   gap at', mesh.data.vertices[k].co[:], ' lowest rest pos', mesh.data.vertices[li].co[:], 'now', vs[0][li].round(3)); step = max(np.abs(vs[i + 1] - vs[i]).max() for i in range(len(vs) - 1)); print('clip %-7s %.3fs nan %s min y %.3f..%.3f  loop gap %.5f  max vertex step %.3f' % (a['name'], max(J['accessors'][s['input']]['max'][0] for s in a['samplers']), nan, min(lo), max(lo), np.abs(vs[0] - vs[-1]).max(), step))
