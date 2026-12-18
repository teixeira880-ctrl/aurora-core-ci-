"""App 1.21.0 — fase 2b: conectores MCP personalizados (adicionar, testar, ligar/desligar) e skills do utilizador
(instruções guardadas que se ligam/desligam; ativas entram no pedido). Guardado só neste aparelho. Idempotente."""
import sys
W = sys.argv[1]; s = open(W, encoding="utf-8").read()
if "aurora_mcp" in s: print("já aplicado"); sys.exit(0)
HTML = """<dialog id="fconf" class="folha"><h3 id="fconft">Novo conector</h3>
  <input class="pnome" id="cnome" placeholder="Nome (ex.: Arquivo da obra)" maxlength="40">
  <input class="pnome" id="curl" placeholder="Endereço MCP (https://…)" style="margin-top:8px" autocomplete="off">
  <input class="pnome" id="ctok" type="password" placeholder="Token (opcional)" style="margin-top:8px" autocomplete="off">
  <div id="cres" style="color:var(--mute);font-size:13px;margin:8px 2px;min-height:18px"></div>
  <div class="row"><button type="button" class="btn ghost" id="ccanc">Cancelar</button><button type="button" class="btn ghost" id="ctest">Testar</button><button type="button" class="btn pri" id="cok">Guardar</button></div></dialog>
<dialog id="fskf" class="folha"><h3>Nova skill</h3>
  <input class="pnome" id="snome" placeholder="Nome (ex.: Mapa de quantidades)" maxlength="50">
  <input class="pnome" id="squando" placeholder="Quando usar (ex.: quando eu pedir quantidades)" style="margin-top:8px" maxlength="200">
  <textarea class="pinstr" id="sinstr" placeholder="Instruções que a Aurora segue sempre que esta skill está ligada…" style="margin-top:8px"></textarea>
  <div class="row" style="margin-top:8px"><button type="button" class="btn ghost" id="scanc">Cancelar</button><button type="button" class="btn pri" id="sok">Guardar</button></div></dialog>
<dialog id="dlg">"""
a = '<dialog id="dlg">'; assert s.count(a) == 1; s = s.replace(a, HTML)
# os conectores e skills ativos vão no pedido
a = ' { const pj = cur && cur.proj && projetos().find(p => p.id === cur.proj);'
assert s.count(a) == 1
s = s.replace(a, ' { const cs = conectores().filter(c => c.ativo); if (cs.length){ opts.conectores = cs.map(c => ({nome: c.nome, url: c.url, token: c.token || undefined})); opts.autorizacao = autorizacao(); }'
              ' const sk = skills().filter(x => x.ativo); if (sk.length) opts.system = sk.map(x => "SKILL «" + x.nome + "»" + (x.quando ? " (usar " + x.quando + ")" : "") + ":\\n" + x.instr.slice(0, 3000)).join("\\n\\n") + "\\n\\n" + opts.system; }' + a)
