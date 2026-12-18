import collections

def top_frequencies(words, limit):
    if limit <= 0:
        return []
    word_counts = collections.Counter(words)
    return word_counts.most_common(limit)
