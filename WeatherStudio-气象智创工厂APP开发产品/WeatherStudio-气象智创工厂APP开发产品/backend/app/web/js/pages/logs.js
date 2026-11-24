import * as api from "../api.js";
import { el, toast, confirmDialog, fmtBytes } from "../ui.js";

const LEVELS = ["", "INFO", "WARN", "ERROR"];

function csvCell(value) {
  const text = String(value == null ? "" : value);
  return /[",\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

export default {
  title: "运行日志",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    const ui = { level: "", keyword: "", items: [], total: 0 };

    async function load() {
      const params = new URLSearchParams({ limit: "200" });
      if (ui.level) params.set("level", ui.level);
      if (ui.keyword) params.set("q", ui.keyword);
      const data = await api.get("/api/logs?" + params.toString());
      ui.items = data.items;
      ui.total = data.total;
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildTable());
    }

    function buildHead() {
      const level = el("select", { class: "input", style: "max-width:140px" },
        LEVELS.map((value) => option(value, value || "全部级别", ui.level)));
      level.addEventListener("change", async () => {
        ui.level = level.value;
        await reload();
      });
      const search = el("input", { class: "input", placeholder: "搜索动作 / 详情", style: "max-width:260px" });
      search.value = ui.keyword;
      search.addEventListener("keydown", async (event) => {
        if (event.key === "Enter") {
          ui.keyword = search.value.trim();
          await reload();
        }
      });
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "运行日志" }),
          el("p", { class: "page-desc", text: `共 ${ui.total} 条，显示最近 ${ui.items.length} 条。` }),
        ]),
        el("div", { class: "toolbar" }, [
          level, search,
          el("button", { class: "btn", text: "刷新", onclick: reload }),
          el("button", { class: "btn", text: "导出 CSV", onclick: exportCsv }),
          el("button", { class: "btn danger", text: "清空", onclick: clearLogs }),
        ]),
      ]);
    }

    function buildTable() {
      const tbody = el("tbody", {}, ui.items.map((item) =>
        el("tr", {}, [
          el("td", { class: "mono small", text: item.ts.replace("T", " ") }),
          el("td", {}, [el("span", { class: `tag ${item.level === "ERROR" ? "amber" : ""}`, text: item.level })]),
          el("td", { class: "small", text: item.module }),
          el("td", { class: "small", text: item.action }),
          el("td", { class: "small", text: item.result }),
          el("td", { class: "num mono", text: String(item.duration_ms) }),
          el("td", { class: "small muted", text: (item.detail || "").slice(0, 120) }),
        ])));
      if (!ui.items.length) {
        tbody.appendChild(el("tr", {}, [
          el("td", { colspan: "7" }, [el("div", { class: "empty", text: "没有日志。" })]),
        ]));
      }
      return el("div", { class: "card" }, [
        el("div", { class: "table-wrap" }, [
          el("table", { class: "table" }, [
            el("thead", {}, [el("tr", {}, ["时间", "级别", "模块", "动作", "结果", "耗时ms", "详情"]
              .map((text) => el("th", { text })))]),
            tbody,
          ]),
        ]),
      ]);
    }

    async function reload() {
      try {
        await load();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    function exportCsv() {
      const link = document.createElement("a");
      link.href = "/api/logs/export";
      link.download = "运行日志.csv";
      link.click();
      toast("已导出 CSV", "ok");
    }

    async function clearLogs() {
      const ok = await confirmDialog("清空日志", "会删除全部运行日志，确定？", "清空");
      if (!ok) return;
      try {
        await api.del("/api/logs");
        toast("已清空", "ok");
        await reload();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    try {
      await load();
    } catch (err) {
      page.appendChild(el("div", { class: "page-error", text: "加载失败：" + err.message }));
      return () => {};
    }
    draw();
    return () => {
      const modalRoot = document.getElementById("modalRoot");
      if (modalRoot) modalRoot.innerHTML = "";
    };
  },
};

function option(value, label, selected) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  if (String(selected) === String(value)) node.selected = true;
  return node;
}