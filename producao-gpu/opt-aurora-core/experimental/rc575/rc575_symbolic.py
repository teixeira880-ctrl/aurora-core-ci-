"""Symbolic candidates for functions with declared equivalent input representations."""
import ast
from enum import Enum


class InputRepresentation(Enum):
    FINITE_SEQUENCE = "finite_sequence"
    FINITE_PAIR_SEQUENCE = "finite_pair_sequence"


def normalize_indexed_input(source, entry, representation):
    """Adapt finite inputs for a draft that indexes or sorts its input.

    Pair normalization is only valid when the contract declares that unpackable
    pairs can be represented as tuples. The caller must validate the candidate.
    """
    if not isinstance(representation, InputRepresentation):
        raise ValueError("input representation must be declared explicitly")
    tree = ast.parse(source)
    functions = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name == entry]
    if len(functions) != 1:
        return None
    function = functions[0]
    positional = function.args.posonlyargs + function.args.args
    if not positional:
        return None
    name = positional[0].arg
    # Match the operations for which a representation change can help.
    uses_sequence = any(
        isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
        and node.value.id == name
        or isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "sorted" and len(node.args) == 1
        and isinstance(node.args[0], ast.Name) and node.args[0].id == name
        for node in ast.walk(function)
    )
    if not uses_sequence:
        return None
    expression = (f"[(*item,) for item in {name}]"
                  if representation is InputRepresentation.FINITE_PAIR_SEQUENCE
                  else f"[*{name}]")
    index = int(ast.get_docstring(function) is not None)
    function.body.insert(index, ast.parse(f"{name} = {expression}").body[0])
    return ast.unparse(tree) + "\n"

def promote_global_uniqueness(source, entry):
    """Replace a consecutive-duplicate filter with a hashable global filter.

    Only match a pure loop that initializes, appends to and returns one list.
    The input contract must require global first-occurrence order.
    """
    tree = ast.parse(source)
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef) or function.name != entry:
            continue
        index = int(ast.get_docstring(function) is not None)
        body = function.body[index:]
        if len(body) != 3 or not isinstance(body[1], ast.For):
            continue
        positional = function.args.posonlyargs + function.args.args
        if not positional or not isinstance(body[1].target, ast.Name):
            continue
        assignment = body[0]
        if not isinstance(assignment, ast.Assign) or len(assignment.targets) != 1:
            continue
        target = assignment.targets[0]
        if not isinstance(target, ast.Name):
            continue
        result, item, source_name = target.id, body[1].target.id, positional[0].arg
        if len({result, item, source_name}) != 3:
            continue
        pattern = ast.parse(
            f"{result} = []\nfor {item} in {source_name}:\n"
            f"    if not {result} or {result}[-1] != {item}:\n"
            f"        {result}.append({item})\nreturn {result}"
        )
        if [ast.dump(node) for node in body] != [ast.dump(node) for node in pattern.body]:
            continue
        seen = "_aurora_seen"
        occupied = {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
        occupied |= {node.arg for node in ast.walk(function) if isinstance(node, ast.arg)}
        while seen in occupied:
            seen += "_"
        function.body[index:] = ast.parse(
            f"{result} = []\n{seen} = set()\nfor {item} in {source_name}:\n"
            f"    if {item} not in {seen}:\n"
            f"        {seen}.add({item})\n        {result}.append({item})\nreturn {result}"
        ).body
        return ast.unparse(tree) + "\n"
    return None
