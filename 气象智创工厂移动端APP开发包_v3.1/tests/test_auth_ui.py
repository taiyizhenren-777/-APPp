import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

from test_ui import CHROME, NODE, RUNNER, free_port


@unittest.skipUnless(CHROME and NODE, "缺少 Chrome 或 Node")
class AuthUiTest(unittest.TestCase):
    def test_login_screen_and_login_flow(self):
        server = Server()
        try:
            server.wait()
            steps = [
                {"label": "auth-screen", "nav": server.base + "/",
                 "wait_for": "document.getElementById('authScreen') && !document.getElementById('launchScreen')",
                 "eval": "JSON.stringify({auth:!!document.getElementById('authScreen'),"
                         "topbar:getComputedStyle(document.querySelector('.topbar')).display,"
                         "launch:!!document.getElementById('launchScreen')})"},
                {"label": "submit-login", "eval":
                 "(async()=>{const u=document.getElementById('authUser');"
                 "const p=document.getElementById('authPass');"
                 "u.value='tester';p.value='secret123';"
                 "document.querySelector('.auth-submit').click();})()"},
                {"label": "login", "wait_for": "document.querySelector('.st-title') && !document.getElementById('authScreen')",
                 "eval": "JSON.stringify({title:document.querySelector('.st-title')?.textContent||'',"
                 "user:document.getElementById('btnUser')?.textContent||'',"
                 "auth:!!document.getElementById('authScreen')})"},
            ]
            payload = {"chrome": CHROME, "port": free_port(),
                       "origin": server.base, "steps": steps}
            proc = subprocess.run([NODE, RUNNER, json.dumps(payload)],
                                  capture_output=True, timeout=240)
            data = json.loads(proc.stdout.decode("utf-8", "replace"))
            # The initial session check has no cookie. Every other browser error still fails the test.
            unexpected = [error for error in data["errors"] if not (
                error.get("label") == "auth-screen" and error.get("type") == "log"
                and error.get("source") == "network" and " 401 " in error.get("message", "")
                and error.get("location", "").rpartition(":")[0] == server.base + "/api/auth/me"
            )]
            self.assertEqual(unexpected, [])
            self.assertEqual([step for step in data["results"] if not step["ok"]], [])
            results = {item["label"]: item.get("value") for item in data["results"]}
            auth_state = json.loads(results["auth-screen"])
            self.assertTrue(auth_state["auth"])
            self.assertEqual(auth_state["topbar"], "none")
            self.assertFalse(auth_state["launch"])
            login_state = json.loads(results["login"])
            self.assertIn("应用工坊", login_state["title"])
            self.assertIn("tester", login_state["user"])
            self.assertFalse(login_state["auth"])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
