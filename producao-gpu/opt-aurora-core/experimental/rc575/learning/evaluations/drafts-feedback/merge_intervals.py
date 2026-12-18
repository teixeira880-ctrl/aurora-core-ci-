def merge_intervals(intervals):
    """
    Merge overlapping closed integer intervals.
    Returns a sorted list of tuples representing merged intervals.
    Does not mutate input.
    """
    if not intervals:
        return []

    # Convert input to a list of tuples, ensuring we don't mutate input
    interval_list = list(intervals)
    
    # Sort intervals by start point
    interval_list.sort(key=lambda x: x[0])
    
    merged = []
    current_start, current_end = interval_list[0]

    for start, end in interval_list[1:]:
        if start <= current_end:
            # Overlapping or adjacent: merge
            current_end = max(current_end, end)
        else:
            # No overlap: add current interval and start new one
            merged.append((current_start, current_end))
            current_start, current_end = start, end
    
    # Don't forget the last interval
    merged.append((current_start, current_end))
    
    return merged
