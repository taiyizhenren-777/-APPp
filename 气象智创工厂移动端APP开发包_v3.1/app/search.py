"""联网搜索：不依赖 AI，返回可点击结果。"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import db
import netdata

TIMEOUT = 8
CACHE_TTL = 1800
DEADLINE = 25
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

PROVIDERS = [
    {"id": "baidu", "name": "百度", "region": "国内", "needs_key": False},
    {"id": "bing", "name": "Bing", "region": "海外", "needs_key": False},
    {"id": "duckduckgo", "name": "DuckDuckGo", "region": "海外", "needs_key": False},
    {"id": "so360", "name": "360 搜索", "region": "国内", "needs_key": False},
    {"id": "wikipedia", "name": "维基百科", "region": "百科", "needs_key": False},
]
PROVIDER_MAP = {item["id"]: item for item in PROVIDERS}
ORDER = ["bing", "duckduckgo", "so360", "baidu", "wikipedia"]
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)


class SearchError(Exception):
    pass


def _clean(text: str) -> str:
    if not text:
        return ""
    text = SCRIPT_RE.sub(" ", text)
    text = re.sub(r"</?(em|b|strong|i|u|mark|font)[^>]*>", "", text, flags=re.I)
    text = TAG_RE.sub(" ", text)
    return SPACE_RE.sub(" ", html.unescape(text)).strip()


def _cache_key(query: str, provider: str) -> str:
    digest = hashlib.sha1(("%s|%s" % (query, provider)).encode()).hexdigest()[:16]
    return "search_" + digest


def _read_cache(key: str):
    path = os.path.join(db.data_dir(), "netcache", key + ".json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return None if time.time() - data.get("_ts", 0) > CACHE_TTL else data
    except (OSError, ValueError):
        return None


def _write_cache(key: str, data: dict) -> None:
    folder = os.path.join(db.data_dir(), "netcache")
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, key + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(dict(data, _ts=time.time()), fh, ensure_ascii=False)
        os.replace(tmp, os.path.join(folder, key + ".json"))
    except OSError:
        pass


def fetch_text(url: str, timeout: float = TIMEOUT) -> str:
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    try:
        with netdata._open(request, timeout) as response:
            raw = response.read(3 * 1024 * 1024)
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        raise SearchError("HTTP %d %s" % (exc.code, exc.reason))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SearchError("%s" % getattr(exc, "reason", exc))
    for encoding in (charset, "utf-8", "gb18030"):
        try:
            return raw.decode(encoding, "replace")
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


def _bing_target(url: str) -> str:
    if "bing.com/ck/a" not in url:
        return url
    raw = (urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("u") or [""])[0]
    if raw.startswith("a1"):
        raw = raw[2:]
    if not raw:
        return url
    try:
        decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8", "replace")
    except (ValueError, TypeError):
        return url
    return decoded if decoded.startswith(("http://", "https://")) else url


def _ddg_target(url: str) -> str:
    if url.startswith("//"):
        url = "https:" + url
    if "duckduckgo.com/l/" not in url:
        return url
    return (urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("uddg") or [""])[0] or url


def search_baidu(query: str, limit: int) -> list:
    page = fetch_text("https://www.baidu.com/s?wd=%s&rn=%d" % (urllib.parse.quote(query), limit))
    results = []
    for block in re.split(r'(?=<div[^>]+class="result[^"]*")', page):
        if not re.match(r'<div[^>]+class="result', block):
            continue
        match = re.search(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not match:
            continue
        title = _clean(match.group(2))
        if not title:
            continue
        snippet = ""
        found = re.search(r'<div[^>]+class="c-abstract[^"]*"[^>]*>(.*?)</div>', block, re.S)
        if found:
            snippet = _clean(found.group(1))
        results.append({"title": title, "url": html.unescape(match.group(1)),
                        "snippet": snippet[:300], "source": "baidu"})
        if len(results) >= limit:
            break
    if not results:
        raise SearchError("没有解析到结果（可能触发验证码）")
    return results


def search_bing(query: str, limit: int) -> list:
    page = fetch_text("https://cn.bing.com/search?q=%s&count=%d&ensearch=0"
                      % (urllib.parse.quote(query), limit))
    results = []
    for block in re.findall(r'<li class="b_algo".*?</li>', page, re.S):
        match = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not match:
            continue
        title = _clean(match.group(2))
        if not title:
            continue
        found = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        results.append({"title": title, "url": _bing_target(html.unescape(match.group(1))),
                        "snippet": _clean(found.group(1))[:300] if found else "",
                        "source": "bing"})
        if len(results) >= limit:
            break
    if not results:
        raise SearchError("没有解析到结果")
    return results


def search_duckduckgo(query: str, limit: int) -> list:
    page = fetch_text("https://html.duckduckgo.com/html/?q=%s" % urllib.parse.quote(query))
    results = []
    pattern = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S)
    for link, title_html in pattern.findall(page):
        title = _clean(title_html)
        if not title:
            continue
        results.append({"title": title, "url": _ddg_target(html.unescape(link)),
                        "snippet": "", "source": "duckduckgo"})
        if len(results) >= limit:
            break
    snippets = re.findall(r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    for index, snippet in enumerate(snippets[:len(results)]):
        results[index]["snippet"] = _clean(snippet)[:300]
    if not results:
        raise SearchError("没有解析到结果")
    return results


def search_so360(query: str, limit: int) -> list:
    page = fetch_text("https://www.so.com/s?q=%s" % urllib.parse.quote(query))
    results = []
    for block in re.split(r'(?=<li[^>]+class="res-list)', page):
        if not re.match(r'<li[^>]+class="res-list', block):
            continue
        match = re.search(r'<h3[^>]*class="res-title"[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                          block, re.S)
        if not match:
            continue
        title = _clean(match.group(2))
        if not title:
            continue
        link = html.unescape(match.group(1))
        target = re.search(r'data-replaceurl="([^"]+)"', block)
        if target:
            link = html.unescape(target.group(1))
        found = re.search(r'<span[^>]+class="res-list-summary"[^>]*>(.*?)</span>', block, re.S)
        results.append({"title": title, "url": link,
                        "snippet": _clean(found.group(1))[:300] if found else "",
                        "source": "so360"})
        if len(results) >= limit:
            break
    if not results:
        raise SearchError("没有解析到结果")
    return results


def search_wikipedia(query: str, limit: int) -> list:
    data = netdata.get_json(
        "https://zh.wikipedia.org/w/api.php?action=query&list=search&srsearch=%s"
        "&srlimit=%d&format=json&utf8=1" % (urllib.parse.quote(query), limit), timeout=TIMEOUT)
    results = []
    for item in (data.get("query") or {}).get("search") or []:
        title = item.get("title") or ""
        if title:
            results.append({"title": title,
                            "url": "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                            "snippet": _clean(item.get("snippet") or "")[:300],
                            "source": "wikipedia"})
    if not results:
        raise SearchError("没有找到条目")
    return results


SEARCHERS = {"baidu": search_baidu, "bing": search_bing,
             "duckduckgo": search_duckduckgo, "so360": search_so360,
             "wikipedia": search_wikipedia}


def _tokens(query: str) -> list:
    terms = [word.lower() for word in re.findall(r"[A-Za-z0-9_+-]{2,}", query or "")]
    cjk = re.sub(r"[^\u4e00-\u9fff]", "", query or "")
    if len(cjk) >= 4:
        for size in (4, 3):
            terms += [cjk[i:i + size] for i in range(len(cjk) - size + 1)]
    elif len(cjk) >= 2:
        terms.append(cjk)
    seen = []
    for term in terms:
        if term and term not in seen:
            seen.append(term)
    return seen[:24]


def _segments(query: str) -> list:
    return [part.strip() for part in re.split(r"[\s,，、;；/|]+", query or "")
            if len(part.strip()) >= 2]


def _relevant(item: dict, terms: list, segments: list) -> bool:
    text = ((item.get("title") or "") + " " + (item.get("snippet") or "")).lower()
    if len(segments) >= 2:
        return all(segment.lower() in text for segment in segments)
    return any(term in text for term in terms) if terms else True


def provider_order(explicit: str | None = None) -> list:
    setting = (explicit or db.get_setting("search_provider", "auto") or "auto").strip()
    if setting in PROVIDER_MAP:
        return [setting] + [item for item in ORDER if item != setting]
    return list(ORDER)


def search(query: str, provider: str | None = None, limit: int = 10,
           force: bool = False) -> dict:
    query = (query or "").strip()
    if not query:
        raise SearchError("请输入搜索内容")
    if len(query) > 200:
        raise SearchError("搜索内容过长（最多 200 字）")
    limit = max(1, min(int(limit or 10), 20))
    if os.environ.get("WS_SEARCH_STUB") == "1":
        return {"query": query, "provider": "stub", "provider_name": "测试桩",
                "results": [
                    {"title": "低空经济政策（测试）", "url": "https://example.com/policy",
                     "snippet": "这是测试桩返回的摘要。", "source": "stub"},
                    {"title": "气象服务案例（测试）", "url": "https://example.com/case",
                     "snippet": "第二个测试结果。", "source": "stub"},
                ][:limit], "errors": [], "took_ms": 1, "fetched_at": db.now(), "cached": False}

    cache_key = _cache_key(query, provider or "auto")
    if not force:
        cached = _read_cache(cache_key)
        if cached:
            cached.pop("_ts", None)
            return dict(cached, cached=True)

    started = time.time()
    errors, used, results = [], "", []
    for pid in provider_order(provider):
        if time.time() - started > DEADLINE:
            errors.append("总耗时超过 %d 秒，已停止继续尝试" % DEADLINE)
            break
        searcher = SEARCHERS.get(pid)
        if not searcher:
            continue
        try:
            raw = searcher(query, limit)
            relevant = [item for item in raw
                        if _relevant(item, _tokens(query), _segments(query))]
            if not relevant:
                raise SearchError("返回了 %d 条结果，但都与关键词无关" % len(raw))
            results, used = relevant, pid
            break
        except Exception as exc:  # noqa: BLE001
            errors.append("%s：%s" % (PROVIDER_MAP[pid]["name"], exc))

    cleaned, seen = [], set()
    for item in results:
        title, url = (item.get("title") or "").strip(), (item.get("url") or "").strip()
        if not title or not url or url in seen:
            continue
        if re.match(r"^(https?://|[\w.-]+\.[a-z]{2,}/)", title, re.I):
            continue
        seen.add(url)
        cleaned.append(item)
    results = cleaned[:limit]
    if not results:
        raise SearchError("搜索失败：" + ("；".join(errors) if errors else "没有可用服务商"))
    payload = {"query": query, "provider": used, "provider_name": PROVIDER_MAP[used]["name"],
               "results": results, "errors": errors,
               "took_ms": int((time.time() - started) * 1000),
               "fetched_at": db.now(), "cached": False}
    _write_cache(cache_key, payload)
    return payload


def providers() -> list:
    return PROVIDERS


def status() -> dict:
    settings = db.get_settings()
    return {"provider": settings.get("search_provider", "auto"),
            "providers": PROVIDERS,
            "enabled": settings["net_search"] == "1"}