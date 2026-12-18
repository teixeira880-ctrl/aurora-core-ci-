"use strict";

const byId = (id) => document.getElementById(id);
const scopes = new Map();
const labels = {project: "Projetos / Empréstimos", science: "Ciência", research: "Investigação", memory: "Memória", chat: "Conversa", agents: "Planos", code: "Programação"};
const names = {camera: "Câmara", tripod: "Tripé"};
let snapshot = null;
let working = false;
let accessMode = "scope_tokens";
let epoch = 0;
let dialogEpoch = 0;

class EndedSession extends Error {}

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function status(element, message, error = false) {
  element.textContent = message;
  element.classList.toggle("error", error);
}

async function api(path, scope, data) {
  if (!scopes.has(scope)) {
    if (accessMode === "identity" && scopes.size) throw new Error("A sua identidade não tem acesso a esta área.");
    openAccess();
    throw new Error("Configure o acesso a esta área.");
  }
  const started = epoch;
  const headers = {Authorization: "Bearer " + scopes.get(scope)};
  const inference = data !== undefined && ["/v1/chat", "/v1/agent/proposals", "/v1/code/drafts", "/v1/code/repair"].includes(path);
  const options = {headers, signal: AbortSignal.timeout(path === "/v1/agent/team-proposals" ? 250000 : inference ? 95000 : 8000)};
  if (data !== undefined) {
    options.method = "POST";
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  let response, output;
  try {
    response = await fetch(path, options);
    output = await response.json();
  } finally {
    if (started !== epoch) throw new EndedSession();
  }
  if (!response.ok) {
    let message = "A operação falhou.";
    if (response.status === 401) message = "Acesso recusado. Confirme a credencial.";
    if (response.status === 403) message = "A sua identidade não tem acesso a esta área.";
    if (response.status === 404) message = "O registo solicitado não está disponível.";
    if (response.status === 409) message = scope === "chat" ? "A conversa mudou. Consulte o histórico atualizado." : "O inventário mudou ou o equipamento está indisponível.";
    if (response.status === 429) message = "O modelo local está ocupado ou atingiu o limite desta área.";
    if (response.status === 503) message = "O serviço local está indisponível.";
    if (response.status === 400) message = "Verifique os dados introduzidos.";
    throw new Error(message);
  }
  return output;
}

const menu = document.querySelectorAll("nav button");
for (const button of menu) {
  button.addEventListener("click", () => {
    for (const other of menu) {
      const current = other === button;
      other.classList.toggle("selected", current);
      if (current) other.setAttribute("aria-current", "page");
      else other.removeAttribute("aria-current");
      byId(other.dataset.panel).hidden = !current;
    }
    byId("area").textContent = labels[button.dataset.panel];
    if (button.dataset.panel === "chat") loadChat();
  });
}

function openAccess() {
  const dialog = byId("access-dialog");
  if (dialog.open) return;
  dialogEpoch++;
  byId("connect").disabled = false;
  dialog.returnValue = "";
  status(byId("access-status"), "");
  dialog.showModal();
}
byId("access").addEventListener("click", openAccess);
byId("access-dialog").addEventListener("close", () => {
  const form = byId("tokens");
  if (accessMode === "scope_tokens" && byId("access-dialog").returnValue === "connect") {
    for (const [scope, value] of new FormData(form)) {
      if (value.trim()) scopes.set(scope, value.trim());
    }
    if (scopes.has("project")) refresh();
  }
  form.reset();
});

byId("tokens").addEventListener("submit", async (event) => {
  if (accessMode !== "identity" || event.submitter?.value !== "connect") return;
  event.preventDefault();
  const started = dialogEpoch;
  const token = new FormData(event.currentTarget).get("identity").trim();
  const feedback = byId("access-status");
  if (!/^[A-Za-z0-9_-]{43}$/.test(token)) {
    status(feedback, "Introduza uma credencial local válida.", true);
    return;
  }
  const button = byId("connect");
  button.disabled = true;
  try {
    const response = await fetch("/v1/session", {headers: {Authorization: "Bearer " + token},
                                                signal: AbortSignal.timeout(6000)});
    if (!response.ok) throw new Error("Credencial recusada ou expirada.");
    const identity = await response.json();
    if (!byId("access-dialog").open || started !== dialogEpoch) return;
    epoch++;
    for (const scope of identity.scopes) scopes.set(scope, token);
    for (const scope of ["chat", "agents", "code"]) document.querySelector(`[data-panel="${scope}"]`).hidden = !scopes.has(scope);
    byId("access").hidden = true;
    byId("signout").hidden = false;
    byId("signout").textContent = "Sair · " + identity.handle;
    byId("access-dialog").close();
    if (scopes.has("project")) refresh();
  } catch (error) {
    if (started === dialogEpoch) status(feedback, error.message, true);
  } finally {
    if (started === dialogEpoch) button.disabled = false;
  }
});

byId("signout").addEventListener("click", () => {
  epoch++;
  scopes.clear();
  snapshot = null;
  working = false;
  clearOperatorViews();
  byId("access").hidden = false;
  byId("signout").hidden = true;
  byId("checkout").reset();
  byId("search").reset();
  byId("calculate").reset();
  byId("derivative-fields").hidden = false;
  byId("bounds-field").hidden = true;
  byId("lookup").reset();
  status(byId("project-status"), "");
  status(byId("science-result"), "Introduza os dados para calcular.");
  status(byId("research-result"), "");
  status(byId("memory-result"), "");
  inventory();
});

function inventory() {
  const catalog = byId("inventory");
  const loans = byId("loans");
  const sku = byId("sku");
  const selected = sku.value;
  catalog.replaceChildren();
  loans.replaceChildren();
  sku.replaceChildren(new Option("Selecionar equipamento", ""));
  if (!snapshot) {
    catalog.append(node("p", "Configure o acesso de projetos para consultar o inventário.", "placeholder"));
    loans.append(node("p", "O registo aparece após ligar ao projeto.", "placeholder"));
    byId("revision").textContent = "";
  } else {
    const active = Object.entries(snapshot.state.loans);
    for (const [key, total] of Object.entries(snapshot.state.items)) {
      const available = total - active.filter(([, entry]) => entry.sku === key).length;
      const item = node("div", undefined, "item");
      item.append(node("strong", names[key] || key),
        node("span", available + " / " + total + " disponíveis", "availability" + (available ? "" : " empty")));
      catalog.append(item);
      const option = new Option((names[key] || key) + " · " + available + " disponíveis", key);
      option.disabled = available <= 0;
      sku.append(option);
    }
    if ([...sku.options].some(option => option.value === selected && !option.disabled)) sku.value = selected;
    if (!active.length) loans.append(node("p", "Não há empréstimos ativos.", "placeholder"));
    for (const [id, entry] of active) {
      const item = node("div", undefined, "loan");
      const summary = node("div");
      summary.append(node("strong", names[entry.sku] || entry.sku), node("span", entry.borrower, "subtle"));
      const button = node("button", "Devolver", "button quiet");
      button.type = "button";
      button.disabled = working;
      button.addEventListener("click", () => submitAction({op: "return", id}, "Equipamento devolvido."));
      item.append(summary, button);
      loans.append(item);
    }
    byId("revision").textContent = "Revisão " + snapshot.revision;
  }
  sku.disabled = !snapshot || working;
  byId("checkout").querySelector("button").disabled = !snapshot || working ||
    ![...sku.options].some(option => option.value && !option.disabled);
  byId("refresh").disabled = working;
}

async function refresh() {
  const started = epoch;
  if (working) return;
  working = true;
  inventory();
  const feedback = byId("project-status");
  try {
    snapshot = await api("/v1/state", "project");
    status(feedback, "");
  } catch (error) {
    if (error instanceof EndedSession) return;
    snapshot = null;
    status(feedback, error.message, true);
  } finally {
    if (epoch === started) {
      working = false;
      inventory();
    }
  }
}

async function submitAction(action, message) {
  const started = epoch;
  if (working || !snapshot) return;
  working = true;
  inventory();
  try {
    await api("/v1/actions", "project", {revision: snapshot.revision, action});
    if (action.op === "checkout") byId("checkout").reset();
    status(byId("project-status"), message);
  } catch (error) {
    if (!(error instanceof EndedSession)) status(byId("project-status"), error.message, true);
  } finally {
    if (epoch !== started) return;
    try {
      snapshot = await api("/v1/state", "project");
    } catch (error) {
      if (!(error instanceof EndedSession)) snapshot = null;
    }
    if (epoch === started) {
      working = false;
      inventory();
    }
  }
}

byId("refresh").addEventListener("click", refresh);
byId("checkout").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const borrower = form.get("borrower").trim();
  if (!borrower) {
    status(byId("project-status"), "Introduza o nome de quem recebe o equipamento.", true);
    return;
  }
  submitAction({op: "checkout", id: crypto.randomUUID(), sku: form.get("sku"), borrower}, "Empréstimo registado.");
});

