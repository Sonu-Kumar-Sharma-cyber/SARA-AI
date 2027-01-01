const { contextBridge, ipcRenderer: ipc } = require("electron");
contextBridge.exposeInMainWorld("sky", {
  on: (name, fn) => {
    if (["ui", "mark", "clear", "approval", "privacy-curtain", "multi-cursor"].includes(name))
      ipc.on(name, (_, ...args) => fn(...args));
  },
  send: (name, ...args) => {
    if (
      [
        "resize",
        "stop",
        "hide",
        "result",
        "audio",
        "command",
        "next",
        "warm",
        "approval-decision",
        "privacy-curtain-changed",
      ].includes(name)
    )
      ipc.send(name, ...args);
  },
  invoke: (name, ...args) => {
    if (
      [
        "voice",
        "settings",
        "set",
        "connect",
        "models",
        "permissions",
        "testAccess",
        "shortcut",
        "startAtLogin",
        "checkUpdates",
        "openLink",
        "openSetup",
        "sara:doctor",
        "sara:v8",
        "sara:v9",
  "sara:v10",
        "sara:v11",
        "sara:open-home",
        "sara:spatial-answer",
        "sara:spatial-demo",
        "sara:multi-cursor-demo",
        "sara:paint-shape",
        "sara:open-settings-hub",
        "sara:privacy-curtain",
      ].includes(name)
    )
      return ipc.invoke(name, ...args);
  },
});

contextBridge.exposeInMainWorld("sara", {
  v9: (payload) => ipc.invoke("sara:v9", payload),
  v10: (payload) => ipc.invoke("sara:v10", payload),
  v11: (payload) => ipc.invoke("sara:v11", payload),
  openHome: () => ipc.invoke("sara:open-home"),
});
