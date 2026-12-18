"""End-to-end accounts + personal memory with REAL inference, in disposable state (same stack as e2e_conversations_real).

Two accounts are created before the services start. The run checks login, the explicit "lembra-te" store, recall in a
new conversation, that a conversation without "memory": true gets no notes, that the other account sees neither the
conversation nor the note, logout, and that the old session token stops working. Every answer is recorded verbatim.

  python -B ops/e2e_memory_real.py <evidence.json> [runtime_label]
"""
import json, subprocess, sys, time
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_conversations_real import ROOT, stack

USERS = {"ana.e2e": "pw-e2e-ana-0001", "rui.e2e": "pw-e2e-rui-0002"}


def setup(env):
    code = ("import sys; sys.path.insert(0,'aurora_unified'); import accounts; "
            "print(accounts.create_user(sys.argv[1], sys.argv[2], scopes=['chat','memory'], rate_chat=60))")
    return {u: subprocess.check_output([sys.executable, "-B", "-c", code, u, pw], env=env, cwd=ROOT, text=True, timeout=30).strip()
            for u, pw in USERS.items()}


def main(out, label):
    ev = {"runtime_label": label, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": {}, "turns": []}
    with stack(setup=setup) as (g, ka, kb, restart_gateway, uids):
        anon = httpx.Client(base_url=g, timeout=60, trust_env=False)

        def login(u, pw):
            r = anon.post("/v1/auth/login", json={"username": u, "password": pw}); return r.status_code, (r.json() if r.status_code == 200 else None)
        ev["checks"]["login_wrong_password"] = login("ana.e2e", "errada-123456")[0]
        st, ana = login("ana.e2e", USERS["ana.e2e"]); ev["checks"]["login_ana"] = st
        st, rui = login("rui.e2e", USERS["rui.e2e"]); ev["checks"]["login_rui"] = st
        A = httpx.Client(base_url=g, headers={"Authorization": "Bearer " + ana["token"]}, timeout=600, trust_env=False)
        R = httpx.Client(base_url=g, headers={"Authorization": "Bearer " + rui["token"]}, timeout=600, trust_env=False)
        me = A.get("/v1/auth/me").json(); ev["me"] = me
        ev["checks"]["me_is_ana_account"] = me.get("type") == "account" and "ana.e2e" in json.dumps(me.get("user"))

        def turn(cl, who, cid, text, **kw):
            t0 = time.monotonic(); r = cl.post("/v1/conversations/%s/messages" % cid, json=dict(content=text, **kw))
            row = {"who": who, "q": text, "memory": kw.get("memory", False), "status": r.status_code, "seconds": round(time.monotonic() - t0, 2)}
            if r.status_code == 200:
                j = r.json(); m = j["meta"]
                row.update(answer=j["content"], model=m.get("model"), memory_stored=m.get("memory_stored"),
                           memory_used=m.get("memory_used"), memory_errors=m.get("memory_errors"))
            else: row["error"] = r.text[:300]
            ev["turns"].append(row); return row

        inst = {"mode": "fast", "instructions": "Responde em português de Portugal, de forma curta."}
        c1 = A.post("/v1/conversations", json=inst).json()["id"]
        t1 = turn(A, "ana", c1, "Lembra-te de que o meu cão se chama Tejo.", memory=True)
        ev["checks"]["stored"] = bool(t1.get("memory_stored"))
        c2 = A.post("/v1/conversations", json=inst).json()["id"]          # new conversation: no shared history
        t2 = turn(A, "ana", c2, "Como se chama o meu cão? Responde só com o nome.", memory=True)
        ev["checks"]["recall_used_note"] = bool(t2.get("memory_used"))
        ev["checks"]["recall_answer_has_tejo"] = "tejo" in (t2.get("answer") or "").lower()
        c3 = A.post("/v1/conversations", json=inst).json()["id"]
        t3 = turn(A, "ana", c3, "Como se chama o meu cão? Responde só com o nome.")   # memory not requested
        ev["checks"]["no_memory_flag_no_notes"] = not t3.get("memory_used")
        ev["checks"]["no_memory_flag_answer_has_tejo"] = "tejo" in (t3.get("answer") or "").lower()   # expected False
        ev["checks"]["rui_get_ana_conversation"] = R.get("/v1/conversations/" + c1).status_code
        c4 = R.post("/v1/conversations", json=inst).json()["id"]
        t4 = turn(R, "rui", c4, "Como se chama o meu cão? Responde só com o nome.", memory=True)
        ev["checks"]["rui_no_ana_notes"] = not t4.get("memory_used")
        ev["checks"]["rui_answer_has_tejo"] = "tejo" in (t4.get("answer") or "").lower()               # expected False
        ev["checks"]["logout"] = A.post("/v1/auth/logout").status_code
        ev["checks"]["old_token_after_logout"] = A.get("/v1/auth/me").status_code
        ev["checks"]["static_key_me_is_api_key_identity"] = httpx.get(g + "/v1/auth/me", headers={"Authorization": "Bearer " + ka}, trust_env=False).status_code
        ev["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    Path(out).write_text(json.dumps(ev, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(ev["checks"], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "unspecified runtime")
