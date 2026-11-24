---
name: weather-data-parser
description: 全量解析脉冲相干测风激光雷达 DBS5 风廓线与 PPI 径向扫描 CSV 文件。需要动态提取 294 个高度层、229 个距离门或归一化时间戳时使用。
origin: 新增参赛Skill
---

# weather-data-parser 技能规范

## 一、适用场景

在构建离线数据包或后端微服务按需读取主办方 158 个原始雷达 CSV 文件（2 个 DBS + 156 个 PPI）时使用。

## 二、输入信息

原始雷达 CSV 文件路径（`avewind/*.csv` 或 `PPIwind/*.csv`）。

## 三、执行步骤

1. 读取表头行，用正则 `^(\d+)m\s+(.+)$` 动态提取全部高度层（127m~4292m 共 294 层）或距离门（300m~34500m 共 229 库），绝不硬编码分辨率；2. 用正则 `^(\d{4})-?(\d{2})-?(\d{2})\s+(\d{1,2}):(\d{1,2}):(\d{1,2})` 修复带尾随点号的时间戳为 `YYYY-MM-DD HH:mm:ss`；3. 按时间或方位角升序去重排列；4. 全量提取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 等列。

## 四、输出内容

零降采样、零插值的全分辨率结构化 JSON 对象（DBS 144×294，PPI 84×229）及落盘审计摘要 `data_audit_summary.json`。

## 五、验证要求

断言 DBS 输出 `144` 帧 × `294` 层（末帧 `23:50:00`，顶层 `4292m`），PPI 输出 `84` 射线 × `229` 距离门（`300m~34500m`）。

## 六、应用示例

解析 `CDL_3D10K_..._20260902 000002.csv` 与 `PitchAngle2.81` PPI CSV，动态提取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 及 `SpectralWidth`，并将损坏时间 `20260831 08:02:9.` 修复为 `2026-08-31 08:02:09`。
