# Conectores MCP (em produção 12/12/2026, 24/24)
- mcp_cliente.py (gateway): Streamable HTTP; só https, DNS→IP público obrigatório, 20 s, resultados ≤ 8000 car. tratados como DADOS.
- Orquestrador: opts.conectores [{nome,url,token}] → uma chamada de ferramenta por pedido escolhida pelo modelo; com autorização
  «perguntar» só ferramentas readOnly; destrutivas só se o pedido nomear a ferramenta.
- POST /v1/aurora/mcp/test {url, token?} → servidor e ferramentas (nada é guardado no servidor; os conectores ficam no aparelho).
- Teste real: DeepWiki (https://mcp.deepwiki.com/mcp) → ask_wiki_question, resposta citando o conector. 127.0.0.1 e http recusados.
- Gmail/Drive/Calendário: precisam de um cliente OAuth da Google (Google Cloud) — por fazer quando houver credenciais.
