#!/bin/bash
# Fase 0 — exame congelado (versão em V=). Não mexe no gateway nem em nenhum serviço em produção.
#  - dev_$V (200 perguntas, semente pública «dev-$V»)
#  - reservado_$V (300 perguntas, semente aleatória gerada aqui e deitada fora; só existe cifrado, AES-256 + PBKDF2)
#  - MANIFEST.json com SHA-256 de tudo (perguntas, gerador, corretor): qualquer alteração = versão nova.
#  - teste de isolamento no ciclo noturno antes do treino (pára o treino se a parte reservada vazar).
set -u
V=v4; E=/opt/aurora/exame; B=/var/lib/aurora/exame; K=/root/.aurora_exame_chave
pkill -f "correr_exame.py" && echo "linha de base anterior parada" || true
mkdir -p $E $B/reservado $B/resultados; chmod 700 $B $B/reservado
cp /root/exame_in/*.py $E/
python3 $E/corrigir.py || { echo FALHA_CORRETOR; exit 1; }
[ -s $K ] || { umask 077; openssl rand -hex 32 > $K; chmod 600 $K; echo "chave nova criada"; }
if [ -f $B/MANIFEST.json ] && ! grep -q "\"versao\": \"$V\"" $B/MANIFEST.json; then
  ANT=$(python3 -c "import json; print(json.load(open('$B/MANIFEST.json'))['versao'])"); mkdir -p $B/retirado_$ANT
  mv $B/dev_$ANT.jsonl $B/reservado/reservado_$ANT.jsonl.enc $B/retirado_$ANT/ 2>/dev/null; mv $B/MANIFEST.json $B/retirado_$ANT/MANIFEST_$ANT.json
  [ -d $B/resultados/dev ] && mv $B/resultados/dev $B/retirado_$ANT/resultados_dev
  echo "versão $ANT retirada (o reservado nunca foi usado)"
  [ -d $B/resultados/dev_$ANT ] && cp -a $B/resultados/dev_$ANT $B/retirado_$ANT/ 
fi
if [ -f $B/reservado/reservado_$V.jsonl.enc ]; then echo "reservado_$V já existe: congelado, não é regenerado"; else
  python3 $E/gerar_exame.py dev-$V 40 $B/dev_$V.jsonl
  S=$(openssl rand -hex 16); T=/dev/shm/r_$$.jsonl
  python3 $E/gerar_exame.py "$S" 60 $T $B/dev_$V.jsonl; unset S
  H=$(sha256sum $T | cut -d' ' -f1)
  openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -in $T -out $B/reservado/reservado_$V.jsonl.enc -pass file:$K
  POR=$(python3 -c "import json,collections,sys; print(json.dumps(collections.Counter(json.loads(l)['tipo']+'/'+json.loads(l)['lingua'] for l in open('$T'))))")
  shred -u $T
  python3 - <<P
import json, hashlib, time
h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
json.dump({"versao": "$V", "criado": time.strftime("%Y-%m-%d %H:%M"),
  "historico": ["v1 (13/12/2026) retirada antes de qualquer uso do reservado: chave JSON «artigo» ambígua, classe de betão sem «C» recusada, respostas arredondadas a 2 casas",
                "v2 (13/12/2026) retirada antes de qualquer uso do reservado: efeito de teto (modelos de referência perto de 100 % no conjunto de desenvolvimento), a regra de +10 pontos ficava impossível; v3 = perguntas de vários passos, remissões em cadeia, aditamentos e distratores",
                "v3 (13/12/2026) retirada antes de qualquer uso do reservado: o modelo principal qwen4 (56B aberto) fez 197/200; v4 = nível 3 com coeficientes das normas não dados, aditamentos datados fora de ordem e tabelas cruzadas, calibrado contra o qwen4"],
  "dev": {"ficheiro": "dev_$V.jsonl", "semente": "dev-$V", "n": sum(1 for _ in open("$B/dev_$V.jsonl")), "sha256": h("$B/dev_$V.jsonl")},
  "reservado": {"ficheiro": "reservado/reservado_$V.jsonl.enc", "n": 300, "sha256": "$H", "sha256_cifrado": h("$B/reservado/reservado_$V.jsonl.enc"), "por_tipo_lingua": json.loads('$POR'),
                "cifra": "openssl aes-256-cbc pbkdf2 200000", "uso": "só na decisão final de cada fase; nunca no treino nem no router"},
  "gerador_sha256": h("$E/gerar_exame.py"), "corretor_sha256": h("$E/corrigir.py"),
  "decisao": {"aprovada": "Martinho Araujo, 13/12/2026", "endpoint": "taxa de acerto global no reservado", "teste": "McNemar exato bilateral", "alfa": 0.05,
              "regra_nossa": "a Aurora Pro só se declara nossa se (1) bate o seu próprio modelo de origem por pelo menos 10 pontos com McNemar significativo e (2) não fica abaixo do melhor modelo aberto em produção (taxa >= e McNemar não significativo a favor dele), numa sessão nova e sem base de conhecimento",
              "diferenca_minima_pontos": 10, "secundarios": "acerto por tipo, correção de Holm (só informam)"}}, open("$B/MANIFEST.json", "w"), indent=1, ensure_ascii=False)
P
  echo "exame $V criado"
fi
chmod 600 $B/MANIFEST.json $B/reservado/*
python3 -c "import json; m=json.load(open('$B/MANIFEST.json')); print('MANIFEST:', m['versao'], 'dev', m['dev']['n'], 'reservado', m['reservado']['n'], m['reservado']['sha256'][:16])"
python3 $E/teste_isolamento.py || echo "AVISO_ISOLAMENTO"
echo "== ciclo noturno: teste de isolamento antes do treino"
while systemctl is-active --quiet aurora-noturno.service; do sleep 60; done     # nunca editar o script enquanto corre
C=/root/noturno_src/ciclo_noturno.sh
if ! grep -q teste_isolamento $C; then
  cp $C $C.bak_exame
  python3 - <<'P'
p = "/root/noturno_src/ciclo_noturno.sh"; s = open(p).read()
a = '|| falha "mistura"\n'
assert s.count(a) == 1, "padrao mistura"
s = s.replace(a, a + 'python3 /opt/aurora/exame/teste_isolamento.py $W/sft || falha "exame reservado encontrado nos dados de treino"\n', 1)
open(p, "w").write(s); print("ciclo noturno: teste de isolamento acrescentado")
P
  bash -n $C || { echo FALHA_SINTAXE_CICLO; cp $C.bak_exame $C; }
fi
echo "== linha de base no conjunto de desenvolvimento (corre em fundo, cede a GPU ao chat)"
MOD="aurora-4b"
for m in $(grep -E '^(CORE_PRO_MODEL|CORE_THINK_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2) qwen3:30b-a3b-instruct-2507-q4_K_M $(ollama list | awk '/deepseek-r1/{print $1; exit}'); do
  case ",$MOD," in *",$m,"*) ;; *) ollama list | grep -q "^$m" && MOD="$MOD,$m";; esac
done
echo "modelos: $MOD"
nohup python3 $E/correr_exame.py dev "$MOD" > /root/exame_dev.log 2>&1 &
echo FIM_INSTALAR_EXAME
