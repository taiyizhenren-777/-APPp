"""AI 助手：离线回答、联网工具、LLM 调用与对话落库。"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

import datasets
import db
import home
import llm
import netdata
import payload as P
import keystore

USER_AGENT = "WeatherStudio/1.0 (personal local app)"
TIMEOUT = 20

WEATHER_HINTS = ("实时", "现在", "天气", "风速", "风向", "风温", "风场", "气温", "温度", "湿度", "海浪", "降水", "阵风")
LITERATURE_HINTS = ("原理", "论文", "文献", "检索", "公式", "研究", "什么是", "doi", "百科")
SEARCH_HINTS = ("搜索", "搜一下", "搜一搜", "查一下", "最新", "新闻",
                "政策", "通报", "消息", "网上", "资料")
DATASOURCE_HINTS = ("数据源", "数据来源", "下载", "数据集", "公开数据", "在哪找", "找数据", "接口")

CATALOG = [
    {
        "name": "Open-Meteo",
        "url": "https://open-meteo.com/",
        "tags": ["实时", "预报", "风", "温度", "全球", "免费", "接口"],
        "note": "免 Key 的实时/预报 API，适合快速取当前天气与 100m 风。",
    },
    {
        "name": "NOAA NCEI ISD",
        "url": "https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database",
        "tags": ["历史", "地面站", "全球", "观测"],
        "note": "全球地面站逐小时观测，适合做历史对比。",
    },
    {
        "name": "ERA5（Copernicus CDS）",
        "url": "https://cds.climate.copernicus.eu/",
        "tags": ["再分析", "历史", "风", "全球", "边界层"],
        "note": "欧洲再分析数据，含风、温、湿、边界层高度；需注册下载。",
    },
    {
        "name": "风云卫星（NSMC）",
        "url": "https://data.nsmc.org.cn/",
        "tags": ["卫星", "TBB", "云图", "中国"],
        "note": "风云四号云顶亮温等产品，适合强对流与云系分析。",
    },
    {
        "name": "中国气象数据网",
        "url": "http://data.cma.cn/",
        "tags": ["中国", "观测", "历史", "注册"],
        "note": "国内地面/高空观测数据，部分需实名注册。",
    },
    {
        "name": "Zenodo 开放数据集",
        "url": "https://zenodo.org/",
        "tags": ["论文", "开放", "数据集", "激光雷达"],
        "note": "论文附带的开放数据集，可搜索测风激光雷达等主题。",
    },
]


def _http_get_json(url: str, timeout: int = TIMEOUT):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def _http_post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = TIMEOUT):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    request.add_header("User-Agent", USER_AGENT)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def extract_place(text: str):
    cleaned = re.sub(
        r"(请|帮我|帮忙|查一下|查询|查|看一下|看看|一下|现在|当前|实时|今天|的|天气|气温|温度|湿度|"
        r"风速|风向|风温|风场|海浪|降水|阵风|实况|预报|数据|情况|怎么样|如何|多少|是|在|"
        r"导入|拉取|下载|入库|接入|保存|分析|并|把|将|这个|那个|？|。|，|！|、)",
        " ", text,
    )
    match = re.search(r"[\u4e00-\u9fa5]{2,8}", cleaned)
    if not match:
        return None
    name = match.group(0).strip()
    if name in {"分析", "看看", "多少", "一下", "数据", "情况", "怎么样", "如何", "帮我"}:
        return None
    return name


def geocode(name: str):
    url = ("https://geocoding-api.open-meteo.com/v1/search?name=%s&count=1&language=zh&format=json"
           % urllib.parse.quote(name))
    data = _http_get_json(url)
    results = data.get("results") or []
    if not results:
        return None
    item = results[0]
    return {
        "name": item.get("name") or name,
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "admin1": item.get("admin1") or "",
        "country": item.get("country") or "",
    }


def fetch_weather(place: dict) -> dict:
    url = (
        "https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
        "&current=temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,"
        "wind_direction_10m,wind_gusts_10m&hourly=wind_speed_100m,wind_direction_100m"
        "&forecast_days=1&timezone=auto&wind_speed_unit=ms"
        % (place["latitude"], place["longitude"])
    )
    data = _http_get_json(url)
    current = data.get("current") or {}
    return {
        "place": place,
        "time": current.get("time", ""),
        "temperature": current.get("temperature_2m"),
        "humidity": current.get("relative_humidity_2m"),
        "pressure": current.get("surface_pressure"),
        "wind_speed_10m": current.get("wind_speed_10m"),
        "wind_direction_10m": current.get("wind_direction_10m"),
        "gust": current.get("wind_gusts_10m"),
        "source": "https://open-meteo.com/",
    }


def search_wikipedia(query: str):
    url = ("https://zh.wikipedia.org/w/api.php?action=query&list=search&srsearch=%s"
           "&utf8=&format=json&srlimit=3" % urllib.parse.quote(query))
    data = _http_get_json(url)
    items = (((data.get("query") or {}).get("search")) or [])
    results = []
    for item in items:
        title = item.get("title", "")
        results.append({
            "title": title,
            "url": "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(title),
            "snippet": re.sub(r"<[^>]+>", "", item.get("snippet", "")),
        })
    return results


def search_papers(query: str):
    url = ("https://api.crossref.org/works?query=%s&rows=3&select=DOI,title,container-title,published"
           % urllib.parse.quote(query))
    data = _http_get_json(url)
    items = ((data.get("message") or {}).get("items")) or []
    results = []
    for item in items:
        title = (item.get("title") or [""])[0]
        results.append({
            "title": title,
            "url": "https://doi.org/" + (item.get("DOI") or ""),
            "snippet": (item.get("container-title") or [""])[0],
        })
    return results


def search_catalog(query: str):
    hits = []
    for source in CATALOG:
        score = sum(1 for tag in source["tags"] if tag in query)
        if score:
            hits.append(dict(source, score=score))
    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[:3]


def local_context(dataset_id: str | None = None) -> dict:
    row = None
    if dataset_id:
        row = datasets.get(dataset_id)
    if row is None:
        row = datasets.current()
    if not row:
        return {"dataset": None, "latest": None}
    latest = None
    try:
        latest = home.latest_stats(datasets.load_payload(row["id"]))
    except (OSError, ValueError):
        latest = None
    return {
        "dataset": {
            "id": row["id"], "name": row["name"], "kind": row["kind"],
            "rows": row["rows"], "cols": row["cols"],
            "time_start": row["time_start"], "time_end": row["time_end"],
            "height_min": row["height_min"], "height_max": row["height_max"],
            "missing_rate": row["missing_rate"],
        },
        "latest": latest,
    }


def llm_config() -> dict:
    settings = db.get_settings()
    provider = settings.get("llm_provider", "deepseek")
    endpoint = settings.get("llm_endpoint", "")
    return {
        "backend": settings.get("llm_backend", "custom"),
        "provider": provider,
        "endpoint": endpoint,
        "resolved_endpoint": llm.normalize_endpoint(endpoint, provider),
        "model": settings.get("llm_model", "deepseek-chat"),
        "key": llm.normalize_key(keystore.api_key()),
    }


def llm_ready() -> tuple[bool, str]:
    """返回 (是否能调用大模型, 不能的原因)。"""
    config = llm_config()
    if config["backend"] == "off":
        return False, "AI 服务已关闭"
    if not config["resolved_endpoint"]:
        return False, "没有填写 AI 服务地址"
    if not config["model"]:
        return False, "没有填写模型名"
    provider = llm.provider_of(config["provider"])
    if provider["needs_key"] and not config["key"]:
        return False, "没有填写 API Key"
    return True, ""


def call_llm(messages: list, timeout: int = 45) -> dict:
    """调用大模型；返回 {content, url, model, latency_ms}。"""
    ready, reason = llm_ready()
    if not ready:
        raise llm.LlmError(reason)
    config = llm_config()
    return llm.chat(
        messages,
        endpoint=config["resolved_endpoint"],
        model=config["model"],
        key=config["key"],
        timeout=timeout,
        proxy=(db.get_setting("net_proxy", "") or "").strip(),
    )


def network_enabled() -> dict:
    settings = db.get_settings()
    return {
        "weather": settings.get("net_weather", "1") == "1",
        "literature": settings.get("net_literature", "1") == "1",
        "datasource": settings.get("net_datasource", "1") == "1",
        "search": settings.get("net_search", "1") == "1",
    }


def wants(text: str, hints) -> bool:
    return any(hint in text for hint in hints)


def compose_offline(message: str, context: dict, live=None, papers=None, wiki=None, catalog=None,
                    search_results=None, reason: str = "") -> str:
    lines = []
    dataset = context.get("dataset")
    if dataset:
        lines.append(
            "**当前数据集**：%s（%d 帧 × %d 层，%s ~ %s，缺测 %.1f%%）"
            % (dataset["name"], dataset["rows"], dataset["cols"], dataset["time_start"],
               dataset["time_end"], float(dataset["missing_rate"]) * 100)
        )
    else:
        lines.append("当前还没有选择数据集，可以先到「数据管理」导入或恢复内置数据。")
    latest = context.get("latest")
    if latest:
        bits = []
        if latest.get("wind_127") is not None:
            bits.append("127m 风速 %.1f m/s" % latest["wind_127"])
        if latest.get("wind_10") is not None:
            bits.append("10m 风速 %.1f m/s" % latest["wind_10"])
        if latest.get("wind_max") is not None:
            bits.append("最大 %.1f m/s" % latest["wind_max"])
        if latest.get("dir_127") is not None:
            bits.append("风向 %.0f°" % latest["dir_127"])
        if bits:
            lines.append("**最新一帧**：" + "，".join(bits) + "（%s）" % (latest.get("time") or ""))
    if live:
        lines.append(
            "**实时天气（%s）**：%.1f °C，湿度 %s%%，10m 风速 %s m/s，阵风 %s m/s。来源：%s"
            % (live["place"]["name"], live["temperature"] or 0, live["humidity"],
               live["wind_speed_10m"], live["gust"], live["source"])
        )
    if wiki:
        lines.append("**百科**：" + "；".join(item["title"] for item in wiki))
    if papers:
        lines.append("**论文**：" + "；".join(item["title"] for item in papers))
    if search_results:
        lines.append("**联网搜索（%s）**：" % search_results.get("provider_name", ""))
        for item in (search_results.get("results") or [])[:5]:
            snippet = item.get("snippet") or ""
            lines.append("- [%s](%s)%s" % (item["title"], item["url"],
                                           (" — " + snippet) if snippet else ""))
    if catalog:
        lines.append("**可用数据源**：")
        for item in catalog:
            lines.append("- %s：%s（%s）" % (item["name"], item["note"], item["url"]))
    lines.append("")
    lines.append("> 未联网（离线回答）：%s。配置 AI 服务并开启联网后，可以获得更完整的分析与实时数据。" % (reason or "未调用在线服务"))
    return "\n".join(lines)


def chat(message: str, page: str = "", dataset_id: str | None = None) -> dict:
    context = local_context(dataset_id)
    net = network_enabled()
    sources = []
    tools = []
    live = None
    wiki = None
    papers = None
    catalog = None
    offline = False
    imported = None
    imported_url = None
    search_results = None

    import_words = ("导入", "拉取", "下载", "入库", "接入", "保存")
    if net["weather"] and wants(message, WEATHER_HINTS) and wants(message, import_words):
        place_name = extract_place(message)
        if place_name:
            try:
                imported = netdata.import_city_weather(place_name)
                tools.append("导入实况数据")
                sources.append({"title": imported["dataset"]["name"],
                                "url": imported["source"]})
                context = local_context(imported["dataset"]["id"])
            except Exception as exc:  # noqa: BLE001
                tools.append("导入实况数据（失败：%s）" % exc)

    url_match = re.search(r"https?://[^\s，。；]+", message)
    if url_match and net["datasource"] and wants(message, import_words):
        try:
            imported_url = netdata.import_from_url(url_match.group(0))
            tools.append("网址导入")
            sources.append({"title": imported_url["dataset"]["name"],
                            "url": imported_url["url"]})
            context = local_context(imported_url["dataset"]["id"])
        except Exception as exc:  # noqa: BLE001
            tools.append("网址导入（失败：%s）" % exc)

    if net["weather"] and wants(message, WEATHER_HINTS):
        place_name = extract_place(message)
        if place_name:
            try:
                live = netdata.live_weather(place_name)
                tools.append("实况天气（%s）" % live.get("provider", ""))
                sources.append({"title": "%s 实时天气" % live["place"]["name"],
                                "url": live["source"]})
                if live.get("stale"):
                    tools.append("使用缓存数据")
            except Exception as exc:  # noqa: BLE001
                tools.append("实况天气（失败：%s）" % str(exc)[:60])

    if net["literature"] and wants(message, LITERATURE_HINTS):
        try:
            wiki = search_wikipedia(message[:40])
            for item in wiki:
                sources.append({"title": item["title"], "url": item["url"]})
            tools.append("百科")
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            pass
        try:
            papers = search_papers(message[:60])
            for item in papers:
                sources.append({"title": item["title"], "url": item["url"]})
            tools.append("论文")
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            pass

    if net["datasource"] and wants(message, DATASOURCE_HINTS):
        catalog = search_catalog(message)
        if catalog:
            tools.append("数据源检索")
            for item in catalog:
                sources.append({"title": item["name"], "url": item["url"]})

    if (net["search"] and not live and not wiki and not papers and not catalog
            and (wants(message, SEARCH_HINTS)
                 or (("?" in message or "？" in message) and not context.get("dataset")))):
        try:
            import search as _search
            search_results = _search.search(message[:80], limit=6)
            tools.append("联网搜索（%s）" % search_results.get("provider_name", ""))
            sources.extend({"title": item["title"], "url": item["url"]}
                           for item in search_results.get("results", [])[:5])
        except Exception as exc:  # noqa: BLE001
            tools.append("联网搜索（失败：%s）" % str(exc)[:60])

    reply = None
    config = llm_config()
    llm_error = ""
    ready, reason = llm_ready()
    if ready:
        system = (
            "你是个人气象工作台的助手，回答要具体、简洁，优先使用给出的本地数据与联网结果。"
            "不确定的信息要说明；涉及实时数据时注明来源链接。"
        )
        payload_text = {
            "本地数据": context,
            "实时天气": live,
            "百科": wiki,
            "论文": papers,
            "数据源": catalog,
            "联网搜索": search_results,
            "导入结果": imported,
            "网址导入": imported_url,
            "当前页面": page,
        }
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": message + "\n\n可用上下文（JSON）：\n" + json.dumps(payload_text, ensure_ascii=False)},
        ]
        try:
            result = call_llm(messages)
            reply = result["content"]
            model_used = result.get("model", "")
        except llm.LlmError as exc:
            llm_error = exc.message
            db.log("WARN", "agent", "调用 AI 失败", "fail", 0, exc.message)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError, RuntimeError) as exc:
            llm_error = str(exc)
            db.log("WARN", "agent", "调用 AI 失败", "fail", 0, str(exc))
    else:
        llm_error = reason

    if not reply:
        offline = True
        reply = compose_offline(message, context, live, papers, wiki, catalog,
                                search_results=search_results,
                                reason=llm_error or "AI 服务不可用")

    if imported:
        note = ("已从 Open-Meteo 拉取「%s」未来 %d 小时的 10m 风温数据，"
                "保存为「%s」并设为当前数据集（可在数据管理、驾驶舱查看）。\n\n"
                % (imported["place"]["name"], imported["hours"], imported["dataset"]["name"]))
        reply = note + reply
    if imported_url:
        note = ("已从网址导入「%s」（%d 行 × %d 列），可在数据管理中设为当前。\n\n"
                % (imported_url["dataset"]["name"],
                   imported_url["dataset"]["rows"], imported_url["dataset"]["cols"]))
        reply = note + reply

    uid = db.current_user_id()
    chat_row = db.query_one(
        "SELECT id FROM chats WHERE user_id = ? ORDER BY created_at LIMIT 1", (uid,))
    if chat_row:
        chat_id = chat_row["id"]
    else:
        chat_id = db.new_id("ch")
        db.execute(
            "INSERT INTO chats(id, user_id, title, created_at, updated_at) VALUES(?,?,?,?,?)",
            (chat_id, uid, "默认对话", db.now(), db.now()),
        )
    db.execute(
        "INSERT INTO messages(id, user_id, chat_id, role, content, sources_json, created_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (db.new_id("msg"), uid, chat_id, "user", message, "[]", db.now_us()),
    )
    db.execute(
        "INSERT INTO messages(id, user_id, chat_id, role, content, sources_json, created_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (db.new_id("msg"), uid, chat_id, "assistant", reply,
         json.dumps(sources, ensure_ascii=False), db.now_us()),
    )
    db.execute("UPDATE chats SET updated_at = ? WHERE id = ? AND user_id = ?",
               (db.now(), chat_id, uid))
    db.log("INFO", "agent", "对话", "ok", 0, "%d 字，工具：%s" % (len(message), ",".join(tools) or "无"))

    return {
        "reply": reply,
        "sources": sources,
        "tools": tools,
        "offline": offline,
        "llm_error": "" if reply and not offline else llm_error,
        "live": live,
        "search": search_results,
        "imported": imported,
        "imported_url": imported_url,
        "chat_id": chat_id,
    }


def history(limit: int = 50):
    rows = db.query(
        "SELECT * FROM messages WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (db.current_user_id(), limit),
    )
    items = []
    for row in reversed(rows):
        data = dict(row)
        try:
            data["sources"] = json.loads(data.get("sources_json") or "[]")
        except json.JSONDecodeError:
            data["sources"] = []
        items.append(data)
    return items