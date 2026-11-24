# 75 个 AI Skill 规范符合性逐行核查表（官方 63 个 + 新增 12 个）

- **核查基准**：《Harness学习指南（精简版）.md》第四节 Skill 五要素（适用场景、输入信息、执行步骤、输出内容、验证要求）及官方 `.harness` 规范。
- **核查总数**：**75 个 `SKILL.md` 文件**（**71 个唯一目录名**），其中：
  - 官方 Widget 级 Skill：**44 个**（`leice-charts` 26 个 + `leice-map-2d` 9 个 + `leice-map-3d` 9 个，原样保留未改）
  - 官方 Page 级 Skill：**6 个**（`frontend/pages/*`，原样保留未改）
  - 官方数据与参考服务级 Skill：**2 个**（`data/skills/leice-radar-series` + `backend/code/leice-radar-series-service`，SHA256 原样保留）
  - 官方与团队同名工程级 Skill：**11 个**（`backend/skills` 2 个 + `frontend/skills` 9 个，内容与官方完全一致）
  - 团队新增参赛 Skill：**12 个**（均含 `origin: 新增参赛Skill`、完整五要素章节及引用真实列 `127m WindSpeed` / `Max WindSpeed` / `ZWind` / `MeanSNR(dB)` / `SpectralWidth` 的应用示例）

