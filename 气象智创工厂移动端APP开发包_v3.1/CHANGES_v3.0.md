# v3.0：对象存储、多实例与发布准备

在 v2.9 基础上做的架构与发布准备，v2.9 原样保留。

## 1. 对象存储（S3 兼容）

数据集文件不再只能放本机磁盘。支持：

- 本地目录（默认，`STORAGE_BACKEND=local`）
- S3 兼容对象存储（`s3`）
  - 腾讯云 COS
  - MinIO
  - AWS S3

配置：

```
STORAGE_BACKEND=s3
S3_ENDPOINT=https://cos.ap-guangzhou.myqcloud.com
S3_BUCKET=weather-studio-1250000000
S3_ACCESS_KEY=...
S3_SECRET_KEY=...
S3_REGION=ap-guangzhou
```

行为：

- 保存数据集时，本地写完后镜像到 `datasets/<id>/`
- 本机没有 `parsed.json` 时，自动从对象存储拉回
- 删除数据集时，同时删对象存储前缀
- 对象存储失败不会阻断本地保存（会记录失败，但本地仍可用）

## 2. 多实例

已具备：

- 共享 PostgreSQL（`DATABASE_URL`）
- 共享对象存储（数据集文件）
- `BACKUP_LEADER=1` 只让一个实例跑自动备份
- VAPID 可用 `VAPID_PRIVATE_KEY` / `VAPID_PUBLIC_KEY` 共享
- 会话、设置、计划、日志都在数据库

仍需注意：

- 本机 `data/vapid.json` 在多实例下要共享，或改用环境变量
- 搜索/天气进程内缓存各实例独立，不影响正确性
- 备份 zip 仍从单个实例生成，多实例建议用 `pg_dump` + 对象存储版本控制

## 3. 应用商店发布准备

新增 [ANDROID_RELEASE.md](ANDROID_RELEASE.md)：

- 签名与 AAB
- targetSdk / 64 位 / 权限
- 隐私政策与数据安全表
- Apple 4.2 / Google Play 低质量风险
- 国内商店资质清单

**没有真的提交应用商店**，也无法替你提交；只是把材料与步骤准备好。

## 4. 隐私说明

新增 [PRIVACY.md](PRIVACY.md)，说明：

- 数据存在哪里
- 哪些请求会出网
- 不接入统计/广告
- 备份与删除方式

## 测试

`python tests\run_all.py` → **151 项通过**。

新增：

- 对象存储本地/模拟 S3 读写
- 删除前缀
- 多实例配置文档检查

## 边界

- 应用商店审核不可控，纯 WebView 壳仍有被拒风险。
- 对象存储只镜像数据集文件，备份 zip 仍在本地。
- 多实例需要外部 PostgreSQL + 对象存储，不是单机一键切换。