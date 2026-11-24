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


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


@unittest.skipUnless(CHROME and NODE, "缺少 Chrome 或 Node，跳过浏览器交互测试")
class UiFlowTest(unittest.TestCase):
    def run_steps(self, base, steps, cookie=""):
        payload = {"chrome": CHROME, "port": free_port(), "origin": base, "cookie": cookie, "steps": steps}
        proc = subprocess.run(
            [NODE, RUNNER, json.dumps(payload, ensure_ascii=False)],
            capture_output=True, timeout=300,
        )
        self.assertTrue(proc.stdout, proc.stderr.decode("utf-8", "replace")[:2000])
        data = json.loads(proc.stdout.decode("utf-8", "replace"))
        return data

    def test_end_to_end_ui(self):
        server = Server()
        try:
            server.wait()
            base = server.base
            steps = [
                {"label": "home", "nav": base + "/#/home", "wait": 2000,
                 "eval": "document.querySelector('.page-title').textContent"},
                {"label": "create-plan", "eval":
                 "(async()=>{const r=await fetch('/api/plans',{method:'POST',"
                 "headers:{'Content-Type':'application/json'},"
                 "body:JSON.stringify({title:'CDP 跳转港口',link_page:'/bizapp',"
                 "link_params:{scenario:'port'}})});return (await r.json()).ok;})()"},
                {"label": "home2", "nav": base + "/#/home?refresh=1", "wait": 2000,
                 "eval": "[...document.querySelectorAll('.plan-item')]"
                         ".some(x=>x.textContent.includes('CDP 跳转港口'))"},
                {"label": "follow-link", "eval":
                 "(async()=>{const a=[...document.querySelectorAll('.plan-item a')]"
                 ".find(x=>x.textContent.includes('CDP 跳转港口'));if(!a)return 'no-link';"
                 "a.click();await new Promise(r=>setTimeout(r,1600));"
                 "return location.hash+' | '+(document.querySelector('.page-desc')?.textContent||'');})()"},
                {"label": "click-frame-72", "eval":
                 "(async()=>{document.querySelectorAll('.window-cell')[72].click();"
                 "await new Promise(r=>setTimeout(r,700));"
                 "return document.querySelector('.page-desc').textContent;})()"},
                {"label": "lower-wind-threshold", "eval":
                 "(async()=>{const s=document.querySelectorAll('.rules input[type=range]')[0];"
                 "s.value='5';s.dispatchEvent(new Event('input',{bubbles:true}));"
                 "await new Promise(r=>setTimeout(r,600));"
                 "return document.querySelectorAll('.alert-row').length;})()"},
                {"label": "briefing", "eval":
                 "(async()=>{[...document.querySelectorAll('button')]"
                 ".find(b=>b.textContent.includes('生成值班简报')).click();"
                 "await new Promise(r=>setTimeout(r,400));"
                 "const t=document.querySelector('.modal h3')?.textContent||'';"
                 "const v=document.querySelector('.modal textarea')?.value||'';"
                 "[...document.querySelectorAll('.modal button')]"
                 ".find(b=>b.textContent==='关闭')?.click();"
                 "return t.includes('值班气象简报')&&v.includes('建议');})()"},
                {"label": "generate", "eval":
                 "(async()=>{location.hash='#/generate';"
                 "await new Promise(r=>setTimeout(r,1600));"
                 "document.querySelector('.preset-card').click();"
                 "await new Promise(r=>setTimeout(r,300));"
                 "[...document.querySelectorAll('button')]"
                 ".find(b=>b.textContent==='生成应用').click();"
                 "const t0=Date.now();"
                 "while(document.querySelectorAll('.step-row').length<12"
                 "&&Date.now()-t0<15000){await new Promise(r=>setTimeout(r,200));}"
                 "return document.querySelectorAll('.step-row').length;})()"},
                {"label": "save-app", "eval":
                 "(async()=>{[...document.querySelectorAll('button')]"
                 ".find(b=>b.textContent==='保存应用').click();"
                 "await new Promise(r=>setTimeout(r,1200));"
                 "const res=await (await fetch('/api/apps')).json();"
                 "return res.data.items.length;})()"},
                {"label": "preview", "eval":
                 "(async()=>{const res=await (await fetch('/api/apps')).json();"
                 "const id=res.data.items[0].id;location.hash='#/preview?app='+id;"
                 "await new Promise(r=>setTimeout(r,2600));"
                 "return document.querySelectorAll('canvas').length;})()"},
                {"label": "workflow", "eval":
                 "(async()=>{location.hash='#/workflow';"
                 "await new Promise(r=>setTimeout(r,1500));"
                 "const add=async()=>{[...document.querySelectorAll('button')]"
                 ".find(b=>b.textContent==='添加节点').click();"
                 "await new Promise(r=>setTimeout(r,300));};"
                 "await add();await add();await add();"
                 "const link=async(a,b)=>{const f=document.querySelector('#wfFrom'),"
                 "t=document.querySelector('#wfTo');f.value=a;t.value=b;"
                 "[...document.querySelectorAll('button')]"
                 ".find(x=>x.textContent==='添加连线').click();"
                 "await new Promise(r=>setTimeout(r,300));};"
                 "await link('n1','n2');await link('n2','n3');"
                 "[...document.querySelectorAll('button')]"
                 ".find(b=>b.textContent.includes('运行工作流')).click();"
                 "await new Promise(r=>setTimeout(r,1000));"
                 "return document.querySelector('.result-pre').textContent;})()"},
                {"label": "assistant", "eval":
                 "(async()=>{location.hash='#/home';"
                 "await new Promise(r=>setTimeout(r,1200));"
                 "const input=document.querySelector('#assistant textarea');"
                 "input.value='分析当前数据';"
                 "input.dispatchEvent(new Event('input',{bubbles:true}));"
                 "[...document.querySelectorAll('#assistant button')]"
                 ".find(b=>b.textContent==='发送').click();"
                 "await new Promise(r=>setTimeout(r,2800));"
                 "const msgs=document.querySelectorAll('.msg.assistant .msg-body');"
                 "return msgs.length?msgs[msgs.length-1].textContent:'';})()"},
                {"label": "settings-backup", "eval":
                 "(async()=>{location.hash='#/settings';"
                 "await new Promise(r=>setTimeout(r,1400));"
                 "[...document.querySelectorAll('button')]"
                 ".find(b=>b.textContent==='立即备份').click();"
                 "await new Promise(r=>setTimeout(r,1600));"
                 "return document.querySelectorAll('.backup-row').length;})()"},
            ]
            data = self.run_steps(base, steps, server.token)
            results = {item["label"]: item for item in data["results"]}

            self.assertTrue(results["home"]["value"].startswith("上午") or
                            "今天" in results["home"]["value"], results["home"])
            self.assertTrue(results["follow-link"]["value"].startswith("#/bizapp?scenario=port"),
                            results["follow-link"])
            self.assertIn("港口", results["follow-link"]["value"])
            self.assertIn("帧 73/144", results["click-frame-72"]["value"])
            self.assertGreaterEqual(results["lower-wind-threshold"]["value"], 1)
            self.assertTrue(results["briefing"]["value"])
            self.assertEqual(results["generate"]["value"], 12)
            self.assertGreaterEqual(results["save-app"]["value"], 1)
            self.assertGreaterEqual(results["preview"]["value"], 1)
            self.assertIn("执行顺序", results["workflow"]["value"])
            self.assertIn("未联网", results["assistant"]["value"])
            self.assertGreaterEqual(results["settings-backup"]["value"], 1)
            self.assertEqual(data["errors"], [])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()