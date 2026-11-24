import home from "./pages/home.js";
import plan from "./pages/plan.js";
import cockpit from "./pages/cockpit.js";
import bizapp from "./pages/bizapp.js";
import datasets from "./pages/datasets.js";
import generate from "./pages/generate.js";
import studio from "./pages/studio.js";
import components from "./pages/components.js";
import workflow from "./pages/workflow.js";
import preview from "./pages/preview.js";
import logs from "./pages/logs.js";
import settings from "./pages/settings.js";
import net from "./pages/net.js";
import search from "./pages/search.js";
import docs from "./pages/docs.js";

export const ROUTES = [
  { path: "/studio", title: "应用工坊", group: "建", page: studio },
  { path: "/home", title: "首页", group: "看", page: home },
  { path: "/plan", title: "今日计划", group: "看", page: plan },
  { path: "/cockpit", title: "驾驶舱", group: "看", page: cockpit },
  { path: "/bizapp", title: "业务应用", group: "看", page: bizapp },
  { path: "/datasets", title: "数据管理", group: "数据", page: datasets },
  { path: "/generate", title: "场景模板", group: "建", page: generate },
  { path: "/components", title: "组件库", group: "建", page: components },
  { path: "/workflow", title: "工作流", group: "建", page: workflow },
  { path: "/preview", title: "应用预览", group: "建", page: preview },
  { path: "/logs", title: "运行日志", group: "系统", page: logs },
  { path: "/settings", title: "设置", group: "系统", page: settings },
  { path: "/search", title: "联网搜索", group: "数据", page: search },
  { path: "/net", title: "联网中心", group: "数据", page: net },
  { path: "/docs", title: "文档解析", group: "数据", page: docs },
];
