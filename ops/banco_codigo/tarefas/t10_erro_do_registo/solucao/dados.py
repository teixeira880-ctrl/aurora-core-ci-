def _plano(v):
    while isinstance(v, (list, tuple)) and len(v) == 1 and isinstance(v[0], (list, tuple)):
        v = v[0]
    return [int(x) for x in v]


def preparar(exemplo):
    ids = _plano(exemplo["input_ids"])
    am = exemplo.get("attention_mask"); lb = exemplo.get("labels")
    return {"input_ids": ids, "attention_mask": _plano(am) if am is not None else [1] * len(ids),
            "labels": _plano(lb) if lb is not None else list(ids)}
