"""数据集的落盘、元信息与内置数据恢复（按用户隔离）。"""

from __future__ import annotations

import json
import os
import shutil

import db
import payload as P
import storage

APP_DIR = os.path.dirname(os.path.abspath(__file__))
SEED_DIR = os.path.join(APP_DIR, "seed")


def seed_manifest() -> dict:
    path = os.path.join(SEED_DIR, "manifest.json")
    if not os.path.isfile(path):
        return {"datasets": [], "demo_csv": []}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: str, obj) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def dataset_folder(dataset_id: str) -> str:
    return os.path.join(db.data_dir(), "datasets", dataset_id)


def payload_path(dataset_id: str) -> str:
    return os.path.join(dataset_folder(dataset_id), "parsed.json")


def load_payload(dataset_id: str) -> dict:
    path = payload_path(dataset_id)
    if not os.path.isfile(path) and storage.enabled():
        try:
            storage.restore_folder("datasets/" + dataset_id,
                                   dataset_folder(dataset_id), ["parsed.json"])
        except storage.StorageError:
            pass
    if not os.path.isfile(path):
        raise FileNotFoundError("数据集文件不存在：%s" % dataset_id)
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Old installations seeded all profiles as 600 s, including the four hourly examples.
    if data.get("origin") == "builtin" and data.get("meta", {}).get("synthetic"):
        step = P.infer_step(data.get("times", []))
        if step:
            data["step_sec"] = step
            data.setdefault("stats", {})["step_sec"] = step
    return data


def unique_name(base: str) -> str:
    base = (base or "未命名数据集").strip()[:80]
    uid = db.current_user_id()
    rows = db.query("SELECT name FROM datasets WHERE user_id = ?", (uid,))
    names = {row["name"] for row in rows}
    if base not in names:
        return base
    index = 2
    while "%s (%d)" % (base, index) in names:
        index += 1
    return "%s (%d)" % (base, index)


def save_dataset(payload: dict, name: str, origin: str = "import", layout: str = "",
                 source_file: str | None = None, mapping: dict | None = None,
                 seed_key: str | None = None) -> dict:
    stats = payload.get("stats") or P.compute_stats(payload)
    dataset_id = db.new_id("ds")
    folder = dataset_folder(dataset_id)
    os.makedirs(folder, exist_ok=True)
    _write_json(os.path.join(folder, "parsed.json"), P.compact(payload))

    source_rel = ""
    file_size = os.path.getsize(os.path.join(folder, "parsed.json"))
    if source_file and os.path.isfile(source_file):
        ext = os.path.splitext(source_file)[1].lower() or ".dat"
        target = os.path.join(folder, "source" + ext)
        shutil.copy2(source_file, target)
        source_rel = "datasets/%s/source%s" % (dataset_id, ext)
        file_size = os.path.getsize(target)
    elif seed_key:
        source_rel = "seed:" + seed_key
    try:
        storage.mirror_folder(folder, "datasets/" + dataset_id)
    except storage.StorageError:
        pass

    heights = payload.get("heights") or payload.get("gates") or []
    mapping = mapping or {}
    if seed_key:
        mapping = dict(mapping, seed_key=seed_key)

    stamp = db.now()
    uid = db.current_user_id()
    db.execute(
        "INSERT INTO datasets(id, user_id, name, kind, origin, layout, source_path, file_size,"
        " rows, cols, time_start, time_end, step_sec, height_min, height_max, height_count,"
        " missing_rate, mapping_json, stats_json, created_at, updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            dataset_id, uid, unique_name(name), payload.get("kind", "dbs"), origin, layout,
            source_rel, file_size, stats.get("rows", 0), stats.get("cols", 0),
            stats.get("time_start", ""), stats.get("time_end", ""), stats.get("step_sec", 0),
            stats.get("height_min"), stats.get("height_max"), len(heights),
            float(stats.get("missing_rate", 0.0)),
            json.dumps(mapping, ensure_ascii=False),
            json.dumps(stats, ensure_ascii=False),
            stamp, stamp,
        ),
    )
    return get(dataset_id)


def get(dataset_id: str):
    return db.query_one(
        "SELECT * FROM datasets WHERE id = ? AND user_id = ?",
        (dataset_id, db.current_user_id()),
    )


def list_all():
    return db.query(
        "SELECT * FROM datasets WHERE user_id = ? ORDER BY created_at DESC",
        (db.current_user_id(),),
    )


def current():
    dataset_id = db.get_setting("current_dataset", "")
    if not dataset_id:
        return None
    return get(dataset_id)


