"""Statistical check of the failed-authentication limiter (authlimit.FailureLimiter), Linux/Windows, stdlib only.
Measures, over many fresh instances (each with new random salts):
  1. false blocks: an innocent client blocked after ANOTHER client reached its limit (the CI failure of run 47397867400);
  2. security: an attacker is always blocked after at most per_client failures, and a revoked key after at most per_key
     failures spread over 200 IPs, with 4000 other clients filling the tables (a sketch can over-count, never under-count).
  python limiter_collision_check.py [old_authlimit.py]   # optional path: measure a previous version for comparison
"""
import importlib.util, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "aurora_unified"))


def load(path=None):
    if not path:
        import authlimit
        return authlimit
    spec = importlib.util.spec_from_file_location("authlimit_cmp", path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def scope(ip): return {"client": (ip, 5555)}


def false_blocks(mod, n=200000):
    fb = 0
    for _ in range(n):
        l = mod.FailureLimiter(per_client=3, clock=lambda: 1000.0, ip_header="CF-Connecting-IP", trusted_proxies="127.0.0.1,::1")
        a = l.client_id(scope("127.0.0.1"), {"cf-connecting-ip": "198.51.100.7"}); b = l.client_id(scope("::1"), {"cf-connecting-ip": "203.0.113.9"})
        for _ in range(3): l.record(a)
        fb += l.blocked(b)
    return fb, n


def thresholds(mod, t=2000, fill=4000):
    late = keylate = 0; needed = []
    for _ in range(t):
        l = mod.FailureLimiter(per_client=30, per_key=30, global_limit=10**9, clock=lambda: 1000.0, ip_header="", trusted_proxies="127.0.0.1")
        for i in range(fill): l.record("ip:10.%d.%d.%d" % (i // 65536, (i // 256) % 256, i % 256))
        n = 0
        while not l.blocked("ip:192.0.2.1") and n < 100: l.record("ip:192.0.2.1", key_id="kx"); n += 1
        needed.append(n); late += n > 30
        m = 0
        while not l.blocked("ip:192.0.2.%d" % (2 + m % 200), key_id="ky") and m < 100: l.record("ip:192.0.2.%d" % (2 + m % 200), key_id="ky"); m += 1
        keylate += m > 30
    return {"attacker_not_blocked_at_limit": late, "revoked_key_not_blocked_at_limit": keylate, "instances": t,
            "min_failures_before_block": min(needed), "mean_failures_before_block": round(statistics.mean(needed), 2)}


if __name__ == "__main__":
    mod = load(sys.argv[1] if len(sys.argv) > 1 else None)
    fb, n = false_blocks(mod); th = thresholds(mod)
    print({"false_blocks_of_innocent_client": "%d/%d" % (fb, n), **th})
    sys.exit(1 if th["attacker_not_blocked_at_limit"] or th["revoked_key_not_blocked_at_limit"] else 0)
