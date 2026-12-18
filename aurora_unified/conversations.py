"""Aurora chat conversations: per-owner persistent history with branching (edit/regenerate never overwrite).

Storage: one SQLite file under AUA_DATA. Every query is filtered by the owner derived by the gateway from the
server-issued key id (+ delegated tenant), so a key can never read, list, change or delete another key's data.
Messages form a tree: an edit is a new user message under the same parent; a regeneration is a new assistant
message under the same user message. The conversation keeps the selected leaf; the path root->leaf is the context.

Inference always goes through the existing Core/Guardian path (`core_chat`) or the deterministic orchestrator
(`orchestrate`, mode "engineering"); this module adds no model access of its own. With `stream: true` a chat reply is
sent as SSE token deltas from the Core stream lane; a reply interrupted after its first token is kept with status
"cancelled" or "failed" and never enters the model context. Engineering mode sends its whole answer as one delta.
"""
import asyncio, hashlib, contextlib, json, re, secrets, sqlite3, threading, time
from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse

import authz, config, exactlane, exactmath, router, tasks, translate
from errors import ApiError

# mode -> (model alias, system instruction). Modes are prompt + alias choices over the SAME two Core models; they are
# not distinct models. "engineering" runs the deterministic orchestrator instead of free generation.
MODES = {
    "auto": ("aurora-pro", None),
    "fast": ("aurora-fast", None),
    "reason": ("aurora-pro", "Pensa passo a passo antes de responder. Indica claramente o que é incerto e não inventes factos."),
    "code": ("aurora-pro", "És um assistente de programação. Responde com código completo e correto em blocos ``` com a linguagem indicada, e explica em poucas linhas."),
    "research": ("aurora-pro", "Distingue factos, hipóteses e incertezas. Não tens acesso à Internet nesta versão: nunca inventes fontes nem citações."),
    "creative": ("aurora-pro", None),
    "engineering": (None, None),
}
MAX_CONTENT = 16_000          # chars of one user message
MAX_HISTORY = min(40, config.MAX_MESSAGES - 1)   # messages of the active path sent as context (most recent kept)
MAX_CTX_CHARS = config.MAX_CONTEXT_CHARS          # and at most this many characters, oldest turns dropped first
MAX_TITLE, MAX_INSTR = 120, 4_000
LIST_LIMIT = 100
CID = re.compile(r"^conv_[0-9a-f]{20}$"); MID = re.compile(r"^msg_[0-9a-f]{20}$")
ROUTES = {("POST", "/v1/conversations"): "chat", ("GET", "/v1/conversations"): "chat"}
DYN = [(re.compile(r"^/v1/conversations/conv_[0-9a-f]{20}$"), ("GET", "POST", "DELETE"), "chat"),
       (re.compile(r"^/v1/conversations/conv_[0-9a-f]{20}/(messages|regenerate)$"), ("POST",), "chat"),
       (re.compile(r"^/v1/conversations/conv_[0-9a-f]{20}/export$"), ("GET",), "chat")]
CAPTURE_RX = re.compile(r"^/v1/conversations/conv_[0-9a-f]{20}/(messages|regenerate)$")   # token accounting applies
_LIGHT_POST = re.compile(r"^/v1/conversations(/conv_[0-9a-f]{20})?$")                      # create / update: no generation


def is_light(method, path):
    """Create and update do not generate: they use the light rate limit and do not count as chat requests."""
    return method == "POST" and bool(_LIGHT_POST.match(path))

_lock = threading.Lock()
_db = None


def _conn():
    global _db
    if _db is None:
        config.DATA.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(config.DATA / "conversations.db"), check_same_thread=False, isolation_level=None)
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA secure_delete=ON")
        c.executescript("""
            CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
                mode TEXT NOT NULL DEFAULT 'auto', instructions TEXT NOT NULL DEFAULT '', leaf_id TEXT, created REAL NOT NULL, updated REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS conv_owner ON conversations(owner, updated);
            CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, conv_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                owner TEXT NOT NULL, parent_id TEXT, role TEXT NOT NULL, content TEXT NOT NULL, status TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS msg_conv ON messages(conv_id, created);
        """)
        _db = c
    return _db


