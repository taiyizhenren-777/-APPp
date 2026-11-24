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
class MobileTest(unittest.TestCase):
    def test_mobile_layout_and_pwa(self):
        server = Server()
        try:
            server.wait()
            steps = [
                {"label": "mobile-home", "nav": server.base + "/?nolaunch=1#/home",
                 "wait": 2600,
                 "eval": "JSON.stringify({bottom:getComputedStyle(document.getElementById('bottomNav')).display,"
                         "nav:getComputedStyle(document.querySelector('.nav')).display,"
                         "overflow:document.documentElement.scrollWidth<=window.innerWidth+1})"},
                {"label": "cockpit", "eval":
                 "(async()=>{location.hash='#/cockpit';await new Promise(r=>setTimeout(r,3000));"
                 "return JSON.stringify({canvas:document.querySelectorAll('#view canvas').length,"
                 "active:[...document.querySelectorAll('.bottom-btn.active')].map(b=>b.dataset.path)});})()"},
            ]
            payload = {"chrome": CHROME, "port": free_port(),
                       "origin": server.base, "cookie": server.token,
                       "mobile": {"width": 390, "height": 844}, "steps": steps}
            proc = subprocess.run([NODE, RUNNER, json.dumps(payload)],
                                  capture_output=True, timeout=240)
            data = json.loads(proc.stdout.decode("utf-8", "replace"))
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