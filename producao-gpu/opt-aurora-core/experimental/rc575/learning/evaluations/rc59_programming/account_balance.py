def account_balance(entries):
    balance_map = {}
    for account_id, amount in entries:
        balance_map[account_id] = balance_map.get(account_id, 0) + amount
    
    return [(account_id, balance_map[account_id]) for account_id in sorted(balance_map.keys())]
