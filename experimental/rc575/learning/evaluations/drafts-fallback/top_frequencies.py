from collections import Counter

def top_frequencies(words, limit):
    if limit <= 0:
        return []
    
    counter = Counter(words)
    result = counter.most_common()
    
    # Sort by descending count, then lexicographic word ascending
    # Note: Counter.most_common() already sorts by count descending, then by first occurrence
    # But we need to ensure lexicographic order for ties in count
    # So we explicitly sort by count (descending), then by word (ascending)
    sorted_result = sorted(result, key=lambda x: (-x[1], x[0]))
    
    return sorted_result[:limit]
