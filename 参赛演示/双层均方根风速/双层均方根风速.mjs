import { analyze } from "../../气象智创工厂移动端APP开发包_v3.1/app/web/js/studio-engine.js";

export const spec = {
  "title": "双层均方根风速复盘",
  "metric": "formula",
  "formula_label": "双层均方根风速",
  "formula_unit": "m/s",
  "lower_m": 127,
  "upper_m": 142,
  "threshold": 8,
  "min_samples": 2,
  "start_time": "",
  "end_time": "",
  "expression": [
    "sqrt",
    [
      "/",
      [
        "+",
        [
          "*",
          "low",
          "low"
        ],
        [
          "*",
          "high",
          "high"
        ]
      ],
      2
    ]
  ],
  "formula": "Math.sqrt((low * low + high * high) / 2)"
};

export function metric(low, high, dz) {
  return Math.sqrt((low * low + high * high) / 2);
}

export function run(bundle) {
  return analyze(bundle, spec, metric);
}
