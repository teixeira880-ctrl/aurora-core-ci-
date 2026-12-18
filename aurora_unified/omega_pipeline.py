"""Aurora Omega - EXPERIMENTAL execution pipeline for typed engineering requests (first demo: ceramic tiling layout).
Not part of the commercial API: reachable only through app.py's flag-gated experimental route /v1/experimental/run,
which exists only when AUA_EXPERIMENTAL_API=1 (default off -> 404; app does not even import this module). Standard library only.

The nine steps, in order (each failure stops the run and is still recorded, except an unauthenticated caller):
  1 receive      typed request {"source", "capability", "contract_version"?, "project"?, "input", "inputs_from"?}
  2 identify     the competence and its versioned contract (capability_catalog); unknown -> refused
  3 permissions  authz.Policy of the caller's key: every scope the contract lists; key active; daily quota
  4 engine       the contract's implementation; computed maturity must not be UNAVAILABLE (licence, imports, tests)
  5 validate     required fields present; units and numbers are validated BY THE ENGINE (strict grammar) -> abstain
  6 compute      the engine, deterministic
  7 verify       the engine's independent check must report passed=True; otherwise the result is not usable
  8 record       one line in the organisation's execution ledger (inputs and results as KEYED digests, never raw)
  9 return       structured result with result_class and downstream_allowed

result_class (the rule asked by the owner: exploratory results are never presented as authorised):
  authorised   computed, verified, and the capability's computed maturity is VALIDATED or COMMERCIAL
  exploratory  computed and verified, but the capability is only EXPERIMENTAL (today: every capability, see the ledger gap)
  unverified   computed but the independent check did not pass or does not exist
  abstained    the engine refused the data (missing information is listed in "clarification")
  refused      not run: unknown capability, permission, quota, unavailable engine, or a non-authorised upstream result
downstream_allowed is True ONLY for authorised. A request that names inputs_from (earlier executions) is refused unless
every one of them is authorised and belongs to the same organisation: unverified results never feed later calculations.

Execution records are NOT validation evidence. capability_catalog.maturity() reads validation_ledger(), which is built only
from record_validation() entries (kind "validation"); a million successful executions do not make a capability VALIDATED.
Whether a container test run of a deterministic engine counts as "real engine" validation is an OWNER decision: the
mechanism exists, no entry is committed.
"""
import hashlib, hmac, json, os, secrets, threading, time, uuid
from pathlib import Path

import aua_defs, authz, capability_catalog as cc, evidence

VERSION = "0.1.0"
CLASSES = evidence.RESULT_CLASSES
_lock = threading.Lock()


class Refused(Exception):
    def __init__(self, reason, message):
        super().__init__(message); self.reason, self.message = reason, message


