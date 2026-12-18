# Sentinela — supervisão ao vivo da Aurora e do ConstruPilot

Dois agentes, um por sistema, que **vigiam em contínuo**, **falam entre si**, **corrigem o código um do outro** e
**aprendem com cada incidente**. **A Aurora decide** (é o cérebro dos dois). **O Claude supervisiona** (revê todas as
correções de código antes de entrarem em produção e audita o estado todos os dias).

```
            ┌──────────── construpilot-prod-01 (sempre ligado) ────────────┐
            │  sentinela-construpilot  ◄── barramento HMAC ──►  sentinela-aurora │
            │   sondas .pt/.fr, Docker,                     sondas porteiro,     │
            │   disco, erros, bancada                       GPU por SSH, Ollama  │
            └───────┬───────────────────────────────┬──────────────────────┘
                    │ decide (API OpenAI-compatível)│
                    ▼                               ▼
              Aurora (GPU) ◄──────── lições ──── ciclo noturno 00h
                    │
                    ▼ PRs + issue «Sentinela — estado»
                 GitHub ◄──── Claude (tarefa agendada): revê, aprova ou recusa
```

## O que cada agente faz

| | Agente ConstruPilot | Agente Aurora |
|---|---|---|
| Vigia | `/api/health` dos dois sites, contentores, espaço em `/data`, tracebacks nos registos, bancada em produção de 6 em 6 h | porteiro, `/health`, modelos carregados, serviços `aurora-*`/`ollama`, tracebacks, memória da GPU, disco, relatório do ciclo noturno |
| Ações imediatas (N0) | reiniciar backend, rollback para a imagem `anterior`, limpar imagens Docker | reiniciar serviço, recarregar modelos de produção, descarregar modelos parados, limpar `/scratch`, passar para a GPU de reserva |
| Código (N1/N2) | PR em `constrpilot-pt-CLT` / `construpilot.fr_1` (ramo `producao-scaleway`) | PR em `aurora-core` (`main`) |
| Pode corrigir o outro | sim: erros da Aurora vistos no ConstruPilot vão ao agente Aurora; se ele não responder, este abre o PR no `aurora-core` | sim: pedidos `fix_request` para os repositórios do ConstruPilot |

**GPU:** a Sentinela nunca acorda a GPU para a vigiar. Desligada = poupança normal; só o porteiro é verificado.

## Conversa fixa na app da Aurora («🛡 Sentinela · ConstruPilot + Aurora»)

Fixa no topo da lista de conversas (app 1.22.0, Android e PC). Os agentes chamam-se **ConstruPilot** e **Aurora** e
escrevem em português simples, sem código: o que viram, o que decidiram e porquê, o resultado, e o que dizem um ao
outro («→ Aurora: vi aqui um problema que vem de ti…»). Às 6h45 cada um diz se está tudo a 100 %.

Cada caso tem um código (C12 = ConstruPilot, A3 = Aurora). Para os corrigir, escreve na conversa:

| Escreves | O que acontece |
|---|---|
| `C12 não` (ou o botão ✋ Está errado) | a última ação foi errada: conta 3 vezes como falha e não volta a começar por aí |
| `C12 volta à versão anterior`, `A3 reinicia`, `A3 recarrega os modelos` | faz já essa ação (mesmo em pausa) e aprende com o resultado |
| `C7 nunca reinicies` | bloqueia essa ação para esse tipo de problema |
| `C5 aprova` / `C5 recusa …` (ou os botões 👍 / 👎) | aprova ou recusa a correção de código (vale como a aprovação do Claude) |
| `pára` / `continua` (ou os botões ⏸ / ▶) | pausa: os agentes continuam a vigiar e a contar, mas não fazem ações |
| qualquer outra frase | fica como indicação para as próximas decisões (a Aurora dá-lhe prioridade) |

Transporte: caixa de correio no porteiro (`/porteiro/sentinela/*`, protegida pela chave da Aurora; não acorda a GPU).

## Testes diários como utilizador

- **ConstruPilot, às 3h30, nos dois sites:** a bancada do ConstruPilot entra com a conta de testes `bancada@construpilot.pt`
  (nunca contas de clientes), abre todas as páginas e faz pedidos reais ao Assistente (preço, leitura de imagem, mapa de
  quantidades, maquete + orçamento). A Sentinela mede o tempo de cada página. Corre numa cópia da referência: a
  referência de produção da bancada nunca é alterada.
