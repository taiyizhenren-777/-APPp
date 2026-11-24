# v2.9：Web Push 与 2.5D 风场

在 v2.8 基础上新增，v2.8 原样保留。

## 1. Web Push

- 设置 → 浏览器推送 → 启用推送
- 浏览器请求通知权限，生成 PushSubscription
- 后端保存订阅，VAPID 私钥保存在 `data/vapid.json`（0600）
- 设置里可发送测试推送、取消订阅
- Service Worker 收到 push 后弹系统通知，点击回到应用

接口：

| 方法 | 路径 |
|---|---|
| GET | `/api/push/key` |
| POST | `/api/push/subscribe` |
| POST | `/api/push/unsubscribe` |
| POST | `/api/push/test` |

前提：HTTPS，或 localhost；iOS 支持受限。

## 2. 2.5D 风场

- 驾驶舱新增“3D 风场（2.5D 透视）”卡片
- 按高度分层、按时间取样，做透视投影
- 自动旋转；鼠标/手指拖动可改视角
- 颜色按风速映射
- 不引入 Three.js/WebGL，低端设备也能显示

说明：这是 2.5D Canvas 透视，不是完整 WebGL 三维体渲染；真正的 3D 体渲染放后续版本。

## 测试

`python tests\run_all.py` → **148 项通过**。

新增：

- VAPID 公钥生成
- 非法订阅拒绝
- 无订阅发送拒绝
- mock webpush 发送
- Push API 公钥/测试接口
- UI 驾驶舱新增 2.5D 卡片

## 依赖

`pywebpush`、`py-vapid`、`cryptography`。

## 边界

- 推送只做浏览器 Web Push；微信推送仍是 v2.8 的企业微信机器人。
- 2.5D 风场不做光照、体渲染、遮挡剔除。
- 多实例下 VAPID 文件和订阅存储需要共享目录/数据库，v3.0 处理。