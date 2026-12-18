from collections import Counter

def top_frequencies(words, limit):
    if limit <= 0:
        return []
    word_counts = Counter(words)
    return word_counts.most_common(limit)
