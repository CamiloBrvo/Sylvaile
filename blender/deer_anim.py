"""Doe skeleton and clips. Everything is solved in author space (x left, f forward, z up): spine by forward kinematics, limbs by planar IK with the hoof pinned during stance."""
import numpy as np
import deer_shape as S
from deer_shape import rad, unit, sstep

A = np.array
FRONT = dict(scapula=A([.115, .63, 1.93]), humerus=A([.150, .880, 1.54]), radius=A([.158, .675, 1.36]), cannon=A([.143, .712, .710]), pastern=A([.136, .700, .178]), hoof=A([.136, .758, .072]), toe=A([.136, .855, .0]))
HIND = dict(femur=A([.125, -.68, 1.77]), tibia=A([.172, -.435, 1.33]), hock=A([.157, -.880, .805]), hpastern=A([.147, -.846, .178]), hhoof=A([.146, -.783, .072]), htoe=A([.146, -.686, .0]))
SPINE = [('hips', A([0, -.42, 1.84]), A([0, -.92, 1.86]), 'root'), ('spine1', A([0, -.42, 1.84]), A([0, -.10, 1.81]), 'hips'), ('spine2', A([0, -.10, 1.81]), A([0, .24, 1.80]), 'spine1'), ('chest', A([0, .24, 1.80]), A([0, .76, 1.84]), 'spine2'),
         ('neck1', A([0, .76, 1.84]), A([0, .99, 2.09]), 'chest'), ('neck2', A([0, .99, 2.09]), A([0, 1.15, 2.38]), 'neck1'), ('neck3', A([0, 1.15, 2.38]), A([0, 1.30, 2.72]), 'neck2'), ('head', A([0, 1.30, 2.72]), A([0, 1.93, 2.47]), 'neck3'),
         ('jaw', S.head_pt(0, .26, -.075), S.head_pt(0, .95, -.06), 'head'), ('tail1', A([0, -.90, 1.95]), A([0, -1.035, 1.81]), 'hips'), ('tail2', A([0, -1.035, 1.81]), A([0, -1.08, 1.62]), 'tail1')]
MIR = A([-1., 1, 1])
ORDER = ['root'] + [s[0] for s in SPINE]


def bones():
    """name -> (head, tail, parent), parents first"""
    B = {'root': (A([0, 0, 0.]), A([0, .3, 0.]), None)}
    for n, h, t, p in SPINE: B[n] = (h, t, p)
    for sd, m in (('L', A([1., 1, 1])), ('R', MIR)):
        eb = S.EAR_B - S.EAR_A * .02; B['ear_' + sd] = (eb * m, (eb + S.EAR_A * .2) * m, 'head'); B['eartip_' + sd] = ((eb + S.EAR_A * .2) * m, (eb + S.EAR_A * .46) * m, 'ear_' + sd); B['lid_' + sd] = (S.EYE * m, (S.EYE + S.EYE_AX * .08) * m, 'head')
        for D, root in ((FRONT, 'chest'), (HIND, 'hips')):
            k = list(D); p = root
            for a, b in zip(k[:-1], k[1:]): B[f'{a}_{sd}'] = (D[a] * m, D[b] * m, p); p = f'{a}_{sd}'
    return B


def rot(axis, a):
    axis = unit(A(axis, float)); K = A([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]]); return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


