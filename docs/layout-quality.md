# PDF layout quality review

This gate checks the delivered PDF and the completeness/freshness of an explicit visual review. It does not determine mathematical correctness or replace the separate official-format gate. The starting margins are a local design choice; use the applicable official template when supplied. Never cite these defaults as competition rules.

`tools.layout_quality.check_layout_quality(root, spec)` returns `passed`, `errors`, and, on successful parsing, an `objects` inventory. The outer delivery policy uses schema version 3; this individual review document uses `schema_version: 1`.

## Review schema

Start with `templates/layout-review.json`. Pending fields deliberately fail.

- `pdf`: workspace-relative `path` and exact file `sha256`. The delivery gate must also bind this path to the delivered paper.
- `content_bounds_pt`: **margins**, not absolute coordinates; `left`, `top`, `right`, `bottom` in PDF points (72 points/inch). All must be positive and leave a nonempty content rectangle. Derive them from the actual approved layout. They are not inferred from the paper's content.
- `abstract_pages`: nonempty distinct one-based page numbers for the actual abstract. These pages require a passed abstract check.
- `review`: `status: "passed"`, named `reviewer`, timezone-bearing ISO `reviewed_at`, current `pdf_sha256`, `content_sha256`, and `pages` containing every PDF page exactly once.
- Each page has `page`, nonempty observational `notes`, and `checks`: `readability`, `hierarchy`, `captions`, `tables`, `formulas`, `abstract`. Readability and hierarchy always require `passed`. Other checks allow `not_applicable` where the element is absent, except abstract on abstract pages; explain absence in notes. No automatic reviewer or automatic pass is supplied.

`review.content_sha256` is computed by `layout_quality.review_digest(spec)`: SHA-256 of UTF-8 JSON of all top-level fields except `review`, sorted keys, no ASCII escaping, compact separators. It binds the PDF reference, margins, abstract page declarations and exact exclusions to this review; any change requires fresh inspection and signing.

## Required visual work

Render the final PDF and inspect every page at readable zoom. Review the abstract as the reader's entry point: problem and approach, concrete verified results, answer to the question, limitations where needed, readable density and no accidental spillover. The reasoning gate owns evidence and quantitative validity.

Check heading hierarchy, consistent spacing, readable text, figure labels and legends, caption adjacency, table headers/units/precision and continuation, equation alignment/numbering/line breaks, collisions, clipped objects, blank gaps, and page transitions. Record specific observations or defects per page. Correct defects, rebuild and render again, then regenerate hashes and reviews. Hash updates alone are not a new visual review. Do not mark template checks passed without looking at the actual output.

## Automated bounds and narrow exceptions

PyMuPDF is already a project dependency. The checker reads actual text trace bounds, placed image bounds, and vector drawing bounds, including half stroke width. It uses a fixed 1-point numerical tolerance. Rotated pages fail pending normalization so unrotated extraction coordinates are never compared to the wrong page rectangle. Invalid PDF/input fails closed. The returned inventory and overflow errors supply object identifiers.

Page numbers, running headers, or decorative backgrounds can legitimately fall outside the content margins. Add an individually reviewed exclusion only for that exact object:

```json
{"page": 1, "kind": "drawing", "index": 0,
 "bbox": [0, 0, 595, 842], "purpose": "background",
 "reason": "Solid decorative background only; inspected rendered page for hidden content.",
 "reviewer": "actual reviewer", "pdf_sha256": "actual PDF SHA-256"}
```

`kind` is `text`, `image`, or `drawing`; `index` is zero-based within that kind on that page. `bbox` must match actual extraction bounds within 0.05 points. `purpose` is `background`, `header`, or `footer`; text cannot be excluded as a background. Headers and footers must lie outside the content area. Missing, duplicate, stale or broad unmatched exclusions fail. There are no whole-page/global ignore switches. Do not exempt substantive figures, tables, formulas or body text by calling them decoration.

## Limits and validation

Bounds detect overflow, not every visible defect. PDF clipping, overlapping content, miter stroke joins, transparency, tiny text and meaningless review prose require rendered visual inspection. A malicious or mistaken reviewer can falsely claim a pass; hashes prove file identity, not that an inspection occurred. The gate checks review structure, not aesthetic or semantic truth. The configurable margins must be independently consistent with official compliance; reducing them is not a legitimate repair.

Run `python -m unittest discover -s tests -p test_layout_quality.py`. Tests create actual PDFs and inject text/image/vector overflow, changed PDF bytes, stale or pending review, missing page/check coverage, invalid abstract status and mismatched exclusions. On restricted Windows hosts, set `TEMP` and `TMP` to an authorized workspace temporary directory before running tests if the system temporary directory denies writes.

The LaTeX skeleton is a draft, not a visually reviewed final paper. Compile it with the established XeLaTeX workflow, inspect the rendered pages, and retain the final review alongside the final PDF. Absence of a TeX toolchain must remain explicitly unverified.

## Template smoke verification (2026-11-03)

The revised compact title/full-width abstract and Chinese section numbering were compiled with XeLaTeX and both skeleton pages were rendered and inspected. An ignored synthetic smoke document in `runs/layout-hardening-smoke/populated.tex` exercises a wrapping three-line table, a split long equation and paired PDF vector panels. Its three rendered pages were inspected; the figure section starts on a deliberate new page to keep heading, panels and discussion together. Both logs contain no overfull/underfull boxes. The skeleton still warns about its intentionally empty bibliography and unused table-caption setup; the populated smoke has no warnings. These synthetic values are explicitly not research findings. This checks the sample layout, not arbitrary future manuscripts or official compliance.

The v3 delivery integration additionally requires the same PDF as the delivered artifact, abstract_pages=[1], and margins no weaker than the existing official-format profile (70.8 pt check boundary). This prevents re-signing a deliberately weakened layout policy to bypass graphic overflow. Updating applicable official rules requires updating both profiles together.
