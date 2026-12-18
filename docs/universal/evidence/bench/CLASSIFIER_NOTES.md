# Router classifier: measurements and how blind they are

| Version | pt-PT set (64, written before v2) | GSM8K→math | HumanEval→code | MBPP→code | MMLU→knowledge | ARC→knowledge |
|---|---|---|---|---|---|---|
| v1 (rules written before any result) | 55/64 | 0.813 | 1.000 | 1.000 | 0.853 | 0.910 |
| v2.1 | 61/64 | 0.836 | 1.000 | 1.000 | 0.860 | 0.939 |

Blindness:
- **v1 → v2:** follows the review's principle that code needs syntax, a language/tool name or a developer term, and that prose words no longer decide alone. Per-item errors were not inspected. The aggregate v1 counts above had been seen.
- **v2 → v2.1:** added the rule "request verb + code artifact" and the `assert` lines, after v2 dropped MBPP to 0.362 (an aggregate count, all items, held-out included). On MBPP the held-out router evaluation is therefore **not blind** for the classifier.
- **pt-PT set:** written by the same executor that writes the rules. It has false friends ("código postal", "programa de televisão", "classe energética", "a função do pilar"). It is an author-written check, not an independent benchmark.
- **MMLU labels:** "knowledge" is a format label. Many MMLU subjects are mathematics, so "math" there is often the sensible category.
