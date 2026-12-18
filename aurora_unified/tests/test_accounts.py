"""Individual accounts through the real gateway ASGI app: login, sessions, isolation between accounts, policy, limits.
SIMULATED core (core_client.call patched): no model inference here."""
import asyncio, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ["AUA_DATA"] = str(Path(_tmp.name) / "data"); os.environ["AUA_LOGS"] = str(Path(_tmp.name) / "logs")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx, accounts, app, authlimit, conversations as cv, core_client, keystore  # noqa: E402

PW_A, PW_B = "correct horse battery A", "correct horse battery B"


def tearDownModule():
    app.log.removeHandler(app._h); app._h.close(); cv.reset_for_tests(); _tmp.cleanup()


class Accounts(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.ua = accounts.create_user("ana", PW_A, scopes=["chat"], rate_chat=500)
        cls.ub = accounts.create_user("bruno", PW_B, scopes=["chat"], rate_chat=500, models=["aurora-fast"])

    async def asyncSetUp(self):
        async def fake(method, path, payload=None, principal="gw", timeout=None):
            return core_client.CoreResult(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                                                "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}}, {"x-aurora-guardian": "ok"})
        self.p = patch.object(core_client, "call", fake); self.p.start()
        self.fl = patch.object(app, "login_fails", authlimit.FailureLimiter(per_client=1000, per_key=5, global_limit=10 ** 9)); self.fl.start()
        self.anon = httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t")

    async def asyncTearDown(self):
        self.p.stop(); self.fl.stop(); await self.anon.aclose()

    async def login(self, user, pw):
        return await self.anon.post("/v1/auth/login", json={"username": user, "password": pw})

    def as_(self, token):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + token})

    async def test_login_me_and_no_store(self):
        r = await self.login("ANA ", PW_A); self.assertEqual(r.status_code, 200, r.text)
        j = r.json(); self.assertTrue(j["token"].startswith("aus_")); self.assertEqual(r.headers["cache-control"], "no-store")
        async with self.as_(j["token"]) as a:
            me = (await a.get("/v1/auth/me")).json()
        self.assertEqual((me["type"], me["user"]["username"], me["scopes"]), ("account", "ana", ["chat"]))

    async def test_wrong_password_unknown_user_and_malformed(self):
        self.assertEqual((await self.login("ana", "wrong password 123")).json()["error"]["code"], "invalid_credentials")
        self.assertEqual((await self.login("nobody", "whatever 12345")).status_code, 401)
        self.assertEqual((await self.anon.post("/v1/auth/login", json={"username": 1})).status_code, 400)
        self.assertEqual((await self.anon.post("/v1/auth/login", content=b"x" * 5000)).status_code, 413)

    async def test_unknown_user_costs_the_same_hash_work(self):
        n = []
        real = accounts._pw_hash
        with patch.object(accounts, "_pw_hash", lambda pw, salt: n.append(1) or real(pw, salt)):
            await self.login("ghost", "some password 1"); await self.login("ana", "some password 1")
        self.assertEqual(len(n), 2)

    async def test_per_username_lockout_does_not_block_a_valid_session(self):
        tok = (await self.login("bruno", PW_B)).json()["token"]
        for _ in range(5): await self.login("bruno", "wrong password 123")
        r = await self.login("bruno", PW_B); self.assertEqual(r.status_code, 429)          # even the right password: locked for this window
        async with self.as_(tok) as b: self.assertEqual((await b.get("/v1/auth/me")).status_code, 200)   # an existing session keeps working

    async def test_accounts_are_isolated(self):
        ta = (await self.login("ana", PW_A)).json()["token"]; tb = (await self.login("bruno", PW_B)).json()["token"]
        async with self.as_(ta) as a, self.as_(tb) as b:
            cid = (await a.post("/v1/conversations", json={"title": "segredo da Ana"})).json()["id"]
            self.assertEqual((await a.post("/v1/conversations/%s/messages" % cid, json={"content": "olá"})).status_code, 200)
            self.assertEqual((await b.get("/v1/conversations/" + cid)).status_code, 404)
            self.assertNotIn(cid, [x["id"] for x in (await b.get("/v1/conversations")).json()["data"]])
            self.assertIn(cid, [x["id"] for x in (await a.get("/v1/conversations")).json()["data"]])
            self.assertEqual((await b.post("/v1/conversations/%s/messages" % cid, json={"content": "x"})).status_code, 404)

    async def test_account_policy_applies(self):
        tb = (await self.login("bruno", PW_B)).json()["token"]
        async with self.as_(tb) as b:
            cid = (await b.post("/v1/conversations", json={})).json()["id"]
            r = await b.post("/v1/conversations/%s/messages" % cid, json={"content": "x", "mode": "reason"})
            self.assertEqual(r.json()["error"]["code"], "model_not_allowed")                # bruno may only use aurora-fast
            r = await b.post("/v1/conversations/%s/messages" % cid, json={"content": "x"})   # auto -> routed within his policy
            self.assertEqual((r.status_code, r.json()["meta"]["model"]), (200, "aurora-fast"))

    async def test_logout_ends_the_session(self):
        t = (await self.login("ana", PW_A)).json()["token"]
        async with self.as_(t) as a:
            self.assertEqual((await a.post("/v1/auth/logout")).status_code, 200)
            self.assertEqual((await a.get("/v1/auth/me")).status_code, 401)

    async def test_password_change_ends_other_sessions(self):
        uid = accounts.create_user("carla", "first password 123", rate_chat=500)
        t1 = (await self.login("carla", "first password 123")).json()["token"]; t2 = (await self.login("carla", "first password 123")).json()["token"]
        async with self.as_(t1) as a, self.as_(t2) as b:
            r = await a.post("/v1/auth/password", json={"current_password": "nope nope nope", "new_password": "second password 123"})
            self.assertEqual(r.status_code, 403)
            r = await a.post("/v1/auth/password", json={"current_password": "first password 123", "new_password": "short"})
            self.assertEqual(r.status_code, 400)
            r = await a.post("/v1/auth/password", json={"current_password": "first password 123", "new_password": "second password 123"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual((await a.get("/v1/auth/me")).status_code, 200)                 # the session that changed it stays
            self.assertEqual((await b.get("/v1/auth/me")).status_code, 401)                 # every other session ends
        self.assertEqual((await self.login("carla", "first password 123")).status_code, 401)
        self.assertEqual((await self.login("carla", "second password 123")).status_code, 200)
        self.assertTrue(uid.startswith("usr_"))

    async def test_disabled_account_and_revoked_policy(self):
        uid = accounts.create_user("dario", "dario password 123", rate_chat=500)
        t = (await self.login("dario", "dario password 123")).json()["token"]
        accounts.set_disabled(uid, True)
        async with self.as_(t) as d: self.assertEqual((await d.get("/v1/auth/me")).status_code, 401)   # sessions deleted
        self.assertEqual((await self.login("dario", "dario password 123")).status_code, 401)
        accounts.set_disabled(uid, False)
        t = (await self.login("dario", "dario password 123")).json()["token"]
        kid = next(u["key_id"] for u in accounts.list_users() if u["id"] == uid)
        keystore.suspend(kid)
        async with self.as_(t) as d: self.assertEqual((await d.get("/v1/auth/me")).json()["error"]["code"], "key_suspended")
        keystore.revoke(kid)
        async with self.as_(t) as d: self.assertEqual((await d.get("/v1/auth/me")).status_code, 401)
        r = await self.login("dario", "dario password 123")                                 # right password, policy revoked: clear answer
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "account_unavailable"))
        new = accounts.reprovision(uid); self.assertNotEqual(new, kid)
        t = (await self.login("dario", "dario password 123")).json()["token"]
        async with self.as_(t) as d: self.assertEqual((await d.get("/v1/auth/me")).status_code, 200)
        with self.assertRaises(accounts.AccountError): accounts.reprovision(uid)          # still active: nothing to re-provision

    def test_policy_record_is_never_an_api_key(self):
        kid = next(u["key_id"] for u in accounts.list_users() if u["username"] == "ana")
        with self.assertRaises(keystore.KeyError_): keystore.rotate_key(kid)

    async def test_api_key_failures_do_not_block_login(self):
        with patch.object(app, "fails", authlimit.FailureLimiter(per_client=1, per_key=1, global_limit=1)):
            for _ in range(3): await self.anon.get("/v1/auth/me", headers={"Authorization": "Bearer chavedatuaaurora_bad"})
            self.assertEqual((await self.login("ana", PW_A)).status_code, 200)

    async def test_too_long_inputs_rejected_before_any_work(self):
        n = []
        with patch.object(accounts, "_pw_hash", lambda pw, salt: n.append(1)):
            self.assertEqual((await self.login("ana", "x" * 300)).status_code, 400)
            self.assertEqual((await self.login("a" * 70, "x" * 20)).status_code, 400)
        self.assertEqual(n, [])

    async def test_login_concurrency_fails_fast(self):
        async with app._login_slots, app._login_slots, app._login_slots, app._login_slots:
            r = await self.login("ana", PW_A)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (503, "overloaded"))

    async def test_session_expiry(self):
        t = (await self.login("ana", PW_A)).json()["token"]
        self.assertIsNone(accounts.lookup_session(t)[1])
        self.assertEqual(accounts.lookup_session(t, now=time.time() + accounts.IDLE + 5)[1], "invalid")
        self.assertEqual(accounts.lookup_session(t)[1], "invalid")                         # an expired session is deleted

    async def test_tokens_do_not_cross_stores(self):
        k, _ = keystore.create("plain", rate_chat=500)
        self.assertEqual(accounts.lookup_session(k)[1], "invalid"); self.assertEqual(keystore.lookup("aus_" + "x" * 43)[1], "invalid")
        async with self.as_(k) as c: self.assertEqual((await c.post("/v1/auth/logout")).status_code, 400)
        async with self.as_("aus_forged" + "y" * 33) as c: self.assertEqual((await c.get("/v1/auth/me")).status_code, 401)

    def test_store_holds_no_secrets_in_clear(self):
        db = accounts._db_path(); raw = b"".join(p.read_bytes() for p in (db, Path(str(db) + "-wal")) if p.exists())
        self.assertIn(b"usr_", raw)                                                  # the data really is in what we read
        for s in (PW_A.encode(), PW_B.encode(), b"aus_"): self.assertNotIn(s, raw)

    def test_username_and_password_rules(self):
        for bad in ("ab", "-x-", "ana", "a" * 65, "com espaço"):
            with self.assertRaises(accounts.AccountError): accounts.create_user(bad, "long enough password")
        with self.assertRaises(accounts.AccountError): accounts.create_user("valid.name", "short")


if __name__ == "__main__":
    unittest.main()
