"""Benchmark protocol v1: prompts, answer extraction and grading. FROZEN before any result was seen (2026-12-09).
Any change to a template, a limit or an extraction rule must bump PROTOCOL and invalidates comparisons with older runs.

Generation settings for every suite: temperature 0, seed 0, one sample (pass@1 for code), no system prompt, no few-shot.
An answer that cannot be extracted counts as wrong AND is reported separately as `unparseable`.
"""
import re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "aurora_unified"))
import exactmath  # noqa: E402

PROTOCOL = "general-v4"   # v4: gsm8k_exact accepts an unfenced reply that parses whole under exactmath (see BENCH_PROTOCOL_CHANGES.md)
# v3 (2026-12-09, after the pilot): unfenced code is accepted for the code suites
# PROTOCOL history: v2 (2026-12-09): HumanEval keeps the prompt's helpers when the model returns the whole function
GEN = {"temperature": 0, "seed": 0}
MAX_TOKENS = {"gsm8k": 512, "gsm8k_exact": 384, "arc_challenge": 16, "mmlu": 16, "humaneval": 768, "mbpp": 768}
LETTERS = "ABCDEFGH"

MC_TEMPLATE = ("Answer the following multiple-choice question. Reply with only the letter of the correct option.\n\n"
               "Question: {question}\n{options}\n\nAnswer:")
GSM_TEMPLATE = ("Solve the following math problem. Reason step by step briefly, then write the final answer on the last line "
                "in the form 'Answer: <number>'.\n\nProblem: {question}")
# Suite gsm8k_exact (added 2026-12-09, frozen before any run): same GSM8K items; the model writes an arithmetic program and
# aurora_unified/exactmath.py evaluates it exactly. Measures "model formulates, Aurora computes" against plain chain of thought.
EXACT_TEMPLATE = ("Solve the following math problem by writing a short program. Use only numbers, variable names, the operators "
                  "+ - * / // % ** and parentheses, and the functions round, min, max, abs, floor, ceil. One assignment per line, "
                  "with descriptive variable names. Assign the final numeric result to a variable named answer. Return only the "
                  "program in a single ```python code block.\n\nProblem: {question}")
DATA_OF = {"gsm8k_exact": "gsm8k"}       # suites that reuse another suite's items
HE_TEMPLATE = ("Complete the following Python function. Return the complete function, including the signature, in a single "
               "```python code block, with no explanation.\n\n```python\n{prompt}```")
MBPP_TEMPLATE = ("Write a Python function for the following task.\n\nTask: {prompt}\n\nYour code must pass this test:\n{test}\n\n"
                 "Return only the code in a single ```python code block, with no explanation.")


def prompt(suite, it):
    if suite in ("mmlu", "arc_challenge"):
        opts = "\n".join("%s. %s" % (LETTERS[i], c) for i, c in enumerate(it["choices"]))
        return MC_TEMPLATE.format(question=it["question"].strip(), options=opts)
    if suite == "gsm8k": return GSM_TEMPLATE.format(question=it["question"].strip())
    if suite == "gsm8k_exact": return EXACT_TEMPLATE.format(question=it["question"].strip())
    if suite == "humaneval": return HE_TEMPLATE.format(prompt=it["prompt"])
    if suite == "mbpp": return MBPP_TEMPLATE.format(prompt=it["prompt"].strip(), test=it["test_list"][0])
    raise KeyError(suite)


# ---- extraction --------------------------------------------------------------------------------------------------------
def extract_choice(text, n_choices):
    """First standalone option letter. Accepts 'B', 'B.', '(B)', 'Answer: B', 'The answer is B'. None if absent."""
    valid = LETTERS[:n_choices]
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    m = re.search(r"(?:answer|option)\s*(?:is|:)?\s*\(?([%s])\)?(?![A-Za-z])" % valid, t, re.I)
    if m: return m.group(1).upper()
    m = re.search(r"(?<![A-Za-z])\(?([%s])\)?(?![A-Za-z])" % valid, t)
    return m.group(1) if m else None


_NUM = r"-?\$?\s*\d[\d,]*(?:\.\d+)?"


