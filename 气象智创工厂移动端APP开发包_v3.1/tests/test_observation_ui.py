"""验证单层、缺测和跨页观测引用使用相同的数据与时次。"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ui_flows as ui
from server_util import Server


@unittest.skipUnless(ui.CHROME and ui.NODE, "需要 Chrome/Edge 与 Node")
class ObservationUiTest(unittest.TestCase):
    def test_single_layer_and_frame_reference(self):
        server = Server()
        try:
            server.wait()
            csv = b"time,10\n2026-09-02 01:00:00,999\n2026-09-02 01:10:00,0\n"
            code, preview = server.post_multipart("/api/datasets/preview", "profile.csv", csv)
            self.assertEqual(code, 200)
            code, imported = server.request("POST", "/api/datasets/import", {
                "upload_id": preview["data"]["upload_id"], "kind": "dbs_wide",
                "mapping": {"time_col": "time"}, "name": "单层质控样本",
            })
            self.assertEqual(code, 201)
            dataset = imported["data"]["id"]
            code, _ = server.request("POST", "/api/datasets/" + dataset + "/current")
            self.assertEqual(code, 200)
            check = """
              (async () => {
                const until = async predicate => {
                  const deadline = Date.now() + 18000;
                  do {
                    const found = predicate();
                    if (found) return found;
                    await new Promise(resolve => setTimeout(resolve, 80));
                  } while (Date.now() < deadline);
                  throw Error("等待界面控件超时 " + location.hash);
                };
                const button = text => [...document.querySelectorAll("button")]
                  .find(el => el.textContent.trim() === text);
                const brief = await until(() => button("📋 生成值班简报"));
                brief.click();
                const missing = document.querySelector(".modal textarea").value;
                button("关闭").click();
                document.querySelectorAll(".window-cell")[1].click();
                button("问这一帧").click();
                document.querySelector("#assistant textarea").value = "解释这一帧的风速";
                button("发送").click();
                const citation = await until(() => document.querySelector('.msg-sources a[href^="#/cockpit?"]'));
                citation.click();
                const slider = await until(() => document.querySelector("#view .control-bar .time-slider"));
                const selected = document.querySelector("#view .control-bar .mono").textContent;
                const body = document.querySelector("#view .kpi-grid").innerText;
                slider.value = "0";
                slider.dispatchEvent(new Event("input", {bubbles: true}));
                citation.click();
                await until(() => document.querySelector("#view .control-bar .time-slider")?.value === "1");
                return { missing, selected, body, link: citation.hash };
              })()
            """
            data = ui.UiFlowTest().run_steps(server.base, [{
                "label": "evidence", "nav": server.base + "/#/bizapp", "eval": check,
            }], server.token)
            result = data["results"][0]
            self.assertTrue(result["ok"], json.dumps(result, ensure_ascii=False))
            actual = result["value"]
            self.assertIn("10 m 风速：缺测", actual["missing"])
            self.assertIn("有效层对不足", actual["missing"])
            self.assertIn("证据不足，无法判定", actual["missing"])
            self.assertNotIn("Infinity", actual["missing"])
            self.assertIn("01:10:00", actual["selected"])
            self.assertIn("证据不足", actual["body"])
            self.assertIn(dataset, actual["link"])
            self.assertIn("height=10", actual["link"])
            self.assertEqual(data["errors"], [])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
