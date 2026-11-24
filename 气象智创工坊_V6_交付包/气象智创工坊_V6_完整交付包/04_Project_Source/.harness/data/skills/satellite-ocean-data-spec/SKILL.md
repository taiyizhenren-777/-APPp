---
name: satellite-ocean-data-spec
description: 规范气象卫星云顶亮温、开源再分析边界层与海洋浮标数据的时间对齐及诚实来源标注。需要接入多源气象海洋数据或区分实测数据与合成示意数据时使用。
origin: 新增参赛Skill
---

# satellite-ocean-data-spec 技能规范

## 一、适用场景

响应赛题二加分项 3（结合气象卫星数据和开源数据开发），在将激光雷达数据与卫星 TBB、ERA5 边界层高度、海浪浮标有效波高协同展示时使用。

## 二、输入信息

主办方激光雷达实测序列（含 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）及 `02_Synthetic_Datasets/` 下的多源数据文件。

## 三、执行步骤

1. 以激光雷达 10 分钟时间步长（144 帧）为基准对齐时间轴；2. 核查外部数据集来源属性：凡属合成示意文件，强制写入 `DatasetSource = SYNTHETIC-DEMO` 与 `License = N/A - synthetic demo`；3. 对由实测风场时间相位推演的展示量（如 TBB、波高、云量）强制附加“推演/非实测”标签；4. 对无实测列的要素（如能见度）严格显示“无实测（不推算）”。

## 四、输出内容

带显式真实性元数据标签（`isSynthetic: true/false`）的多源时空对齐序列与空间分布叠加矩阵。

## 五、验证要求

检查全部 6 个合成 CSV 是否包含 `SYNTHETIC-DEMO` 与 `N/A - synthetic demo`；检查界面能见度锚点绝不编造数值且显示“无实测（不推算）”。

## 六、应用示例

在星-地-海联合视图中，底层读取实测列 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 与 `SpectralWidth`，叠加层读取合成示意 CSV 并显式标注 `SYNTHETIC-DEMO（合成示意，非实测）`。
