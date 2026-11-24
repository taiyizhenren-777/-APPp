---
name: weather-workflow-builder
description: 构建低代码可视化有向无环图(DAG)工作流并执行 Kahn 拓扑排序与 6 项运行前契约预检。需要编排多组件数据流或拦截循环依赖时使用。
origin: 新增参赛Skill
---

# weather-workflow-builder 技能规范

## 一、适用场景

在可视化工作流画布中新增、删除、连接气象组件节点，并在运行前验证端口契约与无环拓扑顺序时使用。

## 二、输入信息

工作流节点数组 `workflowNodes`（含 `nodeId`、`compId`、`params`、`inputFrom`、`outputType`）及 16 组件注册表。

## 三、执行步骤

1. 执行节点存在性检查（全部 `compId` 在注册表中）；2. 执行参数 Schema 与必填项完整性检查；3. 执行上下游端口连接与组件 `dependencies` 闭合检查；4. 运行 `runKahnTopologicalSort(nodes)` 计算入度表与队列，若访问节点数小于总节点数则判定存在环路（`hasCycle: true`）并阻断执行；5. 输出结构化工作流 JSON DSL。

## 四、输出内容

6 项契约预检状态列表、Kahn 拓扑排序执行序列 `topologicalExecutionOrder` 及可导出的工作流 JSON DSL。

## 五、验证要求

在正常 6 节点 DAG 上验证 `hasCycle === false` 且输出完整拓扑序列；在注入环路（如 `node_1` 依赖 `node_6`）时验证 `hasCycle === true` 并 100% 拦截报错。

## 六、应用示例

将读取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 的 `dbs-csv-reader` 与读取 `SpectralWidth` 的 `ppi-csv-reader` 接入 `radar-data-qc` -> `wind-shear-analyzer` -> `weather-risk-index`，Kahn 拓扑排序输出 `node_1 -> node_2 -> node_3 -> node_4 -> node_5 -> node_6`。
