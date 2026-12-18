# Sandbox de código (em produção 12/12/2026, 24/24)
bubblewrap 0.9 + prlimit; /opt/aurora-sandbox/venv (numpy, sympy, pandas, scipy, matplotlib, openpyxl). POST /v1/aurora/code.
Testes: sem rede (URLError), segredos invisíveis (/etc/aurora, /root/.ssh, keys.json, /opt/aurora), sistema só leitura,
ciclo infinito parado pelo limite de CPU (exit 137), gráfico PNG devolvido. Utilizador nobody, sem capacidades.
