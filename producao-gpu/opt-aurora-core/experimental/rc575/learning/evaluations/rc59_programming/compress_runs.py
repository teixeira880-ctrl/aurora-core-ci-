def compress_runs(events):
    result = []
    if not events:
        return result

    current_label = None
    current_count = 0

    for event in events:
        if event == current_label:
            current_count += 1
        else:
            if current_label is not None:
                result.append((current_label, current_count))
            current_label = event
            current_count = 1

    # Don't forget the last run
    if current_label is not None:
        result.append((current_label, current_count))

    return result
