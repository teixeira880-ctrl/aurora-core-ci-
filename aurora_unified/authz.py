"""Central authorisation decisions for a client key (finding F03). Pure: no I/O, no globals besides the tables below.

Rules (deny by default):
- every orchestration step must be listed in STEP_RULES; an unmapped step is refused;
- a step needs its own scope AND, when the key is limited to engines, its engine; the 'orchestrate' scope only opens the
  /v1/aurora/run family, it does not grant the scopes of the steps it runs;
- every model that leaves the gateway is checked AFTER alias resolution; a model unknown to aua_defs.MODELS is refused
  even for unrestricted keys;
- compatibility decision (documented in docs/engineering/phase2): an EMPTY 'models' / 'engines' list keeps its historical
  meaning "no restriction"; a non-empty list is an allowlist.
"""
from aua_defs import MODELS
from errors import ApiError

# step -> (scope, engine)
STEP_RULES = {
    "document": ("documents", "document"),
    "extract": ("documents", "extract"),
    "extract:concrete": ("documents", "extract"),
    "concrete": ("calc", "concrete"),
    "science": ("calc", "science"),
    "table": ("documents", "table"),
    "image": ("vision", "image"),
    "plans": ("plans", "plans"),
    "chat": ("chat", "chat"),
    # steps added by PR #3 (construction engines, BTP assistant, file readers); engine id = step name, as PR #3 checked it
    "calc": ("calc", "calc"),
    "btp": ("chat", "btp"),
    "readfile": (None, "readfile"),   # scope depends on the file kind: checked by _prepare_run (KIND_SCOPE) and again in s_readfile
    # extras (extras.py), outside the orchestrator chain: authorised up front by extras.authorize (S10)
    "video": ("vision", "video"),        # analysis of an uploaded video (frames + vision model + transcription)
    "3d": ("vision", "3d"),              # image -> 3D model
    "videogen": ("chat", "videogen"),    # video generation service
    "imagegen": ("chat", "imagegen"),    # image generation service
    "web": ("chat", "web"),              # web search (also off unless AURORA_WEB_SEARCH=1)
    "agent": ("chat", "agent"),          # phone agent step
    "voice": ("chat", "voice"),          # speech-to-text of a voice message and text-to-speech of the answer
    # passos da linha de produção (fusão 17/12): contas genéricas num programa na sandbox, ferramentas MCP, Autodesk APS
    "codigo": ("calc", "codigo"),
    "mcp": ("chat", "mcp"),
    "aps": ("plans", "aps"),
}
# extras steps that call a vision model directly / an LLM through run.chat: the key must be allowed such a model up front
VISION_STEPS = {"video", "3d", "image"}
CHAT_STEPS = {"video", "videogen", "imagegen", "web", "agent", "image"}
CHAT_PREFER = ("aurora-fast", "aurora-pro")
# internal model ids the gateway may send upstream -> public alias (what a key's 'models' list contains)
UPSTREAM_ALIAS = {"aurora-fast": "aurora-fast", "aurora-pro": "aurora-pro", "aurora-embed-m3": "aurora-embed-m3",
                  "aurora-raciocinio": "aurora-pro", "aurora-longa": "aurora-pro",   # production hybrid tiers = internal upstreams of aurora-pro
                  "aurora-vision": "aurora-vision"}


class Policy:
    def __init__(self, key):
        self.key = key or {}
        self.scopes = set(self.key.get("scopes") or [])
        self.models = list(self.key.get("models") or [])
        self.engines = list(self.key.get("engines") or [])

    # ---- primitives
    def has_scope(self, scope): return scope in self.scopes

    def model_allowed(self, model):
        alias = UPSTREAM_ALIAS.get(model)
        if alias is None or alias not in MODELS: return False
        return not self.models or alias in self.models

    def engine_allowed(self, engine): return not self.engines or engine in self.engines

    # ---- decisions (raise ApiError on refusal)
    def require_scope(self, scope):
        if not self.has_scope(scope): raise ApiError(403, "permission_denied", "Key lacks required permission: " + scope)

    def require_model(self, model):
        if not self.model_allowed(model): raise ApiError(403, "model_not_allowed", "Model not authorised for this key")
        return model

    def require_step(self, step):
        name = str(step)
        rule = STEP_RULES.get(name)
        if rule is None: raise ApiError(403, "engine_not_allowed", "Engine step not permitted: " + name[:40])
        scope, engine = rule
        if scope is not None: self.require_scope(scope)   # None only for readfile, whose scope is the file kind's
        if not self.engine_allowed(engine): raise ApiError(403, "engine_not_allowed", "Engine not authorised for this key")

    def require_chain(self, chain):
        if not isinstance(chain, list) or not chain or len(chain) > 16:
            raise ApiError(400, "invalid_request_error", "options.engines must be a non-empty list of at most 16 steps")
        for st in chain: self.require_step(st)

    def pick_model(self, preferred):
        """First model in `preferred` that the key may use; 403 if none. Used for internal LLM steps."""
        for m in preferred:
            if self.model_allowed(m): return m
        raise ApiError(403, "model_not_allowed", "No model authorised for this key can run this step")

    def require_extra(self, step):
        """S10: one decision for an extras step, taken before any engine runs: scope + engine (require_step), then the
        models the step will use. Raises ApiError(403); never returns a partial grant."""
        self.require_step(step)
        if step in VISION_STEPS: self.require_model("aurora-vision")
        if step in CHAT_STEPS: self.pick_model(list(CHAT_PREFER))
