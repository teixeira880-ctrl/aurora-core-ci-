import argparse
import ast
import hashlib
import json
from pathlib import Path

from generate_lending_project import MODEL, generate_plain

PRIMITIVES = """def valid_label(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 40
"""
CHECKOUT = """Write only checkout(state, action) in Python. Add 'from primitives import valid_label'.
Require the exact keys op, id, sku, borrower. Use valid_label for id, sku and borrower.
Bad schema or label returns 400. Unknown sku returns 404. Duplicate loan id returns 409.
State has items (sku to total integer capacity) and loans (id to loan dictionaries).
An active loan has sku and borrower. If active count for this sku equals capacity, return 409.
For every error return original state and an error dict. Return a 3-tuple in every path.
On success create a copy of loans and insert exactly the requested loan. Return 201, new state
with ORIGINAL items and copied loans, and {'loan': inserted_loan}. Never mutate the input state."""
RETURN = """Write only return_item(state, action) in Python. Add 'from primitives import valid_label'.
Require exact keys op and id and validate id using valid_label. On invalid input return
400, original state, and an error dict. If requested id is not in state['loans'], return
404, original state, and an error dict. On success copy loans, remove this id from the
copy, and return 200, new state with ORIGINAL items and copied loans, and {'returned': id}.
Every return path must be a tuple. Never mutate the input state or change catalog items."""


class StandardErrorEnvelope(ast.NodeTransformer):
    def visit_Dict(self, node):
        self.generic_visit(node)
        for index, key in enumerate(node.keys):
            if isinstance(key, ast.Constant) and key.value == "data":
                value = node.values[index]
                if isinstance(value, ast.JoinedStr) or (
                    isinstance(value, ast.Constant) and isinstance(value.value, str)
                ):
                    node.values[index] = ast.Dict(keys=[ast.Constant("error")], values=[value])
        return node


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("original_app", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir()
    tree = StandardErrorEnvelope().visit(ast.parse(args.original_app.read_text(encoding="utf-8")))
    modules = {
        "primitives": PRIMITIVES,
        "policy": generate_plain(CHECKOUT, MODEL) + "\n" + generate_plain(RETURN, MODEL),
        "app": ast.unparse(ast.fix_missing_locations(tree)) + "\n",
    }
    hashes = {}
    for name, source in modules.items():
        raw = source.encode()
        (args.output / f"{name}.py").write_bytes(raw)
        hashes[name] = hashlib.sha256(raw).hexdigest()
    report = dict(model=MODEL, modules=hashes, source_roles={
        "primitives": "trusted validation helper", "policy": "focused model-generated code",
        "app": "initial model-generated facade with normalized error envelope",
    })
    (args.output / "generation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
