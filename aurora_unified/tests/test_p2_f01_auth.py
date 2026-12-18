"""F01 regression: failed authentication can never lock out a valid key. Run:
python -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py'"""
import asyncio, unittest
import p2_env  # noqa: F401  (must precede gateway imports)
import httpx
import authlimit, keystore


class Clock:
    def __init__(self, t=1000.0): self.t = t
    def __call__(self): return self.t


def scope(ip): return {"client": (ip, 5555)}


class LimiterUnit(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.l = authlimit.FailureLimiter(per_client=30, per_key=30, global_limit=600, clock=self.clock, ip_header="", trusted_proxies="127.0.0.1,::1")

    def test_per_client_limit_isolated(self):
        for _ in range(30): self.l.record("ip:1.1.1.1")
        self.assertTrue(self.l.blocked("ip:1.1.1.1"))
        self.assertFalse(self.l.blocked("ip:2.2.2.2"), "another client must not inherit the attacker's failures")

    def test_window_expires(self):
        for _ in range(30): self.l.record("ip:1.1.1.1")
        self.clock.t += 61
        self.assertFalse(self.l.blocked("ip:1.1.1.1"))

    def test_flood_of_new_clients_does_not_reset_existing_counter(self):
        for _ in range(30): self.l.record("ip:1.1.1.1")
        for i in range(20000): self.l.record("ip:10.%d.%d.%d" % (i >> 16 & 255, i >> 8 & 255, i & 255))
        self.assertTrue(self.l.blocked("ip:1.1.1.1"), "bounded table must not evict and hand out a fresh allowance")

    def test_global_breaker(self):
        for i in range(600): self.l.record("ip:9.9.%d.%d" % (i >> 8, i & 255))
        self.assertTrue(self.l.blocked("ip:3.3.3.3"))
        self.clock.t += 61
        self.assertFalse(self.l.blocked("ip:3.3.3.3"))

    def test_per_key_bucket(self):
        for i in range(30): self.l.record("ip:4.4.4.%d" % i, key_id="key_revoked")
        self.assertTrue(self.l.blocked("ip:5.5.5.5", key_id="key_revoked"))
        self.assertFalse(self.l.blocked("ip:5.5.5.5", key_id="key_other"))

    def test_header_ignored_unless_configured(self):
        self.assertEqual(self.l.client_id(scope("127.0.0.1"), {"cf-connecting-ip": "8.8.8.8"}), "ip:127.0.0.1")

    def test_header_trusted_only_from_trusted_proxy(self):
        l = authlimit.FailureLimiter(clock=self.clock, ip_header="CF-Connecting-IP", trusted_proxies="127.0.0.1")
        self.assertEqual(l.client_id(scope("127.0.0.1"), {"cf-connecting-ip": "8.8.8.8"}), "ip:8.8.8.8")
        self.assertEqual(l.client_id(scope("203.0.113.7"), {"cf-connecting-ip": "8.8.8.8"}), "ip:203.0.113.7", "spoofed header from untrusted peer")
        self.assertEqual(l.client_id(scope("127.0.0.1"), {"cf-connecting-ip": "not-an-ip"}), "ip:127.0.0.1")
        # CHANGED ASSERTION (Gate A closure): a multi-valued header is client-influenced, so the peer is used instead
        self.assertEqual(l.client_id(scope("127.0.0.1"), {"cf-connecting-ip": "8.8.8.8, 1.2.3.4"}), "ip:127.0.0.1")

    def test_x_forwarded_for_chain_cannot_choose_identity(self):
        l = authlimit.FailureLimiter(clock=self.clock, ip_header="X-Forwarded-For", trusted_proxies="127.0.0.1")
        self.assertEqual(l.client_id(scope("127.0.0.1"), {"x-forwarded-for": "10.9.9.9, 8.8.8.8"}), "ip:127.0.0.1")
        self.assertEqual(l.client_id(scope("127.0.0.1"), {"x-forwarded-for": "8.8.8.8"}), "ip:8.8.8.8")
        self.assertEqual(l.client_id(scope("127.0.0.1"), {"x-forwarded-for": ""}), "ip:127.0.0.1")

    def test_cloudflared_setup_isolates_clients_and_ignores_direct_spoofing(self):
        """Documented setup: cloudflared on loopback, AUA_CLIENT_IP_HEADER=CF-Connecting-IP, AUA_TRUSTED_PROXIES=127.0.0.1,::1."""
        l = authlimit.FailureLimiter(per_client=3, clock=self.clock, ip_header="CF-Connecting-IP", trusted_proxies="127.0.0.1,::1")
        a = l.client_id(scope("127.0.0.1"), {"cf-connecting-ip": "198.51.100.7"}); b = l.client_id(scope("::1"), {"cf-connecting-ip": "203.0.113.9"})
        for _ in range(3): l.record(a)
        self.assertTrue(l.blocked(a)); self.assertFalse(l.blocked(b), "a second tunnel client is not penalised")
        self.assertEqual(l.client_id(scope("192.0.2.50"), {"cf-connecting-ip": "203.0.113.9"}), "ip:192.0.2.50", "LAN peer cannot claim an identity")

    def test_hash_collision_in_one_row_does_not_block_an_innocent_client(self):
        """CHANGED BEHAVIOUR (2026-12-04, CI run 47397867400): with one hashed table two clients shared a counter with
        probability 1/slots (measured ~1/4096), so an innocent client could be blocked. Force a collision in row 0 only."""
        l = authlimit.FailureLimiter(per_client=3, clock=self.clock, ip_header="", trusted_proxies="127.0.0.1")
        a, b = "ip:198.51.100.7", "ip:203.0.113.9"
        row1 = {"c:" + a: 11, "c:" + b: 12}                                      # fixed slots: no dependence on the random salt
        l._slot = lambda ident, row: 7 if row == 0 else row1[ident]               # both clients collide in row 0 only
        for _ in range(3): l.record(a)
        self.assertTrue(l.blocked(a)); self.assertFalse(l.blocked(b), "collision in one row must not block another client")

    def test_ipv6_grouped_by_64(self):
        a = self.l.client_id(scope("2001:db8:1:2::1"), {}); b = self.l.client_id(scope("2001:db8:1:2:ffff::9"), {})
        c = self.l.client_id(scope("2001:db8:1:3::1"), {})
        self.assertEqual(a, b); self.assertNotEqual(a, c)
        self.assertEqual(self.l.client_id(scope("::ffff:1.2.3.4"), {}), "ip:1.2.3.4")


class GuardIntegration(unittest.TestCase):
    """Real Guard middleware via ASGI (no sockets, no core, no model)."""
    @classmethod
    def setUpClass(cls):
        import app as appmod
        cls.appmod = appmod
        cls.valid, _ = keystore.create("p2-valid", scopes=["chat"], rate_chat=1000)
        cls.revoked, rid = keystore.create("p2-revoked", scopes=["chat"])
        keystore.revoke(rid)

    # slots: the limiter hashes identities into a fixed table with a random salt; with the default 4096 slots the revoked
    # key's slot collides with one of the 31 client slots in ~0.7% of runs (measured), which made the per-key test flaky.
    # A fixed clock removes the 60 s window boundary. Both only affect the test's determinism, not what it asserts.
    def setUp(self): self.appmod.fails = authlimit.FailureLimiter(per_client=30, per_key=30, global_limit=600, ip_header="", trusted_proxies="",
                                                                  slots=1 << 20, clock=lambda: 1000.0)

    def call(self, token, ip="127.0.0.1", path="/v1/models"):
        async def go():
            t = httpx.ASGITransport(app=self.appmod.app, client=(ip, 4444))
            async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
                return (await c.get(path, headers={"Authorization": "Bearer " + token})).status_code
        return asyncio.run(go())

    def test_audit_reproduction_valid_key_survives_invalid_flood(self):
        """Audit probe B: 31 invalid attempts, then a valid key. Before: 429. Now: 200."""
        codes = [self.call("chavedatuaaurora_invalid%d" % i) for i in range(31)]
        self.assertEqual(codes[:30], [401] * 30); self.assertEqual(codes[30], 429)
        self.assertEqual(self.call(self.valid), 200, "valid key from the SAME client must still pass")
        self.assertEqual(self.call(self.valid, ip="198.51.100.1"), 200)

    def test_thousand_invalid_requests_do_not_affect_valid_key(self):
        for i in range(1000): self.call("bad-%d" % i, ip="203.0.113.%d" % (i % 250))
        self.assertEqual(self.call(self.valid), 200)

    def test_revoked_key_is_limited_per_key(self):
        codes = [self.call(self.revoked, ip="192.0.2.%d" % i) for i in range(31)]
        self.assertEqual(codes[:30], [401] * 30); self.assertEqual(codes[30], 429)
        self.assertEqual(self.call(self.valid), 200)

    def test_spoofed_forwarding_header_cannot_reset_budget(self):
        async def go():
            t = httpx.ASGITransport(app=self.appmod.app, client=("127.0.0.1", 1))
            async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
                out = []
                for i in range(31):
                    out.append((await c.get("/v1/models", headers={"Authorization": "Bearer x", "CF-Connecting-IP": "10.0.0.%d" % i, "X-Forwarded-For": "10.1.0.%d" % i})).status_code)
                return out
        self.assertEqual(asyncio.run(go())[30], 429, "headers are not trusted by default")


if __name__ == "__main__":
    unittest.main()
