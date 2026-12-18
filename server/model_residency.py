"""Model residency planner: which models stay loaded on which GPU, and what to evict to admit a request (Stage C, PURE).

Builds on compute_resources (each device declares its VRAM; VRAM is never pooled). This module only DECIDES; it performs no
I/O. An executor (not part of this module) turns the plan into runtime calls, e.g. for Ollama: a request with keep_alive to
load, keep_alive=0 to unload. Nothing here is wired into the request path yet; needs review before it is (Core change).

Rules:
- A model fits on ONE device: need_mb + reserve_mb <= free VRAM on that device. Never split across devices.
- Pinned models are never evicted. Models with requests in flight are never evicted.
- To make room, evict least-recently-used idle models on the chosen device, fewest bytes first among equals; choose the
  device that needs the fewest evictions, then the least freed VRAM, then the device id (deterministic).
- If no device can host the model even after every allowed eviction, the plan is refused (the caller answers 503): no
  silent substitution of another model.
- VRAM figures come from the model card or a measurement (AURORA_GPU_REQUIREMENTS.md); the planner never guesses them.
"""
from dataclasses import dataclass, field


@dataclass
class Device:
    id: str
    vram_mb: int
    reserve_mb: int = 512                     # headroom for KV cache growth / fragmentation; measured per runtime later


@dataclass
class Resident:
    alias: str
    device: str
    vram_mb: int
    last_used: float
    in_flight: int = 0
    pinned: bool = False


@dataclass
class Plan:
    ok: bool
    alias: str
    device: str = None
    evict: list = field(default_factory=list)       # [(alias, device)]
    load: bool = False                              # False when already resident
    reason: str = ""


def _free(dev, residents):
    return dev.vram_mb - dev.reserve_mb - sum(r.vram_mb for r in residents if r.device == dev.id)


def plan(alias, need_mb, devices, residents):
    """Admission plan for one request to `alias` needing `need_mb` of VRAM. Pure: inputs are not modified."""
    if not isinstance(need_mb, int) or isinstance(need_mb, bool) or need_mb <= 0: return Plan(False, alias, reason="unknown VRAM need")
    here = [r for r in residents if r.alias == alias]
    if here: return Plan(True, alias, device=here[0].device, reason="already resident")
    best = None
    for dev in sorted(devices, key=lambda d: d.id):
        if need_mb + dev.reserve_mb > dev.vram_mb: continue                      # never fits on this device, even empty
        free = _free(dev, residents); evict = []
        if free < need_mb:
            idle = sorted((r for r in residents if r.device == dev.id and not r.pinned and r.in_flight == 0),
                          key=lambda r: (r.last_used, r.vram_mb, r.alias))
            for r in idle:
                evict.append(r); free += r.vram_mb
                if free >= need_mb: break
            if free < need_mb: continue
        score = (len(evict), sum(r.vram_mb for r in evict), dev.id)
        if best is None or score < best[0]: best = (score, dev, evict)
    if best is None: return Plan(False, alias, reason="no single device can host %d MB now (busy or pinned models, or too large)" % need_mb)
    _, dev, evict = best
    return Plan(True, alias, device=dev.id, evict=[(r.alias, r.device) for r in evict], load=True,
                reason="fits after %d eviction(s)" % len(evict) if evict else "fits")


def apply(p, need_mb, residents, now):
    """New resident list after executing plan `p` successfully (also pure)."""
    if not p.ok: return list(residents)
    gone = set(p.evict)
    out = [r for r in residents if (r.alias, r.device) not in gone]
    if p.load: out.append(Resident(p.alias, p.device, need_mb, now))
    else:
        out = [Resident(r.alias, r.device, r.vram_mb, now if r.alias == p.alias else r.last_used, r.in_flight, r.pinned) for r in out]
    return out
