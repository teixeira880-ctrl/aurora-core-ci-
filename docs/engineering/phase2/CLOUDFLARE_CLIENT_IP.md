# IP de origem atrás do Cloudflare: fronteira de confiança

**Estado:** o código está pronto e testado. **A configuração no Acer não foi aplicada:** o utilizador não autorizou alterações nesta sessão.

## Topologia atual (lida do código)

```
cliente ──HTTPS──> Cloudflare edge ──túnel──> cloudflared (Acer) ──HTTP──> 127.0.0.1:<porta gateway> (Unified)
```

- O gateway escuta **apenas em `127.0.0.1`** (`aurora_unified/run_gateway.py:4`). Só processos do próprio Acer chegam lá.
- O `cloudflared` usa como alvo `http://127.0.0.1:<porta>` (`supervisor/tunnel.py:109,193`), por isso o par TCP de **todos** os pedidos vindos do túnel é `127.0.0.1` ou `::1`.
- Sem configuração, o gateway trata todos os clientes da Internet como um único cliente local. O limite por cliente do F01 deixa de os distinguir. Os limites por chave e global continuam ativos.

## Configuração recomendada (a aplicar só com autorização)

| Variável | Valor | Porquê |
|---|---|---|
| `AUA_CLIENT_IP_HEADER` | `CF-Connecting-IP` | O Cloudflare preenche-o com **um único** endereço: o do cliente visto pela edge. Não usar `X-Forwarded-For`, cujo início é controlado pelo cliente |
| `AUA_TRUSTED_PROXIES` | `127.0.0.1,::1` (é o valor por omissão) | Só o `cloudflared` local está nesta posição |

Depois de aplicar, verificar:
- `fails.stats()` mostra os contadores.
- Dois clientes externos diferentes, com chave inválida, não se bloqueiam um ao outro.

## Regras aplicadas pelo código (`aurora_unified/authlimit.py`)

1. **Desligado por omissão.** Sem `AUA_CLIENT_IP_HEADER`, nenhum cabeçalho é lido.
2. **Só de proxies confiáveis.** O cabeçalho só é lido se o par TCP estiver em `AUA_TRUSTED_PROXIES`. Um pedido direto da LAN ou de outro sítio que traga `CF-Connecting-IP` é identificado pelo seu próprio IP.
3. **Só um valor.** Uma lista separada por vírgulas é ignorada e usa-se o par. Valores inválidos também levam ao par.
4. **IPv6 agrupado por /64** e IPv4 mapeado normalizado.
5. **A identidade serve apenas o limitador de falhas de autenticação.** Não concede permissões; a autorização vem sempre da chave (`authz.Policy`).

## Testes (`aurora_unified/tests/test_p2_f01_auth.py`)

| Teste | O que prova |
|---|---|
| `test_header_ignored_unless_configured` | Por omissão o cabeçalho é ignorado |
| `test_header_trusted_only_from_trusted_proxy` | Um par não confiável não escolhe a identidade; uma lista leva ao par |
| `test_x_forwarded_for_chain_cannot_choose_identity` | Uma cadeia XFF não é aceite |
| `test_cloudflared_setup_isolates_clients_and_ignores_direct_spoofing` | Com a configuração recomendada, dois clientes do túnel ficam isolados e um par da LAN não se faz passar por outro |
| `test_spoofed_forwarding_header_cannot_reset_budget` (Guard real, ASGI) | Cabeçalhos falsos não reiniciam o orçamento |

## Riscos residuais

- **Processos locais.** Qualquer processo local no Acer pode ligar-se a `127.0.0.1` e enviar `CF-Connecting-IP` com o valor que quiser. Afeta só o limitador de falhas, não as permissões. Mitigação futura (Etapa E): ligar o `cloudflared` ao gateway por um socket ou porta dedicada, ou usar Cloudflare Access/mTLS na origem.
- **Teste de ponta a ponta em falta.** Não foi validado com o túnel real, porque exige o Acer. É um requisito antes de produção.
