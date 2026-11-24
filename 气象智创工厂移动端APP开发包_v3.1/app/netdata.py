"""联网取数：多服务商回退、缓存、代理。"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

import datasets
import db
import keystore
import parsers
import payload as P

MAX_BYTES = 50 * 1024 * 1024
TIMEOUT = 12
RETRY = 2
USER_AGENT = "WeatherStudio/2.6 (personal weather workspace)"
LIVE_TTL = 600
_live_cache: dict = {}


class NetError(Exception):
    pass


PROVIDERS = [
    {"id": "open-meteo", "name": "Open-Meteo", "desc": "免 Key，全球", "needs_key": False},
    {"id": "wttr", "name": "wttr.in", "desc": "免 Key，备源", "needs_key": False},
    {"id": "qweather", "name": "和风天气", "desc": "国内源，需 Key", "needs_key": True},
]
PROVIDER_MAP = {item["id"]: item for item in PROVIDERS}


def provider_order(explicit: str | None = None) -> list:
    settings = db.get_settings()
    explicit = (explicit or settings.get("net_provider", "auto") or "auto").strip()
    if explicit in PROVIDER_MAP:
        return [explicit] + [item["id"] for item in PROVIDERS if item["id"] != explicit]
    order = (["qweather"] if keystore.qweather_key() else [])
    order += ["open-meteo", "wttr"]
    return order


def _cache_path(kind: str, key: str) -> str:
    folder = os.path.join(db.data_dir(), "netcache")
    os.makedirs(folder, exist_ok=True)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return os.path.join(folder, "%s_%s.json" % (kind, digest))


def _read_cache(kind: str, key: str):
    path = _cache_path(kind, key)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(kind: str, key: str, data: dict) -> None:
    path = _cache_path(kind, key)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


def cache_info(kind: str, key: str) -> dict:
    data = _read_cache(kind, key)
    return {"has_cache": bool(data),
            "fetched_at": (data or {}).get("_fetched_at", ""),
            "provider": (data or {}).get("_provider", "")}


def _proxy() -> str:
    return (db.get_setting("net_proxy", "") or "").strip()


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _open(request, timeout: float):
    proxy = _proxy()
    if proxy:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy}),
            urllib.request.HTTPSHandler(context=_ssl_context()))
        return opener.open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout, context=_ssl_context())


def get_json(url: str, timeout: float = TIMEOUT, headers: dict | None = None) -> dict:
    last = None
    for attempt in range(RETRY):
        request_headers = {"User-Agent": USER_AGENT}
        request_headers.update(headers or {})
        request = urllib.request.Request(url, headers=request_headers)
        try:
            with _open(request, timeout) as response:
                return json.loads(response.read(MAX_BYTES).decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", "replace")[:200]
            except Exception:
                body = ""
            last = NetError("HTTP %d %s %s" % (exc.code, exc.reason, body))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = NetError("%s" % getattr(exc, "reason", exc))
        except ValueError:
            last = NetError("返回内容不是 JSON")
        if attempt + 1 < RETRY:
            time.sleep(0.6)
    raise last or NetError("请求失败")


def is_safe_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        infos = socket.getaddrinfo(parsed.hostname, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, ValueError, OSError):
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            return False
    return True


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_safe_url(newurl):
            raise NetError("重定向到了不允许的地址")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_url(url: str):
    if not is_safe_url(url):
        raise NetError("地址不合法，或指向内网/本机")
    handlers = [urllib.request.HTTPSHandler(context=_ssl_context()), _SafeRedirect()]
    proxy = _proxy()
    if proxy:
        handlers.insert(0, urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            content_type = response.headers.get("Content-Type", "")
            data = response.read(MAX_BYTES + 1)
            final_url = response.geturl()
    except NetError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetError("下载失败：%s" % exc)
    if len(data) > MAX_BYTES:
        raise NetError("文件超过 50MB")
    return data, content_type, final_url


def _geocode_open_meteo(name: str) -> dict:
    url = ("https://geocoding-api.open-meteo.com/v1/search?name=%s&count=1&language=zh&format=json"
           % urllib.parse.quote(name))
    data = get_json(url)
    results = data.get("results") or []
    if not results:
        raise NetError("找不到城市：%s" % name)
    item = results[0]
    return {"name": item.get("name") or name, "latitude": item.get("latitude"),
            "longitude": item.get("longitude"), "admin1": item.get("admin1") or "",
            "country": item.get("country") or ""}


def _weather_open_meteo(city: str) -> dict:
    place = _geocode_open_meteo(city)
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&current=temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,"
           "wind_direction_10m,wind_gusts_10m&forecast_days=1&timezone=auto&wind_speed_unit=ms"
           % (place["latitude"], place["longitude"]))
    data = get_json(url)
    current = data.get("current") or {}
    return {"place": place, "time": current.get("time", ""),
            "temperature": current.get("temperature_2m"),
            "humidity": current.get("relative_humidity_2m"),
            "pressure": current.get("surface_pressure"),
            "wind_speed_10m": current.get("wind_speed_10m"),
            "wind_direction_10m": current.get("wind_direction_10m"),
            "gust": current.get("wind_gusts_10m"),
            "source": "https://open-meteo.com/", "provider": "open-meteo",
            "source_type": "模式当前值", "timezone": data.get("timezone", "")}


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _weather_wttr(city: str) -> dict:
    data = get_json("https://wttr.in/%s?format=j1&lang=zh" % urllib.parse.quote(city))
    current = (data.get("current_condition") or [{}])[0]
    area = (data.get("nearest_area") or [{}])[0]

    def name():
        for key in ("areaName", "region", "country"):
            items = area.get(key) or []
            if items:
                return items[0].get("value") if isinstance(items[0], dict) else items[0]
        return city

    speed = _to_float(current.get("windspeedKmph"))
    gust = _to_float(current.get("WindGustKmph"))
    return {"place": {"name": name(), "latitude": None, "longitude": None,
                      "admin1": "", "country": ""},
            "time": current.get("localObsDateTime", ""),
            "temperature": _to_float(current.get("temp_C")),
            "humidity": _to_float(current.get("humidity")),
            "pressure": _to_float(current.get("pressure")),
            "wind_speed_10m": round(speed / 3.6, 1) if speed is not None else None,
            "wind_direction_10m": _to_float(current.get("winddirDegree")),
            "gust": round(gust / 3.6, 1) if gust is not None else None,
            "source": "https://wttr.in/", "provider": "wttr"}


def _weather_qweather(city: str) -> dict:
    key = keystore.qweather_key()
    if not key:
        raise NetError("没有配置和风天气 Key")
    host = (db.get_setting("qweather_host", "") or "devapi.qweather.com").strip()
    use_bearer = key.count(".") == 2
    headers = {"Authorization": "Bearer " + key} if use_bearer else {}
    location_id = city
    if not re.fullmatch(r"\d{6,12}", city):
        geo_url = "https://%s/v7/city/lookup?location=%s" % (host, urllib.parse.quote(city))
        if not use_bearer:
            geo_url += "&key=" + urllib.parse.quote(key)
        items = (get_json(geo_url, headers=headers).get("location") or [])
        if not items:
            raise NetError("找不到城市：%s" % city)
        location_id = items[0]["id"]
    url = "https://%s/v7/weather/now?location=%s" % (host, urllib.parse.quote(str(location_id)))
    if not use_bearer:
        url += "&key=" + urllib.parse.quote(key)
    data = get_json(url, headers=headers)
    if str(data.get("code")) != "200":
        raise NetError("和风天气返回错误码 %s" % data.get("code"))
    now = data.get("now") or {}
    speed = _to_float(now.get("windSpeed"))
    gust = _to_float(now.get("windGust"))
    return {"place": {"name": city, "latitude": None, "longitude": None,
                      "admin1": "", "country": ""},
            "time": now.get("obsTime", ""), "temperature": _to_float(now.get("temp")),
            "humidity": _to_float(now.get("humidity")),
            "pressure": _to_float(now.get("pressure")),
            "wind_speed_10m": round(speed / 3.6, 1) if speed is not None else None,
            "wind_direction_10m": _to_float(now.get("wind360")),
            "gust": round(gust / 3.6, 1) if gust is not None else None,
            "source": "https://www.qweather.com/", "provider": "qweather"}


FETCHERS = {"open-meteo": _weather_open_meteo, "wttr": _weather_wttr,
            "qweather": _weather_qweather}


def live_weather(city: str | None = None, force: bool = False,
                 provider: str | None = None) -> dict:
    city = (city or db.get_setting("home_city", "青岛") or "青岛").strip()
    cache_key = "%s|%s" % (city, provider or "auto")
    cached = _live_cache.get(cache_key)
    if cached and not force and time.time() - cached[0] < LIVE_TTL:
        return dict(cached[1], cached=True, stale=False)
    errors = []
    for pid in provider_order(provider):
        fetcher = FETCHERS.get(pid)
        if not fetcher:
            continue
        try:
            data = fetcher(city)
        except Exception as exc:  # noqa: BLE001
            errors.append("%s：%s" % (PROVIDER_MAP[pid]["name"], exc))
            continue
        data.update(fetched_at=db.now(), city=city, cached=False, stale=False)
        _live_cache[cache_key] = (time.time(), data)
        _write_cache("live", cache_key, dict(data, _fetched_at=data["fetched_at"],
                                             _provider=pid))
        db.log("INFO", "netdata", "实况成功", "ok", 0, "%s via %s" % (city, pid))
        return data
    disk = _read_cache("live", cache_key)
    if disk:
        data = {k: v for k, v in disk.items() if not k.startswith("_")}
        data.update(cached=True, stale=True, error="；".join(errors)[:600])
        return data
    raise NetError("所有数据源都失败：" + ("；".join(errors)[:500] if errors else "无服务商"))


def import_city_weather(city: str, set_current: bool = True) -> dict:
    place = _geocode_open_meteo(city)
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&hourly=temperature_2m,relative_humidity_2m,wind_speed_10m,"
           "wind_direction_10m,wind_gusts_10m&forecast_days=2&timezone=auto"
           "&wind_speed_unit=ms" % (place["latitude"], place["longitude"]))
    response = get_json(url)
    hourly = response.get("hourly") or {}
    times = hourly.get("time") or []
    if not times:
        raise NetError("气象接口没有返回逐小时数据")
    times = [P.parse_time(item) for item in times]
    payload_data = {
        "schema": 1, "kind": "dbs", "layout": "import", "times": times,
        "heights": [10.0],
        "metrics": {
            "wind": [[P.to_number(v)] for v in (hourly.get("wind_speed_10m") or [])],
            "dir": [[P.to_number(v)] for v in (hourly.get("wind_direction_10m") or [])],
            "gust": [[P.to_number(v)] for v in (hourly.get("wind_gusts_10m") or [])],
        },
        "series": {
            "temperature": [P.to_number(v) for v in (hourly.get("temperature_2m") or [])],
            "humidity": [P.to_number(v) for v in (hourly.get("relative_humidity_2m") or [])],
        },
        "obtainRates": [],
        "meta": {"synthetic": False, "source": "open-meteo", "source_type": "模式预报",
                 "timezone": response.get("timezone", ""), "fetched_at": db.now(),
                 "note": "Open-Meteo 10 m 逐小时模式预报，时间为当地时间"},
    }
    payload_data["stats"] = P.compute_stats(payload_data)
    name = "%s · 10m 逐小时模式预报 %s" % (place["name"], times[0][:10])
    row = datasets.save_dataset(payload_data, name=name, origin="import", layout="online",
                                mapping={"source": "open-meteo", "url": url,
                                         "city": place["name"]})
    if set_current:
        datasets.set_current(row["id"])
    return {"dataset": _dataset_dict(row), "place": place, "hours": len(times),
            "time_start": times[0], "time_end": times[-1], "timezone": response.get("timezone", ""),
            "source": "https://open-meteo.com/"}


def _dataset_dict(row) -> dict:
    data = dict(row)
    for key in ("mapping_json", "stats_json"):
        if isinstance(data.get(key), str) and data[key]:
            try:
                data[key] = json.loads(data[key])
            except json.JSONDecodeError:
                pass
    return data


def _extension(content_type: str, url: str) -> str:
    path_ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    if path_ext in (".csv", ".json", ".xlsx", ".xlsm"):
        return path_ext
    lowered = (content_type or "").lower()
    if "json" in lowered:
        return ".json"
    if "spreadsheet" in lowered or "excel" in lowered:
        return ".xlsx"
    return ".csv"


def import_from_url(url: str, name: str | None = None) -> dict:
    data, content_type, final_url = fetch_url(url)
    filename = os.path.basename(urllib.parse.urlparse(final_url).path) or "online"
    if not os.path.splitext(filename)[1]:
        filename += _extension(content_type, final_url)
    upload_id, path = datasets.save_upload(filename, data)
    try:
        preview = parsers.preview_file(path)
        suggestion = preview.get("suggested") or {}
        kind = suggestion.get("kind") or "series"
        mapping = suggestion.get("mapping") or {}
        parsed = parsers.parse_file(path, kind, mapping)
    except parsers.ParseError as exc:
        datasets.delete_upload(upload_id)
        raise NetError("解析失败：%s" % exc)
    row = datasets.save_dataset(parsed, name=name or os.path.splitext(filename)[0][:40] or "在线数据",
                                origin="import", layout=kind, source_file=path,
                                mapping={"url": final_url, "content_type": content_type})
    datasets.delete_upload(upload_id)
    return {"dataset": _dataset_dict(row), "url": final_url, "kind": kind}


def sources() -> list:
    return [
        {"name": "Open-Meteo", "url": "https://open-meteo.com/", "note": "免 Key 的实时/预报 API"},
        {"name": "wttr.in", "url": "https://wttr.in/", "note": "免 Key 的文本天气接口"},
        {"name": "和风天气", "url": "https://www.qweather.com/", "note": "国内服务器，需要 Key"},
        {"name": "中国气象数据网", "url": "http://data.cma.cn/", "note": "国内观测数据，需实名注册"},
    ]


def status() -> dict:
    settings = db.get_settings()
    city = settings.get("home_city", "青岛")
    cached = _read_cache("live", "%s|auto" % city)
    return {"enabled": settings.get("net_weather", "1") == "1",
            "provider": settings.get("net_provider", "auto"),
            "search_provider": settings.get("search_provider", "auto"),
            "providers": PROVIDERS, "proxy": settings.get("net_proxy", ""),
            "qweather_key": bool(keystore.qweather_key()), "city": city,
            "has_cache": bool(cached),
            "last_success": cached.get("_fetched_at", "") if cached else "",
            "last_provider": cached.get("_provider", "") if cached else ""}
