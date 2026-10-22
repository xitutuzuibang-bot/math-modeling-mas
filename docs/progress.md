# SDD ledger — plan: docs/implementation-plan.md

2026-10-21: requirements and latest user correction recorded in docs/design.md.

Ruling: interpret the latest direct request to discover and put skills into agents as authorization to create a concrete local integration package now; preserve full-contest performance evaluation as pending — avoids another abstract proposal — cost if wrong: local, reversible package may need restructuring.

Ruling: parent workspace is not a Git repository; use a new dedicated project directory and preserve this ledger rather than invent Git commits/worktrees — cost if wrong: no Git history until explicitly initialized.

Pre-flight: CLI consumes registry/skills.json and registry/agents.json produced by vendoring; packet paths must point to complete local packages, not upstream links. Source-lock hashes cover downloaded bytes; generated role files are local project artifacts.

Task 1: complete — missing implementation observed first; real file/routing tests implemented and passed. Additional missing-root-entry and missing-protocol tests observed FAIL, then implementation passed 12/12. Evidence: docs/evidence/tests-initial.txt.

Task 1: Ruling: test fixture write_text translated LF to CRLF on Windows while expected hash described LF bytes; reproduce with minimal write/read probe, fix fixtures to write_bytes, preserve byte-exact production integrity — cost if wrong: regression fixtures may not model text-editor newline changes, which correctly remain hash mismatches.

Task 2: complete — 39 full skill directories, 402 original resources plus four license files pinned and Git-blob/SHA-256 verified. Actual registry references validate without errors; entry-file relative Markdown link scan found zero missing targets (heuristic scope recorded).

Task 3: role entry/protocol/workflow/templates written; actual packet generation succeeded for data and verifier; fresh-context exercises running. All downloads are knowledge resources, not automatic dependency installation.

Task 3: complete — both fresh-context exercises actually loaded local skills and produced scoped artifacts; controller read their code and reran it. Integer enumeration/exact certificate/SymPy all passed; EDA found one missing target and one cross-split entity with conditional interpretation, original input unchanged. Not a contest benchmark.

Final review: one fresh-context whole-package review; three Important and one initially Minor, no Critical. Review scope and outcomes: docs/review-report.md.

Final: Ruling: regrade upstream path-prefix migration from Minor to Important — copied documented commands point to nonexistent paths and can block actual skill execution, so add a resolver plus boundary tests in this fix pass — cost if wrong: one small maintenance CLI command beyond prose-only adaptation.

Final: fixed Windows CLI Unicode transport — test_cli_roundtrips_non_ascii_path_through_ascii_pipe RED→GREEN; ASCII JSON protocol preserves parsed paths, suite 21/21.

Final: fixed unlocked sidecar/script and license omissions — test_unlocked_reference_and_new_script_are_rejected and test_source_license_must_be_locked RED→GREEN, suite 21/21.

Final: fixed empty/malformed registries and missing required role — empty registry, missing required role and binding type regressions RED→GREEN, suite 21/21. All 8 production roles declared required.

Final: fixed upstream resource-prefix mapping — resolution and cross-skill boundary tests RED→GREEN, suite 21/21; actual convert_units.py path resolved without executing it.

Final: Ruling: reviewer did not judge all optional runtime paths — retain explicit not-tested status, do not install or advertise them all as ready — cost if wrong: a later task may need environment setup before computation.

Final: Ruling: reviewer did not judge historical-contest performance or comparative benefit — keep both not_run and deliver only evidenced integration claims — cost if wrong: no basis yet to promise contest quality or resource advantage.

Final: Ruling: reviewer did not re-download every upstream file — retain pinned source, Git blob and SHA-256 evidence without claiming independent supply-chain certification — cost if wrong: local validation alone cannot detect a compromised trusted source.

Task 4: complete — important findings fixed in one pass with failing regressions and green whole suite. No deferred minors. No Git repository was created and no files were pushed; permanent project ledger retained because there is no Git history to recover it from.

## 2026-10-22 writing/visual extension

User explicitly requested mandatory shuorenhua, outline before prose, rich meaningful 3D and muted palettes, more bound agents and reference-PDF layout. Current plan: docs/writing-visual-upgrade-plan.md. Exact PDF authorization supersedes the earlier sealed-folder restriction for that file alone; no directory traversal.

Extension: added 11 skills (local shuorenhua, 7 Three.js, PyVista, Blender rendering/validation), 4 agents and persistent bindings; total50/12, lock508. Four writing guard tests RED→GREEN; full suite25/25. Normal source files remain unchanged and licenses retained.

Extension: real style-editor exercise passed text fidelity and hash checks. New visual role independently viewed six figures and found correctable design issues; controller fixed them and regenerated six3D plus an unoccluded2D companion. Explicitly synthetic, not drying-model results. Actual backend Matplotlib; optional backends not run.

Extension: reference-derived template compiled with localXeLaTeX after built-in preview failed due sandbox initialization; two-page skeleton only, not manuscript completion.

Extension final review: fresh-context reviewer found noCritical/Important, twoMinors deferred. Real configuration was manually tested; current paths work.

Extension: minor (deferred): portable shuorenhua rebuild from vendored fallback can lose original README→SOURCE-NOTES mapping for optional human-corpus evaluation notes.

Extension: minor (deferred): automated writing tests use fixtures rather than also binding to actual writer/style_editor registry; current production fields and behavior separately checked.

Extension: Ruling: reviewer did not independently read the sealed reference PDF — rely on controller's explicit-file read, page renders and layout inventory without claiming external style certification — cost if wrong: layout interpretation may need adjustment.

Extension: Ruling: reviewer did not rerun optional render backends or all imagery — retain exact Matplotlib source/manifest and controller plus visual-role reviews, not a blanket renderer certification — cost if wrong: a later backend can require setup and tuning.

Extension: Ruling: complete-manuscript/contest performance and color-vision/print checks remain unexecuted — label scope explicitly rather than infer success from examples — cost if wrong: later whole-paper layout and scientific validation may surface new issues.
