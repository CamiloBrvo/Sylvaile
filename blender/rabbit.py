"""Wild rabbit -> public/models/rabbit.glb + blender/rabbit.blend
Run: Blender -b --factory-startup -P blender/rabbit.py ; previews: blender/fox_render.py -- rabbit still face clip:run check
Space: +X left, +Y up, +Z forward. Modelled half standing (legs open), every clip folds it back. Tools in fox_lib.py"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fox_lib import *

# ------------------------------------------------------------------ skeleton
BONES = {
    'root': ((0, 0, 0), (0, 0, .08), None),
    'hips': ((0, .285, -.20), (0, .29, -.12), 'root'), 'spine1': ((0, .29, -.11), (0, .29, -.02), 'hips'), 'spine2': ((0, .29, -.02), (0, .285, .07), 'spine1'), 'chest': ((0, .285, .07), (0, .30, .16), 'spine2'),
    'neck1': ((0, .30, .16), (0, .345, .215), 'chest'), 'neck2': ((0, .345, .215), (0, .392, .262), 'neck1'), 'head': ((0, .392, .262), (0, .392, .40), 'neck2'),
    'nose': ((0, .398, .395), (0, .395, .45), 'head'), 'jaw': ((0, .385, .30), (0, .362, .42), 'head'),
    'ear.L': ((.028, .468, .272), (.048, .560, .250), 'head'), 'ear2.L': ((.048, .560, .250), (.070, .680, .220), 'ear.L'), 'lid.L': ((.050, .432, .345), (.07, .432, .35), 'head'),
    'tail1': ((0, .305, -.325), (0, .375, -.385), 'hips'),
    'scap.L': ((.040, .325, .105), (.052, .240, .205), 'chest'), 'arm.L': ((.052, .240, .205), (.058, .165, .135), 'scap.L'), 'fore.L': ((.058, .165, .135), (.045, .060, .188), 'arm.L'),
    'hand.L': ((.045, .060, .188), (.043, .019, .207), 'fore.L'), 'ftoe.L': ((.043, .019, .207), (.043, .011, .248), 'hand.L'),
    'thigh.L': ((.062, .285, -.20), (.098, .190, -.080), 'hips'), 'shin.L': ((.098, .190, -.080), (.082, .135, -.262), 'thigh.L'), 'meta.L': ((.082, .135, -.262), (.079, .021, -.158), 'shin.L'), 'toe.L': ((.079, .021, -.158), (.079, .012, -.095), 'meta.L'),
}
J = lambda *l: [(BONES[n][0], n, w) for n, w in l]
SPINE = J(('hips', 0), ('spine1', .055), ('spine2', .055), ('chest', .055), ('neck1', .045), ('neck2', .032), ('head', .028)); TAIL = J(('hips', 0), ('tail1', .018))
FLEG = J(('scap.L', 0), ('arm.L', .03), ('fore.L', .024), ('hand.L', .016), ('ftoe.L', .011)); HLEG = J(('thigh.L', 0), ('shin.L', .035), ('meta.L', .022), ('toe.L', .014))
HEAD = J(('head', 0)); JAW = J(('jaw', 0)); MUZC = J(('head', 0), ('nose', .022)); EARB = [(V(.024, .43, .28), 'head', 0), (V(.030, .474, .271), 'ear.L', .018), (V(.048, .560, .250), 'ear2.L', .045)]

# ------------------------------------------------------------------ body
EARS = Ear((.027, .458, .275), (.20, 1, -.26), (.80, .0, .62), .205, .040, cup=.85, th=.0072, prof=(3.2, .75), k=.02, sink=.035, chain=EARB, lean=.10)
EYE = Eye((.0475, .432, .344), .0215, (.95, .10, .30), .16, 1.04, .72, .62)
up = lambda rows, d=.06: [(a, b + d, *c) for a, b, *c in rows]
TORSO = Loft(up([(0, .195, -.335, .055, .066), (0, .205, -.285, .098, .112), (0, .215, -.19, .124, .140), (0, .218, -.07, .122, .138), (0, .212, .05, .107, .120), (0, .212, .14, .092, .104), (0, .222, .205, .060, .070)]), k=0, chain=SPINE, n=26, flow=-1, drop=.3, name='torso')
NECK = Loft(up([(0, .235, .12, .082, .092), (0, .280, .19, .074, .082), (0, .318, .240, .066, .070), (0, .340, .272, .058, .060)]), k=.05, chain=SPINE, n=12, flow=-1, drop=.4, name='neck')
SKULL = Loft(up([(0, .348, .252, .052, .058), (0, .366, .295, .062, .067), (0, .363, .338, .060, .065), (0, .348, .376, .046, .050), (0, .336, .402, .033, .036)]), k=.03, chain=HEAD, n=14, flow=-1, drop=.1, name='skull')
MUZ = Loft(up([(0, .342, .375, .037, .036), (0, .333, .405, .029, .030), (0, .331, .427, .0215, .023), (0, .332, .439, .013, .014)]), k=.03, chain=MUZC, n=10, flow=-1, name='muzzle')
WHISK = Ball((.0135, .378, .426), (.0165, .0155, .0185), (0, .3, 0), k=.014, chain=MUZC, name='pad')
JAWP = Loft(up([(0, .322, .290, .038, .034), (0, .306, .350, .030, .024), (0, .298, .390, .018, .0155), (0, .300, .412, .0110, .0105)]), k=.012, chain=JAW, n=10, flow=-1, name='jaw')
CHEEK = Ball((.036, .386, .318), (.030, .040, .046), k=.03, chain=HEAD, flow=(.4, -.4, -.8), name='cheek')
NOSE = Ball((0, .4010, .4500), (.0120, .0080, .0075), (-.35, 0, 0), k=.004, chain=J(('nose', 0)), name='nose'); NOSTRIL = V(.0062, .3990, .4570)
SHO = Loft([(.040, .325, .10, .030, .050), (.056, .275, .155, .040, .062), (.061, .225, .180, .037, .054), (.062, .175, .155, .030, .040)], k=.05, chain=FLEG, n=10, name='sho')
LEG_F = Loft([(.058, .215, .185, .030, .044), (.060, .165, .150, .027, .036), (.055, .125, .158, .0205, .0255), (.048, .085, .178, .0165, .0190), (.045, .058, .189, .0165, .0175), (.044, .034, .200, .0160, .0165), (.043, .021, .218, .0185, .0155), (.043, .015, .234, .0145, .0095)], k=.03, chain=FLEG, n=20, name='fleg')
LEG_H = Loft([(.060, .290, -.215, .050, .108), (.086, .262, -.165, .062, .112), (.102, .222, -.115, .053, .088), (.106, .190, -.098, .040, .058), (.102, .168, -.150, .0305, .040), (.092, .150, -.210, .0225, .028), (.083, .134, -.258, .0195, .023), (.081, .098, -.232, .0185, .0205), (.080, .058, -.194, .0190, .0190), (.079, .028, -.162, .0205, .0185), (.079, .019, -.130, .0205, .0145), (.079, .015, -.112, .016, .010)], k=.05, chain=HLEG, n=34, name='hleg')
FT = [(.043 + dx, .0115, .243 + dz, yaw) for dx, dz, yaw in ((-.0135, -.004, -.15), (-.0046, .006, -.03), (.0050, .006, .05), (.0140, -.004, .2))]; HT = [(.079 + dx, .0120, -.104 + dz, yaw) for dx, dz, yaw in ((-.0155, -.006, -.12), (-.0053, .006, -.03), (.0055, .006, .04), (.0158, -.006, .16))]
ftoe = [Ball((x, y, z), (.0070, .0105, .0165), (0, w, 0), k=.004, chain=FLEG, flow=(0, -.3, 1), name='paw') for x, y, z, w in FT]; htoe = [Ball((x, y, z), (.0080, .0110, .0215), (0, w, 0), k=.004, chain=HLEG, flow=(0, -.3, 1), name='paw') for x, y, z, w in HT]
SCUT = Loft([(0, .290, -.318, .022, .020), (0, .322, -.352, .034, .028), (0, .358, -.375, .030, .024), (0, .384, -.386, .013, .011)], k=.02, chain=TAIL, n=10, name='scut')


def cuts(P, d):
    q = P - NOSTRIL.astype(F); d = smax(d, -ell(q[:, 0], q[:, 1], q[:, 2], .0030, .0018, .004), .0015)
    x, y, z = P.T; m = np.maximum(np.abs(x) - .0007, np.maximum(y - .3945, .376 - y)); return np.where(z > .42, smax(d, -np.maximum(m, .438 - z), .003), d)          # split upper lip


BODY = Body([TORSO, NECK, SHO, LEG_F, LEG_H, SKULL, MUZ, CHEEK, WHISK, EARS, SCUT] + ftoe + htoe + [NOSE, JAWP], EYE, lid=1.14, cuts=cuts); BODY.ascale = .5

# ------------------------------------------------------------------ colours
BROWN, DARK, BUFF, PALE, RUSTY, WHITE = rgb('84705a'), rgb('3a3028'), rgb('ab9677'), rgb('ddd3c2'), rgb('9a6a44'), rgb('f2eee6')


def paint(P, N, D):
    x, y, z = P.T; n1 = fbm3(P, 14, 1); n2 = fbm3(P, 48, 5, 2); s1 = lic(P, D, 420, .009, 9, 1); s2 = lic(P, D, 230, .018, 9, 2); jag = .6 * s2 + .4 * s1 + .3 * n2; un = N[:, 1]; w = lambda a, b, v, j=0.: ss(a, b, v + j * jag)
    c = np.ones((len(P), 3), F) * BROWN; c = mix(c, BUFF, .7 * w(.35, -.5, un + .2 * n1, .25)); c = mix(c, DARK, .55 * w(.2, 1., un + .25 * n1, .25)); c = mix(c, DARK, .26 * ss(-.2, 1.4, s1 + .4 * n2)); c = mix(c, PALE, .07 * ss(.4, 1.4, s2 - .3 * n1))      # agouti ticking
    c = mix(c, RUSTY, .48 * ss(.13, .19, z) * ss(.275, .235, z) * ss(-.1, .5, un) * ss(.06, .02, np.abs(x)))                    # nape
    belly = w(-.45, -.85, un, .2) * ss(-.31, -.26, z) * ss(.20, .14, z) * ss(.06, .10, y) * ss(.095, .07, np.abs(x)); c = mix(c, WHITE, .85 * belly); c = mix(c, PALE, .55 * w(-.2, -.7, un, .2) * ss(.14, .2, z) * ss(.36, .33, y))
    hd = ss(.262, .285, z) * ss(.33, .35, y); c = mix(c, BUFF, .40 * hd * ss(.44, .40, y)); chin = w(.374, .358, y, .006) * hd; c = mix(c, WHITE, .8 * chin); c = mix(c, PALE, .55 * ss(.410, .435, z) * ss(.402, .386, y + .003 * jag)); c = mix(c, DARK, .22 * hd * ss(.38, .43, z) * ss(.40, .42, y))
    l, cz = EYE.lens(P); de = np.where(cz > 0, l, 9); c = mix(c, PALE, .70 * ss(.018, .008, de + .002 * jag)); c = mix(c, DARK * .4, ss(.0058, .0028, de))
    nd = NOSE.d(P); c = mix(c, rgb('5b4038'), ss(.0045, .0015, nd)); q = np.linalg.norm(P - NOSTRIL.astype(F), axis=1); c = mix(c, V(.05, .03, .03), ss(.0036, .0022, q)); mouth = np.abs(MUZ.d(P) - JAWP.d(P)); c = mix(c, DARK * .7, .7 * ss(.0030, .0008, mouth) * ss(.385, .41, z) * ss(.386, .378, y))
    c = mix(c, DARK * .7, .6 * ss(.0018, .0006, np.abs(x)) * ss(.434, .440, z) * ss(.396, .390, y))
    u, v, ww = EARS.loc(P); W = EARS.width(u); g = ww - EARS.sheet(u, v); on = ss(.010, .035, u) * ss(.024, .016, np.abs(g)) * (np.abs(v) < W + .015); inn = ss(-.0050, -.0022, g) * on; back = on - inn
    c = mix(c, BROWN * 1.04, .5 * back); c = mix(c, DARK * .55, back * w(.135, .195, u, .012)); e = np.abs(v) / np.maximum(W, .005); pink = mix(np.ones_like(c) * rgb('c79a86'), rgb('8f5f50'), ss(.6, 0, e) * ss(.12, .02, u)); pink = mix(pink, PALE, .75 * ss(.45, .95, e + .15 * s2)); c = mix(c, pink, inn); c = mix(c, DARK * .7, .75 * on * ss(.72, 1., e) * ss(.150, .185, u))
    ft = ss(.085, .04, y); c = mix(c, BUFF * 1.02, .75 * ft); gp = np.stack([b.d(P) for b in ftoe + htoe], 1); gp.sort(1); c = mix(c, DARK, .7 * np.where(gp[:, 0] < .010, ss(.0020, .0003, gp[:, 1] - gp[:, 0]), 0) * ss(.028, .018, y))
    sc = ss(.006, .001, SCUT.d(P)) * ss(.010, .020, -z - .315) * ss(.285, .300, y); white = w(.25, -.15, N[:, 1] * .4 + N[:, 2] * 1.0 + .35, .15); c = mix(c, mix(np.ones_like(c) * DARK * 1.1, WHITE, white), sc)
    f = ss(.003, .006, de) * ss(.001, .004, nd); return c * (1 + (.05 * s1 + .05 * s2 + .08 * n1) * f)[:, None]


def fur(P, N):
    P = P.astype(F); x, y, z = P.T; f = np.full(len(P), .55, F); f = f + (.45 - f) * ss(.5, .95, N[:, 1]); f = f + (.85 - f) * ss(.08, .17, z) * ss(.20, .27, y); f = f + (.70 - f) * ss(-.24, -.32, z)
    f = f + (.16 - f) * ss(.17, .09, y) * np.where(z < 0, ss(-.06, -.10, z) * ss(.155, .10, y), 1); f = f * (ss(.010, .030, y) * .8 + .2)
    hd = ss(.255, .285, z) * ss(.33, .35, y); fh = np.full(len(P), .34, F); ck = np.exp(-(((P - V(.045, .375, .295).astype(F)) / V(.04, .035, .035).astype(F)) ** 2).sum(1)); fh = fh + (.80 - fh) * np.clip(1.4 * ck, 0, 1); fh = fh + (.15 - fh) * ss(.385, .435, z); f = f + (fh - f) * hd
    u, v, ww = EARS.loc(P); g = ww - EARS.sheet(u, v); on = ss(-.005, .025, u) * ss(.03, .018, np.abs(g)); f = f + (np.where(g > -.0032, 0., .14) - f) * on; f = f + (1 - f) * ss(.008, .002, SCUT.d(P)) * ss(-.322, -.345, z)
    l, cz = EYE.lens(P); f = f * np.where(cz > 0, ss(.004, .018, l), 1); f = f * ss(.002, .010, NOSE.d(P)); mouth = np.abs(MUZ.d(P) - JAWP.d(P)); return f * np.where((z > .385) & (y < .386), ss(.001, .006, mouth), 1)


def moist(P): return NOSE.d(P.astype(F)) < .0022


def extra(parts, m):
    claws(parts, [((x, y - .003, z + .0135), (w * .8, -.4, 1), .0105, .0024) for x, y, z, w in FT] + [((x, y - .003, z + .0185), (w * .8, -.35, 1), .0125, .0027) for x, y, z, w in HT], m['lid_uv'], m['W'], m['P'], m['names'], 4)


# ------------------------------------------------------------------ clips
RIG = Rig(BONES); FLAT = -.76


def ears(E, base=0., l=0., r_=0., tw=0., tw2=0.):
    """base pitch (negative: laid back), l / r_ extra pitch, tw outward twist"""
    for s, d, t in (('L', l, tw), ('R', r_, -tw2)): E['ear.' + s] = (base + d, t, 0); E['ear2.' + s] = ((base + d) * .35, 0, 0)


def blink(E, *b): E['lid.L'] = E['lid.R'] = (1.5 * max(b), 0, 0)


def twitch(E, p, n, on=1.): a = on * (.5 + .5 * sn(p, n)); E['nose'] = (-.16 * a, 0, 0)


def base(p, br=.012, k=3):
    """crouched on flat hind feet: pelvis low, chest a little higher"""
    b = sn(p, k); return {'hips': (-.30, 0, 0), 'spine1': (.15 + br * .4 * b, 0, 0), 'spine2': (.13, 0, 0), 'chest': (.04 - br * b, 0, 0), 'neck1': (-.10, 0, 0), 'neck2': (-.06, 0, 0), 'head': (.12, 0, 0), 'scap.L': (.10, 0, 0), 'scap.R': (.10, 0, 0)}


FOLD = dict(HL=(.010, 0, .035, FLAT, 0, .10), HR=(.010, 0, .035, FLAT, 0, .10)); LOW = -.082


def idle(p):
    E = base(p); lk = .4 * (bump(p, .32, .10, .05) - .7 * bump(p, .74, .10, .05)); E['neck2'] = (-.06, lk * .4, 0); E['head'] = (.12 + .02 * sn(p), lk * .6, .1 * lk); twitch(E, p, 20, .3 + .7 * (bump(p, .15, .12, .06) + bump(p, .6, .14, .08)))
    ears(E, -.12, .22 * bump(p, .22, .035), .25 * bump(p, .66, .035), .5 * bump(p, .45, .06, .02), .5 * bump(p, .85, .06, .02)); blink(E, bump(p, .28, .022, .005), bump(p, .7, .022, .005)); E['tail1'] = (.10 * bump(p, .5, .03), 0, 0)
    return quad(RIG, E, (0, LOW + .002 * sn(p, 3), 0), dict(FOLD, FL=(0, 0, -.030, 0, 0), FR=(0, 0, -.040, 0, 0)))


def graze(p):
    E = base(p); ch = sn(p, 12); lift = bump(p, .55, .12, .05); E['hips'] = (-.20, 0, 0); E['chest'] = (.12, 0, 0); E['neck1'] = (.36 - .30 * lift, .10 * sn(p), 0); E['neck2'] = (.36 - .22 * lift, .10 * sn(p), 0); E['head'] = (.22 - .10 * lift + .015 * ch, .08 * sn(p, 1, .1), 0); E['jaw'] = (.10 + .08 * ch, .03 * sn(p, 6), 0); twitch(E, p, 24, .7)
    ears(E, -.40, .20 * bump(p, .2, .04), .22 * bump(p, .8, .04), .3 * bump(p, .4, .08), .3 * lift); blink(E, bump(p, .1, .024, .005), bump(p, .5, .024, .005)); return quad(RIG, E, (0, LOW, .004 * sn(p)), dict(FOLD, FL=(0, 0, -.005, 0, 0), FR=(0, 0, -.018, 0, 0)))


def alert(p):
    b = sn(p, 4); lk = .45 * (bump(p, .3, .08, .1) - .9 * bump(p, .72, .08, .1)); E = {'hips': (-.72, 0, 0), 'spine1': (-.10, 0, 0), 'spine2': (-.06 + .008 * b, 0, 0), 'chest': (.05 - .012 * b, 0, 0), 'neck1': (.12, lk * .3, 0), 'neck2': (.22, lk * .3, 0), 'head': (.42, lk * .5, .06 * lk), 'scap.L': (.55, 0, 0), 'scap.R': (.55, 0, 0), 'tail1': (.35, 0, 0)}
    twitch(E, p, 22, .9); ears(E, .10, .06 * sn(p, 2), .06 * sn(p, 2, .3), .55 * bump(p, .55, .06, .03), .6 * bump(p, .12, .06, .03)); blink(E, bump(p, .5, .022, .005)); y = .165 + .004 * b
    return quad(RIG, E, (0, -.110, -.02), dict(HL=(.012, 0, .035, FLAT, 0, .14), HR=(.012, 0, .035, FLAT, 0, .14), FL=(-.006, y, -.085, .95, .55), FR=(-.006, y - .008, -.080, .95, .6)))


RUN = dict(T=12, duty=.24, A=.165); RUN['v'] = 2 * RUN['A'] / (RUN['duty'] * RUN['T'] / FPS)


def run(p):
    f, E = {}, {}
    for k, ph in (('HL', .0), ('HR', .025), ('FL', .50), ('FR', .58)):
        fr = k[0] == 'F'; z, y, pit, toe, st = gait(p, ph, RUN['duty'], RUN['A'], RUN['A'], .075 if fr else .10, 0, .75 if fr else .85, .8 if fr else -.35, 1.0, toe_len=.075)
        f[k] = (0, y, z + (-.005 if fr else .085), pit + (0 if fr else -.42 * (1 - float(ss(.10, .24, (p - ph) % 1)) + float(ss(.45, .95, (p - ph) % 1)))), toe)
        if fr: E['scap.' + k[1]] = (-1.6 * z, 0, 0)
    c = math.cos(TAU * (p - .97)); E.update({'hips': (-.38 * c - .05 + .12 * sn(p, 1, -.05), 0, 0), 'spine1': (.26 * c, 0, 0), 'spine2': (.26 * c, 0, 0), 'chest': (.20 * c, 0, 0), 'neck1': (-.16 * c - .05, 0, 0), 'neck2': (-.12 * c, 0, 0), 'head': (.10 - .10 * c - .06 * sn(p), 0, 0), 'tail1': (.15 * sn(p), 0, 0)})
    ears(E, -.55 + .16 * sn(p, 1, -.25), .03 * sn(p), 0, -.15, -.15); return quad(RIG, E, (0, -.030 + .038 * math.cos(TAU * (p - .37)), .02 * c), f)


CLIPS = dict(idle=(150, idle), graze=(120, graze), alert=(150, alert), run=(RUN['T'], run))

if __name__ == '__main__':
    AX = (axis(-.0055, .165, [(-1, .075, .0026)], .0040), axis(-.004, .705, [(-.02, .040, .0026), (.345, .49, .0026)], .0042), axis(-.415, .480, [(-.15, -.06, .0030), (.20, .48, .0026)], .0046))
    face = lambda P: (P[:, 2] > .30) & (P[:, 1] > .335) & (P[:, 1] < .475); ear = lambda P: P[:, 1] >= .475; paw = lambda P: P[:, 1] < .034; rest = lambda P: ~(face(P) | ear(P) | paw(P))
    assemble('rabbit', dict(body=BODY, rig=RIG, axes=AX, ks=.017, regions=[(face, 1300), (ear, 560), (paw, 1000), (rest, 1500)], paint=paint, fur=fur, moist=moist, extra=extra, clips=CLIPS, lid_colour=rgb('6b5846'),
             eye_paint=dict(pal=dict(white=rgb('1a110c'), **{'in': rgb('4a2a14')}, out=rgb('6b4020'), glow=rgb('8a5a30'), ring=rgb('140b07'), pupil=rgb('050303')), slit=(.56, .60), iris=.93)))
    log('run %.2f u/s' % RUN['v'])
