"""Red fox -> public/models/fox.glb + blender/fox.blend
Run: Blender -b --factory-startup -P blender/fox.py ; previews: blender/fox_render.py -- fox still face clip:walk check
Space: +X left, +Y up, +Z forward, 0.85 at the shoulder. Tools in fox_lib.py"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fox_lib import *

# ------------------------------------------------------------------ skeleton
PV0, PV, HS = V(0, .975, .615), V(0, .956, .580), 1.13                       # the head is drawn at natural size then enlarged a little around the nape
hp = lambda p: tuple(PV + (np.array(p, float) - PV0) * HS)
hl = lambda rows: [hp(q[:3]) + (q[3] * HS, q[4] * HS) for q in rows]
BONES = {
    'root': ((0, 0, 0), (0, 0, .15), None),
    'hips': ((0, .72, -.36), (0, .72, -.22), 'root'),
    'spine1': ((0, .73, -.20), (0, .73, -.02), 'hips'), 'spine2': ((0, .73, -.02), (0, .73, .16), 'spine1'), 'chest': ((0, .73, .16), (0, .76, .36), 'spine2'),
    'neck1': ((0, .76, .36), (0, .86, .48), 'chest'), 'neck2': ((0, .86, .48), (0, .966, .580), 'neck1'), 'head': ((0, .966, .580), hp((0, .965, .93)), 'neck2'),
    'jaw': (hp((0, .945, .70)), hp((0, .915, .88)), 'head'),
    'ear.L': (hp((.072, 1.075, .655)), hp((.125, 1.26, .65)), 'head'), 'lid.L': (hp((.0585, 1.022, .766)), hp((.085, 1.03, .79)), 'head'),
    'tail1': ((0, .745, -.47), (0, .705, -.60), 'hips'), 'tail2': ((0, .705, -.60), (0, .62, -.74), 'tail1'), 'tail3': ((0, .62, -.74), (0, .525, -.88), 'tail2'),
    'tail4': ((0, .525, -.88), (0, .445, -1.03), 'tail3'), 'tail5': ((0, .445, -1.03), (0, .40, -1.19), 'tail4'), 'tail6': ((0, .40, -1.19), (0, .39, -1.36), 'tail5'),
    'scap.L': ((.055, .80, .25), (.085, .60, .40), 'chest'), 'arm.L': ((.085, .60, .40), (.092, .47, .275), 'scap.L'), 'fore.L': ((.092, .47, .275), (.082, .20, .30), 'arm.L'),
    'hand.L': ((.082, .20, .30), (.082, .052, .318), 'fore.L'), 'ftoe.L': ((.082, .052, .318), (.084, .025, .40), 'hand.L'),
    'thigh.L': ((.075, .70, -.36), (.100, .47, -.215), 'hips'), 'shin.L': ((.100, .47, -.215), (.088, .250, -.500), 'thigh.L'),
    'meta.L': ((.088, .250, -.500), (.084, .050, -.415), 'shin.L'), 'toe.L': ((.084, .050, -.415), (.086, .025, -.33), 'meta.L'),
}
J = lambda *l: [(BONES[n][0], n, w) for n, w in l]
SPINE = J(('hips', 0), ('spine1', .09), ('spine2', .09), ('chest', .10), ('neck1', .09), ('neck2', .06), ('head', .055))
TAIL = J(('hips', 0), ('tail1', .05), ('tail2', .06), ('tail3', .06), ('tail4', .06), ('tail5', .06), ('tail6', .06))
FLEG = J(('chest', 0), ('scap.L', .0), ('arm.L', .05), ('fore.L', .05), ('hand.L', .03), ('ftoe.L', .022))[1:]
HLEG = J(('hips', 0), ('thigh.L', .07), ('shin.L', .055), ('meta.L', .032), ('toe.L', .022))[1:]
HLEG[0] = (V(.075, .70, -.36), 'thigh.L', 0)
HEAD = [(V(0, .966, .580), 'head', 0)]; JAW = [(V(*hp((0, .945, .70))), 'jaw', 0)]; EARB = [(V(*hp((.072, 1.0, .655))), 'head', 0), (V(*hp((.080, 1.095, .653))), 'ear.L', .028)]

# ------------------------------------------------------------------ body
EAR = Ear(hp((.073, 1.070, .652)), (.30, 1, -.04), (.42, .05, 1), .205, .092, cup=.62, th=.0105, prof=(1.55, .85), k=.03, sink=.05, chain=EARB, lean=.05)
EYE = Eye(hp((.0605, 1.015, .762)), .0250, (.72, .08, .70), .34, 1.06, .54, .43)


def toes(x, y, z, k=.010, s=1.):
    out = []
    for dx, dz, yaw in ((-.0315, -.010, -.18), (-.0112, .015, -.04), (.0118, .015, .06), (.032, -.010, .22)):
        out.append((x + dx * s, y, z + dz * s, yaw))
    return out


LEG_F = Loft([(.086, .62, .36, .052, .088), (.093, .53, .315, .052, .078), (.095, .465, .280, .048, .062), (.092, .40, .279, .041, .052), (.087, .32, .286, .033, .040), (.083, .25, .295, .0275, .0325), (.082, .200, .302, .0305, .0345), (.082, .165, .303, .0285, .032), (.082, .115, .308, .0255, .0285), (.082, .070, .318, .031, .032), (.083, .040, .342, .039, .030), (.084, .028, .366, .032, .018)], k=.05, chain=FLEG, n=26, name='fleg')
SHO = Loft([(.055, .78, .235, .046, .075), (.086, .70, .315, .060, .100), (.094, .61, .365, .058, .092), (.096, .52, .31, .050, .070)], k=.065, chain=FLEG, n=12, name='sho')
LEG_H = Loft([(.072, .71, -.35, .068, .136), (.094, .60, -.310, .077, .144), (.105, .505, -.265, .069, .116), (.105, .425, -.285, .052, .082), (.098, .350, -.368, .0365, .054), (.090, .285, -.452, .0265, .037), (.087, .242, -.490, .0275, .033), (.086, .195, -.478, .0265, .030), (.085, .130, -.450, .0245, .028), (.084, .072, -.420, .031, .032), (.085, .040, -.390, .038, .029), (.086, .028, -.366, .031, .018)], k=.07, chain=HLEG, n=30, name='hleg')
ELB = Ball((.100, .478, .228), (.024, .034, .028), (.3, 0, 0), k=.05, chain=FLEG, flow=(0, -1, -.3), name='elbow')
HOCK = Ball((.088, .275, -.508), (.0165, .040, .018), (.5, 0, 0), k=.05, chain=HLEG, flow=(0, -1, 0), name='hock')
ftoe = [Ball((x, y, z), (.0158, .0195, .034), (0, yaw, 0), k=.006, chain=FLEG, flow=(0, -.3, 1), name='paw') for x, y, z, yaw in toes(.084, .0205, .392)]
htoe = [Ball((x, y, z), (.0152, .0190, .033), (0, yaw, 0), k=.006, chain=HLEG, flow=(0, -.3, 1), name='paw') for x, y, z, yaw in toes(.086, .0200, -.340)]
TORSO = Loft([(0, .690, -.520, .062, .074), (0, .688, -.455, .100, .118), (0, .682, -.35, .116, .142), (0, .672, -.20, .118, .146), (0, .660, -.05, .122, .156), (0, .652, .10, .128, .170), (0, .652, .24, .132, .180), (0, .668, .36, .124, .172), (0, .700, .45, .098, .138), (0, .728, .50, .06, .09)], k=0, chain=SPINE, n=30, flow=-1, drop=.35, name='torso')
NECK = Loft([(0, .725, .28, .122, .160), (0, .768, .40, .126, .164), (0, .832, .49, .121, .150), (0, .905, .560, .112, .128), (0, .960, .605, .096, .098)], k=.07, chain=SPINE, n=16, flow=-1, drop=.5, name='neck')
SKULL = Loft(hl([(0, .998, .615, .078, .078), (0, 1.018, .665, .097, .085), (0, 1.018, .715, .096, .080), (0, 1.000, .758, .074, .066), (0, .978, .795, .048, .046)]), k=.05, chain=HEAD, n=14, flow=-1, drop=.15, name='skull')
MUZ = Loft(hl([(0, .982, .755, .056, .048), (0, .967, .805, .040, .0345), (0, .957, .855, .0310, .0275), (0, .951, .905, .0260, .0235), (0, .950, .942, .0200, .0200)]), k=.035, chain=HEAD, n=14, flow=-1, drop=.1, name='muzzle')
JAWP = Loft(hl([(0, .950, .700, .050, .038), (0, .934, .775, .037, .024), (0, .926, .835, .0245, .0165), (0, .925, .885, .0180, .0135), (0, .928, .912, .0125, .0105)]), k=.007, chain=JAW, n=12, flow=-1, name='jaw')
CHEEK = Ball(hp((.082, .960, .668)), (.056, .066, .088), (.35, -.45, 0), k=.05, chain=HEAD, flow=(.55, -.45, -.8), name='cheek')
BROW = Ball(hp((.048, 1.051, .748)), (.032, .017, .034), (.35, .35, -.3), k=.03, chain=HEAD, name='brow')
NOSE = Ball(hp((0, .9605, .955)), (.0195, .0155, .016), (-.25, 0, 0), k=.006, chain=HEAD, name='nose')
NOSTRIL = V(*hp((.0085, .9595, .9665)))
TAILP = Loft([(0, .725, -.45, .040, .042), (0, .710, -.545, .036, .037), (0, .655, -.65, .052, .053), (0, .570, -.79, .096, .097), (0, .482, -.93, .126, .126), (0, .412, -1.07, .134, .134), (0, .378, -1.21, .122, .122), (0, .370, -1.32, .093, .093), (0, .372, -1.395, .056, .056), (0, .374, -1.435, .022, .022)], k=.04, chain=TAIL, n=34, name='tail')
PRIMS = [TORSO, NECK, SHO, LEG_F, LEG_H, SKULL, MUZ, CHEEK, BROW, EAR, TAILP] + ftoe + htoe + [ELB, HOCK, NOSE, JAWP]
def cuts(P, d):
    q = P - NOSTRIL.astype(F); return smax(d, -ell(q[:, 0], q[:, 1], q[:, 2], .0042, .0036, .008), .003)


BODY = Body(PRIMS, EYE, lid=1.15, cuts=cuts)

# ------------------------------------------------------------------ colours
RUST, DEEP, GOLD, CREAM, BLACK, GREY = rgb('9c5a36'), rgb('66361f'), rgb('b98f64'), rgb('efe4d2'), rgb('1d1512'), rgb('8a7a6c')
NOSEC = rgb('17120f')


def toegap(P):
    """distance to the grooves between the toes"""
    d = np.stack([b.d(P) for b in ftoe + htoe], 1); d.sort(1); return np.where(d[:, 0] < .02, d[:, 1] - d[:, 0], 9)


def paint(P, N, D):
    x, y, z = P.T; n1 = fbm3(P, 9, 1); n2 = fbm3(P, 26, 5, 2); s1 = lic(P, D, 230, .018, 9, 1); s2 = lic(P, D, 130, .035, 9, 2); jag = .75 * s2 + .45 * s1 + .3 * n2
    up = N[:, 1]; w = lambda e0, e1, v, j=0.: ss(e0, e1, v + j * jag)
    H = PV0.astype(F) + (P - PV.astype(F)) / F(HS); hx, hy, hz = H.T; tail = ss(-.50, -.60, z); c = np.ones((len(P), 3), F) * RUST
    c = mix(c, GOLD, .72 * w(.45, -.55, up + .22 * n1, .25) * (1 - tail) * ss(.68, .45, z))                              # lighter flanks
    c = mix(c, DEEP, .80 * w(.45, .98, up + .15 * n1, .2) * ss(.60, .35, z))                                            # darker back line
    c = mix(c, GREY, .42 * w(-.5, .6, n1, .5) * ss(-.18, -.40, z) * ss(.36, .52, y) * ss(-.78, -.55, z))          # grizzled rump
    # belly, chest, throat
    belly = w(-.45, -.80, up, .22) * ss(.40, .47, y) * ss(-.46, -.38, z) * ss(.5, .3, z); c = mix(c, CREAM, .9 * belly)
    yb = .80 + (z - .46) * 1.05; bib = w(.025, -.035, y - yb, .013) * ss(.40, .47, z) * ss(.105, .070, np.abs(x) + .015 * jag) * ss(.47, .54, y) * ss(.68, .64, z) * ss(.96, .92, y); c = mix(c, CREAM, bib)
    # head: white cheeks, muzzle sides, chin
    hd = ss(.60, .64, hz); line = np.interp(hz, [.60, .66, .72, .765, .80, .84, .89, .94, 1.0], [.90, .952, .978, .980, .972, .964, .960, .960, .96]).astype(F) - .016 * ss(.030, .0, np.abs(hx)) * ss(.96, .84, hz)
    c = mix(c, GOLD, .30 * hd * ss(1.0, 1.06, hy) * ss(.015, .06, np.abs(hx))); c = mix(c, DEEP, .42 * hd * ss(.70, .78, hz) * ss(.035, .004, np.abs(hx)) * ss(.94, .97, hy))
    face = w(.012, -.014, hy - line, .008) * hd; c = mix(c, CREAM, face)
    c = mix(c, CREAM, .28 * ss(.022, .004, np.linalg.norm((H - V(.047, 1.049, .776).astype(F)) * V(1, 1, .7).astype(F), axis=1)))     # pale brow spot
    tear = np.abs(hy - (.966 + (hz - .87) * -.42)); c = mix(c, DEEP * .62, .50 * ss(.017, .002, tear + .004 * jag) * ss(.785, .82, hz) * ss(.91, .86, hz) * ss(.010, .020, np.abs(hx)))
    l, cz = EYE.lens(P); de = np.where(cz > 0, l, 9); c = mix(c, DEEP * .6, .5 * ss(.017, .006, de)); c = mix(c, BLACK, ss(.0085, .0045, de))
    mouth = np.abs(MUZ.d(P) - JAWP.d(P)); under = ss(.70, .76, z) * ss(-.35, .1, N[:, 1] * -1); c = mix(c, BLACK, .85 * ss(.0045, .0015, mouth) * ss(.775, .80, hz) * ss(.956, .946, hy))
    nd = NOSE.d(P); c = mix(c, NOSEC, ss(.0085, .004, nd)); q = np.linalg.norm(P - NOSTRIL.astype(F), axis=1); c = mix(c, V(.02, .015, .015), ss(.0062, .0045, q))
    # ears
    u, v, ww = EAR.loc(P); W = EAR.width(u); g = ww - EAR.sheet(u, v); on = ss(.012, .04, u) * ss(.034, .022, np.abs(g)) * (np.abs(v) < W + .02); inn = ss(-.0075, -.003, g) * on; back = on * (1 - ss(-.0075, -.003, g))
    c = mix(c, BLACK, back * w(.045, .095, u, .02)); pink = mix(np.ones_like(c) * rgb('c9b39a'), rgb('6b4a3c'), ss(.95, .2, np.abs(v) / np.maximum(W, .01)) * ss(.17, .05, u)); fr = mix(pink, CREAM, .8 * ss(.35, .9, np.abs(v) / np.maximum(W, .01) + .25 * s2)); c = mix(c, fr, inn); c = mix(c, BLACK, .8 * on * ss(.8, 1.0, np.abs(v) / np.maximum(W, .01)) * ss(.06, .12, u) * ss(-.004, -.008, g))
    # black stockings
    fz = z > 0; sock = np.where(fz, w(.40, .27, y - .10 * N[:, 2] * 1., .03), w(.27, .13, y - .10 * N[:, 2], .03)); c = mix(c, rgb('2a1d17'), sock * .96); c = mix(c, rgb('0e0908'), .8 * sock * ss(.012, .022, y) * ss(.05, .03, y) * ss(.0035, .0005, toegap(P)))
    c = mix(c, GOLD, .5 * ss(.30, .42, y) * ss(.52, .42, y) * (~fz) * ss(-.1, -.7, N[:, 2]))
    # tail: dark guard hairs, white tip
    tz = ss(-.58, -.8, z); c = mix(c, GOLD, .50 * tz * w(.3, -.7, up, .3)); c = mix(c, DEEP * .55, .55 * tz * ss(-.4, 1.4, s2 * .5 + s1 * .4 + n1 * .6 + .4 * up + .1)); c = mix(c, DEEP * .5, .45 * tz * ss(.13, 0, np.abs(z + 1.14 + .04 * jag)))
    c = mix(c, CREAM * 1.02, w(-1.185, -1.265, z, .035))
    # hair strokes
    f = ss(.006, .012, de) * ss(.002, .006, nd); amp = (.05 * s1 + .045 * s2 + .07 * n1) * f; dark = 1 - .45 * ss(.35, .12, c.mean(1)); c = c * (1 + amp * dark)[:, None]; c = c + (np.maximum(s1, 0) * .015 * f)[:, None] * V(1, .85, .6).astype(F); return c


def fur(P, N):
    """hair length factor"""
    P = P.astype(F); x, y, z = P.T; H = PV0.astype(F) + (P - PV.astype(F)) / F(HS); hx, hy, hz = H.T
    f = np.full(len(P), .50, F); f = f + (.40 - f) * ss(.5, .95, N[:, 1])                                             # flanks, shorter back
    neck = ss(.26, .44, z) * ss(.50, .60, y); f = f + (.88 - f) * neck; f = f + (.62 - f) * ss(-.38, -.5, z) * ss(.45, .55, y)
    tl = ss(-.52, -.80, z); f = f + (1 - f) * tl
    leg = ss(.52, .30, y) * (1 - tl) * (z > -.6); f = f + (.13 - f) * leg; f = f * np.where(tl < .5, ss(.030, .075, y) * .8 + .2, 1)
    # head
    hd = ss(.625, .67, hz) * ss(.86, .91, hy); fh = np.full(len(P), .24, F); ck = np.exp(-(((H - V(.105, .955, .650).astype(F)) / V(.055, .055, .055).astype(F)) ** 2).sum(1)); fh = fh + (.85 - fh) * np.clip(1.5 * ck, 0, 1); fh = fh + (.13 - fh) * ss(.74, .81, hz); fh = fh + (.05 - fh) * ss(.86, .93, hz); f = f + (fh - f) * hd
    u, v, ww = EAR.loc(P); g = ww - EAR.sheet(u, v); on = ss(-.005, .035, u) * ss(.05, .03, np.abs(g)); f = f + (np.where(g > -.0045, 0., .16) - f) * on
    l, cz = EYE.lens(P); f = f * np.where(cz > 0, ss(.006, .030, l), 1); f = f * ss(.004, .022, NOSE.d(P)); mouth = np.abs(MUZ.d(P) - JAWP.d(P)); f = f * np.where((hz > .775) & (hy < .957), ss(.002, .012, mouth), 1); return f


def moist(P): return NOSE.d(P.astype(F)) < .0045


def extra(parts, m):
    it = [((x, y - .004, z + r_ * .86), (yaw * .8, -.32, 1), .021, .0052) for q, r_ in ((toes(.084, .0205, .392), .034), (toes(.086, .0200, -.340), .033)) for x, y, z, yaw in q]
    claws(parts, it, m['lid_uv'], m['W'], m['P'], m['names'])


# ------------------------------------------------------------------ clips
RIG = Rig(BONES); G0 = {k: (0, 0, 0, 0, 0) for k in ('FL', 'FR', 'HL', 'HR')}


def ears(E, l=(0, 0, 0), r=None):
    r = r or (l[0], -l[1], -l[2]); E['ear.L'] = l; E['ear.R'] = r


def blink(E, *b): v = max(b); E['lid.L'] = E['lid.R'] = (1.5 * v, 0, 0)


def tail(E, p, pit=0., yaw=0., k=1, lag=.09, curl=0., pw=.0):
    for i in range(6): E[f'tail{i + 1}'] = (pit * (1 - .1 * i) + curl * i + pw * sn(p, k * 2, -lag * i), yaw * (.5 + .22 * i) * sn(p, k, -lag * i), 0)


def idle(p):
    br = sn(p, 2); look = .42 * (bump(p, .30, .20, .09) - .75 * bump(p, .72, .20, .08)); E = {'spine2': (-.010 * br, 0, 0), 'chest': (.016 * br, 0, .012 * sn(p)), 'neck1': (-.03 + .012 * sn(p, 2, -.1), look * .35, 0), 'neck2': (.02, look * .3, 0), 'head': (.03 * sn(p, 1, .2) + .05 * abs(look), look * .55, .12 * look), 'jaw': (.02 + .015 * br, 0, 0)}
    ears(E, (0, .35 * bump(p, .12, .04) + .3 * look, .12 * bump(p, .15, .03)), (0, -.45 * bump(p, .52, .04) + .3 * look, -.14 * bump(p, .56, .03))); blink(E, bump(p, .2, .022, .005), bump(p, .60, .022, .005), bump(p, .655, .02, .004)); tail(E, p, .02, .10, pw=.012)
    return quad(RIG, E, (.008 * sn(p), -.004 - .003 * br, 0), dict(G0))


def sniff(p):
    q = 1.; bob = sn(p, 10) * .022 * (.5 + .5 * sn(p, 2, .1)); sw = sn(p) * .22 + .06 * sn(p, 3); E = {'hips': (.06, 0, 0), 'spine1': (.05, 0, 0), 'spine2': (.07, 0, 0), 'chest': (.10, .04 * sw, 0), 'neck1': (.66, sw * .5, 0), 'neck2': (.42 + .5 * bob, sw * .4, 0), 'head': (-.10 + bob, sw * .3, -.2 * sw), 'jaw': (.03 + .02 * sn(p, 10, .2), 0, 0)}
    ears(E, (.10, .25 * bump(p, .3, .05), 0), (.10, -.3 * bump(p, .7, .05), 0)); blink(E, bump(p, .45, .022, .005)); tail(E, p, -.03, .13, pw=.02); a = .035 * sn(p)
    return quad(RIG, E, (.01 * sn(p), -.045, .0), dict(FL=(0, 0, .05, 0, 0), FR=(0, 0, -.03, .0, 0), HL=(0, 0, -.02, 0, 0), HR=(0, 0, .04, 0, 0)))


def sit(p):
    br = sn(p, 2); lk = .5 * (bump(p, .35, .2, .1) - .6 * bump(p, .78, .16, .06)); E = {'hips': (-.98, 0, 0), 'spine1': (.08, 0, 0), 'spine2': (.14 - .008 * br, 0, 0), 'chest': (.26 + .014 * br, 0, 0), 'neck1': (.0, lk * .3, 0), 'neck2': (.12, lk * .3, 0), 'head': (.36 + .03 * sn(p, 1, .1), lk * .6, .15 * lk), 'jaw': (.02, 0, 0), 'scap.L': (.34, 0, 0), 'scap.R': (.34, 0, 0)}
    ears(E, (0, .35 * bump(p, .2, .04) + .25 * lk, 0), (0, -.4 * bump(p, .62, .04) + .25 * lk, 0)); blink(E, bump(p, .15, .022, .005), bump(p, .53, .03, .01))
    w = .05 * sn(p) + .10 * bump(p, .8, .12); drape(E, euler(*E['hips']), [math.radians(a) for a in (-4, 25, 41, 34, 22, 8)], [-(a + w * i * .5) for i, a in enumerate((.25, .70, 1.25, 1.85, 2.35, 2.75))])
    h = (.035, .011, .44, -1.27, 0, .28); return quad(RIG, E, (0, -.445 - .003 * br, .10), dict(FL=(-.012, 0, .0, 0, 0), FR=(-.012, 0, .0, 0, 0), HL=h, HR=h), strict=p == 0)


WALK = dict(T=24, duty=.62, A=.235); WALK['v'] = 2 * WALK['A'] / (WALK['duty'] * WALK['T'] / FPS)
RUN = dict(T=15, duty=.29, A=.34); RUN['v'] = 2 * RUN['A'] / (RUN['duty'] * RUN['T'] / FPS)


def walk(p):
    f, E = {}, {}
    for k, ph in (('HL', 0), ('FL', .22), ('HR', .5), ('FR', .72)):
        fr = k[0] == 'F'; z, y, pit, toe, st = gait(p, ph, WALK['duty'], WALK['A'], WALK['A'], .085 if fr else .065, 0, .55, .75 if fr else .25, .9); f[k] = (-.022, y, z + (.0 if fr else .01), pit, toe)
        if fr: E['scap.' + k[1]] = (-.75 * z, 0, 0)
    hl, fl = sn(p, 1, .06), sn(p, 1, -.16)          # left hind / left fore reach
    E.update({'hips': (.012 * sn(p, 2), -.07 * hl, .035 * sn(p, 1, -.19)), 'spine1': (0, .05 * hl, 0), 'spine2': (.012 * sn(p, 2, .2), .04 * hl, 0), 'chest': (-.012 * sn(p, 2, .1), -.05 * fl, -.03 * sn(p, 1, -.4)), 'neck1': (.12 + .03 * sn(p, 2, .1), .03 * fl, 0), 'neck2': (.02, .02 * fl, 0), 'head': (-.07 - .03 * sn(p, 2, .02), 0, .01 * hl), 'jaw': (.03, 0, 0)})
    ears(E, (.03 * sn(p, 2), 0, 0)); E['lid.L'] = (0, 0, 0); tail(E, p, .05, .10, pw=.03); return quad(RIG, E, (.012 * sn(p, 1, -.19), -.018 + .010 * sn(p, 2, -.12), 0), f)


def run(p):
    f, E = {}, {}
    for k, ph, d in (('HL', .00, .0), ('HR', .10, .0), ('FR', .44, 0), ('FL', .55, 0)):
        fr = k[0] == 'F'; z, y, pit, toe, st = gait(p, ph, RUN['duty'], RUN['A'], RUN['A'], .20 if fr else .17, 0, .85, 1.0 if fr else .15, 1.1); f[k] = (-.03, y, z + (.05 if fr else .02), pit, toe)
        if fr: E['scap.' + k[1]] = (-.85 * z, 0, 0)
    c = math.cos(TAU * (p - .93))                      # +1 gathered, -1 stretched
    E.update({'hips': (-.24 * c - .02, .02 * sn(p), .02 * sn(p)), 'spine1': (.17 * c, 0, 0), 'spine2': (.20 * c, 0, 0), 'chest': (.16 * c + .02 * sn(p), 0, 0), 'neck1': (.30 - .16 * c, 0, 0), 'neck2': (.02 - .08 * c, 0, 0), 'head': (-.20 - .05 * c, 0, 0), 'jaw': (.10 + .03 * c, 0, 0)})
    ears(E, (-.45 + .06 * sn(p, 1, .2), -.2, -.1))
    for i in range(6): E[f'tail{i + 1}'] = ((-.34 if i == 0 else -.02) * -1 + .10 * math.cos(TAU * (p - .1 - .10 * i)) + .20 * c * (i == 0), .04 * sn(p, 1, -.1 * i), 0)
    return quad(RIG, E, (0, -.045 + .050 * math.cos(TAU * 2 * (p - .93)) * .5 + .012 * c, .03 * c), f)


CLIPS = dict(idle=(150, idle), sniff=(120, sniff), sit=(150, sit), walk=(WALK['T'], walk), run=(RUN['T'], run))

if __name__ == '__main__':
    AX = (axis(-.0125, .31, [(-1, .135, .0050)], .008), axis(-.01, 1.37, [(-.02, .10, .0055), (.88, 1.37, .0050)], .0085), axis(-1.50, 1.08, [(-.45, -.30, .006), (.29, .43, .006), (.60, 1.08, .0050)], .0095))
    face = lambda P: (P[:, 2] > .70) & (P[:, 1] > .86) & (P[:, 1] < 1.10); ear = lambda P: (P[:, 1] >= 1.10); paw = lambda P: P[:, 1] < .075; leg = lambda P: (P[:, 1] >= .075) & (P[:, 1] < .50) & (P[:, 2] > -.62)
    rest = lambda P: ~(face(P) | ear(P) | paw(P) | leg(P))
    assemble('fox', dict(body=BODY, rig=RIG, axes=AX, regions=[(face, 2300), (ear, 600), (paw, 1500), (leg, 1000), (rest, 1700)], paint=paint, fur=fur, moist=moist, extra=extra, clips=CLIPS, lid_colour=rgb('8a4a22'),
             eye_paint=dict(pal=dict(white=rgb('1c120c'), **{'in': rgb('c07a1e')}, out=rgb('8a4a12'), glow=rgb('e0a648'), ring=rgb('241208'), pupil=rgb('060404')), slit=(.30, .58))))
    log('walk %.2f u/s, run %.2f u/s' % (WALK['v'], RUN['v']))
