# Matriz de capacidades: fase II (formato de 10 pontos)

Cada linha responde, por ordem, às 10 perguntas do CEO:
1. O que é.
2. Para que serve.
3. Já existia?
4. O que melhorou.
5. Funciona de facto?
6. Como foi testado.
7. Pode ser vendido?
8. Custo medido.
9. Limitações.
10. O que falta.

Classes de evidência: as de `MULTIMODAL_EVIDENCE.md`. **"Custo medido" é sempre "não medido" nesta fase.**

| Capacidade | 1–2. O que é / para que serve | 3. Existia | 4. Melhoria na fase II | 5. Funciona de facto | 6. Teste | 7. Comercial | 9. Limitações | 10. Falta |
|---|---|---|---|---|---|---|---|---|
| Conversa | responder por texto em pt-PT e outras línguas | sim | — | sim em CPU noutro ramo; produção declarada | Unified 604 OK | condicionado ao `qwen4` | modelo principal por identificar | exames congelados |
| Visão no chat | perceber imagens enviadas na conversa | só por patch no servidor | **nativa**, pelo Core e Guardian, com autorização | código sim; modelo não corrido aqui | `test_p2_s11_vision` 6 | sim (Qwen2.5-VL Apache-2.0, por aprovar) | imagens reduzidas até 2 MB | ensaio real em GPU |
| Autorização dos extras | garantir que cada chave só usa o que pagou | não (S10) | **nova**: motores, modelos, scopes e voz verificados antes de executar | sim (lógica) | `test_p2_s10_extras` 7; vermelho em `ee1a5ba` | sim | custo GPU (S7) ainda não entra | S7 |
| Pesquisa web | responder com fontes atuais | sim, simples | **módulo novo**: PII, SSRF, injeção, limites, cache, citações | lógica sim; sem pesquisa real | `test_p2_websearch` 14 | **desligada** (decisão 4) | contradições por heurística | aprovação; termos DuckDuckGo |
| Imagem (gerar) | criar imagens a partir de texto | sim | autorização por motor | declarado pelo colaborador | encaminhamento | por aprovar (Z-Image Apache-2.0) | — | ensaio real |
| Edição de imagem | alterar uma imagem existente | não | especificação | não | — | — | — | modelo e licença |
| Vídeo | criar vídeos curtos | sim | autorização; som desligável | declarado | encaminhamento | sem som: por aprovar | MMAudio bloqueado | ensaio real; som legal |
| Voz (ouvir e falar) | ditar e ouvir respostas | sim | motor `voice` exigido | declarado | `test_stt`, encaminhamento | por aprovar (Whisper MIT, vozes Piper por confirmar) | inferência real ignorada | ensaio real |
| Identificação de voz | reconhecer o dono pela voz | só por patch no servidor | **nativa**; bloqueada no perfil comercial | código sim; serviço não corrido | `test_p2_vozid` 6; vermelho | **não** (decisão 6, RGPD) | dado biométrico | AIPD |
| 3D | criar modelos 3D a partir de fotos | sim | exige imagem e modelo de visão | declarado | encaminhamento | por aprovar (MIT declarado) | — | ensaio real |
| PDF, DXF, IFC, DWG | ler documentos técnicos | sim (DWG por patch) | **DWG nativo** | leitura sim (DWG simulado na conversão) | `ops/test_file_readers` 16 | DWG: LibreDWG GPL por rever; PyMuPDF bloqueado | DWG 2000/R14 não lidos | revisão GPL |
| Word, Excel, PDF, ZIP | criar ficheiros | sim (app e motor sem rota) | — | declarado (app) | testes Unified | sim (jsPDF MIT) | Excel sem fórmulas no servidor | fórmulas (especificado) |
| Código isolado | correr código com segurança | sim | — | **sim** (isolamento verificado aqui) | `RealSandbox` 7/7 | — | não ligado ao produto | decisão de produto |
| Ciclo noturno | melhorar o modelo pequeno durante a noite | sim (troca automática) | **aprovação humana obrigatória** | lógica sim | `ops/noturno/test_aprovacao` 5 | — | o servidor ainda corre a versão antiga | instalar no servidor |
| Perfil comercial | desligar de uma vez o que não pode ser vendido | não | **novo**: agente, web, PyMuPDF, voz biométrica | sim | `test_p2_ceo_guards` 7, `test_p2_vozid` | — | o qwen4 fica de fora pela instalação, não pelo perfil | lista aprovada pelo proprietário |
| Contas e produto | registo, sessões, histórico | parcial | — | API sim | `test_accounts` | — | ver `COMMERCIAL_READINESS.md` | MFA, eliminação, planos |
| Raciocínio (motor rejeitado) | — | sim | confirmado **desligado** | — | `test_p2_ceo_guards` | não | — | — |
