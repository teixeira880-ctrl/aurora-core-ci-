# Registo de riscos

| # | Risco | Prob. | Impacto | Mitigação / estado |
|---|---|---|---|---|
| R1 | Declarar capacidades multimodais sem motores reais | alta | alto | Matriz com classificações; `unsupported_feature`; nada de simulações rotuladas como reais |
| R2 | Conflitos entre linhas paralelas (PR #1, #2 e #3, integração, este ramo) | alta | médio | Módulos novos; ligação mínima no `app.py`; nenhuma cópia entre ramos; gate 1 do proprietário |
| R3 | O hardware do Acer não chega para modelos de qualidade comercial | alta | alto | Medir antes de prometer; perfis de GPU documentados; nenhuma despesa sem autorização |
| R4 | Licenças de pesos (não comerciais ou restritivas) | média | alto | Registo de modelos com prova da licença; portão de licenças do PR #1 |
| R5 | Fuga de dados entre utilizadores | baixa | crítico | `owner` em todas as linhas e consultas; testes de isolamento; falta testar tenants delegados |
| R6 | Streaming anunciado onde o transporte não o suporta | média | médio | O rodapé do cliente diz se as respostas chegam progressivas ou completas, conforme o transporte. A matriz marca PARTIAL. Código novo no Core e no Guardian à espera da revisão do proprietário |
| R7 | Pesquisa web com SSRF ou prompt injection | média | alto | Continua desativada; exige política formal antes de qualquer ativação |
| R8 | Testes de pilha que só correm numa máquina (`/home/claude`) | alta | médio | `parity`, `phase2` e `admin_keys` corridos com a pilha descartável do PR #1 (ligações temporárias); os restantes continuam por correr |
| R9 | Revogar uma chave deixa o histórico dessa chave órfão (o `owner` deriva da chave) | média | médio | Falta: migração de dono ou contas de utilizador; até lá, exportar antes de revogar |
