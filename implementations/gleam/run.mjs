// Entry point for the compiled Gleam calculator (JavaScript target).
// Build with `gleam build --target javascript` first, then run:
//   node run.mjs [--deg|--rad] [--ans N] [expr]

import { main } from "./build/dev/javascript/polycalc/calc.mjs";

main();
