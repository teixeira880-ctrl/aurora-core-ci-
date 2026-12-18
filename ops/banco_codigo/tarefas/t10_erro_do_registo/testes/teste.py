from dados import preparar
r = preparar({"input_ids": [[1, 2, 3]], "attention_mask": [[1, 1, 1]], "labels": [[-100, 2, 3]]})
assert r == {"input_ids": [1, 2, 3], "attention_mask": [1, 1, 1], "labels": [-100, 2, 3]}, r
r = preparar({"input_ids": [[[4, 5]]]})
assert r == {"input_ids": [4, 5], "attention_mask": [1, 1], "labels": [4, 5]}, r
r = preparar({"input_ids": [7, 8, 9], "attention_mask": [1, 1, 0]})
assert r == {"input_ids": [7, 8, 9], "attention_mask": [1, 1, 0], "labels": [7, 8, 9]}, r
r = preparar({"input_ids": (1, 2)}); assert r["input_ids"] == [1, 2] and all(type(x) is int for x in r["input_ids"])
print("OK")
