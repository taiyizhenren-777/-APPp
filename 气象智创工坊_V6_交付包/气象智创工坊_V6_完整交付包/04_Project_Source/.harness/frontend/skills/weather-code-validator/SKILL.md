---
name: weather-code-validator
description: 对生成的气象前后端源码执行 Harness 规则静态检查与数据契约核验。需要在代码生成后验证是否违反 Options API、UTF-8 ASCII 注释或安全规则时使用。
origin: 新增参赛Skill
---

# weather-code-validator 技能规范

## 一、适用场景

在 AI 代码生成流水线的第 8 步（CodeCheck），对生成的 Vue 组件、JS 脚本和后端代码进行自动化合规审查时触发。

## 二、输入信息

待检查的源码字符串、工作流 JSON DSL 以及 `.harness/frontend/rules/*.mdc` 与 `.harness/backend/rules/*.mdc` 共 14 个规则文件。

## 三、执行步骤

1. 检查 Vue 组件是否误用 `<script setup>` 或组合式 API；2. 扫描源码注释是否包含非 ASCII 字符（遵循 `utf8-generation.mdc`）；3. 检查是否包含真实 IP/密钥（遵循 `no-real-environment-data.mdc`）或危险函数 `eval()`；4. 检查计算逻辑是否在引用 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 前过滤了 `999` 缺测值。

## 四、输出内容

逐条静态检查结果报告（`PASSED / FAILED`）、违规行号定界及修复建议指令。

## 五、验证要求

注入 `<script setup>`、中文注释与未过滤 `999` 的缺陷样本时，验证器必须 100% 检出并报错阻断。

## 六、应用示例

当检测到代码对含 `999` 的 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 或 `SpectralWidth` 数组直接求均值且使用了 `<script setup>` 时，立即输出 3 条违规项并移交自愈模块修复。
