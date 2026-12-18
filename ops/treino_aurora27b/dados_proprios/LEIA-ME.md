# Dados próprios para treinar a Aurora-27B

Coloque aqui conversas escritas por pessoas da equipa (ou conversas reais da Aurora revistas e corrigidas à mão),
uma por linha, no ficheiro `conversas_equipa.jsonl`:

```json
{"messages": [{"role": "user", "content": "Qual é a largura mínima de uma porta acessível?"}, {"role": "assistant", "content": "…resposta certa, escrita por nós, com a fonte oficial…"}], "origem": "Martinho"}
```

- Não cole respostas copiadas do ChatGPT, Claude, Gemini ou outro modelo comercial: os termos desses serviços não o permitem.
- Não use perguntas dos exames (AC-*, teste.jsonl, validacao.jsonl): o construtor recusa-as.
- Este ficheiro (`*.jsonl`) fica fora do Git se contiver dados de clientes.
