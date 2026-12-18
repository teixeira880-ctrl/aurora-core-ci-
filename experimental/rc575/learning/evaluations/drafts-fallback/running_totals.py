def running_totals(values):
    """
    Return a list of cumulative sums for a single-pass iterable of integers.
    Empty input returns an empty list.
    Do not mutate the input.
    Process values in a single traversal.
    """
    if not values:
        return []
    
    total = 0
    result = []
    
    for value in values:
        total += value
        result.append(total)
    
    return result