def reset_for_tests():
    global _db
    with _lock:
        if _db is not None: _db.close()
        _db = None


def _q(sql, args=()):
    with _lock:
        return _conn().execute(sql, args).fetchall()


def _x(stmts):
    with _lock:
        c = _conn(); c.execute("BEGIN IMMEDIATE")
        try:
            for sql, args in stmts: c.execute(sql, args)
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK"); raise


def _nid(p): return p + secrets.token_hex(10)


def _conv(owner, cid):
    if not CID.match(cid or ""): raise ApiError(404, "not_found", "Conversation not found")
    r = _q("SELECT id,title,mode,instructions,leaf_id,created,updated FROM conversations WHERE id=? AND owner=?", (cid, owner))
    if not r: raise ApiError(404, "not_found", "Conversation not found")     # same answer for "absent" and "another owner's"
    i, t, m, ins, leaf, cr, up = r[0]
    return {"id": i, "object": "conversation", "title": t, "mode": m, "instructions": ins, "leaf_id": leaf, "created": cr, "updated": up}


def _msgs(owner, cid):
    rows = _q("SELECT id,parent_id,role,content,status,meta,created FROM messages WHERE conv_id=? AND owner=? ORDER BY created, rowid", (cid, owner))
    return [{"id": i, "parent_id": p, "role": r, "content": c, "status": s, "meta": json.loads(m), "created": t} for i, p, r, c, s, m, t in rows]


def _path(msgs, leaf):
    by = {m["id"]: m for m in msgs}; out = []
    while leaf and leaf in by and len(out) <= len(by):
        out.append(by[leaf]); leaf = by[leaf]["parent_id"]
    return out[::-1]


def _mode(v):
    v = v or "auto"
    if v not in MODES: raise ApiError(400, "invalid_request_error", "mode must be one of: " + ", ".join(MODES))
    return v


def _text(v, name, limit):
    if not isinstance(v, str): raise ApiError(400, "invalid_request_error", name + " must be a string")
    if len(v) > limit: raise ApiError(400, "invalid_request_error", name + " is too long")
    return v


# ------------------------------------------------------------------ operations (owner always explicit)
def create(owner, body):
    now = time.time(); cid = _nid("conv_")
    title = _text(body.get("title", ""), "title", MAX_TITLE); ins = _text(body.get("instructions", ""), "instructions", MAX_INSTR)
    _x([("INSERT INTO conversations(id,owner,title,mode,instructions,leaf_id,created,updated) VALUES(?,?,?,?,?,NULL,?,?)",
         (cid, owner, title, _mode(body.get("mode")), ins, now, now))])
    return _conv(owner, cid)


def listing(owner, q="", limit=50):
    limit = max(1, min(int(limit), LIST_LIMIT))
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = _q("""SELECT id,title,mode,updated FROM conversations c WHERE owner=? AND (title LIKE ? ESCAPE '\\' OR EXISTS
                     (SELECT 1 FROM messages m WHERE m.conv_id=c.id AND m.owner=? AND m.content LIKE ? ESCAPE '\\'))
                     ORDER BY updated DESC LIMIT ?""", (owner, like, owner, like, limit))
    else:
        rows = _q("SELECT id,title,mode,updated FROM conversations WHERE owner=? ORDER BY updated DESC LIMIT ?", (owner, limit))
    return {"object": "list", "data": [{"id": i, "object": "conversation", "title": t, "mode": m, "updated": u} for i, t, m, u in rows]}


def get(owner, cid):
    c = _conv(owner, cid); ms = _msgs(owner, cid)
    c["messages"] = ms; c["path"] = [m["id"] for m in _path(ms, c["leaf_id"])]
    return c


