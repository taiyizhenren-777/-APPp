import * as api from "../api.js";
import { el, toast } from "../ui.js";

export default {
  title: "文档解析",
  async mount(root) {
    const page = el("div", { class: "page" });
    root.appendChild(page);
    const result = el("div", { class: "card hidden" });
    const input = el("input", { type: "file", accept: ".pdf", class: "input" });
    const button = el("button", { class: "btn primary", text: "解析 PDF" });
    const out = el("pre", { class: "small mono", style: "white-space:pre-wrap;max-height:60vh;overflow:auto" });

    button.addEventListener("click", async () => {
      const file = input.files && input.files[0];
      if (!file) { toast("请先选择 PDF", "error"); return; }
      const form = new FormData();
      form.append("file", file);
      button.disabled = true;
      button.textContent = "解析中…";
      try {
        const data = await api.upload("/api/docs/extract", form);
        result.classList.remove("hidden");
        result.innerHTML = "";
        result.appendChild(el("div", { class: "small muted",
          text: `${data.filename} · ${data.page_count} 页 · ${data.chars} 字` }));
        out.textContent = data.text;
        result.appendChild(out);
        toast("解析完成", "ok");
      } catch (err) {
        toast(err.message, "error", 6000);
      } finally {
        button.disabled = false;
        button.textContent = "解析 PDF";
      }
    });

    page.appendChild(el("div", { class: "page-head" }, [
      el("div", {}, [
        el("h2", { class: "page-title", text: "文档解析" }),
        el("p", { class: "page-desc", text: "提取文本型 PDF 的文字；扫描件暂不支持 OCR。" }),
      ]),
    ]));
    page.appendChild(el("div", { class: "card" }, [
      el("h3", { class: "card-title", text: "上传 PDF" }),
      el("div", { class: "toolbar" }, [input, button]),
      el("p", { class: "small muted", text: "单个文件 ≤ 20MB；只在本机处理，不上传云端。" }),
    ]));
    page.appendChild(result);
    return () => {};
  },
};