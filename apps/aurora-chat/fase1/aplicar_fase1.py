"""App Aurora 1.21.0 — fase 1 das funções «como o Claude»:
barra de baixo (Conversas · Projetos · Code · Artefactos), menu + (Conectores, Skills, Mais…) e painel Mais
(gravar vídeo, autorização, dispositivo, pesquisa, memória). Projetos: instruções próprias por projeto, enviadas com cada
pedido das suas conversas. Artefactos: tudo o que a Aurora gerou (PDF, 3D, vídeo) nas conversas guardadas.
Idempotente. Uso: python3 aplicar_fase1.py index.html"""
import sys, re
f = sys.argv[1]; s = open(f, encoding="utf-8").read()
if "id=\"abas\"" in s: print("já aplicado"); sys.exit(0)
CSS = r"""
/* ---- 1.21.0 fase 1: barra de baixo, vistas, menu Mais ---- */
#abas{display:flex;justify-content:space-around;padding:6px 8px calc(6px + env(safe-area-inset-bottom));border-top:1px solid var(--line);background:var(--panel)}
#abas button{flex:1;background:none;border:0;color:var(--mute);display:flex;flex-direction:column;align-items:center;gap:2px;font-size:11.5px;padding:6px 0;border-radius:14px}
#abas button i{font-style:normal;font-size:20px;line-height:1}
#abas button.on{color:var(--ink);background:var(--panel2)}
.vista{flex:1;overflow:auto;padding:14px 18px 24px;display:none}
#main.v-proj #vproj,#main.v-code #vcode,#main.v-art #vart{display:block}
#main.v-proj #log,#main.v-proj #bar,#main.v-code #log,#main.v-code #bar,#main.v-art #log,#main.v-art #bar{display:none}
.vista h2{font-size:30px;font-weight:600;margin:6px 0 14px}
.vista h4{color:var(--mute);font-weight:500;font-size:13.5px;margin:18px 0 6px}
.cartao{display:flex;gap:14px;align-items:center;background:var(--panel2);border:1px solid var(--line);border-radius:18px;padding:12px 14px;margin:8px 0;width:100%;text-align:left;color:var(--ink)}
.cartao .ic{width:46px;height:46px;border-radius:12px;display:grid;place-items:center;font-size:22px;background:var(--panel);flex:none}
.cartao b{display:block;font-weight:600;font-size:15.5px}.cartao small{color:var(--mute);font-size:12.5px}
.fab{position:sticky;bottom:8px;margin:18px 0 0 auto;display:block;background:var(--ink);color:var(--bg);border:0;border-radius:999px;padding:13px 22px;font-size:15px;font-weight:600}
.vazio{color:var(--mute);text-align:center;margin:12vh 8px;line-height:1.5}
.folha{border:0;border-radius:22px 22px 0 0;padding:14px 16px calc(14px + env(safe-area-inset-bottom));width:100%;max-width:560px;margin:auto auto 0;background:var(--panel);color:var(--ink)}
.folha::backdrop{background:#0008}.folha h3{text-align:center;margin:2px 0 12px;font-weight:600}
.linha{display:flex;align-items:center;gap:12px;background:var(--panel2);border-radius:16px;padding:12px 14px;margin:8px 0;width:100%;border:0;color:var(--ink);text-align:left}
.linha .ic{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;background:var(--panel);font-size:18px;flex:none}
.linha .tx{flex:1}.linha small{display:block;color:var(--mute);font-size:12.5px}
.linha select{background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:10px;padding:6px}
.sw{appearance:none;width:46px;height:28px;border-radius:999px;background:var(--line);position:relative;flex:none}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:#fff;transition:left .15s}
.sw:checked{background:#2f80ed}.sw:checked::after{left:21px}
.breve{font-size:11px;color:var(--warn);border:1px solid currentColor;border-radius:999px;padding:1px 7px;margin-left:6px}
.proj-tag{display:inline-block;font-size:12px;color:var(--mute);border:1px solid var(--line);border-radius:999px;padding:2px 10px;margin:0 0 6px 16px}
textarea.pinstr{width:100%;min-height:120px;background:var(--panel2);color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:10px;font:inherit}
input.pnome{width:100%;background:var(--panel2);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:10px;font:inherit}
body.preto #abas{background:rgba(10,10,13,.95)}body.preto .cartao,body.preto .linha{background:rgba(255,255,255,.05);border-color:rgba(212,175,55,.2)}
body:not(.preto) #abas{background:rgba(251,250,246,.97)}
"""
a = "</style>"; assert s.count(a) >= 1; s = s.replace(a, CSS + a, 1)

