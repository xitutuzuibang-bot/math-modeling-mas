# Source-bound PDF format for delivery v5

The delivery bundle links `official_format`, `self_audit`, `abstract_brief` and `layout_quality`. Use the applicable contest year and submission scope in `official_format.rules_year` and `official_format.rules_scope`. Record the organizer's HTTPS URL and keep its PDF or UTF-8 text snapshot at `rules_snapshot.path` with its SHA-256. Include that same path and hash in `self_audit.review.files`. Retain the delivered paper path, body and appendix page boundaries, marker lists, support archive information and manual reviews in `official_format`.

In `self_audit.requirements`, add one applicable typed row per rule using the same `scope` string as `official_format.rules_scope`. The fields `requirement_id`, `content`, `measure`, `basis`, `source`, `scope`, `confirmation`, `result` and `overrides` retain their self-audit meanings. Set `format_rule` and `parameters` as follows.

| `format_rule` | `parameters` |
| --- | --- |
| `paper_size` | `width_pt`, `height_pt` and `tolerance_pt` in PDF points. Use the applicable dimensions and allowed tolerance. |
| `margins` | Minimum `left`, `top`, `right` and `bottom` in PDF points. |
| `abstract_page` | `page`, the positive one-based physical PDF page of the abstract. |

For example, an official source for a synthetic contest might specify the abstract on the second physical page.

```json
{
  "requirement_id": "FMT-ABSTRACT-PAGE",
  "content": "The abstract begins on the second physical page.",
  "measure": "Inspect the abstract marker and text on the second physical PDF page.",
  "basis": "official_confirmed",
  "source": "inputs/official-rules.txt#electronic-paper",
  "source_excerpt": "The abstract begins on the second physical page.",
  "scope": "Synthetic contest 2025 electronic paper",
  "confirmation": "confirmed",
  "result": "pass",
  "overrides": [],
  "format_rule": "abstract_page",
  "parameters": {"page": 2}
}
```

Use the exact snapshot path before the `#` locator. The gate reads the hashed file and matches `source_excerpt` with whitespace normalized. The reviewer confirms the source's authenticity, the scope and year, the meaning of the cited passage, and its translation into the typed parameters. An extractable excerpt establishes a binding to the retained text.

When verified official material is silent for a rule in this scope, a confirmed `user` row may supply the parameters. Point its `source` and `source_excerpt` to a separate hashed user instruction in `review.files`. Add `official_silence` with `source` and `source_excerpt` identifying the reviewed coverage or statement in the official snapshot that supports the finding of silence. Record the user's target and any overridden requirement IDs in the audit. The gate reports `basis: "user"` for this check. A locked official rule takes precedence. An applicable official candidate, an absent rule or unbound confirmation appears in `pending_rules` and prevents formal delivery. Multiple confirmed rules of the same precedence for the same item are a conflict.

The checker reads each delivered PDF page for dimensions and content margins. Layout review checks the same PDF for images, drawings and text using `content_bounds_pt` at least as strict as the confirmed margins. Use layout schema 3 and set `abstract_pages` to a one-item list with the confirmed physical page. Use abstract brief schema 3 and put that page in `abstract_page` before hashing the reviewed brief. The abstract's planned sentences and numeric abstract mentions must be on that page. Set `body_start_page` to the following page and `appendix_start_page` to the actual appendix page.

Set the layout measurement's target fraction, tolerance and source for the actual run. A user's five-sixths occupancy preference can be recorded with `basis: "user"` and its source. The layout gate measures the selected visible title and abstract text in the PDF. If a confirmed sourced override permits a deviation, `target_met` still records the measured outcome.

The format gate retains file size, prohibited pages and headings, appendix, identity, support material and manual review checks. Historical inspection with `allow_legacy=True` uses the existing historical profile. A passing format check is one component of v5 delivery.
