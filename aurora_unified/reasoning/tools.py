"""Specialised deterministic engines callable from a formulation (arm engine_tools). Each tool declares the dimension of
every argument and of its result; the checker verifies argument dimensions and evaluates the call itself (never the model).
Existing engines are reused unchanged (cp_engines.beam, cp_engines.medicoes); raiz and prestacao are new, closed-form."""
from fractions import Fraction
from decimal import Decimal, getcontext
from . import units as U

HINT = """Podes chamar estes motores determinísticos numa linha de cálculo (um por linha, argumentos = nomes já definidos):
   momento_viga(vao, q)            # vão em m, carga uniforme em kN/m -> momento máximo em kN·m (viga simplesmente apoiada)
   area_paredes(c, l, pe_direito)  # m, m, m -> área bruta das 4 paredes em m² (sem vãos)
   raiz(x)                         # raiz quadrada (x com expoentes pares)
   prestacao(capital, taxa, n)     # €, taxa por período em %, n.º de períodos -> prestação constante em €"""


def _q(x, nd=9): return Fraction(round(Decimal(str(x)), nd))


def _momento(vao, q):
    from cp_engines import beam
    return _q(beam.simply_supported(float(vao), float(q))["M_max_kNm"])


def _paredes(c, l, h):
    from cp_engines import medicoes
    return _q(medicoes.paredes_compartimento(float(c), float(l), float(h))["area_bruta_m2"])


def _raiz(x):
    if x < 0: raise ValueError("raiz de negativo")
    getcontext().prec = 30
    return _q(Decimal(x.numerator).sqrt() / Decimal(x.denominator).sqrt(), 12)


def _prestacao(c, taxa, n):
    i = taxa / 100
    if n.denominator != 1 or not 0 < n <= 1200: raise ValueError("n inválido")
    return c / n if i == 0 else c * i / (1 - (1 + i) ** -int(n))


# name -> (fn, [arg dims], result dims or callable(arg dims))
TOOLS = {
    "momento_viga": (_momento, [U.parse("m"), U.parse("kN/m")], U.parse("kN·m")),
    "area_paredes": (_paredes, [U.parse("m")] * 3, U.parse("m²")),
    "raiz": (_raiz, [None], lambda d: {k: v // 2 for k, v in d[0].items()} if all(v % 2 == 0 for v in d[0].values()) else None),
    "prestacao": (_prestacao, [U.parse("€"), U.parse("%"), {}], U.parse("€")),
}
