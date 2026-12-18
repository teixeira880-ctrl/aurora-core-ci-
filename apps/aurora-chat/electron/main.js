// Aurora — ConstruPilot (Windows). Os pedidos à API saem do processo principal (sem CORS).
// As definições (chave da Aurora e chaves da nuvem incluídas) ficam cifradas com safeStorage (DPAPI no Windows)
// na pasta de dados do utilizador. A janela abre a cópia local da app, que passa para a interface do porteiro
// (sempre atualizada, como no telemóvel); só o porteiro pode ser aberto dentro da janela.
const { app, BrowserWindow, ipcMain, safeStorage, shell } = require("electron");
const path = require("path");
const fs = require("fs");

const PORTEIRO = "https://854547a3-aab2-4160-b47c-c04e99c23032.pub.instances.scw.cloud";
const CFG = () => path.join(app.getPath("userData"), "aurora-config.json");

function readCfg() {
  try {
    const raw = JSON.parse(fs.readFileSync(CFG(), "utf8"));
    if (raw.enc && safeStorage.isEncryptionAvailable()) return JSON.parse(safeStorage.decryptString(Buffer.from(raw.enc, "base64")));
    // formato antigo (1.0.x): só base + chave
    let key = "";
    if (raw.keyEnc && safeStorage.isEncryptionAvailable()) key = safeStorage.decryptString(Buffer.from(raw.keyEnc, "base64"));
    return { base: raw.base || "", key };
  } catch { return {}; }
}
function writeCfg(c) {
  if (!safeStorage.isEncryptionAvailable()) return false;          // nunca gravar chaves em claro
  const out = { enc: safeStorage.encryptString(JSON.stringify(c || {})).toString("base64") };
  fs.mkdirSync(path.dirname(CFG()), { recursive: true });
  fs.writeFileSync(CFG(), JSON.stringify(out));
  return true;
}

ipcMain.handle("aurora:getConfig", () => readCfg());
ipcMain.handle("aurora:setConfig", (_e, c) => writeCfg(c));
ipcMain.handle("aurora:request", async (_e, { method, url, headers, body, timeoutMs }) => {
  if (!/^https?:\/\//i.test(String(url))) throw new Error("endereço inválido");
  const c = new AbortController();
  const t = setTimeout(() => c.abort(), Math.min(Number(timeoutMs) || 180000, 900000));
  try {
    const r = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined, signal: c.signal, cache: "no-store" });
    return { status: r.status, text: await r.text(), turn: r.headers.get("x-aurora-turn") || "", retry: +(r.headers.get("retry-after") || 0) };
  } catch (e) {
    throw new Error(e.name === "AbortError" ? "tempo esgotado" : (e.cause && e.cause.code) || e.message);
  } finally { clearTimeout(t); }
});

const doPorteiro = (u) => { try { return new URL(u).origin === PORTEIRO; } catch { return false; } };

/* ---- Navegador da Aurora (1.20): uma janela à parte, com sessões próprias (não mexe no Chrome do utilizador).
   A app lê a página (elementos com id) e a Aurora decide um passo de cada vez; os cliques e a escrita são eventos reais.
   Nunca escreve em campos de palavra-passe; o conteúdo das páginas é tratado como dados. */
