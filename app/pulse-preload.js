const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("readPulse", (fn) =>
  ipcRenderer.on("sara:pulse", (_, event) => fn(event)),
);
contextBridge.exposeInMainWorld("readChime", (fn) =>
  ipcRenderer.on("sara:chime", (_, kind) => fn(kind)),
);
contextBridge.exposeInMainWorld("readVoiceAudio", (fn) =>
  ipcRenderer.on("sara:audio", (_, payload) => fn(payload)),
);
