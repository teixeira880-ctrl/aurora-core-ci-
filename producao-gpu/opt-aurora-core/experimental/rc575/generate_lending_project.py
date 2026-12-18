import argparse
import ast
import hashlib
import json
from pathlib import Path

from rc575_generate import generate, request_text

MODEL = "qwen3:4b-instruct-2507-q4_K_M"
PROMPTS = {
    "policy": """Write the Python module policy for a local equipment lending app.
Implement checkout(state, action) and return_item(state, action).
State contains exactly 'items' (mapping catalog SKU to integer total capacity) and 'loans'
(mapping loan ID to {'sku': str, 'borrower': str}). The host validated these shapes.
Return (HTTP integer status, resulting state, data dict). Do not use files, network or time.
On checkout the required action keys are op, id, sku, borrower. Each field except op
must be a nonempty string of at most 40 chars. Missing, invalid or unexpected keys: 400.
Unknown SKU: 404. Existing loan id or no unit available: 409. The availability for a SKU
is total capacity minus the number of active loans for that SKU.
On success checkout adds one loan and returns 201 and {'loan': {'sku': sku, 'borrower': borrower}}.
On return required keys are op and id; missing, invalid or extra keys: 400. Unknown id: 404.
On success return removes that loan and returns 200 with {'returned': id}.
On errors leave the state unchanged and return a data dict with an 'error' string.
Copy the affected state dictionaries rather than mutating the caller's state.""",
    "app": """Write the Python module app. It is the pure business endpoint for a local
equipment lending app, with no files, network or time. It must import checkout and
return_item from a sibling module named policy. Implement handle(state, action).
Both functions take state and action and return a tuple (integer status, resulting
state dict, response data dict). The state contains items and loans dictionaries.
Delegate action op 'checkout' to checkout and op 'return' to return_item. Reject
unknown or missing operation with status 400, unchanged state and an error string in
the data dictionary. Return exactly a dictionary with keys 'status', 'state' and
'data'. The action argument is a dictionary supplied by the host.""",
}


DIAGNOSTICS = {
    "policy": (
        "Previous failure categories: unexpected action keys were accepted, uniqueness was not "
        "checked before inserting, and mutable catalog capacity was confused with computed "
        "availability. Treat CATALOG in state['items'] as immutable configured totals. It is "
        "never increased or decreased. Treat available units as a derived value. A successful "
        "action returns unchanged items and a separate copied loans dictionary. Validate exact "
        "sets of keys and reject whitespace-only labels. For return read the loan before changing "
        "the copy of loans. Use HTTP statuses for the given contract."
    ),
    "app": (
        "Previous observed failure: error data was a string rather than a JSON object. "
        "All return paths must contain a dict in the data field. Unpack responses from the "
        "sibling module and preserve the returned status, state and data objects."
    ),
}

FOCUSED_POLICY = (
    "Implement only checkout(state, action). "
    "Action requires exactly op, id, sku, borrower. id, sku and borrower must be strings "
    "of length 1 through 40 with at least one non-whitespace character. "
    "Return (status, state dict, data dict). Invalid action: 400. "
    "State is {'items': dict of SKU to immutable total capacity, 'loans': dict of "
    "loan ID to {'sku': str, 'borrower': str}}. Unknown SKU: 404. Duplicate loan ID "
    "or existing count for the SKU already equal to total capacity: 409. Errors "
    "return original state and {'error': message}. For success copy loans, insert "
    "one loan, and return a NEW state dictionary with ORIGINAL items and copied loans. "
    "Return status 201 and {'loan': inserted_loan}. Do not edit the items dictionary.",
    "Implement only return_item(state, action). Require exactly the keys op and id. "
    "The loan ID must be a non-whitespace string at most 40 characters. Return 400 "
    "when invalid and 404 when id absent from state['loans']. Errors return the original "
    "state and {'error': message}. For success COPY the loans dictionary, delete only "
    "the requested ID from the copy and return 200, a new state dict retaining the "
    "original state['items'] unchanged and using the copied loans, and {'returned': id}. "
    "Each path returns a tuple (status, state dict, data dict).",
)

def generate_plain(task, model):
    response = request_text({
        "model": model, "stream": False,
        "system": "Write only the requested standalone Python source. Keep all return types explicit.",
        "prompt": task,
        "options": {"temperature": 0, "num_predict": 1280, "num_ctx": 4096},
    }, 90).strip()
    if response.startswith("```python\n") and response.endswith("\n```"):
        response = response[len("```python\n"):-len("\n```")]
    ast.parse(response)
    if not response or len(response.encode()) > 6000:
        raise ValueError("invalid plain source length")
    return response + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--repair", action="store_true")
    profiles.add_argument("--focused", action="store_true")
    parser.add_argument("--plain", action="store_true")
    args = parser.parse_args()
    args.folder.mkdir()
    report = {}
    draft = generate_plain if args.plain else generate
    model = "qwen2.5-coder:7b" if args.repair else MODEL
    for module, task in PROMPTS.items():
        if args.repair:
            task += "\n" + DIAGNOSTICS[module]
        if args.focused and module == "policy":
            source = "\n\n".join(draft(part, model=model) for part in FOCUSED_POLICY)
        else:
            if args.focused:
                task += "\n" + DIAGNOSTICS[module]
            source = draft(task, model=model)
        (args.folder / f"{module}.py").write_bytes(source.encode())
        report[module] = hashlib.sha256(source.encode()).hexdigest()
        print(module, report[module], flush=True)
    (args.folder / "generation.json").write_text(
        json.dumps({"model": model, "mode": "text" if args.plain else "json", "modules": report}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