| 序号 | Skill 目录名 | 相对路径 (`.harness/...`) | 归属类别 | Frontmatter 核查 | 五要素 / 官方结构核查 | 结论 |
|---|---|---|---|---|---|---|
| 1 | `leice-radar-series-service` | `.harness/backend/code/leice-radar-series-service/SKILL.md` | 官方数据/服务级Skill (2) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 2 | `backend-feature-development` | `.harness/backend/skills/backend-feature-development/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 3 | `backend-project-analysis` | `.harness/backend/skills/backend-project-analysis/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 4 | `radar-data-quality` | `.harness/backend/skills/radar-data-quality/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 5 | `radar-hazard-algorithm` | `.harness/backend/skills/radar-hazard-algorithm/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 6 | `weather-api-contract-dev` | `.harness/backend/skills/weather-api-contract-dev/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 7 | `weather-data-parser` | `.harness/backend/skills/weather-data-parser/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 8 | `weather-test-repair` | `.harness/backend/skills/weather-test-repair/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 9 | `leice-radar-series` | `.harness/data/skills/leice-radar-series/SKILL.md` | 官方数据/服务级Skill (2) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 10 | `satellite-ocean-data-spec` | `.harness/data/skills/satellite-ocean-data-spec/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 11 | `weather-data-standard-spec` | `.harness/data/skills/weather-data-standard-spec/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 12 | `device-model` | `.harness/frontend/pages/device-model/SKILL.md` | 官方Page级Skill (6) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 13 | `device-overview` | `.harness/frontend/pages/device-overview/SKILL.md` | 官方Page级Skill (6) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 14 | `login-cloud` | `.harness/frontend/pages/login-cloud/SKILL.md` | 官方Page级Skill (6) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 15 | `login-network` | `.harness/frontend/pages/login-network/SKILL.md` | 官方Page级Skill (6) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 16 | `other-mode` | `.harness/frontend/pages/other-mode/SKILL.md` | 官方Page级Skill (6) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 17 | `wind-3d` | `.harness/frontend/pages/wind-3d/SKILL.md` | 官方Page级Skill (6) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 18 | `ai-app-generator` | `.harness/frontend/skills/ai-app-generator/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 19 | `frontend-feature-development` | `.harness/frontend/skills/frontend-feature-development/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 20 | `frontend-project-analysis` | `.harness/frontend/skills/frontend-project-analysis/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 21 | `leice-chart-mapping` | `.harness/frontend/skills/leice-chart-mapping/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 22 | `leice-chart-packages` | `.harness/frontend/skills/leice-chart-packages/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 23 | `leice-map-packages` | `.harness/frontend/skills/leice-map-packages/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 24 | `leice-ui-packages` | `.harness/frontend/skills/leice-ui-packages/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 25 | `px2rem` | `.harness/frontend/skills/px2rem/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 26 | `vue3-development` | `.harness/frontend/skills/vue3-development/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 27 | `vue3-platform-style` | `.harness/frontend/skills/vue3-platform-style/SKILL.md` | 官方同名工程级Skill (11) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 28 | `weather-app-generator` | `.harness/frontend/skills/weather-app-generator/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 29 | `weather-code-validator` | `.harness/frontend/skills/weather-code-validator/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 30 | `weather-component-selector` | `.harness/frontend/skills/weather-component-selector/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 31 | `weather-workflow-builder` | `.harness/frontend/skills/weather-workflow-builder/SKILL.md` | 新增参赛Skill (12) | ✅ 含name+description | ✅ 五要素齐全(适用场景/输入/步骤/输出/验证)+真实列示例 | PASS |
| 32 | `leice-charts` | `.harness/frontend/widgets/leice-charts/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 33 | `barb-profile` | `.harness/frontend/widgets/leice-charts/barb-profile/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 34 | `barb-thi` | `.harness/frontend/widgets/leice-charts/barb-thi/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 35 | `dual-axis-line` | `.harness/frontend/widgets/leice-charts/dual-axis-line/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 36 | `farm-status` | `.harness/frontend/widgets/leice-charts/farm-status/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 37 | `flux-calendar-co2` | `.harness/frontend/widgets/leice-charts/flux-calendar-co2/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 38 | `flux-co2` | `.harness/frontend/widgets/leice-charts/flux-co2/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 39 | `forecast-accuracy` | `.harness/frontend/widgets/leice-charts/forecast-accuracy/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 40 | `hodograph` | `.harness/frontend/widgets/leice-charts/hodograph/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 41 | `layer-control` | `.harness/frontend/widgets/leice-charts/layer-control/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 42 | `percent-ring` | `.harness/frontend/widgets/leice-charts/percent-ring/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 43 | `power-forecast` | `.harness/frontend/widgets/leice-charts/power-forecast/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 44 | `profile-compare` | `.harness/frontend/widgets/leice-charts/profile-compare/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 45 | `profile` | `.harness/frontend/widgets/leice-charts/profile/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 46 | `scan` | `.harness/frontend/widgets/leice-charts/scan/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 47 | `skew-t` | `.harness/frontend/widgets/leice-charts/skew-t/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 48 | `sounding-barb` | `.harness/frontend/widgets/leice-charts/sounding-barb/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 49 | `thi-sequence` | `.harness/frontend/widgets/leice-charts/thi-sequence/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 50 | `thi` | `.harness/frontend/widgets/leice-charts/thi/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 51 | `time-player` | `.harness/frontend/widgets/leice-charts/time-player/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 52 | `wind-color-bar` | `.harness/frontend/widgets/leice-charts/wind-color-bar/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 53 | `wind-color-scale-dialog` | `.harness/frontend/widgets/leice-charts/wind-color-scale-dialog/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 54 | `wind-field-layer-panel` | `.harness/frontend/widgets/leice-charts/wind-field-layer-panel/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 55 | `wind-layer` | `.harness/frontend/widgets/leice-charts/wind-layer/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 56 | `wind-map-toolbar` | `.harness/frontend/widgets/leice-charts/wind-map-toolbar/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 57 | `wind-rose-co2` | `.harness/frontend/widgets/leice-charts/wind-rose-co2/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 58 | `leice-map-2d` | `.harness/frontend/widgets/leice-map-2d/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 59 | `alert-markers` | `.harness/frontend/widgets/leice-map-2d/alert-markers/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 60 | `base-map` | `.harness/frontend/widgets/leice-map-2d/base-map/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 61 | `device-markers` | `.harness/frontend/widgets/leice-map-2d/device-markers/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 62 | `north-marker` | `.harness/frontend/widgets/leice-map-2d/north-marker/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 63 | `scalar-image` | `.harness/frontend/widgets/leice-map-2d/scalar-image/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 64 | `wind-arrow` | `.harness/frontend/widgets/leice-map-2d/wind-arrow/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 65 | `wind-barb` | `.harness/frontend/widgets/leice-map-2d/wind-barb/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 66 | `wind-particle` | `.harness/frontend/widgets/leice-map-2d/wind-particle/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 67 | `leice-map-3d` | `.harness/frontend/widgets/leice-map-3d/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 68 | `base-map` | `.harness/frontend/widgets/leice-map-3d/base-map/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 69 | `device-markers` | `.harness/frontend/widgets/leice-map-3d/device-markers/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 70 | `ppi-sector` | `.harness/frontend/widgets/leice-map-3d/ppi-sector/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 71 | `volume-scale` | `.harness/frontend/widgets/leice-map-3d/volume-scale/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 72 | `warn-overlay` | `.harness/frontend/widgets/leice-map-3d/warn-overlay/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 73 | `wind-barb` | `.harness/frontend/widgets/leice-map-3d/wind-barb/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 74 | `wind-field` | `.harness/frontend/widgets/leice-map-3d/wind-field/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
| 75 | `wind-particle` | `.harness/frontend/widgets/leice-map-3d/wind-particle/SKILL.md` | 官方Widget级Skill (44) | ✅ 含name+description | ✅ 官方原件结构合规(原样保留未改写正文) | PASS |
