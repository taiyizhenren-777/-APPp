import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

from test_ui import CHROME, NODE, RUNNER, free_port, in_page_wait  # noqa: E402

WAIT_JS = in_page_wait()


@unittest.skipUnless(CHROME and NODE, "缺少 Edge/Chrome 或 Node")
class MobileTest(unittest.TestCase):
    def test_mobile_layout_and_pwa(self):
        server = Server()
        try:
            server.wait()
            steps = [
                {"label": "mobile-home", "nav": server.base + "/?nolaunch=1#/home",
                 "wait_for": "!!document.getElementById('bottomNav')"
                             " && !!document.querySelector('.nav')"
                             " && !!document.querySelector('#view .page-title')",
                 "timeout": 30000,
                 "eval": "JSON.stringify({bottom:getComputedStyle(document.getElementById('bottomNav')).display,"
                         "nav:getComputedStyle(document.querySelector('.nav')).display,"
                         "overflow:document.documentElement.scrollWidth<=window.innerWidth+1})"},
                {"label": "cockpit", "eval":
                 "(async()=>{" + WAIT_JS +
                 "location.hash='#/cockpit';"
                 "const canvas=await wait(()=>document.querySelectorAll('#view canvas').length>0"
                 "&&document.querySelectorAll('#view canvas').length);"
                 "const active=await wait(()=>[...document.querySelectorAll('.bottom-btn.active')]"
                 ".some(b=>b.dataset.path==='/cockpit')"
                 "&&[...document.querySelectorAll('.bottom-btn.active')].map(b=>b.dataset.path));"
                 "return JSON.stringify({canvas,active});})()"},
            ]
            payload = {"chrome": CHROME, "port": free_port(),
                       "origin": server.base, "cookie": server.token,
                       "mobile": {"width": 390, "height": 844}, "steps": steps}
            try:
                proc = subprocess.run([NODE, RUNNER, json.dumps(payload)],
                                      capture_output=True, timeout=240)
            except subprocess.TimeoutExpired:
                self.fail(f"cdp_runner 超时（240s）；浏览器：{CHROME}")
            stdout = proc.stdout.decode("utf-8", "replace")
            self.assertTrue(stdout, f"cdp_runner 无输出：{proc.stderr.decode('utf-8', 'replace')[-2000:]}")
            data = json.loads(stdout)
            failed = [r for r in data.get("results", []) if not r.get("ok")]
            self.assertEqual(failed, [], f"步骤失败：{failed}\n浏览器错误：{data.get('errors')}")
            self.assertEqual(data.get("errors"), [], data.get("errors"))
            results = {item["label"]: item.get("value") for item in data["results"]}
            home = json.loads(results["mobile-home"])
            self.assertEqual(home["bottom"], "flex")
            self.assertEqual(home["nav"], "none")
            self.assertTrue(home["overflow"])
            cockpit = json.loads(results["cockpit"])
            self.assertGreaterEqual(cockpit["canvas"], 1)
            self.assertIn("/cockpit", cockpit["active"])
        finally:
            server.stop()

    def test_pwa_files(self):
        server = Server()
        try:
            server.wait()
            status, body = server.raw_request("GET", "/manifest.webmanifest")
            self.assertEqual(status, 200)
            manifest = json.loads(body)
            self.assertEqual(manifest["display"], "standalone")
            self.assertEqual(len(manifest["icons"]), 3)
            status, body = server.raw_request("GET", "/sw.js")
            self.assertEqual(status, 200)
            self.assertIn("weather-studio", body)
            status, _body = server.raw_request("GET", "/icons/icon-192.png")
            self.assertEqual(status, 200)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
