"""Validates public/models/jay.glb by parsing and skinning it with numpy.
Blender -b --factory-startup -P blender/jay_check.py"""
import os, json, struct
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
raw = open(os.path.join(ROOT, 'public', 'models', 'jay.glb'), 'rb').read()
n = struct.unpack('<I', raw[12:16])[0]
g = json.loads(raw[20:20 + n]); blob = raw[28 + n:]
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT4=16)


def acc(i):
    a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]
    t = CT[a['componentType']]; c = NC[a['type']]; o = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    st = v.get('byteStride', c * t().itemsize)
    out = np.stack([np.frombuffer(blob, t, c, o + k * st) for k in range(a['count'])]).astype(float)
    if a.get('normalized'): out /= np.iinfo(t).max
    return out


prims = g['meshes'][0]['primitives']
get = lambda k: np.concatenate([acc(p['attributes'][k]) for p in prims])
P, N, J, W = get('POSITION'), get('NORMAL'), get('JOINTS_0').astype(int), get('WEIGHTS_0')
FUR = get('_FUR').ravel()
tris = [len(acc(p['indices'])) // 3 for p in prims]
print('meshes', len(g['meshes']), 'skins', len(g['skins']), 'materials', [(g['materials'][p['material']]['name'], t) for p, t in zip(prims, tris)])
print('attributes', sorted(prims[0]['attributes']), 'images', [i['mimeType'] for i in g['images']])
print('triangles', sum(tris), 'vertices', len(P), 'joints', len(g['skins'][0]['joints']), 'bytes', len(raw))
nl = np.linalg.norm(N, axis=1)
print('normal length', nl.min(), nl.max(), 'NaN', any(np.isnan(x).any() for x in (P, N, W, FUR)), 'weight sum', W.sum(1).min(), W.sum(1).max())
print('_FUR range', FUR.min(), FUR.max(), 'verts at 0:', (FUR == 0).sum(), ' >0.9:', (FUR > .9).sum(), ' 0.4-0.6:', ((FUR > .4) & (FUR < .6)).sum())
print('bones', [g['nodes'][j]['name'] for j in g['skins'][0]['joints']])

nodes = g['nodes']; parent = {c: i for i, nd in enumerate(nodes) for c in nd.get('children', [])}
joints = g['skins'][0]['joints']; IBM = acc(g['skins'][0]['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)


def trs(t, r, s):
    x, y, z, w = r
    M = np.eye(4)
    M[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.asarray(s)
    M[:3, 3] = t
    return M


names = [nd.get('name') for nd in nodes]
groups = lambda pre: np.array([names[joints[J[v, np.argmax(W[v])]]].startswith(pre) for v in range(len(P))])
foot = groups('foot'); lw = np.array([names[joints[J[v, np.argmax(W[v])]]] in ('wing_hand_l', 'wing_tip_l') for v in range(len(P))])
head = groups('beak') | groups('head')
for an in g['animations']:
    ch = {}; times = None
    for c in an['channels']:
        s = an['samplers'][c['sampler']]
        ch[c['target']['node'], c['target']['path']] = (acc(s['input']).ravel(), acc(s['output']))
    dur = max(t[-1] for t, _ in ch.values())
    cross = []; lo = []; fl = []; hl = []; first = last = None; nf = int(round(dur * 30))
    for f in range(nf + 1):
        t = f / 30

        def val(i, path, d):
            if (i, path) not in ch: return d
            ts, vs = ch[i, path]; k = int(np.argmin(np.abs(ts - t))); return vs[k]
        cache = {}

        def world(i):
            if i not in cache:
                nd = nodes[i]
                m = trs(val(i, 'translation', nd.get('translation', [0, 0, 0])), val(i, 'rotation', nd.get('rotation', [0, 0, 0, 1])), val(i, 'scale', nd.get('scale', [1, 1, 1])))
                cache[i] = world(parent[i]) @ m if i in parent else m
            return cache[i]
        M = np.stack([world(j) @ IBM[k] for k, j in enumerate(joints)])
        Q = np.einsum('vi,viab,vb->va', W, M[J], np.c_[P, np.ones(len(P))])[:, :3]
        cross.append(Q[lw, 0].min()); lo.append(Q[:, 1].min()); fl.append(Q[foot, 1].min()); hl.append(Q[head, 1].min())
        if f == 0: first = Q; mn, mx = Q.min(0), Q.max(0)
        mn = np.minimum(mn, Q.min(0)); mx = np.maximum(mx, Q.max(0)); last = Q
    if an['name'] in ('flap', 'glide', 'dive'): print('       left wingtip feathers closest to midline x = %.3f' % min(cross))
    print('%-6s dur %.3fs  feet y %.4f..%.4f  head/beak min y %.4f  lowest %.4f  loop gap %.5f  frame0 size %s  swept %s..%s' % (
        an['name'], dur, min(fl), max(fl), min(hl), min(lo), np.abs(first - last).max(), np.round(np.ptp(first, 0), 3), np.round(mn, 2), np.round(mx, 2)))
