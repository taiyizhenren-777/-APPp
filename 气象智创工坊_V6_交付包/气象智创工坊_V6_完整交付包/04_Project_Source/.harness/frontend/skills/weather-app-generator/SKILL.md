---
name: weather-app-generator
description: 根据场景模板与组件契约组装气象监测应用界面与交互逻辑。需要生成符合 Vue 3 选项式 API 规范的业务监测页面时使用。
origin: 新增参赛Skill
---

# weather-app-generator 技能规范

## 一、适用场景

在确定应用场景与所需组件列表后，生成包含时间轴回放、高度层切换、KPI 卡片、告警列表与多图表联动的完整前端业务页面时使用。

## 二、输入信息

场景标识（`lowalt / port / windpower / public`）、组件列表及数据源字段映射（`127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`、`SpectralWidth`）。

## 三、执行步骤

1. 按照 `.harness/frontend/rules/vue-options-api.mdc` 构建 `export default { data(), computed: {}, methods: {} }` 骨架；2. 通过 `@/utils/request` 请求 `/radar/series/*` 接口获取绘图数组；3. 将返回数组绑定至风羽图、垂直风时高图、PPI 扫描图与温湿双轴图；4. 添加缺测值 `999` 渲染跳过守卫与英文 ASCII 注释。

## 四、输出内容

可直接挂载运行的 Vue 3 选项式单文件组件（`.vue`）或离线 Canvas 2D 交互视图。

## 五、验证要求

检查生成的 `.vue` 文件不含 `<script setup>`、不含非 ASCII 源码注释、且所有图表在遇到 `999` 时正确断线跳过。

## 六、应用示例

生成低空保障页面时，脚本在 `methods.loadAllSeries()` 中请求风廓线与垂直风接口，绑定 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)` 与 PPI `SpectralWidth`，驱动 6 幅图表同步回放。