# author space is left handed (x left, f forward, z up), so every sign is defined by its effect:
pitch = lambda a: A([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])        # + lifts the front
yaw = lambda a: A([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])           # + turns forward towards the left
roll = lambda a: A([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])          # + drops the left side
R2 = lambda a: A([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
ang = lambda v: np.arctan2(v[1], v[0])
wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi
MISS = {}


def solve(prm, clip=''):
    """prm: dict of angles in degrees per spine bone as (pitch, yaw, roll), 'loc' of the hips, 'legs'[name] = foot dict. returns {bone: (R, head position)}"""
    B = bones(); R = {'root': np.eye(3)}; H = {'root': np.zeros(3)}
    def chain(n, L):
        p = B[n][2]; R[n] = R[p] @ L; H[n] = H[p] + R[p] @ (B[n][0] - B[p][0])
    for n in ORDER[1:]:
        a, b, c = rad(A(prm.get(n, (0, 0, 0)), float)); chain(n, yaw(b) @ pitch(a) @ roll(c))
        if n == 'hips': H[n] = B[n][0] + A(prm.get('loc', (0, 0, 0)), float)
    for sd, m in (('L', 1), ('R', -1)):
        M = np.diag([m, 1., 1.]); e = prm.get('ear_' + sd, (0, 0, 0)); tw, sw, fl = rad(A(e, float))                    # twist, sweep back, droop
        L = rot(S.EAR_Q, fl) @ rot([0, 0, 1], sw) @ rot(S.EAR_A, tw); chain('ear_' + sd, M @ L @ M); chain('eartip_' + sd, M @ rot(S.EAR_Q, fl * .5) @ M)
        chain('lid_' + sd, M @ lid_rot(prm.get('lid_' + sd, prm.get('lid', 0))) @ M)
    for leg, ft in prm['legs'].items():
        side = leg[1]; fr = leg[0] == 'F'; D = FRONT if fr else HIND; K = list(D); q = {k: D[k][1:] for k in K}; mx = 1 if side == 'L' else -1; tag = lambda k: f'{k}_{side}'
        toe = q[K[-1]] + A(ft['toe']); h, p = rad(ft.get('h', 0.)), rad(ft.get('p', 0.)); cof = toe + R2(h) @ (q[K[-2]] - q[K[-1]]); fet = cof + R2(p) @ (q[K[-3]] - q[K[-2]])
        if fr: chain(tag('scapula'), pitch(rad(ft.get('sc', 0.)))); S0 = H[tag('scapula')] + R[tag('scapula')] @ ((D['humerus'] - D['scapula']) * [mx, 1, 1])
        else: S0 = H['hips'] + R['hips'] @ (D['femur'] * [mx, 1, 1] - B['hips'][0])
        a, b, c = (q['radius'] - q['humerus'], q['cannon'] - q['radius'], q['pastern'] - q['cannon']) if fr else (q['tibia'] - q['femur'], q['hock'] - q['tibia'], q['hpastern'] - q['hock'])
        dx = mx * D[K[-3]][0] + ft.get('x', 0.) - S0[0]; dz = S0[2] - fet[1]; V = fet - S0[1:]
        rest = mx * (D[K[-3]][0] - D[K[1 if fr else 0]][0]); tilt = np.arctan2(dx - rest, dz); V = A([V[0], V[1] / max(np.cos(tilt), .8)]); dist = np.linalg.norm(V)
        if fr:
            bc = b + R2(-rad(ft.get('c', 0.))) @ c; la, lb = np.linalg.norm(a), np.linalg.norm(bc); d = min(dist, (la + lb) * .9985); th = np.arccos(np.clip((d * d - la * la - lb * lb) / (2 * la * lb), -1, 1))
            u = R2(th) @ (a / la) * lb; g = ang(V) - ang(a + u); a1 = g; a2 = g + ang(u) - ang(bc); a3 = a2 - rad(ft.get('c', 0.)); miss = dist - d
        else:
            k = ft.get('k', 1.05); x = rad(ft.get('hx', 0.)); E = lambda s: a + R2(-s) @ (b + R2(k * s + x) @ c); lo, hi = rad(-46), rad(100)
            for _ in range(36):
                md = (lo + hi) / 2
                if np.linalg.norm(E(md)) > dist: lo = md
                else: hi = md
            s = (lo + hi) / 2; g = ang(V) - ang(E(s)); a1 = g; a2 = g - s; a3 = a2 + k * s + x; miss = dist - np.linalg.norm(E(s))
        if abs(miss) > MISS.get(clip, (0,))[0]: MISS[clip] = (abs(float(miss)), leg)
        T = roll(-tilt); pos = S0.copy(); ks = K[1:-1] if fr else K[:-1]
        for n, an in zip(ks, (a1, a2, a3, p, h)):
            i = K.index(n); R[tag(n)] = T @ pitch(an); H[tag(n)] = pos.copy(); pos = pos + R[tag(n)] @ ((D[K[i + 1]] - D[n]) * [mx, 1, 1])
    return {n: (R[n], H[n]) for n in B}


def lid_rot(k):
    """k = 0 open .. 1 closed: the shell comes down from under the brow"""
    a = S.LID_A * k; E = np.stack([S.EYE_1, S.EYE_AX, S.EYE_2]); return E.T @ A([[1, 0, 0], [0, np.cos(a), np.sin(a)], [0, -np.sin(a), np.cos(a)]]) @ E


# ------------------------------------------------------------------ signals
sn = lambda u, k=1, p=0.: np.sin(2 * np.pi * (k * u + p))
def bump(u, c, w):
    d = abs((u - c + .5) % 1 - .5) / w; return (1 - sstep(0, 1, d))
def hold(u, a, b, e):
    """smooth plateau between a and b (periodic), edges e"""
    c = ((a + b) / 2) % 1; d = abs((u - c + .5) % 1 - .5); w = (b - a) / 2; return 1 - sstep(w - e / 2, w + e / 2, d)
def keys(s, K):
    for (a, x), (b, y) in zip(K[:-1], K[1:]):
        if s <= b: return x + (y - x) * sstep(a, b, s)
    return K[-1][1]


def step(u, off, duty, span, ctr, lift, C, fr):
    """one limb of a gait. stance: hoof fixed to the ground which slides back at constant speed; swing: folded and carried forward"""
    u = (u - off) % 1; x0 = ctr + span / 2; pk = C.get('push', 42)
    if u < duty:
        s = u / duty; o = sstep(.72, 1, s) if s < 1 else 1.; o = max(0., (s - .72) / .28) ** 2
        return dict(toe=(x0 - span * s, 0.), h=-pk * o, p=C['sink'] * np.sin(np.pi * min(s / .86, 1)) ** 1. * (s < .86) - .62 * pk * o, c=0. if fr else 0., s=s, st=True)
    s = (u - duty) / (1 - duty); v = span / duty * (1 - duty); y0, y1 = ctr - span / 2, x0; m = -v * C.get('ease', .55)            # hermite with matched foot speed
    x = (2 * s ** 3 - 3 * s * s + 1) * y0 + (s ** 3 - 2 * s * s + s) * m + (3 * s * s - 2 * s ** 3) * y1 + (s ** 3 - s * s) * m
    z = lift * keys(s, [(0, 0), (C['pk'], 1), (.78, .36), (1, 0)])
    return dict(toe=(x, z), h=keys(s, [(0, -pk), (.28, -C['fold']), (.66, -.30 * C['fold']), (.90, 7), (1, 0)]), p=keys(s, [(0, -.62 * pk), (.28, -.8 * C['fold']), (.66, -.22 * C['fold']), (1, 0)]), c=C['knee'] * keys(s, [(0, 0), (.36, 1), (.72, .32), (1, 0)]) if fr else 0., s=s, st=False)


WALK = dict(frames=36, speed=1.80, duty=.63); RUN = dict(frames=20, speed=7.2, duty=.235)


def walk(u):
    T = WALK['frames'] / 30; sp = WALK['speed'] * T * WALK['duty']; L = {}
    for n, o in (('HL', 0), ('FL', .25), ('HR', .5), ('FR', .75)):
        fr = n[0] == 'F'; d = step(u, o, WALK['duty'], sp, -.03 if fr else .03, .17 if fr else .13, dict(sink=9, pk=.34, fold=62 if fr else 50, knee=58, push=46), fr); d['x'] = (-.028 if n[1] == 'L' else .028)
        if fr: d['sc'] = 11 * np.clip(d['toe'][0] / (sp / 2), -1.1, 1.1) + 3
        L[n] = d
    b = sn(u, 2, .10); return dict(loc=(.012 * sn(u, 1, .05), 0, -.030 + .014 * b), hips=(.8 * sn(u, 2, .3), 1.6 * sn(u, 1, .22), 1.6 * sn(u, 1, .1)), spine1=(0, -1.6 * sn(u, 1, .22), -.8 * sn(u, 1, .1)), spine2=(0, -1.2 * sn(u, 1, .22), -1.4 * sn(u, 1, .1)), chest=(-.8 * sn(u, 2, .3), 1.2 * sn(u, 1, .2), 0),
        neck1=(-7 + 2.0 * sn(u, 2, .02), 0, 0), neck2=(-3 + 1.3 * sn(u, 2, -.03), 0, 0), neck3=(2 + .8 * sn(u, 2, -.08), 0, 0), head=(7 - 3.4 * sn(u, 2, -.03), .8 * sn(u, 1), 0), tail1=(3 * sn(u, 2, .4), 5 * sn(u, 1, .1), 0), tail2=(4 * sn(u, 2, .3), 7 * sn(u, 1, 0), 0),
        ear_L=(5 * sn(u, 2, .1), 4 * sn(u, 2), 3 * sn(u, 2, .2)), ear_R=(4 * sn(u, 2, .15), 5 * sn(u, 2, .05), 3 * sn(u, 2, .25)), legs=L)


def run(u):
    T = RUN['frames'] / 30; sp = RUN['speed'] * T * RUN['duty']; L = {}
    for n, o in (('HL', 0), ('HR', .09), ('FR', .47), ('FL', .58)):
        fr = n[0] == 'F'; d = step(u, o, RUN['duty'], sp, -.10 if fr else .02, .50 if fr else .34, dict(sink=22, pk=.42, fold=105 if fr else 78, knee=98, push=58, ease=.8), fr); d['x'] = (-.05 if n[1] == 'L' else .05)
        if fr: d['sc'] = 17 * np.clip(d['toe'][0] / (sp / 2), -1.2, 1.3) + 2
        L[n] = d
    fx = sn(u, 1, .37)                                     # + : gathered (round back), - : extended
    return dict(loc=(0, .02 * sn(u, 1, .3), -.095 + .055 * sn(u, 1, -.17) + .035 * sn(u, 2, -.60)), hips=(-6.5 * fx - .5 + 3.5 * sn(u, 1, .02), 0, 1.5 * sn(u, 1)), spine1=(4.5 * fx, 0, 0), spine2=(4 * fx, 0, 0), chest=(2.5 * fx, 0, -1.5 * sn(u, 1)),
        neck1=(-17 - 4.5 * sn(u, 1, .02) - 2 * fx, 0, 0), neck2=(-7 - 2.0 * sn(u, 1, -.04), 0, 0), neck3=(3, 0, 0), head=(17 + 3.2 * sn(u, 1, -.05) - 1.5 * fx, 0, 0), tail1=(-46 + 9 * sn(u, 1, .1), 0, 0), tail2=(-30 + 14 * sn(u, 1, 0), 0, 0),
        ear_L=(-8, -24 + 5 * sn(u), 5 * sn(u, 1, .2)), ear_R=(-8, -24 + 5 * sn(u, 1, .1), 5 * sn(u, 1, .3)), legs=L)


def still(dx=None, sc=None):
    dx = dx or {}; return {n: dict(toe=(dx.get(n, 0.), 0.), sc=(sc or {}).get(n, 0.) + 9 * dx.get(n, 0.) if n[0] == 'F' else 0.) for n in ('FL', 'FR', 'HL', 'HR')}


STAND = dict(FL=.05, FR=-.07, HL=-.12, HR=.10)


def idle(u):
    br = sn(u, 3); lk = hold(u, .14, .42, .12); rk = hold(u, .60, .84, .14)
    return dict(loc=(.016 * sn(u, 1, .1), .010 * sn(u, 1, .3), -.022 + .005 * br), hips=(0, 0, .7 * sn(u, 1, .1)), spine2=(.35 * br, 0, -.4 * sn(u, 1, .1)), chest=(.35 * br, 0, 0),
        neck1=(-4 - .8 * br + 2 * lk, 6 * lk - 5 * rk, 0), neck2=(-2 + 1.5 * lk - 3 * rk, 9 * lk - 8 * rk, 0), neck3=(0, 10 * lk - 9 * rk, 0), head=(2 + 1.2 * br - 2 * lk + 1 * rk, 15 * lk - 13 * rk, 3 * lk - 3 * rk),
        ear_L=(14 * bump(u, .30, .05) - 10 * rk, -18 * bump(u, .50, .025) - 18 * bump(u, .54, .025) + 6 * sn(u, 2), 7 * bump(u, .52, .05)), ear_R=(10 * lk, -20 * bump(u, .10, .025) - 14 * bump(u, .72, .03) + 5 * sn(u, 2, .4), 7 * bump(u, .11, .04)),
        tail1=(-9 * bump(u, .47, .06), 16 * (bump(u, .455, .018) - bump(u, .475, .018) + bump(u, .495, .018)), 0), tail2=(-8 * bump(u, .47, .06), 20 * (bump(u, .462, .018) - bump(u, .482, .018) + bump(u, .502, .018)), 0),
        lid=max(bump(u, .135, .022), bump(u, .59, .022), bump(u, .625, .02)), jaw=(-2.2 * max(0, sn(u, 9)) * hold(u, .44, .58, .06), 1.5 * sn(u, 9, .2) * hold(u, .44, .58, .06), 0), legs=still(STAND))


def graze(u):
    ch = sn(u, 10); up = hold(u, .72, .86, .10); mv = sn(u, 1, .1); pull = bump(u, .22, .05) + bump(u, .46, .05)
    L = still(dict(FL=.27, FR=-.20, HL=-.10, HR=.12)); L['FL']['sc'] = 9; L['FR']['sc'] = -7; L['FL']['c'] = 0
    return dict(loc=(.012 * mv, .03, -.075 + .003 * sn(u, 3)), hips=(-1.5, 0, .5 * mv), spine1=(-1, 0, 0), spine2=(-2 + .3 * sn(u, 3), 0, 0), chest=(-7 + 1.2 * up, 1.5 * mv, 0),
        neck1=(-48 + 2.5 * up + 1.0 * pull, 5 * mv, 0), neck2=(-43 + 4 * up + 1.2 * pull, 5 * mv, 0), neck3=(-29 + 5 * up, 4 * mv, 0), head=(36 + 7 * up + 4 * pull + .5 * ch, 4 * mv, 0), jaw=(-3.6 * (.5 + .5 * ch), 2.4 * sn(u, 5), 0),
        ear_L=(8 * up, -8 - 20 * bump(u, .33, .025) - 16 * bump(u, .37, .025), 6 * bump(u, .35, .04)), ear_R=(6 * up, -8 - 20 * bump(u, .62, .025) - 12 * bump(u, .90, .03), 6 * bump(u, .62, .04)),
        tail1=(-6 * bump(u, .55, .08), 17 * (bump(u, .53, .018) - bump(u, .55, .018) + bump(u, .57, .018) - bump(u, .59, .018)), 0), tail2=(0, 22 * (bump(u, .537, .018) - bump(u, .557, .018) + bump(u, .577, .018) - bump(u, .597, .018)), 0),
        lid=.12 + .88 * max(bump(u, .28, .024), bump(u, .70, .024)), legs=L)


def alert(u):
    br = sn(u, 4); a = hold(u, .22, .52, .07); b = hold(u, .62, .90, .07)
    return dict(loc=(0, .035 + .004 * sn(u), -.006 + .003 * br), hips=(.8, 0, 0), spine2=(.4 * br, 0, 0), chest=(1.2 + .3 * br, 0, 0), neck1=(7 - .5 * br, 5 * a - 4 * b, 0), neck2=(6, 7 * a - 6 * b, 0), neck3=(3, 9 * a - 8 * b, 0), head=(-6 + .8 * br + 2 * a, 12 * a - 11 * b, 2.5 * a - 2.5 * b),
        ear_L=(-8 * b, 17 - 12 * bump(u, .57, .03) - 9 * b, -5), ear_R=(-8 * a, 17 - 12 * bump(u, .17, .03) - 9 * a, -5), tail1=(-30 + 2 * br, 7 * (bump(u, .555, .03) - bump(u, .595, .03)), 0), tail2=(-22, 9 * (bump(u, .565, .03) - bump(u, .605, .03)), 0), lid=max(bump(u, .56, .035), 0), legs=still(dict(FL=.03, FR=-.04, HL=-.08, HR=.05)))


CLIPS = dict(idle=(idle, 180, 2), graze=(graze, 180, 2), alert=(alert, 120, 2), walk=(walk, WALK['frames'], 1), run=(run, RUN['frames'], 1))
