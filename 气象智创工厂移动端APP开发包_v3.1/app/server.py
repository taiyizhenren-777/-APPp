#!/usr/bin/env python3
"""气象工作台本地服务：静态页面 + /api 接口，只监听 127.0.0.1。"""

from __future__ import annotations

import argparse
import gzip
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
WEB_DIR = os.path.join(BASE_DIR, "web")
MAX_BODY = 2 * 1024 * 1024
MAX_UPLOAD_BODY = 200 * 1024 * 1024
UPLOAD_PATHS = {"/api/datasets/preview", "/api/docs/extract"}


class BodyTooLarge(Exception):
    pass

sys.path.insert(0, BASE_DIR)
import api  # noqa: E402
import backup  # noqa: E402
import datasets  # noqa: E402
import db  # noqa: E402

ALLOW_REMOTE = False

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".map": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "WeatherStudio/1.0"
    protocol_version = "HTTP/1.1"

    # -- HTTP verbs --------------------------------------------------------
    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_DELETE(self):
        self._dispatch("DELETE")

    # -- core --------------------------------------------------------------
    def _dispatch(self, method: str) -> None:
        self.extra_headers = []  # 同一个 HTTP/1.1 连接可复用此 Handler。
        started = time.time()
        status = 500
        try:
            if not self._is_local():
                status = 403
                self._send_json(403, {"ok": False, "error": {"code": "forbidden", "message": "仅允许本机访问"}})
                return
            if method in ("POST", "PUT", "PATCH", "DELETE") and not self._origin_ok():
                status = 403
                self._send_json(403, {"ok": False, "error": {"code": "forbidden", "message": "来源不合法"}})
                return

            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            query = parse_qs(parsed.query)

            if path == "/api" or path.startswith("/api/"):
                body = self._read_body(path)
                status, payload = api.handle(method, path, query, body, self.headers)
                self.extra_headers = api.take_headers()
                if isinstance(payload, tuple) and len(payload) == 3 and payload[2] is True:
                    self._send_file(status, payload[0], payload[1])
                elif isinstance(payload, tuple) and len(payload) == 2:
                    self._send_bytes(status, payload[0], payload[1])
                else:
                    self._send_json(status, payload)
            elif method == "GET":
                status = self._serve_static(path)
            else:
                status = 405
                self._send_json(405, {"ok": False, "error": {"code": "method_not_allowed", "message": "方法不支持"}})
        except BodyTooLarge:
            status = 413
            self.close_connection = True
            self._send_json(413, {"ok": False, "error": {"code": "body_too_large", "message": "请求体超过限制"}})
        except Exception:  # noqa: BLE001
            status = 500
            traceback.print_exc()
            try:
                self._send_json(500, {"ok": False, "error": {"code": "internal", "message": "服务器内部错误"}})
            except OSError:
                pass
        finally:
            elapsed = int((time.time() - started) * 1000)
            print("%s %s -> %s %sms" % (method, self.path, status, elapsed), flush=True)

    def _is_local(self) -> bool:
        if ALLOW_REMOTE:
            return True
        addr = self.client_address[0]
        if addr not in ("127.0.0.1", "::1", "localhost"):
            return False
        host = self.headers.get("Host", "")
        if not host:
            return True
        name = host.rsplit(":", 1)[0].strip("[]").lower()
        return name in ("127.0.0.1", "localhost", "::1")

    def _origin_ok(self) -> bool:
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        try:
            host = urlparse(origin).hostname or ""
        except ValueError:
            return False
        if not ALLOW_REMOTE:
            return host in ("127.0.0.1", "localhost", "::1")
        request_host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return host.lower() == request_host or host in ("127.0.0.1", "localhost", "::1")

    def _read_body(self, path: str = "") -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return b""
        limit = MAX_UPLOAD_BODY if path in UPLOAD_PATHS else MAX_BODY
        if length > limit:
            remaining = min(length, limit + 1024 * 1024)
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
            raise BodyTooLarge()
        return self.rfile.read(length)

    def _serve_static(self, path: str) -> int:
        rel = "index.html" if path == "/" else path.lstrip("/")
        root = os.path.realpath(WEB_DIR)
        full = os.path.realpath(os.path.join(root, rel))
        if not (full == root or full.startswith(root + os.sep)):
            self._send_json(404, {"ok": False, "error": {"code": "not_found", "message": "文件不存在"}})
            return 404
        if not os.path.isfile(full):
            self._send_json(404, {"ok": False, "error": {"code": "not_found", "message": "文件不存在"}})
            return 404
        with open(full, "rb") as fh:
            data = fh.read()
        ctype = MIME.get(os.path.splitext(full)[1].lower()) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        self._send_bytes(200, data, ctype)
        return 200

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8")

    def _send_file(self, status: int, path: str, ctype: str) -> None:
        size = os.path.getsize(path)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._security_headers()
        for name, value in getattr(self, "extra_headers", []):
            self.send_header(name, value)
        self.end_headers()
        try:
            with open(path, "rb") as fh:
                while True:
                    chunk = fh.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _security_headers(self) -> None:
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                         "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'self'; form-action 'self'")
        if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https":
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    def _send_bytes(self, status: int, data: bytes, ctype: str) -> None:
        accept = (self.headers.get("Accept-Encoding") or "").lower()
        if len(data) > 1024 and "gzip" in accept:
            data = gzip.compress(data, 6)
            self.send_response(status)
            self.send_header("Content-Encoding", "gzip")
        else:
            self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._security_headers()
        for name, value in getattr(self, "extra_headers", []):
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt, *args):  # noqa: A003
        return


