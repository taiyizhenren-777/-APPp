"""从 390 px 工坊入口生成、修改、保存并重新打开一个雷达复盘应用。"""

import json
import subprocess
import unittest

from server_util import Server
import test_ui_flows as ui


# 每一步均走界面控件。重开会重新挂载工坊，按需重新查询 DOM。
PAGE = """
const item = name => document.querySelector('[data-testid="studio-' + name + '"]');
const text = name => item(name)?.textContent.trim() || '';
const wait = async (label, ready) => {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    if (ready()) return;
    await new Promise(resolve => setTimeout(resolve, 80));
  }
  throw Error(label + '，' + location.hash + '，' + (text('error') || text('fatal') || text('result-meta')));
};
const submit = async (prompt, version) => {
  item('prompt').value = prompt;
  item('prompt').dispatchEvent(new Event('input', {bubbles: true}));
  item('compile').click();
  await wait('等待版本 ' + version, () => text('spec-version').startsWith(version + ' ') && !item('compile').disabled);
};
const summary = () => {
  const value = name => item('kpi-' + name).querySelector('.st-kpi-num').textContent.trim();
  return {dataset: item('dataset').selectedOptions[0].textContent, datasetId: item('dataset').value,
          version: text('spec-version').split(' ')[0], threshold: text('spec-threshold'),
          valid: value('coverage'), hits: Number(value('hits')), events: Number(value('events'))};
};
"""


def page_step(label, body):
    return {"label": label, "eval": "(async () => {" + PAGE + body + "})()", "timeout": 45000}


