"""Reviewed policy for the disposable lending benchmark."""
from primitives import valid_label


def checkout(state, action):
    if set(action) != {"op", "id", "sku", "borrower"} or action["op"] != "checkout":
        return 400, state, {"error": "invalid checkout fields"}
    identifier, sku, borrower = (action[key] for key in ("id", "sku", "borrower"))
    if not all(valid_label(value) for value in (identifier, sku, borrower)):
        return 400, state, {"error": "invalid checkout label"}
    items, loans = state["items"], state["loans"]
    if sku not in items:
        return 404, state, {"error": "unknown item"}
    occupied = sum(loan["sku"] == sku for loan in loans.values())
    if identifier in loans or occupied >= items[sku]:
        return 409, state, {"error": "loan already exists or item unavailable"}
    loan = {"sku": sku, "borrower": borrower}
    return 201, {"items": items, "loans": {**loans, identifier: loan}}, {"loan": loan}


def return_item(state, action):
    if set(action) != {"op", "id"} or action["op"] != "return" or not valid_label(action["id"]):
        return 400, state, {"error": "invalid return fields"}
    identifier = action["id"]
    if identifier not in state["loans"]:
        return 404, state, {"error": "loan not found"}
    loans_copy = state["loans"].copy()
    del loans_copy[identifier]
    return 200, {"items": state["items"], "loans": loans_copy}, {"returned": identifier}
