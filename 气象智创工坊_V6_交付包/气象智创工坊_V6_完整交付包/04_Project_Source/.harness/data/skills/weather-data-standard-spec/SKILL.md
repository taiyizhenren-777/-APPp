---
name: weather-data-standard-spec
description: 定义激光雷达观测数据的字段命名、单位口径、缺测编码与真实零值保护标准。需要核查数据说明书与接口契约差异或统一前后端数据口径时使用。
origin: 新增参赛Skill
---

# weather-data-standard-spec 技能规范

## 一、适用场景

在跨组件、跨前后端传输雷达测量数组或撰写数据审计报告时，统一物理量单位、缺测值定义和获取率换算规则时使用。

## 二、输入信息

原始 CSV 表头定义、《激光雷达CSV文件格式说明README.md》与 `.harness/backend/references/series-api-contract.md`。

## 三、执行步骤

1. 统一缺测值标准：仅 `999`、`<= -999`、`NaN`、空串判为缺测；真实 `0.0` 严格作为有效观测保留；2. 明确 `DataObtainRate` 口径：原始列为 `0~1` 小数，展示与高度获取率接口统一转换为 `[0, 100]%`；3. 明确单位差异披露：`SpectralWidth` 在 README 为 `m/s`、在契约为 `MHz`，`MeanSNR(dB)` 原始值达 `4034~26549`，未获公式前保留原值并双口径标注；4. 明确空间边界：测量文件无经纬度，严禁虚构地理坐标。

## 四、输出内容

标准化字段字典、单位双口径映射表与数据质量审计断言规则。

## 五、验证要求

核查 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth` 五类字段在前端展示与后端接口中的单位及缺测处理 100% 一致。

## 六、应用示例

审计 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 与 `SpectralWidth` 时，按本规范保留 `2026-09-01` 中的 `26,807` 个真实 `0.0` 格，并将 `MeanSNR(dB)` 高值显式标注“原始列值，未做 dB 换算”。
