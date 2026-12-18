def handle(state, action):
    """
    Pure business endpoint for a local equipment lending app.
    """
    if 'op' not in action:
        return {
            'status': 400,
            'state': state,
            'data': 'Missing operation in action'
        }
    
    op = action['op']
    
    if op == 'checkout':
        result = policy.checkout(state, action)
        return {
            'status': result[0],
            'state': result[1],
            'data': result[2]
        }
    
    elif op == 'return':
        result = policy.return_item(state, action)
        return {
            'status': result[0],
            'state': result[1],
            'data': result[2]
        }
    
    else:
        return {
            'status': 400,
            'state': state,
            'data': f'Unknown operation: {op}'
        }

# Ensure policy module is imported
import policy
