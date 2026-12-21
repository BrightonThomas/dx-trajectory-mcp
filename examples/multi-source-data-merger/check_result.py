"""Small demonstration checker for the supplied customer-merge fixtures."""

import argparse
import json
from pathlib import Path

EXPECTED = [
    {"customer_id": "c001", "full_name": "Alice Thomas", "email": "alice@example.com"},
    {"customer_id": "c002", "full_name": "Bob Jones", "email": "bob.new@example.com"},
    {"customer_id": "c003", "full_name": "Chloe Lee", "email": "chloe.new@example.com"},
    {"customer_id": "c004", "full_name": "Dina Wong", "email": "dina@example.com"},
    {"customer_id": "c005", "full_name": "Eli Patel", "email": "eli@example.com"},
    {"customer_id": "c006", "full_name": "Farah Khan", "email": "farah@example.com"},
]


def validate(records):
    if records != EXPECTED:
        raise ValueError("Merged records differ from the expected normalized, deduplicated, sorted customers.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).parent / "output" / "merged.jsonl")
    args = parser.parse_args()
    try:
        records = [json.loads(line) for line in args.output.read_text(encoding="utf-8").splitlines()
                   if line.strip()]
        validate(records)
    except (OSError, ValueError) as error:
        raise SystemExit(f"FAIL: {error}") from error
    print("PASS: all 6 merged customers match the expected output.")


if __name__ == "__main__":
    main()