JS = r"""
/* ---- 1.21.0 fase 2b: conectores MCP e skills do utilizador ---- */
function conectores(){ try { return JSON.parse(localStorage.getItem("aurora_mcp") || "[]"); } catch { return []; } }
function guardarConectores(l){ try { localStorage.setItem("aurora_mcp", JSON.stringify(l.slice(0, 10))); } catch {} }
function skills(){ try { return JSON.parse(localStorage.getItem("aurora_skills") || "[]"); } catch { return []; } }
function guardarSkills(l){ try { localStorage.setItem("aurora_skills", JSON.stringify(l.slice(0, 30))); } catch {} }
function folhaConectores(){
  const cs = conectores();
  $("#fcont").textContent = "Conectores";
  $("#fconl").innerHTML = CONECT.filter(x => !/personalizado/.test(x[1])).map(([i, n, st]) => `<div class="linha"><span class="ic">${i}</span><span class="tx">${esc(n)}${/brevemente/.test(st) ? '<span class="breve">brevemente</span>' : `<small>${esc(st)}</small>`}</span></div>`).join("")
    + cs.map((c, k) => `<div class="linha"><span class="ic">🔌</span><span class="tx">${esc(c.nome)}<small>${esc(c.url.replace(/^https:\/\//, ""))}${c.nf ? " · " + c.nf + " ferramentas" : ""}</small></span><input type="checkbox" class="sw" data-cm="${k}" ${c.ativo ? "checked" : ""}><button type="button" class="ib" data-cx="${k}" style="background:none;border:0;color:var(--mute);font-size:18px" aria-label="Apagar">✕</button></div>`).join("")
    + `<button type="button" class="linha" id="cnovo"><span class="ic">＋</span><span class="tx">Adicionar conector personalizado (MCP)<small>Endereço https de um servidor MCP</small></span></button>`;
  $("#fconl").querySelectorAll("[data-cm]").forEach(b => b.onchange = () => { const l = conectores(); l[+b.dataset.cm].ativo = b.checked; guardarConectores(l); });
  $("#fconl").querySelectorAll("[data-cx]").forEach(b => b.onclick = () => { const l = conectores(); if (!confirm("Apagar o conector «" + l[+b.dataset.cx].nome + "»?")) return; l.splice(+b.dataset.cx, 1); guardarConectores(l); folhaConectores(); });
  $("#cnovo").onclick = () => { $("#cnome").value = ""; $("#curl").value = ""; $("#ctok").value = ""; $("#cres").textContent = ""; $("#fconf").showModal(); };
  if (!$("#fcon").open) $("#fcon").showModal();
}
async function testarConector(){
  const url = $("#curl").value.trim(); if (!/^https:\/\//.test(url)){ $("#cres").textContent = "O endereço tem de começar por https://"; return null; }
  $("#cres").textContent = "A testar…";
  try {
    const r = await T.request("POST", cfg.base.replace(/\/+$/, "") + "/aurora/mcp/test", {"Content-Type":"application/json", "Authorization":"Bearer " + cfg.key}, {url, token: $("#ctok").value.trim() || undefined}, 40000);
    let j = {}; try { j = JSON.parse(r.text); } catch {}
    if (r.status !== 200){ $("#cres").textContent = "❌ " + ((j.error && j.error.message) || ("erro " + r.status)); return null; }
    $("#cres").textContent = "✅ " + (j.server || "servidor MCP") + " · " + (j.tools || []).length + " ferramentas: " + (j.tools || []).slice(0, 6).map(t => t.name).join(", "); return j;
  } catch (e) { $("#cres").textContent = "❌ " + (e.message || e); return null; }
}
$("#ctest").onclick = testarConector;
$("#ccanc").onclick = () => $("#fconf").close();
$("#cok").onclick = async () => { const j = await testarConector(); if (!j) return;
  const l = conectores(); l.push({nome: $("#cnome").value.trim() || j.server || "Conector", url: $("#curl").value.trim(), token: $("#ctok").value.trim(), ativo: true, nf: (j.tools || []).length});
  guardarConectores(l); $("#fconf").close(); folhaConectores(); };
function folhaSkills(){
  const sk = skills();
  $("#fcont").textContent = "Skills";
  $("#fconl").innerHTML = SKILLS.map(([i, n, st]) => `<div class="linha"><span class="ic">${i}</span><span class="tx">${esc(n)}<small>${esc(st)}</small></span></div>`).join("")
    + (sk.length ? '<h4 style="color:var(--mute);font-weight:500;font-size:13.5px;margin:14px 2px 4px">As minhas skills</h4>' : "")
    + sk.map((x, k) => `<div class="linha"><span class="ic">📘</span><span class="tx">${esc(x.nome)}<small>${esc(x.quando || x.instr.slice(0, 60))}</small></span><input type="checkbox" class="sw" data-sk="${k}" ${x.ativo ? "checked" : ""}><button type="button" class="ib" data-sx="${k}" style="background:none;border:0;color:var(--mute);font-size:18px" aria-label="Apagar">✕</button></div>`).join("")
    + `<button type="button" class="linha" id="snovo"><span class="ic">＋</span><span class="tx">Criar uma skill<small>Instruções que a Aurora segue quando a skill está ligada</small></span></button>`;
  $("#fconl").querySelectorAll("[data-sk]").forEach(b => b.onchange = () => { const l = skills(); l[+b.dataset.sk].ativo = b.checked; guardarSkills(l); });
  $("#fconl").querySelectorAll("[data-sx]").forEach(b => b.onclick = () => { const l = skills(); if (!confirm("Apagar a skill «" + l[+b.dataset.sx].nome + "»?")) return; l.splice(+b.dataset.sx, 1); guardarSkills(l); folhaSkills(); });
  $("#snovo").onclick = () => { $("#snome").value = ""; $("#squando").value = ""; $("#sinstr").value = ""; $("#fskf").showModal(); };
  if (!$("#fcon").open) $("#fcon").showModal();
}
$("#scanc").onclick = () => $("#fskf").close();
$("#sok").onclick = () => { const n = $("#snome").value.trim(), ins = $("#sinstr").value.trim(); if (!n || !ins) return (n ? $("#sinstr") : $("#snome")).focus();
  const l = skills(); l.push({nome: n.slice(0, 50), quando: $("#squando").value.trim().slice(0, 200), instr: ins.slice(0, 6000), ativo: true}); guardarSkills(l); $("#fskf").close(); folhaSkills(); };
$("#mcon").onclick = folhaConectores;
$("#mskill").onclick = folhaSkills;
"""
a = '$("#fvid").onclick = gravarEcra;\n'; assert s.count(a) == 1; s = s.replace(a, a + JS)
# o conector personalizado deixa de estar «brevemente»
a = '["🔌", "Conector personalizado (MCP)", "brevemente"]'; assert s.count(a) == 1; s = s.replace(a, '["🔌", "Conector personalizado (MCP)", "disponível"]')
open(W, "w", encoding="utf-8").write(s); print("fase 2b aplicada")
