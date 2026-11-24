---
name: weather-api-contract-dev
description: 按官方 series-api-contract.md 实现或校验 /radar/series 六个标准 GET 端点。需要开发后端雷达数据服务、统一响应信封或处理 X-Lang 本地化时使用。
origin: 新增参赛Skill
---

# weather-api-contract-dev 技能规范

## 一、适用场景

在 Python 或其他技术栈中实现 `.harness/backend/references/series-api-contract.md` 规定的 6 个标准雷达序列接口，确保前端图表组件零适配直接取数时使用。

## 二、输入信息

HTTP GET 请求路径（`/radar/series/dbs/*` 或 `/radar/series/ppi/scan`）、查询参数 `file` 与 `product`、请求头 `X-Lang`（`Cn` 或其他）。

## 三、执行步骤

1. 使用 `safe_join` 校验 `file` 参数防止目录穿越（越界或缺失返回 HTTP 200 + `code: 400` + `data: null`）；2. 动态解析 CSV 表头提取 `heightArr` 并转换时间格式为 `YYYY-MM-DD HH:mm:ss`；3. 按契约组装 `times`、`heightArr`、`values`、`dirs`、`angles`、`pitch`、`unit`；4. 读取 `X-Lang` 头设置中英文 `msg` 并封装为 `{code, msg, data}`。

## 四、输出内容

严格符合官方契约字段名与缺测值（`999`）约定的 JSON 响应报文。

## 五、验证要求

使用 `curl` 实测全部 6 个 GET 端点返回 HTTP 200、`code === 200`，且缺失 `file` 或传入 `../` 时返回 HTTP 200、`code === 400`、`data === null`。

## 六、应用示例

请求 `GET /radar/series/dbs/wind-profile?file=avewind/...csv`（头 `X-Lang: Cn`），服务提取 `127m WindSpeed`、`Max WindSpeed`、`ZWind`、`MeanSNR(dB)`，校验 PPI `SpectralWidth`，返回 `{code: 200, msg: '操作成功', data: {times, heightArr, values, dirs, unit: 'm/s'}}`。
