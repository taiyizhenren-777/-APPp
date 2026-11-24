---
name: weather-component-selector
description: 从 16 个标准化气象组件注册表中检索匹配业务需求的最小完备组件子集。需要根据物理量列名或图表类型自动选型并验证依赖闭包时使用。
origin: 新增参赛Skill
---

# weather-component-selector 技能规范

## 一、适用场景

当用户提出特定行业气象需求或选定选题向导方向时，从 `.harness/components/registry.json` 中检索组件并验证输入输出端口类型匹配时使用。

## 二、输入信息

业务需求关键词、目标观测要素（如 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）及 16 组件注册表。

## 三、执行步骤

1. 解析需求涉及的数据源类型（DBS / PPI / 卫星海洋融合）；2. 匹配数据读取解析层（3个）、质量控制层（2个）、数值计算与风险层（5个）、图表可视化层（6个）组件；3. 递归补齐每个组件的 `dependencies` 依赖项；4. 验证全部选中组件的 `inputs` 与 `outputs` 契约字段完整闭合。

## 四、输出内容

无悬空依赖的组件 ID 有序列表及端口映射关系表。

## 五、验证要求

断言返回的组件 ID 100% 存在于 `registry.json` 中，且任意组件的 `dependencies` 均在选中集合或注册表内（0 悬挂）。

## 六、应用示例

针对「多仰角 PPI 扫描与信噪比质控」需求，根据 `MeanSNR(dB)`、`SpectralWidth`、`127m WindSpeed`、`Max WindSpeed`、`ZWind` 字段特征，自动选出 `['ppi-csv-reader', 'radar-data-qc', 'radar-signal-quality', 'ppi-scan-chart']`。
