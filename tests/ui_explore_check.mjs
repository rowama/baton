// Runs the pure parts of ui/explore.js (no DOM, no fetch) and prints each call's result as JSON (tests/test_ui_explore_js.py).
import fs from "node:fs";
globalThis.window = {};
new Function(fs.readFileSync(process.argv[2], "utf8"))();
const E = window.BatonExplore;
const revive = (x) => (x && x.__set ? new Set(x.__set) : x);
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, "utf8")).map(([fn, ...args]) => E[fn](...args.map(revive)) ?? null)));
