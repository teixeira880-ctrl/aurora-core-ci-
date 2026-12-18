# Banco de código da Aurora

São 12 tarefas tiradas de erros reais da Aurora, da Sentinela e do ConstruPilot. Cada tarefa tem um enunciado, os ficheiros com o erro, um teste escondido e a solução.
Antes de usar o banco, confirmei que o teste falha com o código original e passa com a solução.

Na GPU, as tarefas ficam em /scratch/banco_codigo, sem as soluções. O código que o modelo escreve corre sem rede, com o utilizador nobody e com limite de memória e de tempo.
Medida: pass@1, com temperatura 0,2.

Linha de base de 15/12/2026, 22:07 UTC:
- aurora-pro (qwen4): 11 de 12. Falhou a t01 (números à portuguesa com LaTeX).
- aurora-fast (aurora-4b): 0 de 12, incluindo erros de sintaxe.

Estas tarefas não podem entrar no treino, porque deixavam de servir como teste.
