"""Renders the exported GLBs (not the .blend) so the previews also validate the export.
Blender -b --factory-startup -P blender/butterflies_preview.py -- [names] [views=top,back,...] [res=900]"""
import bpy, os, sys, math
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
kv = dict(a.split('=') for a in args if '=' in a)
names = [a for a in args if '=' not in a] or ['monarch', 'admiral', 'skipper', 'peacock', 'machaon', 'morpho', 'brimstone', 'apollo']
# view: camera pos (blender), target, lens, (fore angle, hind angle) degrees
V = dict(top=((0, .0, 1.5), (0, .03, 0), 70, (0, 0)),
         back=((0.0, 1.05, .55), (0, 0, .0), 60, (18, 12)),
         menu=((.55, -.62, .34), (.03, .0, .02), 70, (28, 22)),
         face=((.17, -.30, .06), (0, -.035, .0), 70, (35, 30)),
         side=((1.1, -.1, .12), (0, .04, .06), 60, (86, 84)),
         up=((0.15, .95, .28), (0, 0, .05), 60, (60, 60)),
         down=((0.15, .95, .28), (0, 0, -.05), 60, (-60, -60)),
         rootup=((0.05, .32, .20), (0, -.0, .01), 60, (60, 60)),
         rootdown=((0.05, .20, .32), (0, -.0, .01), 60, (-60, -60)),
         body=((0.06, .22, .34), (0, .02, .0), 60, (5, 5)))
views = kv.get('views', ','.join(V)).split(',')
for n in names:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f'{ROOT}/public/models/{n}.glb')
    sc = bpy.context.scene; sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in type(sc.render).bl_rna.properties['engine'].enum_items] else 'CYCLES'
    if kv.get('cycles'): sc.render.engine = 'CYCLES'; sc.cycles.samples = 48
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (.30, .40, .34, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .9
    for rot, e, c, a in (((.7, .25, .6), 3.6, (1, .93, .8), .05), ((-.9, -.5, 0), 1.2, (.6, .8, 1), .3)):
        l = bpy.data.lights.new('s', 'SUN'); l.energy = e; l.color = c; l.angle = a; o = bpy.data.objects.new('s', l); o.rotation_euler = rot; sc.collection.objects.link(o)
    sc.view_settings.view_transform = 'Standard'
    r = int(kv.get('res', 900)); sc.render.resolution_x = int(r * 1.25); sc.render.resolution_y = r
    cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_start = .01
    for v in views:
        p, t, lens, (f, h) = V[v]
        cam.location = p; cam.data.lens = lens
        d = Vector(t) - Vector(p)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler() if v != 'top' else (0, 0, math.pi)
        if v == 'top': cam.location.y = t[1]
        for tag, ang in (('f', f), ('h', h)):
            for s, sg in (('l', 1), ('r', -1)):
                o = bpy.data.objects[f'wing_{tag}{s}']; o.rotation_mode = 'XYZ'
                o.rotation_euler = (0, -math.radians(ang) * sg, 0)      # glTF +Z rotation == blender -Y rotation
        sc.render.filepath = f'{ROOT}/docs/renders/butterfly_{n}_{v}.png'; bpy.ops.render.render(write_still=True)