@unittest.skipUnless(ui.CHROME and ui.NODE, "需要 Chrome/Edge 与 Node")
class StudioUiTest(unittest.TestCase):
    def test_saved_metric_rebinds_without_changing_the_original(self):
        server = Server()
        self.addCleanup(server.stop)
        server.wait()
        steps = [
            {"label": "start", "nav": server.base + "/#/studio",
             "wait_for": "document.querySelector('[data-testid=studio-example-shear]:enabled')", "timeout": 45000},
            page_step("复用指标", """
              item('example-shear').click();
              await wait('生成', () => text('spec-version').startsWith('v1 ') && !item('save').disabled);
              item('save').click();
              await wait('保存', () => !item('reuse').hidden);
              const original = item('reopen').href;
              item('reuse').click();
              const q = sel => document.querySelector(sel);
              await wait('组件详情', () => q('.trial-controls select'));
              const select = q('.trial-controls select');
              select.value = Array.from(select.options).find(o => o.textContent.includes('2026-09-01')).value;
              select.dispatchEvent(new Event('change'));
              q('.trial-controls button').click();
              await wait('9 月 1 日复算', () => q('.trial-result .trial-view'));
              const trial = q('.trial-result p').textContent;
              q('.registry-dialog footer button:last-child').click();
              await wait('载入节点', () => q('.wf-heading .primary'));
              const run = () => q('.wf-heading .primary').click();
              run();
              await wait('工作流', () => q('.wf-output .trial-view'));
              const first = q('.wf-output p').textContent;
              q('.wf-output .trial-view').click();
              await wait('核对回放', () => q('.obs-replay[open]'));
              const title = q('.obs-desc').textContent;
              q('.obs-replay [data-back]').click();
              const threshold = q('.wf-snapshot input[aria-label*="阈值"]');
              threshold.value = "0.030";
              threshold.dispatchEvent(new Event('input'));
              await wait('旧数字失效', () => !q('.wf-output'));
              run();
              await wait('改阈值', () => q('.wf-output .trial-view'));
              const revised = q('.wf-output p').textContent;
              location.href = original;
              await wait('回到原版', () => !!item('kpi-events') && text('spec-version').startsWith('v1 '));
              return {trial, first, title, revised, original:summary()};
            """),
        ]
        config = {"chrome": ui.CHROME, "port": ui.free_port(), "origin": server.base,
                  "cookie": server.token, "mobile": {"width": 390, "height": 844}, "steps": steps}
        run = subprocess.run([ui.NODE, ui.RUNNER, json.dumps(config)], capture_output=True, timeout=120)
        self.assertTrue(run.stdout, run.stderr.decode("utf-8", "replace"))
        report = json.loads(run.stdout)
        self.assertTrue(report["ok"], json.dumps(report, ensure_ascii=False, indent=2))
        data = report["results"][-1]["value"]
        self.assertIn("34 次达阈，18 段事件", data["trial"])
        self.assertEqual(data["trial"], data["first"])
        self.assertIn("2026-09-01", data["title"])
        self.assertIn("0 次达阈，0 段事件", data["revised"])
        self.assertIn("2026-09-02", data["original"]["dataset"])
        self.assertEqual(data["original"]["events"], 15)

    def test_projector_replay_links_events_and_readings(self):
        server = Server()
        self.addCleanup(server.stop)
        server.wait()
        steps = [
            {"label": "start", "nav": server.base + "/#/studio",
             "wait_for": "document.querySelector('[data-testid=studio-example-shear]:enabled')", "timeout": 45000},
            page_step("replay", """
              item('example-shear').click();
              await wait('v1', () => text('spec-version').startsWith('v1 ') && !item('compare').disabled);
              item('replay').click();
              const panel = document.querySelector('dialog.obs-replay[open]');
              const find = name => panel.querySelector('[data-' + name + ']');
              const key = name => panel.dispatchEvent(new KeyboardEvent('keydown', {key: name}));
              await document.fonts.ready;
              const view = selector => panel.querySelector(selector).getBoundingClientRect();
              const fits = panel.clientHeight >= panel.scrollHeight && view('.obs-plot').bottom <
                view('.obs-controls').top && view('.obs-legend').bottom < view('.obs-controls').top;
              find('long').click();
              const longest = [find('time').textContent, find('value').textContent, find('segment').textContent];
              find('peak').click();
              const peak = find('time').textContent;
              key('PageDown');
              const next = find('time').textContent;
              key('ArrowRight');
              find('back').click();
              await wait('返回工坊并同步证据', () => !panel.isConnected && text('readout').includes('02:00'));
              return {fits, longest, peak, next};
            """),
        ]
        config = {"chrome": ui.CHROME, "port": ui.free_port(), "origin": server.base,
                  "cookie": server.token, "mobile": {"width": 1280, "height": 720}, "steps": steps}
        run = subprocess.run([ui.NODE, ui.RUNNER, json.dumps(config)], capture_output=True, timeout=120)
        self.assertTrue(run.stdout, run.stderr.decode("utf-8", "replace"))
        report = json.loads(run.stdout)
        self.assertTrue(report["ok"], json.dumps(report, ensure_ascii=False, indent=2))
        data = report["results"][-1]["value"]
        self.assertTrue(data["fits"])
        self.assertIn("04:20", data["longest"][0])
        self.assertIn("0.02070", data["longest"][1])
        self.assertIn("03:50–04:40", data["longest"][2])
        self.assertIn("01:00", data["peak"])
        self.assertIn("01:50", data["next"])

    def test_compare_and_restore_with_a_csv_export(self):
        server = Server()
        self.addCleanup(server.stop)
        server.wait()
        steps = [
            {"label": "start", "nav": server.base + "/#/studio",
             "wait_for": "document.querySelector('[data-testid=studio-example-shear]:enabled')", "timeout": 45000},
            page_step("compare", """
              item('local').checked = true;
              item('example-shear').click();
              await wait('v1', () => text('spec-version').startsWith('v1 ') && !item('compare').disabled);
              item('compare').click();
              const dialog = document.querySelector('dialog.lab[open]');
              const field = dialog.querySelector('[name=threshold]');
              field.value = '0.030';
              field.dispatchEvent(new Event('input', {bubbles:true}));
              const notice = dialog.querySelector('.lab-change').textContent;
              const before = summary();
              dialog.querySelector('[type=submit]').click();
              await wait('v2', () => text('spec-version').startsWith('v2 ') && !item('compare').disabled);
              const revised = summary(), mode = text('compile-mode');
              const changes = ['hits', 'events', 'coverage'].map(k => text('kpi-' + k + '-delta'));
              item('compare').click();
              const high = document.querySelector('dialog.lab[open]');
              for (const [key, value] of Object.entries({
                upper_m: '2970', lower_m: '2956', start_time: '03:50', end_time: '04:40',
              })) {
                const field = high.querySelector('[name=' + key + ']');
                field.value = value;
                field.dispatchEvent(new Event('input', {bubbles:true}));
              }
              high.querySelector('[type=submit]').click();
              await wait('v3', () => text('spec-version').startsWith('v3 ') && !item('compare').disabled);
              item('track').querySelector('[title="查看判据详情"]').click();
              const gap = {history:text('rev-3'), diff:text('result-diff'),
                hits:item('kpi-hits').querySelector('.st-kpi-num').textContent};
              item('rev-1').click();
              await wait('恢复 v1', () => text('spec-version').startsWith('v1 '));
              let csv;
              window.WeatherShell = { saveFile: async request => { csv = request; return true; } };
              item('csv').click();
              await wait('导出 CSV', () => !!csv);
              const lines = csv.content.trim().split(/\\r?\\n/);
              return {before, revised, notice, mode, changes, gap, restored:summary(), mime:csv.mime,
                rows:lines.length-1, hits:lines.filter(line => line.includes('"达阈"')).length};
            """),
        ]
        config = {"chrome": ui.CHROME, "port": ui.free_port(), "origin": server.base,
                  "cookie": server.token, "mobile": {"width": 360, "height": 780}, "steps": steps}
        result = subprocess.run([ui.NODE, ui.RUNNER, json.dumps(config)], capture_output=True, timeout=150)
        self.assertTrue(result.stdout, result.stderr.decode("utf-8", "replace"))
        report = json.loads(result.stdout)
        self.assertTrue(report["ok"], json.dumps(report, ensure_ascii=False, indent=2))
        data = report["results"][-1]["value"]
        self.assertIn("减少 26", data["notice"])
        self.assertEqual(data["mode"], "手动调参")
        self.assertEqual(data["changes"], ["较 v1 减少 26 次", "较 v1 减少 15 段", "与 v1 相同"])
        self.assertIn("有效 0/6，无法判断", data["gap"]["history"])
        self.assertEqual(data["gap"]["diff"].count("无法判断"), 3)
        self.assertEqual(data["gap"]["hits"], "—")
        self.assertEqual(data["before"], data["restored"])
        self.assertEqual((data["before"]["events"], data["revised"]["events"]), (15, 0))
        self.assertEqual((data["mime"], data["rows"], data["hits"]), ("text/csv", 144, 26))

    def test_revise_save_and_reopen_at_390px(self):
        server = Server()
        self.addCleanup(server.stop)
        server.wait()
        steps = [
            {"label": "进入工坊", "nav": server.base + "/#/studio",
             "wait_for": """document.querySelector('[data-testid="studio-page"][aria-busy="false"]') &&
                            document.querySelector('[data-testid="studio-dataset-meta"]')?.textContent.includes('144')""",
             "timeout": 45000},
            page_step("生成 0.020", """
              await submit('分析127米到142米的矢量风切变，阈值0.020 s⁻¹，至少连续1点，全天。', 'v1');
              return summary();
            """),
            page_step("追问 0.030", """
              await submit('只把阈值调至0.030 s⁻¹，保留其他条件。', 'v2');
              return summary();
            """),
            page_step("保存并打开版本", """
              await wait('保存按钮未启用', () => !item('save').disabled);
              item('save').click();
              await wait('未出现已保存应用的入口', () => item('reopen') && !item('reopen').hidden);
              const before = item('page');
              item('reopen').click();
              await wait('保存版本未恢复', () => before !== item('page') && !item('reopen')?.hidden &&
                         item('page')?.getAttribute('aria-busy') === 'false' && text('spec-version').startsWith('v2 '));
              await document.fonts.ready;
              await wait('等待启动画面和保存提示收起', () => !document.querySelector('#launchScreen, #toast.show'));
              await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
              const tabs = [...document.querySelectorAll('#bottomNav button')];
              const navFits = tabs.length === 5 && tabs.every(tab => {
                const icon = tab.querySelector('svg').getBoundingClientRect();
                const text = document.createRange();
                text.selectNodeContents(tab.lastChild);
                const label = text.getBoundingClientRect();
                return icon.bottom <= label.top + 1 && label.height < 20 && tab.scrollWidth <= tab.clientWidth;
              });
              return {...summary(), navFits, hash: location.hash, viewport: document.documentElement.clientWidth,
                      content: document.documentElement.scrollWidth};
            """),
        ]
        config = {"chrome": ui.CHROME, "port": ui.free_port(), "origin": server.base,
                  "cookie": server.token, "mobile": {"width": 390, "height": 844}, "steps": steps}
        result = subprocess.run([ui.NODE, ui.RUNNER, json.dumps(config)], capture_output=True, timeout=240)
        self.assertTrue(result.stdout, result.stderr.decode("utf-8", "replace"))
        report = json.loads(result.stdout)
        self.assertTrue(report["ok"], json.dumps(report, ensure_ascii=False, indent=2))
        first, revised, saved = [step["value"] for step in report["results"][1:]]
        self.assertIn("2026-09-02", first["dataset"])
        self.assertEqual((first["valid"], first["hits"], first["events"]), ("144/144", 26, 15))
        self.assertEqual((revised["valid"], revised["hits"], revised["events"]), ("144/144", 0, 0))
        self.assertIn("0.03", revised["threshold"])
        self.assertEqual(revised["datasetId"], first["datasetId"])
        self.assertEqual({key: saved[key] for key in revised}, revised)
        self.assertRegex(saved["hash"], r"^#/studio\?app=.+")
        self.assertTrue(saved["navFits"], "底栏图标应位于单行标签上方")
        self.assertEqual(saved["viewport"], 390)
        self.assertEqual(saved["content"], saved["viewport"], "重开已保存的应用后出现水平溢出")


if __name__ == "__main__":
    unittest.main()
