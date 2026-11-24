import json
import os
import shutil
import socket
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

CHROME = None
for candidate in (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
):
    if os.path.isfile(candidate):
        CHROME = candidate
        break
NODE = shutil.which("node") or (
    r"C:\Users\太白金星\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"
)
if not os.path.isfile(NODE or ""):
    NODE = None
RUNNER = os.path.join(HERE, "cdp_runner.mjs")


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


@unittest.skipUnless(CHROME and NODE, "缺少 Chrome 或 Node")
class AuthUiTest(unittest.TestCase):
    def test_login_screen_and_login_flow(self):
        server = Server()
        try:
            server.wait()
            steps = [
                {"label": "auth-screen", "nav": server.base + "/", "wait": 2600,
                 "eval": "JSON.stringify({auth:!!document.getElementById('authScreen'),"
                         "topbar:getComputedStyle(document.querySelector('.topbar')).display,"
                         "launch:!!document.getElementById('launchScreen')})"},
                {"label": "login", "eval":
                 "(async()=>{const u=document.getElementById('authUser');"
                 "const p=document.getElementById('authPass');"
                 "u.value='tester';p.value='secret123';"
                 "[...document.querySelectorAll('.auth-submit')][0].click();"
                 "await new Promise(r=>setTimeout(r,3500));"
                 "return JSON.stringify({title:document.querySelector('.page-title')?.textContent||'',"
                 "user:document.getElementById('btnUser')?.textContent||'',"
                 "auth:!!document.getElementById('authScreen')});})()"},
            ]
            payload = {"chrome": CHROME, "port": free_port(),
                       "origin": server.base, "steps": steps}
            proc = subprocess.run([NODE, RUNNER, json.dumps(payload)],
                                  capture_output=True, timeout=240)
            data = json.loads(proc.stdout.decode("utf-8", "replace"))
            results = {item["label"]: item.get("value") for item in data["results"]}
            auth_state = json.loads(results["auth-screen"])
            self.assertTrue(auth_state["auth"])
            self.assertEqual(auth_state["topbar"], "none")
            self.assertFalse(auth_state["launch"])
            login_state = json.loads(results["login"])
            self.assertIn("今天", login_state["title"])
            self.assertIn("tester", login_state["user"])
            self.assertFalse(login_state["auth"])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()