HTML_VISTAS = """
  <section id="vproj" class="vista"></section>
  <section id="vcode" class="vista"></section>
  <section id="vart" class="vista"></section>
  <nav id="abas" aria-label="Secções">
    <button type="button" data-v="conv" class="on"><i>💬</i><span>Conversas</span></button>
    <button type="button" data-v="proj"><i>🗂</i><span>Projetos</span></button>
    <button type="button" data-v="code"><i>⌨</i><span>Code</span></button>
    <button type="button" data-v="art"><i>🧩</i><span>Artefactos</span></button>
  </nav>
</main>"""
a = '    <div class="note">A Aurora pode cometer erros; os cálculos de obra usam motores exatos.</div>\n  </div>\n</main>'
assert s.count(a) == 1, "fim do main"
s = s.replace(a, a[:-len("</main>")] + HTML_VISTAS.lstrip("\n"))

a = '<button type="button" id="m3dbtn">🧊 Criar modelo 3D de uma foto</button></div>'
assert s.count(a) == 1
s = s.replace(a, '<button type="button" id="m3dbtn">🧊 Criar modelo 3D de uma foto</button><hr style="border:0;border-top:1px solid var(--line);margin:4px 6px"><button type="button" id="mcon">🔌 Conectores</button><button type="button" id="mskill">📘 Skills</button><button type="button" id="mmais">⋯ Mais</button></div>')

FOLHAS = """<dialog id="fmais" class="folha"><h3>Mais</h3>
  <button type="button" class="linha" id="fvid"><span class="ic">🎥</span><span class="tx">Gravar um vídeo do ecrã<span class="breve">brevemente</span><small>Mostra à Aurora o que está a acontecer</small></span></button>
  <div class="linha"><span class="ic">⏩</span><span class="tx">Autorização<small>Antes de mexer em apps ou sites</small></span><select id="fautoriz"><option value="auto">Auto</option><option value="perguntar">Perguntar antes</option></select></div>
  <div class="linha"><span class="ic">💻</span><span class="tx">Dispositivo<small id="fdisp">—</small></span></div>
  <div class="linha"><span class="ic">🌐</span><span class="tx">Pesquisa na internet</span><input type="checkbox" class="sw" id="fweb"></div>
  <div class="linha"><span class="ic">🧠</span><span class="tx">Memória<small>Usar a memória validada da Aurora</small></span><input type="checkbox" class="sw" id="fmem"></div>
  <button type="button" class="btn" style="width:100%;text-align:center;margin-top:6px" id="fmaisok">Fechar</button></dialog>
<dialog id="fcon" class="folha"><h3 id="fcont">Conectores</h3><div id="fconl"></div>
  <button type="button" class="btn" style="width:100%;text-align:center;margin-top:6px" id="fconok">Fechar</button></dialog>
<dialog id="fproj" class="folha"><h3>Novo projeto</h3>
  <input class="pnome" id="pnome" placeholder="Nome do projeto (ex.: Moradia Braga)" maxlength="60">
  <h4 style="color:var(--mute);font-weight:500;font-size:13.5px;margin:12px 0 6px">Instruções do projeto</h4>
  <textarea class="pinstr" id="pinstr" placeholder="O que a Aurora deve saber sempre neste projeto (cliente, normas, morada, preferências)…"></textarea>
  <div class="row" style="margin-top:10px"><button type="button" class="btn ghost" id="pcanc">Cancelar</button><button type="button" class="btn pri" id="pok">Guardar</button></div></dialog>
<dialog id="dlg">"""
a = '<dialog id="dlg">'; assert s.count(a) == 1; s = s.replace(a, FOLHAS)

