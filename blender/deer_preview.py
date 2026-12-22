"""Re-imports public/models/deer.glb and renders docs/renders/deer_*.jpg     args after --: still face legs clips (default all), out=prefix size=N"""
import bpy, os, sys
import numpy as np
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []; kw = dict(a.split('=', 1) for a in argv if '=' in a); want = [a for a in argv if '=' not in a] or ['still', 'face', 'legs', 'clips']
OUT = kw.get('out', os.path.join(ROOT, 'docs/renders/deer_')); SZ = int(kw.get('size', 640)); TMP = os.path.join(bpy.app.tempdir, 'f.png')
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, 'public/models/deer.glb')); sc = bpy.context.scene
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); me = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent == rig]; acts = {a.name.split('_deer')[0].split('.')[0]: a for a in bpy.data.actions}; print('ACTIONS', {k: tuple(a.frame_range) for k, a in acts.items()}, 'bones', len(rig.data.bones))
for m in bpy.data.materials:
    if not m.node_tree: continue
    N, L = m.node_tree.nodes, m.node_tree.links; b = next((n for n in N if n.type == 'BSDF_PRINCIPLED'), None); im = next((n for n in N if n.type == 'TEX_IMAGE'), None)
    if not b or not im: continue
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = me[0].data.color_attributes[0].name; x = N.new('ShaderNodeMix'); x.data_type = 'RGBA'; x.blend_type = 'MULTIPLY'; x.inputs[0].default_value = 1; L.new(im.outputs[0], x.inputs[6]); L.new(vc.outputs[0], x.inputs[7]); L.new(x.outputs[2], b.inputs['Base Color'])
sc.render.engine = 'BLENDER_EEVEE'; sc.eevee.taa_render_samples = 24; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .3
w = bpy.data.worlds.new('w'); sc.world = w; w.node_tree.nodes['Background'].inputs[0].default_value = (.50, .60, .66, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .8
sd = bpy.data.lights.new('s', 'SUN'); sd.energy = 3.4; sd.angle = .05; sd.color = (1, .94, .84); so = bpy.data.objects.new('s', sd); so.rotation_euler = (.72, .35, .55); sc.collection.objects.link(so)
gm = bpy.data.materials.new('g'); gm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.10, .15, .05, 1); gm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 1
p = bpy.data.meshes.new('g'); p.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)]); p.materials.append(gm); sc.collection.objects.link(bpy.data.objects.new('g', p))
cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam; cd.clip_start = .02
for t in list(rig.animation_data.nla_tracks): rig.animation_data.nla_tracks.remove(t)
def pose(c, f): a = acts[c]; rig.animation_data.action = a; rig.animation_data.action_slot = a.slots[0]; sc.frame_set(int(f), subframe=f % 1)
def rest():
    rig.animation_data.action = None
    for b in rig.pose.bones: b.matrix_basis.identity()
def shot(pos, look, lens=50, size=None, ortho=None):
    cam.location = pos; cam.rotation_euler = (Vector(look) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler(); cd.type = 'ORTHO' if ortho else 'PERSP'; cd.ortho_scale = ortho or 1; cd.lens = lens; sc.render.resolution_x, sc.render.resolution_y = size or (SZ, SZ); sc.render.filepath = TMP; bpy.ops.render.render(write_still=True)
    i = bpy.data.images.load(TMP, check_existing=False); W, H = i.size; a = np.empty(W * H * 4, np.float32); i.pixels.foreach_get(a); bpy.data.images.remove(i); return a.reshape(H, W, 4)
def sheet(name, S, cols):
    while len(S) % cols: S.append(np.zeros_like(S[0]))
    G = np.concatenate([np.concatenate(S[i:i + cols], 1) for i in range(0, len(S), cols)][::-1], 0); i = bpy.data.images.new('s', G.shape[1], G.shape[0]); i.pixels.foreach_set(G.ravel()); i.filepath_raw = OUT + name + '.jpg'; i.file_format = 'JPEG'; i.save(quality=90)
if 'still' in want:
    pose('idle', 0); sheet('still', [shot((7.5, -.35, 1.7), (0, -.35, 1.5), 65), shot((0, -8, 1.7), (0, 0, 1.5), 65), shot((4.2, -5.6, 2.2), (0, -.3, 1.5), 60), shot((3.6, 5.6, 2.4), (0, -.2, 1.45), 60), shot((0, 7.5, 2.0), (0, 0, 1.5), 65), shot((3.0, -3.6, 5.2), (0, -.2, 1.4), 60)], 3)
if 'face' in want:
    pose('idle', 0); h = rig.matrix_world @ rig.pose.bones['head'].head; h = Vector((h.x, h.y - .25, h.z + .02)); S = [shot(h + Vector(o), h, 62) for o in ((2.2, -1.5, .25), (.1, -2.6, .15), (2.7, 0, 0))]
    f = 36.5; k = [shot(h + Vector((1.3, -.9, .12)), h + Vector((.06, .02, .02)), 85)]; pose('idle', 24); k.append(shot(h + Vector((1.3, -.9, .12)), h + Vector((.06, .02, .02)), 85)); k.append((pose('graze', 60), shot((2.6, -3.2, 1.6), (0, -.95, 1.25), 50))[1]); sheet('face', S + k, 3)
if 'legs' in want:
    rest(); sheet('legs', [shot((3, -.75, .75), (0, -.75, .75), 50, None, 1.6), shot((3, .85, .75), (0, .85, .75), 50, None, 1.6), shot((.9, -1.9, .4), (.05, -.8, .12), 60), shot((1.2, 2.2, .8), (.1, .8, .5), 45), shot((2.4, -2.6, 1.5), (.1, -.7, 1.4), 55), shot((2.2, 2.6, 1.9), (.1, .8, 1.5), 55)], 3)
if 'clips' in want:
    z = SZ * 5 // 8
    for c, n in (('walk', 12), ('run', 12), ('idle', 8), ('graze', 8), ('alert', 8)):
        if kw.get('clip', c) != c: continue
        F = acts[c].frame_range[1]; S = []
        for k in range(n): pose(c, F * k / n); S.append(shot((9, -.3, 1.45), (0, -.3, 1.45), 50, (z, z), 3.9) if c in ('walk', 'run') or k % 2 == 0 else shot((3.6, -6.2, 2.2), (0, -.4, 1.35), 58, (z, z)))
        sheet('clip_' + c, S, 4)