byId("operation").addEventListener("change", (event) => {
  const integral = event.target.value === "integral";
  byId("derivative-fields").hidden = integral;
  byId("bounds-field").hidden = !integral;
});

function list(form, name) {
  return form.get(name).split(",").map(value => value.trim());
}

byId("calculate").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const operation = form.get("operation");
  const data = {operation, nodes: list(form, "nodes"), values: list(form, "values")};
  if (operation === "integral") data.bounds = list(form, "bounds");
  else {
    data.point = form.get("point").trim();
    data.order = Number(form.get("order"));
  }
  const output = byId("science-result");
  status(output, "A calcular…");
  try {
    const result = await api("/v1/science/interpolant", "science", data);
    status(output, result.status === "exact_interpolant" ? result.value : "Cálculo recusado. Verifique a operação e os dados.");
  } catch (error) { if (!(error instanceof EndedSession)) status(output, error.message, true); }
});

byId("search").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = new FormData(event.currentTarget).get("query").trim();
  const output = byId("research-result");
  status(output, "A pesquisar…");
  try {
    const result = await api("/v1/research/search", "research", {query});
    output.replaceChildren();
    for (const citation of result.evidence) {
      const evidence = node("article", undefined, "card");
      evidence.append(node("h2", citation.source), node("p", citation.quote),
        node("p", "SHA-256 " + citation.document_sha256, "subtle"));
      output.append(evidence);
    }
    if (!result.evidence.length) status(output, "Não foram encontrados excertos para estes termos.");
  } catch (error) { if (!(error instanceof EndedSession)) status(output, error.message, true); }
});

