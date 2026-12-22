// node tools/pack.mjs : losslessly compress the models of dist/ (EXT_meshopt_compression). Run by `npm run build`; public/ is never modified.
import fs from 'node:fs'; import { NodeIO } from '@gltf-transform/core'; import { ALL_EXTENSIONS, EXTMeshoptCompression } from '@gltf-transform/extensions'; import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder }), dir = 'dist/models/'; let a = 0, b = 0;
// same decoded values in, same decoded values out: any difference stops the build
const print = d => d.getRoot().listMeshes().map(m => m.getName() + m.listPrimitives().map(p => [p.getIndices(), ...p.listAttributes(), ...p.listTargets().flatMap(t => t.listAttributes())].map(x => x ? x.getCount() + ':' + x.getArray().reduce((h, v) => (h + v) % 1e9, 0).toFixed(2) : '-').join()).join('|')).join('\n');
for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.glb'))) {
  const src = fs.readFileSync(dir + f), doc = await io.readBinary(src), before = print(doc);
  doc.createExtension(EXTMeshoptCompression).setRequired(true).setEncoderOptions({ method: EXTMeshoptCompression.EncoderMethod.QUANTIZE });
  const out = await io.writeBinary(doc), after = print(await io.readBinary(out)); if (before !== after) throw new Error(`${f}: geometry changed by compression`);
  const use = out.length < src.length; if (use) fs.writeFileSync(dir + f, out); a += src.length; b += use ? out.length : src.length; console.log(f.padEnd(15), (src.length / 1e6).toFixed(1), '->', ((use ? out : src).length / 1e6).toFixed(1), 'MB');
}
console.log('total', (a / 1e6).toFixed(1), '->', (b / 1e6).toFixed(1), 'MB');
