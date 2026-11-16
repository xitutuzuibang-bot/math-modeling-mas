# Checking date and text layouts

Numeric time grids remain supported unchanged. For official CSV/XLSX layouts with dates, interval labels or grouped row labels, declare `row_keys` instead of `time` on the sheet. This validates the actual cells and row order; it does not replace a numerical or scientific audit.

```json
{
  "name": "schedule",
  "columns": 3,
  "header": ["date", "interval", "energy"],
  "precision_decimals": 4,
  "row_keys": [
    {"column": 0, "type": "date", "values": ["2030-02-01", null]},
    {"column": 1, "type": "text", "values": ["0:00-4:00", "4:00-8:00"]}
  ],
  "numeric_columns": [2]
}
```

Indices are zero-based. `date` accepts ISO dates and Excel date/datetime cells at midnight; nonzero clock times, serial numbers and ambiguous locale strings fail. `text` compares exact strings. Explicit nulls represent blank grouping cells and are not forward-filled silently. All key sequences must have the same length. Empty sequences explicitly specify zero event rows. Missing, extra or reordered rows fail.

Every non-key column is numerical. `numeric_columns` may be omitted (inferred as the complement) or must exactly list that complement. Text labels therefore need their own keys; selecting only convenient numeric columns cannot bypass validation. `time` and `row_keys` are mutually exclusive. Existing precision checks apply to numerical cells.

Construct expected keys from the locked question/date range and independently verified source results, never by copying the delivered workbook. Sparse-event keys can be resolved after computation, retaining the pre-solve event rule and the derivation provenance. Exact label checks are not a claim that an interval's computed quantity is correct: use a separately reconstructed ledger for that.
