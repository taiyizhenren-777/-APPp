"""按用户保存 AI 服务密钥（不进备份、不进日志）。"""

from __future__ import annotations

import json
import os
import threading

import db

_lock = threading.Lock()


def _path() -> str:
    return os.path.join(db.data_dir(), "secrets.json")


def _read() -> dict:
    path = _path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _users(data: dict) -> dict:
    users = data.get("users")
    if not isinstance(users, dict):
        users = {}
    if data.get("api_key"):
        users.setdefault("local", {})["api_key"] = data["api_key"]
    return users


def _uid() -> str:
    return db.current_user_id() or "local"


def _write(data: dict) -> None:
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, _path())
    try:
        os.chmod(_path(), 0o600)
    except OSError:
        pass


def save(values: dict) -> None:
    with _lock:
        data = _read()
        users = _users(data)
        users.setdefault(_uid(), {}).update(values)
        data["users"] = users
        data.pop("api_key", None)
        _write(data)


def clear() -> None:
    with _lock:
        data = _read()
        users = _users(data)
        users.pop(_uid(), None)
        data["users"] = users
        data.pop("api_key", None)
        _write(data)


def api_key() -> str:
    return str(_users(_read()).get(_uid(), {}).get("api_key") or "")


def mask_key() -> str:
    key = api_key()
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return key[:4] + "****" + key[-4:]

def qweather_key() -> str:
    return str(_users(_read()).get(_uid(), {}).get("qweather_key") or "")


def mask_qweather() -> str:
    key = qweather_key()
    return key[:3] + "****" + key[-3:] if len(key) > 8 else ("****" if key else "")


def clear_qweather() -> None:
    with _lock:
        data = _read(); users = _users(data); entry = users.get(_uid()) or {}
        entry.pop("qweather_key", None)
        if entry: users[_uid()] = entry
        else: users.pop(_uid(), None)
        data["users"] = users; _write(data)


def claim_local(user_id: str) -> None:
    if not user_id or user_id == "local": return
    with _lock:
        data = _read(); users = _users(data); legacy = users.pop("local", None)
        if legacy:
            target = users.setdefault(user_id, {})
            for key, value in legacy.items(): target.setdefault(key, value)
        data["users"] = users; data.pop("api_key", None); _write(data)
