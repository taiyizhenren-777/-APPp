"""Web Push：VAPID 密钥、订阅存储、发送通知。

pywebpush / py-vapid / cryptography 都是可选依赖：
- 订阅只需要标准库；
- 生成密钥、发送推送时才导入它们；
- 没有安装时返回可读错误，不影响服务启动。
"""

from __future__ import annotations

import base64
import json
import os

import db

VAPID_FILE = "vapid.json"
webpush = None


class PushError(Exception):
    pass


def _path() -> str:
    return os.path.join(db.data_dir(), VAPID_FILE)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _load_vapid():
    try:
        from py_vapid import Vapid
    except ImportError:
        raise PushError("未安装 py-vapid，浏览器推送不可用；请运行 安装依赖.bat")
    return Vapid


def _public_bytes(vapid):
    try:
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    except ImportError:
        raise PushError("未安装 cryptography，浏览器推送不可用；请运行 安装依赖.bat")
    return vapid.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def load_keys() -> dict:
    env_private = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    env_public = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if env_private and env_public:
        return {"private": env_private, "public": env_public}
    path = _path()
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("private") and data.get("public"):
                return data
        except (OSError, ValueError):
            pass
    Vapid = _load_vapid()
    vapid = Vapid()
    vapid.generate_keys()
    data = {"private": vapid.private_pem().decode("ascii"),
            "public": _b64(_public_bytes(vapid))}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return data


def public_key() -> str:
    return load_keys()["public"]


def subscribe(subscription: dict) -> None:
    endpoint = str((subscription or {}).get("endpoint") or "")
    if not endpoint.startswith("https://"):
        raise PushError("推送订阅地址不合法")
    db.set_setting("push_subscription", json.dumps(subscription, ensure_ascii=False))


def unsubscribe() -> None:
    db.set_setting("push_subscription", "")


def subscription() -> dict | None:
    raw = db.get_setting("push_subscription", "")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def send(payload: dict) -> dict:
    info = subscription()
    if not info:
        raise PushError("还没有订阅推送，请先在设置里启用")
    keys = load_keys()
    global webpush
    if webpush is None:
        try:
            from pywebpush import webpush as _webpush
        except ImportError:
            raise PushError("未安装 pywebpush，浏览器推送不可用；请运行 安装依赖.bat")
        webpush = _webpush
    try:
        webpush(
            subscription_info=info,
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=keys["private"],
            vapid_claims={"sub": "mailto:admin@example.com"},
            timeout=10,
        )
    except Exception as exc:  # noqa: BLE001
        raise PushError("推送失败：%s" % exc)
    return {"sent": True}