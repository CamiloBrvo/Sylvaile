// The game's name standing in the forest, behind the butterfly: a card placed in the 3D scene so wings and leaves pass in front of the letters.
import * as THREE from 'three';
export async function makeTitle(scene) {
  const font = "italic 400 420px 'IM Fell English'"; await document.fonts.load(font, 'Sylvaile').catch(() => {});
  const c = document.createElement('canvas'); let x = c.getContext('2d'); x.font = font; const m = x.measureText('Sylvaile'), pad = 40, w = Math.ceil(m.actualBoundingBoxLeft + m.actualBoundingBoxRight) + pad * 2, h = Math.ceil(m.actualBoundingBoxAscent + m.actualBoundingBoxDescent) + pad * 2;
  c.width = w; c.height = h; x = c.getContext('2d'); x.font = font; x.fillStyle = '#fff'; x.fillText('Sylvaile', pad + m.actualBoundingBoxLeft, pad + m.actualBoundingBoxAscent);
  const t = new THREE.CanvasTexture(c); t.anisotropy = 8; const k = { value: 0 };
  const mat = new THREE.ShaderMaterial({ transparent: true, depthWrite: true, uniforms: { t: { value: t }, uK: k }, vertexShader: 'varying vec2 v; void main(){ v = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `uniform sampler2D t; uniform float uK; varying vec2 v; void main(){ float e = uK*1.5 - v.x, a = texture2D(t,v).a*smoothstep(0.,.5,e); if(a<.02) discard; float edge = smoothstep(.0,.25,e)*(1.-smoothstep(.25,.7,e)); gl_FragColor = vec4(mix(vec3(.62,.66,.44), vec3(1.02,.98,.82), smoothstep(.12,.75,v.y)) + vec3(.9,.5,.12)*edge, a); }` });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, h / w), mat); mesh.frustumCulled = false; mesh.renderOrder = 5; mesh.visible = false; scene.add(mesh); const f = new THREE.Vector3(), up = new THREE.Vector3();
  return { mesh, /** show: 0..1 target, dist: from camera */ update(dt, cam, show, dist) {
    k.value = show ? Math.min(1, k.value + dt / 1.7) : Math.max(0, k.value - dt / .3); mesh.visible = k.value > .001; if (!mesh.visible) return;
    const H = 2 * dist * Math.tan(cam.fov * Math.PI / 360), W = H * cam.aspect, s = Math.min(W * .60, H * .44 * w / h); cam.updateMatrixWorld(); f.set(0, 0, -1).applyQuaternion(cam.quaternion); up.set(0, 1, 0).applyQuaternion(cam.quaternion);
    mesh.position.copy(cam.position).addScaledVector(f, dist).addScaledVector(up, H * .185); mesh.quaternion.copy(cam.quaternion); mesh.scale.setScalar(s); } };
}
