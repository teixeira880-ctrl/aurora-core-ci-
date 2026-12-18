"""App 1.21.0 — fase 2c: separador Code com sessões de código. A Aurora escreve Python, o utilizador pode editar, e o código corre
na sandbox do servidor (POST /v1/aurora/code: sem rede, limites de tempo/memória). Mostra a saída, gráficos e ficheiros criados;
se der erro, «Corrigir com a Aurora» envia o código e o erro ao modelo. Sessões guardadas neste aparelho. Idempotente."""
import sys
W = sys.argv[1]; s = open(W, encoding="utf-8").read()
if "aurora_code_sess" in s: print("já aplicado"); sys.exit(0)
CSS = """
.code-ed{width:100%;min-height:220px;font:13px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:#0f1412;color:#d7f5e3;border:1px solid var(--line);border-radius:14px;padding:12px;tab-size:4;white-space:pre}
.code-out{white-space:pre-wrap;font:12.5px/1.45 ui-monospace,Menlo,Consolas,monospace;background:var(--panel2);border:1px solid var(--line);border-radius:14px;padding:10px;max-height:320px;overflow:auto;margin-top:8px}
.code-out.err{border-color:var(--bad)}.code-img{max-width:100%;border-radius:12px;margin-top:8px;background:#fff}
.code-acoes{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
"""
a = "</style>"; s = s.replace(a, CSS + a, 1)
JS = r"""
/* ---- 1.21.0 fase 2c: sessões de código (sandbox no servidor) ---- */
let sessAberta = null;
function sessoes(){ try { return JSON.parse(localStorage.getItem("aurora_code_sess") || "[]"); } catch { return []; } }
function guardarSessoes(l){ try { localStorage.setItem("aurora_code_sess", JSON.stringify(l.slice(0, 40), (k, v) => k === "files" ? undefined : v)); } catch {} }
function apiAurora(rota, corpo, ms){ return T.request("POST", cfg.base.replace(/\/+$/, "") + rota, {"Content-Type":"application/json", "Authorization":"Bearer " + cfg.key}, corpo, ms || 180000); }
const CODE_SYS = "És o programador da Aurora. Escreve UM programa Python 3 completo e correto para o pedido. Pode usar numpy, sympy, pandas, scipy, matplotlib e openpyxl; "
  + "não há internet. Imprime os resultados com print() e explica as unidades. Gráficos: plt.savefig('grafico.png'). Ficheiros a entregar: grava-os na pasta atual. "
  + "Responde só com um bloco ```python ... ``` e nada mais.";
function extrairCodigo(t){ const m = String(t || "").match(/```(?:python|py)?\s*\n([\s\S]*?)```/i); return (m ? m[1] : String(t || "")).trim(); }
async function pedirCodigo(pedido, anterior, erro){
  const msgs = [{role: "system", content: CODE_SYS}, {role: "user", content: anterior ? "Pedido: " + pedido + "\n\nCódigo atual:\n```python\n" + anterior + "\n```\n\nDeu este erro (corrige-o e devolve o programa completo):\n" + String(erro || "").slice(-3000) : pedido}];
  const r = await apiAurora("/chat/completions", {model: "aurora-pro", messages: msgs, max_tokens: 3000}, 240000);
  let j = {}; try { j = JSON.parse(r.text); } catch {}
  if (r.status !== 200) throw new Error((j.error && j.error.message) || ("erro " + r.status));
  return extrairCodigo(j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content);
}
function renderCode(){
  const el = $("#vcode"), ss = sessoes();
  if (sessAberta){ const s_ = ss.find(x => x.id === sessAberta); if (!s_){ sessAberta = null; return renderCode(); }
    el.innerHTML = `<button class="btn ghost" id="cvolta" type="button">‹ Code</button><h2 style="font-size:24px">${esc(s_.titulo || "Sessão")}</h2>
      <h4>O que queres que o código faça</h4><textarea class="pinstr" id="cped" style="min-height:70px">${esc(s_.pedido || "")}</textarea>
      <div class="code-acoes"><button class="btn pri" id="cpede" type="button">✨ Escrever o código</button></div>
      <h4>Código (Python)</h4><textarea class="code-ed" id="cedit" spellcheck="false">${esc(s_.codigo || "")}</textarea>
      <div class="code-acoes"><button class="btn pri" id="corre" type="button">▶ Executar</button>${s_.saida && s_.saida.exit_code ? '<button class="btn" id="ccorrige" type="button">🔧 Corrigir com a Aurora</button>' : ""}<button class="btn ghost" id="capaga" type="button">Apagar sessão</button></div>
      <div id="csaida"></div>`;
    const mostrar = (r, files) => { if (!r){ $("#csaida").innerHTML = ""; return; }
      $("#csaida").innerHTML = `<div class="code-out${r.exit_code ? " err" : ""}">${esc((r.stdout || "") + (r.stderr ? "\n" + r.stderr : "")) || "(sem saída)"}\n<small style="color:var(--mute)">${r.exit_code ? "terminou com erro " + r.exit_code : "concluído"} · ${r.ms} ms</small></div>`
        + (files || []).map(f => f.base64 && /\.(png|jpe?g|svg)$/i.test(f.name) ? `<img class="code-img" alt="" src="data:image/${/\.svg$/i.test(f.name) ? "svg+xml" : /\.png$/i.test(f.name) ? "png" : "jpeg"};base64,${f.base64}">`
          : f.base64 ? `<a class="dl" download="${esc(f.name)}" href="data:application/octet-stream;base64,${f.base64}">⬇ ${esc(f.name)}</a>` : `<div class="chip det">${esc(f.name)} (demasiado grande)</div>`).join(""); };
    mostrar(s_.saida, s_._files);
    const gravar = () => { s_.pedido = $("#cped").value; s_.codigo = $("#cedit").value; s_.titulo = (s_.pedido || "Sessão").slice(0, 50); guardarSessoes(ss); };
    $("#cvolta").onclick = () => { gravar(); sessAberta = null; renderCode(); };
    $("#cped").onchange = gravar; $("#cedit").onchange = gravar;
    $("#cedit").onkeydown = e => { if (e.key === "Tab"){ e.preventDefault(); const t = e.target, i = t.selectionStart; t.setRangeText("    ", i, t.selectionEnd, "end"); } };
    $("#capaga").onclick = () => { if (!confirm("Apagar esta sessão de código?")) return; guardarSessoes(ss.filter(x => x !== s_)); sessAberta = null; renderCode(); };
    $("#cpede").onclick = async () => { gravar(); if (!s_.pedido.trim()) return $("#cped").focus(); const b = $("#cpede"); b.disabled = true; b.textContent = "A escrever…";
      try { s_.codigo = await pedirCodigo(s_.pedido); s_.saida = null; guardarSessoes(ss); renderCode(); } catch (e) { alert("A Aurora não escreveu o código: " + (e.message || e)); b.disabled = false; b.textContent = "✨ Escrever o código"; } };
    $("#corre").onclick = async () => { gravar(); if (!s_.codigo.trim()) return; const b = $("#corre"); b.disabled = true; b.textContent = "A executar…";
      try { const r = await apiAurora("/aurora/code", {code: s_.codigo, timeout_s: 60}, 120000); let j = {}; try { j = JSON.parse(r.text); } catch {}
        if (r.status !== 200) throw new Error((j.error && j.error.message) || ("erro " + r.status));
        s_.saida = {exit_code: j.exit_code, stdout: j.stdout, stderr: j.stderr, ms: j.ms}; s_._files = j.files; guardarSessoes(ss); renderCode();
      } catch (e) { alert("Não consegui executar: " + (e.message || e)); b.disabled = false; b.textContent = "▶ Executar"; } };
    const cc = $("#ccorrige"); if (cc) cc.onclick = async () => { cc.disabled = true; cc.textContent = "A corrigir…";
      try { s_.codigo = await pedirCodigo(s_.pedido, s_.codigo, (s_.saida.stderr || "") + (s_.saida.stdout || "")); s_.saida = null; guardarSessoes(ss); renderCode(); } catch (e) { alert(e.message || e); cc.disabled = false; } };
    return; }
  const disp = [{ic: "📱", n: "Este telemóvel", on: !!window.AuroraPhone}, {ic: "💻", n: "Este PC", on: !!window.auroraWeb}].filter(d => d.on);
  el.innerHTML = `<h2>Code</h2>${disp.length ? "<h4>Dispositivos</h4>" + disp.map(d => `<div class="cartao"><span class="ic">${d.ic}</span><span><b>${d.n}</b><small>ligado</small></span></div>`).join("") : ""}
    <h4>Sessões</h4>${ss.map(x => `<button class="cartao" data-s="${esc(x.id)}" type="button"><span class="ic">⌨</span><span><b>${esc(x.titulo || "Sessão")}</b><small>${x.saida ? (x.saida.exit_code ? "com erro" : "executado") : "por executar"} · há ${quando(+x.id.slice(1))}</small></span></button>`).join("")
      || '<div class="vazio">🧑‍💻<br><b>Sessões de código</b><br>Pede à Aurora um programa (contas, tabelas, gráficos, conversões).<br>Corre num ambiente seguro no servidor, sem internet.</div>'}
    <button class="fab" id="cnova" type="button">＋ Nova sessão</button>`;
  el.querySelectorAll("[data-s]").forEach(b => b.onclick = () => { sessAberta = b.dataset.s; renderCode(); });
  $("#cnova").onclick = () => { const l = sessoes(); const n = {id: "c" + Date.now(), titulo: "", pedido: "", codigo: ""}; l.unshift(n); guardarSessoes(l); sessAberta = n.id; renderCode(); };
}
"""
a = '$("#mcon").onclick = folhaConectores;\n'; assert s.count(a) == 1; s = s.replace(a, a + JS)
open(W, "w", encoding="utf-8").write(s); print("fase 2c aplicada")
