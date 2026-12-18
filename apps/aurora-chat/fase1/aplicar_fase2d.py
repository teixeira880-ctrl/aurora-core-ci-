"""1.21.1 fase 2d: o separador Code passa a criar apps web (HTML) além de programas Python.
- Tipo automático: «app/site/página/jogo/chat tipo…» -> app web num só ficheiro HTML; contas/tabelas/gráficos -> Python (sandbox).
- App web: abre dentro da Aurora (iframe isolado), ecrã inteiro e descarregar .html. Aparece nos Artefactos.
- Resposta vazia ou cortada já não deixa o editor em branco: avisa e continua uma vez a resposta cortada."""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()
if "APP_SYS" in s: print("já aplicado"); sys.exit(0)
ini = s.index("const CODE_SYS = "); fim = s.index('$("#mskill").onclick = folhaSkills;')
NOVO = r'''const CODE_SYS = "És o programador da Aurora. Escreve UM programa Python 3 completo e correto para o pedido. Pode usar numpy, sympy, pandas, scipy, matplotlib e openpyxl; "
  + "não há internet. Imprime os resultados com print() e explica as unidades. Gráficos: plt.savefig('grafico.png'). Ficheiros a entregar: grava-os na pasta atual. "
  + "Responde só com um bloco ```python ... ``` e nada mais.";
const APP_SYS = "És o programador da Aurora. Cria UMA app web completa e funcional num ÚNICO ficheiro HTML (HTML + CSS + JavaScript no mesmo ficheiro, sem bibliotecas externas nem pedidos à internet). "
  + "Pensada primeiro para telemóvel (viewport, toque, letras legíveis) e bonita. Código compacto (idealmente menos de 600 linhas). Guarda os dados em localStorage (com try/catch). Textos em português de Portugal. "
  + "Tudo o que a interface mostra tem de funcionar de verdade: nada de botões falsos. Quando a app precisaria de outras pessoas ou de um servidor (ex.: chat), simula-o de forma credível na própria app "
  + "(contactos de exemplo, respostas automáticas, horas, vistos de lido, pesquisa) e diz num comentário no topo o que faltaria para ser real. "
  + "Responde só com um bloco ```html ... ``` que comece por <!DOCTYPE html> e acabe em </html>, e nada mais.";
const RE_APP = /\b(apps?|aplica[cç][aã]o|aplica[cç][oõ]es|site|website|p[aá]gina|jogo|game|interface|whatsapp|chat|messenger|formul[aá]rio|landing|loja|dashboard|painel|ecr[aã]|bot[aã]o|bot[oõ]es|html|to-?do|agenda)(?![A-Za-zÀ-ſ])/i;
function tipoDe(s_){ return s_.tipo === "html" || s_.tipo === "python" ? s_.tipo : (RE_APP.test(s_.pedido || "") ? "html" : "python"); }
function extrairCodigo(t, tipo){
  t = String(t || "");
  const m = t.match(tipo === "html" ? /```(?:html?)?\s*\n([\s\S]*?)(?:```|$)/i : /```(?:python|py)?\s*\n([\s\S]*?)(?:```|$)/i);
  return (m ? m[1] : t).trim();
}
async function chamarModelo(msgs, maxTok){
  const r = await apiAurora("/chat/completions", {model: "aurora-pro", messages: msgs, max_tokens: maxTok}, 300000);
  let j = {}; try { j = JSON.parse(r.text); } catch {}
  if (r.status !== 200) throw new Error((j.error && j.error.message) || ("erro " + r.status));
  const c = j.choices && j.choices[0] || {};
  return {texto: (c.message && c.message.content) || "", fim: c.finish_reason || ""};
}
async function pedirCodigo(pedido, anterior, erro, tipo){
  tipo = tipo || "python";
  const sys_ = tipo === "html" ? APP_SYS : CODE_SYS, lg = tipo === "html" ? "html" : "python";
  const msgs = [{role: "system", content: sys_}, {role: "user", content: anterior ? "Pedido: " + pedido + "\n\nCódigo atual:\n```" + lg + "\n" + anterior + "\n```\n\n" + (erro ? "Problema ou alteração pedida (aplica-a e devolve o ficheiro completo):\n" + String(erro).slice(-3000) : "Melhora-o e devolve o ficheiro completo.") : pedido}];
  let r = await chamarModelo(msgs, tipo === "html" ? 12000 : 4000), codigo = extrairCodigo(r.texto, tipo);
  if (!codigo) throw new Error("a resposta veio vazia" + (r.fim === "length" ? " (o pedido é grande demais para uma resposta — descreve menos de cada vez)" : "") + ". Tenta outra vez.");
  for (let i = 0; tipo === "html" && i < 2 && !/<\/html>\s*$/i.test(codigo); i++){   /* cortada pelo limite do servidor: pedir a continuação (até 2 vezes) */
    try {
      const c = await chamarModelo(msgs.concat([{role: "assistant", content: "```html\n" + codigo}, {role: "user", content: "A resposta foi cortada. Continua EXATAMENTE a partir do último carácter, sem repetir nada, até </html>."}]), 8000);
      const mais = String(c.texto).replace(/^```(?:html?)?\s*\n?/i, "").replace(/```\s*$/, ""); if (!mais.trim()) break;
      codigo += mais;
    } catch { break; }
  }
  return codigo.trim();
}
function guardarHtml(nome, html){
  const bytes = new TextEncoder().encode(html);
  if (window.AuroraPhone && AuroraPhone.guardarFicheiro){ const err = AuroraPhone.guardarFicheiro(nome, "text/html", b64de(bytes)); if (!err) return alerta("Guardado: " + nome); }
  const blob = new Blob([bytes], {type: "text/html"}), f = new File([blob], nome, {type: "text/html"});
  if (navigator.canShare && navigator.canShare({files: [f]})) return navigator.share({files: [f]}).catch(() => {});
  const u = URL.createObjectURL(blob), l = document.createElement("a"); l.href = u; l.download = nome; document.body.appendChild(l); l.click(); l.remove();
}
/* A app corre isolada (sem acesso à chave nem aos dados da Aurora). O localStorage dela é simulado e guardado pela Aurora, por sessão. */
function comDados(s_){
  let dados = {}; try { dados = JSON.parse(localStorage.getItem("aurora_appdata_" + s_.id) || "{}"); } catch {}
  const shim = "<script>(function(){var D=" + JSON.stringify(dados).replace(/</g, "\\u003c") + ",K=" + JSON.stringify(s_.id) + ";"
    + "function s(){try{parent.postMessage({auroraApp:K,dados:D},'*')}catch(e){}}"
    + "var m={getItem:function(k){return Object.prototype.hasOwnProperty.call(D,k)?D[k]:null},setItem:function(k,v){D[k]=String(v);s()},removeItem:function(k){delete D[k];s()},clear:function(){D={};s()},key:function(i){return Object.keys(D)[i]||null}};"
    + "Object.defineProperty(m,'length',{get:function(){return Object.keys(D).length}});"
    + "try{window.localStorage.getItem('x')}catch(e){try{Object.defineProperty(window,'localStorage',{value:m,configurable:true})}catch(e2){}}"
    + "window.addEventListener('error',function(e){try{parent.postMessage({auroraErro:K,msg:String(e.message||'erro'),linha:e.lineno||0},'*')}catch(x){}},true);"
    + "window.addEventListener('unhandledrejection',function(e){try{parent.postMessage({auroraErro:K,msg:'Promise: '+String(e.reason&&e.reason.message||e.reason),linha:0},'*')}catch(x){}});})();<\/script>";
  const h = s_.codigo || "", i = h.search(/<head[^>]*>/i);
  if (i >= 0){ const j = h.indexOf(">", i) + 1; return h.slice(0, j) + shim + h.slice(j); }
  return shim + h;
}
let errosApp = [];
window.addEventListener("message", e => {
  const d = e.data, f = document.getElementById("capp"); if (!d || !f || e.source !== f.contentWindow) return;
  if (typeof d.auroraErro === "string"){ if (errosApp.length < 20) errosApp.push({msg: String(d.msg || "").slice(0, 300), linha: +d.linha || 0}); return; }
  if (typeof d.auroraApp !== "string" || !/^c\d+$/.test(d.auroraApp)) return;
  try { const t = JSON.stringify(d.dados || {}); if (t.length < 2e6) localStorage.setItem("aurora_appdata_" + d.auroraApp, t); } catch {}
});
async function corrigirLinhas(codigo, erro, raio){
  const L = codigo.split("\n"), n = erro.linha;
  if (!(n >= 1 && n <= L.length)) return null;
  const a = Math.max(0, n - 1 - raio), b = Math.min(L.length, n + raio), trecho = L.slice(a, b).join("\n");
  const msgs = [{role: "system", content: "És o programador da Aurora. Corriges erros em apps HTML/JavaScript com a alteração mínima."},
    {role: "user", content: "Este excerto (linhas " + (a + 1) + " a " + b + ") de uma app HTML dá o erro «" + erro.msg + "» na linha " + n + ".\n"
      + "Devolve SÓ o excerto corrigido (as mesmas linhas, corrigidas), num bloco ```html ... ```, sem mais nada. Não mudes o que não for preciso.\n\n```html\n" + trecho + "\n```"}];
  const r = await chamarModelo(msgs, 6000), novo = extrairCodigo(r.texto, "html").replace(/^\n+|\n+$/g, "");
  if (!novo.trim() || novo.length < trecho.length * 0.5) return null;
  return L.slice(0, a).concat(novo.split("\n"), L.slice(b)).join("\n");
}
function nomeFicheiro(s_){ return ((s_.titulo || "app").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "app") + ".html"; }
function renderCode(){
  const el = $("#vcode"), ss = sessoes();
  if (sessAberta){ const s_ = ss.find(x => x.id === sessAberta); if (!s_){ sessAberta = null; return renderCode(); }
    const tipo = tipoDe(s_), html = tipo === "html";
    el.innerHTML = `<button class="btn ghost" id="cvolta" type="button">‹ Code</button><h2 style="font-size:24px">${esc(s_.titulo || "Sessão")}</h2>
      <h4>O que queres que o código faça</h4><textarea class="pinstr" id="cped" style="min-height:70px" placeholder="Ex.: uma app de chat tipo WhatsApp · calcula a prestação de um empréstimo">${esc(s_.pedido || "")}</textarea>
      <h4>Tipo</h4><select id="ctipo" class="pinstr" style="min-height:0;padding:10px"><option value="auto">Automático (${html ? "app web" : "programa Python"})</option><option value="html">App web (abre aqui no telemóvel/PC)</option><option value="python">Programa Python (contas, tabelas, gráficos)</option></select>
      <div class="code-acoes"><button class="btn pri" id="cpede" type="button">✨ ${s_.codigo ? "Escrever de novo" : "Escrever o código"}</button>${s_.codigo ? '<button class="btn" id="cmelhora" type="button">🔧 Pedir uma alteração</button>' : ""}</div>
      <h4 id="clabel">Código (${html ? "HTML" : "Python"})${s_.codigo ? ` · ${s_.codigo.split("\n").length} linhas` : ""}</h4><textarea class="code-ed" id="cedit" spellcheck="false" placeholder="O código aparece aqui.">${esc(s_.codigo || "")}</textarea>
      <div class="code-acoes">${html ? '<button class="btn pri" id="cabre" type="button">▶ Abrir a app</button><button class="btn" id="cbaixa" type="button">⬇ Descarregar .html</button>'
        : '<button class="btn pri" id="corre" type="button">▶ Executar</button>' + (s_.saida && s_.saida.exit_code ? '<button class="btn" id="ccorrige" type="button">🔧 Corrigir com a Aurora</button>' : "")}<button class="btn ghost" id="capaga" type="button">Apagar sessão</button></div>
      <div id="csaida"></div>`;
    $("#ctipo").value = s_.tipo === "html" || s_.tipo === "python" ? s_.tipo : "auto";
    const mostrar = (r, files) => { if (!r){ $("#csaida").innerHTML = ""; return; }
      $("#csaida").innerHTML = `<div class="code-out${r.exit_code ? " err" : ""}">${esc((r.stdout || "") + (r.stderr ? "\n" + r.stderr : "")) || "(sem saída)"}\n<small style="color:var(--mute)">${r.exit_code ? "terminou com erro " + r.exit_code : "concluído"} · ${r.ms} ms</small></div>`
        + (files || []).map(f => f.base64 && /\.(png|jpe?g|svg)$/i.test(f.name) ? `<img class="code-img" alt="" src="data:image/${/\.svg$/i.test(f.name) ? "svg+xml" : /\.png$/i.test(f.name) ? "png" : "jpeg"};base64,${f.base64}">`
          : f.base64 ? `<a class="dl" download="${esc(f.name)}" href="data:application/octet-stream;base64,${f.base64}">⬇ ${esc(f.name)}</a>` : `<div class="chip det">${esc(f.name)} (demasiado grande)</div>`).join(""); };
    const abrirApp = (tentativa) => {
      tentativa = tentativa || 0; errosApp = [];
      $("#csaida").innerHTML = `<div id="cerros"></div><div class="code-acoes"><button class="btn" id="cfull" type="button">⛶ Ecrã inteiro</button></div><iframe id="capp" title="App" sandbox="allow-scripts allow-forms allow-modals allow-popups" style="width:100%;height:72vh;border:1px solid var(--line);border-radius:16px;background:#fff"></iframe>`;
      $("#capp").srcdoc = comDados(s_);
      setTimeout(async () => {
        const er = errosApp.find(x => x.linha > 0) || errosApp[0], box = $("#cerros"); if (!er || !box) return;
        if (tentativa < 3 && er.linha > 0){
          box.innerHTML = `<div class="chip warn" style="display:block;margin:8px 0">🔧 A Aurora encontrou um erro na linha ${er.linha} (${esc(er.msg)}) e está a corrigi-lo… (${tentativa + 1}/3)</div>`;
          try { const novo = await corrigirLinhas(s_.codigo, er, tentativa ? 15 : 8); if (novo && novo !== s_.codigo){ s_.codigo = novo; guardarSessoes(ss); const ed = $("#cedit"); if (ed) ed.value = novo; return abrirApp(tentativa + 1); } } catch {}
        }
        box.innerHTML = `<div class="code-out err">A app tem um erro${er.linha ? " na linha " + er.linha : ""}: ${esc(er.msg)}</div><div class="code-acoes"><button class="btn" id="cfixall" type="button">🔧 Corrigir com a Aurora</button></div>`;
        $("#cfixall").onclick = () => escrever("#cfixall", s_.codigo, "A app dá este erro: " + er.msg + (er.linha ? " (linha " + er.linha + ")" : "") + ". Corrige-o.");
      }, 2500);
      $("#cfull").onclick = () => { const f = $("#capp"); (f.requestFullscreen || f.webkitRequestFullscreen || (() => {})).call(f); };
      $("#capp").scrollIntoView({behavior: "smooth", block: "start"}); };
    if (!html) mostrar(s_.saida, s_._files);
    const gravar = () => { s_.pedido = $("#cped").value; s_.codigo = $("#cedit").value; s_.tipo = $("#ctipo").value; s_.titulo = (s_.pedido || "Sessão").slice(0, 50); guardarSessoes(ss); };
    $("#cvolta").onclick = () => { gravar(); sessAberta = null; renderCode(); };
    $("#cped").onchange = gravar; $("#cped").oninput = () => { if ($("#ctipo").value !== "auto") return; const t = RE_APP.test($("#cped").value) ? "html" : "python"; $("#ctipo").options[0].text = "Automático (" + (t === "html" ? "app web" : "programa Python") + ")"; if (!s_.codigo) $("#clabel").textContent = "Código (" + (t === "html" ? "HTML" : "Python") + ")"; }; $("#cedit").onchange = gravar; $("#ctipo").onchange = () => { gravar(); renderCode(); };
    $("#cedit").onkeydown = e => { if (e.key === "Tab"){ e.preventDefault(); const t = e.target, i = t.selectionStart; t.setRangeText("    ", i, t.selectionEnd, "end"); } };
    $("#capaga").onclick = () => { if (!confirm("Apagar esta sessão de código?")) return; guardarSessoes(ss.filter(x => x !== s_)); try { localStorage.removeItem("aurora_appdata_" + s_.id); } catch {} sessAberta = null; renderCode(); };
    const escrever = async (botao, anterior, pedidoAlteracao) => { const b = $(botao), txt = b.textContent; b.disabled = true; b.textContent = html ? "A criar a app… (1–3 min)" : "A escrever…";
      try { s_.codigo = await pedirCodigo(s_.pedido, anterior, pedidoAlteracao, tipoDe(s_)); s_.saida = null; s_._files = null; guardarSessoes(ss); renderCode(); const ab = $("#cabre"); if (ab) ab.click(); }
      catch (e) { alerta("A Aurora não escreveu o código: " + (e.message || e)); b.disabled = false; b.textContent = txt; } };
    $("#cpede").onclick = () => { gravar(); if (!s_.pedido.trim()) return $("#cped").focus(); escrever("#cpede"); };
    const cm = $("#cmelhora"); if (cm) cm.onclick = () => { gravar(); const q = prompt("O que queres mudar?"); if (q && q.trim()) escrever("#cmelhora", s_.codigo, q.trim()); };
    if (html){ $("#cabre").onclick = () => { gravar(); if (!s_.codigo.trim()) return alerta("Primeiro carrega em «Escrever o código»."); abrirApp(); };
      $("#cbaixa").onclick = () => { gravar(); if (s_.codigo.trim()) guardarHtml(nomeFicheiro(s_), s_.codigo); }; }
    else {
    $("#corre").onclick = async () => { gravar(); if (!s_.codigo.trim()) return; const b = $("#corre"); b.disabled = true; b.textContent = "A executar…";
      try { const r = await apiAurora("/aurora/code", {code: s_.codigo, timeout_s: 60}, 120000); let j = {}; try { j = JSON.parse(r.text); } catch {}
        if (r.status !== 200) throw new Error((j.error && j.error.message) || ("erro " + r.status));
        s_.saida = {exit_code: j.exit_code, stdout: j.stdout, stderr: j.stderr, ms: j.ms}; s_._files = j.files; guardarSessoes(ss); renderCode();
      } catch (e) { alerta("Não consegui executar: " + (e.message || e)); b.disabled = false; b.textContent = "▶ Executar"; } };
    const cc = $("#ccorrige"); if (cc) cc.onclick = async () => { cc.disabled = true; cc.textContent = "A corrigir…";
      try { s_.codigo = await pedirCodigo(s_.pedido, s_.codigo, (s_.saida.stderr || "") + (s_.saida.stdout || ""), "python"); s_.saida = null; guardarSessoes(ss); renderCode(); } catch (e) { alerta(e.message || e); cc.disabled = false; } }; }
    return; }
  const disp = [{ic: "📱", n: "Este telemóvel", on: !!window.AuroraPhone}, {ic: "💻", n: "Este PC", on: !!window.auroraWeb}].filter(d => d.on);
  el.innerHTML = `<h2>Code</h2>${disp.length ? "<h4>Dispositivos</h4>" + disp.map(d => `<div class="cartao"><span class="ic">${d.ic}</span><span><b>${d.n}</b><small>ligado</small></span></div>`).join("") : ""}
    <h4>Sessões</h4>${ss.map(x => `<button class="cartao" data-s="${esc(x.id)}" type="button"><span class="ic">${tipoDe(x) === "html" ? "📱" : "⌨"}</span><span><b>${esc(x.titulo || "Sessão")}</b><small>${tipoDe(x) === "html" ? (x.codigo ? "app web pronta" : "app web por criar") : x.saida ? (x.saida.exit_code ? "com erro" : "executado") : "por executar"} · há ${quando(+x.id.slice(1))}</small></span></button>`).join("")
      || '<div class="vazio">🧑‍💻<br><b>Sessões de código</b><br>Pede à Aurora uma app (ex.: «app de chat tipo WhatsApp», «lista de tarefas da obra») e abre-a aqui mesmo,<br>ou um programa Python para contas, tabelas e gráficos (corre no servidor, sem internet).</div>'}
    <button class="fab" id="cnova" type="button">＋ Nova sessão</button>`;
  el.querySelectorAll("[data-s]").forEach(b => b.onclick = () => { sessAberta = b.dataset.s; renderCode(); });
  $("#cnova").onclick = () => { const l = sessoes(); const n = {id: "c" + Date.now(), titulo: "", pedido: "", codigo: "", tipo: "auto"}; l.unshift(n); guardarSessoes(l); sessAberta = n.id; renderCode(); };
}
'''
s = s[:ini] + NOVO + s[fim:]
a = '  return a;\n}\nfunction renderArtefactos(){'
assert s.count(a) == 1
s = s.replace(a, '  for (const x of sessoes()) if (tipoDe(x) === "html" && x.codigo) a.push({ic: "📱", n: x.titulo || "App", t: "App web", sess: x.id, c: {id: x.id.slice(1), title: "Code"}});\n' + a)
b = '$("#vart").querySelectorAll("[data-i]").forEach(b => b.onclick = () => { cur = a[+b.dataset.i].c; vista("conv"); });'
assert s.count(b) == 1
s = s.replace(b, '$("#vart").querySelectorAll("[data-i]").forEach(b => b.onclick = () => { const x = a[+b.dataset.i]; if (x.sess){ sessAberta = x.sess; vista("code"); return; } cur = x.c; vista("conv"); });')
s = s.replace("Aqui aparecem os documentos, imagens, vídeos e modelos 3D que a Aurora criar.", "Aqui aparecem os documentos, imagens, vídeos, modelos 3D e apps que a Aurora criar.")
# --- gravação do ecrã no Android (app nativa 1.16.0): usa AuroraPhone.gravarEcra quando existe ---
old_g = """async function gravarEcra(){
  if (gravador){ gravador.stop(); return; }"""
