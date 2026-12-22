"""Doe coat: the colour is a function of the 3D rest position, so the atlas seams never show. Fur = line integral convolution of solid noise along the hair flow."""
import numpy as np
import deer_shape as S
from deer_shape import sstep, unit

rgb = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)
BODY, EYEBALL, LIDS, SHELL, EAR, HOOF, NOSE = range(7)


def mix(a, b, m): return a + (b - a) * np.asarray(m, np.float32)[..., None]


def noise(P, f, seed):
    """solid value noise in [-1, 1]"""
    g = np.random.default_rng(seed).uniform(-1, 1, (64, 64, 64)).astype(np.float32); q = P * f + 31.7; i = np.floor(q).astype(np.int32); t = (q - i).astype(np.float32); t = t * t * (3 - 2 * t); i &= 63; j = (i + 1) & 63
    G = lambda a, b, c: g[a[..., 0], b[..., 1], c[..., 2]]
    x, y, z = t[..., 0], t[..., 1], t[..., 2]
    L = lambda b, c: G(i, b, c) * (1 - x) + G(j, b, c) * x
    return (L(i, i) * (1 - y) + L(j, i) * y) * (1 - z) + (L(i, j) * (1 - y) + L(j, j) * y) * z


fbm = lambda P, f, seed, o=3: sum(noise(P, f * 2 ** k, seed + k) * .5 ** k for k in range(o)) / 1.5


def flow(P, N, part, euv):
    """hair direction: nose -> tail on the trunk, down on the limbs, base -> tip on the ears"""
    x, f, z = P.T; t, v = S.head_uv(P); d = np.zeros_like(P)
    wh = S.headmask(P, -.02, .22); wn = sstep(.55, .95, f + .35 * (z - 1.9)) * sstep(1.55, 2.0, z) * (1 - wh); wl = sstep(1.55, 1.15, z)
    d += np.array([0, -.94, -.34]) * (1 - wh - wn)[:, None]; d += np.array([0, -.42, -.90]) * wn[:, None]; d += np.array([0, *(-S.HT)]) * wh[:, None]
    d = d * (1 - wl)[:, None] + np.array([0, -.12, -.99]) * wl[:, None]
    e = part == EAR; d[e] = S.EAR_A + S.EAR_Q * euv[e, 1:2] * .7
    d = d + .22 * np.stack([noise(P, 5, 40 + k) for k in range(3)], -1); d -= N * (d * N).sum(-1, keepdims=True); return unit(d).astype(np.float32)


def fur(P, D, f, L, seed, n=11):
    a = np.zeros(len(P), np.float32)
    for s in np.linspace(-1, 1, n): a += noise(P + D * (s * L), f, seed)
    return a / n * np.sqrt(n) * .62