def set_current(dataset_id: str) -> dict:
    row = get(dataset_id)
    if not row:
        raise KeyError(dataset_id)
    db.set_setting("current_dataset", dataset_id)
    db.execute("UPDATE datasets SET updated_at = ? WHERE id = ? AND user_id = ?",
               (db.now(), dataset_id, db.current_user_id()))
    db.log("INFO", "datasets", "设为当前", "ok", 0, row["name"])
    return row


def rename(dataset_id: str, name: str) -> dict:
    row = get(dataset_id)
    if not row:
        raise KeyError(dataset_id)
    clean = (name or "").strip()
    if not clean:
        raise ValueError("名称不能为空")
    if len(clean) > 80:
        raise ValueError("名称不能超过 80 个字符")
    exists = db.query_one(
        "SELECT id FROM datasets WHERE name = ? AND user_id = ? AND id <> ?",
        (clean, db.current_user_id(), dataset_id),
    )
    if exists:
        raise ValueError("已有同名数据集")
    db.execute("UPDATE datasets SET name = ?, updated_at = ? WHERE id = ? AND user_id = ?",
               (clean, db.now(), dataset_id, db.current_user_id()))
    db.log("INFO", "datasets", "重命名", "ok", 0, "%s -> %s" % (row["name"], clean))
    return get(dataset_id)


def delete(dataset_id: str) -> None:
    row = get(dataset_id)
    if not row:
        raise KeyError(dataset_id)
    folder = dataset_folder(dataset_id)
    try:
        storage.delete_prefix("datasets/" + dataset_id)
    except storage.StorageError:
        pass
    if os.path.isdir(folder):
        shutil.rmtree(folder, ignore_errors=True)
    db.execute("DELETE FROM datasets WHERE id = ? AND user_id = ?",
               (dataset_id, db.current_user_id()))
    if db.get_setting("current_dataset", "") == dataset_id:
        db.set_setting("current_dataset", "")
    db.log("WARN", "datasets", "删除数据集", "ok", 0, row["name"])


def restore_builtin() -> int:
    manifest = seed_manifest()
    added = 0
    uid = db.current_user_id()
    for entry in manifest.get("datasets", []):
        key = entry.get("key") or ""
        existing = db.query_one(
            "SELECT id FROM datasets WHERE source_path = ? AND user_id = ?",
            ("seed:" + key, uid),
        )
        if existing:
            continue
        path = os.path.join(SEED_DIR, entry["file"])
        if not os.path.isfile(path):
            continue
        with open(path, "r", encoding="utf-8") as fh:
            payload_data = json.load(fh)
        save_dataset(
            payload_data,
            name=payload_data.get("name") or entry.get("name") or key,
            origin="builtin",
            layout=payload_data.get("layout", ""),
            seed_key=key,
        )
        added += 1
    if added and not db.get_setting("current_dataset", ""):
        preferred = db.query_one(
            "SELECT id FROM datasets WHERE source_path = ? AND user_id = ?",
            ("seed:2026-09-02", uid),
        )
        if preferred:
            db.set_setting("current_dataset", preferred["id"])
    if added:
        db.log("INFO", "datasets", "恢复内置数据", "ok", 0, "%d 个" % added)
    return added


def seed_if_empty() -> int:
    count = db.query_one(
        "SELECT COUNT(*) AS n FROM datasets WHERE user_id = ?", (db.current_user_id(),)
    )["n"]
    if count:
        return 0
    return restore_builtin()


# ---------------------------------------------------------------------------
# 上传文件（按用户分目录）
# ---------------------------------------------------------------------------

def upload_folder(upload_id: str) -> str:
    uid = db.current_user_id() or "local"
    return os.path.join(db.data_dir(), "uploads", uid, upload_id)


def save_upload(filename: str, data: bytes) -> tuple[str, str]:
    upload_id = db.new_id("up")
    folder = upload_folder(upload_id)
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(filename)[1].lower() or ".dat"
    stored = "source" + ext
    path = os.path.join(folder, stored)
    with open(path, "wb") as fh:
        fh.write(data)
    meta = {"upload_id": upload_id, "filename": filename, "stored": stored,
            "size": len(data), "created_at": db.now()}
    with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return upload_id, path


def load_upload(upload_id: str) -> tuple[dict, str]:
    if not upload_id.startswith("up_") or not upload_id[3:].isalnum():
        raise KeyError(upload_id)
    folder = upload_folder(upload_id)
    meta_path = os.path.join(folder, "meta.json")
    if not os.path.isfile(meta_path):
        raise KeyError(upload_id)
    with open(meta_path, "r", encoding="utf-8") as fh:
        meta = json.load(fh)
    path = os.path.join(folder, meta["stored"])
    if not os.path.isfile(path):
        raise KeyError(upload_id)
    return meta, path


def delete_upload(upload_id: str) -> None:
    folder = upload_folder(upload_id)
    if os.path.isdir(folder):
        shutil.rmtree(folder, ignore_errors=True)
