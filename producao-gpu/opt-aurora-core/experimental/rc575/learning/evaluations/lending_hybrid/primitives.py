def valid_label(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 40
