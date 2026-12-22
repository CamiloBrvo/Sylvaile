#!/usr/bin/env node
// check-assets.mjs — validate public/models/*.glb against docs/CONTRACT.md (QUALITY PASS v2).
//
// Usage:
//   node tools/check-assets.mjs              # check every GLB + report contract files that are MISSING
//   node tools/check-assets.mjs trees        # check one file (name with or without .glb, looked up in public/models)
//   node tools/check-assets.mjs path/to/x.glb  # check an arbitrary GLB file (contract rules picked by basename)
//
// Exit code: 1 if any FAIL or MISSING finding, otherwise 0. WARN never fails the run.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const MODELS_DIR = path.join(ROOT, 'public', 'models');

const MB = 1024 * 1024;
// Files under QUALITY PASS v2 (trees / rocks / plants): 22 MB limit, 2048 px texture limit.
// Other files (butterflies, terrain) keep the original 12 MB limit and no texture-size rule.
const V2_FILES = new Set(['trees.glb', 'rocks.glb', 'plants.glb', 'cave.glb']);
const MAX_BYTES_V1 = 12 * MB; // contract: "No GLB over 12 MB" (MiB)
const MAX_BYTES_V2 = 22 * MB; // QUALITY PASS v2: "a GLB may weigh up to 22 MB"
const WARN_FRACTION = 0.9; // early warning at 90% of the limit
const MAX_TEXTURE_PX = 2048;
const ALLOWED_PREFIXES = ['bark_', 'rock_', 'leaf_', 'plant_', 'wing_', 'body_', 'glow_', 'moss_', 'fur_', 'feather_', 'eye_', 'cave_'];
const EPS = 1e-6;
const MODE_TRIANGLES = 4;
const COMPONENT_FLOAT = 5126;
const IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

// Geometry thresholds.
const DEGENERATE_AREA = 1e-10; // triangle area below this (world units^2) is degenerate
const DEGENERATE_WARN_FRACTION = 0.005; // WARN when more than 0.5% of a node's triangles are degenerate
const NORMAL_LEN_TOLERANCE = 0.01; // a normal is "not unit" when | |n| - 1 | > 1%
const NORMAL_WARN_FRACTION = 0.01; // WARN when more than 1% of a node's normals are not unit length
const LOD_SIZE_TOLERANCE = 0.12; // lod1/lod2 bounding box must be within 12% of LOD0 on each axis

const BUTTERFLY_CHILDREN = ['body', 'wing_fl', 'wing_fr', 'wing_hl', 'wing_hr', 'antenna_l', 'antenna_r', 'legs'];
const butterfly = { tris: 12000, children: BUTTERFLY_CHILDREN };

// Budget helper for QUALITY PASS v2: LOD0 max triangles, then lod1 / lod2 max triangles.
// `null` = that level is not expected (the contract's '-').
const lods = (tris, lod1 = null, lod2 = null, extra = {}) => ({ tris, lod1, lod2, ...extra });

