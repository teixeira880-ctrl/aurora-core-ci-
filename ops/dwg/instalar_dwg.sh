#!/bin/bash
# Leitura de DWG na Aurora: LibreDWG (WebAssembly, Node) + ezdxf, como no ConstruPilot. Volta atrás se falhar.
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; T=$(date +%Y%m%d%H%M); F=/scratch/aurora-tools/dwg2json
export TMPDIR=/scratch/tmp PIP_CACHE_DIR=/scratch/pipcache npm_config_cache=/scratch/npmcache; mkdir -p $TMPDIR $F
echo "== $(date) DWG"
# Node ≥ 20
NODE=$(command -v node); V=$($NODE -v 2>/dev/null | sed 's/v\([0-9]*\).*/\1/')
if [ -z "$V" ] || [ "$V" -lt 20 ]; then
  if [ ! -x /scratch/node/bin/node ]; then
    curl -sfL https://nodejs.org/dist/v20.18.1/node-v20.18.1-linux-x64.tar.xz -o /scratch/tmp/node.tar.xz && mkdir -p /scratch/node && tar -xJf /scratch/tmp/node.tar.xz -C /scratch/node --strip-components=1
  fi
  NODE=/scratch/node/bin/node
fi
echo "node: $($NODE -v)"; export PATH=$(dirname $NODE):$PATH
cp /root/dwgk/dwg2json/* $F/ && cd $F && npm ci --omit=dev --no-audit --no-fund >/dev/null 2>&1 || npm install --no-audit --no-fund >/dev/null 2>&1
ls $F/node_modules/@mlightcad/libredwg-web/wasm >/dev/null 2>&1 && echo "libredwg: ok" || { echo "ERRO: libredwg não instalou"; exit 1; }
$PY -c "import ezdxf" 2>/dev/null || $PY -m pip install -q ezdxf
$PY -c "import ezdxf;print('ezdxf',ezdxf.__version__)" || { echo "ERRO: ezdxf"; exit 1; }
for f in file_readers.py orchestrator.py; do cp $U/$f $U/$f.antes_dwg_$T; done
cp /root/dwgk/dwg_libredwg.py $U/
$PY /root/dwgk/aplicar_dwg.py || { echo ERRO_PATCH; exit 1; }
cd /opt/aurora/core && $PY -m py_compile aurora_unified/file_readers.py aurora_unified/orchestrator.py aurora_unified/dwg_libredwg.py || { for f in file_readers.py orchestrator.py; do cp $U/$f.antes_dwg_$T $U/$f; done; echo ERRO_COMPILA_REVERTIDO; exit 1; }
# teste com um DWG público (dados de teste do LibreDWG)
curl -sfL https://raw.githubusercontent.com/LibreDWG/libredwg/master/test/test-data/example_2000.dwg -o /scratch/tmp/teste.dwg
cd $U && $PY - <<'PY'
import file_readers
raw = open("/scratch/tmp/teste.dwg","rb").read()
print("tamanho", len(raw), "tipo", file_readers.detect("teste.dwg", raw))
r = file_readers.read("teste.dwg", raw)
print("DWG_LIDO:", r["kind"], str(r.get("summary"))[:300])
print("DWG_TESTE:", "PASSOU" if r.get("summary") else "FALHOU")
PY
systemctl restart aurora-worker aurora-gateway; sleep 8
c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); echo "gateway HTTP $c"
if [ "$c" != 200 ] && [ "$c" != 401 ]; then for f in file_readers.py orchestrator.py; do cp $U/$f.antes_dwg_$T $U/$f; done; systemctl restart aurora-worker aurora-gateway; echo ERRO_GATEWAY_REVERTIDO; exit 1; fi
echo "== regressão"; bash /root/reg_check3.sh 2>&1 | grep -E "RESULTADO|FALHA"
echo "== $(date) FIM_DWG"
