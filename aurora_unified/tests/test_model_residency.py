"""Model residency planner (server/model_residency.py): pure decisions, no GPU. VRAM numbers here are TEST VALUES, not claims."""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from server import model_residency as M  # noqa: E402

D24 = M.Device("gpu0", 24000, reserve_mb=1000)
D12 = M.Device("gpu1", 12000, reserve_mb=1000)


class Planner(unittest.TestCase):
    def test_already_resident_and_simple_fit(self):
        res = [M.Resident("fast", "gpu0", 3000, 1.0)]
        self.assertEqual(M.plan("fast", 3000, [D24], res).reason, "already resident")
        p = M.plan("pro", 6000, [D24], res); self.assertTrue(p.ok); self.assertEqual((p.device, p.evict, p.load), ("gpu0", [], True))

    def test_never_split_across_devices(self):
        p = M.plan("big", 30000, [D24, D12], [])           # 36 GB in total, but no single device holds 30 GB
        self.assertFalse(p.ok); self.assertIn("single device", p.reason)

    def test_evicts_least_recently_used_idle_only(self):
        res = [M.Resident("a", "gpu0", 8000, 1.0), M.Resident("b", "gpu0", 8000, 2.0), M.Resident("c", "gpu0", 6000, 3.0)]
        p = M.plan("new", 8000, [D24], res)                # free = 24000-1000-22000 = 1000 -> needs one eviction
        self.assertEqual(p.evict, [("a", "gpu0")])
        res[0].in_flight = 1                                # a is busy: b goes instead
        self.assertEqual(M.plan("new", 8000, [D24], res).evict, [("b", "gpu0")])
        res[1].pinned = True; res[2].in_flight = 1          # nothing evictable
        self.assertFalse(M.plan("new", 8000, [D24], res).ok)

    def test_prefers_device_with_fewest_evictions(self):
        res = [M.Resident("x", "gpu0", 20000, 1.0)]
        p = M.plan("mid", 9000, [D24, D12], res)            # gpu1 is empty and fits: no eviction on gpu0
        self.assertEqual((p.device, p.evict), ("gpu1", []))

    def test_unknown_need_is_refused_and_inputs_untouched(self):
        res = [M.Resident("a", "gpu0", 8000, 1.0)]
        for need in (None, 0, -5, True, 3.5): self.assertFalse(M.plan("m", need, [D24], res).ok)
        before = [(r.alias, r.device, r.vram_mb, r.last_used) for r in res]
        M.plan("z", 20000, [D24], res)
        self.assertEqual(before, [(r.alias, r.device, r.vram_mb, r.last_used) for r in res])

    def test_apply(self):
        res = [M.Resident("a", "gpu0", 8000, 1.0), M.Resident("b", "gpu0", 14000, 2.0)]
        p = M.plan("n", 9000, [D24], res); new = M.apply(p, 9000, res, now=5.0)
        self.assertEqual(sorted((r.alias, r.device) for r in new), [("b", "gpu0"), ("n", "gpu0")])
        self.assertLessEqual(sum(r.vram_mb for r in new), D24.vram_mb - D24.reserve_mb)
        touched = M.apply(M.plan("b", 14000, [D24], new), 14000, new, now=9.0)
        self.assertEqual([r.last_used for r in touched if r.alias == "b"], [9.0])

    def test_invariant_random_sequences(self):
        import random
        rnd = random.Random(7); devs = [D24, D12]; res = []; sizes = {"m%d" % i: rnd.choice([2000, 4000, 7000, 10000]) for i in range(12)}
        for t in range(500):
            a = rnd.choice(list(sizes)); p = M.plan(a, sizes[a], devs, res)
            if p.ok: res = M.apply(p, sizes[a], res, now=float(t))
            for d in devs: self.assertLessEqual(sum(r.vram_mb for r in res if r.device == d.id), d.vram_mb - d.reserve_mb)
            self.assertEqual(len({r.alias for r in res}), len(res))     # a model is resident at most once


if __name__ == "__main__":
    unittest.main()