// Contract: expected top-level nodes + triangle budgets (maxima) per file.
// Each base node expects `X` (LOD0) plus `X_lod1` / `X_lod2` when those budgets are not null (see expandSpec).
// `children` = descendant node names that must exist under that top-level node.
// `morph` = { descendantName: [morphTargetName, ...] } that must exist on that descendant's mesh.
// `open: true` = file has no fixed node list (engine-owned), unknown nodes are not warned about.
const CONTRACT = {
  'monarch.glb': { nodes: { butterfly } },
  'admiral.glb': { nodes: { butterfly } },
  'skipper.glb': { nodes: { butterfly } },
  'peacock.glb': { nodes: { butterfly } },
  'machaon.glb': { nodes: { butterfly } },
  'morpho.glb': { nodes: { butterfly } },
  'brimstone.glb': { nodes: { butterfly } },
  'apollo.glb': { nodes: { butterfly } },
  // skinned animals: free node list (rig), see docs/ANIMALS.md
  'cave.glb': { nodes: {}, open: true },
  'deer.glb': { nodes: {}, open: true },
  'fox.glb': { nodes: {}, open: true },
  'rabbit.glb': { nodes: {}, open: true },
  'jay.glb': { nodes: {}, open: true },
  'trees.glb': {
    nodes: {
      tree_giant_a: lods(60000, 14000, 4000), tree_giant_b: lods(60000, 14000, 4000), tree_giant_c: lods(60000, 14000, 4000),
      tree_mid_a: lods(28000, 7000, 2500), tree_mid_b: lods(28000, 7000, 2500),
      sapling_a: lods(8000, 1800, 500),
      pine_a: lods(16000, 4000, 1200), pine_b: lods(16000, 4000, 1200),
      stump_a: lods(16000, 3000), log_a: lods(16000, 3000), log_b: lods(16000, 3000),
      root_arch_a: lods(16000, 3000),
      twigs_a: lods(2000, 400), // fallen twigs patch
      leaflitter_a: lods(2000, 400), // curled 3D dead leaves patch
    },
  },
  'rocks.glb': {
    nodes: {
      rock_boulder_a: lods(14000, 2400, 600), rock_boulder_b: lods(14000, 2400, 600),
      rock_boulder_c: lods(14000, 2400, 600), rock_boulder_d: lods(14000, 2400, 600),
      rock_slab_a: lods(10000, 2000, 500), rock_slab_b: lods(10000, 2000, 500),
      rock_small_a: lods(2000, 300), rock_small_b: lods(2000, 300), rock_small_c: lods(2000, 300),
      pebbles_a: lods(3000, 500), // ~1.2 wide pebble patch
      cairn_a: lods(18000, 3000), stele_a: lods(18000, 3000), lantern_a: lods(24000, 4000),
      cliff_a: lods(36000, 8000), cliff_b: lods(36000, 8000),
    },
  },
  'plants.glb': {
    nodes: {
      fern_a: lods(6000, 1300, 300), fern_b: lods(6000, 1300, 300),
      bush_a: lods(8000, 1400, 350),
      lupine_a: lods(6000, 900, 200), lupine_b: lods(6000, 900, 200),
      whiteflower_a: lods(5000, 600, 150),
      bluebell_a: lods(4000, 600, 150),
      clover_a: lods(3000, 500), // ground detail
      mossclump_a: lods(3000, 500), // soft cushion with sporophytes
      // Not in the QUALITY PASS v2 budget table; kept at the v1 budget so the file still checks.
      grass_a: lods(900), grass_b: lods(900),
      broadleaf_a: lods(2500, 500),
      ivy_a: lods(5000, 900),
      mushroom_shelf_a: lods(6000, 900), mushroom_a: lods(6000, 700),
      coneflower: {
        tris: 24000, // single level: no lod1/lod2
        children: ['stem', 'cone', 'petals'],
        morph: { petals: ['closed', 'mid'] },
      },
    },
  },
  'terrain.glb': { nodes: {}, open: true },
};

// ---------- helpers ----------

const findings = []; // { level: 'FAIL'|'WARN'|'MISSING'|'PASS', file, node, msg }
const rows = []; // table rows
const add = (level, file, node, msg) => findings.push({ level, file, node, msg });

const fmt = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'NaN');

function fileSpecFor(fileName) {
  return CONTRACT[fileName] ?? null;
}

// Flatten a file spec into every expected top-level node: base nodes plus their LOD nodes.
// Returns Map name -> { tris, children?, morph?, lodOf?, level? }.
function expandSpec(spec) {
  const out = new Map();
  if (!spec) return out;
  for (const [base, s] of Object.entries(spec.nodes)) {
    out.set(base, { ...s, lodOf: null, level: null });
    for (const level of ['lod1', 'lod2']) {
      if (s[level] != null) out.set(`${base}_${level}`, { tris: s[level], lodOf: base, level });
    }
  }
  return out;
}

function listSubtree(node, out = []) {
  out.push(node);
  for (const c of node.listChildren()) listSubtree(c, out);
  return out;
}

// Triangle count of a primitive (contract: already triangulated).
function primTriangles(prim) {
  const idx = prim.getIndices();
  const count = idx ? idx.getCount() : prim.getAttribute('POSITION')?.getCount() ?? 0;
  return Math.floor(count / 3);
}

// True if any value is NaN or +/-Infinity.
function hasNonFinite(accessor) {
  if (!accessor) return false;
  const arr = accessor.getArray();
  for (let i = 0; i < arr.length; i++) if (!Number.isFinite(arr[i])) return true;
  return false;
}

// Transform a point by a column-major 4x4 matrix.
function xform(m, x, y, z) {
  return [
    m[0] * x + m[4] * y + m[8] * z + m[12],
    m[1] * x + m[5] * y + m[9] * z + m[13],
    m[2] * x + m[6] * y + m[10] * z + m[14],
  ];
}