def coat(P, N, part, euv):
    x, f, z = P.T; ax = np.abs(x); nx, nf, nz = N.T; t, v = S.head_uv(P); hd = S.headmask(P)
    big = fbm(P, 2.6, 3); mid = fbm(P, 9, 9)
    RUS, DARK, WARM, CREAM, WHITE = rgb('ab7a4c'), rgb('7d5435'), rgb('c39a6c'), rgb('ecdcbd'), rgb('f3e9d6')
    trunk = sstep(1.05, 1.35, z)
    c = np.broadcast_to(RUS, P.shape).astype(np.float32).copy()
    c = mix(c, WARM, np.clip(.50 * sstep(.30, -.45, nz) + .22 * big + .08, 0, 1))
    c = mix(c, DARK, trunk * (1 - hd) * (.60 * sstep(.10, .97, nz + .10 * mid) + .28 * sstep(.075, .0, ax + .02 * mid) * sstep(.2, .7, nz)))          # saddle and dorsal line
    c = mix(c, rgb('5e3f2a'), .62 * trunk * (1 - hd) * sstep(.070, .012, ax + .018 * mid + .010 * big) * sstep(.25, .7, nz - .6 * nf))                             # spine line, from the nape to the tail
    c = mix(c, rgb('d3b184'), .55 * trunk * (1 - hd) * sstep(.25, -.35, nz + .14 * mid + .12 * big) * sstep(1.75, 1.45, z) * sstep(.95, .6, f))                 # flanks fade towards the belly
    c = mix(c, rgb('94826f'), (.34 + .14 * big) * sstep(1.95, 2.25, z + .08 * mid) * (1 - hd) * sstep(.75, .1, nf))                                              # greyer neck
    c = mix(c, rgb('8f6440'), .13 * trunk * (1 - hd) * sstep(.05, .7, fbm(P, 4.5, 21) + .3 * nz))                                                                # irregular warmer patches
    # faint dapples in two or three rows below the back
    q = np.stack([f / .165, (z - .10 * np.sin(f * 2.1)) / .150], -1); q[:, 0] += .5 * (np.floor(q[:, 1]) % 2); cell = np.floor(q); h = lambda s: (np.sin(cell[:, 0] * 127.1 + cell[:, 1] * 311.7 + s) * 43758.5453) % 1
    o = np.stack([h(1.) - .5, h(2.) - .5], -1) * .5; r = np.linalg.norm((q - cell - .5 - o) * [1, .95], axis=-1) + .05 * mid
    spots = sstep(.22, .12, r) * (h(3.) > .22) * sstep(1.66, 1.76, z) * sstep(2.02, 1.93, z) * sstep(.60, .40, f) * sstep(-.92, -.78, f) * (nz < .9); c = mix(c, WHITE, .05 * spots)
    # countershading
    bel = trunk * (1 - hd) * sstep(-.10, -.80, nz + .10 * mid + .05 * big) * sstep(1.05, .75, f); c = mix(c, CREAM, .92 * bel)
    inner = sstep(.15, -.7, nx * np.sign(x + 1e-9)) * sstep(1.62, 1.35, z) * sstep(.75, 1.10, z); c = mix(c, CREAM, .62 * inner)
    # neck: paler throat, bib
    nk = sstep(1.75, 2.15, z) * (1 - hd); c = mix(c, WARM, .5 * nk * sstep(-.1, .7, nf)); c = mix(c, CREAM, .80 * sstep(2.12, 2.42, z + .06 * mid) * (1 - hd) * sstep(.05, .75, nf - .55 * nz) * sstep(.16, .05, ax))
    c = mix(c, CREAM, .30 * sstep(.35, .85, nf) * sstep(1.35, 1.55, z) * sstep(2.0, 1.75, z) * sstep(.14, .03, ax))
    # rump patch and tail
    d = np.hypot((ax - .02) / .175, (z - 1.70) / .265) + .10 * mid; rp = sstep(1.12, .74, d) * sstep(-.70, -.82, f); ring = sstep(.30, .0, np.abs(d - 1.10)) * sstep(-.70, -.82, f)
    c = mix(c, DARK, (.22 * ring)); c = mix(c, WHITE, .94 * rp)
    tl = sstep(.0, -.02, f + .985 + .05 * sstep(1.82, 1.66, z)) * sstep(.062, .045, ax) * (z > 1.50) * (z < 1.96); c = mix(c, mix(RUS[None], DARK, .35)[0], tl * sstep(.45, .1, -nz)); c = mix(c, rgb('3c241a'), .55 * tl * sstep(.022, .006, ax))
    # limbs: greyer, darker shins and joints
    lg = sstep(1.12, .70, z) * (part == BODY); c = mix(c, rgb('9a6e48'), .55 * lg); c = mix(c, rgb('684833'), lg * (.42 * sstep(.2, .85, nf) + .40 * sstep(.24, .10, z))); c = mix(c, CREAM, .30 * lg * sstep(-.2, -.8, nf) * sstep(.12, .3, z))
    # ---------------- head
    m = hd > 0; c0 = c.copy()
    hf = mix(np.broadcast_to(rgb('ad7d50'), P.shape), rgb('77523a'), .85 * sstep(.25, .85, (N[:, 1:] @ S.HN) + .08 * mid) * sstep(1.0, .75, t))         # crown and bridge
    hf = mix(hf, WARM, .45 * sstep(-.15, .15, .1 - np.abs(v + .02)) * sstep(.5, .2, np.abs(t - .5)))
    dn = N[:, 1:] @ S.HN
    hf = mix(hf, WHITE, .88 * sstep(-.30, -.75, dn + .10 * mid) * sstep(.12, .25, t))                                                     # jaw
    e = unit(P * [1, 1, 1] - S.EYE); ca = e @ S.EYE_AX; ang = np.degrees(np.arccos(np.clip(ca, -1, 1))); dist = np.linalg.norm(P - S.EYE, axis=-1); e1 = e @ S.EYE_1; e2 = e @ S.EYE_2
    near = dist < .16
    hf = mix(hf, CREAM, .42 * near * sstep(.088, .052, dist + .010 * mid) * (.5 + .5 * sstep(.2, -.5, e2)))                                          # pale spectacles
    hf = mix(hf, rgb('3a2318'), .55 * near * sstep(.020, .0, np.abs(e2 * dist + .004 + .12 * (e1 * dist - .036))) * sstep(.020, .036, e1 * dist) * sstep(.100, .055, e1 * dist))   # tear line
    mz = sstep(.80, .88, t + .10 * v / .06 * 0 + .02 * mid); hf = mix(hf, rgb('4a2e20'), .55 * sstep(.09, .0, np.abs(t - .845)) * sstep(-.2, .4, dn)); hf = mix(hf, WHITE, .9 * mz * sstep(.42, .0, dn))
    pn = P - S.NOSE_C; pad = sstep(.050, .038, np.linalg.norm(pn - np.array([0, *S.HT]) * .040 - np.array([0, *S.HN]) * .010, axis=-1) + .004 * mid) * (t > .9); hf = mix(hf, rgb('2b1d1a'), pad * .9)
    nos = np.linalg.norm((P - S.head_pt(.050, 1.0, .018)) * [1, .8, 1.2], axis=-1); hf = mix(hf, rgb('070405'), sstep(.022, .012, nos))
    ml = -.028 - .030 * sstep(.98, .72, t); mo = sstep(.0055, .002, np.abs(v - ml + .002 * mid)) * sstep(.70, .76, t); hf = mix(hf, rgb('2a1713'), .85 * mo)       # mouth line
    hf = mix(hf, rgb('6e4f3f'), .20 * sstep(.90, .97, t) * (v < ml))
    c = mix(c0, hf, hd)
    # ---------------- lids
    l = (part == LIDS) | (part == SHELL)
    if l.any():
        a = np.arctan2(e2[l], e1[l]); op = np.degrees(S.lid_open(a)); k = ang[l] - op; rim = sstep(1.20, 1.10, dist[l] / S.EYE_R); q = mix(hf[l], rgb('2a1813'), rim * sstep(9, 3, k)); up = sstep(.0, .5, e2[l]); q = mix(q, rgb('1c100d'), .75 * rim * up * sstep(15, 6, k)); s = part[l] == SHELL
        q[s] = mix(np.broadcast_to(rgb('8a5b3b'), P.shape)[l][s], rgb('2a1813'), sstep(.0, 1., 1 - np.abs(np.degrees(np.arctan2(e2[l][s], ca[l][s])) - np.degrees(S.LID_A) + 43) / 9)); c[l] = q
    # ---------------- eye: brown iris, wide horizontal pupil, dark rim (the game adds the reflections)
    b = part == EYEBALL
    if b.any():
        X, Y = e1[b] / .92, e2[b] / .92; q = np.broadcast_to(rgb('2b160c'), (b.sum(), 3)).copy(); rr = np.hypot(X, Y); th = np.arctan2(Y, X); q = mix(q, rgb('3f2212'), sstep(.95, .45, rr) * sstep(.35, -.55, Y) * (.75 + .25 * np.sin(th * 34 + 3 * np.sin(th * 7))))
        q = mix(q, rgb('050304'), sstep(1.08, .90, (np.abs(X / .46) ** 2.6 + np.abs(Y / .30) ** 2.6) ** (1 / 2.6))); q = mix(q, rgb('0a0606'), sstep(.80, .93, rr)); c[b] = q
    # ---------------- ears
    r = part == EAR
    if r.any():
        s, w, sd = euv[r].T; w = np.abs(w); q = mix(np.broadcast_to(rgb('9b6e47'), (r.sum(), 3)), rgb('7a5337'), .6 * sstep(.35, .95, s)); i = mix(np.broadcast_to(rgb('d9b596'), (r.sum(), 3)), rgb('a8715a'), .75 * sstep(.75, .1, w) * sstep(.75, .2, s))
        i = mix(i, rgb('5e3a2c'), .7 * sstep(.24, .05, s) * sstep(.9, .3, w)); i = mix(i, WHITE, .75 * sstep(.45, .85, w + .14 * mid[r]) * sstep(.95, .75, s)); q = mix(q, i, sd > .5); q = mix(q, rgb('3a241a'), .85 * np.maximum(sstep(.90, 1., w) * .8, sstep(.86, .99, s))); c[r] = q
    h = part == NOSE
    if h.any(): g = noise(P[h], 260, 12); c[h] = mix(np.broadcast_to(rgb('1f1716'), (h.sum(), 3)) * (1 + .22 * g)[:, None], rgb('050303'), sstep(.024, .012, nos[h]))
    h = part == HOOF
    if h.any(): c[h] = mix(np.broadcast_to(rgb('2a201d'), (h.sum(), 3)), rgb('5a463b'), .55 * sstep(.03, .09, z[h])) * (1 + .04 * np.sin(z[h] * 420 + 2 * mid[h]))[:, None]
    bare = np.clip(b * 1. + h * 1. + (part == NOSE) + pad * hd * (part == BODY), 0, 1)
    return c, bare