# projeto da conversa: nova conversa herda o projeto aberto; o pedido leva as instruções do projeto
a = 'if (!cur){ cur = {id:String(Date.now()), title:"", msgs:[]}; convs.unshift(cur); }'
assert s.count(a) == 1
s = s.replace(a, 'if (!cur){ cur = {id:String(Date.now()), title:"", msgs:[]}; if (projAberto) cur.proj = projAberto; convs.unshift(cur); }')
a = 'const opts = {memory: cfg.mem !== false}; const h = histCtx(); opts.system = IDENT() + (h ? "\\n" + h : "");'
assert s.count(a) == 1
s = s.replace(a, a + ' { const pj = cur && cur.proj && projetos().find(p => p.id === cur.proj); if (pj && pj.instr) opts.system = "INSTRUÇÕES DO PROJETO «" + pj.nome + "» (seguir sempre):\\n" + pj.instr.slice(0, 4000) + "\\n\\n" + opts.system; }')
# autorização «perguntar antes» antes do agente mexer em apps/sites
a = '    agente(text.replace(/^🎤\\s*/, "").replace(/^\\s*(?:ol[aá]\\s+)?aurora[\\s,!.:]*/i, "")); return; }'
assert s.count(a) == 1, "agente"
s = s.replace(a, '    if (autorizacao() === "perguntar" && !confirm("A Aurora vai controlar " + (DISP && DISP.web ? "o navegador neste PC" : "o telemóvel") + " para:\\n\\n" + text.slice(0, 300) + "\\n\\nContinuar?")) return;\n' + a)
a = 'const VERSION = "1.20.1";'; assert s.count(a) == 1; s = s.replace(a, 'const VERSION = "1.21.0";')

