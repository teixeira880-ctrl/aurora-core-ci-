# Plano de rollback

## Ensaio realizado (ambiente isolado, sem servidores)
`python3 ops/rollback_rehearsal.py <fase II> <produção bbbf1bc>` usa dois checkouts e uma pasta de dados temporária partilhada. Cada passo corre num processo próprio.

| Verificação | Resultado |
|---|---|
| Chave criada na versão nova autentica na anterior | OK |
| Scopes, motores (`chat`, `video`, `imagegen`) e limites preservados | OK |
| Uso registado na nova conta para a quota na anterior | OK |
| Revogação feita na nova continua a valer na anterior | OK |
| Voltar a avançar: chave criada na anterior autentica na nova | OK |
| Chave original continua válida | OK |

Evidência: `evidence/rollback_rehearsal_e3ddc19.txt` (6/6). Classe: **SIMULATED** quanto à infraestrutura, porque não corre o systemd nem a GPU; **real** quanto ao formato de dados, porque usa o código das duas versões.

## Procedimento (🔒 exige autorização)
1. Parar `aurora-gateway`, `aurora-worker` e `aurora-core`.
2. `git checkout <commit anterior>` em `/opt/aurora/core` (ou repor a cópia do passo 2.1 do plano de instalação). **Não** apagar a pasta de dados.
3. Repor o `aurora.env` anterior. As variáveis novas são ignoradas pela versão anterior; remover só `AURORA_PROFILE` se se quiser o comportamento antigo.
4. Arrancar os serviços pela ordem Core → worker → Gateway. Correr `ops/smoke_clone.py` e um pedido de chat real.
5. Se o rollback for para `bbbf1bc` e for preciso a visão no chat como antes, voltar a aplicar `ops/visao/aplicar_visao.py`, e o mesmo para DWG e vozid. Isto reabre o S11.

## Limitações conhecidas depois de um rollback
- **Perde-se a proteção S10**: na versão `bbbf1bc` os extras (vídeo, 3D, imagem, web, agente) não verificam os motores e modelos da chave.
- Perdem-se o perfil comercial, o bloqueio de voz biométrica e a aprovação humana do ciclo noturno.
- Contas e conversas criadas na nova versão ficam guardadas mas inacessíveis, porque a versão anterior não tem essas rotas.
- Tempo de reposição: não medido. Estimativa sem evidência: minutos (três serviços e um checkout).
