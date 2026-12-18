def checkout(state, action):
    """
    Handle equipment checkout.
    """
    required_keys = {'op', 'id', 'sku', 'borrower'}
    if not all(key in action for key in required_keys):
        return 400, state, {'error': 'Missing required field'}
    
    op = action['op']
    id_ = action['id']
    sku = action['sku']
    borrower = action['borrower']
    
    if not all(isinstance(x, str) for x in [op, id_, sku, borrower]):
        return 400, state, {'error': 'Invalid field type'}
    
    if not all(len(x) > 0 and len(x) <= 40 for x in [op, id_, sku, borrower]):
        return 400, state, {'error': 'Field exceeds 40 characters'}
    
    if sku not in state['items']:
        return 404, state, {'error': 'Unknown SKU'}
    
    capacity = state['items'][sku]
    loan_count = sum(1 for loan in state['loans'].values() if loan['sku'] == sku)
    available = capacity - loan_count
    
    if available <= 0:
        return 409, state, {'error': 'No unit available'}
    
    new_loan_id = id_
    new_loan = {'sku': sku, 'borrower': borrower}
    
    new_state = state.copy()
    new_state['loans'][new_loan_id] = new_loan
    new_state['items'][sku] = available
    
    return 201, new_state, {'loan': {'sku': sku, 'borrower': borrower}}


def return_item(state, action):
    """
    Handle equipment return.
    """
    required_keys = {'op'}
    if not all(key in action for key in required_keys):
        return 400, state, {'error': 'Missing required field'}
    
    op = action['op']
    id_ = action.get('id')
    
    if not isinstance(op, str) or not isinstance(id_, str):
        return 400, state, {'error': 'Invalid field type'}
    
    if not (len(op) > 0 and len(op) <= 40) or not (len(id_) > 0 and len(id_) <= 40):
        return 400, state, {'error': 'Field exceeds 40 characters'}
    
    if id_ not in state['loans']:
        return 404, state, {'error': 'Unknown loan ID'}
    
    new_state = state.copy()
    del new_state['loans'][id_]
    
    # Update item capacity: add back one unit
    loan = new_state['loans'].get(id_)  # This will be None now, so we don't use it
    # Instead, we need to update the item capacity based on the SKU
    sku = state['loans'][id_]['sku']
    if sku in new_state['items']:
        new_state['items'][sku] += 1
    
    return 200, new_state, {'returned': id_}
