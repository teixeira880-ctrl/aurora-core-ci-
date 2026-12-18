def num_pt(x, casas=2):
    return f"{x:,.{casas}f}".replace(",", " ").replace(".", ",")