JS = r"""
/* ---- 1.21.0 fase 1: Projetos, Code, Artefactos, menu + e Mais ---- */
let projAberto = null;
function projetos(){ try { return JSON.parse(localStorage.getItem("aurora_proj") || "[]"); } catch { return []; } }
function guardarProjetos(l){ try { localStorage.setItem("aurora_proj", JSON.stringify(l.slice(0, 100))); } catch {} }
function autorizacao(){ try { return localStorage.getItem("aurora_autoriz") || "auto"; } catch { return "auto"; } }
function quando(t){ const d = (Date.now() - t) / 60000; if (d < 60) return Math.max(1, Math.round(d)) + " min"; if (d < 1440) return Math.round(d / 60) + " h"; return Math.round(d / 1440) + " d"; }
function vista(v){
  const m = $("#main"); m.classList.remove("v-proj", "v-code", "v-art"); if (v !== "conv") m.classList.add("v-" + v);
  document.querySelectorAll("#abas button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  if (v === "proj") renderProjetos(); else if (v === "code") renderCode(); else if (v === "art") renderArtefactos();
  if (v === "conv") renderAll();
}
function renderProjetos(){
  const ps = projetos(), el = $("#vproj");
  if (projAberto){ const p = ps.find(x => x.id === projAberto); if (!p){ projAberto = null; return renderProjetos(); }
    const cs = convs.filter(c => c.proj === p.id);
    el.innerHTML = `<button class="btn ghost" id="pvolta" type="button">‹ Projetos</button><h2>${esc(p.nome)}</h2>
      <h4>Instruções do projeto</h4><textarea class="pinstr" id="pedit">${esc(p.instr || "")}</textarea>
      <div class="row" style="margin-top:6px"><button class="btn ghost" id="papaga" type="button">Apagar projeto</button><button class="btn pri" id="pgrava" type="button">Guardar instruções</button></div>
      <h4>Conversas (${cs.length})</h4>${cs.map(c => `<button class="cartao" data-c="${esc(c.id)}" type="button"><span class="ic">💬</span><span><b>${esc(c.title || "Conversa")}</b><small>há ${quando(+c.id)}</small></span></button>`).join("") || '<div class="vazio">Ainda sem conversas neste projeto.</div>'}
      <button class="fab" id="pnova" type="button">＋ Nova conversa no projeto</button>`;
    $("#pvolta").onclick = () => { projAberto = null; renderProjetos(); };
    $("#pgrava").onclick = () => { p.instr = $("#pedit").value.slice(0, 8000); guardarProjetos(ps); $("#pgrava").textContent = "Guardado ✓"; };
    $("#papaga").onclick = () => { if (!confirm("Apagar o projeto «" + p.nome + "»? As conversas ficam, sem projeto.")) return; guardarProjetos(ps.filter(x => x !== p)); convs.forEach(c => { if (c.proj === p.id) delete c.proj; }); saveConvs(); projAberto = null; renderProjetos(); };
    $("#pnova").onclick = () => { cur = null; vista("conv"); $("#q").focus(); };
    el.querySelectorAll("[data-c]").forEach(b => b.onclick = () => { cur = convs.find(c => c.id === b.dataset.c) || null; vista("conv"); });
    return; }
  el.innerHTML = `<h2>Projetos</h2>${ps.length ? "<h4>Todos</h4>" + ps.map(p => `<button class="cartao" data-p="${esc(p.id)}" type="button"><span class="ic">🗂</span><span><b>${esc(p.nome)}</b><small>${convs.filter(c => c.proj === p.id).length} conversa(s) · criado há ${quando(p.criado)}</small></span></button>`).join("")
    : '<div class="vazio">Um projeto junta conversas sobre a mesma obra ou cliente.<br>A Aurora segue as instruções do projeto em todas elas.</div>'}
    <button class="fab" id="pnovo" type="button">＋ Novo projeto</button>`;
  el.querySelectorAll("[data-p]").forEach(b => b.onclick = () => { projAberto = b.dataset.p; renderProjetos(); });
  $("#pnovo").onclick = () => { $("#pnome").value = ""; $("#pinstr").value = ""; $("#fproj").showModal(); };
}
function renderCode(){
  const disp = [{ic: "📱", n: "Este telemóvel", s: window.AuroraPhone ? "ligado — apps e chamadas" : "", on: !!window.AuroraPhone},
                {ic: "💻", n: "Este PC", s: window.auroraWeb ? "ligado — navegador da Aurora" : "", on: !!window.auroraWeb}].filter(d => d.on);
  $("#vcode").innerHTML = `<h2>Code</h2><h4>Dispositivos</h4>${disp.map(d => `<div class="cartao"><span class="ic">${d.ic}</span><span><b>${d.n}</b><small>${d.s}</small></span></div>`).join("")}
    <div class="cartao" style="opacity:.75"><span class="ic">＋</span><span><b>Adicionar um dispositivo</b><small>Instale a Aurora no PC (Aurora-Instalar.exe) e use a mesma chave</small></span></div>
    <div class="vazio">🧑‍💻<br><b>Sessões de código</b> <span class="breve">brevemente</span><br>Pedir à Aurora para criar uma função, corrigir um erro ou explicar código num dispositivo.</div>`;
}
function artefactos(){
  const a = [];
  for (const c of convs) for (const m of c.msgs || []) {
    if (m.role !== "ai") continue;
    if (m.pdf) a.push({ic: "📄", n: m.pdf.nome || "documento.pdf", t: "PDF", c});
    if (m.glbUrl) a.push({ic: "🧊", n: "Modelo 3D", t: "3D (.glb)", c});
    if (m.vid) a.push({ic: "🎬", n: "Vídeo", t: m.vid.estado === "pronto" ? "Vídeo" : "Vídeo (" + (m.vid.estado || "…") + ")", c});
    if (m.imgfmt || m.temImg) a.push({ic: "🖼", n: "Imagem", t: "Imagem", c});
  }
  return a;
}
function renderArtefactos(){
  const a = artefactos();
  $("#vart").innerHTML = `<h2>Artefactos</h2>${a.length ? a.map((x, i) => `<button class="cartao" data-i="${i}" type="button"><span class="ic">${x.ic}</span><span><b>${esc(x.n)}</b><small>${esc(x.t)} · ${esc(x.c.title || "Conversa")} · há ${quando(+x.c.id)}</small></span></button>`).join("")
    : '<div class="vazio">Aqui aparecem os documentos, imagens, vídeos e modelos 3D que a Aurora criar.</div>'}`;
  $("#vart").querySelectorAll("[data-i]").forEach(b => b.onclick = () => { cur = a[+b.dataset.i].c; vista("conv"); });
}
const CONECT = [["🏗", "ConstruPilot", "ligado — a Aurora controla a plataforma"], ["🌐", "Pesquisa na internet", "ligado"], ["📧", "Gmail / Google Drive", "brevemente"], ["📅", "Calendário", "brevemente"], ["🔌", "Conector personalizado (MCP)", "brevemente"]];
const SKILLS = [["🧮", "Cálculo de obra", "motores exatos (Eurocódigos, betão, armaduras)"], ["📄", "Ler documentos", "PDF até 40 MB, digitalizados, ZIP completo"], ["🎨", "Imagens", "criar e editar fotos"], ["🎬", "Vídeo", "criar vídeos curtos"], ["🧊", "3D", "modelo 3D a partir de uma foto"], ["🖥", "Ler ecrãs", "dizer o que está no ecrã e onde tocar"]];
function folhaLista(titulo, l){ $("#fcont").textContent = titulo; $("#fconl").innerHTML = l.map(([i, n, s]) => `<div class="linha"><span class="ic">${i}</span><span class="tx">${esc(n)}${/brevemente/.test(s) ? '<span class="breve">brevemente</span>' : `<small>${esc(s)}</small>`}</span></div>`).join(""); $("#fcon").showModal(); }
$("#mcon").onclick = () => folhaLista("Conectores", CONECT);
$("#mskill").onclick = () => folhaLista("Skills", SKILLS);
$("#mmais").onclick = () => { $("#fautoriz").value = autorizacao(); $("#fweb").checked = $("#web").checked; $("#fmem").checked = cfg.mem !== false;
  $("#fdisp").textContent = window.auroraWeb ? "Este PC (navegador da Aurora)" : window.AuroraPhone ? "Este telemóvel" : "Este navegador"; $("#fmais").showModal(); };
$("#fautoriz").onchange = e => { try { localStorage.setItem("aurora_autoriz", e.target.value); } catch {} };
$("#fweb").onchange = e => { $("#web").checked = e.target.checked; };
$("#fmem").onchange = async e => { cfg.mem = e.target.checked; await T.setConfig(cfg); };
$("#fvid").onclick = () => alert("Gravar vídeo do ecrã chega na próxima fase.");
$("#fmaisok").onclick = () => $("#fmais").close(); $("#fconok").onclick = () => $("#fcon").close();
$("#pcanc").onclick = () => $("#fproj").close();
$("#pok").onclick = () => { const n = $("#pnome").value.trim(); if (!n) return $("#pnome").focus();
  const ps = projetos(); const p = {id: "p" + Date.now(), nome: n.slice(0, 60), instr: $("#pinstr").value.slice(0, 8000), criado: Date.now()};
  ps.unshift(p); guardarProjetos(ps); $("#fproj").close(); projAberto = p.id; renderProjetos(); };
document.querySelectorAll("#abas button").forEach(b => b.onclick = () => { if (b.dataset.v !== "proj") projAberto = b.dataset.v === "conv" ? projAberto : projAberto; vista(b.dataset.v); });
$("#new").addEventListener("click", () => { projAberto = null; vista("conv"); });
"""
a = "</script>\n</body>"
if s.count(a) != 1:
    i = s.rindex("</script>"); s = s[:i] + JS + s[i:]
else: s = s.replace(a, JS + a)
open(f, "w", encoding="utf-8").write(s); print("fase 1 aplicada")
