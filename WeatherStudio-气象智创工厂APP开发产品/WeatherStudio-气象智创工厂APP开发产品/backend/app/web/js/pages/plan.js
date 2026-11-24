import * as api from "../api.js";
import { el, toast, confirmDialog, openModal } from "../ui.js";

const LINK_OPTIONS = [
  { value: "", label: "不关联入口" },
  { value: "/cockpit", label: "驾驶舱" },
  { value: "/bizapp|port", label: "业务应用 · 港口" },
  { value: "/bizapp|lowalt", label: "业务应用 · 低空" },
  { value: "/datasets", label: "数据管理" },
  { value: "/generate", label: "AI 生成" },
  { value: "/workflow", label: "工作流" },
  { value: "/preview", label: "应用预览" },
];

function todayString() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function linkHref(item) {
  if (!item.link_page) return "";
  const params = item.link_params && Object.keys(item.link_params).length
    ? "?" + new URLSearchParams(item.link_params).toString()
    : "";
  return "#" + item.link_page + params;
}

export default {
  title: "今日计划",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);

    let selectedDate = todayString();
    let data = null;

    async function load() {
      data = await api.get("/api/plans?date=" + encodeURIComponent(selectedDate));
    }

    async function reload() {
      await load();
      draw();
    }

    function draw() {
      page.innerHTML = "";
      page.appendChild(buildHead());
      page.appendChild(buildAdd());
      page.appendChild(buildList());
      if ((data.overdue || []).length) page.appendChild(buildOverdue());
    }

    function buildHead() {
      const dateInput = el("input", { class: "input", type: "date", value: selectedDate });
      dateInput.addEventListener("change", async () => {
        selectedDate = dateInput.value || todayString();
        await reload();
      });
      return el("div", { class: "page-head" }, [
        el("div", {}, [
          el("h2", { class: "page-title", text: "今日计划" }),
          el("p", { class: "page-desc", text: "把每天要做的事记下来；关联入口后，点标题能直接跳过去。" }),
        ]),
        el("div", { class: "toolbar" }, [
          dateInput,
          el("button", {
            class: "btn", text: "今天",
            onclick: async () => { selectedDate = todayString(); await reload(); },
          }),
        ]),
      ]);
    }

    function buildAdd() {
      const titleInput = el("input", {
        class: "input", placeholder: "今天要做的事…", maxlength: "50",
      });
      const linkSelect = el("select", { class: "input", style: "max-width:210px" },
        LINK_OPTIONS.map((item) => option(item.value, item.label, "")));
      const addBtn = el("button", { class: "btn primary", text: "添加" });

      async function submit() {
        const title = titleInput.value.trim();
        if (!title) {
          toast("先写点什么", "error");
          return;
        }
        const [linkPage, scenario] = String(linkSelect.value || "").split("|");
        try {
          await api.post("/api/plans", {
            title,
            plan_date: selectedDate,
            link_page: linkPage,
            link_params: scenario ? { scenario } : {},
          });
          toast("已添加", "ok");
          await reload();
        } catch (err) {
          toast(err.message, "error");
        }
      }

      addBtn.addEventListener("click", submit);
      titleInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter") submit();
      });

      return el("div", { class: "card" }, [
        el("div", { class: "toolbar" }, [
          el("div", { style: "flex:1;min-width:280px" }, [titleInput]),
          linkSelect,
          addBtn,
        ]),
      ]);
    }

    function buildList() {
      const card = el("div", { class: "card" });
      const total = data.total || 0;
      const done = data.done || 0;
      card.appendChild(el("div", { class: "card-head" }, [
        el("h3", { class: "card-title", text: `${selectedDate} · 完成 ${done}/${total}` }),
        el("span", { class: "small muted", text: data.date === todayString() ? "今天" : "历史" }),
      ]));
      card.appendChild(el("div", { class: "progress" }, [
        el("i", { style: `width:${Math.round((data.progress || 0) * 100)}%` }),
      ]));

      const list = el("div", { class: "plan-list", style: "margin-top:12px" });
      if (!(data.items || []).length) {
        list.appendChild(el("div", { class: "empty", text: "这一天还没有计划。" }));
      }
      for (const item of data.items || []) list.appendChild(buildRow(item));
      card.appendChild(list);
      return card;
    }

    function buildOverdue() {
      const card = el("div", { class: "card" });
      card.appendChild(el("h3", { class: "card-title", text: `逾期 ${data.overdue.length} 条` }));
      const list = el("div", { class: "plan-list" });
      for (const item of data.overdue) {
        const row = buildRow(item, true);
        row.appendChild(el("button", {
          class: "btn sm", text: "顺延到今天",
          onclick: async () => {
            try {
              await api.post(`/api/plans/${item.id}/rollover`);
              toast("已顺延", "ok");
              await reload();
            } catch (err) {
              toast(err.message, "error");
            }
          },
        }));
        list.appendChild(row);
      }
      card.appendChild(list);
      return card;
    }

    function buildRow(item, overdue = false) {
      const checkbox = el("input", { type: "checkbox", checked: item.status === "done" });
      checkbox.addEventListener("change", async () => {
        try {
          await api.patch(`/api/plans/${item.id}`, {
            status: item.status === "done" ? "todo" : "done",
          });
          await reload();
        } catch (err) {
          toast(err.message, "error");
        }
      });

      const title = el("div", { class: "title" }, [
        item.link_page
          ? el("a", { href: linkHref(item), text: item.title })
          : el("span", { text: item.title }),
        el("span", { class: "badge", text: overdue ? "逾期" : (item.status === "done" ? "已完成" : "待办") }),
      ]);
      const meta = el("div", { class: "meta", text:
        (item.note || "") + (item.link_page ? (item.note ? " · " : "") + "可跳转" : "") });
      const actions = el("div", { class: "actions" }, [
        el("button", { class: "btn sm", text: "编辑", onclick: () => edit(item) }),
        el("button", { class: "btn sm danger", text: "删除", onclick: () => remove(item) }),
      ]);
      return el("div", { class: `plan-item ${item.status === "done" ? "done" : ""}` }, [
        checkbox,
        el("div", { style: "flex:1" }, [title, meta]),
        actions,
      ]);
    }

    function edit(item) {
      const titleInput = el("input", { class: "input", value: item.title, maxlength: "50" });
      const noteInput = el("textarea", { class: "input", rows: "3" });
      noteInput.value = item.note || "";
      const body = el("div", { class: "wizard" }, [
        el("div", { class: "field" }, [el("label", { text: "标题" }), titleInput]),
        el("div", { class: "field" }, [el("label", { text: "备注（可选）" }), noteInput]),
      ]);
      const modal = openModal({
        title: "编辑计划",
        body,
        footer: [
          el("button", { class: "btn", text: "取消", onclick: () => modal.close() }),
          el("button", {
            class: "btn primary", text: "保存",
            onclick: async () => {
              try {
                await api.patch(`/api/plans/${item.id}`, {
                  title: titleInput.value.trim(),
                  note: noteInput.value.trim(),
                });
                modal.close();
                toast("已保存", "ok");
                await reload();
              } catch (err) {
                toast(err.message, "error");
              }
            },
          }),
        ],
      });
    }

    async function remove(item) {
      const ok = await confirmDialog("删除计划", `确定删除「${item.title}」？`, "删除");
      if (!ok) return;
      try {
        await api.del(`/api/plans/${item.id}`);
        toast("已删除", "ok");
        await reload();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    const hashQuery = location.hash.split("?")[1] || "";
    const initialDate = new URLSearchParams(hashQuery).get("date");
    if (initialDate && /^\d{4}-\d{2}-\d{2}$/.test(initialDate)) {
      selectedDate = initialDate;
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