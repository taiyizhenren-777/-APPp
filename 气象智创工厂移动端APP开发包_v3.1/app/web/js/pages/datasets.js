import * as api from "../api.js";
import { state } from "../store.js";
import {
  el, toast, confirmDialog, promptDialog, openModal, fmtBytes,
} from "../ui.js";

const KIND_LABEL = { dbs: "垂直廓线", scan: "扫描", series: "序列" };

function pct(value) {
  return `${(Number(value || 0) * 100).toFixed(1)}%`;
}

function shortRange(item) {
  if (!item.time_start) return "--";
  const start = item.time_start.slice(5, 16);
  if (!item.time_end || item.time_start === item.time_end) return start;
  if (item.time_start.slice(0, 10) === item.time_end.slice(0, 10)) {
    return `${start} ~ ${item.time_end.slice(11, 16)}`;
  }
  return `${start} ~ ${item.time_end.slice(5, 16)}`;
}

export default {
  title: "数据管理",
  async mount(root) {
    const page = el("div", { class: "page dataset-library" });
    root.appendChild(page);

    let rows = [];
    let currentId = state.bootstrap?.current_dataset?.id || "";

    async function load() {
      const data = await api.get("/api/datasets");
      rows = data.items || [];
      if (state.bootstrap?.current_dataset) {
        currentId = state.bootstrap.current_dataset.id;
      }
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildOverview());
      page.appendChild(buildTable());
    }

    function buildHead() {
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "数据管理" }),
          el("p", {
            class: "page-desc",
            text: "导入 CSV、Excel、DBS 或 PPI JSON。保留实测零值，单独标记缺测。",
          }),
        ]),
        el("div", { class: "toolbar" }, [
          el("button", { class: "btn primary", text: "导入数据", onclick: () => openImport() }),
        el("button", { class: "btn", text: "从网址导入", onclick: openUrlImport }),
        el("button", { class: "btn", text: "城市风温", onclick: importCity }),
        el("button", { class: "btn", text: "在线数据源", onclick: showSources }),
        el("button", { class: "btn", text: "恢复内置数据", onclick: restoreBuiltin }),
        ]),
      ]);
    }

    function buildOverview() {
      const total = rows.length;
      const builtin = rows.filter((item) => item.origin === "builtin").length;
      const current = rows.find((item) => item.id === currentId);
      return el("div", { class: "card" }, [
        el("div", { class: "stat-row" }, [
          stat("数据集总数", String(total)),
          stat("内置 / 导入", `${builtin} / ${total - builtin}`),
          stat("垂直廓线", String(rows.filter((item) => item.kind === "dbs").length)),
          stat("扫描", String(rows.filter((item) => item.kind === "scan").length)),
          stat("当前数据集", current ? current.name : "未选择"),
        ]),
      ]);
    }

    function stat(label, value) {
      return el("div", { class: "stat" }, [
        el("div", { class: "label", text: label }),
        el("div", { class: "value", text: value, title: value }),
      ]);
    }

    function buildTable() {
      const sorted = [...rows].sort((a, b) => {
        if (a.id === currentId) return -1;
        if (b.id === currentId) return 1;
        return String(b.created_at).localeCompare(String(a.created_at));
      });
      const tbody = el("tbody");
      if (!sorted.length) {
        tbody.appendChild(el("tr", {}, [
          el("td", { colspan: "8" }, [el("div", { class: "empty", text: "还没有数据集" })]),
        ]));
      }
      for (const item of sorted) tbody.appendChild(buildRow(item));

      return el("div", { class: "card dataset-list" }, [
        el("div", { class: "table-wrap" }, [
          el("table", { class: "table" }, [
            el("thead", {}, [el("tr", {}, [
              el("th", { text: "名称" }),
              el("th", { text: "类型" }),
              el("th", { text: "来源" }),
              el("th", { text: "规模" }),
              el("th", { text: "时间范围" }),
              el("th", { text: "高度 / 距离" }),
              el("th", { text: "缺测率" }),
              el("th", { text: "操作" }),
            ])]),
            tbody,
          ]),
        ]),
      ]);
    }

    function buildRow(item) {
      const isCurrent = item.id === currentId;
      const actions = el("div", { class: "actions" }, [
        el("button", {
          class: "btn sm",
          text: isCurrent ? "当前" : "设为当前",
          disabled: isCurrent,
          onclick: () => setCurrent(item),
        }),
        item.kind === "dbs" ? el("a", { class: "btn sm", text: "生成应用",
          href: "#/studio?dataset=" + encodeURIComponent(item.id) }) : null,
        el("button", { class: "btn sm", text: "详情", onclick: () => showDetail(item) }),
        el("button", { class: "btn sm", text: "改名", onclick: () => rename(item) }),
        el("button", { class: "btn sm danger", text: "删除", onclick: () => remove(item) }),
      ]);
      return el("tr", { class: isCurrent ? "is-current" : "" }, [
        el("td", {}, [
          el("div", { text: item.name, style: "font-weight:600" }),
          el("div", { class: "small muted", text: `#${item.id}` }),
        ]),
        el("td", {}, [el("span", { class: "tag sky", text: KIND_LABEL[item.kind] || item.kind })]),
        el("td", {}, [
          el("span", {
            class: `tag ${item.origin === "builtin" ? "green" : "amber"}`,
            text: item.origin === "builtin" ? "内置" : "导入",
          }),
        ]),
        el("td", { class: "num", "data-label": "规模", text: `${item.rows} × ${item.cols}` }),
        el("td", { class: "mono small", "data-label": "时间", text: shortRange(item) }),
        el("td", {
          class: "small", "data-label": "高度 / 距离",
          text: item.height_min != null ? `${item.height_min} ~ ${item.height_max}` : "--",
        }),
        el("td", { class: "num", "data-label": "缺测率", text: pct(item.missing_rate) }),
        el("td", {}, [actions]),
      ]);
    }

    async function setCurrent(item) {
      try {
        await api.post(`/api/datasets/${item.id}/current`);
        currentId = item.id;
        if (state.bootstrap) state.bootstrap.current_dataset = item;
        const chip = document.getElementById("btnCurrentDataset");
        if (chip) {
          chip.textContent = item.name;
          chip.title = `当前数据集：${item.name}`;
        }
        toast(`已设为当前数据集：${item.name}`, "ok");
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    async function rename(item) {
      const name = await promptDialog("重命名数据集", "新名称", item.name);
      if (!name || name === item.name) return;
      try {
        await api.patch(`/api/datasets/${item.id}`, { name });
        toast("已改名", "ok");
        await load();
        draw();
      } catch (err) {
        toast(err.message, "error", 4000);
      }
    }

    async function remove(item) {
      const ok = await confirmDialog(
        "删除数据集",
        item.origin === "builtin"
          ? `「${item.name}」是内置数据，删除后可用「恢复内置数据」找回。确定删除？`
          : `「${item.name}」删除后无法恢复（备份里可能还有）。确定删除？`,
        "删除",
      );
      if (!ok) return;
      try {
        await api.del(`/api/datasets/${item.id}`);
        if (currentId === item.id) {
          currentId = "";
          if (state.bootstrap) state.bootstrap.current_dataset = null;
          const chip = document.getElementById("btnCurrentDataset");
          if (chip) chip.textContent = "未选择数据";
        }
        toast("已删除", "ok");
        await load();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    async function showDetail(item) {
      try {
        const detail = await api.get(`/api/datasets/${item.id}`);
        const stats = detail.stats_json || {};
        const pairs = [
          ["名称", detail.name],
          ["类型", KIND_LABEL[detail.kind] || detail.kind],
          ["来源", detail.origin === "builtin" ? "内置" : "导入"],
          ["规模", `${detail.rows} 行 × ${detail.cols} 列`],
          ["时间范围", `${detail.time_start || "--"} ~ ${detail.time_end || "--"}`],
          ["步长", detail.step_sec ? `${detail.step_sec} 秒` : "--"],
          ["高度 / 距离", detail.height_min != null ? `${detail.height_min} ~ ${detail.height_max}` : "--"],
          ["缺测率", pct(detail.missing_rate)],
          ["指标", (detail.metrics || []).join("、") || "--"],
          ["序列", (detail.series || []).join("、") || "--"],
          ["源文件", detail.source_path || "--"],
          ["文件大小", fmtBytes(detail.file_size)],
          ["风速均值", stats.wind_mean != null ? `${stats.wind_mean} m/s` : "--"],
          ["风速最大", stats.wind_max != null ? `${stats.wind_max} m/s` : "--"],
        ];
        const body = el("div", { class: "kv" },
          pairs.flatMap(([key, value]) => [
            el("dt", { text: key }),
            el("dd", { text: value == null ? "--" : String(value) }),
          ]));
        const footer = [el("button", {
          class: "btn primary", text: "关闭", onclick: () => modal.close(),
        })];
        const modal = openModal({ title: "数据集详情", body, footer, width: "min(640px, 92vw)" });
      } catch (err) {
        toast(err.message, "error");
      }
    }

    async function restoreBuiltin() {
      const ok = await confirmDialog("恢复内置数据", "会补回缺失的内置数据集，不会动你自己导入的数据。");
      if (!ok) return;
      try {
        const result = await api.post("/api/datasets/restore-builtin");
        toast(result.added ? `已恢复 ${result.added} 个内置数据集` : "内置数据完整，无需恢复", "ok");
        await load();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    function openUrlImport() {
      const url = el("input", { class: "input", placeholder: "https://example.com/data.csv" });
      const name = el("input", { class: "input", placeholder: "数据集名称（可选）" });
      const error = el("div", { class: "auth-error" });
      const button = el("button", { class: "btn primary", text: "下载并导入" });
      const modal = openModal({
        title: "从网址导入",
        width: "min(640px, 94vw)",
        body: el("div", { class: "wizard" }, [
          el("div", { class: "field" }, [el("label", { text: "文件直链" }), url]),
          el("div", { class: "field" }, [el("label", { text: "名称（可选）" }), name]),
          el("p", { class: "small muted",
            text: "只允许公网地址；单文件 ≤ 50MB；自动识别 CSV / JSON / Excel 与列。" }),
          error,
        ]),
        footer: [
          el("button", { class: "btn", text: "取消", onclick: () => modal.close() }),
          button,
        ],
      });
      button.addEventListener("click", async () => {
        inFlight(button, true);
        error.textContent = "";
        try {
          const result = await api.post("/api/datasets/import-url", {
            url: url.value.trim(),
            name: name.value.trim() || null,
          });
          modal.close();
          toast(`已导入：${result.dataset.name}（${result.dataset.rows} 行）`, "ok", 4000);
          await load();
          draw();
        } catch (err) {
          error.textContent = err.message;
          inFlight(button, false);
        }
      });
    }

    async function importCity() {
      const city = (state.bootstrap?.settings?.home_city) || "青岛";
      try {
        const result = await api.post("/api/datasets/import-city", { city });
        toast(`已导入 ${result.dataset.name}（${result.hours} 小时）`, "ok", 4000);
        await load();
        draw();
      } catch (err) {
        toast(err.message, "error", 5000);
      }
    }

    async function showSources() {
      try {
        const data = await api.get("/api/online/sources");
        const body = el("div", { class: "wizard" }, (data.items || []).map((item) =>
          el("div", { class: "source-row" }, [
            el("a", { href: item.url, target: "_blank", rel: "noopener noreferrer", text: item.name }),
            el("div", { class: "small muted", text: item.note }),
            el("div", { class: "small muted", text: "标签：" + (item.tags || []).join("、") }),
          ])));
        openModal({
          title: "在线数据源",
          width: "min(680px, 94vw)",
          body,
          footer: [el("button", { class: "btn", text: "关闭", onclick: () => document.getElementById("modalRoot").innerHTML = "" })],
        });
      } catch (err) {
        toast(err.message, "error");
      }
    }

    function inFlight(button, busy) {
      button.disabled = busy;
      button.textContent = busy ? "下载中…" : "下载并导入";
    }

    // ------------------------------------------------------------------
    // 导入向导
    // ------------------------------------------------------------------
    function openImport() {
      const ui = { preview: null, kind: "dbs_wide", mapping: {}, name: "" };
      const body = el("div", { class: "wizard" });
      const fileInput = el("input", { type: "file", accept: ".csv,.xlsx,.xlsm,.json", class: "input" });
      const uploadBtn = el("button", { class: "btn primary", text: "上传并预览" });
      const hint = el("span", { class: "small muted", text: "支持 CSV / Excel / JSON，单文件 ≤ 200MB" });
      const previewBox = el("div", { class: "hidden" });

      body.appendChild(el("div", { class: "field" }, [
        el("label", { text: "第一步：选择文件" }),
        fileInput,
      ]));
      body.appendChild(el("div", { class: "toolbar" }, [uploadBtn, hint]));
      body.appendChild(previewBox);

      const importBtn = el("button", { class: "btn primary", text: "导入", disabled: true });
      const modal = openModal({
        title: "导入数据",
        body,
        footer: [
          el("button", { class: "btn", text: "取消", onclick: () => modal.close() }),
          importBtn,
        ],
        width: "min(860px, 94vw)",
      });

      uploadBtn.addEventListener("click", async () => {
        const file = fileInput.files && fileInput.files[0];
        if (!file) {
          toast("请先选择文件", "error");
          return;
        }
        const form = new FormData();
        form.append("file", file);
        uploadBtn.disabled = true;
        uploadBtn.textContent = "解析中...";
        try {
          const preview = await api.upload("/api/datasets/preview", form);
          ui.preview = preview;
          ui.kind = (preview.suggested && preview.suggested.kind) || "dbs_wide";
          ui.mapping = { ...((preview.suggested && preview.suggested.mapping) || {}) };
          ui.name = file.name.replace(/\.[^.]+$/, "");
          renderPreview();
        } catch (err) {
          toast(err.message, "error", 5000);
        } finally {
          uploadBtn.disabled = false;
          uploadBtn.textContent = "上传并预览";
        }
      });

      function renderPreview() {
        const preview = ui.preview;
        previewBox.innerHTML = "";
        previewBox.classList.remove("hidden");

        previewBox.appendChild(el("div", { class: "small muted", text:
          `${preview.filename} · ${fmtBytes(preview.size)} · ` +
          `${preview.total_rows >= 0 ? preview.total_rows + " 行 · " : ""}` +
          `编码 ${preview.encoding}` }));

        previewBox.appendChild(el("div", { class: "chips", style: "margin:6px 0" },
          preview.headers.slice(0, 14).map((header) => el("span", { class: "chip2", text: header }))));

        const sampleTable = el("table", {}, [
          el("thead", {}, [el("tr", {}, preview.headers.slice(0, 8).map((h) => el("th", { text: h })))]),
          el("tbody", {}, preview.sample.slice(0, 5).map((row) => el("tr", {},
            preview.headers.slice(0, 8).map((_h, index) => el("td", {
              text: String(row[index] == null ? "" : row[index]).slice(0, 24),
            }))))),
        ]);
        previewBox.appendChild(el("div", { class: "sample-table" }, [sampleTable]));

        const controls = el("div", { class: "field-row", style: "margin-top:12px" });
        const kindField = el("div", { class: "field" }, [
          el("label", { text: "数据类型" }),
          el("select", { class: "input", onchange: (event) => {
            ui.kind = event.target.value;
            ui.mapping = {};
            renderMapping();
          } }, [
            option("dbs_wide", "时间 × 高度（宽表）", ui.kind),
            option("dbs_long", "时间 / 高度 / 数值（长表）", ui.kind),
            option("scan", "扫描（方位 × 距离）", ui.kind),
            option("series", "时间序列", ui.kind),
          ]),
        ]);
        const nameField = el("div", { class: "field" }, [
          el("label", { text: "数据集名称" }),
          el("input", { class: "input", value: ui.name, oninput: (event) => { ui.name = event.target.value; } }),
        ]);
        if (!["dbs_json", "scan_json"].includes(ui.kind)) controls.appendChild(kindField);
        controls.appendChild(nameField);
        previewBox.appendChild(controls);

        const mappingBox = el("div", { class: "field-row", style: "margin-top:10px" });
        previewBox.appendChild(mappingBox);
        function paintMapping() {
          mappingBox.innerHTML = "";
          const headers = preview.headers;
          const selectField = (label, key, fallback) => {
            const current = ui.mapping[key] || fallback;
            const select = el("select", { class: "input", onchange: (event) => {
              ui.mapping[key] = event.target.value;
            } }, headers.map((header) => option(header, header, current)));
            mappingBox.appendChild(el("div", { class: "field" }, [
              el("label", { text: label }), select,
            ]));
          };
          if (ui.kind === "scan_json") {
            mappingBox.append(el("p", { class: "small", text: "已识别 PPI 扫描 · " +
              (preview.synthetic ? "合成数据 · " : "") + preview.metrics.join(" / ") + "。预览展示前几个距离门的径向风速。" }));
          } else if (ui.kind === "dbs_json") {
            mappingBox.append(el("p", { class: "small", text: "已识别 DBS 廓线 · " +
              (preview.synthetic ? "合成数据 · " : "") + preview.metrics.join(" / ") + "。预览显示前几层风速。" }));
          } else if (ui.kind === "dbs_wide") {
            ui.mapping.time_col = ui.mapping.time_col || headers[0];
            ui.mapping.metric = ui.mapping.metric || "wind";
            selectField("时间列", "time_col", headers[0]);
            mappingBox.appendChild(el("div", { class: "field" }, [
              el("label", { text: "指标名（默认 wind）" }),
              el("input", { class: "input", value: ui.mapping.metric || "wind",
                oninput: (event) => { ui.mapping.metric = event.target.value; } }),
            ]));
            mappingBox.appendChild(el("div", { class: "field" }, [
              el("label", { text: "说明" }),
              el("div", { class: "small muted",
                text: "每行一个日期和时刻。用 127m、142m 标注风速，也可用 ws-127m、wd-127m 按高度配对风速和风向。风速用 m/s，风向用度，999 或空值表示缺测。" }),
            ]));
          } else if (ui.kind === "dbs_long") {
            ui.mapping.time_col = ui.mapping.time_col || headers[0];
            ui.mapping.height_col = ui.mapping.height_col || headers[1] || headers[0];
            ui.mapping.value_col = ui.mapping.value_col || headers[2] || headers[0];
            selectField("时间列", "time_col", headers[0]);
            selectField("高度列", "height_col", headers[1] || headers[0]);
            selectField("风速列 (m/s)", "value_col", headers[2] || headers[0]);
            const direction = ui.mapping.direction_col || "";
            mappingBox.append(el("div", { class: "field" }, [
              el("label", { text: "风向列 (°)" }),
              el("select", { class: "input", onchange: e => { ui.mapping.direction_col = e.target.value; } },
                [option("", "无风向，仅分析风速", direction), ...headers.map(h => option(h, h, direction))]),
            ]));
          } else if (ui.kind === "scan") {
            ui.mapping.azimuth_col = ui.mapping.azimuth_col || headers[0];
            ui.mapping.distance_col = ui.mapping.distance_col || headers[1] || headers[0];
            ui.mapping.value_col = ui.mapping.value_col || headers[2] || headers[0];
            selectField("方位角列", "azimuth_col", headers[0]);
            selectField("距离列", "distance_col", headers[1] || headers[0]);
            selectField("数值列", "value_col", headers[2] || headers[0]);
            mappingBox.appendChild(el("div", { class: "field" }, [
              el("label", { text: "仰角（度）" }),
              el("input", { class: "input", value: ui.mapping.pitch || "0",
                oninput: (event) => { ui.mapping.pitch = event.target.value; } }),
            ]));
          } else {
            ui.mapping.time_col = ui.mapping.time_col || headers[0];
            selectField("时间列", "time_col", headers[0]);
            const numeric = headers.slice(1, 11);
            ui.mapping.value_cols = ui.mapping.value_cols && ui.mapping.value_cols.length
              ? ui.mapping.value_cols : numeric;
            const list = el("div", { class: "checkbox-list" }, numeric.map((header) =>
              el("label", {}, [
                el("input", { type: "checkbox", checked: ui.mapping.value_cols.includes(header),
                  onchange: (event) => {
                    const set = new Set(ui.mapping.value_cols);
                    if (event.target.checked) set.add(header); else set.delete(header);
                    ui.mapping.value_cols = Array.from(set);
                  } }),
                header,
              ])));
            mappingBox.appendChild(el("div", { class: "field" }, [
              el("label", { text: "数值列（可多选）" }), list,
            ]));
          }
        }
        paintMapping();
        renderMapping = paintMapping;
        importBtn.disabled = false;
      }

      let renderMapping = () => {};
      previewBox.__renderMapping = () => renderMapping();

      importBtn.addEventListener("click", async () => {
        if (!ui.preview) return;
        if (!ui.name.trim()) {
          toast("请填写数据集名称", "error");
          return;
        }
        importBtn.disabled = true;
        importBtn.textContent = "导入中...";
        try {
          const dataset = await api.post("/api/datasets/import", {
            upload_id: ui.preview.upload_id,
            kind: ui.kind,
            mapping: ui.mapping,
            name: ui.name.trim(),
          });
          toast(`已导入 ${dataset.name}（${dataset.rows} 行）`, "ok");
          modal.close();
          await load();
          draw();
        } catch (err) {
          toast(err.message, "error", 5000);
          importBtn.disabled = false;
          importBtn.textContent = "导入";
        }
      });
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
