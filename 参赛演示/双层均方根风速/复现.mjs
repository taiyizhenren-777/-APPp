import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { analyze } from "../../气象智创工厂移动端APP开发包_v3.1/app/web/js/studio-engine.js";
import { exportHtml } from "../../气象智创工厂移动端APP开发包_v3.1/app/web/js/studio-export.js";
import { metric, run, spec } from "./双层均方根风速.mjs";

const here = import.meta.url;
const seeds = new URL("../../气象智创工厂移动端APP开发包_v3.1/app/seed/", here);
const readSeed = async name => JSON.parse(await readFile(new URL(name, seeds), "utf8"));

const observation = await readSeed("dbs_2026-09-02.json");
const result = run(observation);
const lower = observation.heights.indexOf(spec.lower_m);
const upper = observation.heights.indexOf(spec.upper_m);
assert.ok(lower >= 0 && upper >= 0, "所选高度必须存在于原始廓线");
for (const [index, row] of observation.metrics.wind.entries()) {
  const expected = Math.hypot(row[lower], row[upper]) / Math.SQRT2;
  assert.ok(Math.abs(result.samples[index].value - expected) < 1e-12, observation.times[index]);
}
const intervals = result.events.map(event => [
  observation.times[event.startIndex], observation.times[event.endIndex], event.count,
]);
assert.deepEqual([result.validCount, result.hitCount, intervals.length], [144, 9, 2]);
assert.deepEqual(intervals, [
  ["2026-09-02 00:00:00", "2026-09-02 00:20:00", 3],
  ["2026-09-02 16:40:00", "2026-09-02 16:50:00", 2],
]);
console.log(`9 月 2 日 · ${spec.lower_m}/${spec.upper_m} m · 阈值 ${spec.threshold} m/s`);
console.log(`${result.validCount} 个有效时次，${result.hitCount} 个达阈时次，${intervals.length} 段连续事件`);
for (const [first, last, count] of intervals) console.log(`${first} 至 ${last}，${count} 点`);

if (process.argv.includes("--export")) {
  const synthetic = await readSeed("dbs_EXT_ZENODO_1475197.json");
  assert.equal(synthetic.meta.synthetic, true);
  const transferred = { ...spec, lower_m: 20, upper_m: 40, threshold: 9 };
  for (const [threshold, hits, events] of [[9, 9, 2], [10, 0, 0]]) {
    const trial = analyze(synthetic, { ...transferred, threshold }, metric);
    assert.deepEqual([trial.validCount, trial.hitCount, trial.events.length], [24, hits, events]);
  }
  const source = await readFile(new URL("./双层均方根风速.mjs", here), "utf8");
  const html = exportHtml(synthetic, transferred, {
    dataset_name: synthetic.name,
    mode: "Gemini 4 Hydrogen 原始生成记录（127/142 m），本页将相同指标用于合成廓线（20/40 m）",
    source: source.replace(/\r\n/g, "\n"),
  });
  await writeFile(new URL("./沿海风电廓线复盘.html", here), html, "utf8");
  console.log("已从合成廓线和当前产品导出器生成 沿海风电廓线复盘.html");
}
