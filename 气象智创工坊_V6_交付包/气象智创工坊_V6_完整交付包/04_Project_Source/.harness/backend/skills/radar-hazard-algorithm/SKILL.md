---
name: radar-hazard-algorithm
description: 基于激光雷达多高度层实测风廓线计算垂直风切变率、湍流强度、阵风因子与低空适航风险指数。需要量化评估低空飞行、港口作业或风电切出风险时使用。
origin: 新增参赛Skill
---

# radar-hazard-algorithm 技能规范

## 一、适用场景

在低空飞行走廊适飞研判、港口集装箱岸桥防阵风停机告警、风电场 135m 轮毂切出保护等场景下，需根据相邻高度层风速差和脉动标准差计算物理危险指标时使用。

## 二、输入信息

清洗后的高度数组 `heightArr`（127m~4292m）及对应实测列 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`。

## 三、执行步骤

1. 遍历相邻高度层计算垂直风切变率 $S = |\Delta V| / \Delta z$（任一侧为 `999` 则结果置 `999`）；2. 读取 `Max WindSpeed` 与平均风速计算阵风系数及湍流强度 $TI = \sigma / V$；3. 将水平风速、风切变率、垂直气流 `ZWind` 与获取率输入纯函数 `judgeWindow(sample)`；4. 输出 0~100 综合风险分与 `GO / CAUTION / NOGO` 三态判定及触发规则明细。

## 四、输出内容

风切变矩阵 `windShear`（单位 `1/s`）、湍流强度序列、综合风险评分 `riskScore`（0~100）、适飞等级 `grade` 及超阈值告警列表。

## 五、验证要求

验证当相邻层存在 `999` 缺测时切变率不发生伪极值；验证相同输入下 `judgeWindow(sample)` 恒返回相同等级与相同规则顺序。

## 六、应用示例

当某高度层实测 `127m WindSpeed` 达 `12.5 m/s`、`Max WindSpeed` 达 `16.2 m/s`、垂直气流 `ZWind` 为 `-0.71 m/s`、且结合 `MeanSNR(dB)` 与 `SpectralWidth` 质控有效时，纯函数判定输出 `NOGO（禁飞）` 并列出超阈值规则依据。
