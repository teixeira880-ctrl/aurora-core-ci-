"""Generate the agent evaluation task set (pt-PT, multi-step arithmetic word problems) with exact oracles.

Written by the executor, not a public dataset: the set measures whether the agent (model + exact tool) beats the plain model
on multi-step exact arithmetic, nothing broader. Fixed seed; oracles are Fractions computed here, independently of exactmath
and of the construction engines. Split: even index -> calib, odd -> heldout. Regenerating must give the same file (sha recorded
in PROTOCOL.md).

Usage: make_tasks.py OUT.jsonl
"""
import json, random, sys
from fractions import Fraction as F

SEED, N = 20261209, 60


def fmt(x):
    return str(x) if not isinstance(x, F) else (str(x.numerator) if x.denominator == 1 else "%s/%s" % (x.numerator, x.denominator))


def t_paint(r):
    c, l, h = r.randint(3, 9), r.randint(3, 7), F(r.choice([250, 260, 270, 280]), 100)
    portas, janelas = r.randint(1, 2), r.randint(1, 3)
    area = 2 * (c + l) * h - portas * F(18, 10) - janelas * F(15, 10)
    demaos, rend = 2, 10
    litros = area * demaos / rend
    q = ("Uma sala tem %d m por %d m e pé-direito de %s m. Tem %d porta(s) de 1,8 m² e %d janela(s) de 1,5 m². "
         "Quantos litros de tinta são precisos para %d demãos nas paredes (sem teto), com rendimento de %d m²/L?") % (
        c, l, str(float(h)).replace(".", ","), portas, janelas, demaos, rend)
    return q, litros


def t_concrete(r):
    n, c, l, e = r.randint(2, 6), F(r.randint(20, 60), 10), F(r.randint(20, 50), 10), r.choice([15, 20, 25])
    preco = r.choice([95, 105, 110, 120])
    vol = n * c * l * F(e, 100)
    q = ("Vou betonar %d sapatas iguais de %s m × %s m com %d cm de espessura. O betão custa %d € por m³. "
         "Quanto custa o betão, em euros?") % (n, str(float(c)).replace(".", ","), str(float(l)).replace(".", ","), e, preco)
    return q, vol * preco


def t_discount(r):
    p, d1, d2, iva = r.randint(120, 900), r.choice([10, 15, 20, 25]), r.choice([5, 10]), 23
    v = F(p) * (100 - d1) / 100 * (100 - d2) / 100 * (100 + iva) / 100
    q = ("Um equipamento custa %d € sem IVA. Tem um desconto de %d %% e, sobre o valor já descontado, mais %d %%. "
         "Depois acresce IVA de %d %%. Qual é o preço final em euros?") % (p, d1, d2, iva)
    return q, v


def t_mix(r):
    a, b = r.randint(2, 9), r.randint(2, 9)
    ca, cb = r.choice([12, 18, 24, 30]), r.choice([40, 50, 60])
    v = F(a * ca + b * cb, a + b)
    q = ("Misturo %d litros de uma solução a %d %% com %d litros de outra a %d %%. "
         "Qual é a concentração final, em %%?") % (a, ca, b, cb)
    return q, v


def t_rate(r):
    h1, h2, _ = r.randint(3, 8), r.randint(4, 10), r.randint(60, 240)   # third draw kept so the seed stream is unchanged
    v = F(1) / (F(1, h1) + F(1, h2))
    q = ("O pedreiro A assenta uma parede sozinho em %d horas; o pedreiro B em %d horas. "
         "Trabalhando os dois em simultâneo, quantas horas levam?") % (h1, h2)
    return q, v


TEMPLATES = [t_paint, t_concrete, t_discount, t_mix, t_rate]


def main(out):
    r = random.Random(SEED); rows = []
    for i in range(N):
        q, ans = TEMPLATES[i % len(TEMPLATES)](r)
        rows.append({"id": "ag-%03d" % i, "split": "calib" if i % 2 == 0 else "heldout", "template": TEMPLATES[i % len(TEMPLATES)].__name__,
                     "question": q + " Responde com o valor numérico final.", "answer_exact": fmt(F(ans)), "answer_float": float(ans)})
    with open(out, "w", encoding="utf-8") as fh:
        for row in rows: fh.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
