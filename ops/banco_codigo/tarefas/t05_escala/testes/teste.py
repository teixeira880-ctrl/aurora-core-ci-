from escala import escala
assert escala("cota 1/37 ... Chambre 15,10 m² ... ÉCHELLE 1/100") == 100
assert escala("Planta RDC  Escala 1:50  cota 1:3") == 50
assert escala("PLAN DE MASSE echelle : 1/200") == 200
assert escala("SCALE 1 : 1000") == 1000
assert escala("pente 1/37 et 1/43") is None
assert escala("rapport 1:100 sans mot") == 100
assert escala("") is None and escala(None) is None
assert escala("Esc. 1/20 détail") == 20
print("OK")
