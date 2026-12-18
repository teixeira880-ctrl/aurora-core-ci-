`cliente.py` faz pedidos à API da Aurora com `pedir(enviar, corpo, dormir=time.sleep)`, onde `enviar(corpo)` devolve `(estado_http, cabecalhos, json)`.
Hoje, quando o servidor responde 429 (demasiados pedidos) ou 503, o pedido falha logo. Implementa repetições:
- até 4 tentativas no total;
- se houver cabeçalho `Retry-After` (segundos, pode vir como texto), espera esse tempo (máximo 30 s);
- sem cabeçalho, espera 1, 2, 4 segundos (exponencial);
- outros erros (400, 401, 500…) não se repetem;
- se esgotar as tentativas, levanta `RuntimeError` com o último estado na mensagem.
Usa sempre a função `dormir` recebida (os testes não esperam de verdade). Devolve o json quando o estado for 200.
