// All calculations use original, unrounded readings. The standalone export embeds these same functions.
function numeric(raw) {
  if (typeof raw !== "number" && (typeof raw !== "string" || !raw.trim())) return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

export function windValue(raw) {
  const speed = numeric(raw);
  return speed !== null && speed >= 0 && speed !== 999 ? speed : null;
}

export function directionValue(raw) {
  const angle = numeric(raw);
  return angle !== null && angle >= 0 && angle <= 360 ? angle : null;
}

function observation(windRow, dirRow, column, height) {
  return {
    height,
    wind: windValue(windRow?.[column]),
    dir: directionValue(dirRow?.[column]),
  };
}

function timestamp(value) {
  // Treat unzoned instrument timestamps as one clock, independent of the viewer's local timezone.
  let text = String(value ?? "").trim().replace(" ", "T");
  if (/^\d{2}:\d{2}/.test(text)) text = "1970-01-01T" + text;
  if (/^\d{4}-\d\d-\d\dT/.test(text) && !/(Z|[+-]\d\d:?\d\d)$/i.test(text)) text += "Z";
  return Date.parse(text);
}

function timeOfDay(value) {
  return String(value ?? "").match(/(?:^|[T ])(\d\d:\d\d)(?::|$|Z|[+-])/)?.[1];
}

function sampleInterval(bundle, stamps) {
  const declared = Number(bundle.step_sec || bundle.stats?.step_sec);
  // Early built-in synthetic bundles copied the radar's 600 s interval onto hourly rows.
  // Respect the declared cadence of instrument data even when whole samples are missing.
  if (declared > 0 && !(bundle.origin === "builtin" && bundle.meta?.synthetic)) return declared;
  const differences = [];
  for (let i = 1; i < stamps.length; i += 1) {
    const delta = (stamps[i] - stamps[i - 1]) / 1000;
    if (delta > 0) differences.push(delta);
  }
  differences.sort((a, b) => a - b);
  return differences.length ? differences[Math.floor((differences.length - 1) / 2)] : declared || 0;
}

function measure(readings) {
  if (readings.length === 1) return readings[0].wind;
  const [low, high] = readings;
  if (low.wind === null || high.wind === null) return null;
  const dz = high.height - low.height;
  if ((low.wind !== 0 && low.dir === null) || (high.wind !== 0 && high.dir === null)) return null;
  if (low.wind === 0 || high.wind === 0) return Math.abs(high.wind - low.wind) / dz;
  // The chord length is rotation-invariant, including exact equal-direction threshold ties.
  const angle = Math.abs(high.dir - low.dir);
  const halfAngle = Math.min(angle, 360 - angle) * Math.PI / 360;
  const cross = 2 * Math.sqrt(high.wind * low.wind) * Math.sin(halfAngle);
  return Math.hypot(high.wind - low.wind, cross) / dz;
}

// Compile an arithmetic expression once for the whole profile. Variable references
// determine which measured winds are required at each time, including high-only formulas.
function compileFormula(expression) {
  const variables = new Set();
  const operations = {
    "+": (a, b) => a + b, "-": (a, b) => a - b, "*": (a, b) => a * b,
    "/": (a, b) => a / b, neg: a => -a, abs: a => Math.abs(a),
    sqrt: a => Math.sqrt(a), hypot: (...args) => Math.hypot(...args),
    min: (...args) => Math.min(...args), max: (...args) => Math.max(...args),
  };
  function visit(node) {
    if (Number.isFinite(node)) return () => node;
    if (["low", "high", "dz"].includes(node)) {
      variables.add(node);
      return values => values[node];
    }
    if (!Array.isArray(node) || !Object.hasOwn(operations, node[0])) {
      throw new Error("指标公式含有无法计算的项。");
    }
    const operation = operations[node[0]];
    const argsCount = node.length - 1;
    if (argsCount < 1 || (operation.length && argsCount !== operation.length)) {
      throw new Error("指标公式的运算参数数量不符。");
    }
    const args = node.slice(1).map(visit);
    return values => operation(...args.map(arg => arg(values)));
  }
  const evaluate = visit(expression);
  return { variables: [...variables], evaluate };
}

// Pair adjacent retained heights only. The same measure() also drives exported apps.
export function vectorShearGrid(wind, directions, heights) {
  return wind.map((speed, i) => {
    const readings = heights.map((z, j) => observation(speed, directions[i], j, z));
    return readings.slice(1).map((upper, j) => {
      const lower = readings[j];
      if (upper.height <= lower.height) return null;
      const value = measure([lower, upper]);
      return Number.isFinite(value) ? value : null;
    });
  });
}

export function analyze(bundle, spec, generatedMetric) {
  if (!Array.isArray(bundle?.times) || !Array.isArray(bundle.heights) || !Array.isArray(bundle.metrics?.wind)) {
    throw new Error("请选择带有时间、高度和风速矩阵的 DBS 廓线 JSON。");
  }
  if (!["vector_shear", "wind_speed", "formula"].includes(spec.metric)) throw new Error("未知的分析指标。");
  if (spec.metric === "vector_shear" && !bundle.metrics.dir?.length) {
    throw new Error("所选数据缺少风向。请选择单层风速或使用带风向的 DBS 文件。");
  }
  const formula = spec.metric === "formula" ? compileFormula(spec.expression) : null;
  const paired = spec.metric === "vector_shear" || (formula && spec.upper_m != null);
  const lower = numeric(spec.lower_m);
  const upper = numeric(spec.upper_m);
  const threshold = numeric(spec.threshold);
  const minimum = Number(spec.min_samples ?? 1);
  if (lower === null || (paired && (upper === null || upper <= lower))) {
    throw new Error("请选择实际高度。双层指标的上层须高于下层。");
  }
  if (!paired && (formula?.variables.includes("high") || formula?.variables.includes("dz"))) {
    throw new Error("该公式使用上层或层间距，请选择上层高度。");
  }
  if (threshold === null || (!formula && threshold < 0) || !Number.isInteger(minimum) || minimum < 1) {
    throw new Error("请检查指标阈值，连续采样点数须为正整数。");
  }
  const start = spec.start_time || "00:00";
  const end = spec.end_time || "23:59";
  const clock = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
  if (!clock.test(start) || !clock.test(end) || start > end) {
    throw new Error("请设置同日内有效的起止时分。");
  }
  const targets = paired ? [lower, upper] : [lower];
  const heights = bundle.heights.map(numeric);
  const columns = targets.map(height => heights.indexOf(height));
  const missingHeights = targets.filter((height, i) => columns[i] < 0);
  const stamps = bundle.times.map(timestamp);
  const stepSeconds = sampleInterval(bundle, stamps);
  const samples = [];
  const events = [];
  let active = null;
  let validCount = 0;
  let hitCount = 0;
  let missingCount = 0;
  let peak = null;
  let peakIndex = null;

  function closeEvent() {
    if (active && active.count >= minimum) events.push(active);
    active = null;
  }

  bundle.times.forEach((time, index) => {
    const hhmm = timeOfDay(time);
    const eligible = hhmm !== undefined && hhmm >= start && hhmm <= end;
    const readings = columns.map((column, i) => observation(
      bundle.metrics.wind[index], bundle.metrics.dir?.[index], column, targets[i],
    ));
    let value = null;
    if (eligible && formula) {
      const values = { low: readings[0].wind, high: readings[1]?.wind ?? null, dz: paired ? upper - lower : null };
      if (!missingHeights.length && formula.variables.every(name => values[name] !== null)) {
        const calculated = generatedMetric ? generatedMetric(values.low, values.high, values.dz) : formula.evaluate(values);
        if (Number.isFinite(calculated)) value = calculated;
      }
    } else if (eligible) {
      value = measure(readings);
    }
    const hit = value !== null && value >= threshold;
    const scalarGradient = eligible && spec.metric === "vector_shear" && readings.every(item => item.wind !== null)
      ? Math.abs(readings[1].wind - readings[0].wind) / (upper - lower) : null;
    const contiguous = stepSeconds > 0 && stamps[index] - stamps[index - 1] === stepSeconds * 1000;
    samples.push({ index, time, timestampMs: stamps[index], value, scalarGradient, eligible, hit, readings, contiguous });

    if (eligible && value === null) missingCount += 1;
    if (value !== null) {
      validCount += 1;
      if (peak === null || value > peak) {
        peak = value;
        peakIndex = index;
      }
    }
    if (!hit) {
      closeEvent();
      return;
    }
    hitCount += 1;
    if (active && !contiguous) closeEvent();
    if (!active) active = { startIndex: index, endIndex: index, count: 0, peakIndex: index, peak: value };
    active.endIndex = index;
    active.count += 1;
    if (value > active.peak) {
      active.peak = value;
      active.peakIndex = index;
    }
  });
  closeEvent();

  return {
    samples, events, validCount, hitCount, missingCount, peak, peakIndex, missingHeights, stepSeconds,
    unit: formula ? spec.formula_unit : paired ? "s⁻¹" : "m/s",
  };
}

export function verifyPhysics() {
  const spec = { metric: "vector_shear", lower_m: 10, upper_m: 20, threshold: 0.5, min_samples: 1 };
  function trial(wind, dir, overrides = {}) {
    const settings = { ...spec, ...overrides };
    return analyze({
      heights: [settings.lower_m, settings.upper_m],
      times: wind.map((_, i) => "2026-01-01 00:" + String(i * 10).padStart(2, "0") + ":00"),
      step_sec: 600, metrics: { wind, dir },
    }, settings);
  }
  const opposed = trial([[5, 5]], [[0, 180]]).samples[0];
  const north = trial([[5, 5]], [[359, 1]]).samples[0];
  const calm = trial([[0, 0]], [[null, null]]);
  const gap = trial([[0, 5], [null, 5], [0, 5]], [[0, 0], [null, 0], [0, 0]]);
  const limit = trial([[0, 1]], [[null, 0]], { upper_m: 60, threshold: 0.020 });
  const show = value => value === null ? "缺测" : value.toFixed(5) + " s⁻¹";
  return [
    { name: "同速反向 · 5 m/s，层差 10 m", expected: "1.00000 s⁻¹", actual: show(opposed.value),
      passed: Math.abs(opposed.value - 1) < 1e-10 && opposed.scalarGradient === 0 },
    { name: "风向跨北 · 359° 到 1°", expected: "0.01745 s⁻¹", actual: show(north.value),
      passed: north.value !== null && Math.abs(north.value - Math.sin(Math.PI / 180)) < 1e-10 },
    { name: "两层均为静风 · 风向缺测", expected: "有效，0.00000 s⁻¹",
      actual: (calm.validCount === 1 ? "有效，" : "无有效观测，") + show(calm.peak),
      passed: calm.validCount === 1 && calm.peak === 0 },
    { name: "超阈两点之间缺测一次", expected: "2 段，1 点缺测",
      actual: gap.events.length + " 段，" + gap.missingCount + " 点缺测",
      passed: gap.events.length === 2 && gap.events.every(event => event.count === 1) && gap.missingCount === 1 },
    { name: "恰等阈值 · 1 m/s 差，层差 50 m", expected: "0.02000 s⁻¹，1 点命中",
      actual: show(limit.peak) + "，" + limit.hitCount + " 点命中",
      passed: limit.peak === 0.020 && limit.hitCount === 1 },
  ];
}

// Include copyable JavaScript in exported apps without depending on a bundler or network imports.
export function engineSource() {
  return [numeric, windValue, directionValue, observation, timestamp, timeOfDay, sampleInterval, measure, compileFormula, analyze, verifyPhysics]
    .map(fn => fn.toString()).join("\n\n");
}