byId("lookup").addEventListener("submit", async (event) => {
  event.preventDefault();
  const identifier = new FormData(event.currentTarget).get("id").trim().toLowerCase();
  const output = byId("memory-result");
  status(output, "A consultar…");
  try {
    const result = await api("/v1/skills/" + identifier, "memory");
    const record = node("article", undefined, "card");
    record.append(node("h2", result.entry), node("p", result.evidence.checks.length + " verificações aprovadas"),
      node("p", "Proveniência " + result.evidence.provenance, "subtle"),
      node("p", "SHA-256 " + result.evidence.source_sha256, "subtle"));
    output.replaceChildren(record);
  } catch (error) { if (!(error instanceof EndedSession)) status(output, error.message, true); }
});

fetch("/v1/health", {signal: AbortSignal.timeout(3000)}).then(async response => {
  if (!response.ok) throw new Error("Unavailable");
  const info = await response.json();
  accessMode = info.access_mode;
  if (accessMode === "identity") {
    byId("scope-fields").hidden = true;
    byId("identity-field").hidden = false;
    byId("scope-help").textContent = "Introduza a credencial do seu espaço de trabalho.";
    byId("access").textContent = "Entrar";
  }
  status(byId("service"), "Serviço local ativo");
  byId("service-dot").classList.add("ready");
}).catch(() => status(byId("service"), "Serviço local indisponível"));

let chatRevision = 0;
let chatReady = false;
let proposal = null;
let planId = null;
let planEnded = false;

function clearOperatorViews() {
  resetCodeView();
  chatRevision = 0;
  chatReady = false;
  proposal = null;
  planId = null;
  planEnded = false;
  for (const scope of ["chat", "agents", "code"]) document.querySelector(`[data-panel="${scope}"]`).hidden = true;
  byId("chat-form").reset();
  byId("propose-plan").reset();
  byId("resume-plan").reset();
  status(byId("chat-history"), "Ainda não há mensagens.");
  status(byId("chat-status"), "");
  status(byId("plan-details"), "");
  status(byId("plan-status"), "");
  byId("save-plan").disabled = true;
  byId("advance-plan").disabled = true;
  document.querySelector('[data-panel="project"]').click();
}

function showTurns(turns, replace) {
  const box = byId("chat-history");
  if (replace || !box.querySelector(".message")) box.replaceChildren();
  for (const turn of turns) {
    for (const [label, body, kind] of [["Você", turn.user, "user"], ["Aurora", turn.assistant, "assistant"]]) {
      const row = node("article", undefined, "message " + kind);
      row.append(node("strong", label), node("p", body));
      box.append(row);
    }
  }
  if (!box.childNodes.length) box.append(node("p", "Ainda não há mensagens.", "placeholder"));
  box.scrollTop = box.scrollHeight;
}

