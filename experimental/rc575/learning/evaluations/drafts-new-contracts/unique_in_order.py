from typing import Iterable, Any

def unique_in_order(values: Iterable[Any]) -> list:
    result = []
    for value in values:
        if not result or result[-1] != value:
            result.append(value)
    return result
