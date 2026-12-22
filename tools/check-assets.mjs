#!/usr/bin/env node
// check-assets.mjs — validate public/models/*.glb against docs/CONTRACT.md.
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

const MAX_BYTES = 12 * 1024 * 1024; // contract: "No GLB over 12 MB" (MiB)
const WARN_BYTES = 10 * 1024 * 1024; // early warning
const ALLOWED_PREFIXES = ['bark_', 'rock_', 'leaf_', 'plant_', 'wing_', 'body_', 'glow_', 'moss_'];
const EPS = 1e-6;
const MODE_TRIANGLES = 4;
const COMPONENT_FLOAT = 5126;
const IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

const BUTTERFLY_CHILDREN = ['body', 'wing_fl', 'wing_fr', 'wing_hl', 'wing_hr', 'antenna_l', 'antenna_r', 'legs'];
const butterfly = { tris: 12000, children: BUTTERFLY_CHILDREN };

// Contract: expected top-level nodes + triangle budgets (maxima) per file.
// `children` = descendant node names that must exist under that top-level node.
// `morph` = { descendantName: morphTargetName } that must exist on that descendant's mesh.
// `open: true` = file has no fixed node list (engine-owned), unknown nodes are not warned about.
const CONTRACT = {
  'monarch.glb': { nodes: { butterfly } },
  'admiral.glb': { nodes: { butterfly } },
  'skipper.glb': { nodes: { butterfly } },
  'trees.glb': {
    nodes: {
      tree_giant_a: { tris: 16000 }, tree_giant_b: { tris: 16000 }, tree_giant_c: { tris: 16000 },
      tree_mid_a: { tris: 8000 }, tree_mid_b: { tris: 8000 }, sapling_a: { tris: 2000 },
      pine_a: { tris: 4000 }, pine_b: { tris: 4000 },
      stump_a: { tris: 3000 }, log_a: { tris: 3000 }, log_b: { tris: 3000 },
      root_arch_a: { tris: 3000 },
    },
  },
  'rocks.glb': {
    nodes: {
      rock_boulder_a: { tris: 2500 }, rock_boulder_b: { tris: 2500 }, rock_boulder_c: { tris: 2500 }, rock_boulder_d: { tris: 2500 },
      rock_slab_a: { tris: 2000 }, rock_slab_b: { tris: 2000 },
      rock_small_a: { tris: 400 }, rock_small_b: { tris: 400 }, rock_small_c: { tris: 400 },
      cairn_a: { tris: 3000 }, stele_a: { tris: 2000 }, lantern_a: { tris: 3000 },
      cliff_a: { tris: 5000 }, cliff_b: { tris: 5000 },
    },
  },
  'plants.glb': {
    nodes: {
      fern_a: { tris: 1500 }, fern_b: { tris: 1500 }, bush_a: { tris: 1500 },
      lupine_a: { tris: 900 }, lupine_b: { tris: 900 }, whiteflower_a: { tris: 500 },
      grass_a: { tris: 150 }, grass_b: { tris: 150 }, broadleaf_a: { tris: 500 },
      ivy_a: { tris: 800 }, mushroom_shelf_a: { tris: 1000 }, mushroom_a: { tris: 800 },
      coneflower: {
        tris: 6000,
        children: ['stem', 'cone', 'petals'],
        morph: { petals: 'closed' },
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

function hasNaN(accessor) {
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

// ---------- per-file check ----------

async function checkFile(fileName, filePath, io) {
  const spec = fileSpecFor(fileName);
  let stat;
  try {
    stat = fs.statSync(filePath);
  } catch {
    add('MISSING', fileName, '(file)', `file not found: ${filePath}`);
    return;
  }

  if (stat.size > MAX_BYTES) {
    add('FAIL', fileName, '(file)', `size ${(stat.size / 1048576).toFixed(2)} MB exceeds 12 MB`);
  } else if (stat.size > WARN_BYTES) {
    add('WARN', fileName, '(file)', `size ${(stat.size / 1048576).toFixed(2)} MB is close to the 12 MB limit`);
  }

  let doc;
  try {
    doc = await io.read(filePath);
  } catch (err) {
    add('FAIL', fileName, '(file)', `cannot parse GLB: ${err.message.split('\n')[0]}`);
    return;
  }

  const root = doc.getRoot();
  const topNodes = [...new Set(root.listScenes().flatMap((s) => s.listChildren()))];
  if (topNodes.length === 0) add('FAIL', fileName, '(file)', 'no scene nodes');

  const topByName = new Map();
  for (const n of topNodes) {
    const name = n.getName();
    if (!name) add('FAIL', fileName, '(unnamed)', 'top-level node has no name');
    topByName.set(name, n);
  }

  // Expected top-level nodes present?
  if (spec) {
    for (const expected of Object.keys(spec.nodes)) {
      if (!topByName.has(expected)) add('FAIL', fileName, expected, 'missing expected top-level node');
    }
  }

  for (const top of topNodes) {
    const name = top.getName() || '(unnamed)';
    const nodeSpec = spec?.nodes[name] ?? null;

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
    let min = [Infinity, Infinity, Infinity];
    let max = [-Infinity, -Infinity, -Infinity];
    const primMsgs = new Set();
    let anyPrim = false;

    for (const node of subtree) {
      const mesh = node.getMesh();
      if (!mesh) continue;
      const world = node.getWorldMatrix();
      const meshExtras = mesh.getExtras() ?? {};

      // Morph target requirement for this descendant.
      if (nodeSpec?.morph && nodeSpec.morph[node.getName()]) {
        const want = nodeSpec.morph[node.getName()];
        const has = mesh.listPrimitives().some((p) => p.listTargets().length > 0);
        const named = Array.isArray(meshExtras.targetNames) && meshExtras.targetNames.includes(want);
        if (!has) primMsgs.add(`"${node.getName()}" has no morph targets (need "${want}")`);
        else if (!named) primMsgs.add(`"${node.getName()}" morph target "${want}" not found (mesh extras.targetNames)`);
      }

      for (const prim of mesh.listPrimitives()) {
        anyPrim = true;
        const mat = prim.getMaterial();
        const matName = mat ? mat.getName() : '';
        const where = `${node.getName()}/${matName || '(no material)'}`;

        const mode = prim.getMode();
        if (mode !== MODE_TRIANGLES) primMsgs.add(`${where}: primitive mode ${mode}, must be triangles`);
        else tris += primTriangles(prim);

        if (!mat && node.getName() !== 'terrain') primMsgs.add(`${node.getName()}: primitive has no material`);
        else if (!matName && node.getName() === 'terrain') { /* the engine supplies the ground shader */ }
        else if (!matName) primMsgs.add(`${node.getName()}: material has no name`);
        else if (!ALLOWED_PREFIXES.some((p) => matName.startsWith(p))) {
          primMsgs.add(`${where}: material name prefix not allowed (use ${ALLOWED_PREFIXES.join(' ')})`);
        }

        if (mat && matName.startsWith('leaf_')) {
          if (mat.getAlphaMode() !== 'MASK') primMsgs.add(`${where}: leaf material alphaMode ${mat.getAlphaMode()}, must be MASK`);
          if (!mat.getDoubleSided()) primMsgs.add(`${where}: leaf material must be doubleSided`);
        }

        const pos = prim.getAttribute('POSITION');
        const normal = prim.getAttribute('NORMAL');
        const color = prim.getAttribute('COLOR_0');
        if (!normal) primMsgs.add(`${where}: missing NORMAL`);
        if (!color) primMsgs.add(`${where}: missing COLOR_0`);
        if (hasNaN(pos)) primMsgs.add(`${where}: NaN in POSITION`);
        if (hasNaN(normal)) primMsgs.add(`${where}: NaN in NORMAL`);

        const isFoliage = fileName === 'plants.glb' || matName.startsWith('leaf_');
        if (isFoliage) {
          const wind = prim.getAttribute('_WIND');
          if (!wind) primMsgs.add(`${where}: foliage mesh missing _WIND attribute`);
          else if (wind.getComponentType() !== COMPONENT_FLOAT) primMsgs.add(`${where}: _WIND must be float`);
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

    if (nodeSpec?.tris !== undefined && tris > nodeSpec.tris) {
      add('FAIL', fileName, name, `triangles ${tris} exceed budget ${nodeSpec.tris}`);
    }

    const size = anyPrim && Number.isFinite(min[0])
      ? [max[0] - min[0], max[1] - min[1], max[2] - min[2]]
      : [0, 0, 0];

    rows.push({
      file: fileName,
      node: name,
      tris,
      budget: nodeSpec?.tris,
      size,
    });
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
