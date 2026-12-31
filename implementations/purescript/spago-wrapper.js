// Build helper invoked by local spago.cmd.
// Preserves `Path` casing in the environment block and delegates to the real spago.
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const env = {};
let pathValue = process.env.PATH || process.env.Path || "";
for (const [key, value] of Object.entries(process.env)) {
  if (key.toUpperCase() === "PATH") {
    pathValue = value;
  } else {
    env[key] = value;
  }
}
env.Path = pathValue;

const selfDir = path.resolve(__dirname).toLowerCase();
const searchDirs = pathValue.split(";").filter(Boolean);
let spagoBundle = null;

for (const dir of searchDirs) {
  const resolvedDir = path.resolve(dir);
  if (resolvedDir.toLowerCase() === selfDir) continue;
  const candidate = path.join(resolvedDir, "node_modules", "spago", "bin", "bundle.js");
  if (fs.existsSync(candidate)) {
    spagoBundle = candidate;
    break;
  }
}

if (!spagoBundle) {
  const appdata = process.env.APPDATA || process.env.appdata;
  if (appdata) {
    const candidate = path.join(appdata, "npm", "node_modules", "spago", "bin", "bundle.js");
    if (fs.existsSync(candidate)) spagoBundle = candidate;
  }
}

if (!spagoBundle) {
  console.error("spago-wrapper: could not locate spago bundle.js");
  process.exit(1);
}

const result = spawnSync(process.execPath, [spagoBundle, ...process.argv.slice(2)], {
  stdio: "inherit",
  env,
});

process.exit(result.status === null ? 1 : result.status);
