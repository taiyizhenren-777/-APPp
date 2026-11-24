import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from server_util import Server  # noqa: E402

from test_ui import CHROME, NODE, RUNNER, free_port, in_page_wait  # noqa: E402


@unittest.skipUnless(CHROME and NODE, "缺少 Edge/Chrome 或 Node，跳过浏览器交互测试")
class UiFlowTest(unittest.TestCase):
    def run_steps(self, base, steps, cookie=""):
        payload = {"chrome": CHROME, "port": free_port(), "origin": base,
                   "cookie": cookie, "steps": steps}
        try:
            proc = subprocess.run(
                [NODE, RUNNER, json.dumps(payload, ensure_ascii=False)],
                capture_output=True, timeout=300,
            )
        except subprocess.TimeoutExpired:
            self.fail(f"cdp_runner 超时（300s）；浏览器：{CHROME}；步骤：{[s['label'] for s in steps]}")
        stdout = proc.stdout.decode("utf-8", "replace")
        stderr = proc.stderr.decode("utf-8", "replace").strip()
        self.assertTrue(stdout, f"cdp_runner 无输出（退出码 {proc.returncode}）：{stderr[-2000:]}")
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            self.fail(f"cdp_runner 输出不是 JSON（退出码 {proc.returncode}）：{stdout[:1000]}\n{stderr[-2000:]}")
        return data

    def require(self, data, label):
        """取步骤值；步骤缺失或失败时报告该步骤的名称与错误。"""
        for item in data.get("results", []):
            if item.get("label") == label:
                self.assertTrue(item.get("ok"), f"步骤 {label!r} 失败：{item.get('error')}")
                return item.get("value")
        self.fail(f"步骤 {label!r} 未执行（已执行：{[r.get('label') for r in data.get('results', [])]}）")

    def test_end_to_end_ui(self):
        server = Server()
        try:
            server.wait()
            base = server.base
            wait = in_page_wait()
            steps = [
                {"label": "home", "nav": base + "/#/home",
                 "wait_for": "!!document.querySelector('#view .page-title')",
                 "timeout": 40000,
                 "eval": "document.querySelector('.page-title').textContent"},
                {"label": "create-plan", "eval":
                 "(async()=>{const r=await fetch('/api/plans',{method:'POST',"
                 "headers:{'Content-Type':'application/json'},"
                 "body:JSON.stringify({title:'CDP 跳转港口',link_page:'/bizapp',"
                 "link_params:{scenario:'port'}})});return (await r.json()).ok;})()"},
                # 重新导航会重新拉取计划；用条件等到目标计划渲染出来
                {"label": "home2", "nav": base + "/#/home?refresh=1",
                 "wait_for": "[...document.querySelectorAll('.plan-item')]"
                             ".some(x=>x.textContent.includes('CDP 跳转港口'))",
                 "timeout": 40000,
                 "eval": "[...document.querySelectorAll('.plan-item')]"
                         ".some(x=>x.textContent.includes('CDP 跳转港口'))"},
                {"label": "follow-link", "eval":
                 "(async()=>{" + wait +
                 "const a=[...document.querySelectorAll('.plan-item a')]"
                 ".find(x=>x.textContent.includes('CDP 跳转港口'));if(!a)throw new Error('未找到计划链接');"
                 "a.click();"
                 "const desc=await wait(()=>{const d=document.querySelector('#view .page-desc');"
                 "return d&&d.textContent.includes('帧')?d.textContent:null;});"
                 "return location.hash+' | '+desc;})()"},
                {"label": "click-frame-72", "eval":
                 "(async()=>{" + wait +
                 "const cells=await wait(()=>document.querySelectorAll('.window-cell').length>72"
                 "&&document.querySelectorAll('.window-cell'));"
                 "cells[72].click();"
                 "return await wait(()=>{const d=document.querySelector('#view .page-desc');"
                 "return d&&d.textContent.includes('帧 73/')?d.textContent:null;});})()"},
                {"label": "lower-wind-threshold", "eval":
                 "(async()=>{" + wait +
                 "const s=document.querySelectorAll('#view .rules input[type=range]')[0];"
                 "if(!s)throw new Error('未找到风速阈值滑块');"
                 "s.value='5';s.dispatchEvent(new Event('input',{bubbles:true}));"
                 "return await wait(()=>document.querySelectorAll('.alert-row').length>0"
                 "&&document.querySelectorAll('.alert-row').length);})()"},
                {"label": "briefing", "eval":
                 "(async()=>{" + wait +
                 "const btn=[...document.querySelectorAll('#view button')]"
                 ".find(b=>b.textContent.includes('生成值班简报'));"
                 "if(!btn)throw new Error('未找到生成值班简报按钮');btn.click();"
                 "const textarea=await wait(()=>document.querySelector('.modal textarea'));"
                 "const t=document.querySelector('.modal h3')?.textContent||'';"
                 "const v=textarea.value||'';"
                 "[...document.querySelectorAll('.modal button')]"
                 ".find(b=>b.textContent==='关闭')?.click();"
                 "return t+'\\n'+v;})()"},
                {"label": "generate", "eval":
                 "(async()=>{" + in_page_wait(20000) +
                 "location.hash='#/generate';"
                 "const card=await wait(()=>document.querySelector('#view .preset-card'));"
                 "card.click();"
                 "const btn=await wait(()=>[...document.querySelectorAll('#view button')]"
                 ".find(b=>b.textContent==='生成应用'));btn.click();"
                 "await wait(()=>document.querySelectorAll('.step-row').length>=12);"
                 "const save=await wait(()=>[...document.querySelectorAll('#view button')]"
                 ".find(b=>b.textContent==='保存应用'));"
                 "return JSON.stringify({steps:document.querySelectorAll('.step-row').length,"
                 "ready:Boolean(save)});})()"},
                {"label": "save-app", "eval":
                 "(async()=>{" + wait +
                 "const save=[...document.querySelectorAll('#view button')]"
                 ".find(b=>b.textContent==='保存应用');if(!save)throw new Error('未找到保存应用按钮');"
                 "save.click();"
                 "return await wait(async()=>{const res=await (await fetch('/api/apps')).json();"
                 "return res.data.items.length>0&&res.data.items.length;});})()"},
                {"label": "preview", "eval":
                 "(async()=>{" + in_page_wait(20000) +
                 "const res=await (await fetch('/api/apps')).json();"
                 "const id=res.data.items[0].id;location.hash='#/preview?app='+id;"
                 "return await wait(()=>document.querySelectorAll('#view canvas').length>0"
                 "&&document.querySelectorAll('#view canvas').length);})()"},
                {"label": "workflow", "nav": base + "/#/workflow",
                 "wait_for": "!!document.querySelector('#wfComponent')",
                 "eval": """(() => {
                    const button = title => [...document.querySelectorAll('#view button')].find(b => b.textContent === title);
                    for (const component of ['dbs-csv-reader','radar-data-qc','wind-shear-analyzer']) {
                        const select = document.querySelector('#wfComponent');
                        select.value = component;
                        if (select.value !== component) throw Error('找不到组件 ' + component);
                        button('添加节点').click();
                    }
                    for (const [from,to] of [['n1','n2'],['n2','n3']]) {
                        document.querySelector('#wfFrom').value = from;
                        document.querySelector('#wfTo').value = to;
                        button('添加连线').click();
                    }
                    return [...document.querySelectorAll('#view .edge-row .mono')].map(node => node.textContent);
                 })()"""},
                {"label": "run-workflow", "eval":
                 "(async()=>{" + wait +
                 "const run=[...document.querySelectorAll('#view button')].find(b=>b.textContent.includes('运行工作流'));"
                 "run.click();return await wait(()=>{const pre=document.querySelector('.result-pre');"
                 "return pre&&pre.textContent.includes('执行顺序')&&pre.textContent;});})()"},
                # 助手：离线回答要给出当前数据集的真实统计值与来源口径，而不是空泛的“未联网”
                {"label": "assistant-expected", "eval":
                 "(async()=>{const [home,settings]=await Promise.all(['/api/home','/api/settings']"
                 ".map(path=>fetch(path).then(r=>r.json())));const llm=settings.data.llm;"
                 "return {name:home.data.dataset.name,latest:home.data.latest,ready:llm.ready,reason:llm.reason};})()"},
                {"label": "assistant", "eval":
                 "(async()=>{" + in_page_wait(30000) +
                 "location.hash='#/home';"
                 "const input=await wait(()=>document.querySelector('#assistant textarea'));"
                 "input.value='分析当前数据';"
                 "input.dispatchEvent(new Event('input',{bubbles:true}));"
                 "[...document.querySelectorAll('#assistant button')]"
                 ".find(b=>b.textContent==='发送').click();"
                 "const msgs=await wait(()=>{const list=document.querySelectorAll("
                 "'#assistant .msg.assistant:not(.thinking) .msg-body');return list.length>0&&list;});"
                 "const last=msgs[msgs.length-1];"
                 "await wait(()=>last.querySelector('strong')&&last.textContent.includes('本地规则整理'));"
                 "return last.textContent;})()"},
                {"label": "settings-backup", "eval":
                 "(async()=>{" + in_page_wait(20000) +
                 "const before=(await (await fetch('/api/backups')).json()).data.items.length;"
                 "location.hash='#/settings';"
                 "const btn=await wait(()=>document.getElementById('btnBackup'));btn.click();"
                 "return await wait(async()=>{const n=(await (await fetch('/api/backups')).json())"
                 ".data.items.length;return n>before&&n;});})()"},
            ]
            data = self.run_steps(base, steps, server.token)

            # 先暴露步骤级失败（含浏览器异常），再逐条核对业务断言
            failed = [r for r in data.get("results", []) if not r.get("ok")]
            self.assertEqual(failed, [], f"步骤失败：{failed}\n浏览器错误：{data.get('errors')}")
            self.assertEqual(data.get("errors"), [], data.get("errors"))

            home = self.require(data, "home")
            self.assertTrue(home.startswith("上午") or "今天" in home, home)
            self.assertTrue(self.require(data, "create-plan"))
            self.assertTrue(self.require(data, "home2"))

            follow = self.require(data, "follow-link")
            self.assertTrue(follow.startswith("#/bizapp?scenario=port"), follow)
            self.assertIn("港口", follow)
            frame = self.require(data, "click-frame-72")
            self.assertIn("帧 73/144", frame)
            self.assertGreaterEqual(self.require(data, "lower-wind-threshold"), 1)

            briefing = self.require(data, "briefing")
            self.assertIn("值班气象简报", briefing)
            self.assertIn("建议", briefing)

            generated = json.loads(self.require(data, "generate"))
            self.assertEqual(generated["steps"], 12, generated)
            self.assertTrue(generated["ready"], generated)
            self.assertGreaterEqual(self.require(data, "save-app"), 1)
            self.assertGreaterEqual(self.require(data, "preview"), 1)
            self.assertEqual(self.require(data, "workflow"), ["n1 → n2", "n2 → n3"])
            run = self.require(data, "run-workflow")
            self.assertIn("执行顺序", run)
            self.assertIn("n1 → n2 → n3", run)
            self.assertIn("[n3] wind-shear-analyzer", run)
            self.assertIn('"max_shear"', run)

            # 助手离线回答：核对当前数据集名称、最新帧时间和真实分析数值，
            # 并说明来源口径（本轮离线理由：AI 服务不可用）
            expected = self.require(data, "assistant-expected")
            answer = self.require(data, "assistant")
            latest = expected.get("latest") or {}
            self.assertTrue(expected.get("name"), expected)
            self.assertIn("当前数据集", answer)
            self.assertIn(expected["name"], answer)
            self.assertTrue(latest["time"])
            self.assertIn(latest["time"], answer)
            self.assertIn("%.1f m/s" % latest["wind_127"], answer)
            self.assertIn("最大 %.1f m/s" % latest["wind_max"], answer)
            self.assertFalse(expected["ready"])
            self.assertTrue(expected["reason"])
            self.assertIn(expected["reason"], answer)
            self.assertIn("本地规则整理", answer)
            self.assertIn("本轮未联网取数", answer)

            self.assertGreaterEqual(self.require(data, "settings-backup"), 1)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
