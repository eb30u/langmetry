// JavaScript FFI for the Gleam Polycalc implementation.
//
// Only process I/O and floating-point math primitives live here; all
// tokenizing, parsing, precedence, domain checks, and error handling are
// implemented in Gleam (src/calc.gleam).

import { toList } from "./gleam.mjs";
import * as fs from "node:fs";

export function argv() {
  return toList(process.argv.slice(2));
}

export function read_stdin() {
  try {
    return fs.readFileSync(0, "utf8");
  } catch (_) {
    return "";
  }
}

export function set_exit_code(code) {
  process.exitCode = code;
}

export function parse_number(text) {
  return Number(text);
}

export function is_finite(x) {
  return Number.isFinite(x);
}

export function is_nan(x) {
  return Number.isNaN(x);
}

export function pow(base, exponent) {
  return Math.pow(base, exponent);
}

export function fmod(dividend, divisor) {
  return dividend % divisor;
}

export function sqrt(x) {
  return Math.sqrt(x);
}

export function cbrt(x) {
  return Math.cbrt(x);
}

export function log(x) {
  return Math.log(x);
}

export function log10(x) {
  return Math.log10(x);
}

export function log2(x) {
  return Math.log2(x);
}

export function exp(x) {
  return Math.exp(x);
}

export function sin(x) {
  return Math.sin(x);
}

export function cos(x) {
  return Math.cos(x);
}

export function tan(x) {
  return Math.tan(x);
}

export function asin(x) {
  return Math.asin(x);
}

export function acos(x) {
  return Math.acos(x);
}

export function atan(x) {
  return Math.atan(x);
}

export function sinh(x) {
  return Math.sinh(x);
}

export function cosh(x) {
  return Math.cosh(x);
}

export function tanh(x) {
  return Math.tanh(x);
}

export function asinh(x) {
  return Math.asinh(x);
}

export function acosh(x) {
  return Math.acosh(x);
}

export function atanh(x) {
  return Math.atanh(x);
}
