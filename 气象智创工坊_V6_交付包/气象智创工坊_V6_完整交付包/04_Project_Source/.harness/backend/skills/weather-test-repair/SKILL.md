---
name: weather-test-repair
description: 执行自动化断言测试并对检出的代码或数据契约违规项进行自愈修复与复验。需要运行应用内实时断言、离线全量复算脚本或自动修复违规代码时使用。
origin: 新增参赛Skill
---

# weather-test-repair 技能规范

## 一、适用场景

在 AI 生成流水线第 9~10 步（AutoTest & SelfRepair）或工程交付门禁验收阶段，执行内存断言与原始 CSV 逐格复算并修复异常时使用。

## 二、输入信息

待测应用 DOM / 内存对象 `REAL_DATA`、离线测试脚本 `run_all_tests.py` 及静态检查报错日志。

## 三、执行步骤

1. 运行应用内全部实时内存断言函数 `window.TESTS`（校验数据维度、缺测守卫、组件闭包、Kahn 排序、业务 APP 九项交付物）；2. 若检出 `<script setup>`、中文注释或未过滤 `999` 等错误，自动重写为合规的 Options API 与缺测过滤代码；3. 重新执行静态检查与断言测试直至 100% 通过；4. 导出含实际测量值 `actual` 与耗时 `elapsedMs` 的 JSON 验证报告。

## 四、输出内容

修复后的合规源码、实时断言通过率报告及离线 `26/26`（带 `--data-dir` 为 `27/27`）复算终端输出。

## 五、验证要求

断言应用内全部测试项与离线 `run_all_tests.py` 退出码均为 `0`，无任何硬编码静态 `PASSED`。

## 六、应用示例

针对引用 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 的生成代码，自动修复缺测漏检并复验通过全部应用内断言与 762,048 格原始 CSV 逐格复算。