def paint(P, N, part, euv):
    P = P.astype(np.float32); N = N.astype(np.float32); c, bare = coat(P, N, part, euv); D = flow(P, N, part, euv); t, v = S.head_uv(P); hd = S.headmask(P, 0, .3)
    L = .040 - .024 * hd; L = L[:, None]
    a = fur(P, D, 150, L, 60) ; b = fur(P, D, 62, L * 1.5, 71, 9); g = fbm(P, 18, 80, 2)
    k = 1 + (1 - bare) * (.060 * a * (1 - .35 * hd) + .050 * b * (1 - .5 * hd) + .035 * g)
    warm = np.stack([1 + .03 * b, 1 + 0 * b, 1 - .04 * b], -1)
    return np.clip(c * k[:, None] * np.where(bare[:, None] > .5, 1, warm), 0, 1)


def furlen(P, N, part, euv):
    """hair length factor exported as _FUR"""
    x, f, z = P.T; t, v = S.head_uv(P); hd = S.headmask(P, -.05, .10); nz = N[:, 2]
    L = .70 + .06 * sstep(-.3, -.8, nz); L = L + (1. - L) * sstep(.55, .95, f + .25 * (z - 1.6)) * sstep(1.45, 1.75, z)                      # neck and chest
    L = L + (1. - L) * sstep(-.62, -.88, f) * sstep(1.40, 1.62, z); L = L * sstep(.95, 1.45, z) + .15 * (1 - sstep(.95, 1.45, z)); L *= sstep(.075, .15, z)
    h = .80 + (.42 - .80) * sstep(.18, .38, t); h = h + (.13 - h) * sstep(.42, .78, t); h = h + (.38 - h) * sstep(.05, -.4, N[:, 1:] @ S.HN) * sstep(.2, .3, t) * sstep(.85, .7, t)
    h *= sstep(.044, .066, np.linalg.norm(P - S.EYE - S.EYE_AX * .02, axis=-1)); q = P - S.NOSE_C - np.array([0, *S.HT]) * .040; h *= np.maximum(sstep(.046, .070, np.linalg.norm(q, axis=-1)), sstep(.93, .90, t))
    ml = -.028 - .030 * sstep(.98, .72, t); h *= 1 - .8 * sstep(.012, .004, np.abs(v - ml)) * sstep(.66, .76, t); L = L * (1 - hd) + h * hd
    e = part == EAR; s = euv[e, 0]; w = np.abs(euv[e, 1]); L[e] = np.where(euv[e, 2] < .5, .30 * sstep(1., .75, w) * sstep(1., .85, s) + .2 * sstep(.25, .0, s), .28 * sstep(.35, .7, w) * sstep(1., .85, w) * sstep(.95, .7, s) * sstep(.0, .2, s))
    L[np.isin(part, (EYEBALL, LIDS, SHELL, HOOF, NOSE))] = 0; return np.clip(L, 0, 1)
