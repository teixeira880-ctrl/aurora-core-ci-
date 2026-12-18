def inventory_deficits(rows):
    deficits = []
    for sku, stock, reserve in rows:
        if stock < reserve:
            deficit = reserve - stock
            deficits.append((sku, deficit))
    
    # Sort by largest deficit first, then lexicographically by SKU
    deficits.sort(key=lambda x: (-x[1], x[0]))
    
    return deficits
