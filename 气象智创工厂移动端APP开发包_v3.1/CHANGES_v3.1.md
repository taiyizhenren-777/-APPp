# v3.1：干净机器可运行修复

## 你遇到问题的原因

干净机器上启动时报：

```
ModuleNotFoundError: No module named 'pypdf'
```

原因不是 Python 被删，而是：

1. `app/api.py` 启动时 `import pdfdoc`
2. `app/pdfdoc.py` 顶层 `from pypdf import PdfReader`
3. 干净机器只有 Python 标准库，没有 pip 包
4. 服务在启动阶段就崩了，所以页面根本打不开

同类风险还有 `pywebpush`、`py_vapid`、`cryptography`、`boto3`。

## v3.1 改了什么

### 1. 可选依赖全部改成“用时才导入”

- PDF：`pdfdoc.py` 在解析时才导入 `pypdf`
- Web Push：`push.py` 在生成密钥/发送时才导入 `py_vapid`、`cryptography`、`pywebpush`
- 对象存储：`storage.py` 原本就是用时导入 `boto3`
- 没有安装依赖时，返回可读错误，不会让整个服务启动失败

### 2. `启动.bat` 首次运行自动检查依赖

启动顺序：

```
找到 Python
→ tools/ensure_deps.py 检查 pypdf / pywebpush / py-vapid / cryptography / boto3
→ 缺了就 pip install
→ 安装失败也继续启动核心功能
→ 启动 server.py
```

首次启动可能需要 30–90 秒安装；之后直接启动。

如果机器完全离线，安装会失败，但首页、驾驶舱、数据管理、AI 助手、搜索等核心功能仍可启动；PDF / Web Push / S3 会提示“缺少依赖”。

### 3. 新增 `安装依赖.bat`

不想通过启动脚本自动装，可先双击：

```
安装依赖.bat
```

### 4. 顺手修了 PDF 上传大小限制

`/api/docs/extract` 加入上传白名单，PDF 可以真正用到 20MB，不再被 2MB 普通请求限制挡住。

### 5. 版本号

- API：`3.1.0`
- 页面右下角：`v3.1.0`
- Service Worker 缓存：`weather-studio-v3.1.0`

## 验证

```bat
cd taiyitaibaigongcl_v3.1
启动.bat
```

或手动：

```bat
python app\server.py
```

干净环境核心验证（不加载任何 pip 包）：

```bat
python -S app\server.py --no-browser --port 17732
```

结果：

```
HTTP 200
{"version": "3.1.0", "db": {"ok": true}}
```

自动化测试：

```
Ran 153 tests
OK (skipped=2)
```

跳过的是 PostgreSQL 相关测试（当前没启动 PostgreSQL）。

## 依赖说明

| 功能 | 依赖 | 没有依赖时 |
|---|---|---|
| 核心页面 / 数据 / 驾驶舱 / AI / 搜索 | 无第三方 | 正常 |
| PDF 解析 | pypdf | 提示运行安装依赖 |
| Web Push | pywebpush / py-vapid / cryptography | 提示运行安装依赖 |
| S3/COS 对象存储 | boto3 | 本地存储仍可用 |
| PostgreSQL | psycopg | SQLite 仍可用 |

## 回滚

- v3.0 原目录和 zip 保留
- v3.1 与 v3.0 数据结构兼容
- 出问题可整体退回 v3.0