def update(owner, cid, body):
    c = _conv(owner, cid); sets = []
    if "title" in body: sets.append(("title", _text(body["title"], "title", MAX_TITLE)))
    if "instructions" in body: sets.append(("instructions", _text(body["instructions"], "instructions", MAX_INSTR)))
    if "mode" in body: sets.append(("mode", _mode(body["mode"])))
    if "leaf_id" in body:                        # switch branch: the leaf must be one of THIS conversation's messages
        leaf = body["leaf_id"]
        if not (isinstance(leaf, str) and MID.match(leaf) and _q("SELECT 1 FROM messages WHERE id=? AND conv_id=? AND owner=?", (leaf, cid, owner))):
            raise ApiError(400, "invalid_request_error", "leaf_id is not a message of this conversation")
        sets.append(("leaf_id", leaf))
    if not sets: raise ApiError(400, "invalid_request_error", "nothing to update (title, instructions, mode, leaf_id)")
    _x([("UPDATE conversations SET " + ",".join(k + "=?" for k, _ in sets) + ",updated=? WHERE id=? AND owner=?",
         tuple(v for _, v in sets) + (time.time(), c["id"], owner))])
    return get(owner, cid)


def delete(owner, cid):
    _conv(owner, cid)
    _x([("DELETE FROM messages WHERE conv_id=? AND owner=?", (cid, owner)), ("DELETE FROM conversations WHERE id=? AND owner=?", (cid, owner))])
    with _lock:  # secure_delete zeroes the main file; the WAL may still hold the text until a checkpoint
        try: _conn().execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error: pass  # a busy reader only delays the checkpoint; the rows are already deleted
    return {"id": cid, "object": "conversation.deleted", "deleted": True}


def export(owner, cid):
    c = get(owner, cid); c["object"] = "conversation.export"; c["exported"] = time.time(); return c


def _add(owner, cid, parent, role, content, status, meta, title_from=None):
    mid = _nid("msg_"); now = time.time()
    st = [("INSERT INTO messages(id,conv_id,owner,parent_id,role,content,status,meta,created) VALUES(?,?,?,?,?,?,?,?,?)",
           (mid, cid, owner, parent, role, content, status, json.dumps(meta, ensure_ascii=False), now)),
          ("UPDATE conversations SET leaf_id=?, updated=? WHERE id=? AND owner=?", (mid, now, cid, owner))]
    if title_from:
        st.append(("UPDATE conversations SET title=? WHERE id=? AND owner=? AND title=''", (title_from.strip().splitlines()[0][:60] if title_from.strip() else "", cid, owner)))
    _x(st)
    return mid


# ------------------------------------------------------------------ generation
def _context(conv, path, memory_block=None):
    _, sysmsg = MODES[conv["mode"]]
    msgs = []
    sys_parts = [p for p in (conv["instructions"].strip(), sysmsg, memory_block) if p]
    if sys_parts: msgs.append({"role": "system", "content": "\n\n".join(sys_parts)})
    turns = [m for m in path if m["status"] == "complete" and m["role"] in ("user", "assistant")][-MAX_HISTORY:]
    budget = MAX_CTX_CHARS - sum(len(m["content"]) for m in msgs); dropped = 0
    while len(turns) > 1 and sum(len(m["content"]) for m in turns) > budget:
        turns.pop(0); dropped += 1                                  # the newest user message is always kept
    return msgs + [{"role": m["role"], "content": m["content"]} for m in turns], dropped


def _check(c, mode, memory=False):
    """Permission checks BEFORE anything is written, so a refused request leaves no trace in the conversation."""
    key = c["key"]
    if memory:
        if mode == "engineering": raise ApiError(400, "invalid_request_error", "memory applies to chat modes; engineering mode uses its own validated memory")
        if "memory" not in key["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for memory")
    if mode == "engineering":
        if "orchestrate" not in key["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for engineering mode")
        return
    if mode == "auto":
        if not any(authz.Policy(key).model_allowed(exactlane.base(m)) for m in router.candidates()): raise ApiError(403, "model_not_allowed", "Model not authorised for this key")
    elif key.get("models") and MODES[mode][0] not in key["models"]: raise ApiError(403, "model_not_allowed", "Model not authorised for this key")
    if key.get("engines") and "chat" not in key["engines"]: raise ApiError(403, "engine_not_allowed", "Engine not authorised for this key")


