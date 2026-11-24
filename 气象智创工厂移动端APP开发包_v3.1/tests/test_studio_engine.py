"""真实样本复算及独立 HTML 在 file:// 下的交互回归。"""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_mobile import CHROME, free_port


HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
ENGINE_TEST = HERE / "test_studio_engine.mjs"


@unittest.skipUnless(NODE, "需要 Node.js 运行公共计算组件")
class StudioEngineTest(unittest.TestCase):
    def test_observations_and_events(self):
        subprocess.run([NODE, str(ENGINE_TEST)], check=True, capture_output=True, timeout=30)

    @unittest.skipUnless(CHROME, "需要桌面浏览器复核独立 HTML")
    def test_standalone_file(self):
        with tempfile.TemporaryDirectory(prefix="ws-standalone-") as temp:
            path = Path(temp) / "report.html"
            subprocess.run([NODE, str(ENGINE_TEST), str(path)], check=True, capture_output=True, timeout=30)
            steps = [
                {"label": "open", "nav": path.as_uri(), "wait": 350, "eval":
                 "({points:valid.textContent,hits:hits.textContent,events:count.textContent,"
                 "evidence:reading.innerText,source:originalCode.textContent,scope:scope.textContent})"},
                {"label": "select-event", "eval":
                 "document.querySelector('#eventList button').click();reading.querySelector('h3').textContent"},
                {"label": "checks", "eval":
                 "checks.open=true;checkButton.click();({total:checkTotal.innerText,rows:checkRows.rows.length,"
                 "fits:document.documentElement.scrollWidth<=innerWidth+1})"},
                {"label": "threshold", "eval":
                 "rules.elements.threshold.value='0.030';rules.requestSubmit();"
                 "({valid:valid.textContent,hits:hits.textContent,events:count.textContent,code:currentCode.textContent})"},
                {"label": "unknown", "eval":
                 "Object.assign(rules.elements.lower_m,{value:'2956'});rules.elements.upper_m.value='2970';"
                 "rules.elements.start_time.value='03:50';rules.elements.end_time.value='04:40';"
                 "rules.requestSubmit();({points:valid.textContent,peak:peak.textContent,note:coverage.textContent})"},
                {"label": "replace", "eval":
                 "(async()=>{const data={kind:'dbs',name:'本地复核样本',heights:[2956,2970],"
                 "times:['2026-09-03 04:00:00'],step_sec:600,metrics:{wind:[[0,7]],dir:[[null,180]]}};"
                 "const dt=new DataTransfer();dt.items.add(new File([JSON.stringify(data)],'new.json'));"
                 "const f=document.getElementById('replace');f.files=dt.files;f.dispatchEvent(new Event('change'));"
                 "const limit=Date.now()+4000;while(!dataset.textContent.includes(data.name)&&Date.now()<limit)"
                 "{await new Promise(r=>setTimeout(r,25));}return {points:valid.textContent,hits:hits.textContent,"
                 "source:dataset.textContent,requests:performance.getEntriesByType('resource')"
                 ".filter(x=>/^https?:/.test(x.name)).length};})()"},
            ]
            config = {"chrome": CHROME, "port": free_port(), "steps": steps,
                      "mobile": {"width": 390, "height": 844}}
            result = subprocess.run([NODE, str(HERE / "cdp_runner.mjs"), json.dumps(config)],
                                    capture_output=True, check=True, timeout=60)
            output = json.loads(result.stdout.decode("utf-8"))
            self.assertEqual(output["errors"], [])
            data = {step["label"]: step["value"] for step in output["results"]}
            self.assertEqual(data["open"]["points"], "144 / 144")
            self.assertEqual(data["open"]["hits"], "26")
            self.assertEqual(data["open"]["events"], "15")
            self.assertIn("142 m", data["open"]["evidence"])
            self.assertEqual(data["open"]["source"], "风速 < 阈值")
            self.assertTrue(data["select-event"].startswith("2026-09-02 00:"))
            self.assertEqual(data["checks"], {"total": "5 / 5 项通过", "rows": 5, "fits": True})
            self.assertEqual(data["threshold"]["hits"], "0")
            self.assertEqual(data["threshold"]["events"], "0")
            self.assertIn("0.03", data["threshold"]["code"])
            self.assertEqual(data["unknown"]["points"], "0 / 6")
            self.assertEqual(data["unknown"]["peak"], "无有效观测")
            self.assertIn("这个时窗", data["unknown"]["note"])
            self.assertEqual(data["replace"]["points"], "1 / 1")
            self.assertEqual(data["replace"]["hits"], "1")
            self.assertIn("本地复核样本", data["replace"]["source"])
            self.assertEqual(data["replace"]["requests"], 0)


if __name__ == "__main__":
    unittest.main()
