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

const compiler = path.resolve(
  __dirname,
  '../../.tools/v35/npm/node_modules/gorillascript/lib/command'
);
require(compiler);
