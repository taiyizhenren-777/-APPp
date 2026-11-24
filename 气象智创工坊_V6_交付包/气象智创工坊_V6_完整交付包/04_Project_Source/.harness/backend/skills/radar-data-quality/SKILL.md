---
name: radar-data-quality
description: 对激光雷达 DBS 与 PPI 测量数据执行缺测值归一化、真实零值保护与信噪比质量控制。需要在解析测量文件或组装绘图数组前清洗异常值时使用。
origin: 新增参赛Skill
---

# radar-data-quality 技能规范

## 一、适用场景

在后端服务或数据管道读取 DBS5 平均风廓线与 PPI 径向扫描 CSV 时，需要对缺测标记、越界值、成对风羽有效性以及信噪比/获取率口径进行标准化质控时使用。

## 二、输入信息

原始 CSV 单元格文本或数值矩阵，包含 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 等列。

## 三、执行步骤

1. 扫描单元格：将空串、`NaN`、`999` 或 `<= -999` 统一编码为缺测值 `999`；2. 保护真实零值：对精确等于 `0` 或 `0.00` 的静风/零垂直速度观测严格保留为 `0.0`（`isMissing(0) === false`）；3. 风羽成对校验：`WindSpeed` 与 `WindDirection` 任一侧为 `999` 时两侧同步置为 `999`；4. 原始量纲保护：`MeanSNR(dB)` 与 `SpectralWidth` 保留原始工程值不做未授权换算。

## 四、输出内容

完成质控清洗的二维数值矩阵 `values[timeIdx][heightIdx]`，以及各指标有效格数 `validCells`、缺测格数 `missingCells`、真实零值格数 `zeroCells` 统计字典。

## 五、验证要求

断言 `isMissing(0) === false` 且 `isMissing(999) === true`；断言 2026-09-01 文件 `validCells(178,911) + missingCells(202,113) === 381,024` 且 `zeroCells === 26,807`。

## 六、应用示例

读取 `2026-09-02` 第 0 帧时，`127m WindSpeed` 为 `9.2 m/s`（有效保留），`4292m` 处 `WindSpeed` 为 `999`（判定缺测），`ZWind` 中出现的 `0.00 m/s` 完整保留为 `0.0`，`MeanSNR(dB)` 与 `SpectralWidth` 原样输出。
