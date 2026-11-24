import { el, pageShell } from "../ui.js";

export function placeholder({ title, phase, desc, items }) {
  return {
    title,
    async mount(root) {
      const page = el("div", { class: "page" });
      page.appendChild(pageShell(title, desc, { text: phase, cls: "amber" }));
      page.appendChild(el("div", { class: "card" }, [
        el("h3", { class: "card-title", text: "本页计划内容" }),
        el("ul", { class: "feature-list" }, (items || []).map((text) => el("li", { text }))),
        el("div", { class: "empty", text: `当前为骨架版本，将在 ${phase} 实现。` }),
      ]));
      root.appendChild(page);
      return () => {};
    },
  };
}