def _model(c, conv, path):
    """Model for this reply: the alias of an explicit mode, or the Model Router's choice in mode auto (see router.py).
    Returns (model, route decision or None). The router only offers models the key's policy allows."""
    mode = conv["mode"]
    if mode != "auto": return MODES[mode][0], None
    last = next((m["content"] for m in reversed(path) if m["role"] == "user"), "")
    model, decision = router.choose(last, authz.Policy(c["key"]).model_allowed)
    if model is None: raise ApiError(403, "model_not_allowed", "Model not authorised for this key")
    if exactlane.is_exact(model):                     # the exact lane was measured on single questions without memory
        why = "conversation has earlier turns" if sum(m["role"] == "user" for m in path) > 1 else "personal memory requested" if conv.get("memory") else None
        if why: decision = dict(decision, exact_skipped=why); model = exactlane.base(model)
    return model, decision


async def _exact(c, conv, path, model, route, hooks):
    """Exact lane: the model writes a program, exactmath computes it. Falls back to a plain reply by the same model when the
    reply holds no valid program. Returns (content, meta, usage) like _generate."""
    alias = exactlane.base(model); last = next(m["content"] for m in reversed(path) if m["role"] == "user")
    payload = translate.chat_request({"model": alias, "messages": [{"role": "user", "content": exactlane.prompt(last)}]})
    r = await hooks["core_chat"](payload, hooks["principal"](c), c)
    out = translate.chat_response(r.body, payload["model"], c["rid"])
    text = ((out.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    usage = dict(out.get("usage") or {})
    meta = {"mode": conv["mode"], "model": payload["model"], "lane": "exact", "core_request_id": getattr(r, "request_id", ""), "route": route}
    try:
        value, code = exactlane.solve(text)
        meta.update(exact={"value": value, "program": code}, finish_reason="stop")
        return exactlane.render(value, code), meta, usage
    except (ValueError, ArithmeticError, exactmath.ExactError) as e:   # ArithmeticError: e.g. OverflowError in to_text (review D4)
        meta["exact"] = {"fallback": str(e)[:120]}
    ctx, dropped = _context(conv, path, None)                 # plain reply by the same model, as without the exact lane
    payload = translate.chat_request({"model": alias, "messages": ctx})
    r = await hooks["core_chat"](payload, hooks["principal"](c), c)
    out = translate.chat_response(r.body, payload["model"], c["rid"])
    ch = (out.get("choices") or [{}])[0]; u2 = out.get("usage") or {}
    for k in set(usage) | set(u2): usage[k] = int(usage.get(k, 0) or 0) + int(u2.get(k, 0) or 0)
    meta.update(lane="exact-fallback", finish_reason=ch.get("finish_reason"), context_dropped_turns=dropped)
    return (ch.get("message") or {}).get("content") or "", meta, usage


# ------------------------------------------------------------------ personal memory (opt-in per message: "memory": true)
# Notes live in the worker's per-owner store (the same one /v1/aurora/memory manages), so they are isolated per key/account and
# the user can list and delete them. A note is stored ONLY on an explicit request ("lembra-te de que ..."); nothing is
# extracted silently. Recall is lexical and deterministic (worker.recall), or hybrid when the worker has AUA_MEMORY_EMBED_DIR
# (semantic_recall, bge-m3); the notes used are recorded in meta.memory_used and the method in meta.memory_engine.
REMEMBER = re.compile(r"^\s*(?:por favor,?\s*)?(?:lembra-te|lembra te|memoriza|guarda na (?:tua )?memória|remember)\b[\s,:]*"
                      r"(?:de\s+que\s+|que\s+|de\s+|that\s+)?(?P<fact>\S.{2,1999})$", re.I | re.S)
MEMORY_BLOCK = ("NOTAS QUE ESTE UTILIZADOR PEDIU PARA GUARDAR (memória pessoal; podem estar desatualizadas):\n%s\n\n"
                "Usa-as apenas se forem relevantes para o pedido. Não inventes notas nem atribuas ao utilizador o que não está aqui.")


async def _memory(c, conv, path, hooks):
    """-> (system block or None, meta). Failures never fail the reply: they are reported in meta."""
    if not conv.get("memory"): return None, {}
    last = next((m["content"] for m in reversed(path) if m["role"] == "user"), ""); meta = {}
    m = REMEMBER.match(last)
    if m:
        fact = m.group("fact").strip(); name = "nota-" + hashlib.sha256(fact.encode("utf-8")).hexdigest()[:12]
        try: await hooks["memory"](c, action="put", name=name, text=fact); meta["memory_stored"] = name
        except Exception as e: meta.setdefault("memory_errors", []).append("store failed: " + getattr(e, "code", type(e).__name__))
    try:
        res = (await hooks["memory"](c, action="recall", query=last[:2000], limit=3)) or {}
        notes = res.get("notes") or []
        if res.get("engine"): meta["memory_engine"] = res["engine"]
        if res.get("semantic_error"): meta.setdefault("memory_errors", []).append("semantic recall unavailable: " + str(res["semantic_error"])[:80])
    except Exception as e: notes = []; meta.setdefault("memory_errors", []).append("recall failed: " + getattr(e, "code", type(e).__name__))
    if not notes: return None, meta
    meta["memory_used"] = [{"name": n["name"], "sha256": n["sha256"]} for n in notes]
    return MEMORY_BLOCK % "\n---\n".join(n["text"][:2000] for n in notes), meta


def _history_text(path):
    """Previous turns for the orchestrator (engineering mode), as the existing client does: short, labelled as reference."""
    prev = [m for m in path[:-1] if m["status"] == "complete" and m["role"] in ("user", "assistant")][-6:]
    if not prev: return None
    t = "\n".join(("Utilizador: " if m["role"] == "user" else "Aurora: ") + m["content"][:600] for m in prev)
    return "Contexto da conversa anterior (para referência):\n" + t[-3000:]


async def _generate(c, conv, path, hooks):
    """One reply for the active path. Returns (content, meta, usage)."""
    mode = conv["mode"]; _check(c, mode, conv.get("memory"))
    if mode == "engineering":
        opts = {}; h = _history_text(path)
        if h: opts["system"] = h
        res = await hooks["orchestrate"](c, {"input": path[-1]["content"], "options": opts})
        content = res.get("answer") or res.get("output") or res.get("text") or json.dumps(res, ensure_ascii=False)[:8000]
        u = res.get("usage") or {}
        meta = {"mode": mode, "engines": res.get("plan") or [], "status": res.get("status"), "deterministic": bool(res.get("deterministic")),
                "memory_used": [str((n or {}).get("name", "")) for n in (res.get("memory_used") or []) if isinstance(n, dict)],
                "ungrounded_references": list((res.get("validation") or {}).get("ungrounded_references") or []),
                "model_tokens": int(u.get("input_tokens", 0) or 0) + int(u.get("output_tokens", 0) or 0)}   # >0: a model took part (e.g. parameter extraction)
        return str(content), meta, u
    model, route = _model(c, conv, path)
    if exactlane.is_exact(model): return await _exact(c, conv, path, model, route, hooks)
    block, mmeta = await _memory(c, conv, path, hooks)
    ctx, dropped = _context(conv, path, block)
    payload = translate.chat_request({"model": model, "messages": ctx})
    r = await hooks["core_chat"](payload, hooks["principal"](c), c)
    out = translate.chat_response(r.body, payload["model"], c["rid"])
    ch = (out.get("choices") or [{}])[0]; msg = ch.get("message") or {}
    meta = {"mode": mode, "model": payload["model"], "finish_reason": ch.get("finish_reason"), "core_request_id": getattr(r, "request_id", ""), "context_dropped_turns": dropped}
    if route: meta["route"] = route
    meta.update(mmeta)
    return msg.get("content") or "", meta, out.get("usage") or {}


async def _reply(c, conv, parent_id, hooks):
    ms = _msgs(c["owner"], conv["id"]); path = _path(ms, parent_id)
    content, meta, usage = await _generate(c, conv, path, hooks)
    mid = _add(c["owner"], conv["id"], parent_id, "assistant", content, "complete", dict(meta, usage=usage))
    return {"message_id": mid, "parent_id": parent_id, "content": content, "meta": meta, "usage": usage}


def _flags(body):
    st, asy = body.get("stream", False), body.get("async", False)
    if not isinstance(st, bool) or not isinstance(asy, bool): raise ApiError(400, "invalid_request_error", "stream and async must be booleans")
    if st and asy: raise ApiError(400, "invalid_request_error", "stream and async cannot be combined")
    return st, asy


def _sse(event, data): return ("event: %s\ndata: %s\n\n" % (event, json.dumps(data, ensure_ascii=False))).encode()


class _Stream(StreamingResponse):
    """Releases the Core stream (and the gateway lane) even if the response is never iterated."""
    def __init__(self, gen, stack, **kw):
        super().__init__(gen, **kw); self._gen, self._stack = gen, stack
    async def __call__(self, scope, receive, send):
        try: await super().__call__(scope, receive, send)
        finally:
            try: await self._gen.aclose()       # runs the generator's finally now (stores the partial reply), not at GC time
            finally: await self._stack.aclose()


async def _stream(c, conv, parent_id, hooks, extra):
    """SSE reply. Errors before the first token are ordinary JSON errors (nothing is stored). After it, an interruption
    keeps the partial text as a non-complete assistant message, excluded from future context."""
    owner, cid = c["owner"], conv["id"]
    head = dict(extra, conversation_id=cid, parent_id=parent_id, mode=conv["mode"])
    hdr = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    if conv["mode"] == "engineering":                         # deterministic orchestrator: no token stream exists
        r = await _reply(c, conv, parent_id, hooks)
        r.update(head, object="conversation.reply")
        c["sse_accounting"] = (int((r["usage"] or {}).get("input_tokens", 0) or 0), int((r["usage"] or {}).get("output_tokens", 0) or 0), "", ["orchestrator"])
        async def whole():
            yield _sse("message.start", head); yield _sse("message.delta", {"text": r["content"]}); yield _sse("message.done", r)
        return StreamingResponse(whole(), media_type="text/event-stream; charset=utf-8", headers=dict(hdr, **{"X-Aurora-Streaming": "whole"}))
    _check(c, conv["mode"], conv.get("memory"))
    path = _path(_msgs(owner, cid), parent_id)
    model, route = _model(c, conv, path)
    if exactlane.is_exact(model):                             # the value only exists once the program is evaluated: whole reply
        r = await _reply(c, conv, parent_id, hooks)
        r.update(head, object="conversation.reply")
        c["sse_accounting"] = (int((r["usage"] or {}).get("prompt_tokens", 0) or 0), int((r["usage"] or {}).get("completion_tokens", 0) or 0), r["meta"]["model"], ["chat"])
        async def whole_exact():
            yield _sse("message.start", dict(head, model=r["meta"]["model"])); yield _sse("message.delta", {"text": r["content"]}); yield _sse("message.done", r)
        return StreamingResponse(whole_exact(), media_type="text/event-stream; charset=utf-8", headers=dict(hdr, **{"X-Aurora-Streaming": "whole"}))
    block, mmeta = await _memory(c, conv, path, hooks)
    ctx, dropped = _context(conv, path, block)
    payload = translate.chat_request({"model": model, "messages": ctx})
    payload.pop("stream", None)
    c["sse_accounting"] = (0, 0, payload["model"], ["chat"])  # the guard must not buffer a stream; real usage set at the end
    stack = contextlib.AsyncExitStack()
    try: frames = await stack.enter_async_context(hooks["core_stream"](payload, hooks["principal"](c), c))
    except BaseException:
        await stack.aclose(); raise
    meta = {"mode": conv["mode"], "model": payload["model"], "context_dropped_turns": dropped, "streamed": True}
    if route: meta["route"] = route
    meta.update(mmeta)

    async def gen():
        parts, usage, finish, status, err = [], {}, None, "cancelled", None
        try:
            yield _sse("message.start", dict(head, model=payload["model"]))
            async for f in frames:
                if f.get("done"): status = "complete"; break
                if isinstance(f.get("error"), dict):
                    err = {"code": str(f["error"].get("code") or "CORE_STREAM_ERROR"), "message": "A geração foi interrompida no núcleo."}; status = "failed"; break
                if isinstance(f.get("usage"), dict): usage = f["usage"]
                for ch in f.get("choices") or []:
                    d = (ch.get("delta") or {}).get("content")
                    if d: parts.append(d); yield _sse("message.delta", {"text": d})
                    if ch.get("finish_reason"): finish = ch["finish_reason"]
            else:
                status, err = "failed", {"code": "CORE_STREAM_INCOMPLETE", "message": "O núcleo fechou o stream sem o terminar."}
        finally:
            text = "".join(parts)
            u = {"prompt_tokens": int(usage.get("prompt_tokens", 0) or 0), "completion_tokens": int(usage.get("completion_tokens", 0) or 0)}
            estimated = not usage and bool(parts)            # interrupted before the usage frame: the client still got text
            if estimated:                                    # charge an estimate: ~4 chars/token of context, one token per delta
                u = {"prompt_tokens": max(1, sum(len(x["content"]) for x in ctx) // 4), "completion_tokens": len(parts)}
            u["total_tokens"] = u["prompt_tokens"] + u["completion_tokens"]
            c["sse_accounting"] = (u["prompt_tokens"], u["completion_tokens"], payload["model"], ["chat"])
            m = dict(meta, finish_reason=finish if status == "complete" else None, usage=u)
            if estimated: m["usage_estimated"] = True
            mid = None
            if status == "complete" or text:                  # an interruption before the first token stores nothing
                mid = _add(owner, cid, parent_id, "assistant", text, status, m)
            res = {"message_id": mid, "status": status}
        if status == "complete":
            yield _sse("message.done", dict(head, object="conversation.reply", message_id=mid, content=text, meta=m, usage=u))
        elif err:
            yield _sse("error", dict(res, error=err))
    return _Stream(gen(), stack, media_type="text/event-stream; charset=utf-8", headers=dict(hdr, **{"X-Aurora-Streaming": "tokens"}))


async def _run(c, conv, parent_id, hooks, asynchronous, stream=False, extra=None):
    if stream: return await _stream(c, conv, parent_id, hooks, extra or {})
    if not asynchronous:
        r = await _reply(c, conv, parent_id, hooks)
        r.update(conversation_id=conv["id"], object="conversation.reply"); return r
    done = hooks["task_done"](c) if hooks.get("task_done") else None          # token accounting for the background reply
    t = tasks.create(c["owner"], "conversation", lambda pr: _reply(c, conv, parent_id, hooks), key_id=c["key"]["id"], on_done=done)
    v = tasks.view(t); v.update(conversation_id=conv["id"], parent_id=parent_id)
    return JSONResponse(v, status_code=202, headers={"Location": "/v1/tasks/" + t["id"]})


def _memory_flag(body):
    v = body.get("memory", False)
    if not isinstance(v, bool): raise ApiError(400, "invalid_request_error", "memory must be a boolean")
    return v


async def send(c, cid, body, hooks):
    owner = c["owner"]; conv = _conv(owner, cid); stream, asy = _flags(body); conv["memory"] = _memory_flag(body)
    content = _text(body.get("content"), "content", MAX_CONTENT)
    if not content.strip(): raise ApiError(400, "invalid_request_error", "content must not be empty")
    if "mode" in body: conv["mode"] = _mode(body["mode"])
    _check(c, conv["mode"], conv["memory"])
    if "parent_id" in body: parent = body["parent_id"]
    else:                                                    # default: continue the selected branch; an unanswered question
        parent = conv["leaf_id"]                             # (refused, failed or cancelled reply) is replaced, not followed
        if parent:
            lr = _q("SELECT role,parent_id,status FROM messages WHERE id=? AND conv_id=? AND owner=?", (parent, cid, owner))
            if lr and lr[0][0] == "assistant" and lr[0][2] != "complete":   # interrupted streamed reply: skip it and its question
                lr = _q("SELECT role,parent_id,status FROM messages WHERE id=? AND conv_id=? AND owner=?", (lr[0][1], cid, owner))
            if lr and lr[0][0] == "user": parent = lr[0][1]
    if parent is not None:
        row = _q("SELECT role,status FROM messages WHERE id=? AND conv_id=? AND owner=?", (parent, cid, owner)) if isinstance(parent, str) and MID.match(parent) else []
        if not row: raise ApiError(400, "invalid_request_error", "parent_id is not a message of this conversation")
        if row[0][0] != "assistant": raise ApiError(400, "invalid_request_error", "a user message must follow an assistant message (to edit, use the edited message's parent)")
        if row[0][1] != "complete": raise ApiError(400, "invalid_request_error", "parent_id is an interrupted reply: regenerate it instead")
    first = not _q("SELECT 1 FROM messages WHERE conv_id=? AND owner=? LIMIT 1", (cid, owner))
    uid = _add(owner, cid, parent, "user", content, "complete", {"mode": conv["mode"]}, title_from=content if first else None)
    if "mode" in body: _x([("UPDATE conversations SET mode=? WHERE id=? AND owner=?", (conv["mode"], cid, owner))])
    r = await _run(c, conv, uid, hooks, asy, stream, {"user_message_id": uid})
    if isinstance(r, dict): r["user_message_id"] = uid
    return r


async def regenerate(c, cid, body, hooks):
    owner = c["owner"]; conv = _conv(owner, cid); stream, asy = _flags(body); conv["memory"] = _memory_flag(body)
    mid = body.get("message_id")
    row = _q("SELECT role,parent_id FROM messages WHERE id=? AND conv_id=? AND owner=?", (mid, cid, owner)) if isinstance(mid, str) and MID.match(mid) else []
    if not row: raise ApiError(400, "invalid_request_error", "message_id is not a message of this conversation")
    role, parent = row[0]
    target = mid if role == "user" else parent                   # assistant: new sibling; user: (re)answer it
    if "mode" in body: conv["mode"] = _mode(body["mode"])
    _check(c, conv["mode"], conv["memory"])
    return await _run(c, conv, target, hooks, asy, stream)


# ------------------------------------------------------------------ registration (the only coupling with app.py)
def register(app, routes, dyn, hooks):
    routes.update(ROUTES); dyn.extend(DYN)
    ctx, rjson = hooks["ctx"], hooks["json"]

    @app.post("/v1/conversations")
    async def _create(request: Request): return JSONResponse(create(ctx(request)["owner"], await rjson(request)), status_code=201)

    @app.get("/v1/conversations")
    async def _list(request: Request, q: str = "", limit: int = 50):
        if len(q) > 200: raise ApiError(400, "invalid_request_error", "q is too long")
        return listing(ctx(request)["owner"], q, limit)

    @app.get("/v1/conversations/{cid}")
    async def _get(cid: str, request: Request): return get(ctx(request)["owner"], cid)

    @app.post("/v1/conversations/{cid}")
    async def _update(cid: str, request: Request): return update(ctx(request)["owner"], cid, await rjson(request))

    @app.delete("/v1/conversations/{cid}")
    async def _delete(cid: str, request: Request): return delete(ctx(request)["owner"], cid)

    @app.get("/v1/conversations/{cid}/export")
    async def _export(cid: str, request: Request): return export(ctx(request)["owner"], cid)

    @app.post("/v1/conversations/{cid}/messages")
    async def _send_(cid: str, request: Request): return await send(ctx(request), cid, await rjson(request), hooks)

    @app.post("/v1/conversations/{cid}/regenerate")
    async def _regen(cid: str, request: Request): return await regenerate(ctx(request), cid, await rjson(request), hooks)
