"""今日计划：增删改查、逾期、顺延（按用户隔离）。"""

from __future__ import annotations

import json
import re

import db

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK_PAGES = {
    "", "/home", "/plan", "/cockpit", "/bizapp", "/datasets", "/generate",
    "/components", "/workflow", "/preview", "/logs", "/settings", "/net", "/search",
}


def _row(row) -> dict:
    data = dict(row)
    try:
        data["link_params"] = json.loads(data.get("link_params") or "{}")
    except (TypeError, json.JSONDecodeError):
        data["link_params"] = {}
    return data


def _check_date(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return db.today()
    if not DATE_RE.match(value):
        raise ValueError("日期格式应为 YYYY-MM-DD")
    return value


def _check_title(value: str) -> str:
    title = (value or "").strip()
    if not title:
        raise ValueError("标题不能为空")
    if len(title) > 50:
        raise ValueError("标题不能超过 50 个字")
    return title


def list_for(day: str | None = None) -> dict:
    day = _check_date(day or db.today())
    uid = db.current_user_id()
    rows = db.query(
        "SELECT * FROM plans WHERE user_id = ? AND plan_date = ? "
        "ORDER BY CASE status WHEN 'todo' THEN 0 ELSE 1 END, sort ASC, created_at ASC",
        (uid, day),
    )
    overdue_rows = db.query(
        "SELECT * FROM plans WHERE user_id = ? AND status = 'todo' AND plan_date < ? "
        "ORDER BY plan_date DESC, created_at ASC",
        (uid, day),
    )
    items = [_row(row) for row in rows]
    overdue = [_row(row) for row in overdue_rows]
    done = sum(1 for item in items if item["status"] == "done")
    return {
        "date": day,
        "items": items,
        "overdue": overdue,
        "total": len(items),
        "done": done,
        "progress": round(done / len(items), 3) if items else 0.0,
    }


def create(payload: dict) -> dict:
    title = _check_title(payload.get("title"))
    day = _check_date(payload.get("plan_date") or db.today())
    note = str(payload.get("note") or "")[:500]
    link_page = str(payload.get("link_page") or "")
    if link_page not in LINK_PAGES:
        raise ValueError("关联入口不合法")
    params = payload.get("link_params") or {}
    if not isinstance(params, dict):
        raise ValueError("关联参数必须是对象")
    uid = db.current_user_id()
    row = db.query_one(
        "SELECT COALESCE(MAX(sort), 0) AS m FROM plans WHERE user_id = ? AND plan_date = ?",
        (uid, day),
    )
    plan_id = db.new_id("pl")
    stamp = db.now()
    db.execute(
        "INSERT INTO plans(id, user_id, title, note, plan_date, status, link_page, link_params,"
        " sort, created_at, completed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (plan_id, uid, title, note, day, "todo", link_page,
         json.dumps(params, ensure_ascii=False), (row["m"] if row else 0) + 1, stamp, ""),
    )
    db.log("INFO", "plans", "新增计划", "ok", 0, title)
    return _row(db.query_one(
        "SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid)))


def update(plan_id: str, payload: dict) -> dict:
    uid = db.current_user_id()
    row = db.query_one("SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid))
    if not row:
        raise KeyError(plan_id)
    fields = {}
    if "title" in payload:
        fields["title"] = _check_title(payload.get("title"))
    if "note" in payload:
        fields["note"] = str(payload.get("note") or "")[:500]
    if "plan_date" in payload:
        fields["plan_date"] = _check_date(payload.get("plan_date"))
    if "status" in payload:
        status = str(payload.get("status") or "")
        if status not in ("todo", "done"):
            raise ValueError("状态只能是 todo 或 done")
        fields["status"] = status
        fields["completed_at"] = db.now() if status == "done" else ""
    if "link_page" in payload:
        page = str(payload.get("link_page") or "")
        if page not in LINK_PAGES:
            raise ValueError("关联入口不合法")
        fields["link_page"] = page
    if "link_params" in payload:
        params = payload.get("link_params") or {}
        if not isinstance(params, dict):
            raise ValueError("关联参数必须是对象")
        fields["link_params"] = json.dumps(params, ensure_ascii=False)
    if not fields:
        return _row(row)
    assignments = ", ".join("%s = ?" % key for key in fields)
    db.execute("UPDATE plans SET %s WHERE id = ? AND user_id = ?" % assignments,
               tuple(fields.values()) + (plan_id, uid))
    return _row(db.query_one(
        "SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid)))


def delete(plan_id: str) -> None:
    uid = db.current_user_id()
    row = db.query_one("SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid))
    if not row:
        raise KeyError(plan_id)
    db.execute("DELETE FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid))
    db.log("INFO", "plans", "删除计划", "ok", 0, row["title"])


def rollover(plan_id: str) -> dict:
    uid = db.current_user_id()
    row = db.query_one("SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid))
    if not row:
        raise KeyError(plan_id)
    db.execute(
        "UPDATE plans SET plan_date = ?, status = 'todo', completed_at = '' "
        "WHERE id = ? AND user_id = ?", (db.today(), plan_id, uid))
    db.log("INFO", "plans", "顺延计划", "ok", 0, row["title"])
    return _row(db.query_one(
        "SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, uid)))


def summary(day: str | None = None) -> dict:
    data = list_for(day)
    data["overdue_count"] = len(data["overdue"])
    data["items"] = data["items"][:6]
    data["overdue"] = data["overdue"][:3]
    return data


def counts(day: str | None = None) -> dict:
    day = day or db.today()
    uid = db.current_user_id()
    total = db.query_one(
        "SELECT COUNT(*) AS n FROM plans WHERE user_id = ? AND plan_date = ?", (uid, day))["n"]
    done = db.query_one(
        "SELECT COUNT(*) AS n FROM plans WHERE user_id = ? AND plan_date = ? AND status = 'done'",
        (uid, day))["n"]
    overdue = db.query_one(
        "SELECT COUNT(*) AS n FROM plans WHERE user_id = ? AND status = 'todo' AND plan_date < ?",
        (uid, day))["n"]
    return {"total": total, "done": done, "overdue": overdue,
            "progress": round(done / total, 3) if total else 0.0}