"""DWG passa a ser lido como DXF (conversão local LibreDWG, como no ConstruPilot)."""
import sys
U = "/opt/aurora/core/aurora_unified/"
def troca(p, a, b):
    s = open(U + p).read()
    if b in s: print("já:", p); return
    assert s.count(a) == 1, "padrão não encontrado em " + p + ": " + a[:50]
    open(U + p, "w").write(s.replace(a, b)); print("ok:", p)
troca("file_readers.py", 'READ_KINDS = ("text", "json", "xml", "docx", "xlsx", "xls", "dxf", "rvt",',
      'READ_KINDS = ("text", "json", "xml", "docx", "xlsx", "xls", "dxf", "dwg", "rvt",')
troca("file_readers.py", '    elif kind == "dxf": r = read_dxf(raw)\n',
      '    elif kind == "dxf": r = read_dxf(raw)\n'
      '    elif kind == "dwg":   # DWG → DXF local e gratuito (LibreDWG, processo separado), depois o leitor de DXF\n'
      '        import dwg_libredwg\n'
      '        dxf, est = dwg_libredwg.dwg_to_dxf(raw); r = read_dxf(dxf)\n'
      '        r.setdefault("summary", {})["convertido_de"] = "DWG (LibreDWG local)"\n'
      '        r.setdefault("limits", []).append("DWG convertido localmente para DXF (LibreDWG); confirme cotas críticas no original.")\n')
troca("orchestrator.py", 'READ_KINDS = ("text", "json", "xml", "docx", "xlsx", "xls", "dxf", "rvt",',
      'READ_KINDS = ("text", "json", "xml", "docx", "xlsx", "xls", "dxf", "dwg", "rvt",')
