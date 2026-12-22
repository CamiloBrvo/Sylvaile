"""Flight and light-leak tests on the exported cabin.glb.   Blender -b --factory-startup -P blender/cabin_check.py -- [glb=]"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

A = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OPT = dict(a.split("=", 1) for a in A if "=" in a)
GLB = OPT.get("glb", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", "models", "cabin.glb"))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
bad = 0


def ok(c, msg):
    global bad
    bad += not c
    print(("PASS " if c else "FAIL ") + msg)


def tree(names, glass=True):
    V, T = [], []
    n = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and o.parent and o.parent.name in names and (glass or "glass" not in o.name):
            M = o.matrix_world
            V += [M @ v.co for v in o.data.vertices]
            T += [[i + n for i in p.vertices] for p in o.data.polygons]
            n += len(o.data.vertices)
    return BVHTree.FromPolygons(V, T, all_triangles=True)


for suffix in ("", "_lod1"):
    names = ["cabin_shell" + suffix, "cabin_props" + suffix]
    ok(all(n in bpy.data.objects for n in names), "nodes " + " ".join(names))
    full, shell = tree(names), tree(names[:1])
    # a sphere of radius .5 swept along the route
    path = [(1.0, -11, 3.0), (1.0, -7.5, 2.6), (1.0, -4, 2.25), (.9, -1.5, 2.3), (.4, .2, 2.4), (2.5, .3, 2.55), (5.25, .3, 2.58), (8.5, .3, 2.7), (11, .3, 3)]
    worst, at = 9, None
    for p, q in zip(path, path[1:]):
        p, q = Vector(p), Vector(q)
        m = int((q - p).length / .04) + 1
        for i in range(m + 1):
            c = p.lerp(q, i / m)
            d = full.find_nearest(c)[3]
            if d < worst:
                worst, at = d, tuple(round(x, 2) for x in c)
    ok(worst >= .5, "route%s: clearance %.2f at %s (needs .50)" % (suffix, worst, at))
    # door and window opening, ray grid
    n = h = 0
    for x in np.linspace(-.12, 2.12, 24):
        for z in np.linspace(.52, 3.88, 30):
            n += 1
            h += full.ray_cast(Vector((x, -5.2, z)), Vector((0, 1, 0)), 2.2)[0] is not None
    ok(h == 0, "doorway%s 2.24 x 3.36 grid: %d of %d rays blocked" % (suffix, h, n))
    n = h = 0
    for y in np.linspace(-1.08, 1.68, 24):
        for z in np.linspace(1.46, 3.58, 20):
            n += 1
            h += full.ray_cast(Vector((6.6, y, z)), Vector((-1, 0, 0)), 2.2)[0] is not None
    ok(h == 0, "window%s 2.76 x 2.12 grid: %d of %d rays blocked" % (suffix, h, n))
    # free volume in the room
    free = [full.find_nearest(Vector((x, y, z)))[3] for x in np.linspace(-1.5, 2.6, 6) for y in np.linspace(-2.0, .8, 5) for z in (1.9, 2.6, 3.3)]
    ok(min(free) > .5, "free volume 4.1 x 2.8 x 1.4%s: min clearance %.2f, median %.2f" % (suffix, min(free), float(np.median(free))))
    # leaks: every ray from inside must meet the shell, except through door and big window
    leaks, tot, back = [], 0, 0
    g = 2.399963
    for o in ((.4, .2, 2.4), (-2.5, -1.5, 3.6), (3, 1.2, 3.6), (0, 2.2, 5.4), (0, -2.2, 5.4), (-3.4, 2.6, 1.6), (3.6, -2.6, 1.4), (3.4, 2.6, 4.2), (-3.4, -2.4, 4.3)):
        o = Vector(o)
        N = 9000
        for i in range(N):
            z = 1 - 2 * (i + .5) / N
            r = math.sqrt(1 - z * z)
            d = Vector((r * math.cos(i * g), r * math.sin(i * g), z))
            hit = shell.ray_cast(o, d, 60)
            tot += 1
            if hit[0] is not None:
                back += hit[1].dot(d) > .02
                continue
            t = (-4 - o.y) / d.y if d.y < -1e-6 else 1e9
            p = o + d * t
            if t < 1e8 and -.3 < p.x < 2.3 and .3 < p.z < 4.05:
                continue
            t = (5.25 - o.x) / d.x if d.x > 1e-6 else 1e9
            p = o + d * t
            if t < 1e8 and -1.35 < p.y < 1.95 and 1.3 < p.z < 3.9:
                continue
            leaks.append(tuple(round(x, 2) for x in tuple(o) + tuple(d)))
    ok(not leaks, "leaks%s: %d of %d rays escape %s" % (suffix, len(leaks), tot, leaks[:6]))
    print("     back faces seen from inside%s: %d (%.3f%%)" % (suffix, back, 100 * back / tot))
    back, where = 0, []
    for i in range(20000):                                          # the same from outside
        a, e = i * g, math.asin(.02 + .93 * ((i * .754877) % 1))
        o = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))) * 22
        t = Vector(((i * .569840) % 1 * 10 - 5, (i * .327) % 1 * 11 - 6.5, (i * .8191) % 1 * 6 + .3))
        d = (t - o).normalized()
        hit = full.ray_cast(o, d, 60)
        if hit[0] is not None and hit[1].dot(d) > .02:
            back += 1
            where.append(tuple(round(x, 1) for x in hit[0]))
    print("     back faces seen from outside%s: %d of 20000 %s" % (suffix, back, where[:10]))
for n in ("anchor_fire", "anchor_lamp", "anchor_smoke", "anchor_flower"):
    ob = bpy.data.objects.get(n)
    ok(ob is not None, n + (" glTF (%.3f, %.3f, %.3f)" % (ob.location.x, ob.location.z, -ob.location.y) if ob else " missing"))
f = bpy.data.objects.get("anchor_flower")
if f:
    d = tree(["cabin_shell", "cabin_props"])
    q = [d.ray_cast(f.location + Vector((x, y, .10)), Vector((0, 0, 1)), 9)[3] or 9 for x in (-.3, 0, .3) for y in (-.3, 0, .3)]
    ok(min(q) > 1.9, "free height above the flower pot %.2f" % min(q))
print("RESULT", "FAILED %d" % bad if bad else "all good")
