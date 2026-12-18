"""App 1.21.0 — fase 2a: «vê o meu ecrã» (PC: captura do ecrã inteiro → GUI-Owl em /v1/aurora/screen) e «Gravar vídeo do ecrã»
(PC: getDisplayMedia + MediaRecorder, webm até 60 s, anexado como vídeo; telemóvel: aviso de que chega com a app Android).
A captura só acontece quando o utilizador pede. Idempotente. Uso: aplicar_fase2a.py <web/index.html> <electron/main.js> <electron/preload.js>"""
import sys
W, M, P = sys.argv[1:4]
def troca(f, pares, marca):
    s = open(f, encoding="utf-8").read()
    if marca in s: print(f, "já tinha"); return
    for a, b in pares:
        if s.count(a) != 1: sys.exit("FALHA %s: %d x %r" % (f, s.count(a), a[:70]))
        s = s.replace(a, b)
    open(f, "w", encoding="utf-8").write(s); print(f, "corrigido")

troca(M, [
    ('ipcMain.handle("web:abrir"', '''ipcMain.handle("pc:captura", async () => {   /* 1.21: «vê o meu ecrã» — só quando o utilizador pede */
  const { desktopCapturer, screen } = require("electron");
  const d = screen.getPrimaryDisplay().size; const k = Math.min(1, 1920 / Math.max(d.width, d.height));
  const fontes = await desktopCapturer.getSources({ types: ["screen"], thumbnailSize: { width: Math.round(d.width * k), height: Math.round(d.height * k) } });
  if (!fontes.length) return null;
  return fontes[0].thumbnail.toJPEG(85).toString("base64");
});

ipcMain.handle("web:abrir"'''),
    ('  win.webContents.session.setPermissionRequestHandler((wc, perm, ok) => ok(perm === "media" && doPorteiro(wc.getURL())));   // microfone só para a Aurora\n',
     '''  win.webContents.session.setPermissionRequestHandler((wc, perm, ok) => { const u = wc.getURL();   // microfone só para a Aurora; ecrã só a própria app (1.21)
    ok((perm === "media" && doPorteiro(u)) || (perm === "display-capture" && (u.startsWith("file://") || doPorteiro(u)))); });
  win.webContents.session.setDisplayMediaRequestHandler((req, cb) => {   /* 1.21: gravar o ecrã — só a própria app, só quando o utilizador carrega */
    const u = (req.frame && req.frame.url) || "";
    if (!(u.startsWith("file://") || doPorteiro(u))) return cb({});
    require("electron").desktopCapturer.getSources({ types: ["screen"] }).then((s) => cb(s.length ? { video: s[0] } : {})).catch(() => cb({}));
  });
'''),
], "pc:captura")

troca(P, [
    ('contextBridge.exposeInMainWorld("auroraWeb", {', 'contextBridge.exposeInMainWorld("auroraPC", {   /* 1.21: ver o ecrã do PC quando o utilizador pede */\n  captura: () => ipcRenderer.invoke("pc:captura"),\n});\ncontextBridge.exposeInMainWorld("auroraWeb", {'),
], "auroraPC")

