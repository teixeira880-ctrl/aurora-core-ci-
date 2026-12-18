# Plano da beta privada (100 utilizadores) — gates

A beta **não abre sem aprovação explícita do proprietário**. Estes são os gates propostos (estado em 11/12/2026):

| Gate | Critério verificável | Estado |
|---|---|---|
| G1 Fonte de verdade | servidor instalado a partir de um commit marcado do Genesis, com o commit visível em `/health` | ❌ (S1) |
| G2 Licenças | aprovação formal de todos os componentes ativos; MMAudio e "qwen4" resolvidos | ❌ (R2) |
| G3 Contas | registo por convite, login, recuperação, eliminação de conta; isolamento testado | parcial (API de contas, isolamento testado) |
| G4 Segurança | S2 a S5, S10 e S11 tratados; auditoria da superfície de rede da GPU | ❌ |
| G5 Custos | custo por tarefa medido; créditos e limites por conta | ❌ (S7) |
| G6 Regressão | regressão do Genesis verde e regressão com modelo real na GPU, reproduzível | parcial (software verde; modelo real não reproduzido) |
| G7 Operação | backups com restauro testado, monitorização, desligar funcionalidades por flag, voltar à versão anterior | ❌ |
| G8 Privacidade | política de privacidade, consentimento para feedback e voz, AI Act (transparência do conteúdo gerado) | ❌ (parecer jurídico) |
| G9 Revisão independente | parecer do Advisor independente sobre G1–G8 | PENDENTE |

Âmbito sugerido para a beta (só o que tiver passado nos gates):
- conversação;
- documentos (leitura);
- engenharia determinística com aviso;
- imagem;
- memória.

Vídeo, voz com identificação vocal, agente do telemóvel e pesquisa web ficam desligados até terem gate próprio.
