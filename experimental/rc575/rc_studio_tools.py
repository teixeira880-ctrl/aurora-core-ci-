"""Identity-scoped conversational and planning routes for Studio."""
import re
import sqlite3

from rc_agent import PlanExecutor
from rc_code_lab import CodeLab
from rc_agent_local import tool_registry
from rc_agent_planner import propose
from rc_multiagent import propose_team
from rc_conversation import (Conversation, ConversationConflict, ConversationFull,
                             CredentialChanged, local_answer)


def fields(data, keys):
    if set(data) != keys:
        raise ValueError("invalid request fields")


class StudioTools:
    def current_credential(self, scope):
        headers = self.headers.get_all("Authorization", [])
        if len(headers) != 1 or not headers[0].startswith("Bearer "):
            return False
        current = self.server.identities.authenticate(headers[0][7:])
        return current is not None and current.id == self.identity.id and scope in current.scopes

    def conversation(self):
        path = self.server.workspace_file(self.identity.id, "conversation.sqlite")
        return Conversation(path)

    def tools(self):
        scopes = self.identity.scopes
        corpus = self.server.corpus if "research" in scopes else None
        store = self.memory_store() if "memory" in scopes else None
        return tool_registry(corpus, store)

    def code_lab(self):
        path = self.server.workspace_file(self.identity.id, "code.sqlite")
        return CodeLab(path)

    def code_draft(self, data):
        fields(data, {"task", "entry", "cases"})
        return self.with_inference(lambda: self.code_lab().create(
            data["task"], data["entry"], data["cases"], lambda: self.current_credential("code")
        ))

    def code_repair(self, data):
        fields(data, {"id"})
        return self.with_inference(lambda: self.code_lab().repair(
            data["id"], lambda: self.current_credential("code")
        ))

    def plans(self):
        path = self.server.workspace_file(self.identity.id, "plans.sqlite")
        return PlanExecutor(path, self.tools())

    def plan_owner(self):
        return "u_" + self.identity.id

    def chat_send(self, data):
        fields(data, {"message", "revision"})
        return self.with_inference(lambda: self.conversation().send(
            data["message"], data["revision"], local_answer, lambda: self.current_credential("chat")
        ))

    def plan_proposal(self, data):
        fields(data, {"goal"})
        draft = self.with_inference(lambda: propose(data["goal"], self.tools(), self.identity.scopes))
        if not self.current_credential("agents"):
            raise CredentialChanged
        return {"status": "proposed" if draft else "abstained", "plan": draft}

    def team_proposal(self, data):
        fields(data, {"goal"})
        def permitted():
            if not self.current_credential("agents"):
                raise CredentialChanged
            return True

        diagnostics = {}
        draft = self.with_inference(lambda: propose_team(
            data["goal"], self.tools(), self.identity.scopes, permitted=permitted,
            diagnostics=diagnostics,
        ))
        if not self.current_credential("agents"):
            raise CredentialChanged
        if draft:
            return {"status": "proposed", "plan": draft}
        return {"status": "abstained", "plan": None,
                "abstention": diagnostics.get("abstention", {}).get("stage")}

    def plan_submit(self, data):
        fields(data, {"plan"})
        identifier = self.plans().submit(self.plan_owner(), data["plan"], self.identity.scopes)
        return {"id": identifier}

    def plan_advance(self, data):
        fields(data, {"id"})
        identifier = data["id"]
        if type(identifier) is not str or not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise ValueError("invalid plan identifier")
        return self.plans().advance(identifier, self.plan_owner(), self.identity.scopes, max_steps=1)

    def with_inference(self, operation):
        if not self.server.inference_slot.acquire(blocking=False):
            raise ConversationFull("local inference busy")
        try:
            return operation()
        finally:
            self.server.inference_slot.release()

    def operator_route(self, path, *, post=False):
        if not hasattr(self.server, "identities"):
            return False
        if post:
            routes = {
                "/v1/chat": ("chat", self.chat_send),
                "/v1/code/drafts": ("code", self.code_draft),
                "/v1/code/repair": ("code", self.code_repair),
                "/v1/agent/proposals": ("agents", self.plan_proposal),
                "/v1/agent/team-proposals": ("agents", self.team_proposal),
                "/v1/agent/plans": ("agents", self.plan_submit),
                "/v1/agent/advance": ("agents", self.plan_advance),
            }
            if path not in routes:
                return False
            scope, operation = routes[path]
            task = lambda: operation(self.read_json())
        elif path == "/v1/chat":
            scope, task = "chat", lambda: self.conversation().history()
        else:
            match = re.fullmatch(r"/v1/(agent/plans|code/drafts)/([a-f0-9]{32})", path)
            if match is None:
                return False
            if match[1] == "code/drafts":
                scope, task = "code", lambda: self.code_lab().retrieve(match[2])
            else:
                scope = "agents"
                task = lambda: self.plans().inspect(match[2], self.plan_owner(), self.identity.scopes)
        if not self.check_origin() or not self.authorized(scope):
            return True
        try:
            result = task()
        except ConversationConflict:
            self.send_json(409, {"error": "conversation changed"})
        except ConversationFull:
            self.send_json(429, {"error": "capacity unavailable"})
        except CredentialChanged:
            self.send_json(401, {"error": "credential changed"})
        except PermissionError:
            self.send_json(403, {"error": "tool scope unavailable"})
        except KeyError:
            self.send_json(404, {"error": "not found"})
        except OverflowError:
            self.send_json(413, {"error": "body exceeds limit"})
        except (OSError, sqlite3.Error):
            self.send_json(503, {"error": "local service unavailable"})
        except (TypeError, ValueError, RecursionError):
            self.send_json(400, {"error": "invalid request"})
        else:
            self.send_json(200, result)
        return True
