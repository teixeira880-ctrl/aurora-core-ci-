def preparar(exemplo):
    return {"input_ids": exemplo["input_ids"], "attention_mask": exemplo.get("attention_mask"), "labels": exemplo.get("labels")}
