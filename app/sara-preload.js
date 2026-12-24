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
