---
name: ai-app-generator
description: 将自然语言气象业务需求转化为完整可运行的多组件应用配置与代码。需要在前端把用户输入拆解为12步生成流水线并挂载真实雷达数据时使用。
origin: 新增参赛Skill
---

# ai-app-generator 技能规范

## 一、适用场景

面向低空飞行保障、港口强风防阵风调度、风电场轮毂功率推演和城市大风预警场景，当用户输入自然语言需求并要求一键生成完整应用页面与工作流配置时触发。

## 二、输入信息

用户自然语言指令 `prompt`（字符串）、目标数据源标识（如 `2026-09-02`）、可用组件注册表 `.harness/components/registry.json`（16项）及真实雷达列名（`127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）。

## 三、执行步骤

1. 解析自然语言中的场景关键词与高度范围；2. 检索 16 个标准化组件并校验输入输出契约；3. 生成 DAG 节点连接拓扑并执行 Kahn 无环检查；4. 绑定实测列名并生成 Vue 3 Options API 组件源码；5. 执行静态规范检查与沙箱挂载预览。

## 四、输出内容

12 步流水线状态数组、匹配的组件 ID 列表、Kahn 拓扑排序后的工作流 JSON DSL、符合 `.harness/frontend/rules/vue-options-api.mdc` 的 Vue 3 页面代码。

## 五、验证要求

检查生成代码是否包含 `export default` 且不含 `<script setup>`；检查工作流节点全部存在于 16 组件白名单内；检查绑定字段仅引用真实列且对 `999` 缺测值做了跳过处理。

## 六、应用示例

输入需求：「生成低空 127m~600m 风速与垂直风监测应用」。技能自动绑定 DBS 实测列 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 及 PPI 列 `SpectralWidth`，输出 `['dbs-csv-reader', 'radar-data-qc', 'barb-thi-chart', 'vertical-wind-thi', 'weather-risk-index']` 5 节点 DAG 与 Vue 3 Options API 代码。
