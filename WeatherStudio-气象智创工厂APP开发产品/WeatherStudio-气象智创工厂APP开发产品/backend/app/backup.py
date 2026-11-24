"""备份与恢复：zip 快照、manifest、每日自动备份、恢复前回滚。"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import date, datetime

import db

VERSION = "1.0.0"
AUTO_KEEP = 7


def backup_dir() -> str:
    path = os.path.join(db.data_dir(), "backups")
    os.makedirs(path, exist_ok=True)
    return path


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _snapshot_db(target: str) -> None:
    if db.backend() != "sqlite":
        raise RuntimeError("云模式不支持本地快照备份")
    source = db.connect()
    try:
        destination = sqlite3.connect(target)
        try:
            source.raw.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()


def _counts() -> dict:
    return {
        "datasets": db.query_one("SELECT COUNT(*) AS n FROM datasets")["n"],
        "plans": db.query_one("SELECT COUNT(*) AS n FROM plans")["n"],
        "apps": db.query_one("SELECT COUNT(*) AS n FROM apps")["n"],
        "workflows": db.query_one("SELECT COUNT(*) AS n FROM workflows")["n"],
    }


def create_backup(kind: str = "manual") -> dict:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = "backup-%s-%s.zip" % (kind, stamp)
    path = os.path.join(backup_dir(), name)
    index = 2
    while os.path.exists(path):
        name = "backup-%s-%s-%d.zip" % (kind, stamp, index)
        path = os.path.join(backup_dir(), name)
        index += 1
    tmp_dir = tempfile.mkdtemp(prefix="ws-backup-")
    try:
        db_file = os.path.join(tmp_dir, "app.db")
        _snapshot_db(db_file)

        entries = []

        def add_file(source: str, arcname: str) -> None:
            entries.append({
                "path": arcname,
                "size": os.path.getsize(source),
                "sha256": _sha256(source),
            })

        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(db_file, "app.db")
            add_file(db_file, "app.db")
            datasets_root = os.path.join(db.data_dir(), "datasets")
            if os.path.isdir(datasets_root):
                for dataset_id in sorted(os.listdir(datasets_root)):
                    folder = os.path.join(datasets_root, dataset_id)
                    if not os.path.isdir(folder):
                        continue
                    for filename in ("source.csv", "source.xlsx", "source.xlsm",
                                     "source.json", "source.dat", "parsed.json"):
                        file_path = os.path.join(folder, filename)
                        if not os.path.isfile(file_path):
                            continue
                        arc = "datasets/%s/%s" % (dataset_id, filename)
                        archive.write(file_path, arc)
                        add_file(file_path, arc)
            counts = _counts()
            manifest = {
                "app": "气象工作台",
                "version": VERSION,
                "kind": kind,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "counts": counts,
                "files": entries,
            }
            archive.writestr("manifest.json",
                             json.dumps(manifest, ensure_ascii=False, indent=2))
        db.log("INFO", "backup", "创建备份", "ok", 0, name)
        return {
            "name": name,
            "path": path,
            "size": os.path.getsize(path),
            "counts": counts,
            "created_at": manifest["created_at"],
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _kind_of(name: str) -> str:
    for kind in ("pre-restore", "auto", "manual"):
        if name.startswith("backup-%s-" % kind):
            return kind
    return name.split("-")[1] if name.count("-") >= 2 else "manual"


def list_backups() -> list:
    items = []
    for name in sorted(os.listdir(backup_dir()), reverse=True):
        if not name.endswith(".zip"):
            continue
        path = os.path.join(backup_dir(), name)
        try:
            stat = os.stat(path)
        except OSError:
            continue
        items.append({
            "name": name,
            "size": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
            "kind": _kind_of(name),
        })
    return items


def delete_backup(name: str) -> None:
    if "/" in name or "\\" in name or not name.endswith(".zip"):
        raise ValueError("备份文件名不合法")
    path = os.path.join(backup_dir(), name)
    if not os.path.isfile(path):
        raise KeyError(name)
    os.remove(path)


def prune_auto(keep: int = AUTO_KEEP) -> int:
    autos = [item for item in list_backups() if item["name"].startswith("backup-auto-")]
    removed = 0
    for item in autos[keep:]:
        try:
            delete_backup(item["name"])
            removed += 1
        except (OSError, KeyError, ValueError):
            pass
    return removed


def daily_auto() -> str | None:
    today = date.today().isoformat()
    if db.get_setting("last_auto_backup", "") == today:
        return None
    count = db.query_one("SELECT COUNT(*) AS n FROM datasets")["n"]
    if not count:
        return None
    result = create_backup("auto")
    db.set_setting("last_auto_backup", today)
    try:
        keep = int(db.get_setting("backup_keep", str(AUTO_KEEP)) or AUTO_KEEP)
    except (TypeError, ValueError):
        keep = AUTO_KEEP
    prune_auto(max(1, min(keep, 30)))
    return result["name"]


def restore_backup(name: str) -> dict:
    if "/" in name or "\\" in name or not name.endswith(".zip"):
        raise ValueError("备份文件名不合法")
    path = os.path.join(backup_dir(), name)
    if not os.path.isfile(path):
        raise KeyError(name)

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if "manifest.json" not in names or "app.db" not in names:
            raise ValueError("备份包不完整（缺少 manifest 或 app.db）")
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        if str(manifest.get("version", "")).split(".")[0] != VERSION.split(".")[0]:
            raise ValueError("备份版本不兼容：%s" % manifest.get("version"))
        tmp_dir = tempfile.mkdtemp(prefix="ws-restore-")
        tmp_dir = tempfile.mkdtemp(prefix="ws-restore-")
        root = os.path.realpath(tmp_dir)
        for member in archive.infolist():
            member_name = member.filename.replace("\\", "/")
            if member_name.startswith("/") or ".." in member_name.split("/"):
                raise ValueError("备份包包含非法路径：%s" % member.filename)
            target = os.path.realpath(os.path.join(root, member_name))
            if not (target == root or target.startswith(root + os.sep)):
                raise ValueError("备份包包含非法路径：%s" % member.filename)
            if ((member.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError("备份包包含符号链接，已拒绝")
            archive.extract(member, tmp_dir)

    pre = create_backup("pre-restore")
    try:
        restored_db = os.path.join(tmp_dir, "app.db")
        source = sqlite3.connect(restored_db)
        target = db.connect()
        try:
            source.backup(target.raw)
        except sqlite3.Error as exc:
            raise ValueError("写入当前数据库失败：%s" % exc)
        finally:
            source.close()
            target.close()

        target_datasets = os.path.join(db.data_dir(), "datasets")
        restored_datasets = os.path.join(tmp_dir, "datasets")
        shutil.rmtree(target_datasets, ignore_errors=True)
        if os.path.isdir(restored_datasets):
            shutil.copytree(restored_datasets, target_datasets)
        else:
            os.makedirs(target_datasets, exist_ok=True)

        db.log("WARN", "backup", "恢复备份", "ok", 0, "%s（恢复前备份 %s）" % (name, pre["name"]))
        return {
            "restored": name,
            "pre_restore": pre["name"],
            "counts": manifest.get("counts", {}),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)