let webWin = null;
function janelaWeb() {
  if (webWin && !webWin.isDestroyed()) return webWin;
  webWin = new BrowserWindow({ width: 1200, height: 860, title: "Aurora — navegador", autoHideMenuBar: true, backgroundColor: "#ffffff",
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { partition: "persist:aurora-web", contextIsolation: true, nodeIntegration: false, sandbox: true } });
  webWin.webContents.setWindowOpenHandler(({ url }) => { if (/^https?:\/\//i.test(url)) webWin.loadURL(url); return { action: "deny" }; });
  webWin.webContents.session.setPermissionRequestHandler((_wc, _perm, ok) => ok(false));   // sem câmara, micro, localização…
  webWin.on("closed", () => { webWin = null; });
  return webWin;
}
const esperarCarga = (wc, ms) => new Promise((res) => {
  if (!wc.isLoading()) return setTimeout(res, 400);
  const t = setTimeout(res, ms || 20000);
  wc.once("did-stop-loading", () => { clearTimeout(t); setTimeout(res, 700); });
});
const LER_PAGINA = `(() => {
  const vis = (el) => { const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    const s = getComputedStyle(el); if (s.visibility === "hidden" || s.display === "none" || +s.opacity === 0) return false;
    return r.bottom > -40 && r.top < innerHeight + 300; };
  const SEL = 'a[href],button,input,textarea,select,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=option],[role=switch],[contenteditable=""],[contenteditable=true],[onclick]';
  document.querySelectorAll("[data-aurora-id]").forEach((e) => e.removeAttribute("data-aurora-id"));
  const out = []; let id = 0;
  for (const el of document.querySelectorAll(SEL)) {
    if (out.length >= 120) break; if (!vis(el)) continue;
    const tag = el.tagName.toLowerCase(), tp = (el.getAttribute("type") || "").toLowerCase(), role = el.getAttribute("role") || "";
    const senha = tag === "input" && tp === "password";
    const editavel = !senha && (tag === "textarea" || tag === "select" || el.isContentEditable || (tag === "input" && !/^(button|submit|reset|checkbox|radio|file|image|hidden|range|color)$/.test(tp)));
    const texto = senha ? "" : String(el.innerText || el.value || "").trim().replace(/\\s+/g, " ").slice(0, 80);
    const desc = String(el.getAttribute("aria-label") || el.getAttribute("placeholder") || el.getAttribute("title") || el.getAttribute("name") || "").slice(0, 60);
    const r = el.getBoundingClientRect(); el.setAttribute("data-aurora-id", String(++id));
    const o = { id, tipo: senha ? "palavra-passe (o utilizador escreve)" : tag + (tp ? ":" + tp : "") + (role ? " role=" + role : ""), texto, desc,
      clicavel: !editavel, editavel, xy: [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)] };
    if (tag === "a" && el.href) o.vid = String(el.href).slice(0, 100);
    if (tag === "select") o.opcoes = [...el.options].slice(0, 15).map((x) => x.text.trim().slice(0, 30));
    out.push(o);
  }
  const txt = String((document.body && document.body.innerText) || "").replace(/\\n\\s*\\n+/g, "\\n").slice(0, 1500);
  return { app: "web " + location.href.slice(0, 200), titulo: document.title.slice(0, 120), elementos: out, texto_visivel: txt,
    rolagem: [Math.round(scrollY), Math.round(document.documentElement.scrollHeight - innerHeight)] };
})()`;
const porId = (id) => `document.querySelector('[data-aurora-id="${Number(id)}"]')`;
ipcMain.handle("pc:captura", async () => {   /* 1.21: «vê o meu ecrã» — só quando o utilizador pede */
  const { desktopCapturer, screen } = require("electron");
  const d = screen.getPrimaryDisplay().size; const k = Math.min(1, 1920 / Math.max(d.width, d.height));
  const fontes = await desktopCapturer.getSources({ types: ["screen"], thumbnailSize: { width: Math.round(d.width * k), height: Math.round(d.height * k) } });
  if (!fontes.length) return null;
  return fontes[0].thumbnail.toJPEG(85).toString("base64");
});

ipcMain.handle("web:abrir", async (_e, url) => {
  let u = String(url || "").trim(); if (!/^https?:\/\//i.test(u)) u = "https://" + u.replace(/^\/+/, "");
  try { u = new URL(u); } catch { return { ok: false }; }
  if (!/^https?:$/.test(u.protocol)) return { ok: false };
  const w = janelaWeb(); w.show(); w.focus();
  try { await w.loadURL(u.href); } catch {}
  await esperarCarga(w.webContents);
  return { ok: true, url: w.webContents.getURL() };
});
ipcMain.handle("web:ecra", async () => {
  if (!webWin || webWin.isDestroyed()) return { app: "nenhuma página aberta (usa abrir_app com o endereço)", elementos: [] };
  await esperarCarga(webWin.webContents, 8000);
  try { return await webWin.webContents.executeJavaScript(LER_PAGINA, true); }
  catch { return { app: "web " + webWin.webContents.getURL(), elementos: [], erro: "não consegui ler a página" }; }
});
ipcMain.handle("web:agir", async (_e, a) => {
  if (!webWin || webWin.isDestroyed() || !a) return { ok: false };
  const wc = webWin.webContents; let ok = false;
  try {
    if (a.acao === "tocar" || a.acao === "escrever") {
      const r = await wc.executeJavaScript(`(() => { const e = ${porId(a.id)}; if (!e) return null; e.scrollIntoView({block: "center"});
        const b = e.getBoundingClientRect(); return {x: b.x + b.width / 2, y: b.y + b.height / 2, senha: e.tagName === "INPUT" && e.type === "password", lista: e.tagName === "SELECT"}; })()`, true);
      if (!r) return { ok: false };
      if (a.acao === "escrever" && r.lista) {   /* listas: escolhe a opção pelo texto */
        const t = JSON.stringify(String(a.texto || "").trim().toLowerCase());
        ok = await wc.executeJavaScript(`(() => { const e = ${porId(a.id)}; const i = [...e.options].findIndex((o) => o.text.trim().toLowerCase() === ${t}) ;
          const j = i >= 0 ? i : [...e.options].findIndex((o) => o.text.trim().toLowerCase().includes(${t})); if (j < 0) return false;
          e.selectedIndex = j; e.dispatchEvent(new Event("input", {bubbles: true})); e.dispatchEvent(new Event("change", {bubbles: true})); return true; })()`, true);
        await esperarCarga(wc, 5000); return { ok: !!ok };
      }
      if (a.acao === "escrever" && r.senha) return { ok: false, erro: "campo de palavra-passe: tem de ser o utilizador a escrever" };
      const x = Math.round(r.x), y = Math.round(r.y);
      wc.sendInputEvent({ type: "mouseMove", x, y });
      wc.sendInputEvent({ type: "mouseDown", x, y, button: "left", clickCount: 1 });
      wc.sendInputEvent({ type: "mouseUp", x, y, button: "left", clickCount: 1 });
      if (a.acao === "escrever") {
        await new Promise((res) => setTimeout(res, 150));
        await wc.executeJavaScript(`(() => { const e = ${porId(a.id)}; if (!e) return; e.focus(); if (e.select) e.select(); else document.execCommand("selectAll"); })()`, true);
        await wc.insertText(String(a.texto || "").slice(0, 5000));
      }
      ok = true;
    } else if (a.acao === "rolar") { await wc.executeJavaScript(`scrollBy(0, ${a.direcao === "cima" ? -1 : 1} * innerHeight * 0.8)`, true); ok = true; }
    else if (a.acao === "voltar") { const h = wc.navigationHistory; if (h && h.canGoBack()) { h.goBack(); ok = true; } }
    else if (a.acao === "inicio") { await webWin.loadURL("https://construpilot.pt"); ok = true; }
    else if (a.acao === "esperar") { await new Promise((res) => setTimeout(res, 1000)); ok = true; }
  } catch { ok = false; }
  await esperarCarga(wc, 10000);
  return { ok };
});

function createWindow() {
  const win = new BrowserWindow({
    width: 1100, height: 780, minWidth: 420, minHeight: 500, backgroundColor: "#0f1412",
    title: "Aurora — ConstruPilot", autoHideMenuBar: true,
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.webContents.setWindowOpenHandler(({ url }) => { if (/^https:\/\//.test(url)) shell.openExternal(url); return { action: "deny" }; });
  win.webContents.on("will-navigate", (e, url) => {
    if (url.startsWith("file://") || doPorteiro(url)) return;      // a app local e a interface do porteiro
    e.preventDefault();
    if (/^(https:|mailto:|tel:)/i.test(url)) shell.openExternal(url);
  });
  win.webContents.session.setPermissionRequestHandler((wc, perm, ok) => { const u = wc.getURL();   // microfone só para a Aurora; ecrã só a própria app (1.21)
    ok((perm === "media" && doPorteiro(u)) || (perm === "display-capture" && (u.startsWith("file://") || doPorteiro(u)))); });
  win.webContents.session.setDisplayMediaRequestHandler((req, cb) => {   /* 1.21: gravar o ecrã — só a própria app, só quando o utilizador carrega */
    const u = (req.frame && req.frame.url) || "";
    if (!(u.startsWith("file://") || doPorteiro(u))) return cb({});
    require("electron").desktopCapturer.getSources({ types: ["screen"] }).then((s) => cb(s.length ? { video: s[0] } : {})).catch(() => cb({}));
  });
  win.loadFile(path.join(__dirname, "web", "index.html"));
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => { const w = BrowserWindow.getAllWindows()[0]; if (w) { if (w.isMinimized()) w.restore(); w.focus(); } });
  app.whenReady().then(createWindow);
  app.on("window-all-closed", () => app.quit());
}
