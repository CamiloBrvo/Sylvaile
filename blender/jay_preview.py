"""Renders the exported jay.glb into contact sheets docs/renders/jay_<sheet>.png
Blender -b --factory-startup -P blender/jay_preview.py -- [sheets]"""
import bpy, os, sys, math
import numpy as np
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []

# blender space: forward = -Y, left = +X
VIEWS = dict(side=(1, 0, .05), front=(0, -1, .08), q=(.7, -.72, .32), back=(0, 1, .2), backq=(.65, .7, .5),
             top=(0.001, .02, 1), under=(.15, -.2, -1), head=(1, -.45, .15), wing=(1, .12, .12))
W = 480
SHEETS = dict(
    perch=[[('perch', 0, v) for v in ('side', 'front', 'q', 'back')], [('perch', 0, v) for v in ('backq', 'top', 'head', 'under')],
           [('perch', f, 'q') for f in (25, 33, 45, 62)]],
    flap=[[('flap', f, 'front') for f in (0, 2, 4, 6, 8, 10)], [('flap', f, 'q') for f in (0, 2, 4, 6, 8, 10)],
          [('flap', f, 'top') for f in (0, 2, 4, 6, 8, 10)]],
    fly=[[('glide', 0, v) for v in ('top', 'front', 'q', 'side', 'under')], [('dive', 0, v) for v in ('top', 'front', 'q', 'side', 'backq')]],
    peck=[[('peck', f, 'side') for f in (0, 6, 12, 16, 21)], [('peck', f, 'q') for f in (9, 12, 21, 30, 36)]],
    hero=[[('perch', 0, 'q'), ('glide', 8, 'backq')]],
    close=[[('perch', 0, 'side'), ('perch', 0, 'head')], [('perch', 0, 'wing'), ('perch', 0, 'backq')]])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30
bpy.ops.import_scene.gltf(filepath=f'{ROOT}/public/models/jay.glb')
sc = bpy.context.scene
arm = next(o for o in sc.objects if o.type == 'ARMATURE')
for o in list(sc.objects):
    if o.type == 'MESH' and o.parent is None and o.name.startswith('Icosphere'): o.hide_render = True
ad = arm.animation_data
for t in ad.nla_tracks: t.mute = True
acts = {a.name.split('_')[0]: a for a in bpy.data.actions}
print('ACTIONS', [(a.name, tuple(a.frame_range)) for a in bpy.data.actions])
items = [e.identifier for e in type(sc.render).bl_rna.properties['engine'].enum_items]
sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in items else 'BLENDER_EEVEE_NEXT'
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (.27, .36, .30, 1); bg.inputs[1].default_value = 1.0
for rot, e, c in (((.75, .35, .5), 3.4, (1, .93, .8)), ((-1.0, -.5, -.6), 1.4, (.65, .8, 1))):
    l = bpy.data.lights.new('s', 'SUN'); l.energy = e; l.color = c; o = bpy.data.objects.new('s', l); o.rotation_euler = rot; sc.collection.objects.link(o)
sc.view_settings.view_transform = 'Standard'
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.clip_start = .01
tmp = os.path.join(bpy.app.tempdir, 'jay_cell.png')
for name in (args or list(SHEETS)):
    rows = SHEETS[name]; res = 800 if name == 'hero' else 960 if name == 'close' else W
    sc.render.resolution_x = sc.render.resolution_y = res
    sheet = []
    for row in rows:
        cells = []
        for clip, frame, view in row:
            a = acts[clip]; ad.action = a
            if hasattr(ad, 'action_slot') and a.slots: ad.action_slot = a.slots[0]
            sc.frame_set(frame)
            d = Vector(VIEWS[view]).normalized()
            span = 1.62 if clip in ('flap', 'glide', 'dive') else 1.08
            tgt = Vector((0, .05, 0 if clip not in ('perch', 'peck') else -.02))
            if view == 'head': span = .30; tgt = Vector((0, -.31, .17))
            if view == 'wing': span = .55; tgt = Vector((0, .10, -.01))
            cam.data.ortho_scale = span
            cam.location = tgt + d * 3
            cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = tmp; bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(tmp, check_existing=False)
            px = np.empty(res * res * 4, np.float32); im.pixels.foreach_get(px); bpy.data.images.remove(im)
            cells.append(px.reshape(res, res, 4))
        sheet.append(np.concatenate(cells, 1))
    wmax = max(s.shape[1] for s in sheet)
    sheet = [np.pad(s, ((0, 0), (0, wmax - s.shape[1]), (0, 0))) for s in sheet]
    a = np.concatenate(sheet[::-1], 0)
    out = bpy.data.images.new('sheet', a.shape[1], a.shape[0], alpha=True)
    out.pixels.foreach_set(a.ravel().astype(np.float32)); out.filepath_raw = f'{ROOT}/docs/renders/jay_{name}.png'
    out.file_format = 'PNG'; out.save(); print('wrote', out.filepath_raw)