// True if a material references any of the core glTF texture slots.
const hasAnyTexture = (mat) =>
  [mat.getBaseColorTexture(), mat.getNormalTexture(), mat.getMetallicRoughnessTexture(), mat.getOcclusionTexture(), mat.getEmissiveTexture()]
    .some(Boolean);

// Vertex index for triangle corner k of a primitive (indices if present, else sequential).
const cornerIndex = (idxArr, k) => (idxArr ? idxArr[k] : k);

// ---------- per-file check ----------

async function checkFile(fileName, filePath, io) {
  const spec = fileSpecFor(fileName);
  const expected = expandSpec(spec);
  const isV2 = V2_FILES.has(fileName);
  const maxBytes = isV2 ? MAX_BYTES_V2 : MAX_BYTES_V1;
  const warnBytes = maxBytes * WARN_FRACTION;
  let stat;
  try {
    stat = fs.statSync(filePath);
  } catch {
    add('MISSING', fileName, '(file)', `file not found: ${filePath}`);
    return;
  }

  const limitMB = maxBytes / MB;
  if (stat.size > maxBytes) {
    add('FAIL', fileName, '(file)', `size ${(stat.size / MB).toFixed(2)} MB exceeds ${limitMB} MB`);
  } else if (stat.size > warnBytes) {
    add('WARN', fileName, '(file)', `size ${(stat.size / MB).toFixed(2)} MB is close to the ${limitMB} MB limit`);
  }

  let doc;
  try {
    doc = await io.read(filePath);
  } catch (err) {
    add('FAIL', fileName, '(file)', `cannot parse GLB: ${err.message.split('\n')[0]}`);
    return;
  }

  const root = doc.getRoot();

  // Textures: max size (QUALITY PASS v2 files only).
  if (isV2) {
    for (const tex of root.listTextures()) {
      const size = tex.getSize();
      const texName = tex.getName() || tex.getURI() || '(unnamed)';
      if (!size) {
        add('WARN', fileName, '(file)', `texture "${texName}": size could not be read`);
      } else if (Math.max(size[0], size[1]) > MAX_TEXTURE_PX) {
        add('FAIL', fileName, '(file)', `texture "${texName}" is ${size[0]}x${size[1]}, max is ${MAX_TEXTURE_PX}x${MAX_TEXTURE_PX}`);
      }
    }
  }

  const topNodes = [...new Set(root.listScenes().flatMap((s) => s.listChildren()))];
  if (topNodes.length === 0) add('FAIL', fileName, '(file)', 'no scene nodes');

  const topByName = new Map();
  for (const n of topNodes) {
    const name = n.getName();
    if (!name) add('FAIL', fileName, '(unnamed)', 'top-level node has no name');
    topByName.set(name, n);
  }

  // Expected top-level nodes (base + LOD) present? Missing v2 nodes are FAIL with a clear message.
  for (const [name, exp] of expected) {
    if (topByName.has(name)) continue;
    const what = exp.lodOf ? ` (${exp.level} level of "${exp.lodOf}")` : '';
    const why = isV2 ? ' — required by docs/CONTRACT.md QUALITY PASS v2, re-export the file with it' : '';
    add('FAIL', fileName, name, `missing expected node "${name}"${what}${why}`);
  }

  // Bounding box of each checked top-level node, for the LOD size comparison below.
  const sizes = new Map();

  for (const top of topNodes) {
    const name = top.getName() || '(unnamed)';
    const nodeSpec = expected.get(name) ?? null;

    if (spec && !spec.open && !nodeSpec) {
      add('WARN', fileName, name, 'top-level node is not listed in the contract');
    }

    // Identity transform on top-level nodes.
    const m = top.getMatrix();
    const isIdentity = m.every((v, i) => Math.abs(v - IDENTITY[i]) < EPS);
    if (!isIdentity) add('FAIL', fileName, name, 'top-level node transform is not identity (translation/rotation/scale)');

    const subtree = listSubtree(top);
    const descendantNames = new Set(subtree.map((n) => n.getName()));

    // Required children.
    for (const child of nodeSpec?.children ?? []) {
      if (!descendantNames.has(child)) add('FAIL', fileName, name, `missing child node "${child}"`);
    }

    let tris = 0;
    let degenerate = 0;
    let notUnitNormals = 0;
    let normalCount = 0;
    let min = [Infinity, Infinity, Infinity];
    let max = [-Infinity, -Infinity, -Infinity];
    const primMsgs = new Set();
    let anyPrim = false;

    for (const node of subtree) {
      const mesh = node.getMesh();
      if (!mesh) continue;
      const world = node.getWorldMatrix();
      const meshExtras = mesh.getExtras() ?? {};
      const nodeName = node.getName();

      // Morph target requirements for this descendant (all named targets must exist).
      const wantMorphs = nodeSpec?.morph?.[nodeName] ?? [];
      if (wantMorphs.length) {
        const has = mesh.listPrimitives().some((p) => p.listTargets().length > 0);
        const targetNames = Array.isArray(meshExtras.targetNames) ? meshExtras.targetNames : [];
        if (!has) {
          primMsgs.add(`"${nodeName}" has no morph targets (need ${wantMorphs.map((w) => `"${w}"`).join(' and ')})`);
        } else {
          for (const want of wantMorphs) {
            if (!targetNames.includes(want)) primMsgs.add(`"${nodeName}" morph target "${want}" not found (mesh extras.targetNames)`);
          }
        }
      }

      for (const prim of mesh.listPrimitives()) {
        anyPrim = true;
        const mat = prim.getMaterial();
        const matName = mat ? mat.getName() : '';
        const where = `${nodeName}/${matName || '(no material)'}`;

        const mode = prim.getMode();
        if (mode !== MODE_TRIANGLES) primMsgs.add(`${where}: primitive mode ${mode}, must be triangles`);
        else tris += primTriangles(prim);

        if (!mat && nodeName !== 'terrain') primMsgs.add(`${nodeName}: primitive has no material`);
        else if (!matName && nodeName === 'terrain') { /* the engine supplies the ground shader */ }
        else if (!matName) primMsgs.add(`${nodeName}: material has no name`);
        else if (!ALLOWED_PREFIXES.some((p) => matName.startsWith(p))) {
          primMsgs.add(`${where}: material name prefix not allowed (use ${ALLOWED_PREFIXES.join(' ')})`);
        }

        if (mat && matName.startsWith('leaf_')) {
          if (mat.getAlphaMode() !== 'MASK') primMsgs.add(`${where}: leaf material alphaMode ${mat.getAlphaMode()}, must be MASK`);
          if (!mat.getDoubleSided()) primMsgs.add(`${where}: leaf material must be doubleSided`);
        }

        // Bark / rock materials: basecolor, normal and metallicRoughness textures are all required.
        if (mat && /^(bark_|rock_)/.test(matName)) {
          if (!mat.getBaseColorTexture()) primMsgs.add(`${where}: material needs a baseColor texture`);
          if (!mat.getNormalTexture()) primMsgs.add(`${where}: material needs a normal texture`);
          if (!mat.getMetallicRoughnessTexture()) primMsgs.add(`${where}: material needs a metallicRoughness texture`);
        }

        const pos = prim.getAttribute('POSITION');
        const normal = prim.getAttribute('NORMAL');
        const color = prim.getAttribute('COLOR_0');
        const uv = prim.getAttribute('TEXCOORD_0');
        if (!normal) primMsgs.add(`${where}: missing NORMAL`);
        if (!color) primMsgs.add(`${where}: missing COLOR_0`);
        if (mat && hasAnyTexture(mat) && !uv) primMsgs.add(`${where}: textured material has no TEXCOORD_0 (UVs)`);

        // NaN / Infinity in every attribute, including morph targets.
        for (const sem of prim.listSemantics()) {
          if (hasNonFinite(prim.getAttribute(sem))) primMsgs.add(`${where}: NaN/Inf in ${sem}`);
        }
        prim.listTargets().forEach((target, ti) => {
          for (const sem of target.listSemantics()) {
            if (hasNonFinite(target.getAttribute(sem))) primMsgs.add(`${where}: NaN/Inf in morph target ${ti} ${sem}`);
          }
        });

        const isFoliage = fileName === 'plants.glb' || matName.startsWith('leaf_');
        if (isFoliage) {
          const wind = prim.getAttribute('_WIND');
          if (!wind) primMsgs.add(`${where}: foliage mesh missing _WIND attribute`);
          else if (wind.getComponentType() !== COMPONENT_FLOAT) primMsgs.add(`${where}: _WIND must be float`);
        }

        const idx = prim.getIndices();
        const idxArr = idx ? idx.getArray() : null;
        const vertexCount = pos ? pos.getCount() : 0;

        // Index range.
        if (idxArr) {
          let outOfRange = 0;
          let firstBad = -1;
          for (let i = 0; i < idxArr.length; i++) {
            if (idxArr[i] < 0 || idxArr[i] >= vertexCount) {
              outOfRange++;
              if (firstBad < 0) firstBad = idxArr[i];
            }
          }
          if (outOfRange) primMsgs.add(`${where}: index out of range (${outOfRange} indices, first ${firstBad}, ${vertexCount} vertices)`);
        }

        // Normal length (raw mesh space) and triangle degeneracy (world space, MODE_TRIANGLES only).
        if (normal) {
          const na = normal.getArray();
          const nStride = normal.getElementSize();
          for (let i = 0; i + nStride <= na.length; i += nStride) {
            const len = Math.hypot(na[i], na[i + 1], na[i + 2]);
            normalCount++;
            if (Math.abs(len - 1) > NORMAL_LEN_TOLERANCE) notUnitNormals++;
          }
        }

        if (pos && mode === MODE_TRIANGLES) {
          const pa = pos.getArray();
          const triCount = primTriangles(prim);
          for (let t = 0; t < triCount; t++) {
            const ia = cornerIndex(idxArr, t * 3) * 3;
            const ib = cornerIndex(idxArr, t * 3 + 1) * 3;
            const ic = cornerIndex(idxArr, t * 3 + 2) * 3;
            if (ia + 2 >= pa.length || ib + 2 >= pa.length || ic + 2 >= pa.length) continue; // reported as out of range
            const A = xform(world, pa[ia], pa[ia + 1], pa[ia + 2]);
            const B = xform(world, pa[ib], pa[ib + 1], pa[ib + 2]);
            const C = xform(world, pa[ic], pa[ic + 1], pa[ic + 2]);
            const u = [B[0] - A[0], B[1] - A[1], B[2] - A[2]];
            const v = [C[0] - A[0], C[1] - A[1], C[2] - A[2]];
            const cx = u[1] * v[2] - u[2] * v[1];
            const cy = u[2] * v[0] - u[0] * v[2];
            const cz = u[0] * v[1] - u[1] * v[0];
            const area = 0.5 * Math.hypot(cx, cy, cz);
            if (area < DEGENERATE_AREA) degenerate++;
          }
        }

        if (pos) {
          const arr = pos.getArray();
          for (let i = 0; i < arr.length; i += 3) {
            const [x, y, z] = xform(world, arr[i], arr[i + 1], arr[i + 2]);
            min = [Math.min(min[0], x), Math.min(min[1], y), Math.min(min[2], z)];
            max = [Math.max(max[0], x), Math.max(max[1], y), Math.max(max[2], z)];
          }
        }
      }
    }

    // Any missing/failed primitive-level messages attach to this top-level node.
    for (const msg of primMsgs) add('FAIL', fileName, name, msg);

    if (tris > 0 && degenerate / tris > DEGENERATE_WARN_FRACTION) {
      add('WARN', fileName, name, `${degenerate} degenerate triangles (${((100 * degenerate) / tris).toFixed(2)}%, area < ${DEGENERATE_AREA}, WARN above 0.5%)`);
    }
    if (normalCount > 0 && notUnitNormals / normalCount > NORMAL_WARN_FRACTION) {
      add('WARN', fileName, name, `${notUnitNormals} normals not unit length (${((100 * notUnitNormals) / normalCount).toFixed(2)}%, WARN above 1%)`);
    }

    if (nodeSpec?.tris !== undefined && tris > nodeSpec.tris) {
      add('FAIL', fileName, name, `triangles ${tris} exceed budget ${nodeSpec.tris}`);
    }

    const size = anyPrim && Number.isFinite(min[0])
      ? [max[0] - min[0], max[1] - min[1], max[2] - min[2]]
      : [0, 0, 0];
    sizes.set(name, size);

    rows.push({
      file: fileName,
      node: name,
      tris,
      budget: nodeSpec?.tris,
      size,
    });
  }

  // LOD bounding boxes: lod1 / lod2 must match LOD0 size within 12% on each axis (WARN).
  for (const [name, exp] of expected) {
    if (!exp.lodOf) continue;
    const base = sizes.get(exp.lodOf);
    const lod = sizes.get(name);
    if (!base || !lod) continue; // missing nodes are already FAIL
    const bad = [];
    for (let i = 0; i < 3; i++) {
      const ref = base[i];
      if (ref <= EPS) continue;
      const dev = Math.abs(lod[i] - ref) / ref;
      if (dev > LOD_SIZE_TOLERANCE) bad.push(`${'xyz'[i]} ${fmt(lod[i])} vs LOD0 ${fmt(ref)} (${(100 * dev).toFixed(1)}% off)`);
    }
    if (bad.length) add('WARN', fileName, name, `LOD ${exp.level} bounding box differs from "${exp.lodOf}" by more than 12%: ${bad.join('; ')}`);
  }

  // Note: a file with no contract nodes but no problems still gets one row per node above.
}

