# Roteiro de integração

Cada passo exige a aprovação indicada. Nada avança automaticamente. Esta fase (Omega 1) termina no passo 0.

| Passo | Conteúdo | Pré-condição | Aprovação |
|---|---|---|---|
| 0 | Investigação, catálogo, registo de licenças, desenho, plano de benchmarks (**este ramo**) | — | revisão deste ramo |
| 1 | Aprovação documental das licenças dos componentes já em produção (49 entradas de nível 0); ativar `--require-approval` no CI | decisão do proprietário, com revisão jurídica onde indicado | proprietário |
| 2 | Model Registry único (substitui os quatro mapas de aliases) | Gate B decidido | proprietário + testes |
| 3 | Colunas de contrato no Capability Registry | passo 2 | testes |
| 4 | Learning Lab isolado e separação de `requirements-lab.txt` | autorização para a máquina do laboratório | proprietário |
| 5 | Benchmarks da prioridade 1 (OCR PT, geometria, pesquisa) | passos 4 e de segurança | proprietário |
| 6 | Integração de um candidato `VALIDATED` atrás de uma capacidade `EXPERIMENTAL` | evidência no registo de benchmarks | proprietário + Gate da etapa |
| 7 | Computação C1+ (`COMPUTE_ARCHITECTURE.md`) | necessidade medida; custo autorizado se C2 | proprietário |

**Sempre:**

- não alterar `main` nem fazer merge sem autorização;
- não alterar o Acer sem autorização própria;
- não pôr pesos no Git;
- não gastar dinheiro.
