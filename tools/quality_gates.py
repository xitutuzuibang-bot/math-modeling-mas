"""Reusable, fail-closed gates for contest requirements and numerical evidence.

The requirements gate reads actual CSV/XLSX rows. A prior agent's pass claim is
never substituted for checking the delivered file. This module uses the standard
library except for openpyxl when an XLSX artifact is specified.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import subprocess
import sys


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def within(root, value):
    root = Path(root).resolve()
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"path outside workspace: {value}")
    return path


def _expected_times(spec):
    start, stop, step = (spec.get(k) for k in ("start", "stop", "step"))
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (start, stop, step)):
        raise ValueError("time start/stop/step must be finite numbers")
    if step <= 0 or stop < start:
        raise ValueError("invalid time interval or step")
    count = math.floor((stop - start) / step + 1e-10) + 1
    if count > 2_000_000:
        raise ValueError("time grid too large for this gate")
    times = [start + i * step for i in range(count)]
    if spec.get("include_stop", False) and not math.isclose(times[-1], stop, rel_tol=0, abs_tol=1e-8):
        times.append(stop)
    return times


def _check_rows(rows, sheet_spec, label, errors):
    header = next(rows, None)
    if header is None:
        errors.append(f"{label}: empty sheet")
        return
    columns = sheet_spec.get("columns")
    if columns is not None and len(header) != columns:
        errors.append(f"{label}: columns {len(header)} != {columns}")
    wanted = sheet_spec.get("header")
    if wanted is not None and [str(v) if v is not None else "" for v in header[:len(wanted)]] != wanted:
        errors.append(f"{label}: header mismatch")
    space = sheet_spec.get("space")
    if space:
        expected_space = _expected_times(space)
        offset = space.get("header_offset", 1)
        observed = header[offset:offset + len(expected_space)]
        if len(observed) != len(expected_space) or any(
            not isinstance(value, (int, float)) or not math.isclose(value, target, rel_tol=0, abs_tol=space.get("tolerance", 1e-8))
            for value, target in zip(observed, expected_space)
        ):
            errors.append(f"{label}: spatial header mismatch")
    expected = _expected_times(sheet_spec["time"]) if "time" in sheet_spec else None
    row_count = 0
    for row_count, row in enumerate(rows, 1):
        if columns is not None and len(row) != columns:
            errors.append(f"{label}: row {row_count} columns {len(row)} != {columns}")
            break
        precision = sheet_spec.get("precision_decimals")
        if precision is not None:
            scale = 10 ** precision
            bad_value = False
            for value in row[1:]:
                if value is None or value == "":
                    continue
                try:
                    numeric = float(value)
                except (TypeError, ValueError):
                    errors.append(f"{label}: nonnumeric/nonfinite data at row {row_count}")
                    bad_value = True
                    break
                if not math.isfinite(numeric):
                    errors.append(f"{label}: nonnumeric/nonfinite data at row {row_count}")
                    bad_value = True
                    break
                if not math.isclose(numeric * scale, round(numeric * scale), rel_tol=0, abs_tol=1e-5):
                    errors.append(f"{label}: precision exceeds {precision} decimals at row {row_count}")
                    bad_value = True
                    break
            if bad_value:
                break
        if expected is not None:
            if row_count > len(expected):
                errors.append(f"{label}: time grid has extra rows")
                break
            try:
                actual = float(row[sheet_spec.get("time_column", 0)])
            except (IndexError, TypeError, ValueError):
                errors.append(f"{label}: nonnumeric time at row {row_count}")
                break
            if not math.isfinite(actual) or not math.isclose(actual, expected[row_count - 1], rel_tol=0, abs_tol=sheet_spec.get("time_tolerance", 1e-7)):
                errors.append(f"{label}: time mismatch at row {row_count}: {actual} != {expected[row_count - 1]}")
                break
    if expected is not None and row_count != len(expected):
        errors.append(f"{label}: rows {row_count} != {len(expected)}")
    if "rows" in sheet_spec and row_count != sheet_spec["rows"]:
        errors.append(f"{label}: rows {row_count} != {sheet_spec['rows']}")


def _check_artifact_plan(item, errors, require_concrete):
    label = item.get("path", "<missing path>")
    fmt = item.get("format", Path(label).suffix.lower().lstrip("."))
    if not label or fmt not in ("csv", "xlsx", "pdf", "json", "txt", "py", "zip"):
        errors.append(f"{label}: missing path or unsupported format")
        return
    specs = item.get("sheets", []) if fmt == "xlsx" else [item] if fmt == "csv" else []
    if fmt == "xlsx" and (not specs or len({s.get("name") for s in specs}) != len(specs)):
        errors.append(f"{label}: missing/duplicate sheet declarations")
    if fmt == "pdf" and item.get("table_captions"):
        checks = item.get("table_checks", [])
        if {entry.get("caption") for entry in checks} != set(item["table_captions"]):
            errors.append(f"{label}: every table caption needs a row/content check")
        for entry in checks:
            if not entry.get("row_labels") or not isinstance(entry.get("min_numeric_cells"), int) or entry["min_numeric_cells"] < 1:
                errors.append(f"{label}: table {entry.get('caption')} needs row labels and cell count")
    for spec in specs:
        part = f"{label}/{spec.get('name', 'csv')}"
        if not isinstance(spec.get("columns"), int) or spec["columns"] < 1:
            errors.append(f"{part}: positive columns required")
        time = spec.get("time", {})
        if not isinstance(time.get("start"), (int, float)) or not isinstance(time.get("step"), (int, float)) or time["step"] <= 0:
            errors.append(f"{part}: time start/step required")
        if require_concrete or "stop" in time:
            try:
                _expected_times(time)
            except (TypeError, ValueError) as exc:
                errors.append(f"{part}: {exc}")
        elif not time.get("stop_policy"):
            errors.append(f"{part}: numeric stop or stop_policy required")
        if spec.get("space"):
            try:
                _expected_times(spec["space"])
            except (TypeError, ValueError) as exc:
                errors.append(f"{part}: invalid space grid: {exc}")
        if "precision_decimals" in spec and (not isinstance(spec["precision_decimals"], int) or spec["precision_decimals"] < 0):
            errors.append(f"{part}: invalid precision")


def _check_paper_tables(paper_text, item, label, errors):
    normalized = " ".join(paper_text.split())
    for entry in item.get("table_checks", []):
        caption = " ".join(entry["caption"].split())
        found = False
        for match in re.finditer(re.escape(caption), normalized):
            tail = normalized[match.end():match.end() + entry.get("max_chars", 2500)]
            next_table = re.search(r"表\s*[1-9][0-9]*\s", tail)
            if next_table:
                tail = tail[:next_table.start()]
            numeric_cells = len(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", tail))
            if all(str(row) in tail for row in entry["row_labels"]) and numeric_cells >= entry["min_numeric_cells"]:
                found = True
                break
        if not found:
            errors.append(f"{label}: missing table body/rows for {caption}")


def check_requirements(root, manifest, *, require_artifacts=True):
    """Validate every declared artifact against the same pre-solve requirements."""
    root = Path(root).resolve()
    errors = []
    if not manifest.get("artifacts") or not manifest.get("problem"):
        errors.append("requirements need problem and nonempty artifacts")
    questions = manifest.get("questions", [])
    if not questions or len(questions) != manifest.get("question_count"):
        errors.append("question_count or question list missing/inconsistent")
    ids = [str(q.get("id")) for q in questions]
    if len(ids) != len(set(ids)):
        errors.append("duplicate question ids")
    artifact_ids = {item.get("requirement_id") for item in manifest.get("artifacts", [])}
    precision_by_requirement = {}
    paper_captions = {caption for item in manifest.get("artifacts", []) if item.get("format") == "pdf" for caption in item.get("table_captions", [])}
    for question in questions:
        label = question.get("id", "<unnamed>")
        if not all(question.get(k) for k in ("source_basis", "quantities", "time", "space", "artifact_ids")) or not isinstance(question.get("paper_tables"), list):
            errors.append(f"question {label}: incomplete source/quantity/time/space/artifact/paper declaration")
        if "precision_decimals" not in question:
            errors.append(f"question {label}: precision undeclared")
        for identifier in question.get("artifact_ids", []):
            precision_by_requirement[identifier] = question.get("precision_decimals")
            if identifier not in artifact_ids:
                errors.append(f"question {label}: missing declared artifact {identifier}")
        for caption in question.get("paper_tables", []):
            if caption not in paper_captions:
                errors.append(f"question {label}: missing declared paper table {caption}")
    source = manifest.get("source")
    if not source or not source.get("path") or not source.get("sha256"):
        errors.append("question source path and sha256 required")
    else:
        try:
            path = within(root, source["path"])
            if not path.is_file() or sha256(path) != source["sha256"]:
                errors.append("question source missing or hash changed")
            elif manifest.get("source_question_pattern"):
                if path.suffix.lower() != ".pdf":
                    errors.append("source question pattern requires PDF source")
                else:
                    from pypdf import PdfReader
                    source_text = "".join(page.extract_text() or "" for page in PdfReader(path).pages)
                    found = set(re.findall(manifest["source_question_pattern"], source_text))
                    if found != set(ids):
                        errors.append(f"question IDs disagree with source PDF: declared={ids}, extracted={sorted(found)}")
        except ValueError as exc:
            errors.append(str(exc))
    interpretations = {x.get("requirement") for x in manifest.get("interpretations", []) if x.get("basis") and x.get("decision")}
    for original in manifest.get("artifacts", []):
        item = dict(original)
        precision = precision_by_requirement.get(item.get("requirement_id"))
        if precision is not None:
            if item.get("format") == "xlsx":
                item["sheets"] = [dict(spec, precision_decimals=spec.get("precision_decimals", precision))
                                  for spec in item.get("sheets", [])]
            elif item.get("format") == "csv":
                item.setdefault("precision_decimals", precision)
        label = item.get("path", "<missing path>")
        _check_artifact_plan(item, errors, require_artifacts)
        if not item.get("requirement_id"):
            errors.append(f"{label}: missing requirement_id")
        if item.get("ambiguous") and item.get("requirement_id") not in interpretations:
            errors.append(f"{label}: ambiguous requirement lacks recorded interpretation")
        if not require_artifacts:
            continue
        try:
            path = within(root, label)
            if not path.is_file():
                errors.append(f"{label}: missing artifact")
                continue
            if item.get("sha256") and sha256(path) != item["sha256"]:
                errors.append(f"{label}: artifact hash changed")
                continue
            fmt = item.get("format", path.suffix.lower().lstrip("."))
            if fmt == "csv":
                with path.open(newline="", encoding=item.get("encoding", "utf-8-sig")) as stream:
                    _check_rows(iter(csv.reader(stream)), item, label, errors)
            elif fmt == "xlsx":
                from openpyxl import load_workbook
                book = load_workbook(path, read_only=True, data_only=True)
                try:
                    sheets = item.get("sheets", [])
                    if not sheets:
                        errors.append(f"{label}: expected sheets not declared")
                    for spec in sheets:
                        name = spec["name"]
                        if name not in book.sheetnames:
                            errors.append(f"{label}: missing sheet {name}")
                        else:
                            _check_rows((tuple(c for c in row) for row in book[name].values), spec, f"{label}/{name}", errors)
                    if item.get("exact_sheets", True) and set(book.sheetnames) != {s["name"] for s in sheets}:
                        errors.append(f"{label}: unexpected or missing sheets")
                finally:
                    book.close()
            elif fmt in ("pdf", "json", "txt", "py", "zip"):
                if path.stat().st_size == 0:
                    errors.append(f"{label}: empty artifact")
                if fmt == "pdf" and item.get("table_captions"):
                    from pypdf import PdfReader
                    paper_text = " ".join("".join(page.extract_text() or "" for page in PdfReader(path).pages).split())
                    for caption in item["table_captions"]:
                        if " ".join(caption.split()) not in paper_text:
                            errors.append(f"{label}: missing paper table caption {caption}")
                    _check_paper_tables(paper_text, item, label, errors)
            else:
                errors.append(f"{label}: unsupported format {fmt}")
        except (OSError, ValueError, KeyError, ImportError) as exc:
            errors.append(f"{label}: {exc}")
    return {"passed": not errors, "errors": errors,
            "scope": "pre-solve plan/source/interpretation" if not require_artifacts else
                     "question coverage, actual files/sheets/PDF table rows/full time and space grids/precision/source hash"}


def guard_solution(solution, *, require_event=False, event_index=0, expected_end=None,
                   end_tolerance=1e-7, constraints=None):
    """Call immediately after every integrator return, before indexing arrays."""
    if not getattr(solution, "success", False):
        raise RuntimeError("solver reported failure")
    if require_event:
        events = getattr(solution, "t_events", [])
        if event_index >= len(events) or len(events[event_index]) == 0:
            raise RuntimeError("required termination event did not trigger")
        if getattr(solution, "status", 1) != 1:
            raise RuntimeError("solver did not terminate at required event")
    if len(getattr(solution, "t", [])) == 0 or len(getattr(solution, "y", [])) == 0:
        raise RuntimeError("solver returned empty result")
    def finite(values):
        if isinstance(values, (str, bytes)):
            return False
        try:
            return all(finite(v) for v in values)
        except TypeError:
            try:
                return math.isfinite(float(values))
            except (TypeError, ValueError):
                return False
    if not finite(getattr(solution, "y", [])) or not finite(getattr(solution, "t", [])):
        raise RuntimeError("solver returned nonfinite values")
    if expected_end is not None and not math.isclose(float(solution.t[-1]), expected_end, rel_tol=0, abs_tol=end_tolerance):
        raise RuntimeError(f"solver stopped at {solution.t[-1]} instead of expected end {expected_end}")
    if require_event and not math.isclose(float(solution.t[-1]), float(solution.t_events[event_index][-1]), rel_tol=0, abs_tol=end_tolerance):
        raise RuntimeError("recorded event does not match integration endpoint")
    for name, predicate in (constraints or {}).items():
        if not predicate(solution):
            raise RuntimeError(f"solver constraint failed: {name}")
    return solution


def guard_strict_threshold(solution, *, threshold, concentration_rows, expected_end,
                           end_tolerance=1e-7):
    """Guard the short continuation from a continuous event to an integer second."""
    guard_solution(solution, expected_end=expected_end, end_tolerance=end_tolerance)
    if len(concentration_rows) == 0:
        raise RuntimeError("concentration rows missing")
    try:
        maximum = max(float(solution.y[row, -1]) for row in concentration_rows)
    except (IndexError, TypeError) as exc:
        raise RuntimeError("concentration rows invalid") from exc
    if not math.isfinite(maximum) or not maximum < threshold:
        raise RuntimeError(f"strict threshold not met: max={maximum}, threshold={threshold}")
    return solution


def continue_to_strict_second(rhs, *, start, end, state, concentration_rows,
                              threshold, integrator=None, **solve_options):
    """Integrate a short tail; never expose an unchecked result to downstream code.

    `integrator` defaults to scipy.solve_ivp and can be injected in a test. The
    caller must still check that the preceding event really occurred.
    """
    if not end > start:
        raise ValueError("short continuation end must exceed start")
    if integrator is None:
        from scipy.integrate import solve_ivp as integrator
    result = integrator(rhs, (start, end), state, **solve_options)
    return guard_strict_threshold(result, threshold=threshold,
                                  concentration_rows=concentration_rows,
                                  expected_end=end)


def check_assumptions(register):
    errors, comparisons = [], []
    for item in register.get("assumptions", []):
        label = item.get("id", "<unnamed>")
        if not all(item.get(k) for k in ("statement", "basis", "affects", "risk")):
            errors.append(f"{label}: statement/basis/affected results/risk required")
        probe = item.get("probe", {})
        if item.get("risk") in ("high", "critical"):
            if probe.get("status") != "done":
                errors.append(f"{label}: high-impact assumption needs a completed cheap comparison before refinement")
            elif not all(k in probe for k in ("model_delta", "numerical_error", "units", "method")):
                errors.append(f"{label}: compare assumption effect with numerical error using same units")
        if probe.get("status") == "done" and all(k in probe for k in ("model_delta", "numerical_error")):
            a, n = abs(probe["model_delta"]), abs(probe["numerical_error"])
            comparisons.append({"assumption_id": label, "dominant": "assumption" if a > n else "numerical" if n > a else "tie", "ratio": a / n if n else (None if a else 1)})
        if item.get("decision_required") and item.get("decision") not in ("accepted", "rejected"):
            errors.append(f"{label}: decision required")
    if not register.get("assumptions"):
        errors.append("assumptions register empty")
    return {"passed": not errors, "errors": errors, "comparisons": comparisons}


def check_verifications(records, core_claims=None):
    tiers = {"same_implementation": 1, "independent_method": 2, "external_principle": 3}
    errors, best = [], {}
    for row in records:
        claim, tier = row.get("claim_id"), row.get("tier")
        if not claim or tier not in tiers or row.get("status") != "passed" or not row.get("method"):
            errors.append(f"invalid verification record: {claim}")
            continue
        if tier != "same_implementation" and row.get("shares_main_rhs") is not False:
            errors.append(f"{claim}: method independence unproved; shared main RHS or unspecified")
            continue
        best[claim] = max(best.get(claim, 0), tiers[tier])
    for claim in core_claims or []:
        if best.get(claim, 0) < 2:
            errors.append(f"{claim}: core claim lacks independent method or external-principle verification")
    return {"passed": not errors, "errors": errors, "highest_tier": best}


def check_result_index(root, index):
    errors = []
    for row in index.get("results", []):
        claim = row.get("claim_id", "<unnamed>")
        if row.get("status") != "passed":
            errors.append(f"{claim}: result status is not passed")
        if not row.get("dependencies") or not row.get("outputs"):
            errors.append(f"{claim}: dependencies/outputs missing")
        for relation in ("dependencies", "outputs"):
            for file in row.get(relation, []):
                try:
                    path = within(root, file["path"])
                    if not path.is_file() or sha256(path) != file["sha256"]:
                        errors.append(f"{claim}: stale {relation} {file['path']}")
                except (KeyError, ValueError):
                    errors.append(f"{claim}: invalid {relation} entry")
    if not index.get("results"):
        errors.append("result index empty")
    return {"passed": not errors, "errors": errors}


def check_solver_records(records, root=None):
    errors = []
    if not records:
        errors.append("solver records missing")
    for row in records:
        name = row.get("task_id", "<unnamed>")
        if row.get("success") is not True:
            errors.append(f"{name}: solver did not report success")
        if row.get("event_required") and row.get("event_triggered") is not True:
            errors.append(f"{name}: required event missing")
        if row.get("finite") is not True:
            errors.append(f"{name}: nonfinite or unverified output")
        if not row.get("input_hashes") or not row.get("code_hashes"):
            errors.append(f"{name}: input/code versions missing")
        if root is not None:
            for category in ("input_hashes", "code_hashes"):
                for label, expected in row.get(category, {}).items():
                    try:
                        path = within(root, label)
                        if not path.is_file() or sha256(path) != expected:
                            errors.append(f"{name}: stale {category} {label}")
                    except ValueError:
                        errors.append(f"{name}: invalid {category} {label}")
        for constraint in row.get("constraints", []):
            if constraint.get("passed") is not True:
                errors.append(f"{name}: constraint failed: {constraint.get('name', '<unnamed>')}")
    return {"passed": not errors, "errors": errors}


def check_delivery_bundle(root, bundle):
    """One final gate: no downstream 'passed' if any upstream stage failed."""
    root = Path(root).resolve()
    errors, gates, source_data = [], {}, {}
    for key, checker in (
        ("requirements", lambda data: check_requirements(root, data)),
        ("assumptions", check_assumptions),
        ("verification", lambda data: check_verifications(data["verifications"], data.get("core_claims"))),
        ("results", lambda data: check_result_index(root, data)),
        ("solver", lambda data: check_solver_records(data["records"], root)),
    ):
        try:
            data = json.loads(within(root, bundle[key]).read_text(encoding="utf-8-sig"))
            source_data[key] = data
            gates[key] = checker(data)
            errors.extend(f"{key}: {message}" for message in gates[key]["errors"])
        except (KeyError, OSError, ValueError, ImportError) as exc:
            errors.append(f"{key}: {exc}")
    if "requirements" in source_data and "results" in source_data:
        declared = {item.get("path"): item.get("requirement_id")
                    for item in source_data["requirements"].get("artifacts", [])
                    if item.get("format") not in ("pdf", "txt")}
        indexed = {}
        for row in source_data["results"].get("results", []):
            for output in row.get("outputs", []):
                indexed[output.get("path")] = row.get("requirement_id")
        for path, requirement_id in declared.items():
            if indexed.get(path) != requirement_id:
                errors.append(f"cross-reference: requirement {requirement_id} output {path} missing/mismatched in result index")
    if "verification" in source_data and "results" in source_data:
        claim_ids = {row.get("claim_id") for row in source_data["results"].get("results", [])}
        for claim in source_data["verification"].get("core_claims", []):
            if claim not in claim_ids:
                errors.append(f"cross-reference: verified core claim {claim} absent from result index")
    try:
        provenance = json.loads(within(root, bundle["provenance"]).read_text(encoding="utf-8-sig"))
        if not provenance.get("system_commit") or not provenance.get("skill_lock_sha256") or not provenance.get("question_inputs"):
            errors.append("provenance: system commit, skill lock and input hashes required")
        for item in provenance.get("question_inputs", []):
            path = within(root, item["path"])
            if not path.is_file() or sha256(path) != item["sha256"]:
                errors.append(f"provenance: question input changed: {path}")
        if "requirements" in source_data:
            question = source_data["requirements"].get("source", {})
            if not any(item.get("path") == question.get("path") and item.get("sha256") == question.get("sha256")
                       for item in provenance.get("question_inputs", [])):
                errors.append("cross-reference: provenance question hash disagrees with requirements")
    except (KeyError, OSError, ValueError) as exc:
        errors.append(f"provenance: {exc}")
    try:
        paper = within(root, bundle["paper"])
        if not paper.is_file() or paper.stat().st_size == 0:
            errors.append("paper: missing or empty")
    except (KeyError, OSError, ValueError) as exc:
        errors.append(f"paper: {exc}")
    return {"passed": not errors, "errors": errors, "gates": gates}


def snapshot_provenance(system_root, question_paths, run_root):
    root = Path(system_root).resolve()
    run_root = Path(run_root).resolve()
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True)
    lock = root / "registry/file-lock.json"
    question_inputs = []
    for value in question_paths:
        path = Path(value).resolve()
        if not path.is_relative_to(run_root):
            raise ValueError(f"question input outside run root: {path}")
        question_inputs.append({"path": path.relative_to(run_root).as_posix(), "sha256": sha256(path)})
    return {"system_commit": git.stdout.strip(), "skill_lock_sha256": sha256(lock),
            "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
            "question_inputs": question_inputs}


def estimate_xlsx(rows, columns, sheets=1):
    cells = rows * columns * sheets
    if min(rows, columns, sheets) < 1 or rows > 1_048_575 or columns > 16_384:
        raise ValueError("Excel sheet limits or positive size violated")
    return {"cells": cells, "writer": "openpyxl_write_only" if cells >= 1_000_000 else "openpyxl_standard",
            "checkpoint_recommended": cells >= 1_000_000}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("requirements-plan", "requirements", "assumptions", "verification", "results", "delivery"):
        cmd = sub.add_parser(name)
        cmd.add_argument("manifest", type=Path)
        if name in ("requirements-plan", "requirements", "results", "delivery"):
            cmd.add_argument("--root", type=Path, required=True)
    prov = sub.add_parser("provenance")
    prov.add_argument("--system-root", type=Path, default=Path(__file__).resolve().parents[1])
    prov.add_argument("--run-root", type=Path, required=True)
    prov.add_argument("--input", type=Path, action="append", required=True)
    prov.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "provenance":
        result = snapshot_provenance(args.system_root, args.input, args.run_root)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        data = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        result = {"requirements-plan": lambda: check_requirements(args.root, data, require_artifacts=False),
                  "requirements": lambda: check_requirements(args.root, data),
                  "assumptions": lambda: check_assumptions(data),
                  "verification": lambda: check_verifications(data["verifications"], data.get("core_claims")),
                  "results": lambda: check_result_index(args.root, data),
                  "delivery": lambda: check_delivery_bundle(args.root, data)}[args.command]()
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    raise SystemExit(int(result.get("passed") is False))


if __name__ == "__main__":
    main()