# ---------------------------------------------------------------- ledgers
class Ledger:
    """Append-only JSON lines, one directory per organisation (the gateway 'owner' id: derived from the server-issued key
    id, never from client text). Inputs/results are stored as HMAC-SHA256 digests with a per-installation secret, so
    small structured inputs (a room outline) cannot be recovered by guessing; raw values are never written."""

    def __init__(self, root):
        self.root = Path(root)

    def _secret(self):
        p = self.root / "ledger.secret"
        with _lock:
            if not p.exists():
                self.root.mkdir(parents=True, exist_ok=True)
                fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as f: f.write(secrets.token_hex(32))
            return p.read_text().strip().encode()

    def digest(self, obj):
        raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()
        return "hmac-sha256:" + hmac.new(self._secret(), raw, hashlib.sha256).hexdigest()

    def _file(self, org, name):
        if not org or not all(c in "0123456789abcdef" for c in org): raise ValueError("organisation id must be a hex owner id")
        return self.root / "orgs" / org / name

    def _append(self, path, rec):
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def append_execution(self, org, rec): self._append(self._file(org, "executions.jsonl"), dict(rec, kind="execution"))

    def executions(self, org):
        try: return [json.loads(l) for l in self._file(org, "executions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        except OSError: return []

    def find(self, org, execution_id):
        """Only within the caller's organisation: another organisation's id is simply not found."""
        return next((e for e in self.executions(org) if e["execution_id"] == execution_id), None)

    # validation evidence: separate file, separate writer, never derived from executions
    def record_validation(self, capability, contract_version, commit, environment, tests, passed, real_engine, by):
        if not (by and commit and environment and tests): raise ValueError("validation evidence needs by, commit, environment and tests")
        rec = {"kind": "validation", "ts": int(time.time()), "capability": capability, "contract_version": contract_version,
               "commit": commit, "environment": environment, "tests": tests, "passed": bool(passed), "real_engine": bool(real_engine), "by": by}
        self._append(self.root / "validations.jsonl", rec); return rec

    # professional reviews: required to authorise any capability whose risk_class is above "measurement"
    def record_review(self, capability, contract_version, reviewer, qualification, document, scope):
        if not all(str(x or "").strip() for x in (reviewer, qualification, document, scope)):
            raise ValueError("a professional review needs reviewer, qualification, document and scope")
        rec = {"kind": "professional_review", "ts": int(time.time()), "capability": capability, "contract_version": contract_version,
               "reviewer": reviewer, "qualification": qualification, "document": document, "scope": scope}
        self._append(self.root / "reviews.jsonl", rec); return rec

    def reviewed(self, capability, contract_version):
        try: lines = (self.root / "reviews.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError: return False
        return any((lambda r: r.get("kind") == "professional_review" and r.get("capability") == capability and r.get("contract_version") == contract_version)(json.loads(l))
                   for l in lines if l.strip())

    def validation_ledger(self):
        """{capability: {"real_engine", "contract_version", ...}} for capability_catalog.maturity(): the latest PASSED
        validation per capability. Reads validations.jsonl ONLY."""
        out = {}
        try: lines = (self.root / "validations.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError: return out
        for l in lines:
            if not l.strip(): continue
            v = json.loads(l)
            if v.get("kind") == "validation" and v.get("passed"): out[v["capability"]] = v
        return out


# ---------------------------------------------------------------- helpers
def _impl(ref):
    import importlib
    mod, fn = ref.split(":")
    return getattr(importlib.import_module(Path(mod).stem), fn)


def _competence_of(cap, directory):
    for name, d in cc.competences(directory)["competences"].items():
        if cap in d.get("capabilities", []): return name
    return None


def _quota(key, ledger, org):
    lim = int(key.get("daily_requests") or 0)          # the key's existing daily limit (0 = unlimited); no parallel quota model
    if not lim: return
    day = time.strftime("%Y-%m-%d", time.gmtime())
    n = sum(1 for e in ledger.executions(org) if e.get("day") == day and e.get("result_class") != "refused")
    if n >= lim: raise Refused("quota_exceeded", "daily execution quota of this key reached (%d)" % lim)


def _clarification(res, contract):
    """What the caller must supply or fix; never a guess."""
    c = {"reason": res.get("reason"), "message": res.get("message")}
    if res.get("field"): c["field"] = res["field"]
    c["required_fields"] = contract["input"].get("required", [])
    c["action"] = "corrigir ou completar os dados indicados e repetir; nada foi calculado com valores assumidos"
    return c


# ---------------------------------------------------------------- the pipeline
def run(request, key, owner, ledger, licences=None, approvals=None, contracts=cc.CONTRACTS, clock=time.perf_counter):
    """request: the typed body. key: the gateway key record (already authenticated by app.Guard). owner: the gateway
    isolation id (organisation, optionally sub-partitioned by a delegated tenant). Returns the structured response."""
    t0, c0 = clock(), time.process_time()
    eid = "exe_" + uuid.uuid4().hex[:20]
    out = {"object": "aurora.omega.execution", "execution_id": eid, "pipeline_version": VERSION, "experimental": True, "steps": []}
    rec = {"execution_id": eid, "ts": int(time.time()), "day": time.strftime("%Y-%m-%d", time.gmtime()), "organisation": owner,
           "key_id": key.get("id"), "source": None, "competence": None, "capability": None, "contract_version": None,
           "engine": None, "model": None, "input_digest": None, "input_fields": None, "validation_state": None,
           "result_class": None, "result_digest": None, "evidence": None, "inputs_from": []}

    def step(name, ok=True, **kw): out["steps"].append(dict({"step": name, "ok": ok}, **kw))

    contract = None
    try:
        # 1 receive
        if not isinstance(request, dict) or not isinstance(request.get("capability"), str) or not isinstance(request.get("input"), dict):
            raise Refused("invalid_request", "expected {capability: str, input: object, ...}")
        rec["source"] = str(request.get("source") or "")[:40]; rec["project"] = str(request.get("project") or "")[:80]
        rec["input_fields"] = sorted(request["input"])[:50]; rec["input_digest"] = ledger.digest(request["input"])
        step("receive", source=rec["source"])
        # 2 identify
        cs = cc.load(contracts)
        contract = cs.get(request["capability"])
        if contract is None: raise Refused("unknown_capability", "no contract for %s" % request["capability"][:80])
        want = request.get("contract_version")
        if want is not None and want != contract["contract_version"]:
            raise Refused("contract_version_mismatch", "requested %s, available %s" % (str(want)[:20], contract["contract_version"]))
        rec.update(capability=contract["capability"], contract_version=contract["contract_version"], competence=_competence_of(contract["capability"], contracts))
        step("identify", competence=rec["competence"], capability=rec["capability"], contract_version=rec["contract_version"])
        # 3 permissions (+ quota)
        pol = authz.Policy(key)
        missing = [s for s in contract["scopes"] if not pol.has_scope(s)]
        if missing: raise Refused("forbidden", "the key lacks scope(s): %s" % ", ".join(missing))
        _quota(key, ledger, owner)
        ups = request.get("inputs_from") or []
        if not isinstance(ups, list) or len(ups) > 20: raise Refused("invalid_request", "inputs_from must be a list of up to 20 execution ids")
        for u in ups:
            e = ledger.find(owner, str(u))
            if e is None: raise Refused("upstream_not_found", "execution %s not found in this organisation" % str(u)[:40])
            if e.get("result_class") != "authorised":
                raise Refused("upstream_not_authorised", "execution %s is %s: only authorised results may feed a calculation" % (u, e.get("result_class")))
            rec["inputs_from"].append(u)
        step("permissions", scopes=contract["scopes"])
        # 4 engine
        mat = cc.maturity(contract, ledger.validation_ledger(), licences if licences is not None else cc.catalogue_licences(), approvals)
        rec["engine"] = contract["implementation"]
        if mat["state"] == "UNAVAILABLE": raise Refused("engine_unavailable", "; ".join(mat["reasons"] or [mat.get("next") or "unavailable"]))
        step("engine", implementation=contract["implementation"], maturity=mat["level"], deterministic=contract["deterministic"])
        # 5 validate (presence here; units/numbers by the engine's strict parser in 6)
        absent = [f for f in contract["input"].get("required", []) if f not in request["input"]]
        if absent:
            res = {"ok": False, "reason": "missing_fields", "message": "missing: " + ", ".join(absent)}
            step("validate", ok=False, missing=absent)
        else:
            step("validate", note="presence checked; units and numbers validated by the engine")
            # 6 compute
            res = _impl(contract["implementation"])(request["input"])
            step("compute", ok=bool(res.get("ok")), **({} if res.get("ok") else {"reason": res.get("reason")}))
        if not res.get("ok"):
            rec["validation_state"] = "input_rejected"
            out.update(result_class="abstained", status="abstained", clarification=_clarification(res, contract))
        else:
            # 7 verify
            v = res.get("validation") or {}
            passed = v.get("passed") is True
            rec["validation_state"] = "verified" if passed else "not_verified"
            rec["evidence"] = {"validator": contract["validator"], "checks": sorted(k for k in v if k not in ("passed", "failures"))[:20], "passed": passed}
            step("verify", ok=passed, validator=contract["validator"])
            risky = aua_defs.RISK_CLASSES.index(contract["risk_class"]) > aua_defs.RISK_CLASSES.index("measurement")
            review = ledger.reviewed(contract["capability"], contract["contract_version"]) if risky else None
            cls = "unverified" if not passed else ("authorised" if mat["level"] in ("VALIDATED", "COMMERCIAL") and review is not False else "exploratory")
            out.update(result_class=cls, status="completed", result=res, maturity=mat, risk_class=contract["risk_class"],
                       professional_review_required=risky, professional_review_recorded=review)
            rec["result_digest"] = ledger.digest(res)
        rec["result_class"] = out["result_class"]
    except Refused as e:
        out.update(result_class="refused", status="refused", error={"reason": e.reason, "message": e.message})
        rec.update(result_class="refused", validation_state="not_run", evidence={"refusal": e.reason})
    except Exception as e:                      # malformed shapes an engine did not anticipate: refused and recorded, never a 500
        out.pop("result", None)
        out.update(result_class="refused", status="refused", error={"reason": "engine_error", "message": "the engine could not process this input (%s)" % type(e).__name__})
        rec.update(result_class="refused", validation_state="engine_error", evidence={"refusal": "engine_error", "exception": type(e).__name__})
    out["downstream_allowed"] = evidence.downstream_allowed(out["result_class"])
    out["notice"] = {"authorised": "resultado autorizado para uso a jusante",
                     "exploratory": "resultado EXPLORATÓRIO: verificado pelo motor, mas a competência é experimental; não usar automaticamente em cálculos críticos",
                     "unverified": "resultado NÃO verificado: não usar",
                     "abstained": "nada calculado: faltam dados ou os dados são inválidos (ver clarification)",
                     "refused": "pedido recusado antes do cálculo"}[out["result_class"]]
    rec["consumption"] = {"wall_ms": round((clock() - t0) * 1000, 3), "cpu_ms": round((time.process_time() - c0) * 1000, 3)}
    rec["downstream_allowed"] = out["downstream_allowed"]
    out["consumption"] = rec["consumption"]
    ledger.append_execution(owner, rec)                # step 8: every run that reached the pipeline is recorded
    step("record", execution_id=eid)
    return out
