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
            formula = Path(temp) / "formula.html"
            subprocess.run([NODE, str(ENGINE_TEST), str(path), str(formula)], check=True, capture_output=True, timeout=30)
            steps = [
                {"label": "open", "nav": path.as_uri(), "wait": 350, "eval":
                 "({points:valid.textContent,hits:hits.textContent,events:count.textContent,"
                 "evidence:reading.innerText,source:originalCode.textContent,scope:scope.textContent})"},
                {"label": "replay", "eval":
                 "document.getElementById('replay').click();"
                 "const panel=document.querySelector('dialog.obs-replay[open]');"
                 "panel.querySelector('[data-long]').click();const segment=panel.querySelector('[data-segment]').textContent;"
                 "const time=panel.querySelector('[data-time]').textContent;const fits=panel.scrollWidth<=innerWidth+1;"
                 "panel.close();({segment,time,fits})"},
                {"label": "select-event", "eval":
                 "document.querySelector('#eventList button').click();reading.querySelector('h3').textContent"},
                {"label": "checks", "eval":
                 "checks.open=true;checkButton.click();({total:checkTotal.innerText,rows:checkRows.rows.length,"
                 "fits:document.documentElement.scrollWidth<=innerWidth+1})"},
                {"label": "compare", "eval":
                 "document.getElementById('compare').click();"
                 "const lab=document.querySelector('dialog.lab[open]');"
                 "const limit=lab.querySelector('input[name=threshold]');limit.value='0.030';"
                 "limit.dispatchEvent(new Event('input',{bubbles:true}));"
                 "const changed=lab.querySelector('.lab-change').textContent;"
                 "const before=count.textContent;lab.querySelector('form').requestSubmit();"
                 "const after=count.textContent;document.getElementById('reset').click();"
                 "({changed,before,after,resetCount:count.textContent})"},
                {"label": "empty", "eval":
                 "rules.elements.start_time.value='01:01';rules.elements.end_time.value='01:02';rules.requestSubmit();"
                 "const emptyChart={points:valid.textContent,hits:hits.textContent,events:count.textContent,"
                 "marks:trace.childElementCount};document.getElementById('reset').click();emptyChart"},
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
                {"label": "single", "eval":
                 "rules.elements.metric.value='wind_speed';rules.elements.metric.dispatchEvent(new Event('change'));"
                 "rules.elements.threshold.value='0.1';rules.requestSubmit();"
                 "({title:document.title,code:currentCode.textContent,scope:scope.textContent,source:originalCode.textContent})"},
                {"label": "formula", "nav": formula.as_uri(), "wait": 300, "eval":
                 "({title:document.title,unit:thresholdUnit.textContent,source:originalCode.textContent,method:method.textContent,"
                 "code:currentCode.textContent,negativeTicks:[...trace.querySelectorAll('text')].some(e=>+e.textContent<0),"
                 "heightOK:[...trace.querySelectorAll('circle')].every(e=>+e.getAttribute('cy')>=11&&+e.getAttribute('cy')<=104)})"},
                {"label": "toggleFormula", "eval":
                 "const selectMetric=v=>{rules.elements.metric.value=v;rules.elements.metric.dispatchEvent(new Event('change'));};"
                 "selectMetric('wind_speed');rules.requestSubmit();const singleCode=currentCode.textContent;"
                 "selectMetric('formula');rules.elements.threshold.value='-0.4';rules.requestSubmit();"
                 "({singleCode,title:document.title,code:currentCode.textContent,scope:scope.textContent,source:originalCode.textContent})"},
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
            self.assertIn("03:50–04:40", data["replay"]["segment"])
            self.assertIn("04:20", data["replay"]["time"])
            self.assertTrue(data["replay"]["fits"])
            self.assertIn("142 m", data["open"]["evidence"])
            self.assertEqual(data["open"]["source"], "风速 < 阈值")
            self.assertTrue(data["select-event"].startswith("2026-09-02 00:"))
            self.assertEqual(data["checks"], {"total": "5 / 5 项通过", "rows": 5, "fits": True})
            self.assertIn("减少 26", data["compare"]["changed"])
            self.assertEqual([data["compare"][k] for k in ("before", "after", "resetCount")], ["15", "0", "15"])
            self.assertEqual(data["empty"], {"points": "0 / 0", "hits": "—", "events": "—", "marks": 0})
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
            self.assertEqual(data["single"]["title"], "风速超阈复盘")
            self.assertIn('"upper_m": null', data["single"]["code"])
            self.assertIn("水平风速", data["single"]["scope"])
            self.assertEqual(data["single"]["source"], "风速 < 阈值")
            self.assertEqual(data["formula"]["title"], "层间风速差复盘")
            self.assertEqual(data["formula"]["unit"], "m/s")
            self.assertIn("high - low", data["formula"]["method"])
            self.assertIn("return analyze(bundle, spec, metric)", data["formula"]["code"])
            self.assertTrue(data["formula"]["negativeTicks"])
            self.assertTrue(data["formula"]["heightOK"])
            self.assertNotIn("formula_label", data["toggleFormula"]["singleCode"])
            self.assertEqual(data["toggleFormula"]["title"], "层间风速差复盘")
            self.assertIn("有符号风速差", data["toggleFormula"]["scope"])
            self.assertIn("-0.4", data["toggleFormula"]["code"])
            self.assertEqual(data["toggleFormula"]["source"], "自定义函数初版")


if __name__ == "__main__":
    unittest.main()
