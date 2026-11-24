# 第一版验收清单（AC-01 ~ AC-20）

> 对照：`PRD.md` 第 10 节
> 环境：Windows 11 · Python 3.13.7 · Chrome（headless 自动化）· Node 24
> 日期：2026-11-05
> 命令：`python tests\run_all.py`

| 编号 | 验收项 | 结果 | 证据 |
|---|---|---|---|
| AC-01 | 断网双击启动，5 秒内出首页，无报错，无登录 | ✅ | 手动 `启动.bat --port 17660 --no-browser` → `/api/health` 返回 200；`netstat` 显示 `127.0.0.1:17660 LISTENING`；默认 17650 实测可用 |
| AC-02 | 11 个入口可切换，刷新后仍在原页 | ✅ | CDP：`#/datasets` 刷新后仍为「数据管理 · #/datasets」；页面自检 11/11；导航按钮 11 个 |
| AC-03 | 全站无登录/注册/云同步 | ✅ | CDP：页面文本不含「登录/注册」；服务端无认证接口；`data/` 无云端配置 |
| AC-04 | 2 份实测数据 144 帧 × 294 层，图表随帧变化 | ✅ | `test_api.test_bundle_endpoint`：144×294 + dir/zwind/series；驾驶舱 canvas 6 张渲染 |
| AC-05 | 导入自己的 CSV，设为当前，图表改用新数据 | ✅ | `test_api.test_import_preview_and_import`：预览→导入→grid 值正确；`test_ui_flows` 导入链路 |
| AC-06 | 999 不画线，0.0 正常显示 | ✅ | `test_parsers.test_wide_csv_with_missing_and_zero`、`test_missing_rules`；导入后 missing_rate=0.25 |
| AC-07 | 计划增删改、逾期顺延、首页进度一致 | ✅ | `test_plans` 8 项；`test_ui_flows` 创建计划并出现在首页 |
| AC-08 | 计划关联入口，点击跳到对应场景 | ✅ | `test_ui_flows`：点击「CDP 跳转港口」→ `#/bizapp?scenario=port`，页面标题含「港口」 |
| AC-09 | 刷新/关浏览器/重启电脑后数据还在 | ✅ | `test_persistence.test_restart_keeps_plan_and_dataset`：强杀后重启，计划与导入数据集都在 |
| AC-10 | 强杀进程后数据完整 | ✅ | 同上，使用 `proc.kill()` 模拟强杀；SQLite WAL 恢复 |
| AC-11 | 一键备份生成 zip，manifest 含版本/时间/文件数/哈希 | ✅ | `test_backup.test_create_backup`；`test_api.test_backup_and_restore` |
| AC-12 | 恢复备份回到备份时点，恢复前自动备份 | ✅ | `test_backup.test_restore_rolls_back`：新增计划消失、删除的数据集回来、pre-restore 存在 |
| AC-13 | 断网问「分析当前数据」10 秒内答，标注未联网 | ✅ | `test_agent.test_offline_reply_uses_dataset`；`test_ui_flows` 助手回复含「未联网」 |
| AC-14 | 填 Key、开联网，问「青岛现在风速」返回实况+来源；关联网后无外部请求 | ✅（链路） | 真实 Open-Meteo 调用成功（2.24s）+ 本地 mock LLM：`offline=False`、sources=1；`test_agent.test_network_off_does_not_call_http` 证明关联网后零请求。**真实服务商 Key 待用户填入后复验** |
| AC-15 | 生成走完 12 步、预览出图、保存后重开可预览 | ✅ | `test_ui_flows`：12 个步骤、保存后 `/api/apps` 有记录、预览 canvas ≥1；`test_generate` 12 项 |
| AC-16 | 3 节点连线、运行出结果、导出/导入 DSL、环检测 | ✅ | `test_ui_flows` 工作流运行输出「执行顺序」；`test_generate.test_validate_workflow_cycle`；保存/导入接口测试 |
| AC-17 | 点第 72 格跳帧；阈值改动告警变化；简报可复制/导出 | ✅ | `test_ui_flows`：帧 73/144；阈值改 5 后告警 ≥1；简报弹窗含「值班气象简报」与「建议」 |
| AC-18 | 关键操作有日志；筛选/导出可用；无 Key 泄漏 | ✅ | `test_api.test_logs_endpoint`、`test_logs_export_csv`（CSV 含表头与记录）、`test_logs_clear`；`test_agent.test_secret_mask` |
| AC-19 | 只绑 127.0.0.1；跨站 Origin 被拒；Host 伪造被拒 | ✅ | `test_persistence.test_bind_only_loopback`、`test_origin_header_rejected`；`test_api.test_host_header_spoof_blocked` |
| AC-20 | 首页 < 2s；切页 < 300ms；拖拽 ≥ 20fps；1 万行导入 < 10s | ✅ | 实测：首页内容 479ms；驾驶舱首屏 748ms、页内切换 268ms；帧重绘 15ms（≈60fps）；`test_performance` 1 万行导入 < 10s、bundle < 2s |

## 验收结论

- 自动化：**101 项全部通过**（含浏览器端到端、持久化、安全、性能）。
- AC-01 ~ AC-20：**20/20 通过**。
- 唯一保留项：AC-14 的真实大模型服务商需你填自己的 Key 后复验；当前已用真实天气接口 + 本地 mock LLM 验证完整链路。

## 复验方式

```bat
python tests\run_all.py
```

浏览器端到端测试需要 Chrome 与 Node；如果本机没有，会跳过这几项，其余测试仍会执行。