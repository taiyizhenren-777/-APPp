# 开源合规授权清单 (SBOM) 与知识产权边界声明

1. **主办方实测数据**：`avewind/` (2 个 DBS CSV) 与 `PPIwind/` (156 个 PPI CSV) 由青岛镭测创芯科技有限公司提供，仅在赛事范围内使用。
2. **合成示意数据 (`02_Synthetic_Datasets/`)**：6 个 CSV 均系本团队编写的合成示意数据（`DatasetSource = SYNTHETIC-DEMO`, `License = N/A - synthetic demo`），不涉及任何外部受限数据侵权。
3. **运行时依赖**：后端微服务 `radar_server.py` 仅使用 Python 标准库（PSF-2.0 License）；前端单文件应用零外部 CDN 依赖。
