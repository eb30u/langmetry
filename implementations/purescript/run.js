// Thin Node launcher for the PureScript-compiled calculator.
// Loads output/Main/index.js produced by `spago build`.
const mod = require("./output/Main/index.js");
const main = typeof mod.main === "function" ? mod.main : mod.default && mod.default.main;
main();
