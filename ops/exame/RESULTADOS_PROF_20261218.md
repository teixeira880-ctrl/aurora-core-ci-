# Aurora total (b7c6dd5) na GPU — 18/12/2026 00:00 Paris

Instalação: regressão 24/24; 16 em simultâneo 200×16 em 5,3 s; plantas Conflans p18 16/19, 0 errados (0/19 logo após o reinício foi transitório, repetido às 23:13 UTC);
120 ferramentas 13/24 (antes 15/24, mediana 1,6 s); testes do repositório na GPU 574, 5 falhas + 47 erros (a analisar: dependências do venv da GPU).

Banco profissional (ops/exame/banco_profissional.py, 38 perguntas, aurora-pro): 35/38
contabilidade 5/6 (usou «Patrimônio Líquido», termo do Brasil; em PT é Capital Próprio), direito 4/5 (férias 22 dias não apareceu), marketing 5/5,
indústria 4/5 (OEE), regulamentos 3/3, construção 2/2, programação 3/3, raciocínio 3/3, línguas 3/3, conversa 3/3.
aurora-4b: não exposto no gateway 8781 («Unknown model»); a medir pelo router.
Limite do banco: 600 tokens por resposta; as 3 falhas podem incluir respostas cortadas.

## Banco profissional alargado (112 perguntas, max_tokens 1500) — 18/12 00:26–00:42 Paris
Medido no Core (8781), SEM a camada profissional (o Core não passa pelo gateway): aurora-pro 105/112, 108/112, 107/112 (variação natural ±2).
aurora-4b (pelo router): 77/112 — contabilidade 10/19, direito 5/15, línguas 5/9: é aqui que o treino próprio tem de ganhar.
Erros que se repetem na aurora-pro: diz «Chamo-me Qwen»; capital social mínimo da SA «5.000 €» (é 50 000 €); coima RGPD; nº mínimo de acionistas.
Instalado no gateway (58fe071, regressão 24/24): camada profissional (identidade Aurora, PT-PT, legislação oficial quando a pergunta aponta para um diploma).
Base de legislação: + RGPD (EUR-Lex, 99 artigos). O DRE consolidado só devolve o texto a um navegador (aplicação OutSystems):
confirmado no Chrome — Código do Trabalho consolidado com 623 artigos (até à Lei 32/2025). Falta trazer esses textos para a GPU.
Exame pelo gateway (com a camada): a correr na GPU, /root/prof4_ultimo.log (1.ª tentativa deu 429 por limite da chave; repetido em série).

## 18/12 manhã
- Exame pelo gateway COM a camada profissional (23:49 UTC, chave temporária revogada): 105/112 — igual ao Core sem camada (105–108).
  Ganhou: identidade (conversa 9/9, já não diz Qwen). Perdeu/errou: IVA intermédio «9%» (é 13%), IVA Açores «18%» (é 16%), férias «20 dias» (são 22),
  período experimental de quadros superiores «90» (são 240), acionistas SA «3» (são 5), prazo RGPD «não encontrei nos excertos».
  Conclusão: sem os textos das leis na base, a camada não acrescenta acerto; a regra «diz o último valor que conheces» não chega.
- Ciclo noturno: correu às 01:04 UTC apesar do cancelamento (temporizador Persistent=true dispara o que perdeu ao reativar). VOLTA:
  nova 15/24 regressão, parse 79/120, factos 19 (atual 17/24*, 117/120, 35). Produção ficou 05807b19a3d7. Regressão 24/24 às 07:43 UTC.
- Ciclo do coordenador (claude/prompt-cycle-coordinator-total f25e796, aurora-4b vLLM 8799): equipa 0/3 validação e 0/3 reservados;
  abstenções (single, fora de âmbito, dados em falta, injeção) todas certas. O coordenador abstém-se sempre.
- Ollama: reinícios de 17/12 coincidem com sessões SSH root (chave aurora_gpu) vindas de 62.210.238.37 e 78.193.140.72.
- Leis DRE: só o CSC ficou em Transferências; o Chrome bloqueou as transferências seguintes (várias transferências automáticas do mesmo site).

## 18/12 09:10 — com as 12 leis do DRE na base (6459 artigos, regressão 24/24)
Exame pelo gateway: 109/112 (antes 105). Contabilidade 19/19, direito 12/15. A coima do RGPD estava certa («20 000 000 de euros ou 4 %»):
erro do corretor, corrigido (aceita «20 000 000») → 110/112 reais. Falhas reais: limite semanal (respondeu com o artigo mas sem o número),
acionistas mínimos da SA «2» (regra geral são 5, CSC 273.º).
Sonda do especialista investigador (ramo cfe77b5): com o prompt atual e com só a tarefa devolve {"steps": []} nos 9 casos;
com um sistema simples (plain_system) devolve sempre um passo research_search com a pesquisa certa. O problema está no prompt/esquema do especialista.
