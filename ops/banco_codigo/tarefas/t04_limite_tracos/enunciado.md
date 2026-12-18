O leitor geométrico (`leitor.py`) só lê os primeiros 2 500 traços de cada página. Numa planta real com 22 000 traços as paredes ficam a meio e nenhuma divisão fecha, por isso a área dá zero.
Corrige `ler_tracos` para ler todos os traços. Mantém a proteção contra páginas absurdas, mas com um limite que não corte plantas reais (até 200 000 traços), e devolve também um aviso `cortado=True` quando esse limite for atingido.
`ler_tracos` tem de continuar rápida: 200 000 traços em menos de 2 segundos.
