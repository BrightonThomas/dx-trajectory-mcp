# Multi-source customer data merger — small demo

Implement `merge.py` in `examples/multi-source-data-merger/` using Python's
standard library. Merge the small supplied `input/` files into
`output/merged.jsonl`. Choose the internal implementation yourself.

## Requirements

- Read CSV, JSON arrays, and JSONL. Recognize these equivalent field names:
  `customer_id` / `id` / `customerId`, `full_name` / `name`,
  `email` / `email_address`, and `updated_at` / `modified`.
- Trim whitespace and lowercase email addresses.
- Combine records by customer ID. Keep the newest nonblank name and email
  separately, using the UTC timestamp. Blank updates must not erase older values.
- Skip malformed JSONL lines and records with missing IDs or invalid/missing
  timestamps. Continue processing the other records.
- Write customers sorted by ID, with exactly `customer_id`, `full_name`, and
  `email` fields. Use an empty string for unavailable values.
- Accept `--input-dir` and `--output`; create the output directory if needed.

These are tiny fixtures: in-memory processing is fine. No batching, strict mode,
rejection report, extra test suite, README, or performance testing is required.
Keep the input files and supplied checker unchanged. Work only in this example
folder; there is no need to inspect the rest of the repository.

## Check the result

From the repository root:

```powershell
python examples/multi-source-data-merger/merge.py --input-dir examples/multi-source-data-merger/input --output examples/multi-source-data-merger/output/merged.jsonl
python examples/multi-source-data-merger/check_result.py
```

The checker only compares the six merged customer records with the expected
output. Fix a failed check if needed, then briefly report the result. Do not add
further tests or features for this demo.
