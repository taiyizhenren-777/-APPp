#!/usr/bin/env python3
"""API 路由层。P0 仅实现健康检查、启动上下文、设置、日志、存储统计。"""

from __future__ import annotations

import json
import os
import sqlite3
import re
import threading
import time
import traceback
from urllib.parse import urlencode, urlsplit

import agent
import auth
import backup
import datasets
import db
import generate
import home
import llm
import netdata
import netprobe
import pdfdoc
import notify
import push
import totp
import parsers
import search
import studio
import payload as P
import plans
import keystore

VERSION = "3.3.0"
MAX_UPLOAD = 200 * 1024 * 1024

RUNTIME = {"port": 0}

LOGIN_WINDOW = 300
LOGIN_MAX_FAILURES = 8
LOGIN_BLOCK_SECONDS = 60
_login_failures = {}
_login_blocked_until = {}
_login_lock = threading.Lock()


def _login_key(username: str) -> str:
    return (username or "").strip().lower()


def _login_blocked(key: str) -> bool:
    with _login_lock:
        until = _login_blocked_until.get(key, 0)
        if until and until > time.monotonic():
            return True
        if until:
            _login_blocked_until.pop(key, None)
            _login_failures.pop(key, None)
        return False


def _record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        items = [stamp for stamp in _login_failures.get(key, []) if now - stamp < LOGIN_WINDOW]
        items.append(now)
        _login_failures[key] = items
        if len(items) >= LOGIN_MAX_FAILURES:
            _login_blocked_until[key] = now + LOGIN_BLOCK_SECONDS
            _login_failures.pop(key, None)


def _clear_login_failures(key: str) -> None:
    with _login_lock:
        _login_failures.pop(key, None)
        _login_blocked_until.pop(key, None)

PUBLIC_PATHS = {
    "/api/health",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/me",
    "/api/auth/login/2fa",
}

_headers = threading.local()
_userctx = threading.local()


def reset_user() -> None:
    _userctx.row = None
    db.set_current_user("")


def add_header(name: str, value: str) -> None:
    _headers.items.append((name, value))


def take_headers() -> list:
    return list(getattr(_headers, "items", []))


def current_user():
    return getattr(_userctx, "row", None)


def require_owner():
    user = current_user()
    if not user or user["role"] != "owner":
        raise ApiError(403, "forbidden", "仅管理员可操作")
    return user


def session_cookie(headers) -> str:
    raw = headers.get("Cookie", "") if headers else ""
    for part in raw.split(";"):
        name, _, value = part.strip().partition("=")
        if name == auth.COOKIE_NAME:
            return value
    return ""


def cookie_header(token: str, max_age: int) -> str:
    secure = os.environ.get("COOKIE_SECURE", "0") == "1"
    value = "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d" % (
        auth.COOKIE_NAME, token, max_age)
    if secure:
        value += "; Secure"
    return value

