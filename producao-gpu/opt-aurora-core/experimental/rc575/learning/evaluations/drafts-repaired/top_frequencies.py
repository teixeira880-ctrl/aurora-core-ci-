import collections


def top_frequencies(words, limit):
    if limit <= 0:
        return []
    word_counts = collections.Counter(words)
    return sorted(word_counts.most_common(limit), key=lambda x: (-x[1], x[0]))