JS = r"""
/* ---- 1.21.0 fase 2a: «vê o meu ecrã» (GUI-Owl) e gravar vídeo do ecrã ---- */
const QUER_VER_ECRA = /\b(o que (?:é que )?(?:est[áa]|tens|aparece|vês) no (?:meu )?ecr[ãa]|olha (?:para )?o (?:meu )?ecr[ãa]|v[êe] o (?:meu )?ecr[ãa]|l[êe] o (?:meu )?ecr[ãa]|analisa o (?:meu )?ecr[ãa]|regarde (?:mon |l')?[ée]cran|lis (?:mon |l')?[ée]cran|qu'?est-ce qu'il y a sur (?:mon |l')?[ée]cran|mira (?:mi |la )?pantalla|look at my screen|read my screen|what'?s on my screen)(?![A-Za-z\u00C0-\u017F])/i;
async function verEcra(text){
  const ai = {role:"ai", text:"", pending:true, pendingTxt:"🖥 A ver o ecrã…"}; cur.msgs.push(ai); $("#q").value = ""; $("#q").style.height = "auto"; renderAll(); busy = true;
  try {
    const img = await window.auroraPC.captura();
    if (!img) throw new Error("sem ecrã");
    const r = await T.request("POST", cfg.base.replace(/\/+$/, "") + "/aurora/screen", {"Content-Type":"application/json", "Authorization":"Bearer " + cfg.key},
      {image_base64: img, question: "Responde em português de Portugal, de forma clara e curta. Pedido do utilizador sobre o ecrã do PC: " + text.slice(0, 1500)}, 200000);
    let j = {}; try { j = JSON.parse(r.text); } catch {}
    ai.text = r.status === 200 ? String(j.answer || "").trim() || "Não consegui perceber o ecrã." : "O leitor de ecrã não respondeu agora (" + r.status + "). Tenta daqui a um minuto.";
    ai.ecra = true;
  } catch (e) { ai.text = "Não consegui ver o ecrã: " + (e.message || e); }
  finally { ai.pending = false; busy = false; $("#send").disabled = false; saveConvs(); renderAll(); }
}
let gravador = null, gravLim = null;
function gravBotao(){ const b = $("#fvid"); if (b) b.querySelector(".tx").firstChild.textContent = gravador ? "⏹ Parar a gravação " : "Gravar um vídeo do ecrã ";
  let i = $("#gravInd"); if (gravador && !i){ i = document.createElement("button"); i.id = "gravInd"; i.type = "button"; i.textContent = "● A gravar — tocar para parar";
    i.style.cssText = "position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:9;background:#d93025;color:#fff;border:0;border-radius:999px;padding:8px 16px;font-weight:600";
    i.onclick = () => gravador && gravador.stop(); document.body.appendChild(i); } else if (!gravador && i) i.remove(); }
async function gravarEcra(){
  if (gravador){ gravador.stop(); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia){
    alert(window.AuroraPhone ? "No telemóvel, gravar o ecrã chega com a próxima atualização da app Android. Por agora podes gravar com o botão do Android e anexar o vídeo com ＋." : "Este navegador não permite gravar o ecrã."); return; }
  let st; try { st = await navigator.mediaDevices.getDisplayMedia({video: {frameRate: 10}, audio: false}); } catch { return; }
  const ch = []; const tipo = MediaRecorder.isTypeSupported("video/webm;codecs=vp9") ? "video/webm;codecs=vp9" : "video/webm";
  gravador = new MediaRecorder(st, {mimeType: tipo, videoBitsPerSecond: 1200000});
  gravador.ondataavailable = e => { if (e.data && e.data.size) ch.push(e.data); };
  gravador.onstop = async () => { clearTimeout(gravLim); st.getTracks().forEach(t => t.stop()); gravador = null; gravBotao();
    const d = new Date(), nome = "ecra-" + d.toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".webm";
    await addFiles([new File([new Blob(ch, {type: "video/webm"})], nome, {type: "video/webm"})]);
    if (!$("#q").value) $("#q").value = "Vê este vídeo do meu ecrã e diz-me o que se passa."; $("#q").focus(); };
  st.getVideoTracks()[0].onended = () => gravador && gravador.stop();
  gravLim = setTimeout(() => gravador && gravador.stop(), 60000);
  gravador.start(1000); gravBotao(); try { $("#fmais").close(); } catch {}
}
$("#fvid").onclick = gravarEcra;
"""
troca(W, [
    ('$("#fvid").onclick = () => alert("Gravar vídeo do ecrã chega na próxima fase.");\n', ''),
    ('  if (!files.length && DISP && (QUER_AGENTE.test(text)', '  if (!files.length && window.auroraPC && QUER_VER_ECRA.test(text)){ await verEcra(text.replace(/^🎤\\s*/, "")); return; }   /* 1.21: «vê o meu ecrã» */\n  if (!files.length && DISP && (QUER_AGENTE.test(text)'),
    ('$("#new").addEventListener("click", () => { projAberto = null; vista("conv"); });\n', '$("#new").addEventListener("click", () => { projAberto = null; vista("conv"); });\n' + JS),
    ('<span class="tx">Gravar um vídeo do ecrã<span class="breve">brevemente</span><small>Mostra à Aurora o que está a acontecer</small></span>',
     '<span class="tx">Gravar um vídeo do ecrã <small>Até 60 s; a Aurora vê o que se passa</small></span>'),
], "QUER_VER_ECRA")
