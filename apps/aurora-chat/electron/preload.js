const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("auroraNative", {
  request: (method, url, headers, body, timeoutMs) => ipcRenderer.invoke("aurora:request", { method, url, headers, body, timeoutMs }),
  getConfig: () => ipcRenderer.invoke("aurora:getConfig"),
  setConfig: (c) => ipcRenderer.invoke("aurora:setConfig", c),
});
contextBridge.exposeInMainWorld("auroraPC", {   /* 1.21: ver o ecrã do PC quando o utilizador pede */
  captura: () => ipcRenderer.invoke("pc:captura"),
});
contextBridge.exposeInMainWorld("auroraWeb", {   /* navegador da Aurora (1.20) */
  abrir: (url) => ipcRenderer.invoke("web:abrir", url),
  ecra: () => ipcRenderer.invoke("web:ecra"),
  agir: (a) => ipcRenderer.invoke("web:agir", a),
});
