#!/usr/bin/env node
// build-assets.mjs — run the headless Blender asset scripts in blender/, in order.
//
// Usage:
//   node tools/build-assets.mjs                 # run every script that exists, in order
//   node tools/build-assets.mjs trees rocks     # run only these (with or without .py)
//
// Env:
//   BLENDER  path to the Blender executable (default /Applications/Blender.app/Contents/MacOS/Blender)
//
// Each script is run as: <BLENDER> -b --factory-startup -P blender/<script>.py   (no shell)
// Stops at the first failure. Fails when Blender exits non-zero OR prints a Python Traceback.

import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const BLENDER_DIR = path.join(ROOT, 'blender');
const BLENDER = process.env.BLENDER || '/Applications/Blender.app/Contents/MacOS/Blender';
const SCRIPTS = ['butterflies.py', 'trees.py', 'rocks.py', 'plants.py', 'flowers.py', 'cabin.py', 'cave.py', 'deer.py', 'fox.py', 'rabbit.py', 'jay.py', 'level.py'];
const TRACEBACK = 'Traceback (most recent call last)';

function normalize(name) {
  const base = path.basename(name);
  return base.endsWith('.py') ? base : `${base}.py`;
}

function fmtDuration(ms) {
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`;
}

function runBlender(script) {
  return new Promise((resolve, reject) => {
    const args = ['-b', '--factory-startup', '-P', path.join(BLENDER_DIR, script)];
    const started = performance.now();
    let output = '';

    let child;
    try {
      child = spawn(BLENDER, args, { cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'] });
    } catch (err) {
      reject(new Error(`cannot start Blender at "${BLENDER}": ${err.message}`));
      return;
    }

    child.on('error', (err) => {
      if (err.code === 'ENOENT') {
        reject(new Error(`Blender not found at "${BLENDER}" (set BLENDER=/path/to/Blender)`));
      } else {
        reject(new Error(`failed to run Blender: ${err.message}`));
      }
    });

    const onData = (stream) => (chunk) => {
      const text = chunk.toString();
      output += text;
      stream.write(text);
    };
    child.stdout.on('data', onData(process.stdout));
    child.stderr.on('data', onData(process.stderr));

    child.on('close', (code, signal) => {
      const duration = performance.now() - started;
      if (code !== 0) {
        reject(new Error(`${script} failed: Blender exited with ${signal ? `signal ${signal}` : `code ${code}`} after ${fmtDuration(duration)}`));
        return;
      }
      if (output.includes(TRACEBACK)) {
        reject(new Error(`${script} failed: Python Traceback in Blender output after ${fmtDuration(duration)}`));
        return;
      }
      resolve(duration);
    });
  });
}

async function main() {
  const requested = process.argv.slice(2).map(normalize);
  const unknown = requested.filter((r) => !SCRIPTS.includes(r));
  if (unknown.length) {
    console.error(`Unknown script name(s): ${unknown.join(', ')}. Known: ${SCRIPTS.join(', ')}`);
    process.exitCode = 2;
    return;
  }

  const selected = SCRIPTS.filter((s) => requested.length === 0 || requested.includes(s));
  const toRun = [];
  for (const s of selected) {
    if (fs.existsSync(path.join(BLENDER_DIR, s))) toRun.push(s);
    else console.log(`skip  ${s} (not found in blender/)`);
  }

  if (toRun.length === 0) {
    console.error('No build scripts to run.');
    process.exitCode = 1;
    return;
  }

  console.log(`Blender: ${BLENDER}`);
  const totalStart = performance.now();
  const results = [];
  for (const script of toRun) {
    console.log(`\n==> ${script}`);
    try {
      const ms = await runBlender(script);
      results.push({ script, ok: true, ms });
      console.log(`==> ${script} OK in ${fmtDuration(ms)}`);
    } catch (err) {
      results.push({ script, ok: false, ms: 0 });
      console.error(`\nBUILD FAILED: ${err.message}`);
      process.exitCode = 1;
      break;
    }
  }

  console.log('\nSummary:');
  for (const r of results) console.log(`  ${r.ok ? 'OK  ' : 'FAIL'} ${r.script}${r.ok ? `  ${fmtDuration(r.ms)}` : ''}`);
  console.log(`Total: ${fmtDuration(performance.now() - totalStart)}`);
}

main().catch((err) => {
  console.error(`build-assets crashed: ${err.message}`);
  process.exitCode = 1;
});
