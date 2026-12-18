from primitives import valid_label

def checkout(state, action):
    # Validate labels
    if not valid_label(action.get("id")) or not valid_label(action.get("sku")) or not valid_label(action.get("borrower")):
        return state, {"error": "invalid label"}, 400
    
    # Extract values
    sku = action["sku"]
    id = action["id"]
    borrower = action["borrower"]
    
    # Check if sku exists and has capacity
    if sku not in state["items"]:
        return state, {"error": "unknown sku"}, 404
    
    capacity = state["items"][sku]
    active_loans = state["loans"].get("active", {})
    
    # Check if duplicate loan id exists
    if id in active_loans:
        return state, {"error": "duplicate loan id"}, 409
    
    # Check if active loan count for sku reaches capacity
    active_count = active_loans.get(sku, 0)
    if active_count >= capacity:
        return state, {"error": "sku at capacity"}, 409
    
    # Create new loan
    new_loan = {
        "sku": sku,
        "borrower": borrower,
        "id": id
    }
    
    # Create a copy of loans
    new_loans = state["loans"].copy()
    
    # Insert the new loan into active loans
    active_loans[sku] = new_loan
    new_loans["active"] = active_loans
    
    # Return success response
    return (
        {
            "items": state["items"],
            "loans": new_loans
        },
        {"loan": new_loan},
        201
    )

from primitives import valid_label

def return_item(state, action):
    if not isinstance(action, dict) or 'op' not in action or 'id' not in action:
        return (400, state, {'error': 'invalid input: missing op or id'})
    
    if action['op'] != 'return':
        return (400, state, {'error': 'invalid op: must be return'})
    
    id = action['id']
    if not valid_label(id):
        return (400, state, {'error': 'invalid id label'})
    
    if id not in state['loans']:
        return (404, state, {'error': 'loan not found'})
    
    # Create a copy of loans to avoid mutating original state
    loans_copy = state['loans'].copy()
    del loans_copy[id]
    
    # Return 200 with original items and updated loans
    new_state = state.copy()
    new_state['loans'] = loans_copy
    
    return (200, new_state, {'returned': id})
