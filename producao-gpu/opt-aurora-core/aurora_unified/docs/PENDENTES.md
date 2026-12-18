# Componentes ainda não integrados / pendentes

## Motores do núcleo v81–v889 (existem e funcionam no núcleo; a Unified NÃO os expõe nem audita)
Continuam disponíveis no núcleo (porta 8000, uso pessoal) com as mesmas rotas — nada foi removido (ver `PARIDADE_CAPACIDADES.md`).
| Módulo | Rotas | Observação (lida no código; **não testada nesta sessão**) | Antes de expor na Unified |
|---|---|---|---|
| v81_knowledge | `/v1/v81/search` | pesquisa no conhecimento local | mapear para `evidence.search`; isolamento por cliente |
| v82_research | `/v1/v82/research` | Crossref + Europe PMC (saída para a Internet) | política de rede (igual a `search.web`) |
| v83_web | `/v1/v83/research` | Wikipédia + GitHub (saída para a Internet) | idem |
| v84_reader | `/v1/v84/read` | leitor de páginas com lista de hosts permitidos | revisão SSRF/redirects antes de qualquer exposição |
| v85_evidence | `/v1/v85/evidence` | recolha de evidência + validação de ids por LLM | idem; depende de saída externa |
| v86_reasoning / v87_research | `/v1/v86/reason`, `/v1/v87/research` | raciocínio/pesquisa sobre passagens, validado contra ids permitidos | integrar com `rc59_research` sem duplicar |
| v88_memory / v881_memory_reasoning | `/v1/v88/*`, `/v1/v881/ask` | memória em **SQLite global** (`knowledge\memory_v88.sqlite3`), fluxo stage/approve/revoke | **não é por cliente**: exige partição por dono antes de expor; hoje a Unified usa memória própria isolada por dono (`/v1/aurora/memory`) |
| v889_phoenix, v90_inventory | `/v1/phoenix/*`, `/v1/universal/status` | probe/inventário | só administração local |
Motivo de não integrar nesta fase: dependem de saída externa (política `search.web` por definir) ou de estado global sem isolamento por cliente. `rc575_symbolic` (matemática simbólica geral) também não foi auditado.

## Outros pendentes
- **search.web**: DESLIGADO (decisão de política mantida: SSRF/segurança). Só reabre com política escrita e testes.
- **Matemática determinística geral**: pedidos fora de betão/ciência/tabelas caem para chat LLM (não há motor simbólico exposto).
- **Planos/DWG/IFC**: apenas inventário (EXPERIMENTAL, sem medição); falta pipeline real validado.
- **Cancelamento no Ollama**: ao fechar a ligação o Ollama deve parar a geração; **não verificado** com Ollama real (só com stub). A validar no Acer: durante um pedido longo, cancelar e confirmar em `ollama ps`/uso de GPU/CPU que cessa.
- **Leases**: só libertam ao DELETE/expirar (≤300 s); se o gateway morrer a meio, a vaga fica até expirar.
- **Contexto efetivo dos modelos** desconhecido (limite conservador de 24 000 caracteres).
- **Streaming, agentes, sandbox, áudio, geração de imagens**: UNAVAILABLE.
- **Migração de dono (isolamento)**: a derivação do dono mudou (id da chave em vez de label+cabeçalho). Ficheiros (TTL 1 h) e tarefas (em memória) não são afetados; memória gravada com o esquema antigo ficaria órfã — a fase 2 ainda não tinha dados reais.
