// Visual butterfly: clones the Blender model and animates wings, antennae, legs procedurally.
import * as THREE from 'three';
import { patch } from '../world/materials.js';
const damp = THREE.MathUtils.damp, lerp = THREE.MathUtils.lerp;

// Structural blue: only the blue scales shine, shifting from violet at grazing angles to turquoise face-on.
const IRIDESCENCE = 'float irF = abs(dot(normal, normalize(vViewPosition))), irB = smoothstep(.06,.30,diffuseColor.b-diffuseColor.r); outgoingLight += irB*mix(vec3(.10,.05,.55), vec3(.02,.42,.62), irF*irF)*(.15+.85*diffuseColor.b)*.60;';

// Pale wings would burn out in full sun and lose their markings: hold their albedo down.
const TONE = { brimstone: .50, apollo: .46, machaon: .62, morpho: .72, peacock: .82 };

export class Butterfly {
  constructor(gltf, scale = 1) {
    this.root = new THREE.Group(); this.inner = new THREE.Group(); this.root.add(this.inner);
    this.bend = { value: 0 }; this.phase = Math.random() * 6; this.lift = .9; this.amp = 0; this.fly = 0; this.t = Math.random() * 10; this.open = 0; this.flap01 = 0;
    const src = gltf?.scene.getObjectByName('butterfly') ?? gltf?.scene; if (!src) return;
    const m = src.clone(true); m.scale.setScalar(scale); this.inner.add(m);
    m.traverse(o => { if (!o.isMesh) return; const s = o.material, wing = s.name.startsWith('wing');
      if (s.map) s.map.anisotropy = 12;
      const tone = TONE[s.name.slice(5)];
      const mat = wing ? new THREE.MeshLambertMaterial({ map: s.map, vertexColors: s.vertexColors, side: THREE.DoubleSide, color: s.color }) : new THREE.MeshStandardMaterial({ map: s.map, vertexColors: s.vertexColors, side: s.side, color: s.color, roughness: s.roughness ?? .7, normalMap: s.normalMap });
      if (wing && tone) mat.color.multiplyScalar(tone);
      o.material = patch(mat, wing ? { leaf: .75, snow: 0, uniforms: { uBend: this.bend }, key: s.name.includes('morpho') ? 'wing_iris' : 'wing', vertexPars: 'uniform float uBend;', vertex: 'transformed.y += uBend*(transformed.x*transformed.x*1.6 + max(0.,-transformed.z)*abs(transformed.x)*.9);', emissive: 'outgoingLight += diffuseColor.rgb*.10;' + (s.name.includes('morpho') ? IRIDESCENCE : '') } : { key: 'body', snow: 0, emissive: 'outgoingLight += diffuseColor.rgb*.05;' });
      o.castShadow = false; o.receiveShadow = true; });
    const g = n => m.getObjectByName(n); this.w = { fl: g('wing_fl'), fr: g('wing_fr'), hl: g('wing_hl'), hr: g('wing_hr') }; this.ant = [g('antenna_l'), g('antenna_r')]; this.legs = g('legs'); this.body = g('body');
  }
  /** s: {landed, speed01, climb, boost, walk} */
  update(dt, s) {
    this.t += dt; if (!this.w) return;
    this.fly = damp(this.fly, s.landed ? 0 : 1, s.landed ? 9 : 14, dt);
    // flap - flap - glide: amplitude pulses when cruising, constant while climbing or hovering
    const cruise = s.speed01 * (1 - Math.max(0, s.climb)), pulse = .5 + .5 * Math.sin(this.t * 2.1 + Math.sin(this.t * .9) * 1.4);
    const want = s.landed ? 0 : lerp(1, THREE.MathUtils.smoothstep(pulse, .18, .55), cruise * (s.boost ? .25 : .85)) * lerp(1, .35, Math.max(0, -s.climb));
    this.amp = damp(this.amp, want, 9, dt); this.flap01 = this.amp;
    this.phase += dt * lerp(26, 38, Math.max(s.climb, s.boost ? 1 : 0, 0)) * lerp(.7, 1, this.amp);
    const c = Math.sin(this.phase + .35 * Math.sin(this.phase)), lag = Math.sin(this.phase - .55 + .35 * Math.sin(this.phase - .55));
    // resting: slow breathing of folded wings, sometimes opening wide to the sun
    const sun = THREE.MathUtils.smoothstep(Math.sin(this.t * .45) + .25 * Math.sin(this.t * 1.3), -.1, .8), rest = lerp(1.22, .12, sun * (1 - (s.walk || 0) * .8)) + Math.sin(this.t * 1.7) * .05;
    const air = .30 + .95 * this.amp * c * .92, airH = .22 + .72 * this.amp * lag;
    const f = lerp(rest, air, this.fly), h = lerp(rest * .94, airH, this.fly);
    const { fl, fr, hl, hr } = this.w; const sweep = lerp(-.05, .12 * this.amp * Math.cos(this.phase), this.fly);
    fl?.rotation.set(0, sweep, f, 'ZYX'); fr?.rotation.set(0, -sweep, -f, 'ZYX'); hl?.rotation.set(0, 0, h, 'ZYX'); hr?.rotation.set(0, 0, -h, 'ZYX');
    this.bend.value = -Math.cos(this.phase) * .55 * this.amp * this.fly;
    this.ant.forEach((a, i) => a && a.rotation.set(Math.sin(this.t * 1.3 + i * 2) * .07 + .05 * Math.sin(this.t * 5 + i), Math.sin(this.t * .9 + i) * .08, 0));
    if (this.legs) { this.legs.rotation.x = this.fly * .55; this.legs.scale.set(1, lerp(1, .55, this.fly), 1); this.legs.position.y = this.legs.userData.y0 ??= this.legs.position.y; if (s.walk) this.legs.rotation.y = Math.sin(this.t * 22) * .10 * s.walk; else this.legs.rotation.y = 0; }
    this.inner.position.y = this.fly * (-.055 * this.amp * Math.sin(this.phase - .4)); this.inner.rotation.x = this.fly * .06 * this.amp * Math.sin(this.phase);
  }
}
