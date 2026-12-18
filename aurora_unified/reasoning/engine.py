"""Reasoning Engine driver (experimental, OFF). One formulation call; deterministic checks; at most one repair call with the
named failures; grounded abstention when the formulation still fails. No answer is produced by the model's own arithmetic."""
from fractions import Fraction
import exactmath
from . import formal

FORMULATE = """Vais FORMULAR o problema, não resolvê-lo de cabeça. O cálculo é feito por um verificador determinístico.

1. Escreve uma linha `PEDIDO: <o que é pedido> [<unidade>]`.
2. Escreve um bloco ```calc com uma atribuição por linha, no formato `nome = expressão  # unidade`:
   - primeiro os DADOS: cada número do enunciado numa linha, exatamente como aparece (podes converter unidades, por ex. 20 cm -> 0.20 # m);
   - um dado que não serve para a resposta leva `# <unidade> irrelevante`;
   - depois os CÁLCULOS, só com nomes já definidos, números, + - * / ** ( ) e round, min, max, abs, floor, ceil;
   - percentagens: escreve o dado em % (ex.: `iva = 23 # %`) e usa `iva/100` nos cálculos;
   - a última linha é `resposta = ...  # unidade pedida`.
3. Só se um valor INDISPENSÁVEL não estiver no enunciado (nem for um conhecimento comum, como 60 min numa hora), escreve, em vez do bloco, `SEM_DADOS: <o valor que falta>`.
Usa ponto decimal. Não escrevas o valor final; não escrevas mais nada depois do bloco.{tools}

PROBLEMA:
{question}"""

CHALLENGE = """Respondeste SEM_DADOS. O enunciado contém estes valores: {numbers}.
Se com eles (e conhecimentos comuns, como conversões de unidades) se consegue responder, escreve a formulação: `PEDIDO:` e um bloco ```calc.
Se mesmo assim falta um valor indispensável, responde só `SEM_DADOS: <o valor que falta e porque é indispensável>`."""

REPAIR = """A tua formulação falhou nestas verificações determinísticas:
{failures}

Corrige a formulação (ou, se faltar um dado indispensável, responde `SEM_DADOS: <o que falta>`). Mesmo formato: `PEDIDO:` e um único bloco ```calc."""


def _fmt(v):
    return exactmath.to_text(v) if isinstance(v, Fraction) else str(v)


async def solve(question, model_call, max_tokens=900, tools=None):
    """model_call(messages, max_tokens) -> (text, usage). Returns a record; record['reply'] ends with one RESPOSTA line."""
    hint = ("\n" + tools.HINT) if tools else ""
    msgs = [{"role": "user", "content": FORMULATE.format(question=question.strip(), tools=hint)}]
    turns, usage = [], {"prompt_tokens": 0, "completion_tokens": 0}
    res = None
    for attempt in range(2):
        text, u = await model_call(msgs, max_tokens)
        for k in usage: usage[k] += int((u or {}).get(k, 0) or 0)
        turns.append(text)
        res = formal.check(question, text, tools=tools)
        if attempt == 0: first_kind = res["kind"]
        if res["passed"]: break
        if attempt == 0:
            if res["kind"] == "abstain":       # validation of the assumption "data is missing": challenged once with the question's numbers
                nums = sorted(formal.question_numbers(question))
                follow = CHALLENGE.format(numbers=", ".join(exactmath.to_text(n) for n in nums) or "nenhum")
            else:
                fl = formal.failures(res) if res["kind"] == "formal" else ["não há bloco ```calc nem linha SEM_DADOS"]
                follow = REPAIR.format(failures="\n".join("- " + f for f in fl[:12]))
            msgs += [{"role": "assistant", "content": text}, {"role": "user", "content": follow}]
    rec = {"turns": turns, "calls": len(turns), "usage": usage, "kind": res["kind"], "passed": res["passed"],
           "checks": res["checks"], "missing": res.get("missing", ""), "repaired": len(turns) > 1, "first_kind": first_kind,
           "value": _fmt(res["value"]) if res["value"] is not None else None, "asked_unit": res.get("asked_unit")}
    if res["kind"] == "formal" and res["passed"] and res["value"] is not None:
        rec["decision"] = "answer"; rec["reply"] = "RESPOSTA: %s" % rec["value"]
    elif res["kind"] == "abstain":
        rec["decision"] = "abstain_model"; rec["reply"] = "Falta: %s\nRESPOSTA: SEM_DADOS" % rec["missing"]
    else:
        rec["decision"] = "abstain_checks"
        rec["reply"] = "Formulação não verificada (%s).\nRESPOSTA: SEM_DADOS" % "; ".join(formal.failures(res)[:3]) if res["kind"] == "formal" \
            else "Sem formulação legível.\nRESPOSTA: SEM_DADOS"
    return rec
