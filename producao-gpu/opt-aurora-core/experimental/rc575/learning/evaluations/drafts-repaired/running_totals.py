def running_totals(values):
    if not values:
        return []
    result = [values[0]]
    for value in values[1:]:
        result.append(result[-1] + value)
    return result
