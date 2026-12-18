def group_ranges(values):
    """
    Given a sorted single-pass iterable of distinct integers, return a list of inclusive (start, end) tuples
    of consecutive runs.
    """
    if not values:
        return []

    result = []
    start = values[0]
    end = values[0]

    for val in values[1:]:
        if val == end + 1:
            end = val
        else:
            result.append((start, end))
            start = val
            end = val
    
    result.append((start, end))
    
    return result
