#!/bin/bash
# LibreDWG (autorizado pelo Martinho 17/12): descarregar do GitHub, compilar e instalar; converter e ler os DWG da Nexity.
set -u
PY=/opt/aurora/venv/bin/python
if ! command -v dwg2dxf >/dev/null; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q build-essential pkg-config xz-utils >/dev/null 2>&1
  cd /root && rm -rf libredwg-src && mkdir libredwg-src && cd libredwg-src
  URL=$(curl -s https://api.github.com/repos/LibreDWG/libredwg/releases/latest | grep -oE '"browser_download_url": "[^"]+\.tar\.xz"' | grep -v sig | head -1 | cut -d'"' -f4)
  echo "fonte: $URL"; curl -sL "$URL" -o l.tar.xz && sha256sum l.tar.xz && tar xf l.tar.xz && cd libredwg-*/
  ./configure --disable-bindings --disable-docs --disable-python > ../configure.log 2>&1 || { echo CONFIGURE_FALHOU; tail -5 ../configure.log; exit 1; }
  make -j16 > ../make.log 2>&1 || { echo MAKE_FALHOU; tail -5 ../make.log; exit 1; }
  make install > ../install.log 2>&1 && ldconfig
fi
dwg2dxf --version 2>&1 | head -1
cd /root && $PY -W ignore - <<'P'
import glob, os, subprocess, zipfile, shutil, importlib.util
sp = importlib.util.spec_from_file_location("lp", "/opt/aurora-plantas/leitor.py"); L = importlib.util.module_from_spec(sp); sp.loader.exec_module(L)
D = "/scratch/banco_plantas/nexity"; os.makedirs(D, exist_ok=True)
zipfile.ZipFile("/scratch/banco_plantas/originais/Pierrefit Nexity.zip").extractall(D)
shutil.copy("/scratch/banco_plantas/originais/sous sol Nexity (4).dwg", D)
for f in sorted(glob.glob(D + "/*.dwg")):
    o = f[:-4] + ".dxf"
    c = subprocess.run(["dwg2dxf", "-y", "-o", o, f], capture_output=True, timeout=900)
    if not os.path.exists(o): print("%s: conversão falhou %s" % (os.path.basename(f)[:50], c.stderr[-200:])); continue
    try:
        r = L.ler_dxf(o); v = r["divisoes"] + r["totais"]
        print("%s: %d áreas, %d cotas, avisos %s, %.1fs | %s" % (os.path.basename(f)[:55], len(v), len(r["cotas"]), r["avisos"][:2], r["_segundos"], [(d["nome"][:18], d["area_escrita_m2"]) for d in v[:8]]))
    except Exception as e: print("%s: leitura falhou %s" % (os.path.basename(f)[:50], str(e)[:200]))
P
echo FIM_DWG