def build_server(host: str, start_port: int) -> tuple[ThreadingHTTPServer | None, int]:
    for port in range(start_port, start_port + 10):
        try:
            server = ThreadingHTTPServer((host, port), Handler)
            server.daemon_threads = True
            return server, port
        except OSError:
            continue
    return None, 0


def write_runtime(port: int) -> None:
    path = os.path.join(db.data_dir(), "runtime.json")
    payload = {"pid": os.getpid(), "port": port, "url": "http://127.0.0.1:%d/" % port}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)


def main() -> int:
    global ALLOW_REMOTE
    parser = argparse.ArgumentParser(description="气象工作台服务")
    parser.add_argument("--port", type=int, default=17650)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-auto-backup", action="store_true")
    args = parser.parse_args()

    db.set_database_url(args.database_url or os.environ.get("DATABASE_URL", ""))
    db.set_data_dir(args.data_dir or os.path.join(PROJECT_ROOT, "data"))
    db.init_db()
    ALLOW_REMOTE = args.host not in ("127.0.0.1", "localhost", "::1")
    backup_stop = threading.Event()
    backup_leader = os.environ.get("BACKUP_LEADER", "1").lower() not in ("0", "false", "no")
    if not args.no_auto_backup and db.backend() == "sqlite" and backup_leader:
        try:
            auto_name = backup.daily_auto()
            if auto_name:
                print("已完成今日自动备份：%s" % auto_name, flush=True)
        except Exception as exc:  # noqa: BLE001
            print("自动备份失败：%s" % exc, flush=True)

        def backup_loop():
            while not backup_stop.wait(3600):
                try:
                    name = backup.daily_auto()
                    if name:
                        print("已完成每日自动备份：%s" % name, flush=True)
                except Exception as exc:  # noqa: BLE001
                    print("每日自动备份失败：%s" % exc, flush=True)

        threading.Thread(target=backup_loop, daemon=True, name="daily-backup").start()
    db.log("INFO", "server", "启动", "ok", 0,
           "backend=%s host=%s" % (db.backend(), args.host))

    server, port = build_server(args.host, args.port)
    if server is None:
        print("[ERROR] 端口 %d~%d 均被占用，无法启动。" % (args.port, args.port + 9), flush=True)
        return 1

    api.RUNTIME["port"] = port
    write_runtime(port)
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = "http://%s:%d/" % (display_host, port)
    print("气象工作台已启动: %s" % url, flush=True)
    print("数据后端: %s" % db.backend(), flush=True)
    print("数据目录: %s" % db.data_dir(), flush=True)
    print("按 Ctrl+C 停止服务。", flush=True)

    if not args.no_browser and display_host == "127.0.0.1":
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止...", flush=True)
    finally:
        backup_stop.set()
        server.shutdown()
        server.server_close()
        try:
            os.remove(os.path.join(db.data_dir(), "runtime.json"))
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())