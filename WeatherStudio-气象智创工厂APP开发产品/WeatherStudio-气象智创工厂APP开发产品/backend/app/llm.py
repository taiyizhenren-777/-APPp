"""大模型接入层：服务商预设、地址/密钥归一化、错误信息还原。

对外只暴露 chat()，所有 OpenAI 兼容服务（DeepSeek / 通义 / 智谱 / Kimi /
OpenAI / Gemini / Ollama / 自定义）都走这一条路。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "WeatherStudio/2.1 (personal weather workspace)"
DEFAULT_TIMEOUT = 45

PROVIDERS = [
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "base": "https://api.deepseek.com",
        "path": "/v1/chat/completions",
        "model": "deepseek-chat",
        "key_hint": "sk- 开头，在 platform.deepseek.com 创建",
        "needs_key": True,
    },
    {
        "id": "qwen",
        "name": "通义千问（DashScope 兼容）",
        "base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "path": "/chat/completions",
        "model": "qwen-plus",
        "key_hint": "sk- 开头，在阿里云百炼控制台创建",
        "needs_key": True,
    },
    {
        "id": "zhipu",
        "name": "智谱 GLM",
        "base": "https://open.bigmodel.cn/api/paas/v4",
        "path": "/chat/completions",
        "model": "glm-4-flash",
        "key_hint": "形如 xxxx.yyyy，在 bigmodel.cn 创建",
        "needs_key": True,
    },
    {
        "id": "moonshot",
        "name": "Kimi（月之暗面）",
        "base": "https://api.moonshot.cn/v1",
        "path": "/chat/completions",
        "model": "moonshot-v1-8k",
        "key_hint": "sk- 开头，在 platform.moonshot.cn 创建",
        "needs_key": True,
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "base": "https://api.openai.com/v1",
        "path": "/chat/completions",
        "model": "gpt-4o-mini",
        "key_hint": "sk- 开头；国内需要可用的网络",
        "needs_key": True,
    },
    {
        "id": "gemini",
        "name": "Google Gemini（OpenAI 兼容）",
        "base": "https://generativelanguage.googleapis.com/v1beta/openai",
        "path": "/chat/completions",
        "model": "gemini-2.0-flash",
        "key_hint": "AIza 开头，在 aistudio.google.com 创建",
        "needs_key": True,
    },
    {
        "id": "ollama",
        "name": "本地模型（Ollama / llama.cpp）",
        "base": "http://127.0.0.1:11434/v1",
        "path": "/chat/completions",
        "model": "qwen2.5:7b",
        "key_hint": "本地服务通常不需要 Key",
        "needs_key": False,
    },
    {
        "id": "custom",
        "name": "自定义 OpenAI 兼容服务",
        "base": "",
        "path": "",
        "model": "",
        "key_hint": "填完整地址，例如 https://xxx/v1/chat/completions",
        "needs_key": True,
    },
]

PROVIDER_MAP = {item["id"]: item for item in PROVIDERS}
CHAT_SUFFIX = "/chat/completions"
VERSION_SUFFIXES = ("/v1", "/v2", "/v3", "/v4", "/v1beta", "/beta", "/openai", "/compatible-mode/v1")


class LlmError(Exception):
    """带可读原因的调用失败。"""

    def __init__(self, message: str, status: int = 0, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.detail = detail


def provider_of(provider_id: str) -> dict:
    return PROVIDER_MAP.get((provider_id or "custom").strip(), PROVIDER_MAP["custom"])


def normalize_key(raw: str) -> str:
    """去掉引号、Bearer 前缀、换行和多余空格。"""
    text = (raw or "").strip().strip('"').strip("'").strip()
    lowered = text.lower()
    if lowered.startswith("authorization:"):
        text = text.split(":", 1)[1].strip()
        lowered = text.lower()
    if lowered.startswith("bearer "):
        text = text[7:].strip()
    text = "".join(text.split())
    return text


def normalize_endpoint(raw: str, provider_id: str = "custom") -> str:
    """把用户可能填的 base 地址补成可用的 chat/completions 地址。"""
    provider = provider_of(provider_id)
    text = (raw or "").strip().strip('"').strip("'").strip()
    if not text:
        text = provider["base"]
    if not text:
        return ""
    if not text.lower().startswith(("http://", "https://")):
        text = "https://" + text
    parsed = urllib.parse.urlparse(text)
    host = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/")

    # 已经指向 chat/completions（含 responses 风格）就原样返回
    if path.endswith(CHAT_SUFFIX):
        return urllib.parse.urlunparse(parsed._replace(path=parsed.path.rstrip("/")))
    if path.endswith("/completions") or path.endswith("/responses"):
        return urllib.parse.urlunparse(parsed._replace(path=path))

    # 只剩服务商根地址：用服务商自己的完整路径
    if not path:
        if provider["path"]:
            return urllib.parse.urlunparse(parsed._replace(path=provider["path"]))
        return urllib.parse.urlunparse(parsed._replace(path=CHAT_SUFFIX))

    # 用户填到某个版本号（/v1、/v4、/v1beta …）：只补 /chat/completions
    if path in VERSION_SUFFIXES:
        return urllib.parse.urlunparse(parsed._replace(path=path + CHAT_SUFFIX))

    # 正好等于服务商路径去掉 chat/completions 的部分
    if provider["path"]:
        prefix = provider["path"][: -len(CHAT_SUFFIX)] if provider["path"].endswith(CHAT_SUFFIX) else ""
        if prefix and path == prefix:
            return urllib.parse.urlunparse(parsed._replace(path=provider["path"]))

    # 其他情况：补 /chat/completions
    return urllib.parse.urlunparse(parsed._replace(path=path + CHAT_SUFFIX))


def endpoint_candidates(endpoint: str) -> list:
    """按可能性排列的候选地址，用于 404 时逐个重试。"""
    base = (endpoint or "").rstrip("/")
    if not base:
        return []
    items = [base]
    if not base.endswith(CHAT_SUFFIX):
        items.append(base + CHAT_SUFFIX)
        if not base.endswith("/v1"):
            items.append(base + "/v1" + CHAT_SUFFIX)
    seen = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _friendly(status: int, body: str, url: str) -> LlmError:
    message = ""
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        data = None
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or error.get("code") or "")
        elif isinstance(error, str):
            message = error
        if not message:
            message = str(data.get("message") or data.get("detail") or "")
    if not message:
        message = (body or "").strip()[:300]

    host = urllib.parse.urlparse(url).netloc or url
    if status in (401, 403):
        text = "认证失败（%d）：API Key 无效、没有权限，或不属于这家服务商（%s）。服务商返回：%s" % (
            status, host, message or "无")
    elif status == 402:
        text = "余额不足（402）：%s" % (message or "请到服务商后台充值")
    elif status in (404, 405):
        text = "接口地址不对（%d）：%s。请检查 Endpoint 是否填成了完整的 chat/completions 地址。" % (
            status, url)
    elif status == 429:
        text = "请求太频繁或额度用尽（429）：%s" % (message or "稍后再试")
    elif status >= 500:
        text = "服务商故障（%d）：%s" % (status, message or "稍后再试")
    else:
        text = "调用失败（%d）：%s" % (status, message or "未知原因")
    return LlmError(text, status=status, detail=(message or "")[:1000])


def _parse_reply(data: dict) -> str:
    choices = data.get("choices") or []
    if choices:
        content = (choices[0].get("message") or {}).get("content")
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict):
                    parts.append(str(item.get("text") or ""))
                else:
                    parts.append(str(item))
            content = "".join(parts)
        if content:
            return str(content).strip()
    for key in ("output_text", "response", "content", "text"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise LlmError("AI 服务返回了无法识别的内容", detail=json.dumps(data, ensure_ascii=False)[:600])


def _proxy_opener(proxy: str):
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy}))


def chat(messages: list, endpoint: str, model: str, key: str,
         timeout: int = DEFAULT_TIMEOUT, temperature: float = 0.35,
         proxy: str = "") -> dict:
    """调用 OpenAI 兼容接口；返回 {content, url, model, latency_ms}。"""
    if not endpoint:
        raise LlmError("还没有配置 AI 服务地址")
    if not model:
        raise LlmError("还没有填写模型名，例如 deepseek-chat")

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    last_error = None
    for url in endpoint_candidates(endpoint):
        request = urllib.request.Request(url, data=body, method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json")
        request.add_header("User-Agent", USER_AGENT)
        if key:
            request.add_header("Authorization", "Bearer " + key)

        started = __import__("time").time()
        try:
            if proxy:
                with _proxy_opener(proxy).open(request, timeout=timeout) as response:
                    raw = response.read().decode("utf-8", "replace")
            else:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            body_text = ""
            try:
                body_text = exc.read().decode("utf-8", "replace")
            except Exception:
                body_text = ""
            error = _friendly(exc.code, body_text, url)
            # 404/405 说明地址不对，换下一个候选再试
            if exc.code in (404, 405) and url != endpoint_candidates(endpoint)[-1]:
                last_error = error
                continue
            raise error
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise LlmError("连不上 AI 服务：%s（地址 %s）" % (reason, url))
        except Exception as exc:  # noqa: BLE001
            raise LlmError("调用 AI 服务出错：%s" % exc)

        elapsed = int((__import__("time").time() - started) * 1000)
        try:
            data = json.loads(raw)
        except ValueError:
            raise LlmError("AI 服务返回的不是 JSON，请检查地址是否指向 chat/completions",
                           detail=raw[:300])
        content = _parse_reply(data)
        return {"content": content, "url": url, "model": model, "latency_ms": elapsed}

    raise last_error or LlmError("调用 AI 服务失败")


def public_config(provider_id: str, endpoint: str, model: str, has_key: bool) -> dict:
    resolved = normalize_endpoint(endpoint, provider_id)
    return {
        "provider": provider_id or "custom",
        "provider_name": provider_of(provider_id)["name"],
        "endpoint": endpoint,
        "resolved_endpoint": resolved,
        "model": model,
        "has_key": has_key,
    }
