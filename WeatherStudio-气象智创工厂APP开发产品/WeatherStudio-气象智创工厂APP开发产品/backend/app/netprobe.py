"""联网诊断：DNS / TCP / HTTPS 分层探测。"""

from __future__ import annotations

import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_TIMEOUT = 8
USER_AGENT = "WeatherStudio/2.6 (network probe)"

TARGETS = [
    {"id": "open-meteo", "name": "Open-Meteo（天气主源，免 Key，海外）",
     "url": "https://api.open-meteo.com/v1/forecast?latitude=36.06&longitude=120.38&current=temperature_2m",
     "kind": "weather"},
    {"id": "wttr", "name": "wttr.in（天气备源，免 Key，海外）",
     "url": "https://wttr.in/Qingdao?format=j1", "kind": "weather"},
    {"id": "qweather", "name": "和风天气（国内源，需 Key）",
     "url": "https://devapi.qweather.com/v7/weather/now?location=101120201",
     "kind": "weather"},
    {"id": "baidu", "name": "百度（国内连通性基准）",
     "url": "https://www.baidu.com/", "kind": "baseline"},
    {"id": "github", "name": "GitHub（海外连通性基准）",
     "url": "https://api.github.com/", "kind": "baseline"},
]


def _opener(proxy: str = ""):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def probe_host(host: str, port: int = 443, timeout: float = DEFAULT_TIMEOUT) -> dict:
    result = {"host": host, "dns_ms": None, "tcp_ms": None, "addresses": [], "error": ""}
    started = time.time()
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        result["dns_ms"] = int((time.time() - started) * 1000)
        result["addresses"] = sorted({info[4][0] for info in infos})[:4]
    except (socket.gaierror, OSError) as exc:
        result["error"] = "DNS 解析失败：%s" % exc
        return result
    last_error = None
    for address in (result["addresses"] or [host]):
        started = time.time()
        try:
            sock = socket.create_connection((address, port), timeout=timeout)
            result["tcp_ms"] = int((time.time() - started) * 1000)
            sock.close()
            return result
        except OSError as exc:
            last_error = exc
    result["error"] = "TCP 连接失败：%s" % last_error
    return result


def probe_url(url: str, proxy: str = "", timeout: float = DEFAULT_TIMEOUT) -> dict:
    info = {"url": url, "ok": False, "status": 0, "ms": None, "error": "",
            "snippet": "", "dns_ms": None, "tcp_ms": None, "addresses": []}
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or ""
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    host_info = probe_host(host, port, timeout)
    info.update(dns_ms=host_info["dns_ms"], tcp_ms=host_info["tcp_ms"],
                addresses=host_info["addresses"])
    if host_info["error"]:
        info["error"] = host_info["error"]
        return info
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    started = time.time()
    try:
        if proxy:
            with _opener(proxy).open(request, timeout=timeout) as response:
                body = response.read(2048).decode("utf-8", "replace")
                info["status"] = response.status
        else:
            try:
                import certifi
                context = ssl.create_default_context(cafile=certifi.where())
            except ImportError:
                context = ssl.create_default_context()
            with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
                body = response.read(2048).decode("utf-8", "replace")
                info["status"] = response.status
        info["ms"] = int((time.time() - started) * 1000)
        info["ok"] = 200 <= info["status"] < 400
        info["snippet"] = body[:160].replace("\n", " ")
        if not info["ok"]:
            info["error"] = "HTTP %d" % info["status"]
    except urllib.error.HTTPError as exc:
        info["ms"] = int((time.time() - started) * 1000)
        info["status"] = exc.code
        info["error"] = "HTTP %d %s" % (exc.code, exc.reason)
    except ssl.SSLError as exc:
        info["error"] = "TLS 握手失败：%s" % exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        info["error"] = "请求失败：%s" % getattr(exc, "reason", exc)
    return info


def probe_all(proxy: str = "", timeout: float = DEFAULT_TIMEOUT, only=None,
              qweather_key: str = "") -> dict:
    started = time.time()
    items = []
    for target in TARGETS:
        if only and target["id"] not in only:
            continue
        url = target["url"]
        skipped = False
        if target["id"] == "qweather" and not qweather_key:
            skipped = True
            detail = {"url": url, "ok": False, "status": 0, "ms": None,
                      "error": "未配置和风天气 Key", "snippet": "", "dns_ms": None,
                      "tcp_ms": None, "addresses": []}
        else:
            if target["id"] == "qweather":
                url += "&key=" + urllib.parse.quote(qweather_key)
            detail = probe_url(url, proxy=proxy, timeout=timeout)
        items.append(dict(target, skipped=skipped, **detail))
    ok = sum(1 for item in items if item["ok"])
    fastest = min((item["ms"] for item in items if item["ok"] and item["ms"]), default=None)
    return {"items": items, "ok_count": ok, "total": len(items), "fastest_ms": fastest,
            "proxy": proxy, "elapsed_ms": int((time.time() - started) * 1000),
            "verdict": _verdict(items)}


def _verdict(items) -> dict:
    weather_names = ("open-meteo", "wttr", "qweather")
    weather_ok = [item["id"] for item in items if item["id"] in weather_names and item["ok"]]
    if weather_ok:
        return {"level": "ok", "message": "天气数据源可用：%s" % "、".join(weather_ok)}
    baseline_ok = any(item["ok"] for item in items if item["kind"] == "baseline")
    if baseline_ok:
        return {"level": "partial",
                "message": "能上网，但所有天气数据源都连不上。建议改用和风天气（国内源，需要 Key）或设置代理。"}
    if any(item["dns_ms"] is not None for item in items):
        return {"level": "bad",
                "message": "DNS 能解析但请求全部失败：可能是容器禁止出网，或需要代理。"}
    return {"level": "bad", "message": "DNS 都解析不了：容器没有外网出口，或 DNS 被限制。"}