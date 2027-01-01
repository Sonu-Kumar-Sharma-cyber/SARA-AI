const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("pilot", {
  transcript: (fn) => ipcRenderer.on("sara:transcript", (_, text) => fn(text)),
  send: (op, data) => ipcRenderer.invoke("sara:action", op, data),
  watch: (fn) => ipcRenderer.on("sara:event", (_, data) => fn(data)),
  audio: (fn) => ipcRenderer.on("sara:audio", (_, payload) => fn(payload)),
  chatStream: (fn) =>
    ipcRenderer.on("sara:chat-stream", (_, payload) => fn(payload)),
  chatAudio: (fn) =>
    ipcRenderer.on("sara:chat-audio", (_, payload) => fn(payload)),
  cortexUpdate: (fn) =>
    ipcRenderer.on("sara:cortex-update", (_, data) => fn(data)),
  studioProgress: (fn) =>
    ipcRenderer.on("sara:studio-progress", (_, data) => fn(data)),
});

const ALLOWED_INVOKE = [
  "sara:doctor",
  "sara:v8",
  "sara:v9",
  "sara:v10",
  "sara:v11",
  "sara:v15",
  "sara:v16",
  "sara:open-home",
  "sara:spatial-answer",
  "sara:spatial-demo",
  "sara:multi-cursor-demo",
  "sara:paint-shape",
  "sara:open-settings-hub",
  "sara:privacy-curtain",
  "sara:pause",
  "sara:resume",
  "sara:abort",
  "sara:run-agent",
  "openLink",
];

contextBridge.exposeInMainWorld("sky", {
  invoke: (name, ...args) => {
    if (ALLOWED_INVOKE.includes(name)) return ipcRenderer.invoke(name, ...args);
  },
});

contextBridge.exposeInMainWorld("sara", {
  v8: (payload) => ipcRenderer.invoke("sara:v8", payload),
  v9: (payload) => ipcRenderer.invoke("sara:v9", payload),
  v10: (payload) => ipcRenderer.invoke("sara:v10", payload),
  v11: (payload) => ipcRenderer.invoke("sara:v11", payload),
  v15: (payload) => ipcRenderer.invoke("sara:v15", payload),
  v16: (payload) => ipcRenderer.invoke("sara:v16", payload),
  v17: (payload) => ipcRenderer.invoke("sara:v17", payload),
  openResearchHud: (query) => ipcRenderer.invoke("sara:open-home", query || ""),
  openSettingsHub: () => ipcRenderer.invoke("sara:open-settings-hub"),
  spatialDemo: () => ipcRenderer.invoke("sara:spatial-demo"),
  multiCursorDemo: () => ipcRenderer.invoke("sara:multi-cursor-demo"),
  paintShape: (payload) => ipcRenderer.invoke("sara:paint-shape", payload || {}),
  privacyCurtain: (active) => ipcRenderer.invoke("sara:privacy-curtain", active),
});
