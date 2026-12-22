// Quality levels, first guess from the graphics chip, then a governor that follows the measured frame time.
export const TIERS = ['minimal', 'low', 'medium', 'high'];
export const QUAL = {
  minimal: { name: 'minimal', dpr: .8, grass: 11, steps: 0, ao: 0, msaa: 0, cull: .5, rain: .22, dof: 0, tex: 512, shadow: 2048, lite: true, others: 4, fur: 0, fauna: { deer: 2, fox: 1, rabbit: 2, jay: 3 }, minScale: .55 },
  low: { name: 'low', dpr: 1, grass: 18, steps: 10, ao: 0, msaa: 0, cull: .62, rain: .4, dof: 0, tex: 1024, shadow: 2048, lite: true, others: 7, fur: 7, fauna: { deer: 2, fox: 1, rabbit: 3, jay: 3 }, minScale: .65 },
  medium: { name: 'medium', dpr: 1.25, grass: 27, steps: 18, ao: 1, msaa: 4, cull: .82, rain: .7, dof: 1, tex: 1024, shadow: 4096, lite: false, others: 13, fur: 15, fauna: { deer: 4, fox: 2, rabbit: 5, jay: 4 }, minScale: .7 },
  high: { name: 'high', dpr: 1.5, grass: 36, steps: 26, ao: 1, msaa: 4, cull: 1, rain: 1, dof: 1, tex: 2048, shadow: 4096, lite: false, others: 13, fur: 18, fauna: { deer: 4, fox: 2, rabbit: 5, jay: 4 }, minScale: .7 } };
export const LABEL = { minimal: 'minimale', low: 'basse', medium: 'moyenne', high: 'haute' };

export function guessTier(renderer) {
  const gl = renderer.getContext(), ext = gl.getExtension('WEBGL_debug_renderer_info'), s = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)); let t = 2;
  if (/swiftshader|llvmpipe|softpipe|basic render|software/i.test(s)) t = 0;
  else if (/apple m\d|apple gpu|rtx|rx ?[5-9]\d{3}|gtx ?(10[678]0|16\d0|[2-9]\d{3})|arc.{0,6}[ab]\d{3}/i.test(s)) t = 3;
  else if (/(intel.*(hd|uhd|gma))|mali|adreno|powervr|geforce (mx|gt )|radeon.*(r[2-7]|vega [2-8]\b|hd)/i.test(s)) t = 1;
  if ((navigator.hardwareConcurrency || 8) <= 4) t--; if ((navigator.deviceMemory || 8) <= 4) t--;
  return TIERS[Math.max(0, t)];
}

/** Lowers the resolution, then the level, when frames stay slow; gives resolution back when there is room. */
export class Governor {
  constructor() { this.reset(); }
  reset() { this.scale = 1; this.slow = 0; this.fast = 0; this.wait = 4; this.raised = 0; }
  /** @returns 'scale' | 'down' | null */
  update(dt, ms, q, auto) {
    if (this.wait > 0) { this.wait -= dt; return null; }
    if (ms > 20.5) { this.slow += dt; this.fast = 0; } else { this.slow = Math.max(0, this.slow - dt * 2); this.fast = ms < 17.6 ? this.fast + dt : 0; }
    if (this.slow > 1.6) { this.slow = 0; this.wait = 1.2; if (this.scale > q.minScale + .01) { this.scale = Math.max(q.minScale, this.scale * .86); return 'scale'; } if (auto) { this.scale = 1; this.wait = 3; return 'down'; } }
    if (this.fast > 15 && this.scale < 1 && this.raised < 2) { this.fast = 0; this.raised++; this.scale = Math.min(1, this.scale / .86); return 'scale'; }
    return null;
  }
}

/** Shrinks model textures once at load: 2048 px sets would not fit in the memory of small graphics chips. */
export function capTexture(t, max) {
  const i = t?.image; if (!i || !(i.width > max || i.height > max)) return; const k = max / Math.max(i.width, i.height), c = document.createElement('canvas'); c.width = Math.max(1, Math.round(i.width * k)); c.height = Math.max(1, Math.round(i.height * k));
  const x = c.getContext('2d', { willReadFrequently: false }); x.imageSmoothingQuality = 'high'; x.drawImage(i, 0, 0, c.width, c.height); t.image = c; i.close?.(); t.needsUpdate = true;
}