- **Aurora, uma vez por dia, só quando a GPU já está ligada:** perguntas típicas de utilizador em PT e FR (preço,
  cálculo, norma, email), com verificação do essencial, da língua e do tempo.
- Cada erro vira um caso; a causa nos registos dá a correção de código (PR, revisão do Claude, janela da noite).
  Páginas lentas e respostas fracas vão para a lista «Melhorias a fazer», ordenada pela Aurora, na conversa e no
  relatório que o Claude revê às 4h47. Na conversa, «testa» corre o teste já.

## Níveis e salvaguardas (`policy.py`, ficheiro protegido)

- **N0** operacional reversível: imediato, no máximo 6 ações por hora (evita ciclos de reinícios).
- **N1** código no ConstruPilot: ramo `sentinela/…` → patch da Aurora → política → testes num contentor **sem rede**
  com a imagem de produção → PR `aguarda-claude`. Só é fundido com **`claude-aprovado`**, **entre as 22h e as 6h15** (sites a 100 % antes das 7h),
  no máximo 3 por noite e por site, e o deploy passa pela **bancada** (`deploy_com_bancada.sh`) com rollback automático.
- **N2** `aurora-core/main`: nunca fundido pelos agentes — precisa de `claude-aprovado` **e** da fusão manual do Ângelo.
- Um patch nunca pode tocar em: preços, faturação, autenticação, segredos, migrações, DNS/nginx, a própria política,
  a bancada, o ciclo noturno. Máximo 120 linhas. Proibido desligar verificações, saltar testes ou apagar dados.

## Aprendizagem e auto-melhoria

- Cada incidente tem uma **assinatura** (mensagem normalizada). Cada ação tentada fica com sucessos/falhas.
  A ordem das ações é escolhida por amostragem de Thompson: o que resultou é tentado primeiro; a experiência de
  incidentes da mesma família ajuda nos casos novos.
- Quando uma ação resolve, a **lição é partilhada** com o outro agente (`lesson`).
- Às 23h as lições resolvidas são exportadas em JSONL para `/var/lib/aurora/data/destilacao/` na GPU: o **ciclo
  noturno da Aurora** treina com elas, com o seu próprio portão (só troca de modelo se passar nos exames).
- Recusas do Claude contam como falhas e o comentário dele entra no patch seguinte: a Aurora corrige segundo essas notas.
- Uma correção que falha é tentada outra vez com pausas (30 min, 2 h, 6 h); depois de 4 tentativas fica para o Claude.
- Às 3h30 corre a bancada completa nos dois sites, para os erros aparecerem antes da revisão do Claude das 4h47.
- Tudo é automático, sem perguntas: o objetivo é ter os dois sites e a Aurora a 100 % sem erros antes das 7h.
- Uma vez por semana os limiares (lentidão, memória da GPU) ajustam-se aos resultados, **dentro de limites fixos**;
  incidentes repetidos sem solução são escalados para o Claude na issue de estado.

## Instalação (servidor `construpilot-prod-01`)

1. `mkdir -p /opt/sentinela /etc/sentinela /var/lib/sentinela && cd /opt/sentinela && git clone -b claude/sentinela https://github.com/angelocunha95-cell/aurora-core`
2. `cp aurora-core/sentinel/deploy/docker-compose.sentinela.yml .` e `cp aurora-core/sentinel/deploy/sentinela.env.example /etc/sentinela/sentinela.env`; preencher; `chmod 600 /etc/sentinela/*`.
3. Chave SSH só para a GPU em `/etc/sentinela/aurora_ssh` (a pública no `authorized_keys` da GPU).
4. Na Aurora, criar uma chave de API «sentinela» só com o âmbito `chat`.
5. `docker compose -f docker-compose.sentinela.yml up -d --build`
6. Painel: `ssh -L 8890:127.0.0.1:8890 servidor` e abrir `http://127.0.0.1:8890` (pede o token).

Testes: `python -m pytest -q sentinel/tests` (sem rede, sem Docker, sem GPU).
