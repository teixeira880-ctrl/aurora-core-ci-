from formato import num_pt
assert num_pt(1011.25) == "1 011,25", num_pt(1011.25)
assert num_pt(1042, 0) == "1 042"
assert num_pt(-1234567.891, 1) == "-1 234 567,9"
assert num_pt(0.5) == "0,50"
assert num_pt(999.999, 2) == "1 000,00"
print("OK")
