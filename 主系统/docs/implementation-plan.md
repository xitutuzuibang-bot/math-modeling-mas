# Skill integration implementation plan

> Agentic workers: use superpowers:executing-plans inline. Only research and final independent review are delegated.

Goal: deliver actual vendored skills attached to runnable agent instructions, not a link catalogue.

Architecture: pinned upstream skill directories plus a local role registry. A standard-library Python CLI validates integrity and emits bounded dispatch packets; Codex remains the actual agent host.

Tech stack: Python 3.11+ standard library, JSON, Markdown, host-native agent tools.

Spec: docs/design.md.

## Global constraints

- Exactly one README anywhere, at project root; upstream README files are retained as SOURCE-NOTES files with source mapping.
- Do not access H:/数学建模/封存文件，勿读.
- No global installation, no execution of downloaded third-party scripts, no fabricated runtime verification or human review.
- Version and hash all third-party source; preserve applicable license files.
- User wants current builder to discover and assign skills now.

## Tasks

### Task 1: Define and prove skill routing and validation contracts

Files: tests/test_runtime.py, tools/mm.py. Consumes registry JSON; produces validate(root), packet(root, role, skills, inputs, output), main().

- [x] Write tests for real packet construction, unassigned skill rejection, path containment, duplicate identifiers, corrupt files and missing sidecars.
- [x] Run before implementation; expected FAIL because tools/mm.py does not exist.
- [x] Implement local CLI and run whole suite; expected PASS.

### Task 2: Fetch and bind vetted skill packages

Files: tools/vendor_skills.py, skills/, registry/, references/licenses/, references/source-lock.json.

- [x] Pin sources, inspect licenses and package manifests, download selected full skill directories without executing them.
- [x] Bind each skill to relevant roles; record capability dependencies separately.
- [x] Validate SHA-256 and all consumed files, reject unknown skills and path escapes; expected zero errors.

### Task 3: Deliver agent behavior and actual usage

Files: README.md, system/, agents/, workflows/, templates/, docs/skill-assignment.md.

- [x] Write master entry, per-role contracts and per-task skill selection recipes.
- [x] Include actual dispatch packet command and tool mapping, evidence contracts, fallback and recovery.
- [x] Run real packet generation and a fresh-context role exercise.

### Task 4: Independent final review

- [x] Review entire local integration from fresh context against spec and plan.
- [x] Fix important findings with failing regression first; run full suite and integrity check.
- [x] Deliver actual file links and honest remaining evaluation limits.

## Review focus

1. Valid upstream packages with unsupported tools must not be represented as executable in this environment.
2. Skill cross-references and upstream scripts can require resources outside selected directories.
3. Unicode Windows paths and malformed registry data must not escape project boundaries.
4. Third-party promotional or paid-service instructions must not silently change competition outputs.
5. Structural validation must never be reported as full contest or comparative performance validation.

