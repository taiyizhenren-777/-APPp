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
class SettingsUiTest(unittest.TestCase):
    def test_switches_backup_and_online_badge(self):
        server = Server()
        try:
            server.wait()
            # 预置一个假 Key，让状态变成“可联网”
            status, payload = server.request("PUT", "/api/settings/llm", {
                "provider": "deepseek",
                "endpoint": "https://api.deepseek.com",
                "model": "deepseek-chat",
                "key": "sk-demo-1234567890",
            })
            self.assertIn(status, (200, 201), payload)

            steps = [
                {"label": "settings", "nav": server.base + "/?nolaunch=1#/settings",
                 "wait_for": "document.querySelectorAll('.switch').length===3"
                             " && !!(document.getElementById('llmProvider')||{}).value"
                             " && location.hash.startsWith('#/settings')",
                 "timeout": 30000,
                 "eval": "JSON.stringify({switches:document.querySelectorAll('.switch').length,"
                         "on:document.querySelectorAll('.switch.on').length,"
                         "provider:document.querySelector('#llmProvider')?.value||'',"
                         "resolved:(document.querySelector('#llmResolved')||{}).textContent||'',"
                         "status:(document.querySelector('.llm-status')||{}).textContent||''})"},
                {"label": "toggle", "eval":
                 "(async()=>{" + WAIT_JS +
                 "const b=document.querySelector('.switch');if(!b)throw new Error('未找到联网开关');"
                 "const before=b.getAttribute('aria-checked');b.click();"
                 "await wait(()=>b.getAttribute('aria-checked')!==before);"
                 "const cfg=await (await fetch('/api/settings')).json();"
                 "return JSON.stringify({before,after:b.getAttribute('aria-checked'),"
                 "server:cfg.data.llm.network.weather});})()"},
                {"label": "backup", "eval":
                 "(async()=>{" + WAIT_JS +
                 "const btn=await wait(()=>document.getElementById('btnBackup'));"
                 "const before=await (await fetch('/api/backups')).json();"
                 "btn.click();"
                 "const after=await wait(async()=>{const n=await (await fetch('/api/backups')).json();"
                 "return n.data.items.length>before.data.items.length&&n;});"
                 "const toast=await wait(()=>{const t=document.getElementById('toast')?.textContent;return t?.includes('已备份')&&t;});"
                 "return JSON.stringify({before:before.data.items.length,"
                 "after:after.data.items.length,toast});})()"},
                {"label": "home-badge", "eval":
                 "(async()=>{" + WAIT_JS +
                 "location.hash='#/home';"
                 "const badge=await wait(()=>document.querySelector('#assistant .badge'));"
                 "return JSON.stringify({badge:badge.textContent,"
                 "net:(document.getElementById('statusNet')||{}).textContent||''});})()"},
            ]
            payload = {"chrome": CHROME, "port": free_port(),
                       "origin": server.base, "cookie": server.token, "steps": steps}
            try:
                proc = subprocess.run([NODE, RUNNER, json.dumps(payload)],
                                      capture_output=True, timeout=300)
            except subprocess.TimeoutExpired:
                self.fail(f"cdp_runner 超时（300s）；浏览器：{CHROME}")
            stdout = proc.stdout.decode("utf-8", "replace")
            self.assertTrue(stdout, f"cdp_runner 无输出：{proc.stderr.decode('utf-8', 'replace')[-2000:]}")
            data = json.loads(stdout)
            failed = [r for r in data.get("results", []) if not r.get("ok")]
            self.assertEqual(failed, [], f"步骤失败：{failed}\n浏览器错误：{data.get('errors')}")
            self.assertEqual(data.get("errors"), [], data.get("errors"))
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
            self.assertEqual(home["badge"], "已配置模型 · 联网工具已开启")
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