async function loadChat() {
  try {
    const history = await api("/v1/chat", "chat");
    chatRevision = history.revision;
    chatReady = true;
    showTurns(history.turns, true);
  } catch (error) {
    if (!(error instanceof EndedSession)) status(byId("chat-status"), error.message, true);
  }
}

byId("chat-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const message = new FormData(form).get("message").trim();
  if (!message) return;
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const started = epoch;
    if (!chatReady) await loadChat();
    if (started !== epoch) return;
    if (!chatReady) return;
    status(byId("chat-status"), "A aguardar o modelo local…");
    const result = await api("/v1/chat", "chat", {message, revision: chatRevision});
    chatRevision = result.revision;
    showTurns([result.turn], false);
    form.reset();
    status(byId("chat-status"), "");
  } catch (error) {
    if (!(error instanceof EndedSession)) {
      status(byId("chat-status"), error.message, true);
      await loadChat();
    }
  } finally { button.disabled = false; }
});

const toolNames = {
  science_exact: "Cálculo exato", science_bounded: "Estimativa com limite de erro",
  research_search: "Pesquisa local", skill_read: "Consulta de competência"
};
const eventNames = {
  created: "Plano guardado", result: "Resultado da etapa", completed: "Plano concluído",
  stopped: "Execução interrompida", retryable_error: "Falha temporária"
};

function showPlan(plan, events = []) {
  const details = byId("plan-details");
  planEnded = ["completed", "stopped"].includes(events.at(-1)?.kind);
  details.replaceChildren(node("p", plan.goal));
  const specialists = {scientist: "Matemática e ciência", researcher: "Investigação", librarian: "Memória de competências"};
  const delegation = new Map();
  for (const group of plan.delegations || []) {
    details.append(node("p", (specialists[group.role] || group.role) + ": " + group.goal, "subtle"));
    for (const id of group.steps) delegation.set(id, specialists[group.role] || group.role);
  }
  const steps = node("ol", undefined, "plan-steps");
  for (const step of plan.steps) {
    const entry = node("li");
    entry.append(node("strong", (delegation.has(step.id) ? delegation.get(step.id) + " · " : "") + (toolNames[step.tool] || step.tool)),
      node("pre", JSON.stringify(step.arguments)));
    steps.append(entry);
  }
  details.append(steps);
  if (planId) details.append(node("p", "Identificador " + planId, "subtle"));
  if (events.length) {
    const audit = node("div", undefined, "plan-audit");
    for (const event of events) {
      const row = node("div", undefined, "audit-event");
      row.append(node("strong", (delegation.has(event.step) ? delegation.get(event.step) + " · " : "") + (eventNames[event.kind] || event.kind)));
      if (event.detail.value !== undefined) row.append(node("p", "Valor calculado: " + event.detail.value));
      if (Object.keys(event.detail).length && event.kind !== "created") {
        const payload = node("details");
        payload.append(node("summary", "Ver dados da etapa"),
          node("pre", JSON.stringify(event.detail, null, 2)));
        row.append(payload);
      }
      audit.append(row);
    }
    details.append(audit);
  }
  byId("save-plan").disabled = !proposal || Boolean(planId);
  byId("advance-plan").disabled = !planId || planEnded;
}

byId("propose-plan").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  button.disabled = true;
  proposal = null;
  planId = null;
  byId("save-plan").disabled = true;
  byId("advance-plan").disabled = true;
  status(byId("plan-details"), "");
  status(byId("plan-status"), "A preparar proposta…");
  try {
    const data = new FormData(form);
    const path = data.get("mode") === "team" ? "/v1/agent/team-proposals" : "/v1/agent/proposals";
    const result = await api(path, "agents", {goal: data.get("goal")});
    proposal = result.plan;
    if (proposal) showPlan(proposal);
    status(byId("plan-status"), proposal ? "Reveja os passos antes de guardar." : "Não há um plano autorizado para este objetivo.");
  } catch (error) {
    if (!(error instanceof EndedSession)) status(byId("plan-status"), error.message, true);
  } finally { button.disabled = false; }
});

