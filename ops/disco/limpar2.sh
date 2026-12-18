#!/bin/bash
# Limpeza aprovada pelo utilizador em 12/12 03:17.
df -h / | tail -1
ollama rm deepseek-r1:32b && echo "removido deepseek-r1:32b"
rm -f /root/gguf/aurora-4b-r3.gguf /root/gguf/aurora-4b-d20261210.gguf && echo "removidos gguf antigos"
rm -f /root/noturno/gguf/*.gguf && echo "removidos gguf das noites (já estão no ollama)"
rm -rf /root/aurora_lora /root/aurora_sft && echo "removidos treinos antigos"
# o ciclo noturno passa a apagar o seu gguf depois de criar o modelo no ollama
F=/root/noturno_src/ciclo_noturno.sh; cp $F $F.bak_1212
grep -q "rm -f \$O/gguf/\$N.gguf" $F || sed -i '/ollama create \$N/a rm -f $O/gguf/$N.gguf $Q 2>/dev/null   # o ollama já tem a sua cópia: não acumular 2,5 GB por noite' $F
bash -n $F && echo "ciclo: sintaxe ok"; grep -n "ollama create \$N" -A1 $F | head -3
df -h / | tail -1
