"""Merge customer records from CSV, JSON arrays, and JSONL files."""

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path


ALIASES = {
    "customer_id": ("customer_id", "id", "customerId"),
    "full_name": ("full_name", "name"),
    "email": ("email", "email_address"),
    "updated_at": ("updated_at", "modified"),
}


def first_value(record, names):
    for name in names:
        if name in record and record[name] is not None:
            return record[name]
    return ""


def parse_timestamp(value):
    value = str(value).strip()
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def records_from_file(path):
    try:
        if path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as source:
                yield from csv.DictReader(source)
        elif path.suffix.lower() == ".json":
            with path.open("r", encoding="utf-8") as source:
                records = json.load(source)
            if isinstance(records, list):
                yield from (record for record in records if isinstance(record, dict))
        elif path.suffix.lower() == ".jsonl":
            with path.open("r", encoding="utf-8") as source:
                for line in source:
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(record, dict):
                        yield record
    except (OSError, json.JSONDecodeError):
        return


def merge(input_dir):
    customers = {}
    for path in sorted(input_dir.iterdir()):
        if path.suffix.lower() not in {".csv", ".json", ".jsonl"} or not path.is_file():
            continue
        for record in records_from_file(path):
            customer_id = str(first_value(record, ALIASES["customer_id"])).strip()
            updated_at = parse_timestamp(first_value(record, ALIASES["updated_at"]))
            if not customer_id or updated_at is None:
                continue

            customer = customers.setdefault(customer_id, {
                "full_name": (None, ""),
                "email": (None, ""),
            })
            for field in ("full_name", "email"):
                value = str(first_value(record, ALIASES[field])).strip()
                if field == "email":
                    value = value.lower()
                if value and (customer[field][0] is None or updated_at >= customer[field][0]):
                    customer[field] = (updated_at, value)

    return [
        {
            "customer_id": customer_id,
            "full_name": fields["full_name"][1],
            "email": fields["email"][1],
        }
        for customer_id, fields in sorted(customers.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    records = merge(args.input_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
