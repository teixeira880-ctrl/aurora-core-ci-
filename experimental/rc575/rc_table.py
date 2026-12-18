"""Analyze local CSV tables with exact arithmetic and row provenance."""
import argparse
import csv
import hashlib
import io
import json
import re
from fractions import Fraction
from pathlib import Path

MAX_BYTES = 192 * 1024
MAX_ROWS = 1000
MAX_COLUMNS = 32
DECIMAL = re.compile(r"[+-]?[0-9]{1,30}(?:\.[0-9]{1,12})?")


def analyze(raw, operation, column=None, *, filter_column=None, equals=None):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_BYTES:
        raise ValueError("invalid CSV size")
    if operation not in ("count", "sum", "minimum", "maximum", "mean"):
        raise ValueError("unsupported operation")
    if (filter_column is None) != (equals is None):
        raise ValueError("supply both filter column and value")
    digest = hashlib.sha256(raw).hexdigest()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    try:
        headers = next(reader, [])
        if (not 1 <= len(headers) <= MAX_COLUMNS or len(set(headers)) != len(headers)
                or any(not name.strip() for name in headers)):
            raise ValueError("invalid or duplicate column names")
        value_column = headers.index(column) if operation != "count" else None
        selector = headers.index(filter_column) if filter_column is not None else None
        matched = []
        values = []
        end = reader.line_num
        for index, row in enumerate(reader, 1):
            start, end = end + 1, reader.line_num
            if index > MAX_ROWS or len(row) != len(headers):
                raise ValueError("too many rows or inconsistent row width")
            if selector is not None and row[selector] != equals:
                continue
            matched.append([start, end])
            if value_column is not None:
                cell = row[value_column].strip()
                if not DECIMAL.fullmatch(cell):
                    raise ValueError("numeric column contains an invalid cell")
                values.append(Fraction(cell))
    except csv.Error as error:
        raise ValueError("malformed CSV") from error
    metadata = {"source_sha256": digest, "matched_rows": matched, "operation": operation,
                "column": column, "filter_column": filter_column, "equals": equals}
    if not values and operation in ("minimum", "maximum", "mean"):
        return dict(metadata, status="abstained", reason="no matching rows")
    if operation == "count":
        result = len(matched)
    elif operation == "sum":
        result = sum(values)
    elif operation == "minimum":
        result = min(values)
    elif operation == "maximum":
        result = max(values)
    else:
        result = sum(values) / len(values)
    return dict(metadata, status="exact", value=str(result))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("table", type=Path)
    parser.add_argument("operation", choices=("count", "sum", "minimum", "maximum", "mean"))
    parser.add_argument("--column")
    parser.add_argument("--filter-column")
    parser.add_argument("--equals")
    args = parser.parse_args()
    with args.table.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    result = analyze(raw, args.operation, args.column, filter_column=args.filter_column,
                     equals=args.equals)
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