// ---------- main ----------

function resolveTargets() {
  const arg = process.argv[2];
  if (arg) {
    const base = path.basename(arg);
    const fileName = base.endsWith('.glb') ? base : `${base}.glb`;
    const filePath = arg.includes('/') || arg.includes(path.sep) ? path.resolve(arg) : path.join(MODELS_DIR, fileName);
    return [{ fileName, filePath }];
  }
  const names = new Set();
  if (fs.existsSync(MODELS_DIR)) {
    for (const f of fs.readdirSync(MODELS_DIR)) if (f.toLowerCase().endsWith('.glb')) names.add(f);
  }
  for (const k of Object.keys(CONTRACT)) names.add(k);
  return [...names].sort().map((fileName) => ({ fileName, filePath: path.join(MODELS_DIR, fileName) }));
}

function printTable() {
  if (rows.length === 0) return;
  const statusOf = (file, node) => {
    const f = findings.filter((x) => x.file === file && x.node === node);
    if (f.some((x) => x.level === 'FAIL')) return 'FAIL';
    if (f.some((x) => x.level === 'WARN')) return 'WARN';
    return 'PASS';
  };
  const head = ['FILE', 'NODE', 'TRIS', 'BUDGET', 'SIZE x y z', 'STATUS'];
  const body = rows.map((r) => [
    r.file,
    r.node,
    String(r.tris),
    r.budget === undefined ? '-' : String(r.budget),
    `${fmt(r.size[0])} ${fmt(r.size[1])} ${fmt(r.size[2])}`,
    statusOf(r.file, r.node),
  ]);
  const widths = head.map((h, i) => Math.max(h.length, ...body.map((b) => b[i].length)));
  const line = (cols) => cols.map((c, i) => c.padEnd(widths[i])).join('  ');
  console.log(line(head));
  console.log(widths.map((w) => '-'.repeat(w)).join('  '));
  for (const b of body) console.log(line(b));
  console.log('');
}

