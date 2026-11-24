import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
NODE_CANDIDATES = [
    shutil.which("node"),
    r"C:\Users\太白金星\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe",
]
RUNNER = os.path.join(HERE, "cdp_runner.mjs")


def pick(paths):
    for path in paths:
        if path and os.path.isfile(path):
            return path
    return None


CHROME = pick(CHROME_CANDIDATES)
NODE = pick(NODE_CANDIDATES)


@unittest.skipUnless(CHROME and NODE, "缺少 Chrome 或 Node，跳过 UI 冒烟测试")
class UiSmokeTest(unittest.TestCase):
    def test_all_pages_mount_without_js_error(self):
        server = Server()
        try:
            server.wait()
            payload = {
                "chrome": CHROME,
                "port": 9400 + (os.getpid() % 200),
                "origin": server.base,
                "cookie": server.token,
                "steps": [{
                    "label": "selftest",
                    "nav": server.base + "/?selftest=1",
                    "wait": 6000,
                    "eval": "(document.getElementById('selftest-result')||{}).textContent||'NO RESULT'",
                }],
            }
            proc = subprocess.run(
                [NODE, RUNNER, json.dumps(payload, ensure_ascii=False)],
                capture_output=True, timeout=180,
            )
            data = json.loads(proc.stdout.decode("utf-8", "replace"))
            value = data["results"][0].get("value", "")
            self.assertIn("SELFTEST OK 14", value)
            self.assertEqual(data.get("errors"), [])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()