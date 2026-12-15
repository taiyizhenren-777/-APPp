import assert from "node:assert/strict";
import fs from "node:fs";
import { analyze, vectorShearGrid, verifyPhysics } from "../app/web/js/studio-engine.js";
import { exportHtml } from "../app/web/js/studio-export.js";
import { drawBarbGlyph, drawProfile, isValid, scanCoordinates } from "../app/web/js/charts/core.js";

const load = day => JSON.parse(fs.readFileSync(new URL("../app/seed/dbs_2026-09-0" + day + ".json", import.meta.url)));
const day = load(2);
const scan = JSON.parse(fs.readFileSync(new URL("../app/seed/ppi_0.92.json", import.meta.url)));
const lookup = scanCoordinates(scan.azimuths, scan.gates);
assert.equal(lookup.bearings, 83);
scan.azimuths.forEach(angle => assert.equal(lookup.ray(angle), scan.azimuths.lastIndexOf(angle)));
scan.gates.forEach((gate, i) => assert.equal(lookup.gate(gate), i));
assert.equal(lookup.ray(359.9), 83);
assert.equal(lookup.ray(0.1), 0);
assert.equal(lookup.gate(298), -1);
assert.equal(lookup.gate(34501), -1);
const partial = scanCoordinates([350, 355, 0, 5, 10], [300, 450, 750]);
assert.equal(partial.ray(-4), 1);
assert.equal(partial.ray(180), -1);
assert.equal(partial.gate(450), 1);
const grid = vectorShearGrid(day.metrics.wind, day.metrics.dir, day.heights);
assert.equal(grid.flat().filter(Number.isFinite).length, 14890);
const peak = grid[day.times.indexOf("2026-09-02 08:50:00")][day.heights.indexOf(2132)];
assert.ok(Math.abs(peak - 0.08713841991091957) < 1e-12);
assert.equal(grid.length, 144);
assert.equal(grid[0].length, 293);
// The vertical preview for 12:40 must start a new stroke above 195 missing layers.
const row = day.metrics.wind[76];
const strokes = [];
const dots = [];
const context = new Proxy({
  moveTo: () => strokes.push("move"), lineTo: () => strokes.push("line"),
  arc: (x, y) => dots.push([x, y]),
}, { get: (target, key) => target[key] ?? (() => {}) });
globalThis.window = { devicePixelRatio: 1 };
drawProfile({ style: {}, getContext: () => context }, { heights: day.heights, values: row });
const layers = row.flatMap((v, i) => isValid(v) ? [i] : []);
assert.equal(layers[layers.indexOf(89) + 1], 285);
assert.deepEqual(strokes, layers.map((h, i) => i && h === layers[i - 1] + 1 ? "line" : "move"));
assert.equal(dots.length, layers.length);
// The direction profile must break at north, and a single valid layer belongs at mid-height.
strokes.length = 0;
dots.length = 0;
const profile = { style: {}, getContext: () => context };
drawProfile(profile, { heights: [10, 20, 30], values: [359, 3, 7], direction: true, fit: true });
assert.deepEqual(strokes, ["move", "move", "line"]);
dots.length = 0;
drawProfile(profile, { heights: [10, 20, 30], values: [1, null, null], height: 300, fit: true });
assert.equal(dots[0][1], 145);
// A northerly wind has the feathers on the north end. 5/10/50 kt map to half/full/flag.
function glyph(knots, from) {
  const path = [];
  drawBarbGlyph(new Proxy({}, { get: (_, name) => (...xy) => path.push([name, ...xy]) }),
    0, 0, knots * 1852 / 3600, from);
  return path;
}
const half = glyph(5, 0), whole = glyph(10, 0);
assert.equal(whole[2][2], -7);
assert.equal(glyph(10, 90)[2][1], 7);
assert.ok(whole[6][1] > half[6][1]);
assert.equal(glyph(65, 315).filter(p => p[0] === "fill").length, 1);
assert.equal(glyph(65, 315).filter(p => p[0] === "stroke").length, 3);
assert.equal(glyph(0, 0)[1][0], "arc");
const base = {
  title: "风廓线复盘", metric: "vector_shear", lower_m: 127, upper_m: 142,
  threshold: 0.020, min_samples: 1, start_time: "", end_time: "",
};
function run(bundle, overrides = {}) {
  return analyze(bundle, { ...base, ...overrides });
}

const daily = run(day);
assert.equal(daily.validCount, 144);
assert.equal(daily.hitCount, 26);
assert.equal(daily.missingCount, 0);
assert.equal(daily.events.length, 15);
const longest = daily.events.reduce((a, b) => b.count > a.count ? b : a);
assert.equal(longest.count, 6);
assert.equal(day.times[longest.startIndex], "2026-09-02 03:50:00");
assert.equal(day.times[longest.endIndex], "2026-09-02 04:40:00");
assert.ok(Math.abs(daily.samples[6].value - 0.02675004869) < 1e-10);
assert.deepEqual(daily.samples[6].readings, [
  { height: 127, wind: 5.3, dir: 340.12 }, { height: 142, wind: 5.7, dir: 339.79 },
]);
assert.equal(run(day, { threshold: 0.03 }).hitCount, 0);
assert.equal(run(day, { min_samples: 6 }).events.length, 1);
assert.equal(run(day, { min_samples: 7 }).hitCount, 26);
assert.equal(run(day, { min_samples: 7 }).events.length, 0);

