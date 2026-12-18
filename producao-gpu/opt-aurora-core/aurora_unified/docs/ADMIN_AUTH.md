# Autenticação administrativa da dashboard

**De onde vinha a credencial que a dashboard pedia:** a chave do núcleo é `AURORA_API_KEY`, lida do *ambiente do processo* que arrancou o núcleo (`server/main.py`, `os.environ["AURORA_API_KEY"]`). Não está em nenhum ficheiro; `AURORA.ps1` pede-a (Read-Host, não a grava) ao arrancar. Se a chave que tens não é aceite, o núcleo em execução foi arrancado com outro valor (por exemplo noutra sessão de trabalho). Não existe forma legítima de a ler do processo em execução e não foi lida nem alterada.

**O que mudou (credencial #1 independente):** a dashboard passa a entrar com uma **palavra-passe administrativa** própria (hash scrypt em `aurora_unified\data\admin_auth.json`), definida num procedimento local de primeira utilização. A chave do núcleo (#2, interna) e as chaves de clientes (#3) deixam de servir para entrar.

- **Primeira utilização / recuperação:** `aurora_unified\data\ADMIN_SETUP_CODE.txt` contém um código de uso único (criado ao arrancar o núcleo se não houver palavra-passe). Na dashboard: «Definir palavra-passe» (código + nova palavra-passe ≥ 12 caracteres). Só funciona a partir de localhost.
- **Esqueci-me:** no computador, `python aurora_unified\control.py admin reset` gera novo código (a palavra-passe atual continua válida até ser substituída). `admin status` indica o estado.
- **Alterar:** Administração → Segurança. Termina as outras sessões.
- **Sessão:** cookie HttpOnly + SameSite=Strict (path /admin), CSRF por cabeçalho, validação de Origin, Host e cabeçalhos de proxy/Cloudflare; expira aos 120 min sem atividade ou 12 h no total; logout apaga a sessão; 5 falhas em 5 min → 429 (Retry-After).
- **Sem palavra-passe definida** (transição): a chave do núcleo ainda entra, apenas até definir a palavra-passe.
- **Vistas originais** (Visão geral, Modelos, Playground, Métricas) passam a funcionar com a sessão: chamam `/admin/api/core`, que só reencaminha 5 endpoints fixos do núcleo (`/health`, `/v1/stats`, `/v1/system`, `/v1/engines`, `POST /v1/chat/completions`). O browser nunca vê a chave do núcleo.
- Nada secreto vai para logs/auditoria (testado).
