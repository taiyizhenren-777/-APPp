import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(PROJECT, "app", "server.py")

USERNAME = "tester"
PASSWORD = "secret123"


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class Server:
    def __init__(self, data_dir=None, database_url=None, env=None):
        self.data_dir = data_dir or tempfile.mkdtemp(prefix="ws-test-")
        self.port = free_port()
        self.token = ""
        command = [sys.executable, SERVER, "--port", str(self.port),
                   "--data-dir", self.data_dir, "--no-browser", "--no-auto-backup"]
        if database_url:
            command += ["--database-url", database_url]
        child_env = os.environ.copy()
        child_env.setdefault("PYTHONIOENCODING", "utf-8")
        child_env.update(env or {})
        # Long browser flows produce more request logs than an unread OS pipe can hold.
        self.log = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(command, stdout=self.log, stderr=subprocess.STDOUT, env=child_env)
        except OSError:
            self.log.close()
            raise

    @property
    def base(self) -> str:
        return "http://127.0.0.1:%d" % self.port

    def _request(self, method: str, path: str, body: bytes | None = None,
                 auth: bool = True, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        request_headers = {"Content-Type": "application/json"}
        if auth and self.token:
            request_headers["Cookie"] = "ws_session=" + self.token
        for key, value in (headers or {}).items():
            request_headers[key] = value
        conn.request(method, path, body=body, headers=request_headers)
        response = conn.getresponse()
        raw = response.read()
        cookie = response.getheader("Set-Cookie") or ""
        status = response.status
        conn.close()
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = {"raw": raw.decode("utf-8", "replace")}
        return status, payload, cookie

    def _json(self, method: str, path: str, body=None, auth: bool = True):
        data = None if body is None else json.dumps(body).encode("utf-8")
        return self._request(method, path, data, auth=auth)

    def get(self, path: str):
        status, payload, _cookie = self._request("GET", path)
        return status, payload

    def request(self, method: str, path: str, body=None):
        status, payload, _cookie = self._json(method, path, body)
        return status, payload

    def raw_request(self, method: str, path: str, host: str | None = None,
                    origin: str | None = None, cookie: bool = True):
        headers = {}
        if host:
            headers["Host"] = host
        if origin:
            headers["Origin"] = origin
        status, payload, _cookie = self._request(method, path, headers=headers, auth=cookie)
        if isinstance(payload, dict) and set(payload.keys()) == {"raw"}:
            return status, payload["raw"]
        return status, json.dumps(payload, ensure_ascii=False)

    def download(self, path: str):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        headers = {}
        if self.token:
            headers["Cookie"] = "ws_session=" + self.token
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        data = response.read()
        info = dict(response.getheaders())
        status = response.status
        conn.close()
        return status, info, data

    def post_multipart(self, path: str, filename: str, content: bytes, fields=None):
        boundary = "----wstestboundary"
        parts = []
        for key, value in (fields or {}).items():
            parts.append(
                ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                 % (boundary, key, value)).encode("utf-8")
            )
        parts.append(
            ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n'
             % (boundary, filename)).encode("utf-8")
        )
        parts.append(content)
        parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
        body = b"".join(parts)
        status, payload, _cookie = self._request(
            "POST", path, body,
            headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary},
        )
        return status, payload

    def wait(self, timeout: float = 40.0):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self.log.seek(0)
                out = self.log.read().decode("utf-8", "replace")
                raise RuntimeError("server exited early:\n" + out)
            try:
                status, payload, _cookie = self._request("GET", "/api/health", auth=False)
                if status == 200:
                    self._authenticate()
                    return payload
            except (ConnectionError, OSError) as exc:
                last = exc
            time.sleep(0.1)
        raise RuntimeError("server did not start: %r" % (last,))

    def _authenticate(self) -> None:
        status, payload, cookie = self._json(
            "POST", "/api/auth/register",
            {"username": USERNAME, "password": PASSWORD}, auth=False,
        )
        if status != 201:
            status, payload, cookie = self._json(
                "POST", "/api/auth/login",
                {"username": USERNAME, "password": PASSWORD}, auth=False,
            )
        if status != 200 and status != 201:
            raise RuntimeError("test auth failed: %s %s" % (status, payload))
        token = ""
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "ws_session":
                token = value
        if not token:
            raise RuntimeError("no session cookie returned")
        self.token = token

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.log.close()
