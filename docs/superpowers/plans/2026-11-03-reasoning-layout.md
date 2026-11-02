# Reasoning and layout hardening implementation plan

> For agentic workers: use focused parallel implementation and independent review. User explicitly requested plan followed by subagent execution.

**Goal:** Make substantive research evidence and final-document visual quality reviewable and enforceable.
**Architecture:** Extend existing Python gates with focused modules. Keep semantic judgement separate from machine checks; never equate field presence with reasoning correctness.
**Tech Stack:** Python unittest, PyMuPDF, existing LaTeX template; no new dependencies.
**Spec:** User requirements in this conversation: conclusion-level reasoning, official format, baseline/ablation, strong abstract, adversarial checks; this plan specializes these existing authorized requirements.

## Constraints and choices
- Preserve one root README, existing results, official-rule provenance, and unverified status.
- Prefer evidence-linked review gates over longer prompts or more redundant roles.
- Official compliance and visual quality are separate. Never invent current official rules.
- No guaranteed mathematical correctness from schema checks; human semantic review remains explicit.
- Work directly on clean authorized repository with nonoverlapping agent ownership; no destructive operations.

## Review focus
- Filled but generic prose masquerading as evidence.
- Stale evidence and reviews after PDF/research edits.
- Embedded images/vector tables outside margins despite compliant text.
- New gates implemented but bypassed by existing delivery/role entry points.
- Legacy fixtures silently accepted as new-policy runs.

## Tasks
- [x] Research agent: create tools/reasoning_depth.py, tests/test_reasoning_depth.py, templates/reasoning-dossier.json, docs/reasoning-depth.md. API check_reasoning_depth(root, dossier, ledger) returns passed/errors. Bind all critical claims, candidate comparisons, key steps, tests and limitations to real hashed evidence; require explicit semantic review. Test missing/duplicated claims, stale files, pending review, empty evidence, positive specimen. Do not modify shared quality_gates.py.
- [x] Format agent: create tools/layout_quality.py, tests/test_layout_quality.py, templates/layout-review.json, docs/layout-quality.md; improve templates/paper/main.tex. API check_layout_quality(root, spec) returns passed/errors. Inspect actual PDF image/drawing bounds with explicit exclusions and hash-bound visual review, keeping official rules separate. Test graphical overflow and stale/pending review plus valid fixture. Do not modify shared quality_gates.py.
- [x] Root integration: connect new gates into explicit schema v3 delivery policy, templates and CLI; retain explicit historical v1/v2 support only. Update agents and workflow to generate artifacts before release. Add integration failure test.
- [x] Review agent: read-only independent audit, challenge implementation and integration; root fixes substantive findings.
- [x] Verify: targeted tests, entire unittest suite, mm validate, git diff --check; record results and limitations, commit and push authorized GitHub repository.


## Execution evidence (2026-11-03)

- Two implementation agents and one independent review agent; primary integrated and reviewed final artifacts.
- Full unittest suite: 115 tests passed. Registry validation passed; diff whitespace check passed.
- Positive v3 delivery specimen plus missing gates, stale research, wrong PDF, weaker layout margins, cross-run writing, wrong abstract ledger and legacy release regressions covered.
- Review corrected selected-baseline rejection, freshly reviewed pending claims, stale layout-policy reuse, and dossier/ledger confusion.
- XeLaTeX: skeleton 2 pages and synthetic table/equation/paired-vector specimen 3 pages compiled and rendered; reviewed by implementation agent and primary. No overfull/underfull boxes. Skeleton placeholder bibliography/caption warnings remain expected.
- No new real contest solution or comparative quality experiment ran. Machine checks cannot establish semantic review honesty or mathematical truth; future real-paper quality is unmeasured.
