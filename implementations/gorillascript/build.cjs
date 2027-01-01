// Build wrapper for GorillaScript 0.9.10 on modern Node.js.
// Patches legacy Map/Set/WeakMap call patterns and os.tmpDir, then invokes
// the vendored GorillaScript compiler CLI.

const path = require('path');

for (const key of ['Map', 'Set']) {
  const Orig = global[key];
  global[key] = function (...args) { return new Orig(...args); };
  global[key].prototype = Orig.prototype;
}
require('os').tmpDir = require('os').tmpdir;
const NativeMap = global.WeakMap;
global.WeakMap = function (...args) { return new NativeMap(...args); };
global.WeakMap.prototype = NativeMap.prototype;

const fs = require('fs');
const relCompiler = path.join(
  '.tools', 'v35', 'npm', 'node_modules', 'gorillascript', 'lib', 'command.js'
);

function findCompiler() {
  const starts = [__dirname];
  for (const entry of (process.env.PATH || '').split(path.delimiter)) {
    if (entry) starts.push(path.resolve(entry));
  }
  const seen = new Set();
  for (const start of starts) {
    let dir = start;
    while (!seen.has(dir)) {
      seen.add(dir);
      const candidate = path.join(dir, relCompiler);
      if (fs.existsSync(candidate)) return candidate;
      const parent = path.dirname(dir);
      if (parent === dir) break;
      dir = parent;
    }
  }
  return null;
}

const compiler = findCompiler();
if (!compiler) {
  console.error('GorillaScript compiler not found via script path or PATH (.tools/v35/npm); activate env.ps1');
  process.exit(1);
}
require(compiler);