byId("save-plan").addEventListener("click", async event => {
  if (!proposal || planId) return;
  const approved = proposal;
  event.currentTarget.disabled = true;
  try {
    const result = await api("/v1/agent/plans", "agents", {plan: approved});
    if (proposal !== approved) return;
    planId = result.id;
    showPlan(proposal);
    status(byId("plan-status"), "Plano guardado. Pode executar a primeira etapa.");
  } catch (error) {
    if (!(error instanceof EndedSession)) {
      status(byId("plan-status"), error.message, true);
      byId("save-plan").disabled = false;
    }
  }
});

byId("advance-plan").addEventListener("click", async event => {
  if (!planId || planEnded) return;
  const selected = planId;
  event.currentTarget.disabled = true;
  try {
    const result = await api("/v1/agent/advance", "agents", {id: selected});
    if (planId !== selected) return;
    showPlan(result.plan, result.events);
    status(byId("plan-status"), planEnded ? "Execução terminada. Consulte o registo." : "Etapa registada.");
  } catch (error) {
    if (!(error instanceof EndedSession)) {
      status(byId("plan-status"), error.message, true);
      byId("advance-plan").disabled = false;
    }
  }
});

byId("resume-plan").addEventListener("submit", async event => {
  event.preventDefault();
  const identifier = new FormData(event.currentTarget).get("id");
  try {
    const result = await api("/v1/agent/plans/" + identifier, "agents");
    proposal = result.plan;
    planId = identifier;
    showPlan(result.plan, result.events);
    status(byId("plan-status"), "Plano recuperado.");
  } catch (error) {
    if (!(error instanceof EndedSession)) status(byId("plan-status"), error.message, true);
  }
});

let activeDraft = null;
let draftBusy = false;

function resetCodeView() {
  activeDraft = null;
  draftBusy = false;
  byId("draft-form").reset();
  byId("open-draft").reset();
  status(byId("draft-details"), "O rascunho e os resultados aparecem aqui.");
  status(byId("draft-status"), "");
  draftControls();
}

function draftControls() {
  byId("draft-form").querySelector("button").disabled = draftBusy;
  byId("open-draft").querySelector("button").disabled = draftBusy;
  byId("repair-draft").disabled = draftBusy || !activeDraft ||
    activeDraft.evidence.passed === activeDraft.evidence.total;
}

function showDraft(draft) {
  activeDraft = draft;
  const details = byId("draft-details");
  const totals = draft.evidence.passed + " de " + draft.evidence.total + " casos aprovados";
  details.replaceChildren(node("p", totals, "result"),
    node("p", "Identificador " + draft.id, "subtle"));
  if (draft.parent) details.append(node("p", "Rascunho anterior " + draft.parent, "subtle"));
  const verdicts = node("ul", undefined, "plan-steps");
  for (const result of draft.evidence.results) {
    verdicts.append(node("li", result.label + " · " + (result.passed ? "Aprovado" : result.issue)));
  }
  details.append(verdicts);
  const source = node("details");
  source.open = true;
  source.append(node("summary", "Código Python"), node("pre", draft.source, "draft-source"));
  details.append(source, node("p", "SHA-256 " + draft.evidence.source_sha256, "subtle"));
}

async function draftRequest(path, body) {
  if (draftBusy) return;
  const started = epoch;
  draftBusy = true;
  draftControls();
  status(byId("draft-status"), "A processar o pedido…");
  try {
    showDraft(await api(path, "code", body));
    status(byId("draft-status"), "");
  } catch (error) {
    if (!(error instanceof EndedSession)) status(byId("draft-status"), error.message, true);
  } finally {
    if (started === epoch) {
      draftBusy = false;
      draftControls();
    }
  }
}

byId("draft-form").addEventListener("submit", event => {
  event.preventDefault();
  const data = new FormData(event.currentTarget);
  let cases;
  try {
    cases = JSON.parse(data.get("cases"));
  } catch {
    status(byId("draft-status"), "Os casos precisam de estar em JSON válido.", true);
    return;
  }
  draftRequest("/v1/code/drafts", {task: data.get("task"), entry: data.get("entry"), cases});
});
byId("open-draft").addEventListener("submit", event => {
  event.preventDefault();
  const id = new FormData(event.currentTarget).get("id");
  draftRequest("/v1/code/drafts/" + id);
});
byId("repair-draft").addEventListener("click", () => {
  if (activeDraft) draftRequest("/v1/code/repair", {id: activeDraft.id});
});
