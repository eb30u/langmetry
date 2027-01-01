#!/usr/bin/env node
// Portable offline Sibilant 0.5.6 build wrapper (C04I staged).
// Invokes pre-existing local Sibilant npm package's bin/sibilant JS entry with
// process.execPath (native node binary — no .cmd shim, no shell, no py launcher
// needed so build[0] survives V3 first-command narrowing on Windows and POSIX).
// Preserves exact original build flags [-o . calc.sibilant] and cwd = build.js dir.
// Uses Node stdlib only and never runs npm install or downloads packages.
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const EXPECTED_VERSION = "0.5.6";
const ENTRY_MARKER = path.join(".tools", "v35", "npm", "node_modules", "sibilant", "bin", "sibilant");

function isFile(p) {
  try {
    return fs.statSync(p).isFile();
  } catch (_e) {
    return false;
  }
}

function validEntry(entry) {
  if (!isFile(entry)) return null;
  const resolved = path.resolve(entry);
  const pkgPath = path.resolve(path.dirname(resolved), "..", "package.json");
  try {
    const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
    if (!pkg || pkg.version !== EXPECTED_VERSION) return null;
    return resolved;
  } catch (_e) {
    return null;
  }
}

function findSibilantEntry(opts = {}) {
  const scriptDir = path.resolve(opts.scriptDir || __dirname);
  const env = opts.env || process.env;
  const pathEnv = opts.pathEnv !== undefined ? opts.pathEnv : (env.PATH || "");
  const delim = opts.pathDelimiter || path.delimiter;
  const marker = opts.marker || ENTRY_MARKER;

  const starts = [scriptDir];
  for (const entry of pathEnv.split(delim)) {
    if (entry && entry.trim()) starts.push(path.resolve(entry));
  }

  const seen = new Set();
  for (const start of starts) {
    let cur = start;
    while (true) {
      if (seen.has(cur)) break;
      seen.add(cur);
      const hit = validEntry(path.join(cur, marker));
      if (hit) return hit;
      const parent = path.dirname(cur);
      if (parent === cur) break;
      cur = parent;
    }
  }

  // Cross-platform standard npm resolution fallback (local/global module paths only, never network).
  for (const base of [scriptDir, process.cwd()]) {
    try {
      const pkgPath = require.resolve("sibilant/package.json", { paths: [base] });
      const hit = validEntry(path.join(path.dirname(pkgPath), "bin", "sibilant"));
      if (hit) return hit;
    } catch (_e) {
      // Continue searching offline candidates.
    }
  }
  return null;
}

function main(opts = {}) {
  const stderr = opts.stderr || process.stderr;
  const scriptDir = path.resolve(opts.scriptDir || __dirname);
  const entry = findSibilantEntry(opts);
  if (!entry) {
    stderr.write("Error: cached Sibilant 0.5.6 bin/sibilant entry not found offline\n");
    return 1;
  }
  const argv = [process.execPath, entry, "-o", ".", "calc.sibilant"];
  if (opts.planOnly) {
    return { argv, cwd: scriptDir };
  }
  const spawnImpl = opts.spawnSyncImpl || spawnSync;
  const res = spawnImpl(process.execPath, [entry, "-o", ".", "calc.sibilant"], {
    cwd: scriptDir,
    stdio: "inherit",
    shell: false,
  });
  if (res && res.error) {
    stderr.write(String(res.error) + "\n");
    return 1;
  }
  return res && res.status !== null && res.status !== undefined ? res.status : 1;
}

if (require.main === module) {
  process.exit(main());
}

module.exports = { findSibilantEntry, main, EXPECTED_VERSION, ENTRY_MARKER };
