// Component specifications describe the full registry. State what this installation
// actually computes when running one node against an already imported dataset.
const TRIAL = {
  "dbs-csv-reader": ["垂直廓线", "读取已导入的 DBS 数据，核对时次与高度层数。"],
  "ppi-csv-reader": ["平面扫描", "读取已导入的 PPI 数据，核对方位与距离门数。"],
  "satellite-open-fusion-engine": ["合成数据", "识别合成多源示例，报告已载入数据的维度。"],
  "radar-data-qc": ["高度筛选", "筛选实际高度层，统计水平风速缺测比例。"],
  "radar-signal-quality": ["获取率诊断", "计算各层的平均获取率。"],
  "wind-profile-chart": ["风速廓线", "统计廓线中可供绘图的有效风速点数。"],
  "barb-thi-chart": ["风羽剖面", "检查时间与高度矩阵中的有效风速点数。"],
  "ppi-scan-chart": ["极坐标扫描", "检查扫描数据中可绘制的采样点数。"],
  "temp-humidity-dual-line": ["温湿度时序", "统计温度与湿度同时有效的采样点数。"],
  "vertical-wind-thi": ["垂直风剖面", "检查垂直风速矩阵中可供绘图的有效点数。"],
  "spatial-fusion-gis-chart": ["空间分布", "需要地理网格，本版工作流会标记为跳过。"],
  "wind-shear-analyzer": ["相邻风速梯度", "逐时次计算最大相邻标量风速梯度，按阈值计数。"],
  "turbulence-gust-analyzer": ["风速离散度", "计算最低保留层风速的均值、总体标准差与变异系数。"],
  "wind-field-3d-inversion": ["三分量风", "分解最低保留层末次有效风矢量，附观测垂直风速。"],
  "wind-power-port-dispatch": ["风功率密度", "估算最低保留层有效时次的平均风功率密度。"],
  "weather-risk-index": ["最大风速", "逐时次计算保留层的最大风速，按阈值计数。"],
};

export const trialName = id => TRIAL[id]?.[0] || id;
export const trialScope = id => TRIAL[id]?.[1] || "查看当前数据的节点输出。";