ALLOWED_SETTINGS = {
    "app_name", "llm_backend", "llm_endpoint", "llm_model",
    "net_weather", "net_literature", "net_datasource", "net_search",
    "net_provider", "net_proxy", "search_provider", "qweather_host",
    "backup_keep", "theme", "home_city", "units", "wecom_webhook",
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def ok(data=None) -> dict:
    return {"ok": True, "data": data}


def fail(code: str, message: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def q1(query: dict, name: str, default: str = "") -> str:
    values = query.get(name)
    if not values:
        return default
    return values[0]


def body_json(body: bytes) -> dict:
    if not body:
        return {}
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ApiError(400, "bad_json", "请求体不是合法 JSON")
    if not isinstance(payload, dict):
        raise ApiError(400, "bad_json", "请求体必须是 JSON 对象")
    return payload


def dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


# --------------------------------------------------------------------------
# handlers
# --------------------------------------------------------------------------

def _db_ok() -> bool:
    try:
        return db.query_one("SELECT 1 AS ok") is not None
    except Exception:
        return False


def h_health(match, query, body, headers):
    return 200, ok({
        "name": db.get_setting("app_name", "气象工作台"),
        "version": VERSION,
        "time": db.now(),
        "port": RUNTIME.get("port", 0),
        "db": {"ok": _db_ok()},
    })


def h_register(match, query, body, headers):
    request = body_json(body)
    try:
        user = auth.create_user(str(request.get("username") or ""),
                                str(request.get("password") or ""))
    except auth.AuthError as exc:
        raise ApiError(400, exc.code, exc.message)
    token = auth.create_session(user["id"])
    add_header("Set-Cookie", cookie_header(token, auth.SESSION_DAYS * 86400))
    db.log("INFO", "auth", "注册并登录", "ok", 0, user["username"])
    return 201, ok({"user": user})


def h_login(match, query, body, headers):
    request = body_json(body)
    username = str(request.get("username") or "")
    key = _login_key(username)
    if _login_blocked(key):
        raise ApiError(429, "too_many_attempts", "登录失败次数过多，请 1 分钟后再试")
    try:
        row = auth.authenticate(username, str(request.get("password") or ""))
    except auth.AuthError as exc:
        _record_login_failure(key)
        raise ApiError(401, exc.code, exc.message)
    _clear_login_failures(key)
    db.set_current_user(row["id"])
    if db.get_setting("totp_enabled", "0") == "1":
        challenge = auth.create_challenge(row["id"])
        return 200, ok({"twofa_required": True, "challenge": challenge})
    auth.cleanup_sessions()
    token = auth.create_session(row["id"])
    add_header("Set-Cookie", cookie_header(token, auth.SESSION_DAYS * 86400))
    return 200, ok({"user": auth.public_user(row)})


def h_login_2fa(match, query, body, headers):
    request = body_json(body)
    challenge = str(request.get("challenge") or "")
    code = str(request.get("code") or "").strip()
    key = "2fa:" + challenge[:16]
    if _login_blocked(key):
        raise ApiError(429, "too_many_attempts", "验证码错误次数过多，请重新登录")
    user = auth.consume_challenge(challenge)
    if not user:
        raise ApiError(400, "challenge_expired", "登录会话已过期，请重新登录")
    db.set_current_user(user["id"])
    secret = db.get_setting("totp_secret", "")
    recovery_raw = db.get_setting("totp_recovery", "[]")
    try:
        recovery = json.loads(recovery_raw) if recovery_raw else []
    except ValueError:
        recovery = []
    ok_code = totp.verify(secret, code) if secret else False
    if not ok_code:
        hashed = totp.hash_code(code)
        if hashed in recovery:
            recovery.remove(hashed)
            db.set_setting("totp_recovery", json.dumps(recovery))
            ok_code = True
    if not ok_code:
        _record_login_failure(key)
        raise ApiError(401, "bad_2fa", "验证码不正确")
    _clear_login_failures(key)
    auth.cleanup_sessions()
    token = auth.create_session(user["id"])
    add_header("Set-Cookie", cookie_header(token, auth.SESSION_DAYS * 86400))
    return 200, ok({"user": auth.public_user(user)})


def h_2fa_status(match, query, body, headers):
    return 200, ok({
        "enabled": db.get_setting("totp_enabled", "0") == "1",
        "has_secret": bool(db.get_setting("totp_secret", "")),
    })


def h_2fa_setup(match, query, body, headers):
    user = current_user()
    if db.get_setting("totp_enabled", "0") == "1":
        raise ApiError(400, "already_enabled", "两步验证已开启")
    secret = totp.generate_secret()
    codes = totp.recovery_codes()
    db.set_settings({
        "totp_secret": secret,
        "totp_enabled": "0",
        "totp_recovery": json.dumps([totp.hash_code(code) for code in codes]),
    })
    return 200, ok({
        "secret": secret,
        "otpauth": totp.otpauth_uri(secret, user["username"]),
        "recovery": codes,
    })


def h_2fa_enable(match, query, body, headers):
    request = body_json(body)
    secret = db.get_setting("totp_secret", "")
    if not totp.verify(secret, str(request.get("code") or "")):
        raise ApiError(400, "bad_2fa", "验证码不正确")
    db.set_setting("totp_enabled", "1")
    return 200, ok({"enabled": True})


def h_2fa_disable(match, query, body, headers):
    request = body_json(body)
    secret = db.get_setting("totp_secret", "")
    if db.get_setting("totp_enabled", "0") != "1":
        return 200, ok({"enabled": False})
    if not totp.verify(secret, str(request.get("code") or "")):
        raise ApiError(400, "bad_2fa", "验证码不正确")
    db.set_settings({"totp_enabled": "0", "totp_secret": "", "totp_recovery": "[]"})
    return 200, ok({"enabled": False})


def h_logout(match, query, body, headers):
    token = session_cookie(headers)
    auth.delete_session(token)
    add_header("Set-Cookie", cookie_header("deleted", 0))
    return 200, ok({"logged_out": True})


def h_me(match, query, body, headers):
    user = current_user()
    if not user:
        return 401, fail("unauthorized", "未登录")
    return 200, ok({"user": auth.public_user(user)})


def h_bootstrap(match, query, body, headers):
    settings = db.get_settings()
    dataset = datasets.current()
    dataset_rows = datasets.list_all()
    user = current_user()
    return 200, ok({
        "app": {"name": db.get_setting("app_name", "气象工作台"), "version": VERSION},
        "user": auth.public_user(user) if user else None,
        "settings": settings,
        "current_dataset": row_to_dict(dataset) if dataset else None,
        "datasets": [row_to_dict(r) for r in dataset_rows],
        "counts": {
            "plans_today": plans.counts()["total"],
            "datasets": len(dataset_rows),
            "apps": db.query_one(
                "SELECT COUNT(*) AS n FROM apps WHERE user_id = ?",
                (db.current_user_id(),))["n"],
            "workflows": db.query_one(
                "SELECT COUNT(*) AS n FROM workflows WHERE user_id = ?",
                (db.current_user_id(),))["n"],
        },
        "today": db.today(),
        "backend": db.backend(),
    })


def h_settings_get(match, query, body, headers):
    return 200, ok({"settings": dict(db.get_settings(), app_version=VERSION), "llm": llm_public()})


def llm_public() -> dict:
    settings = db.get_settings()
    provider = settings.get("llm_provider", "deepseek")
    endpoint = settings.get("llm_endpoint", "")
    model = settings.get("llm_model", "")
    has_key = bool(keystore.api_key(settings))
    ready, reason = agent.llm_ready()
    resolved = llm.normalize_endpoint(endpoint, provider)
    network = {
        "weather": settings.get("net_weather", "1") == "1",
        "literature": settings.get("net_literature", "1") == "1",
        "datasource": settings.get("net_datasource", "1") == "1",
        "search": settings.get("net_search", "1") == "1",
    }
    return {
        "backend": settings.get("llm_backend", "custom"),
        "provider": provider,
        "provider_name": llm.provider_of(provider)["name"],
        "providers": [
            {key: item[key] for key in ("id", "name", "base", "model", "key_hint", "needs_key")}
            for item in llm.PROVIDERS
        ],
        "endpoint": endpoint,
        "resolved_endpoint": resolved,
        "model": model,
        "has_key": has_key,
        "masked_key": keystore.mask_key(settings),
        "ready": ready,
        "reason": reason,
        "network": network,
        "network_any": any(network.values()),
    }


def _llm_endpoint(raw):
    text = str(raw or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "https://" + text
    try:
        parsed = urlsplit(text)
        if (parsed.scheme in ("http", "https") and parsed.hostname and parsed.port != 0
                and parsed.username is None and not any(c.isspace() for c in text)):
            return text
    except ValueError:
        pass
    raise ApiError(400, "bad_endpoint", "模型接口地址无效。请填写 HTTP 或 HTTPS 服务地址，密钥请单独填写。")


def h_llm_settings(match, query, body, headers):
    request = body_json(body)
    values = {}
    if "backend" in request:
        backend = str(request.get("backend") or "")
        if backend not in ("custom", "ollama", "off"):
            raise ApiError(400, "bad_backend", "AI 后端只能是 custom / ollama / off")
        values["llm_backend"] = backend
    if "provider" in request:
        provider = str(request.get("provider") or "custom")
        if provider not in llm.PROVIDER_MAP:
            raise ApiError(400, "bad_provider", "未知的服务商：%s" % provider)
        values["llm_provider"] = provider
    if "endpoint" in request:
        values["llm_endpoint"] = _llm_endpoint(request.get("endpoint"))
    if "model" in request:
        model = str(request.get("model") or "").strip()
        if len(model) > 80:
            raise ApiError(400, "bad_model", "模型名过长")
        values["llm_model"] = model
    current = db.get_settings()
    if values:
        if "llm_endpoint" in values or "llm_provider" in values:
            keystore.bind_legacy_key(current)
        db.set_settings(values)
    if "key" in request:
        key = llm.normalize_key(str(request.get("key") or ""))
        if key:
            keystore.save({"api_key": key}, settings=dict(current, **values))
        else:
            keystore.clear()
    db.log("INFO", "settings", "更新 AI 配置", "ok", 0,
           "provider=%s has_key=%s" % (values.get("llm_provider", "-"), bool(keystore.api_key())))
    return 200, ok(llm_public())


def h_llm_test(match, query, body, headers):
    started = time.time()
    try:
        result = agent.call_llm([
            {"role": "system", "content": "只回复 OK"},
            {"role": "user", "content": "测试连接"},
        ], timeout=30)
    except llm.LlmError as exc:
        raise ApiError(400, "llm_test_failed", exc.message)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(400, "llm_test_failed", "连接失败：%s" % exc)
    elapsed = int((time.time() - started) * 1000)
    return 200, ok({
        "ok": True,
        "latency_ms": elapsed,
        "sample": (result.get("content") or "")[:80],
        "url": result.get("url", ""),
        "model": result.get("model", ""),
    })


def h_agent_chat(match, query, body, headers):
    request = body_json(body)
    message = str(request.get("message") or "").strip()
    if not message:
        raise ApiError(400, "empty_message", "请输入内容")
    if len(message) > 2000:
        raise ApiError(400, "too_long", "消息不能超过 2000 字")
    page = str(request.get("page") or "")
    dataset_id = request.get("dataset_id")
    selection = request.get("selection")
    if selection is not None:
        if (not isinstance(selection, dict) or not isinstance(dataset_id, str)
                or type(selection.get("frame")) is not int
                or type(selection.get("height")) not in (int, float)):
            raise ApiError(400, "invalid_selection", "选中观测需要数据集、时次和实际高度")
    try:
        result = agent.chat(message, page=page, dataset_id=dataset_id, selection=selection)
    except ValueError as exc:
        raise ApiError(400, "invalid_selection", str(exc))
    return 200, ok(result)


def h_chat_history(match, query, body, headers):
    try:
        limit = min(max(int(q1(query, "limit", "50") or 50), 1), 200)
    except ValueError:
        limit = 50
    return 200, ok({"items": agent.history(limit)})


def h_settings_put(match, query, body, headers):
    payload = body_json(body)
    values = {}
    for key, value in payload.items():
        if key not in ALLOWED_SETTINGS:
            continue
        text = str(value)
        if key == "llm_endpoint":
            text = _llm_endpoint(text)
        if key in ("net_weather", "net_literature", "net_datasource", "net_search") and text not in ("0", "1"):
            raise ApiError(400, "bad_value", "%s 只能是 0 或 1" % key)
        if key == "backup_keep":
            if not text.isdigit() or not (1 <= int(text) <= 30):
                raise ApiError(400, "bad_value", "备份保留份数需在 1~30 之间")
        values[key] = text
    if not values:
        raise ApiError(400, "nothing_to_update", "没有可更新的设置项")
    if "llm_endpoint" in values:
        keystore.bind_legacy_key(db.get_settings())
    db.set_settings(values)
    db.log("INFO", "settings", "更新设置", "ok", 0, ",".join(sorted(values)))
    return 200, ok({"settings": db.get_settings()})


def h_logs(match, query, body, headers):
    level = q1(query, "level").upper()
    module = q1(query, "module")
    keyword = q1(query, "q")
    try:
        limit = min(max(int(q1(query, "limit", "100") or 100), 1), 500)
        offset = max(int(q1(query, "offset", "0") or 0), 0)
    except ValueError:
        raise ApiError(400, "bad_param", "limit 和 offset 必须是整数")
    where, params = ["user_id = ?"], [db.current_user_id()]
    if level:
        where.append("level = ?")
        params.append(level)
    if module:
        where.append("module = ?")
        params.append(module)
    if keyword:
        where.append("(action LIKE ? OR detail LIKE ?)")
        params.extend(["%%%s%%" % keyword, "%%%s%%" % keyword])
    clause = " WHERE " + " AND ".join(where)
    rows = db.query(
        "SELECT * FROM logs%s ORDER BY id DESC LIMIT ? OFFSET ?" % clause,
        tuple(params) + (limit, offset),
    )
    total = db.query_one("SELECT COUNT(*) AS n FROM logs%s" % clause, tuple(params))["n"]
    return 200, ok({"items": [dict(r) for r in rows], "total": total, "limit": limit, "offset": offset})


def h_storage(match, query, body, headers):
    root = db.data_dir()
    uid = db.current_user_id()
    counts = {}
    for table in ("datasets", "plans", "apps", "workflows", "logs"):
        counts[table] = db.query_one(
            "SELECT COUNT(*) AS n FROM %s WHERE user_id = ?" % table, (uid,))["n"]
    return 200, ok({
        "data_dir": root,
        "total_bytes": dir_size(root),
        "backup_bytes": dir_size(os.path.join(root, "backups")),
        "backend": db.backend(),
        "counts": counts,
    })


def h_datasets(match, query, body, headers):
    rows = datasets.list_all()
    return 200, ok({"items": [row_to_dict(r) for r in rows]})


def row_to_dict(row) -> dict:
    data = dict(row)
    for key in ("mapping_json", "stats_json", "config_json", "dsl_json",
                "sources_json", "link_params"):
        if key in data and isinstance(data[key], str) and data[key]:
            try:
                data[key] = json.loads(data[key])
            except json.JSONDecodeError:
                pass
    return data


def parse_multipart(body: bytes, content_type: str):
    if not content_type or "boundary=" not in content_type:
        raise ApiError(400, "bad_multipart", "缺少上传边界")
    boundary = content_type.split("boundary=", 1)[1].strip().strip('"').encode("utf-8")
    marker = b"--" + boundary
    fields = {}
    files = {}
    for chunk in body.split(marker)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        if chunk.endswith(b"\r\n"):
            chunk = chunk[:-2]
        head, separator, data = chunk.partition(b"\r\n\r\n")
        if not separator:
            continue
        text = head.decode("utf-8", "replace")
        name_match = re.search(r'name="([^"]*)"', text)
        if not name_match:
            continue
        field_name = name_match.group(1)
        file_match = re.search(r'filename="([^"]*)"', text)
        if file_match:
            files[field_name] = (file_match.group(1), data)
        else:
            fields[field_name] = data.decode("utf-8", "replace")
    return fields, files


def h_dataset_preview(match, query, body, headers):
    _fields, files = parse_multipart(body, headers.get("Content-Type", ""))
    if "file" not in files:
        raise ApiError(400, "no_file", "请选择一个文件")
    filename, data = files["file"]
    if not filename:
        raise ApiError(400, "no_file", "文件名为空")
    if len(data) > MAX_UPLOAD:
        raise ApiError(400, "too_large", "文件超过 200MB")
    upload_id, path = datasets.save_upload(filename, data)
    try:
        info = parsers.preview_file(path)
    except parsers.ParseError as exc:
        datasets.delete_upload(upload_id)
        raise ApiError(400, "parse_failed", str(exc))
    info["upload_id"] = upload_id
    return 200, ok(info)


def h_dataset_import(match, query, body, headers):
    request = body_json(body)
    upload_id = str(request.get("upload_id") or "")
    kind = str(request.get("kind") or "")
    mapping = request.get("mapping") or {}
    if kind not in ("dbs_wide", "dbs_long", "dbs_json", "scan", "scan_json", "series"):
        raise ApiError(400, "bad_kind", "请选择数据格式")
    if not isinstance(mapping, dict):
        raise ApiError(400, "bad_mapping", "列映射格式不正确")
    try:
        meta, path = datasets.load_upload(upload_id)
    except KeyError:
        raise ApiError(404, "upload_not_found", "上传文件已失效，请重新上传")
    try:
        parsed = parsers.parse_file(path, kind, mapping)
    except parsers.ParseError as exc:
        raise ApiError(400, "parse_failed", str(exc))
    stem = os.path.splitext(meta.get("filename", "数据集"))[0]
    name = str(request.get("name") or stem)
    row = datasets.save_dataset(parsed, name=name, origin="import", layout=kind,
                                source_file=path, mapping=mapping)
    datasets.delete_upload(upload_id)
    db.log("INFO", "datasets", "导入数据集", "ok", 0,
           "%s（%s，%d 行）" % (row["name"], kind, row["rows"]))
    return 201, ok(row_to_dict(row))


def h_dataset_detail(match, query, body, headers):
    dataset_id = match.group(1)
    row = datasets.get(dataset_id)
    if not row:
        raise ApiError(404, "not_found", "数据集不存在")
    data = row_to_dict(row)
    try:
        payload_data = datasets.load_payload(dataset_id)
        data["metrics"] = list((payload_data.get("metrics") or {}).keys())
        data["series"] = list((payload_data.get("series") or {}).keys())
        data["layout"] = payload_data.get("layout", data.get("layout", ""))
        data["step_sec"] = payload_data.get("step_sec", data["step_sec"])
    except (OSError, ValueError):
        data["metrics"] = []
        data["series"] = []
    return 200, ok(data)


def h_dataset_bundle(match, query, body, headers):
    dataset_id = match.group(1)
    row = datasets.get(dataset_id)
    if not row:
        raise ApiError(404, "not_found", "数据集不存在")
    try:
        payload_data = datasets.load_payload(dataset_id)
    except (OSError, ValueError):
        raise ApiError(410, "payload_missing", "数据集文件缺失，请删除后重新导入")
    stats = payload_data.pop("stats", {})
    if payload_data.get("kind") == "dbs":
        payload_data.setdefault("step_sec", stats.get("step_sec", 0))
    return 200, ok(payload_data)


def h_dataset_grid(match, query, body, headers):
    dataset_id = match.group(1)
    row = datasets.get(dataset_id)
    if not row:
        raise ApiError(404, "not_found", "数据集不存在")
    try:
        payload_data = datasets.load_payload(dataset_id)
    except (OSError, ValueError):
        raise ApiError(410, "payload_missing", "数据集文件缺失，请删除后重新导入")
    metric = q1(query, "metric") or P.primary_metric(payload_data)
    kind = payload_data.get("kind")
    if kind == "scan":
        return 200, ok({
            "kind": "scan",
            "metric": metric,
            "pitch": payload_data.get("pitch", 0),
            "time": payload_data.get("time", ""),
            "azimuths": payload_data.get("azimuths", []),
            "gates": payload_data.get("gates", []),
            "values": (payload_data.get("metrics") or {}).get(metric, []),
        })
    if kind == "series":
        return 200, ok({
            "kind": "series",
            "metric": metric,
            "times": payload_data.get("times", []),
            "series": payload_data.get("series", {}),
        })
    return 200, ok({
        "kind": "dbs",
        "metric": metric,
        "times": payload_data.get("times", []),
        "heights": payload_data.get("heights", []),
        "values": (payload_data.get("metrics") or {}).get(metric, []),
        "series": payload_data.get("series", {}),
        "obtainRates": payload_data.get("obtainRates", []),
    })


def h_dataset_current(match, query, body, headers):
    try:
        row = datasets.set_current(match.group(1))
    except KeyError:
        raise ApiError(404, "not_found", "数据集不存在")
    return 200, ok(row_to_dict(row))


def h_dataset_patch(match, query, body, headers):
    request = body_json(body)
    try:
        row = datasets.rename(match.group(1), str(request.get("name") or ""))
    except KeyError:
        raise ApiError(404, "not_found", "数据集不存在")
    except ValueError as exc:
        raise ApiError(400, "bad_name", str(exc))
    return 200, ok(row_to_dict(row))


def h_dataset_delete(match, query, body, headers):
    dataset_id = match.group(1)
    try:
        datasets.delete(dataset_id)
    except KeyError:
        raise ApiError(404, "not_found", "数据集不存在")
    return 200, ok({"deleted": dataset_id})


def h_restore_builtin(match, query, body, headers):
    added = datasets.restore_builtin()
    return 200, ok({"added": added})


def h_import_url(match, query, body, headers):
    if db.get_settings()["net_datasource"] != "1":
        raise ApiError(400, "net_off", "联网开关已关闭")
    request = body_json(body)
    url = str(request.get("url") or "").strip()
    if not url:
        raise ApiError(400, "no_url", "请填写网址")
    try:
        result = netdata.import_from_url(url, request.get("name"))
    except netdata.NetError as exc:
        raise ApiError(400, "import_failed", str(exc))
    return 201, ok(result)


def h_import_city(match, query, body, headers):
    if db.get_settings()["net_weather"] != "1":
        raise ApiError(400, "net_off", "联网开关已关闭")
    request = body_json(body)
    city = str(request.get("city") or db.get_setting("home_city", "青岛")).strip()
    try:
        result = netdata.import_city_weather(city)
    except netdata.NetError as exc:
        raise ApiError(400, "import_failed", str(exc))
    return 201, ok(result)


def h_live_weather(match, query, body, headers):
    if db.get_settings()["net_weather"] != "1":
        return 200, ok({"enabled": False, "reason": "联网开关已关闭"})
    city = q1(query, "city") or db.get_setting("home_city", "青岛")
    force = q1(query, "force") == "1"
    provider = q1(query, "provider") or None
    try:
        data = netdata.live_weather(city, force=force, provider=provider)
    except netdata.NetError as exc:
        raise ApiError(502, "weather_failed", str(exc))
    return 200, ok({"enabled": True, "weather": data})


def h_net_status(match, query, body, headers):
    return 200, ok(netdata.status())


def h_net_probe(match, query, body, headers):
    try:
        timeout = min(max(float(q1(query, "timeout", "8") or 8), 3), 20)
    except ValueError:
        raise ApiError(400, "bad_param", "timeout 必须是数字")
    return 200, ok(netprobe.probe_all(proxy=netdata._proxy(), timeout=timeout,
                                      qweather_key=keystore.qweather_key()))


def h_net_settings(match, query, body, headers):
    request = body_json(body)
    values = {}
    if "provider" in request:
        provider = str(request.get("provider") or "auto")
        if provider != "auto" and provider not in netdata.PROVIDER_MAP:
            raise ApiError(400, "bad_provider", "未知的数据源：%s" % provider)
        values["net_provider"] = provider
    if "search_provider" in request:
        sp = str(request.get("search_provider") or "auto")
        if sp != "auto" and sp not in search.PROVIDER_MAP:
            raise ApiError(400, "bad_search_provider", "未知的搜索服务商：%s" % sp)
        values["search_provider"] = sp
    if "proxy" in request:
        proxy = str(request.get("proxy") or "").strip()
        if proxy and not proxy.lower().startswith(("http://", "https://")):
            raise ApiError(400, "bad_proxy", "代理地址要以 http:// 或 https:// 开头（暂不支持 SOCKS）")
        values["net_proxy"] = proxy
    if "qweather_host" in request:
        values["qweather_host"] = str(request.get("qweather_host") or "").strip()
    if values:
        db.set_settings(values)
    if "qweather_key" in request:
        key = str(request.get("qweather_key") or "").strip()
        if key:
            keystore.save({"qweather_key": key})
        else:
            keystore.clear_qweather()
    return 200, ok(netdata.status())


def h_search(match, query, body, headers):
    if db.get_settings()["net_search"] != "1":
        return 200, ok({"enabled": False, "reason": "联网搜索已关闭", "query": q1(query, "q") or ""})
    text = q1(query, "q") or q1(query, "query") or ""
    provider = q1(query, "provider") or None
    limit = q1(query, "limit") or "10"
    try:
        data = search.search(text, provider=provider, limit=int(limit), force=q1(query, "force") == "1")
    except search.SearchError as exc:
        raise ApiError(502, "search_failed", str(exc))
    except ValueError:
        raise ApiError(400, "bad_limit", "limit 必须是数字")
    return 200, ok(dict(data, enabled=True))


def h_search_providers(match, query, body, headers):
    return 200, ok(search.status())


def h_search_import(match, query, body, headers):
    if db.get_settings()["net_search"] != "1":
        raise ApiError(400, "net_off", "联网搜索已关闭")
    request = body_json(body)
    url = str(request.get("url") or "").strip()
    if not url:
        raise ApiError(400, "empty_url", "缺少网址")
    try:
        result = netdata.import_from_url(url, name=str(request.get("name") or "").strip() or None)
    except netdata.NetError as exc:
        raise ApiError(400, "import_failed", str(exc))
    return 201, ok(result)


def h_docs_extract(match, query, body, headers):
    _fields, files = parse_multipart(body, headers.get("Content-Type", ""))
    if "file" not in files:
        raise ApiError(400, "no_file", "请选择一个 PDF 文件")
    filename, data = files["file"]
    if not (filename or "").lower().endswith(".pdf"):
        raise ApiError(400, "bad_file", "只支持 PDF 文件")
    if len(data) > 20 * 1024 * 1024:
        raise ApiError(400, "too_large", "PDF 不能超过 20MB")
    upload_id, path = datasets.save_upload(filename, data)
    try:
        result = pdfdoc.extract_text(path)
    except pdfdoc.PdfError as exc:
        raise ApiError(400, "pdf_failed", str(exc))
    finally:
        datasets.delete_upload(upload_id)
    return 200, ok(dict(result, filename=filename))


def h_notify_test(match, query, body, headers):
    request = body_json(body)
    webhook = str(request.get("webhook") or db.get_setting("wecom_webhook", "")).strip()
    text = str(request.get("text") or "气象工作台：企业微信告警测试成功。")
    try:
        result = notify.send_wecom(webhook, text)
    except notify.NotifyError as exc:
        raise ApiError(400, "notify_failed", str(exc))
    if request.get("save"):
        db.set_setting("wecom_webhook", webhook)
    return 200, ok({"sent": True, "result": result})


def h_push_key(match, query, body, headers):
    try:
        key = push.public_key()
    except push.PushError as exc:
        raise ApiError(400, "push_unavailable", str(exc))
    return 200, ok({"publicKey": key})


def h_push_subscribe(match, query, body, headers):
    request = body_json(body)
    subscription = request.get("subscription")
    if not isinstance(subscription, dict):
        raise ApiError(400, "bad_subscription", "推送订阅格式不正确")
    try:
        push.subscribe(subscription)
    except push.PushError as exc:
        raise ApiError(400, "bad_subscription", str(exc))
    return 200, ok({"subscribed": True})


def h_push_unsubscribe(match, query, body, headers):
    push.unsubscribe()
    return 200, ok({"subscribed": False})


def h_push_test(match, query, body, headers):
    request = body_json(body)
    try:
        result = push.send({
            "title": request.get("title") or "气象工作台",
            "body": request.get("body") or "这是一条测试推送。",
            "url": "/#/home",
        })
    except push.PushError as exc:
        raise ApiError(400, "push_failed", str(exc))
    return 200, ok(result)


def h_online_sources(match, query, body, headers):
    return 200, ok({"items": netdata.sources()})


def h_home(match, query, body, headers):
    return 200, ok(home.build_home())


def h_plans_list(match, query, body, headers):
    return 200, ok(plans.list_for(q1(query, "date") or None))


def h_plan_create(match, query, body, headers):
    request = body_json(body)
    try:
        row = plans.create(request)
    except ValueError as exc:
        raise ApiError(400, "bad_plan", str(exc))
    return 201, ok(row)


def h_plan_update(match, query, body, headers):
    request = body_json(body)
    try:
        row = plans.update(match.group(1), request)
    except KeyError:
        raise ApiError(404, "not_found", "计划不存在")
    except ValueError as exc:
        raise ApiError(400, "bad_plan", str(exc))
    return 200, ok(row)


def h_plan_delete(match, query, body, headers):
    try:
        plans.delete(match.group(1))
    except KeyError:
        raise ApiError(404, "not_found", "计划不存在")
    return 200, ok({"deleted": match.group(1)})


def h_plan_rollover(match, query, body, headers):
    try:
        row = plans.rollover(match.group(1))
    except KeyError:
        raise ApiError(404, "not_found", "计划不存在")
    return 200, ok(row)


def h_components(match, query, body, headers):
    result = {"items": generate.load_components()}
    if q1(query, "saved") == "1":
        result["saved"] = generate.saved_metrics()
    return 200, ok(result)


def h_generate_meta(match, query, body, headers):
    return 200, ok({
        "presets": generate.PRESETS,
        "wizards": generate.WIZARDS,
        "steps": generate.STEPS,
    })


def h_studio_compile(match, query, body, headers):
    request = body_json(body)
    dataset_id = request.get("dataset_id")
    row = datasets.get(dataset_id) if isinstance(dataset_id, str) else None
    if not row:
        raise ApiError(404, "not_found", "请选择自己账号下的廓线数据集。")
    try:
        bundle = datasets.load_payload(row["id"])
    except (OSError, ValueError) as exc:
        raise ApiError(422, "dataset_unavailable", "数据文件无法读取，请重新导入。") from exc
    try:
        if "parameters" in request:
            result = studio.retune(bundle, request.get("previous"), request["parameters"])
        else:
            result = studio.compile_app(request.get("prompt"), bundle, request.get("previous"),
                                        local_only=request.get("local_only") is True)
    except studio.CompileError as exc:
        raise ApiError(422, exc.code, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(422, "invalid_binding", str(exc)) from exc
    binding = json.dumps(result["spec"], ensure_ascii=False, separators=(",", ":"))
    return 200, ok(dict(result, dataset_id=row["id"], dataset_name=row["name"],
                        module_url="/api/studio/module.js?" + urlencode({"spec": binding})))


def h_studio_module(match, query, body, headers):
    # Rebuild exclusively from validated fields and the parsed arithmetic tree. A saved
    # module URL remains runnable across restarts without any server-side program cache.
    try:
        spec = json.loads(q1(query, "spec", ""))
        studio.validate_spec(spec)
        if spec["metric"] == "formula":
            spec["expression"] = studio.parse_formula(spec["formula"])
            spec["formula"] = studio.formula_text(spec["expression"])
        source = studio.emit_source(spec).replace(studio.IMPORT, 'import { analyze } from "/js/studio-engine.js";', 1)
    except (KeyError, ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise ApiError(422, "invalid_binding", "应用模块的指标绑定无效。") from exc
    return 200, (source.encode("utf-8"), "text/javascript; charset=utf-8")


def h_generate(match, query, body, headers):
    request = body_json(body)
    try:
        app = generate.build_app(
            preset_id=request.get("preset_id"),
            wizard_id=request.get("wizard_id"),
            prompt=request.get("prompt"),
            dataset_id=request.get("dataset_id"),
            strict=True,
        )
    except generate.UnsupportedTemplate as exc:
        raise ApiError(400, "studio_required", str(exc))
    except ValueError as exc:
        raise ApiError(400, "generate_failed", str(exc))
    return 200, ok({"app": app, "steps": generate.describe_steps(app)})


def h_apps_list(match, query, body, headers):
    rows = db.query("SELECT * FROM apps WHERE user_id = ? ORDER BY created_at DESC",
                    (db.current_user_id(),))
    return 200, ok({"items": [row_to_dict(row) for row in rows]})


def h_apps_create(match, query, body, headers):
    request = body_json(body)
    app = request.get("app") if isinstance(request.get("app"), dict) else request
    if not isinstance(app, dict) or not app.get("components"):
        raise ApiError(400, "bad_app", "应用配置不完整")
    saved = generate.save_app(app, request.get("name"))
    return 201, ok(saved)


def h_apps_delete(match, query, body, headers):
    app_id = match.group(1)
    row = db.query_one("SELECT id FROM apps WHERE id = ? AND user_id = ?",
                       (app_id, db.current_user_id()))
    if not row:
        raise ApiError(404, "not_found", "应用不存在")
    db.execute("DELETE FROM apps WHERE id = ? AND user_id = ?",
               (app_id, db.current_user_id()))
    return 200, ok({"deleted": app_id})


def h_workflows_list(match, query, body, headers):
    rows = db.query("SELECT * FROM workflows WHERE user_id = ? ORDER BY created_at DESC",
                    (db.current_user_id(),))
    return 200, ok({"items": [row_to_dict(row) for row in rows]})


def h_workflows_create(match, query, body, headers):
    request = body_json(body)
    name = str(request.get("name") or "未命名工作流")
    dsl = request.get("dsl")
    if not isinstance(dsl, dict):
        raise ApiError(400, "bad_dsl", "工作流 DSL 格式不正确")
    try:
        saved = generate.save_workflow(name, dsl)
    except ValueError as exc:
        raise ApiError(400, "bad_workflow", str(exc))
    return 201, ok(saved)


def h_workflow_delete(match, query, body, headers):
    workflow_id = match.group(1)
    row = db.query_one("SELECT id FROM workflows WHERE id = ? AND user_id = ?",
                       (workflow_id, db.current_user_id()))
    if not row:
        raise ApiError(404, "not_found", "工作流不存在")
    db.execute("DELETE FROM workflows WHERE id = ? AND user_id = ?",
               (workflow_id, db.current_user_id()))
    return 200, ok({"deleted": workflow_id})


def h_workflow_validate(match, query, body, headers):
    dsl = body_json(body).get("dsl")
    if not isinstance(dsl, dict):
        raise ApiError(400, "bad_dsl", "工作流 DSL 格式不正确")
    try:
        order = generate.validate_workflow(dsl)
    except ValueError as exc:
        raise ApiError(400, "bad_workflow", str(exc))
    return 200, ok({"order": order})


def h_workflow_run(match, query, body, headers):
    request = body_json(body)
    dsl = request.get("dsl")
    if not isinstance(dsl, dict):
        raise ApiError(400, "bad_dsl", "工作流 DSL 格式不正确")
    try:
        result = generate.run_workflow(dsl, request.get("dataset_id"))
    except ValueError as exc:
        raise ApiError(400, "run_failed", str(exc))
    return 200, ok(result)


def h_logs_export(match, query, body, headers):
    rows = db.query("SELECT * FROM logs WHERE user_id = ? ORDER BY id DESC LIMIT 10000",
                    (db.current_user_id(),))
    header = "时间,级别,模块,动作,结果,耗时ms,详情\r\n"
    lines = [header]
    for row in reversed(rows):
        cells = [row["ts"], row["level"], row["module"], row["action"],
                 row["result"], str(row["duration_ms"]), row["detail"] or ""]
        escaped = []
        for cell in cells:
            text = str(cell)
            if any(char in text for char in '",\r\n'):
                text = '"' + text.replace('"', '""') + '"'
            escaped.append(text)
        lines.append(",".join(escaped) + "\r\n")
    data = ("\ufeff" + "".join(lines)).encode("utf-8")
    return 200, (data, "text/csv; charset=utf-8")


def h_logs_clear(match, query, body, headers):
    db.execute("DELETE FROM logs WHERE user_id = ?", (db.current_user_id(),))
    return 200, ok({"cleared": True})


def ensure_local_backup() -> None:
    require_owner()
    if db.backend() == "postgres":
        raise ApiError(400, "backup_unsupported", "云模式请使用数据库级备份（pg_dump）")


def h_backup_create(match, query, body, headers):
    ensure_local_backup()
    result = backup.create_backup("manual")
    return 201, ok(result)


def h_backups_list(match, query, body, headers):
    user = current_user()
    if not user or user["role"] != "owner":
        return 200, ok({"items": [], "cloud": db.backend() == "postgres", "owner": False})
    if db.backend() == "postgres":
        return 200, ok({"items": [], "cloud": True, "owner": True,
                        "note": "云模式请使用 pg_dump 备份数据库"})
    return 200, ok({"items": backup.list_backups(), "cloud": False, "owner": True})


def h_backup_delete(match, query, body, headers):
    ensure_local_backup()
    name = match.group(1)
    try:
        backup.delete_backup(name)
    except KeyError:
        raise ApiError(404, "not_found", "备份不存在")
    except ValueError as exc:
        raise ApiError(400, "bad_name", str(exc))
    return 200, ok({"deleted": name})


def h_backup_download(match, query, body, headers):
    ensure_local_backup()
    name = match.group(1)
    if "/" in name or "\\" in name or not name.endswith(".zip"):
        raise ApiError(400, "bad_name", "备份文件名不合法")
    path = os.path.join(backup.backup_dir(), name)
    if not os.path.isfile(path):
        raise ApiError(404, "not_found", "备份不存在")
    add_header("Content-Disposition", 'attachment; filename="%s"' % name)
    return 200, (path, "application/zip", True)


def h_restore(match, query, body, headers):
    ensure_local_backup()
    request = body_json(body)
    name = str(request.get("name") or "")
    try:
        result = backup.restore_backup(name)
    except KeyError:
        raise ApiError(404, "not_found", "备份不存在")
    except ValueError as exc:
        raise ApiError(400, "restore_failed", str(exc))
    return 200, ok(result)


ROUTES = [
    ("POST", re.compile(r"/api/auth/register"), h_register),
    ("POST", re.compile(r"/api/auth/login"), h_login),
    ("POST", re.compile(r"/api/auth/login/2fa"), h_login_2fa),
    ("GET", re.compile(r"/api/auth/2fa"), h_2fa_status),
    ("POST", re.compile(r"/api/auth/2fa/setup"), h_2fa_setup),
    ("POST", re.compile(r"/api/auth/2fa/enable"), h_2fa_enable),
    ("POST", re.compile(r"/api/auth/2fa/disable"), h_2fa_disable),
    ("POST", re.compile(r"/api/auth/logout"), h_logout),
    ("GET", re.compile(r"/api/auth/me"), h_me),
    ("GET", re.compile(r"/api/health"), h_health),
    ("GET", re.compile(r"/api/bootstrap"), h_bootstrap),
    ("GET", re.compile(r"/api/settings"), h_settings_get),
    ("PUT", re.compile(r"/api/settings"), h_settings_put),
    ("GET", re.compile(r"/api/logs"), h_logs),
    ("GET", re.compile(r"/api/storage"), h_storage),
    ("POST", re.compile(r"/api/datasets/preview"), h_dataset_preview),
    ("POST", re.compile(r"/api/datasets/import"), h_dataset_import),
    ("POST", re.compile(r"/api/datasets/restore-builtin"), h_restore_builtin),
    ("POST", re.compile(r"/api/datasets/import-url"), h_import_url),
    ("POST", re.compile(r"/api/datasets/import-city"), h_import_city),
    ("GET", re.compile(r"/api/live/weather"), h_live_weather),
    ("GET", re.compile(r"/api/search"), h_search),
    ("GET", re.compile(r"/api/search/providers"), h_search_providers),
    ("POST", re.compile(r"/api/search/import"), h_search_import),
    ("POST", re.compile(r"/api/docs/extract"), h_docs_extract),
    ("POST", re.compile(r"/api/notify/test"), h_notify_test),
    ("GET", re.compile(r"/api/push/key"), h_push_key),
    ("POST", re.compile(r"/api/push/subscribe"), h_push_subscribe),
    ("POST", re.compile(r"/api/push/unsubscribe"), h_push_unsubscribe),
    ("POST", re.compile(r"/api/push/test"), h_push_test),
    ("GET", re.compile(r"/api/net/status"), h_net_status),
    ("GET", re.compile(r"/api/net/probe"), h_net_probe),
    ("PUT", re.compile(r"/api/net/settings"), h_net_settings),
    ("GET", re.compile(r"/api/online/sources"), h_online_sources),
    ("GET", re.compile(r"/api/datasets/([A-Za-z0-9_]+)/grid"), h_dataset_grid),
    ("GET", re.compile(r"/api/datasets/([A-Za-z0-9_]+)/bundle"), h_dataset_bundle),
    ("POST", re.compile(r"/api/datasets/([A-Za-z0-9_]+)/current"), h_dataset_current),
    ("GET", re.compile(r"/api/datasets/([A-Za-z0-9_]+)"), h_dataset_detail),
    ("PATCH", re.compile(r"/api/datasets/([A-Za-z0-9_]+)"), h_dataset_patch),
    ("DELETE", re.compile(r"/api/datasets/([A-Za-z0-9_]+)"), h_dataset_delete),
    ("GET", re.compile(r"/api/datasets"), h_datasets),
    ("GET", re.compile(r"/api/home"), h_home),
    ("GET", re.compile(r"/api/plans"), h_plans_list),
    ("POST", re.compile(r"/api/plans"), h_plan_create),
    ("PATCH", re.compile(r"/api/plans/([A-Za-z0-9_]+)"), h_plan_update),
    ("DELETE", re.compile(r"/api/plans/([A-Za-z0-9_]+)"), h_plan_delete),
    ("POST", re.compile(r"/api/plans/([A-Za-z0-9_]+)/rollover"), h_plan_rollover),
    ("PUT", re.compile(r"/api/settings/llm"), h_llm_settings),
    ("POST", re.compile(r"/api/settings/test-llm"), h_llm_test),
    ("POST", re.compile(r"/api/agent/chat"), h_agent_chat),
    ("GET", re.compile(r"/api/chat/history"), h_chat_history),
    ("GET", re.compile(r"/api/components"), h_components),
    ("GET", re.compile(r"/api/generate/meta"), h_generate_meta),
    ("POST", re.compile(r"/api/studio/compile"), h_studio_compile),
    ("GET", re.compile(r"/api/studio/module\.js"), h_studio_module),
    ("POST", re.compile(r"/api/generate"), h_generate),
    ("GET", re.compile(r"/api/apps"), h_apps_list),
    ("POST", re.compile(r"/api/apps"), h_apps_create),
    ("DELETE", re.compile(r"/api/apps/([A-Za-z0-9_]+)"), h_apps_delete),
    ("GET", re.compile(r"/api/workflows"), h_workflows_list),
    ("POST", re.compile(r"/api/workflows"), h_workflows_create),
    ("DELETE", re.compile(r"/api/workflows/([A-Za-z0-9_]+)"), h_workflow_delete),
    ("POST", re.compile(r"/api/workflows/validate"), h_workflow_validate),
    ("POST", re.compile(r"/api/workflows/run"), h_workflow_run),
    ("DELETE", re.compile(r"/api/logs"), h_logs_clear),
    ("GET", re.compile(r"/api/logs/export"), h_logs_export),
    ("POST", re.compile(r"/api/backup"), h_backup_create),
    ("GET", re.compile(r"/api/backups"), h_backups_list),
    ("GET", re.compile(r"/api/backups/([A-Za-z0-9_\-.]+)/download"), h_backup_download),
    ("DELETE", re.compile(r"/api/backups/([A-Za-z0-9_\-.]+)"), h_backup_delete),
    ("POST", re.compile(r"/api/restore"), h_restore),
]


@db.request_scope()
def handle(method: str, path: str, query: dict, body: bytes, headers) -> tuple[int, dict]:
    _headers.items = []
    reset_user()
    try:
        user = auth.session_user(session_cookie(headers))
        _userctx.row = user
        db.set_current_user(user["id"] if user else "")
        if path not in PUBLIC_PATHS and not user:
            return 401, fail("unauthorized", "请先登录")
        for route_method, pattern, handler in ROUTES:
            if route_method != method:
                continue
            match = pattern.fullmatch(path)
            if match:
                try:
                    db.ensure_ready()
                except Exception as exc:  # noqa: BLE001
                    db.log("ERROR", "db", "数据库不可用", "fail", 0, str(exc))
                    return 503, fail("db_unavailable", "数据库不可用")
                try:
                    return handler(match, query, body, headers)
                except sqlite3.OperationalError as exc:
                    if "no such table" not in str(exc).lower():
                        raise
                    db.ensure_ready(force=True)
                    return 503, fail("db_healing", "数据库刚完成初始化，请重试一次")
        return 404, fail("not_found", "接口不存在：%s" % path)
    except ApiError as exc:
        return exc.status, fail(exc.code, exc.message)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        try:
            db.log("ERROR", "api", "处理请求", "fail", 0, "%s %s: %r" % (method, path, exc))
        except Exception:
            pass
        return 500, fail("internal", "服务器内部错误")
    finally:
        reset_user()