new_g = """let gravNativa = false;
function gravNativaInd(on){ let i = $("#gravInd"); if (on && !i){ i = document.createElement("button"); i.id = "gravInd"; i.type = "button"; i.textContent = "● A gravar — tocar para parar";
    i.style.cssText = "position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:9;background:#d93025;color:#fff;border:0;border-radius:999px;padding:8px 16px;font-weight:600";
    i.onclick = () => AuroraPhone.pararGravacao(); document.body.appendChild(i); } else if (!on && i) i.remove();
  const b = $("#fvid"); if (b) b.querySelector(".tx").firstChild.textContent = on ? "⏹ Parar a gravação " : "Gravar um vídeo do ecrã "; }
window.auroraGravacao = async () => {
  if (!window.AuroraPhone || !AuroraPhone.estadoGravacao) return;
  const e = AuroraPhone.estadoGravacao();
  if (e === "a_gravar"){ gravNativa = true; gravNativaInd(true); return; }
  gravNativa = false; gravNativaInd(false);
  if (e === "recusado") return alerta("Gravação cancelada.");
  if (e.startsWith("erro:")) return alerta("Não consegui gravar o ecrã: " + e.slice(5));
  if (e !== "pronto") return;
  const b64 = AuroraPhone.gravacaoBase64(); if (!b64) return alerta("A gravação ficou vazia.");
  const bin = atob(b64), u8 = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const nome = "ecra-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".mp4";
  vista("conv"); await addFiles([new File([u8], nome, {type: "video/mp4"})]);
  if (!$("#q").value) $("#q").value = "Vê este vídeo do meu ecrã e diz-me o que se passa."; $("#q").focus();
};
async function gravarEcra(){
  if (window.AuroraPhone && AuroraPhone.gravarEcra){
    if (gravNativa || AuroraPhone.estadoGravacao() === "a_gravar"){ AuroraPhone.pararGravacao(); return; }
    try { $("#fmais").close(); } catch {}
    const err = AuroraPhone.gravarEcra(); if (err) alerta("Não consegui gravar o ecrã: " + err);
    return;
  }
  if (gravador){ gravador.stop(); return; }"""
assert s.count(old_g) == 1; s = s.replace(old_g, new_g)
s = s.replace('alert(window.AuroraPhone ? "No telemóvel, gravar o ecrã chega com a próxima atualização da app Android. Por agora podes gravar com o botão do Android e anexar o vídeo com ＋." : "Este navegador não permite gravar o ecrã."); return; }',
              'alert(window.AuroraPhone ? "Para gravar o ecrã no telemóvel, instala a nova versão da app Android (1.16.0)." : "Este navegador não permite gravar o ecrã."); return; }')
s = s.replace('const VERSION = "1.21.0";', 'const VERSION = "1.21.1";')
open(p, "w", encoding="utf-8").write(s); print("ok fase 2d")
