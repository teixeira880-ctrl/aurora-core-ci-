"""VRAM SIZING ESTIMATES for self-hosted model candidates. EXPERIMENTAL, stdlib only, no network, no GPU.

Every number is a COMPUTED ESTIMATE from published metadata (safetensors file bytes at a pinned revision, config.json):
  weights  = bytes of the root *.safetensors files as published (measured from the hub listing, not inferred)
  kv(ctx)  = sum over attention layers of  kv_factor * kv_heads * head_dim * tokens * kv_bytes
             full layers: tokens = ctx;  sliding layers: tokens = min(ctx, window);
             linear / state-space layers: constant per-sequence state, NOT estimated here (listed);
             compressed or sparse attention (MLA, DSA, DeepSeek V4 style): NOT estimated (architecture-specific)
Not included and never assumed: activations, CUDA graphs, runtime workspace, fragmentation, tensor-parallel overheads.
So "headroom" = VRAM - weights - kv is an upper bound of what is left; a fit is only claimed with a declared
runtime_overhead_bytes (no default). No benchmark, no throughput, no quality claim comes from this module.
"""
from decimal import Decimal

GB = Decimal(10) ** 9
PROFILES_GB = (24, 48, 96, 141, 288)


class SizingError(ValueError):
    pass


def kv_bytes(spec, ctx, kv_bytes_per_elem=2):
    """spec: {"groups": [{"kind": full|sliding|linear|compressed, "layers", "kv_heads"?, "head_dim"?, "window"?, "kv_factor"?}]}
    -> {"bytes": int or None, "not_estimated": [...]}"""
    if not isinstance(ctx, int) or ctx <= 0: raise SizingError("ctx: positive int (tokens)")
    total, ne = 0, []
    for g in spec["groups"]:
        k = g["kind"]
        if k in ("linear", "compressed"):
            ne.append("%d %s layers" % (g["layers"], k)); continue
        if k not in ("full", "sliding"): raise SizingError("unknown layer kind %r" % k)
        tok = ctx if k == "full" else min(ctx, int(g["window"]))
        total += int(g.get("kv_factor", 2)) * g["layers"] * g["kv_heads"] * g["head_dim"] * tok * kv_bytes_per_elem
    if any(g["kind"] == "compressed" for g in spec["groups"]): return {"bytes": None, "not_estimated": ne}
    return {"bytes": total, "not_estimated": ne}


def plan(model, ctx, sequences=1, gpus=(1, 2, 4, 8), runtime_overhead_bytes=None, kv_bytes_per_elem=2):
    """model: {"id", "weights_bytes", "attention": spec}. Returns rows per (profile, n_gpus) with headroom; "fits" only
    when runtime_overhead_bytes is declared (otherwise "not_claimed")."""
    if not model.get("weights_bytes"): raise SizingError("weights_bytes (measured) required")
    kv = kv_bytes(model["attention"], ctx, kv_bytes_per_elem)
    kvb = None if kv["bytes"] is None else kv["bytes"] * int(sequences)
    rows = []
    for p in PROFILES_GB:
        for n in gpus:
            cap = int(p * GB) * n
            need = None if kvb is None else model["weights_bytes"] + kvb
            head = None if need is None else cap - need
            fits = "not_claimed" if runtime_overhead_bytes is None or need is None else (head - int(runtime_overhead_bytes) * n >= 0)
            w_only = cap - model["weights_bytes"] >= 0
            rows.append({"profile_gb": p, "gpus": n, "capacity_gb": _g(cap), "weights_fit_raw": w_only,
                         "need_gb": None if need is None else _g(need), "headroom_gb": None if head is None else _g(head), "fits": fits})
    return {"model": model["id"], "ctx": ctx, "sequences": sequences, "weights_gb": _g(model["weights_bytes"]),
            "kv_gb": None if kvb is None else _g(kvb), "kv_not_estimated": kv["not_estimated"], "rows": rows,
            "value_class": "estimated", "excludes": "activations, runtime workspace, fragmentation, parallelism overheads"}


def _g(b): return str((Decimal(b) / GB).quantize(Decimal("0.01")))