const high = { lower_m: 2956, upper_m: 2970 };
const scarce = run(day, high);
assert.equal(scarce.validCount, 3);
assert.equal(scarce.missingCount, 141);
const insufficient = run(day, { ...high, start_time: "03:50", end_time: "04:40" });
assert.equal(insufficient.validCount, 0);
assert.equal(insufficient.missingCount, 6);
assert.equal(insufficient.peak, null);
assert.equal(insufficient.samples.length, day.times.length);
assert.equal(insufficient.samples.filter(s => s.eligible).length, 6);

const single = { metric: "wind_speed", threshold: 8 };
assert.equal(run(day, single).hitCount, 8);
assert.equal(run(load(1), single).hitCount, 20);
for (const name of fs.readdirSync(new URL("../app/seed/", import.meta.url)).filter(name => name.startsWith("dbs_EXT_"))) {
  const hourly = JSON.parse(fs.readFileSync(new URL("../app/seed/" + name, import.meta.url)));
  const settings = { ...single, lower_m: hourly.heights[0], threshold: 0.1, min_samples: 2 };
  assert.equal(hourly.step_sec, 3600);
  assert.equal(hourly.stats.step_sec, 3600);
  assert.deepEqual(run(hourly, settings).events.map(e => e.count), [24]);
  const oldBundle = { ...hourly, step_sec: 600, stats: { step_sec: 600 } };
  assert.deepEqual(run(oldBundle, settings).events.map(e => e.count), [24]);
}
assert.deepEqual(run(day, { lower_m: 128 }).missingHeights, [128]);
assert.equal(run(day, { lower_m: 128 }).missingCount, 144);

const fixture = {
  heights: [10, 20],
  times: ["00:00", "00:10", "00:20", "00:30", "00:40", "00:50", "01:10", "01:20"],
  step_sec: 600,
  metrics: {
    wind: [[5, 5], [5, 5], [0, 0], [0, 10], [999, 5], [5, 5], [5, 5], [5, 5]],
    dir: [[0, 360], [0, 180], [null, null], [null, 0], [90, 0], [90, 270], [90, 270], [-999, 270]],
  },
};
const vector = run(fixture, { lower_m: 10, upper_m: 20, threshold: 1 });
assert.deepEqual(vector.samples.map(s => s.value), [0, 1, 0, 1, null, 1, 1, null]);
assert.deepEqual(vector.events.map(e => [e.startIndex, e.endIndex]), [[1, 1], [3, 3], [5, 5], [6, 6]]);
assert.equal(vector.validCount, 6);
assert.equal(vector.hitCount, 4);
assert.equal(vector.missingCount, 2);
assert.deepEqual(vector.samples.map(s => s.scalarGradient), [0, 0, 0, 1, null, 0, 0, 0]);
for (const direction of [0, 4, 57, 90, 173, 240, 359, 360]) {
  const aligned = { heights: [10, 60], times: ["00:00", "00:10", "00:20"], step_sec: 600,
    metrics: { wind: [[4, 5], [0, 1], [4, 4.999999999]], dir: [[direction, direction], [null, direction], [direction, direction]] } };
  const result = run(aligned, { lower_m: 10, upper_m: 60, threshold: 0.020 });
  assert.deepEqual(result.samples.map(s => s.hit), [true, true, false]);
}
const checks = verifyPhysics();
assert.equal(checks.length, 5);
assert.ok(checks.every(check => check.passed && check.expected === check.actual));
const oneLayer = run(fixture, { ...single, lower_m: 10 });
assert.equal(oneLayer.validCount, 7);
assert.equal(oneLayer.samples[2].value, 0);
assert.equal(oneLayer.samples[7].value, 5);
assert.throws(() => run(fixture, { ...high, start_time: "04:30", end_time: "03:00" }), /时分/);
assert.throws(() => run({ times: fixture.times, heights: fixture.heights }), /DBS/);

if (process.argv[2]) {
  fs.writeFileSync(process.argv[2], exportHtml(day, { ...base, title: "风切变事件复盘" }, {
    dataset_name: day.name, mode: "测试生成", source: "风速 < 阈值",
  }));
}
if (process.argv[3]) {
  const spec = { ...base, title: "层间风速差复盘", metric: "formula", formula_label: "有符号风速差",
    formula_unit: "m/s", formula: "(high - low)", expression: ["-", "high", "low"], threshold: -0.25 };
  fs.writeFileSync(process.argv[3], exportHtml(day, spec, { source: "自定义函数初版" }));
}
console.log("通过两天雷达数据、精确层、阈值比较、连续事件、方向、静风和缺测回归。");
import "./test_studio_formula.mjs";
