"""企业微信群机器人通知。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


class NotifyError(Exception):
    pass


ALLOWED_HOST = "qyapi.weixin.qq.com"


def validate_webhook(url: str) -> str:
    url = (url or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != ALLOWED_HOST:
        raise NotifyError("Webhook 必须是 https://qyapi.weixin.qq.com/... 的企业微信地址")
    if not parsed.path.startswith("/cgi-bin/webhook/send"):
        raise NotifyError("Webhook 路径不是企业微信群机器人地址")
    return url


def send_wecom(webhook: str, text: str, timeout: int = 10) -> dict:
    url = validate_webhook(webhook)
    payload = {"msgtype": "markdown", "markdown": {"content": text[:4000]}}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise NotifyError("企业微信返回 HTTP %d" % exc.code)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NotifyError("发送失败：%s" % getattr(exc, "reason", exc))
    try:
        result = json.loads(raw)
    except ValueError:
        raise NotifyError("企业微信返回内容不是 JSON")
    if result.get("errcode") not in (0, "0"):
        raise NotifyError("企业微信错误：%s" % result.get("errmsg", "未知"))
    return result