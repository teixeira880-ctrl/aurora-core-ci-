#!/bin/bash
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; mkdir -p /scratch/tmp/dwgt
for v in 2004 2007 2010 2013 2018 r14 2000; do
  f=/scratch/tmp/dwgt/example_$v.dwg
  [ -s $f ] || curl -sfL https://raw.githubusercontent.com/LibreDWG/libredwg/master/test/test-data/example_$v.dwg -o $f || { echo "$v: sem amostra"; continue; }
  cd $U && $PY -c "
import file_readers,sys
raw=open('$f','rb').read()
try:
    r=file_readers.read('t.dwg',raw); s=r.get('summary') or {}
    print('$v: LIDO', {k:s[k] for k in list(s)[:6]})
except Exception as e: print('$v: FALHOU', str(e)[:100])
" 2>/dev/null
done