async function main() {
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
  const targets = resolveTargets();

  for (const t of targets) {
    if (!fs.existsSync(t.filePath)) {
      add('MISSING', t.fileName, '(file)', `not found: ${t.filePath}`);
      continue;
    }
    await checkFile(t.fileName, t.filePath, io);
  }

  // Nodes with no finding at all get PASS.
  for (const r of rows) {
    const has = findings.some((f) => f.file === r.file && f.node === r.node && (f.level === 'FAIL' || f.level === 'WARN'));
    if (!has) add('PASS', r.file, r.node, 'all checks passed');
  }

  printTable();

  const order = { FAIL: 0, WARN: 1, MISSING: 2, PASS: 3 };
  const sorted = [...findings].sort((a, b) => order[a.level] - order[b.level]);
  for (const f of sorted) {
    const where = f.node === '(file)' ? f.file : `${f.file} / ${f.node}`;
    console.log(`[${f.level.padEnd(7)}] ${where}: ${f.msg}`);
  }

  const count = (lvl) => findings.filter((f) => f.level === lvl).length;
  const fails = count('FAIL');
  const missing = count('MISSING');
  console.log('');
  console.log(
    `Summary: ${count('PASS')} PASS, ${count('WARN')} WARN, ${fails} FAIL, ${missing} MISSING -> ${fails || missing ? 'exit 1' : 'exit 0'}`,
  );
  process.exitCode = fails || missing ? 1 : 0;
}

main().catch((err) => {
  console.error(`check-assets crashed: ${err.stack || err.message}`);
  process.exitCode = 1;
});
