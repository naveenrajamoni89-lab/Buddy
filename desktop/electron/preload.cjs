const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("nexus", {
  onTalk: callback => {
    const listener = (_, pressed) => callback(pressed);
    ipcRenderer.on("nexus:talk", listener);
    return () => ipcRenderer.removeListener("nexus:talk", listener);
  },
  health: () => ipcRenderer.invoke("nexus:health"),
  command: (text) => ipcRenderer.invoke("nexus:command", text),
  voiceStatus: () => ipcRenderer.invoke("nexus:voice-status"),
  voiceCommand: (audio, wake) => ipcRenderer.invoke("nexus:voice-command", audio, wake),
  voiceWake: (audio) => ipcRenderer.invoke("nexus:voice-wake", audio),
  indexDocument: (name, content) => ipcRenderer.invoke("nexus:index-document", name, content),
  cancel: () => ipcRenderer.invoke("nexus:cancel"),
});

