import assert from "node:assert/strict";
import { analyze, engineSource } from "../app/web/js/studio-engine.js";

const bundle = {
  times: ["00:00", "00:10", "00:20", "00:30"], heights: [127, 142],
  metrics: { wind: [[8, 7], [10, 5], [null, 3], [0, null]] },
};
const spec = {
  metric: "formula", formula_label: "动压", formula_unit: "Pa",
  lower_m: 127, upper_m: null, threshold: 40, min_samples: 1,
  expression: ["*", ["*", ["*", 0.5, 1.225], "low"], "low"],
};
const expected = [39.2, 61.25, null, 0];
for (const metric of [undefined, (low, high, dz) => 0.5 * 1.225 * low * low]) {
  const result = analyze(bundle, spec, metric);
  assert.deepEqual(result.samples.map(s => s.value), expected);
  assert.equal(result.unit, "Pa");
  assert.deepEqual(result.events.map(e => e.startIndex), [1]);
}
const two = { ...spec, upper_m: 142, expression: ["/", ["-", "high", "low"], "dz"], threshold: -0.1 };
assert.deepEqual(analyze(bundle, two).samples.map(s => s.value), [-1/15, -5/15, null, null]);
assert.equal(analyze(bundle, two).hitCount, 1);
function values(expression) {
  return analyze(bundle, { ...two, expression }).samples.map(s => s.value);
}
assert.deepEqual(values("high"), [7, 5, 3, null]);
assert.deepEqual(values(["/", 1, "low"]), [0.125, 0.1, null, null]);
assert.deepEqual(values(["sqrt", ["-", "low", 9]]), [null, 1, null, null]);
assert.deepEqual(values(["min", ["abs", ["neg", "high"]], ["max", 3, 5]]), [5, 5, 3, null]);
assert.equal(values(["hypot", 3, 4])[0], 5);
assert.equal(values(["max", "high", "low", 6])[0], 8);
assert.equal(values(["hypot", "low"])[0], 8);
assert.throws(() => analyze(bundle, { ...spec, expression: "high" }), /上层/);
assert.throws(() => values(["unknown", "low"]), /公式/);
assert.throws(() => values(["sqrt", "low", "high"]), /数量/);
assert.match(engineSource(), /function compileFormula/);