def _num(s):
    s = s.replace("$", "").replace(",", "").strip().rstrip(".")
    try: v = float(s)
    except ValueError: return None
    return int(v) if v == int(v) else v


def extract_number(text):
    """The number after the LAST 'Answer:'; if there is none, None (the template asks for that line explicitly)."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    hits = re.findall(r"answer\s*[:=]\s*\**\s*(%s)" % _NUM, t, re.I)
    return _num(hits[-1]) if hits else None


_CODE_START = re.compile(r"^(?:def |class |import |from \S+ import |@)", re.M)


def extract_code(text):
    """Contents of the first ```python (or bare ```) block. v3: when there is NO fence at all and the reply starts with
    Python code (def/class/import/from/@ at the start of the first non-empty line), the whole reply is the code; any
    other unfenced reply stays None. A leading empty <think></think> block is ignored."""
    text = re.sub(r"^\s*<think>\s*</think>\s*", "", text or "")
    m = re.search(r"```(?:python|py)?[ \t]*\n(.*?)```", text, re.S)
    if m: return m.group(1)
    m = re.search(r"```(?:python|py)?[ \t]*\n(.*)$", text, re.S)    # unterminated block (hit max_tokens)
    if m: return m.group(1)
    if "```" not in text and _CODE_START.match(text.lstrip("\n")): return text.strip("\n") + "\n"
    return None


# ---- programs for the sandbox ------------------------------------------------------------------------------------------
def humaneval_program(it, code):
    """The prompt's preamble (imports and HELPER functions defined before the target) is always kept.
    Whole function returned -> preamble + the model's code; body only -> the full prompt + the body.
    v1 dropped the helpers in the first case (HumanEval/10, /32, /38, /50 define helpers): fixed in v2."""
    m = re.search(r"^def\s+%s\s*\(" % re.escape(it["entry_point"]), it["prompt"], re.M)
    preamble = it["prompt"][:m.start()] if m else it["prompt"]
    if re.search(r"^\s*def\s+%s\s*\(" % re.escape(it["entry_point"]), code, re.M): body = preamble + "\n" + code
    else: body = it["prompt"] + code
    return "%s\n\n%s\n\ncheck(%s)\n" % (body, it["test"], it["entry_point"])


def mbpp_program(it, code):
    return "%s\n%s\n\n%s\n" % ("\n".join(it["test_imports"]), code, "\n".join(it["test_list"]))


def grade(suite, it, text, sandbox_run=None):
    """Returns {correct: bool, parsed: bool, extracted, detail}."""
    if suite in ("mmlu", "arc_challenge"):
        x = extract_choice(text, len(it["choices"]))
        return {"correct": x == it["answer"], "parsed": x is not None, "extracted": x}
    if suite == "gsm8k":
        x = extract_number(text); gold = _num(it["answer"])
        return {"correct": x is not None and gold is not None and abs(x - gold) < 1e-6, "parsed": x is not None, "extracted": x}
    if suite == "gsm8k_exact":
        code = extract_code(text); gold = _num(it["answer"])
        if code is None and "```" not in (text or ""):          # v4: an unfenced reply counts only if it parses WHOLE as a program
            bare = re.sub(r"^\s*<think>\s*</think>\s*", "", text or "").strip()
            try: exactmath.evaluate(bare); code = bare
            except exactmath.ExactError: pass
        if code is None: return {"correct": False, "parsed": False, "extracted": None}
        try: v, _ = exactmath.evaluate(code)
        except exactmath.ExactError as e: return {"correct": False, "parsed": False, "extracted": None, "detail": {"exact_error": str(e)[:120]}}
        return {"correct": gold is not None and v == gold, "parsed": True, "extracted": exactmath.to_text(v)}
    if suite in ("humaneval", "mbpp"):
        code = extract_code(text)
        if code is None: return {"correct": False, "parsed": False, "extracted": None}
        prog = humaneval_program(it, code) if suite == "humaneval" else mbpp_program(it, code)
        r = sandbox_run(prog, timeout=10)
        return {"correct": r["status"] == "ok", "parsed": True, "extracted": None,
                "detail": {"status": r["status"], "stderr_tail": r["stderr"][-400:], "seconds": r["seconds"]}}
    raise KeyError(suite)
