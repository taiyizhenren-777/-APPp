export const state = {
  bootstrap: null,
  online: false,
  observation: null,
};

export function currentDataset() {
  return state.bootstrap?.current_dataset || null;
}

export function settings() {
  return state.bootstrap?.settings || {};
}

export function setBootstrap(payload) {
  state.bootstrap = payload;
}

export function markSaved() {
  const node = document.getElementById("statusSaved");
  if (node) {
    node.textContent = "最近保存 " + new Date().toLocaleTimeString("zh-CN", { hour12: false });
  }
}
