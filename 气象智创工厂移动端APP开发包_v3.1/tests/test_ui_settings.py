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
class SettingsUiTest(unittest.TestCase):
    def test_switches_backup_and_online_badge(self):
        server = Server()
        try:
            server.wait()
            # 预置一个假 Key，让状态变成“可联网”
            server.request("PUT", "/api/settings/llm", {
                "provider": "deepseek",
                "endpoint": "https://api.deepseek.com",
                "model": "deepseek-chat",
                "key": "sk-demo-1234567890",
            })

            steps = [
                {"label": "settings", "nav": server.base + "/?nolaunch=1#/settings",
                 "wait": 2600,
                 "eval": "JSON.stringify({switches:document.querySelectorAll('.switch').length,"
                         "on:document.querySelectorAll('.switch.on').length,"
                         "provider:document.querySelector('#llmProvider')?.value||'',"
                         "resolved:(document.querySelector('#llmResolved')||{}).textContent||'',"
                         "status:(document.querySelector('.llm-status')||{}).textContent||''})"},
                {"label": "toggle", "eval":
                 "(async()=>{const b=document.querySelector('.switch');"
                 "const before=b.getAttribute('aria-checked');b.click();"
                 "await new Promise(r=>setTimeout(r,900));"
                 "const cfg=await (await fetch('/api/settings')).json();"
                 "return JSON.stringify({before,after:b.getAttribute('aria-checked'),"
                 "server:cfg.data.llm.network.weather});})()"},
                {"label": "backup", "eval":
                 "(async()=>{const before=await (await fetch('/api/backups')).json();"
                 "document.getElementById('btnBackup').click();"
                 "await new Promise(r=>setTimeout(r,2500));"
                 "const after=await (await fetch('/api/backups')).json();"
                 "return JSON.stringify({before:before.data.items.length,"
                 "after:after.data.items.length,"
                 "toast:(document.getElementById('toast')||{}).textContent||''});})()"},
                {"label": "home-badge", "eval":
                 "(async()=>{location.hash='#/home';"
                 "await new Promise(r=>setTimeout(r,2200));"
                 "const badge=document.querySelector('#assistant .badge');"
                 "return JSON.stringify({badge:badge?badge.textContent:'',"
                 "net:(document.getElementById('statusNet')||{}).textContent||''});})()"},
            ]
            payload = {"chrome": CHROME, "port": free_port(),
                       "origin": server.base, "cookie": server.token, "steps": steps}
            proc = subprocess.run([NODE, RUNNER, json.dumps(payload)],
                                  capture_output=True, timeout=300)
            data = json.loads(proc.stdout.decode("utf-8", "replace"))
            results = {item["label"]: item.get("value") for item in data["results"]}

            settings = json.loads(results["settings"])
            self.assertEqual(settings["switches"], 3, settings)
            self.assertEqual(settings["provider"], "deepseek")
            self.assertIn("deepseek.com", settings["resolved"])
            self.assertIn("就绪", settings["status"])

            toggle = json.loads(results["toggle"])
            self.assertNotEqual(toggle["before"], toggle["after"])
            self.assertEqual(toggle["after"], "false")
            self.assertFalse(toggle["server"])

            backup = json.loads(results["backup"])
            self.assertEqual(backup["after"], backup["before"] + 1, backup)
            self.assertIn("已备份", backup["toast"])

            home = json.loads(results["home-badge"])
            self.assertTrue(("联网" in home["badge"]) or ("AI" in home["badge"]), home["badge"])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()