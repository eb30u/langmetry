'use strict';

// Thin Node transport/CLI shim for the Elm-compiled calculator.
// All tokenizing, parsing, evaluation, and CLI protocol logic lives in src/Main.elm.
// This script only reads process.argv and stdin, exchanges JSON over Elm ports,
// and writes process.stdout / process.stderr and the process exit code.

const fs = require('fs');
const path = require('path');

function main() {
  const compiledPath = path.join(__dirname, 'main.js');
  // Suppress only Elm's non-optimized DEV banner so stderr stays clean for error lines.
  const originalWarn = console.warn;
  console.warn = (...warnArgs) => {
    if (typeof warnArgs[0] === 'string' && warnArgs[0].startsWith('Compiled in DEV mode.')) {
      return;
    }
    originalWarn(...warnArgs);
  };
  const { Elm } = require(compiledPath);
  console.warn = originalWarn;

  const args = process.argv.slice(2);
  let stdin = '';
  try {
    stdin = fs.readFileSync(0, 'utf8');
  } catch (_err) {
    stdin = '';
  }

  const app = Elm.Main.init({ flags: null });

  app.ports.toJs.subscribe((responseJson) => {
    let response;
    try {
      response = JSON.parse(responseJson);
    } catch (err) {
      process.stderr.write(String(err) + '\n');
      process.exit(1);
      return;
    }
    if (response.stdout) {
      process.stdout.write(response.stdout);
    }
    if (response.stderr) {
      process.stderr.write(response.stderr);
    }
    process.exit(response.exit);
  });

  app.ports.fromJs.send(JSON.stringify({ args, stdin }));
}

main();
