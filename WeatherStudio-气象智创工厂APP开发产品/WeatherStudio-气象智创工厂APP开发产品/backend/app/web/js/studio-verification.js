import { verifyPhysics } from "./studio-engine.js";
import { el } from "./ui.js";

export function methodPanel(spec, result, selectSample) {
  const items = el("div", { class: "method-checks", "aria-live": "polite" });
  const summary = el("summary", { text: "算法验算" });
  const panel = el("details", { class: "studio-methods" }, [
    summary,
    el("p", { text: "用已知答案的小型风场重新执行本页的计算组件。" }),
    el("button", { class: "btn sm", type: "button", text: "重跑 5 项验算", onclick: rerun }),
    items,
  ]);
  function rerun() {
    const checks = verifyPhysics();
    summary.textContent = `算法验算 · ${checks.filter(c => c.passed).length}/${checks.length} 通过`;
    items.replaceChildren(...checks.map(c => el("div", { class: "method-row" }, [
      el("strong", { text: (c.passed ? "通过 · " : "未通过 · ") + c.name }),
      el("span", { text: "预期 " + c.expected }),
      el("span", { text: "实算 " + c.actual }),
    ])));
  }
  panel.addEventListener("toggle", () => { if (panel.open && !items.childElementCount) rerun(); });
  if (spec.metric === "vector_shear" && result.validCount) {
    const windTurns = result.samples.filter(s => s.hit && s.scalarGradient < spec.threshold);
    const group = el("div", { class: "method-comparison" }, [
      el("strong", { text: "风向对判读的影响" }),
      el("p", { text: `在 ${result.validCount} 对有效观测中，有 ${windTurns.length} 个时次计入风向变化后达到阈值，仅用两层风速差计算则低于阈值。` }),
    ]);
    if (windTurns.length) {
      const sample = windTurns[0];
      group.appendChild(el("button", { type: "button", class: "btn sm", text: "核对 " + sample.time, onclick: () => selectSample(sample.index) }));
    }
    panel.appendChild(group);
  }
  return panel;
}
