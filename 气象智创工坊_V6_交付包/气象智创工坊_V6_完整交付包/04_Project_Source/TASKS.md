# TASKS.md — 气象智创工坊 V6 终验与合规举证完成记录

- [x] 阶段一：完整并入官方 `.harness` 原件（455 个官方文件 / 63 个官方 `SKILL.md` / 14 个 `.mdc` 规则 / 322 个 `frontend/widgets` 文件，`leice-radar-series` SHA256 复制前后一致），自建 `.harness/components/registry.json`（16 条 / 15 字段 / 0 悬挂）并与 `03` 镜像哈希一致。
- [x] 阶段二 & 三：新增 12 个五要素参赛 Skill（均标 `origin: 新增参赛Skill`，附真实雷达列应用示例），达成 **75 个 `SKILL.md` / 71 个唯一目录名**，实体仅存于 `.harness` 下。
- [x] 阶段四：在 `radar_server.py` 实现官方 `/radar/series` **6 个 GET 契约端点**（支持 `X-Lang: Cn/En`、缺测 `999`、失败保持 HTTP 200 且 `data: null`），与 `/api/v1/*` 双层同源。
- [x] 阶段五：新增第 11 页 `pageBizApp`（低空飞行保障与港口作业气象平台），完整实现 **F1–F9 九项硬性交付物** 与纯函数 `judgeWindow(sample)`，显著标注 Canvas 2D 分层伪三维降级声明与能见度“无实测（不推算）”。
- [x] 阶段六：完成《题目二说明书》R1–R16 逐条举证与 C1–C12 全部合规报告，更新统计表 `.docx` 参赛方向栏并保留 7 处 `【请填写...】` 占位符（0 虚构人名）。
- [x] 阶段七 & 八：完成应用内 **44 项实时内存断言（44/44 PASSED）** 与离线 **26/27 项自检脚本（26/26 & 27/27 PASSED）**，全部 G1–G19 门禁实测通过。
