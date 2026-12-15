// Component specifications describe the full registry. State what this installation
// actually computes when running one node against an already imported dataset.
const TRIAL = {
  "dbs-csv-reader": ["垂直廓线", "读取已导入的 DBS 数据，核对时次与高度层数。"],
  "ppi-csv-reader": ["平面扫描", "读取已导入的 PPI 数据，核对方位与距离门数。"],
  "satellite-open-fusion-engine": ["合成数据", "按合成示例自身的时间轴，统计各地面要素的有效记录数。"],
  "radar-data-qc": ["高度筛选", "筛选实际高度层，统计水平风速缺测比例。"],
  "radar-signal-quality": ["获取率诊断", "计算各层的平均获取率。"],
  "wind-profile-chart": ["风速廓线", "逐帧查看风速和风向，聚焦有读数的高度，遇到缺测层断线。"],
  "barb-thi-chart": ["风羽剖面", "将水平风速映射为时高图，方向有效时叠加风羽。"],
  "ppi-scan-chart": ["极坐标扫描", "按方位、距离门绘制 PPI 径向风。"],
  "temp-humidity-dual-line": ["温湿度时序", "对照气温与相对湿度的逐时变化。"],
  "vertical-wind-thi": ["垂直风剖面", "对照垂直风速的正负与时高分布。"],
  "spatial-fusion-gis-chart": ["空间分布与切变", "廓线绘制相邻层矢量风切变，PPI 绘制方位与距离上的径向风。"],
  "wind-shear-analyzer": ["相邻风速梯度", "逐时次计算最大相邻标量风速梯度，按阈值计数。"],
  "turbulence-gust-analyzer": ["风速离散度", "计算最低保留层风速的均值、总体标准差与变异系数。"],
  "wind-field-3d-inversion": ["三分量风", "分解最低保留层末次有效风矢量，附观测垂直风速。"],
  "wind-power-port-dispatch": ["风功率密度", "估算最低保留层有效时次的平均风功率密度。"],
  "weather-risk-index": ["最大风速", "逐时次计算保留层的最大风速，按阈值计数。"],
};

export const METRIC = "studio-metric";
export const trialName = (id, params) => id === METRIC ? metricName(params?.spec) : TRIAL[id]?.[0] || id;
export const trialScope = id => TRIAL[id]?.[1] || "查看当前数据的节点输出。";

export function metricName(spec) {
  return spec?.formula_label || ({ vector_shear: "矢量风切变", wind_speed: "水平风速" })[spec?.metric] || "工坊指标";
}

export function metricUnit(spec) {
  return spec.formula_unit || (spec.metric === "vector_shear" ? "s⁻¹" : "m/s");
}

export function metricScope(spec) {
  const layers = spec.upper_m == null ? spec.lower_m : `${spec.lower_m}–${spec.upper_m}`;
  const time = `${spec.start_time || "00:00"}–${spec.end_time || "23:59"}`;
  return `${layers} m · ${time} · ≥ ${spec.threshold} ${metricUnit(spec)} · 连续 ${spec.min_samples} 点`;
}

export function catalog({ items, saved = [] }) {
  return items.concat(saved.map(item => {
    const { version, spec } = item.params;
    return {
      ...item, category: "我的指标", version: "v" + version,
      name: `${metricName(spec)} · v${version}`,
      description: spec.formula || spec.title,
      schema: spec,
      inputs: [{ name: "bundle", type: "DBS", required: true,
        desc: spec.metric === "vector_shear" ? "水平风速、风向" : "水平风速" }],
      outputs: [{ name: "result", type: "事件统计", unit: metricUnit(spec), desc: "有效时次、达阈时次、峰值与事件边界" }],
    };
  }));
}

// A workflow owns its snapshot. It has no dependency on the original account or application.
export function nodeFor(item) {
  return item.params ? { component: METRIC, params: JSON.parse(JSON.stringify(item.params)) }
    : { component: item.id, params: {} };
}

export function resultText(item) {
  const r = item.result;
  if (r.message) return r.message;
  if (item.component === METRIC) {
    if (!r.valid) return r.eligible ? `有效 0/${r.eligible}，无法判断是否达阈` : "时窗内没有采样";
    return `${r.label} ≥ ${r.threshold} ${r.unit} · 有效 ${r.valid}/${r.eligible} · ${r.hits} 次达阈，${r.events} 段事件`;
  }
  if (r.hits != null) {
    const unit = item.component === "weather-risk-index" ? "m/s" : "s⁻¹";
    return r.valid ? `${r.operator} ${r.threshold} ${unit} · ${r.valid} 个有效时次，${r.hits} 个命中` : "无有效观测";
  }
  if (r.peak?.pair_m) {
    return `有效 ${r.points} 对 · 峰值 ${r.peak.value.toFixed(5)} s⁻¹ · ${r.peak.time}，${r.peak.pair_m.join("–")} m`;
  }
  if (r.points != null) return "可用绘图采样点 " + r.points;
  if (r.mean_obtain_rate != null) return "平均获取率 " + r.mean_obtain_rate + "%";
  if (r.missing_rate != null) return `风速缺测 ${(r.missing_rate * 100).toFixed(1)}%`;
  if (r.synthetic && r.fields) {
    const names = { temperature: "气温", humidity: "湿度", pressure: "气压" };
    const fields = Object.entries(r.fields).map(([key, count]) => `${names[key] || key} ${count}/${r.rows}`);
    return `合成示例 · ${fields.join("，") || "无地面要素"}`;
  }
  if (r.rows != null) return `${r.rows} 行 × ${r.cols} 列`;
  if (r.mean_power_density_w_m2 != null) return `${r.height_m} m · 平均风功率密度 ${r.mean_power_density_w_m2} W/m²`;
  if (r.mean_ms != null) return `${r.height_m} m · 平均风速 ${r.mean_ms} m/s · 标准差 ${r.population_std_ms} m/s`;
  if (r.u_ms != null) return `${r.height_m} m · ${r.time} · (u, v, w) = (${r.u_ms}, ${r.v_ms}, ${r.w_ms ?? "—"}) m/s`;
  return r.note || (r.status === "empty" ? "未找到有效输入" : "详见节点输出");
}
