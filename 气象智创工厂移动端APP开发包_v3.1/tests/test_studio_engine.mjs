import assert from "node:assert/strict";
import fs from "node:fs";
import { analyze, verifyPhysics } from "../app/web/js/studio-engine.js";
import { exportHtml } from "../app/web/js/studio-export.js";

const load = day => JSON.parse(fs.readFileSync(new URL("../app/seed/dbs_2026-09-0" + day + ".json", import.meta.url)));
const day = load(2);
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
  fs.writeFileSync(process.argv[2], exportHtml(day, base, {
    dataset_name: day.name, mode: "测试生成", source: "风速 < 阈值",
  }));
}
console.log("通过两天雷达数据、精确层、阈值比较、连续事件、方向、静风和缺测回归。");
import "./test_studio_formula.mjs";
