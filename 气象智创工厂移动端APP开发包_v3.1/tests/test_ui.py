import json
import os
import re
import shutil
import socket
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

CHROME_CANDIDATES = [
    os.environ.get("WS_BROWSER", ""),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    shutil.which("chromium"),
    shutil.which("google-chrome"),
]
NODE_CANDIDATES = [
    os.environ.get("WS_NODE", ""),
    shutil.which("node"),
]
RUNNER = os.path.join(HERE, "cdp_runner.mjs")

# selftest 不应依赖固定路由条数（/studio 等新页面会改变总数）；
# 这里只要求关键路径出现，且所有路由都通过，不允许 FAIL/ERR。
KEY_ROUTES = ["/studio", "/home", "/plan", "/cockpit", "/bizapp", "/datasets", "/generate",
              "/components", "/workflow", "/preview", "/logs", "/settings",
              "/search", "/net", "/docs"]


def pick(paths):
    for path in paths:
        if path and os.path.isfile(path):
            return path
    return None


CHROME = pick(CHROME_CANDIDATES)
NODE = pick(NODE_CANDIDATES)


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def in_page_wait(ms=15000):
    return ("const wait=async(fn,ms=%d)=>{const until=Date.now()+ms;"
            "while(Date.now()<until){const value=await fn();if(value)return value;"
            "await new Promise(r=>setTimeout(r,80));}throw Error('等待页面条件超时: '+fn);};" % ms)


def app_routes(project: str) -> list:
    """从 routes.js 读取实际路由列表（源文件是唯一事实来源）。"""
    path = os.path.join(project, "app", "web", "js", "routes.js")
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    return re.findall(r'\{\s*path:\s*"(/[^"]+)"', text)


@unittest.skipUnless(CHROME and NODE, "缺少 Edge/Chrome 或 Node，跳过 UI 冒烟测试")
class UiSmokeTest(unittest.TestCase):
    def test_all_pages_mount_without_js_error(self):
        routes = app_routes(os.path.dirname(HERE))
        self.assertGreater(len(routes), 0, "routes.js 中没有解析到路由")
        for key in KEY_ROUTES:
            self.assertIn(key, routes, f"关键路由 {key} 不在 routes.js 中")

        server = Server()
        try:
            server.wait()
            payload = {
                "chrome": CHROME,
                "port": free_port(),
                "origin": server.base,
                "cookie": server.token,
                "steps": [{
                    "label": "selftest",
                    "nav": server.base + "/?selftest=1",
                    "wait_for": "!!document.getElementById('selftest-result')"
                                " && document.getElementById('selftest-result').textContent.length > 0",
                    "timeout": 120000,
                    "eval": "(document.getElementById('selftest-result')||{}).textContent||'NO RESULT'",
                }, {
                    "label": "navigate",
                    "timeout": 90000,
                    "eval": "(async()=>{" + in_page_wait() + """
                        const paths = [];
                        for (const button of document.querySelectorAll('.nav-btn[data-path]')) {
                            button.click();
                            await wait(() => button.classList.contains('active') &&
                                location.hash.split('?')[0] === '#' + button.dataset.path);
                            const view = document.querySelector('#view');
                            if (!view.innerText.trim() || view.querySelector('.page-error')) {
                                throw Error(button.dataset.path + ' 页面未正常加载：' + view.innerText.slice(0,200));
                            }
                            paths.push(button.dataset.path);
                        }
                        return paths;
                    })()""",
                }],
            }
            try:
                proc = subprocess.run(
                    [NODE, RUNNER, json.dumps(payload, ensure_ascii=False)],
                    capture_output=True, timeout=240,
                )
            except subprocess.TimeoutExpired:
                self.fail(f"selftest 超时（240s）；浏览器：{CHROME}")
            stdout = proc.stdout.decode("utf-8", "replace")
            self.assertTrue(stdout, f"cdp_runner 无输出：{proc.stderr.decode('utf-8', 'replace')[-2000:]}")
            data = json.loads(stdout)
            result = (data.get("results") or [{}])[0]
            value = result.get("value", "") or ""
            self.assertTrue(result.get("ok"), f"selftest 步骤失败：{result.get('error')}")

            self.assertEqual(data.get("errors"), [], "页面挂载期间出现浏览器错误")
            navigation = data["results"][1]
            self.assertTrue(navigation["ok"], navigation.get("error"))
            self.assertCountEqual(navigation["value"], routes)

            self.assertIn("SELFTEST OK ", value, f"selftest 未整体通过：{value[:2000]}")
            self.assertNotIn("SELFTEST FAIL", value)
            self.assertNotIn("FAIL ", value)
            self.assertNotIn(" ERR ", value)
            match = re.search(r"SELFTEST OK (\d+)", value)
            self.assertIsNotNone(match, value)
            total = int(match.group(1))
            self.assertEqual(total, len(routes), f"selftest 覆盖 {total} 条，routes.js 有 {len(routes)} 条")
            self.assertGreaterEqual(total, len(KEY_ROUTES))
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
