# v2.8：安全与文档

在 v2.7 基础上新增三项，v2.7 原样保留。

## 1. 两步验证（TOTP）

- 设置 → 两步验证 → 生成密钥
- 把密钥手动加入验证器（Google Authenticator / 微软验证器 / 1Password 等）
- 输入 6 位验证码启用
- 登录时先验证密码，再输入 6 位验证码
- 生成 8 个一次性恢复码，只显示一次
- 支持关闭 2FA

接口：

| 方法 | 路径 |
|---|---|
| GET | `/api/auth/2fa` |
| POST | `/api/auth/2fa/setup` |
| POST | `/api/auth/2fa/enable` |
| POST | `/api/auth/2fa/disable` |
| POST | `/api/auth/login/2fa` |

安全点：

- 密钥只存本机数据库，不进备份、不写日志
- TOTP ±1 个 30 秒窗口，容忍时钟偏差
- 恢复码只存 SHA-256 哈希，用后删除
- 登录挑战 5 分钟过期，用一次即删
- 验证码错误有次数限制

## 2. PDF 文档解析

- 新页面：数据 → 文档解析
- 上传文本型 PDF，提取每页文字
- 显示页数、字数、全文
- 扫描件/图片 PDF 会明确提示“不支持 OCR”

依赖：`pypdf>=4`。

## 3. 企业微信告警

- 设置 → 企业微信告警，粘贴群机器人 Webhook
- 点“发送测试”，真实发送一条 markdown 消息
- 只允许 `https://qyapi.weixin.qq.com/cgi-bin/webhook/send...`
- Webhook 保存到本机设置，不进日志

## 测试

`python tests\run_all.py`：

- 原有 138 项
- 新增 4 项：TOTP、2FA 登录流程、Webhook 校验、PDF 非 PDF 拒绝

总计 142 项。

## 边界

- 2FA 目前没有二维码图片，只显示 `otpauth://` 链接和密钥；验证器可手动输入。
- PDF 只支持文本型；扫描件需要 OCR，未做。
- 企业微信只做群机器人，不做公众号模板消息（需要认证服务号）。
- 没有短信/邮箱验证码。

## 升级

- 旧数据库启动时会自动补 `login_challenges` 表。
- v2.7 可随时回滚；2FA 数据在 settings 表中，回滚后不会影响登录（只是不再校验）。