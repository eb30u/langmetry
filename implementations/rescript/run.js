'use strict';

// Thin Node I/O wrapper for the Polycalc ReScript evaluator.
// All tokenizing, parsing, evaluation and formatting live in src/Main.res;
// this file only bridges process argv/stdin/stdout/stderr/exit.
const fs = require('fs');
const { handle } = require('./src/Main.res.js');

let stdin = '';
if (!process.stdin.isTTY) {
  try {
    stdin = fs.readFileSync(0, 'utf8');
  } catch (_err) {
    stdin = '';
  }
}

try {
  const reply = JSON.parse(
    handle(JSON.stringify({ args: process.argv.slice(2), stdin }))
  );
  if (reply.stdout) process.stdout.write(reply.stdout);
  if (reply.stderr) process.stderr.write(reply.stderr);
  process.exitCode = reply.exit;
} catch (_err) {
  process.stderr.write('Error: syntax\n');
  process.exitCode = 1;
}
