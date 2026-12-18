"""Failed-authentication limiting that can never lock out a valid key (finding F01).

Design:
- The gateway looks the presented key up FIRST. A valid, active key is never subject to these counters.
- Failures (missing/unknown key) are counted per CLIENT; failures with a revoked/expired/suspended key are counted per
  KEY ID as well. A client over its limit gets 429 for its own unauthenticated requests only.
- Memory is bounded without eviction: counters live in fixed arrays of hashed slots (fixed one-minute windows), so a
  flood of new client ids cannot push out an existing counter and hand an attacker a fresh allowance. Since 2026-12-04: two
  independent salted rows (count-min sketch, depth 2); a client is over its limit only when BOTH rows say so, so a
  collision in one row no longer blocks an innocent client (was ~1/slots per pair, measured; now ~1/slots^2, not zero).
  Counts never under-estimate. Collisions only ever concern UNAUTHENTICATED traffic.
- A global breaker counts all failures; above it, unauthenticated requests are refused cheaply (no ledger write).
  This bounds the cost of distributed floods; valid keys still pass because they are checked before the breaker.
- Client identity: the TCP peer address. A client-IP header (e.g. CF-Connecting-IP) is trusted only when explicitly
  configured (AUA_CLIENT_IP_HEADER) AND the request comes from a configured trusted proxy (AUA_TRUSTED_PROXIES).
  IPv6 clients are grouped by /64 so address rotation inside one allocation does not multiply the budget.
"""
import hashlib, ipaddress, os, time


def _int(name, default):
    """A malformed or non-positive AUA_FAIL_* value falls back to the default instead of stopping the gateway at import."""
    try: v = int(os.environ.get(name, default))
    except (TypeError, ValueError): return default
    return v if v > 0 else default


class FailureLimiter:
    def __init__(self, per_client=None, per_key=None, global_limit=None, window=60, slots=4096, clock=time.monotonic,
                 ip_header=None, trusted_proxies=None):
        self.per_client = per_client if per_client is not None else _int("AUA_FAIL_PER_CLIENT", 30)
        self.per_key = per_key if per_key is not None else _int("AUA_FAIL_PER_KEY", 30)
        self.global_limit = global_limit if global_limit is not None else _int("AUA_FAIL_GLOBAL", 600)
        self.window, self.slots, self.clock = window, slots, clock
        self.ip_header = (ip_header if ip_header is not None else os.environ.get("AUA_CLIENT_IP_HEADER", "")).strip().lower()
        tp = trusted_proxies if trusted_proxies is not None else os.environ.get("AUA_TRUSTED_PROXIES", "127.0.0.1,::1")
        self.trusted = {self._addr(x) for x in (tp.split(",") if isinstance(tp, str) else tp) if self._addr(x)}
        # Count-min sketch of depth 2 (2026-12-04): with ONE hashed table two distinct clients shared a counter with probability
        # 1/slots (measured 39 in 200000 = ~1/4096: an innocent client blocked by another's failures; CI run 47397867400).
        # A client is now over the limit only if BOTH independent rows say so (false block ~ 1/slots^2). Counts never under-estimate.
        self._salts = (os.urandom(16), os.urandom(16))   # slot positions are not predictable from outside
        self._win = [[0] * slots for _ in self._salts]; self._cnt = [[0] * slots for _ in self._salts]
        self._gwin = 0; self._gcnt = 0

    # ---- identity
    @staticmethod
    def _addr(s):
        try: return str(ipaddress.ip_address(str(s).strip()))
        except ValueError: return None

    def client_id(self, scope, headers):
        peer = (scope.get("client") or ("unknown", 0))[0]
        ip = self._addr(peer)
        if self.ip_header and ip in self.trusted:
            # Trust boundary: the header is read ONLY from a trusted proxy peer, and ONLY when it carries exactly one address.
            # A comma list (X-Forwarded-For style) starts with client-supplied values, so it is ignored and the peer is used.
            raw = (headers.get(self.ip_header) or "").strip()
            fwd = self._addr(raw) if raw and "," not in raw else None
            if fwd: ip = fwd
        if ip is None: return "peer:" + str(peer)[:64]
        a = ipaddress.ip_address(ip)
        if a.version == 6 and not a.ipv4_mapped:
            return "ip6:" + str(ipaddress.ip_network(ip + "/64", strict=False))
        return "ip:" + (str(a.ipv4_mapped) if a.version == 6 else ip)

    # ---- counters
    def _slot(self, ident, row): return int.from_bytes(hashlib.blake2b(ident.encode(), digest_size=8, key=self._salts[row]).digest(), "big") % self.slots

    def _count(self, ident, now):
        w = int(now // self.window)
        return min((self._cnt[r][i] if self._win[r][i] == w else 0) for r, i in ((r, self._slot(ident, r)) for r in range(len(self._salts))))

    def blocked(self, client, key_id=None, now=None):
        """True when this unauthenticated request must be refused without further work."""
        now = self.clock() if now is None else now
        w = int(now // self.window)
        if self._gwin == w and self._gcnt >= self.global_limit: return True
        if self._count("c:" + client, now) >= self.per_client: return True
        if key_id and self._count("k:" + key_id, now) >= self.per_key: return True
        return False

    def record(self, client, key_id=None, now=None):
        now = self.clock() if now is None else now
        w = int(now // self.window)
        if self._gwin != w: self._gwin, self._gcnt = w, 0
        self._gcnt += 1
        for ident in (["c:" + client] + (["k:" + key_id] if key_id else [])):
            for r in range(len(self._salts)):
                i = self._slot(ident, r)
                c = self._cnt[r][i] if self._win[r][i] == w else 0
                self._win[r][i], self._cnt[r][i] = w, c + 1

    def stats(self, now=None):
        now = self.clock() if now is None else now
        return {"global_failures_this_window": self._gcnt if self._gwin == int(now // self.window) else 0,
                "per_client": self.per_client, "per_key": self.per_key, "global_limit": self.global_limit,
                "client_ip_header": self.ip_header or None}
