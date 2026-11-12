"""Reusable, fail-closed gates for contest requirements and numerical evidence.

The requirements gate reads actual CSV/XLSX rows. A prior agent's pass claim is
never substituted for checking the delivered file. This module uses the standard
library except for openpyxl when an XLSX artifact is specified.
"""
import argparse
import csv
from datetime import date, datetime, time as clock_time
import hashlib
import json
import math
from pathlib import Path
import platform
import re
import subprocess
import sys
from functools import wraps
from urllib.parse import urlsplit


def gate_boundary(checker):
    """Malformed evidence is a failed check, never a pass or an unhandled crash."""
    @wraps(checker)
    def guarded(*args, **kwargs):
        try:
            return checker(*args, **kwargs)
        except (TypeError, AttributeError, KeyError, ValueError, OverflowError, OSError) as exc:
            return {"passed": False, "errors": [f"{checker.__name__}: invalid evidence ({type(exc).__name__}): {exc}"]}
    return guarded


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


def _key_value(value, kind):
    """Normalize only declared date cells; never guess locale or drop time."""
    if value is None:
        return None
    if kind == "text":
        if not isinstance(value, str):
            raise ValueError("text row key must be a string or null")
        return value
    if kind != "date":
        raise ValueError("row key type must be text or date")
    if isinstance(value, datetime):
        if value.time() != clock_time() or value.tzinfo is not None:
            raise ValueError("date row key must be midnight without timezone")
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value).isoformat()
    raise ValueError("date row key must be an ISO date or Excel date")


def _row_key_plan(spec):
    keys = spec.get("row_keys")
    if not isinstance(keys, list) or not keys or "time" in spec:
        raise ValueError("nonempty row_keys required, mutually exclusive with time")
    columns = spec.get("columns")
    if type(columns) is not int or columns < 1:
        raise ValueError("positive columns required for row_keys")
    indices, lengths = set(), set()
    for key in keys:
        if not isinstance(key, dict):
            raise ValueError("row key must be an object")
        index = key.get("column")
        if type(index) is not int or not 0 <= index < columns or index in indices:
            raise ValueError("row key columns must be unique valid zero-based indices")
        indices.add(index)
        if key.get("type") not in ("text", "date"):
            raise ValueError("row key type must be text or date")
        values = key.get("values")
        if not isinstance(values, list) or len(values) > 2_000_000:
            raise ValueError("row key values must be a bounded list")
        lengths.add(len(values))
        for value in values:
            _key_value(value, key["type"])
    if len(lengths) != 1:
        raise ValueError("row key sequences must have equal lengths")
    count = lengths.pop()
    if "rows" in spec and (type(spec["rows"]) is not int or spec["rows"] != count):
        raise ValueError("rows must agree with row key sequence length")
    numeric = spec.get("numeric_columns", sorted(set(range(columns)) - indices))
    if (not isinstance(numeric, list) or any(type(x) is not int for x in numeric)
            or len(numeric) != len(set(numeric))
            or set(numeric) != set(range(columns)) - indices):
        raise ValueError("numeric_columns must cover exactly all non-key columns")
    return keys, count, numeric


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
    keys, key_count, numeric_columns = (None, None, None)
    if "row_keys" in sheet_spec:
        try:
            keys, key_count, numeric_columns = _row_key_plan(sheet_spec)
        except ValueError as exc:
            errors.append(f"{label}: {exc}")
            return
    row_count = 0
    for row_count, row in enumerate(rows, 1):
        if columns is not None and len(row) != columns:
            errors.append(f"{label}: row {row_count} columns {len(row)} != {columns}")
            break
        if keys is not None:
            if row_count > key_count:
                errors.append(f"{label}: row keys have extra rows")
                break
            try:
                for key in keys:
                    if _key_value(row[key['column']], key['type']) != _key_value(key['values'][row_count - 1], key['type']):
                        raise ValueError(f"row key mismatch at row {row_count}, column {key['column']}")
            except (ValueError, IndexError) as exc:
                errors.append(f"{label}: {exc}")
                break
        precision = sheet_spec.get("precision_decimals")
        if precision is not None or keys is not None:
            scale = 10 ** precision if precision is not None else None
            bad_value = False
            values = (row[i] for i in numeric_columns) if numeric_columns is not None else row[1:]
            for value in values:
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
                if scale is not None and not math.isclose(numeric * scale, round(numeric * scale), rel_tol=0, abs_tol=1e-5):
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
    if key_count is not None and row_count != key_count:
        errors.append(f"{label}: rows {row_count} != {key_count}")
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
        if "row_keys" in spec:
            try:
                _row_key_plan(spec)
            except (TypeError, ValueError) as exc:
                errors.append(f"{part}: {exc}")
        else:
            time = spec.get("time", {})
            if "numeric_columns" in spec:
                errors.append(f"{part}: numeric_columns requires row_keys")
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
        table_number = re.search(r"表\s*([1-9][0-9]*)", caption)
        found = False
        for match in re.finditer(re.escape(caption), normalized):
            tail = normalized[match.end():match.end() + entry.get("max_chars", 2500)]
            # A repeated continuation header belongs to this table, even when
            # PDF extraction inserts whitespace between 续 and 表.
            next_table = next((candidate for candidate in re.finditer(r"表\s*([1-9][0-9]*)\s", tail)
                               if not (table_number and candidate.group(1) == table_number.group(1)
                                       and tail[:candidate.start()].rstrip().endswith("续"))), None)
            if next_table:
                tail = tail[:next_table.start()]
            numeric_cells = len(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", tail))
            if all(str(row) in tail for row in entry["row_labels"]) and numeric_cells >= entry["min_numeric_cells"]:
                found = True
                break
        if not found:
            errors.append(f"{label}: missing table body/rows for {caption}")


@gate_boundary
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


@gate_boundary
def check_assumptions(register):
    errors, comparisons = [], []
    for item in register.get("assumptions", []):
        label = item.get("id", "<unnamed>")
        if not all(item.get(k) for k in ("statement", "basis", "affects", "risk")):
            errors.append(f"{label}: statement/basis/affected results/risk required")
        probe = item.get("probe", {})
        if item.get("risk") not in ("low", "medium", "high", "critical"):
            errors.append(f"{label}: invalid risk level")
        if item.get("risk") in ("high", "critical"):
            if probe.get("status") != "done":
                errors.append(f"{label}: high-impact assumption needs a completed cheap comparison before refinement")
            elif not all(k in probe for k in ("model_delta", "numerical_error", "units", "method")):
                errors.append(f"{label}: compare assumption effect with numerical error using same units")
        if probe.get("status") == "done" and all(k in probe for k in ("model_delta", "numerical_error")):
            if any(type(probe[k]) not in (int, float) or not math.isfinite(probe[k])
                   for k in ("model_delta", "numerical_error")):
                errors.append(f"{label}: impact/error must be finite numeric values, not booleans")
                continue
            a, n = abs(probe["model_delta"]), abs(probe["numerical_error"])
            comparisons.append({"assumption_id": label, "dominant": "assumption" if a > n else "numerical" if n > a else "tie", "ratio": a / n if n else (None if a else 1)})
        if item.get("decision_required") and item.get("decision") not in ("accepted", "rejected"):
            errors.append(f"{label}: decision required")
    if not register.get("assumptions"):
        errors.append("assumptions register empty")
    return {"passed": not errors, "errors": errors, "comparisons": comparisons}


@gate_boundary
def check_verifications(records, core_claims=None, root=None):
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
        if root is not None and claim in (core_claims or []):
            evidence = row.get('evidence', {})
            if evidence.get('kind') == 'analytic_review':
                _verified_file(root, evidence, claim, errors)
                review = evidence.get('human_review', {})
                if review.get('status') != 'passed' or not review.get('reviewer') or not review.get('notes'):
                    errors.append(f'{claim}: analytic proof requires actual human review')
                    continue
                best[claim] = max(best.get(claim, 0), tiers[tier])
                continue
            if evidence.get('kind') != 'numeric_comparison':
                errors.append(f'{claim}: recomputable numeric evidence missing; analytic proof needs explicit separate review')
                continue
            _verified_file(root, evidence, claim, errors)
            for category in ('input_files', 'code_files'):
                if not evidence.get(category):
                    errors.append(f'{claim}: {category} missing')
                for file in evidence.get(category, []):
                    _verified_file(root, file, claim, errors)
            if __package__:
                from .run_control import compare
            else:
                from run_control import compare
            comparison = compare(root, evidence['path'], atol=evidence['atol'], rtol=evidence['rtol'])
            if not comparison['passed']:
                errors.append(f'{claim}: recomputed comparison failed')
                continue
        best[claim] = max(best.get(claim, 0), tiers[tier])
    for claim in core_claims or []:
        if best.get(claim, 0) < 2:
            errors.append(f"{claim}: core claim lacks independent method or external-principle verification")
    return {"passed": not errors, "errors": errors, "highest_tier": best}


@gate_boundary
def check_result_index(root, index):
    errors = []
    ids = [row.get("claim_id") for row in index.get("results", [])]
    if len(ids) != len(set(ids)) or any(not value for value in ids):
        errors.append("result claim ids missing or duplicated (duplicate IDs)")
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


@gate_boundary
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


def _verified_file(root, item, label, errors):
    try:
        path = within(root, item["path"])
        if not path.is_file() or sha256(path) != item["sha256"]:
            errors.append(f"{label}: missing or stale evidence {item['path']}")
    except (KeyError, OSError, ValueError, TypeError):
        errors.append(f"{label}: invalid evidence file/hash")


def _text_extractable(value):
    """PDFs without usable ToUnicode maps may return replacement characters."""
    visible = [char for char in value if not char.isspace()]
    return bool(visible) and value.count("\ufffd") / len(visible) < 0.01


def _pdf_text_reliable(texts, abstract_markers=("摘要",)):
    """Treat a missing abstract marker as undecidable: bad CMap and bad paper look alike."""
    if not texts or not all(_text_extractable(text) for text in texts):
        return False
    return _has_abstract_marker(texts[0], abstract_markers)


def _has_abstract_marker(text, markers):
    normalized = re.sub(r"\s+", "", text)
    return any(re.sub(r"\s+", "", marker) in normalized for marker in markers)


@gate_boundary
def check_claim_ledger(root, ledger):
    """Block unsupported core conclusions before they reach the abstract."""
    errors = []
    claims = ledger.get("claims", [])
    if not claims:
        errors.append("claim ledger empty")
    if not any(item.get("critical") is True for item in claims):
        errors.append("claim ledger requires at least one explicit core claim")
    ids = [item.get("claim_id") for item in claims]
    if len(ids) != len(set(ids)) or any(not item for item in ids):
        errors.append("claim ids missing or duplicated")
    for item in claims:
        label = item.get("claim_id", "<unnamed>")
        if not item.get("critical"):
            continue
        if item.get("status") != "passed":
            errors.append(f"{label}: critical claim not passed")
        if not isinstance(item.get("abstract_required"), bool):
            errors.append(f"{label}: abstract_required must be explicit true/false")
        for field in ("requirement_ids", "assumption_ids", "data_sources", "derivation_or_method", "falsifier", "limitations", "paper_locations"):
            if not item.get(field):
                errors.append(f"{label}: missing {field}")
        if not item.get("evidence"):
            errors.append(f"{label}: evidence missing")
        for evidence in item.get("evidence", []):
            _verified_file(root, evidence, label, errors)
    return {"passed": not errors, "errors": errors}


@gate_boundary
def check_innovation_decision(root, plan):
    """A selected complexity must have a demonstrated purpose over a baseline."""
    errors = []
    if plan.get("baseline_status") != "passed":
        errors.append("innovation: working baseline not passed")
    for item in plan.get("candidates", []):
        label = item.get("id", "<unnamed>")
        if item.get("status") != "selected":
            continue
        for field in ("baseline", "change", "benefit_type", "target_claim_id", "cost", "decision_rationale", "novelty_wording"):
            if not item.get(field):
                errors.append(f"{label}: missing {field}")
        wording = item.get("novelty_wording", "")
        if re.search(r"首次|首创|first\s+(?:ever|to)|novel\s+for\s+the\s+first", wording, re.I) and not item.get("prior_art_review"):
            errors.append(f"{label}: priority/novelty claim lacks prior-art review")
        comparison = item.get("comparison", {})
        if comparison.get("status") != "done":
            errors.append(f"{label}: baseline comparison not completed")
            continue
        for field in ("metric", "direction", "units", "control_conditions", "predeclared_success_rule", "ablation", "evidence"):
            if not comparison.get(field):
                errors.append(f"{label}: comparison missing {field}")
        if comparison.get("evidence"):
            _verified_file(root, comparison["evidence"], label, errors)
        try:
            baseline = float(comparison["baseline_value"])
            candidate = float(comparison["candidate_value"])
            direction = comparison["direction"]
            if not (math.isfinite(baseline) and math.isfinite(candidate)):
                raise ValueError("nonfinite values")
            if direction not in ("lower", "higher") or not (candidate < baseline if direction == "lower" else candidate > baseline):
                errors.append(f"{label}: selected candidate does not improve declared metric")
        except (KeyError, TypeError, ValueError):
            errors.append(f"{label}: invalid baseline/candidate comparison")
    return {"passed": not errors, "errors": errors}


_FORMAT_RULE_FIELDS = {
    "paper_size": ("width_pt", "height_pt", "tolerance_pt"),
    "margins": ("left", "top", "right", "bottom"),
    "abstract_page": ("page",),
}


def _rule_source_text(root, ref):
    try:
        if Path(ref["path"]).is_absolute():
            return ""
        path = within(root, ref["path"])
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != ref["sha256"]:
            return ""
        if path.suffix.lower() == ".pdf":
            import fitz
            with fitz.open(stream=data, filetype="pdf") as doc:
                if not doc.is_pdf or doc.needs_pass:
                    return ""
                return "\n".join(page.get_text() for page in doc)
        return data.decode("utf-8-sig")
    except (KeyError, OSError, ValueError, TypeError, RuntimeError, ImportError):
        return ""


def _source_bound_format_rules(root, spec, audit):
    """Resolve typed PDF checks from the audit's confirmed, applicable requirements."""
    def matches(row, path, source_text):
        if not isinstance(row, dict):
            return False
        source = row.get("source", "")
        excerpt = row.get("source_excerpt", "")
        if not isinstance(source, str) or not isinstance(excerpt, str):
            return False
        source_path, _, locator = source.partition("#")
        quote = " ".join(excerpt.split())
        return source_path == path and bool(locator.strip() and quote) and quote in " ".join(source_text.split())

    snapshot = spec.get("rules_snapshot") or {}
    snapshot_path = snapshot.get("path")
    reviewed = {ref["path"]: ref for ref in audit.get("review", {}).get("files", [])}
    scope = spec.get("rules_scope")
    year = spec.get("rules_year")
    source = spec.get("official_source")
    try:
        url = urlsplit(source) if isinstance(source, str) and not any(
            c.isspace() or c == "\\" or ord(c) < 32 for c in source) else None
        valid_url = bool(url and url.scheme == "https" and url.hostname and url.username is None
                         and (url.port is None or url.port > 0))
    except ValueError:
        valid_url = False
    has_official_context = (
        isinstance(scope, str) and bool(scope.strip()) and type(year) is int and year > 0
        and valid_url
        and snapshot_path in reviewed and snapshot["sha256"] == reviewed[snapshot_path]["sha256"]
    )
    official_text = _rule_source_text(root, snapshot) if has_official_context else ""
    applied, pending, errors = {}, [], []
    for kind, fields in _FORMAT_RULE_FIELDS.items():
        candidates = [row for row in audit.get("requirements", [])
                      if row.get("format_rule") == kind and row.get("scope") == scope]
        official = [row for row in candidates if row.get("basis") in ("official_confirmed", "official_candidate")]
        relevant = official or [row for row in candidates if row.get("basis") == "user"]
        if len(relevant) > 1 and all(row.get("basis") != "official_candidate"
                                     and row.get("confirmation") == "confirmed" for row in relevant):
            errors.append(f"format: conflicting {kind} requirements in applicable scope")
            continue
        row = relevant[0] if len(relevant) == 1 else {}
        confirmed = (row.get("confirmation") == "confirmed" and row.get("result") in ("pass", "issue")
                     and isinstance(row.get("requirement_id"), str) and bool(row["requirement_id"].strip()))
        bound = False
        if confirmed and official_text and row.get("basis") == "official_confirmed":
            bound = matches(row, snapshot_path, official_text)
        elif confirmed and official_text and row.get("basis") == "user":
            source = row.get("source", "")
            user_path = source.partition("#")[0] if isinstance(source, str) else ""
            user_text = _rule_source_text(root, reviewed.get(user_path, {}))
            bound = (user_path != snapshot_path and matches(row, user_path, user_text)
                     and matches(row.get("official_silence", {}), snapshot_path, official_text))
        if not bound:
            pending.append(kind)
            continue
        values = row.get("parameters")
        if not isinstance(values, dict) or set(values) != set(fields):
            errors.append(f"format: invalid {kind} rule parameters")
            continue
        if kind == "abstract_page":
            valid = type(values["page"]) is int and values["page"] >= 1
        else:
            valid = all(type(value) in (int, float) and math.isfinite(value) and value >= 0
                        for value in values.values())
            if valid and kind == "paper_size":
                valid = min(values["width_pt"], values["height_pt"]) > values["tolerance_pt"]
        if not valid:
            errors.append(f"format: invalid {kind} rule parameters")
            continue
        applied[kind] = {"requirement_id": row["requirement_id"], "basis": row["basis"], "parameters": values}
    errors.extend(f"format: {kind} rule pending applicable confirmation" for kind in pending)
    return applied, pending, errors


@gate_boundary
def check_official_format(root, spec, *, source_audit=None):
    """Check objective PDF/ZIP rules; report visual and identity limits separately."""
    errors = []
    appendix_text = ""
    extractable = False
    source_bound = source_audit is not None
    markers = spec.get("abstract_markers", ["摘要"])
    if source_bound:
        rules, pending, rule_errors = _source_bound_format_rules(root, spec, source_audit)
        errors.extend(rule_errors)
        size = rules.get("paper_size", {}).get("parameters")
        margins = rules.get("margins", {}).get("parameters")
        abstract_page = rules.get("abstract_page", {}).get("parameters", {}).get("page")
        if (not isinstance(markers, list) or not markers
                or any(not isinstance(marker, str) or not marker.strip() for marker in markers)):
            raise ValueError("abstract_markers must list nonempty strings")
    else:
        if not spec.get("rules_year") or not str(spec.get("official_source", "")).startswith("https://www.mcm.edu.cn/"):
            errors.append("format: applicable official year/source missing")
        if not spec.get("rules_snapshot"):
            errors.append("format: official rules snapshot/hash missing")
        else:
            _verified_file(root, spec["rules_snapshot"], "format rules", errors)
    try:
        paper = within(root, spec["paper"])
        if paper.suffix.lower() != ".pdf" or not paper.is_file():
            raise ValueError("paper must be an existing single PDF")
        if paper.stat().st_size > 20_000_000:
            errors.append("format: paper exceeds 20 MB")
        import fitz
        with fitz.open(paper) as doc:
            if source_bound and (not doc.is_pdf or doc.needs_pass):
                raise ValueError("paper must be a readable PDF")
            if len(doc) < 2:
                errors.append("format: abstract and body pages missing")
            else:
                texts = [page.get_text() for page in doc]
                first = texts[0]
                if source_bound:
                    nonblank = [text for text in texts if text.strip()]
                    extractable = bool(nonblank) and all(_text_extractable(text) for text in nonblank)
                    if abstract_page is not None:
                        if abstract_page > len(doc):
                            errors.append("format: confirmed abstract page is absent from the PDF")
                        elif _text_extractable(texts[abstract_page - 1]):
                            if not _has_abstract_marker(texts[abstract_page - 1], markers):
                                errors.append("format: confirmed abstract page lacks its abstract marker")
                        else:
                            extractable = False
                else:
                    extractable = _pdf_text_reliable(texts, markers)
                front = "\n".join(texts[:abstract_page]) if source_bound and abstract_page else first
                if extractable and any(marker in front for marker in ("承诺书", "编号专用页")):
                    errors.append("format: commitment/number page in electronic paper")
                if extractable and any(re.search(r"^\s*目\s*录(?:\s|$)", text, re.M) for text in texts):
                    errors.append("format: 目录 page/heading present")
                start, appendix = spec.get("body_start_page"), spec.get("appendix_start_page")
                if source_bound:
                    valid_boundaries = (type(start) is int and type(appendix) is int
                                        and 2 <= start < appendix <= len(doc)
                                        and (abstract_page is None or start == abstract_page + 1))
                else:
                    valid_boundaries = start == 2 and isinstance(appendix, int) and 2 < appendix <= len(doc)
                if not valid_boundaries:
                    errors.append("format: invalid body/appendix page boundaries")
                else:
                    if appendix - start > 30:
                        errors.append("format: body exceeds 30 pages")
                    if extractable and not any(marker in texts[appendix - 1] for marker in spec.get("appendix_markers", ["附录"])):
                        errors.append("format: declared appendix page lacks appendix marker")
                for page in doc:
                    rect = page.rect
                    if source_bound and size and (
                            abs(rect.width - size["width_pt"]) > size["tolerance_pt"]
                            or abs(rect.height - size["height_pt"]) > size["tolerance_pt"]):
                        errors.append(f"format: PDF page size violates confirmed rule on page {page.number + 1}")
                    elif not source_bound and (abs(rect.width - 595.28) > 3 or abs(rect.height - 841.89) > 3):
                        errors.append("format: non-A4 page")
                        break
                    if source_bound and not margins:
                        continue
                    for block in page.get_text("blocks"):
                        if len(block) < 5 or not str(block[4]).strip():
                            continue
                        x0, y0, x1, y1 = block[:4]
                        if source_bound:
                            footer_number = (str(block[4]).strip().isdigit() and y0 >= rect.height - margins["bottom"]
                                             and abs(x0 + x1 - rect.width) <= 6)
                            if not footer_number and (x0 < margins["left"] or x1 > rect.width - margins["right"]
                                                      or y0 < margins["top"] or y1 > rect.height - margins["bottom"]):
                                errors.append(f"format: content violates confirmed margins on page {page.number + 1}")
                                break
                            continue
                        # A centered page number may sit below the main text margin.
                        is_page_number = str(block[4]).strip().isdigit() and y0 > rect.height - 71
                        if not is_page_number and (x0 < 70.8 or x1 > rect.width - 70.8 or y0 < 70.8 or y1 > rect.height - 70.8):
                            errors.append(f"format: content violates 2.5 cm margin on page {page.number + 1}")
                            break
                if extractable and isinstance(appendix, int) and 2 < appendix <= len(doc):
                    appendix_text = "\n".join(texts[appendix - 1:])
                    if "支撑材料" not in appendix_text or not re.search(r"源程序|程序代码|本论文没有用到程序", appendix_text):
                        errors.append("format: appendix lacks support-material list or code declaration")
                identity = "\n".join(texts) + "\n" + "\n".join(str(v) for v in doc.metadata.values())
                for term in spec.get("identity_terms", []) if extractable else []:
                    if term and term in identity:
                        errors.append(f"format: 身份信息匹配 {term}")
    except (KeyError, OSError, ValueError, RuntimeError, ImportError) as exc:
        errors.append(f"format: {exc}")
    archive = spec.get("support_archive")
    if archive:
        try:
            path = within(root, archive)
            if path.suffix.lower() not in (".zip", ".rar") or not path.is_file() or path.stat().st_size > 20_000_000:
                errors.append("format: support archive missing, wrong type or exceeds 20 MB")
            elif path.suffix.lower() == ".zip":
                from zipfile import ZipFile, BadZipFile
                try:
                    with ZipFile(path) as packed:
                        names = set(packed.namelist())
                        expected = set(spec.get("support_files", []))
                        if not expected or not expected.issubset(names):
                            errors.append("format: support file list missing or disagrees with ZIP")
                        for name in expected:
                            if extractable and name not in appendix_text:
                                errors.append(f"format: support file {name} absent from appendix list")
                except BadZipFile:
                    errors.append("format: invalid support ZIP")
        except (OSError, ValueError):
            errors.append("format: support archive path invalid")
    elif not spec.get("support_not_applicable_reason"):
        errors.append("format: support archive or non-applicability reason required")
    reviews = spec.get("human_review", {})
    review_names = ["page_numbering", "image_identity", "identity_text", "support_identity", "paper_electronic_equivalence", "code_executability"]
    if not extractable:
        review_names += ["abstract_and_no_toc", "appendix_contents", "support_list"]
    for name in review_names:
        record = reviews.get(name, {})
        if record.get("status") == "passed":
            if not record.get("reviewer") or not record.get("notes"):
                errors.append(f"format: human review {name} lacks reviewer/notes")
        elif record.get("status") == "not_applicable":
            if not record.get("reason"):
                errors.append(f"format: human review {name} lacks reason")
        else:
            errors.append(f"format: human review {name} pending/failed")
    result = {"passed": not errors, "errors": errors, "text_extractable": extractable,
            "manual_checks": ["page numbering and visual layout", "identity in images/attachments", "printed/electronic equivalence", "appendix code executability and support consistency", "RAR contents when a RAR archive is used"]}
    if source_bound:
        result.update(applied_rules=rules, pending_rules=pending)
    return result


@gate_boundary
def check_paper_numbers(root, paper_path, ledger, result_index, *, abstract_policy=None):
    """Compare declared core numeric mentions on actual PDF pages with the result index."""
    errors = []
    indexed = {item.get("claim_id"): item for item in result_index.get("results", [])}
    try:
        import fitz
        paper = within(root, paper_path)
        with fitz.open(paper) as doc:
            texts = [" ".join(page.get_text().split()) for page in doc]
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        return {"passed": False, "errors": [f"paper numbers: {exc}"]}
    if abstract_policy is None:
        abstract_page = 1
        reliable = _pdf_text_reliable(texts)
    else:
        abstract_page = abstract_policy["page"]
        if type(abstract_page) is not int or not 1 <= abstract_page <= len(texts):
            return {"passed": False, "errors": ["paper numbers: confirmed abstract page missing or outside PDF"]}
        nonblank = [text for text in texts if text.strip()]
        reliable = (_text_extractable(texts[abstract_page - 1])
                    and all(_text_extractable(text) for text in nonblank))
    for claim in ledger.get("claims", []):
        if not claim.get("critical"):
            continue
        label = claim.get("claim_id", "<unnamed>")
        values = indexed.get(label, {}).get("values", {})
        mentions = claim.get("paper_mentions", [])
        if abstract_policy is not None and any(mention.get("role") == "abstract"
                and (type(mention.get("page")) is not int or mention["page"] != abstract_page)
                for mention in mentions):
            errors.append(f"{label}: abstract mention must match confirmed abstract page {abstract_page}")
        if values and not reliable:
            review = claim.get("manual_numeric_review", {})
            index_digest = hashlib.sha256(json.dumps(result_index, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
            if (review.get("status") != "passed" or not review.get("reviewer") or not review.get("notes")
                    or review.get("paper_sha256") != sha256(paper) or review.get("result_index_sha256") != index_digest):
                errors.append(f"{label}: PDF text unextractable; current manual numeric review required")
            else:
                _verified_file(root, review.get("evidence", {}), f"{label} manual numeric review", errors)
            continue
        if values and not mentions:
            errors.append(f"{label}: numeric claim has no PDF mention plan")
        for key in values:
            if not any(item.get("value_key") == key for item in mentions):
                errors.append(f"{label}: result value {key} has no PDF mention")
        roles = {item.get("role") for item in mentions}
        if values and not roles.intersection({"body", "conclusion"}):
            errors.append(f"{label}: core numeric claim needs body/conclusion mention")
        if values and claim.get("abstract_required") and "abstract" not in roles:
            errors.append(f"{label}: featured numeric claim needs abstract mention")
        for mention in mentions:
            page = mention.get("page")
            key = mention.get("value_key")
            display = values.get(key, {}).get("display")
            if not isinstance(page, int) or not 1 <= page <= len(texts) or not display:
                errors.append(f"{label}: invalid PDF mention/page/value {key}")
                continue
            text = texts[page - 1]
            tokens = (mention.get("unit"), mention.get("condition"))
            numbers = list(re.finditer(r"(?<![0-9.])" + re.escape(str(display)) + r"(?![0-9.])", text))
            matched = False
            for i, number in enumerate(numbers):
                # Divide overlapping contexts between repeated values, so that
                # tokens near different occurrences cannot be combined.
                left = (numbers[i - 1].end() + number.start()) // 2 if i else 0
                right = (number.end() + numbers[i + 1].start()) // 2 if i + 1 < len(numbers) else len(text)
                nearby = text[max(left, number.start() - 80):min(right, number.end() + 80)]
                if all(token and " ".join(str(token).split()) in nearby for token in tokens):
                    matched = True
                    break
            if not matched:
                errors.append(f"{label}: PDF page {page} missing value/unit/condition for {key}")
            if abstract_policy is None and mention.get("role") == "abstract" and page != 1:
                errors.append(f"{label}: abstract mention must be on page 1")
    return {"passed": not errors, "errors": errors}


@gate_boundary
def check_figure_argument(root, plan):
    """A paper figure must answer a distinct question, with a quantitative pair for 3D."""
    errors = []
    figures = plan.get("figures", [])
    by_id = {item.get("id"): item for item in figures}
    ids = set(by_id)
    if len(ids) != len(figures) or None in ids:
        errors.append("figures: duplicate/missing IDs")
    for item in figures:
        label = item.get("id", "<unnamed>")
        if item.get("body_or_gallery") != "body":
            continue
        for field in ("research_question", "distinct_contribution", "dimension", "verification"):
            if not item.get(field):
                errors.append(f"{label}: missing {field}")
        if not item.get("source_data"):
            errors.append(f"{label}: source data missing")
        else:
            _verified_file(root, item["source_data"], label, errors)
        if item.get("dimension") == "3D" and item.get("quantitative"):
            paired = by_id.get(item.get("paired_view"))
            if not paired or paired is item or paired.get("dimension") == "3D":
                errors.append(f"{label}: quantitative 3D needs a linked 2D/cross-section/curve view")
    return {"passed": not errors, "errors": errors}


@gate_boundary
def check_abstract_brief(root, brief, requirements, ledger, paper_path, minimum_version=1, *, abstract_policy=None):
    """Require an evidence-mapped, question-complete abstract actually present in the PDF."""
    errors = []
    if brief.get("status") != "ready" or not brief.get("critical_review"):
        errors.append("abstract: brief/review not ready")
    if not brief.get("style_pass"):
        errors.append("abstract: shuorenhua style-pass evidence missing")
    else:
        _verified_file(root, brief["style_pass"], "abstract style pass", errors)
    questions = {item.get("id") for item in requirements.get("questions", [])}
    supported = {item.get("claim_id") for item in ledger.get("claims", []) if item.get("critical") and item.get("status") == "passed"}
    featured = {item.get("claim_id") for item in ledger.get("claims", []) if item.get("critical") and item.get("abstract_required") and item.get("status") == "passed"}
    covered, used = set(), set()
    sentences = brief.get("sentences", [])
    if not sentences:
        errors.append("abstract: no planned sentences")
    abstract_page = 1 if abstract_policy is None else abstract_policy["page"]
    if abstract_policy is not None and (type(brief.get("abstract_page")) is not int
                                        or brief["abstract_page"] != abstract_page):
        errors.append("abstract: abstract_page must match the confirmed abstract page")
    paper_hash = None
    try:
        import fitz
        paper = within(root, paper_path)
        paper_hash = sha256(paper)
        with fitz.open(paper) as doc:
            valid_page = type(abstract_page) is int and 1 <= abstract_page <= len(doc)
            if abstract_policy is not None and not valid_page:
                errors.append("abstract: confirmed abstract page missing or outside PDF")
            page_text = doc[abstract_page - 1].get_text() if valid_page else ""
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        errors.append(f"abstract: PDF unavailable: {exc}")
        page_text = ""
    if abstract_policy is None:
        reliable = _pdf_text_reliable([page_text])
    else:
        reliable = _text_extractable(page_text)
        if reliable and not _has_abstract_marker(page_text, abstract_policy["markers"]):
            errors.append("abstract: confirmed abstract page lacks its abstract marker")
    normalized = re.sub(r"\s+", "", page_text)
    for item in sentences:
        label = item.get("id", "<unnamed>")
        if not item.get("text") or item.get("purpose") not in ("problem", "method", "result", "interpretation", "verification", "limitation"):
            errors.append(f"abstract sentence {label}: text/purpose missing")
        qids = set(item.get("question_ids", []))
        cids = set(item.get("claim_ids", []))
        covered |= qids
        used |= cids
        for value in qids - questions:
            errors.append(f"abstract sentence {label}: unknown question {value}")
        for value in cids - supported:
            errors.append(f"abstract sentence {label}: unsupported claim {value}")
        if item.get("purpose") in ("result", "interpretation", "verification") and not cids:
            errors.append(f"abstract sentence {label}: result/verification lacks claim_id")
        if reliable and re.sub(r"\s+", "", item.get("text", "")) not in normalized:
            location = "first page" if abstract_policy is None else f"page {abstract_page}"
            errors.append(f"abstract sentence {label}: not found on PDF {location}")
    for value in questions - covered:
        errors.append(f"abstract: question {value} omitted")
    for value in featured - used:
        errors.append(f"abstract: core claim {value} omitted")
    result_covered = set().union(*(set(item.get("question_ids", [])) for item in sentences
                                  if item.get("purpose") == "result" and item.get("claim_ids")))
    for value in questions - result_covered:
        errors.append(f"abstract: question {value} lacks a supported result sentence")
    if not reliable:
        review = brief.get("manual_abstract_review", {})
        if (review.get("status") != "passed" or not review.get("reviewer") or not review.get("notes")
                or review.get("paper_sha256") != paper_hash):
            errors.append("abstract: PDF text unreliable; current manual page/wording review required")
    if __package__:
        from .abstract_quality import check as check_quality
    else:
        from abstract_quality import check as check_quality
    quality = check_quality(brief, requirements, ledger, paper_hash, minimum_version)
    errors.extend(quality['errors'])
    return {"passed": not errors, "errors": errors, "text_extractable": reliable,
            "quality_profile": quality['profile'], "semantic_quality_certified": False}


def check_formal_research(root, manifest, ledger, *, paper=None, minimum_handoff_version=1, body_bounds=None):
    """Use the same validated research evidence for formal writing and release."""
    if __package__:
        from .reasoning_depth import check_reasoning_depth
        from .research_handoff import check as check_handoff
        from .research_protocol import check_readiness
    else:
        from reasoning_depth import check_reasoning_depth
        from research_handoff import check as check_handoff
        from research_protocol import check_readiness

    errors, gates, documents = [], {}, {}

    def load(path):
        return json.loads(within(root, path).read_text(encoding="utf-8-sig"))

    for key in ("research_protocol", "research_execution", "reasoning_depth", "research_handoff"):
        try:
            documents[key] = load(manifest[key])
        except (KeyError, OSError, ValueError, TypeError) as exc:
            errors.append(f"{key}: {exc}")
    paths = manifest.get("comparison_studies")
    studies = []
    if (not isinstance(paths, list) or any(not isinstance(path, str) or not path.strip() for path in paths)
            or len(set(paths)) != len(paths)):
        errors.append("comparison_studies: distinct path list required")
    else:
        for path in paths:
            try:
                studies.append(load(path))
            except (OSError, ValueError, TypeError) as exc:
                errors.append(f"comparison_studies {path}: {exc}")
    if isinstance(paths, list) and len(studies) == len(paths) and {"research_protocol", "research_execution"} <= documents.keys():
        protocol, execution = documents["research_protocol"], documents["research_execution"]
        readiness = check_readiness(root, protocol, execution, ledger, studies)
        if readiness["closure"] == "ready" and readiness["route"] == "comparison":
            try:
                delivered_index = within(root, manifest["results"])
                if not any(within(root, record["path"]) == delivered_index for record in execution["result_indexes"]):
                    raise ValueError("formal result index differs from the index bound to the executed comparison")
                rows = {row["claim_id"]: row for row in load(manifest["results"])["results"]}
                for claim in ledger["claims"]:
                    claim_id = claim["claim_id"]
                    if claim.get("critical") and claim_id not in rows:
                        raise ValueError(f"formal result index omits comparison claim {claim_id}")
                    for mention in claim.get("paper_mentions", []):
                        value = rows.get(claim_id, {}).get("values", {}).get(mention["value_key"])
                        if value is None or any(value.get(field) != mention.get(field) for field in ("unit", "condition")):
                            raise ValueError(f"{claim_id}: paper mention unit or condition differs from result lineage")
            except (KeyError, OSError, ValueError, TypeError) as exc:
                readiness["errors"].append(f"results: {exc}")
                readiness.update(passed=False, closure="blocked", route=None)
        gates["research_readiness"] = readiness
        errors.extend(f"research_readiness: {message}" for message in readiness["errors"])
        if readiness["closure"] != "ready":
            errors.append("research_readiness: formal research requires ready closure")
        else:
            analytic_context = (protocol, execution) if readiness["route"] == "analytic" else None
            if "reasoning_depth" in documents:
                gates["reasoning_depth"] = check_reasoning_depth(root, documents["reasoning_depth"], ledger, studies,
                                                               analytic_context=analytic_context)
            if "research_handoff" in documents:
                gates["research_handoff"] = check_handoff(root, documents["research_handoff"], ledger, paper, studies,
                                                          analytic_context=analytic_context, minimum_version=minimum_handoff_version, body_bounds=body_bounds)
            for key in ("reasoning_depth", "research_handoff"):
                if key in gates:
                    errors.extend(f"{key}: {message}" for message in gates[key]["errors"])
    return {"passed": not errors, "errors": errors, "gates": gates}


def check_page_boundary_review(root, spec):
    """Reuse the page-budget review and detect an earlier appendix heading."""
    try:
        if __package__:
            from .paper_budget import check_budget
        else:
            from paper_budget import check_budget
        import fitz
        start, end = spec['body_start_page'], spec['appendix_start_page']
        if type(start) is not int or type(end) is not int or end <= start:
            raise ValueError('invalid body boundaries')
        result = check_budget(root, spec, target=end-start, limit=max(30, end-start))
        if result['errors']:
            return result
        with fitz.open(within(Path(root).resolve(), spec['paper'])) as doc:
            for page in range(start, end):
                for line in doc[page-1].get_text().splitlines():
                    if re.fullmatch(r'\s*(?:附\s*录|appendix)(?:\s*[A-Za-z0-9一二三四五六七八九十]+)?(?:\s*[:：]\s*[^。.!?！？]+)?\s*', line, re.I):
                        result['errors'].append(f'page {page}: appendix heading precedes declared boundary')
                        break
        result['passed'] = not result['errors']
        return result
    except (KeyError, TypeError, ValueError, OSError, ImportError, RuntimeError) as exc:
        return {'passed': False, 'errors': [f'page boundary review: {exc}']}


@gate_boundary
def check_delivery_bundle(root, bundle, allow_legacy=False):
    """One final gate: no downstream 'passed' if any upstream stage failed."""
    root = Path(root).resolve()
    errors, gates, source_data = [], {}, {}
    version = bundle.get("schema_version", 1)
    if type(version) is not int or version not in (1, 2, 3, 4, 5):
        return {"passed": False, "errors": ["schema_version must be integer 1/2/3/4 (historical) or 5"], "gates": {}}
    if version < 5 and not allow_legacy:
        return {"passed": False, "errors": ["schema_version 1/2/3/4 requires explicit allow_legacy for historical inspection"], "gates": {}, "profile": f"historical-v{version}", "historical_inspection": False}
    abstract_minimum = bundle.get("abstract_min_schema_version", {4: 2, 5: 3}.get(version, 1))
    if version == 4 and abstract_minimum != 2:
        errors.append("new delivery requires abstract_min_schema_version=2; downgrade only for explicit historical inspection")
        abstract_minimum = 2
    if version == 5 and (type(abstract_minimum) is not int or abstract_minimum != 3):
        errors.append("v5 delivery requires abstract_min_schema_version=3")
        abstract_minimum = 3
    audit = None
    if version == 5:
        try:
            audit = json.loads(within(root, bundle["self_audit"]).read_text(encoding="utf-8-sig"))
            if not isinstance(audit, dict):
                raise ValueError("audit must be an object")
        except (KeyError, OSError, ValueError, TypeError) as exc:
            errors.append(f"self_audit: {exc}")
            audit = None
    abstract_policy, source_rules = None, None
    for key, checker in (
        ("requirements", lambda data: check_requirements(root, data)),
        ("assumptions", check_assumptions),
        ("verification", lambda data: check_verifications(data["verifications"], data.get("core_claims"), root=root if version >= 2 else None)),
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
    if bundle.get("schema_version", 1) >= 2:
        for key, checker in (
            ("official_format", lambda data: check_official_format(
                root, data, source_audit=(audit or {}) if version == 5 else None)),
            ("claim_ledger", lambda data: check_claim_ledger(root, data)),
            ("innovation", lambda data: check_innovation_decision(root, data)),
            ("figure_argument", lambda data: check_figure_argument(root, data)),
        ):
            try:
                data = json.loads(within(root, bundle[key]).read_text(encoding="utf-8-sig"))
                source_data[key] = data
                gates[key] = checker(data)
                if key == "official_format" and version == 5:
                    boundary = check_page_boundary_review(root, data)
                    gates[key]["errors"].extend(boundary["errors"])
                    gates[key]["passed"] = not gates[key]["errors"]
                errors.extend(f"{key}: {message}" for message in gates[key]["errors"])
            except (KeyError, OSError, ValueError, ImportError) as exc:
                errors.append(f"{key}: {exc}")
        if version == 5:
            source_rules = gates.get("official_format", {}).get("applied_rules", {})
            abstract_policy = {
                "page": source_rules.get("abstract_page", {}).get("parameters", {}).get("page"),
                "markers": source_data.get("official_format", {}).get("abstract_markers", ["摘要"]),
            }
        if "claim_ledger" in source_data and "results" in source_data:
            claim_ids = {row.get("claim_id") for row in source_data["claim_ledger"].get("claims", []) if row.get("critical")}
            verified_core = set(source_data.get("verification", {}).get("core_claims", []))
            for claim in claim_ids - verified_core:
                errors.append(f"cross-reference: core claim {claim} absent from verification core list")
            question_ids = {row.get("id") for row in source_data.get("requirements", {}).get("questions", [])}
            assumption_ids = {row.get("id") for row in source_data.get("assumptions", {}).get("assumptions", [])}
            for row in source_data["claim_ledger"].get("claims", []):
                for question in set(row.get("requirement_ids", [])) - question_ids:
                    errors.append(f"cross-reference: claim {row.get('claim_id')} unknown question {question}")
                for assumption in set(row.get("assumption_ids", [])) - assumption_ids:
                    errors.append(f"cross-reference: claim {row.get('claim_id')} unknown assumption {assumption}")
            result_ids = {row.get("claim_id") for row in source_data["results"].get("results", [])}
            for claim in claim_ids - result_ids:
                errors.append(f"cross-reference: critical claim {claim} absent from result index")
            try:
                gates["paper_numbers"] = check_paper_numbers(root, bundle["paper"], source_data["claim_ledger"],
                                                             source_data["results"], abstract_policy=abstract_policy)
                errors.extend(f"paper_numbers: {message}" for message in gates["paper_numbers"]["errors"])
            except (KeyError, OSError, ValueError) as exc:
                errors.append(f"paper_numbers: {exc}")
        if "official_format" in source_data:
            if within(root, source_data["official_format"]["paper"]) != within(root, bundle["paper"]):
                errors.append("cross-reference: format paper differs from delivered paper")
        try:
            abstract = json.loads(within(root, bundle["abstract_brief"]).read_text(encoding="utf-8-sig"))
            if "requirements" in source_data and "claim_ledger" in source_data:
                gates["abstract_brief"] = check_abstract_brief(root, abstract, source_data["requirements"],
                                                                 source_data["claim_ledger"], bundle["paper"],
                                                                 abstract_minimum, abstract_policy=abstract_policy)
                errors.extend(f"abstract_brief: {message}" for message in gates["abstract_brief"]["errors"])
        except (KeyError, OSError, ValueError) as exc:
            errors.append(f"abstract_brief: {exc}")
    if version >= 3:
        if __package__:
            from .reasoning_depth import check_reasoning_depth
            from .layout_quality import check_layout_quality
        else:
            from reasoning_depth import check_reasoning_depth
            from layout_quality import check_layout_quality
        checkers = [("layout_quality", lambda data: check_layout_quality(
            root, data, minimum_version=3 if version == 5 else 1, source_rules=source_rules,
            body_bounds=(source_data.get("official_format", {}).get("body_start_page"), source_data.get("official_format", {}).get("appendix_start_page")) if version == 5 else None))]
        if version < 5:
            checkers.append(("reasoning_depth", lambda data: check_reasoning_depth(root, data, source_data.get("claim_ledger", {}))))
        for key, checker in checkers:
            try:
                data = json.loads(within(root, bundle[key]).read_text(encoding="utf-8-sig"))
                source_data[key] = data
                gates[key] = checker(data)
                errors.extend(f"{key}: {message}" for message in gates[key]["errors"])
                if key == "layout_quality" and within(root, data["pdf"]["path"]) != within(root, bundle["paper"]):
                    errors.append("cross-reference: layout PDF differs from delivered paper")
                if key == "layout_quality" and version < 5:
                    # Same content boundary as check_official_format, also for
                    # images and vector tables which text extraction misses.
                    margins = data.get("content_bounds_pt", {})
                    if any(type(margins.get(side)) not in (int, float) or not math.isfinite(margins[side])
                           or margins[side] < 70.8 for side in ("left", "top", "right", "bottom")):
                        errors.append("cross-reference: layout margins weaker than official format profile")
                    if data.get("abstract_pages") != [1]:
                        errors.append("cross-reference: layout must review the first-page abstract")
            except (KeyError, OSError, ValueError, ImportError) as exc:
                errors.append(f"{key}: {exc}")
    if version == 4:
        if __package__:
            from .comparison_study import check_comparison_study
        else:
            from comparison_study import check_comparison_study
        ledger = source_data.get("claim_ledger", {})
        paths = bundle.get("comparison_studies")
        covered = set()
        if not isinstance(paths, list) or not paths or any(not isinstance(p, str) or not p.strip() for p in paths) or len(paths) != len(set(paths)):
            errors.append("comparison_studies: nonempty distinct path list required")
        else:
            gates["comparison_studies"] = []
            for path in paths:
                try:
                    study = json.loads(within(root, path).read_text(encoding="utf-8-sig"))
                    result = check_comparison_study(root, study, ledger)
                    gates["comparison_studies"].append(result)
                    errors.extend(f"comparison_studies {path}: {message}" for message in result["errors"])
                    if result["passed"]:
                        covered.update(study["claim_ids"])
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    errors.append(f"comparison_studies {path}: {exc}")
        critical = {row.get("claim_id") for row in ledger.get("claims", []) if row.get("critical") is True}
        for claim in critical - covered:
            errors.append(f"comparison coverage missing for critical claim {claim}")
    if version in (4, 5):
        if __package__:
            from .revision_review import check_revision_review
        else:
            from revision_review import check_revision_review
        ledger = source_data.get("claim_ledger", {})
        try:
            review = json.loads(within(root, bundle["revision_review"]).read_text(encoding="utf-8-sig"))
            gates["revision_review"] = check_revision_review(root, review, ledger, bundle["paper"])
            errors.extend(f"revision_review: {message}" for message in gates["revision_review"]["errors"])
        except (KeyError, OSError, ValueError, TypeError) as exc:
            errors.append(f"revision_review: {exc}")
    provenance = {}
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
    if version == 5:
        if __package__:
            from .delivery_audit_dependencies import check_release_audit, check_final_manifest, check_figure_dependencies
        else:
            from delivery_audit_dependencies import check_release_audit, check_final_manifest, check_figure_dependencies
        research = check_formal_research(root, bundle, ledger, paper=bundle.get("paper"), minimum_handoff_version=2,
                                         body_bounds=(source_data.get("official_format", {}).get("body_start_page"), source_data.get("official_format", {}).get("appendix_start_page")))
        errors.extend(research["errors"])
        gates.update(research["gates"])
        layout = source_data.get("layout_quality", {})
        gates["figure_dependencies"] = check_figure_dependencies(root, bundle, layout)
        if not gates["figure_dependencies"]["passed"] and gates.get("layout_quality", {}).get("passed"):
            gates["layout_quality"]["passed"] = False
            gates["layout_quality"]["errors"].append("final PDF visual review has stale or invalid figure dependencies")
        if audit is not None:
            audit_result = check_release_audit(root, bundle, audit, provenance, source_data)
            gates["self_audit"] = audit_result
            gates["final_manifest"] = check_final_manifest(
                root, bundle, audit, layout,
                expected_skill_lock_sha256=audit_result.get("runtime_skill_lock_sha256"))
        for key in ("self_audit", "final_manifest", "figure_dependencies"):
            if key not in gates or gates[key]["passed"]:
                continue
            messages = [message for group in ("errors", "pending_checks", "release_blockers", "missing_formats")
                        for message in gates[key].get(group, [])]
            errors.extend(f"{key}: {message}" for message in (messages or ["review has unresolved issues"]))
    try:
        paper = within(root, bundle["paper"])
        if not paper.is_file() or paper.stat().st_size == 0:
            errors.append("paper: missing or empty")
        if version == 5 and paper.is_relative_to(root / "drafts"):
            errors.append("paper: exploratory drafts cannot be delivered")
    except (KeyError, OSError, ValueError) as exc:
        errors.append(f"paper: {exc}")
    return {"passed": not errors, "errors": errors, "gates": gates,
            "profile": f"historical-v{version}" if version < 5 else "hardened-v5",
            "historical_inspection": version < 5}


@gate_boundary
def check_delivery_manifest(root, manifest, *, allow_legacy=False):
    """Load the declared run manifest for either delivery CLI."""
    bundle = json.loads(within(root, manifest).read_text(encoding="utf-8-sig"))
    return check_delivery_bundle(root, bundle, allow_legacy=allow_legacy)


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
    for name in ("requirements-plan", "requirements", "assumptions", "verification", "results", "official-format", "claim-ledger", "innovation", "figure-argument", "delivery"):
        cmd = sub.add_parser(name)
        cmd.add_argument("manifest", type=Path)
        if name in ("requirements-plan", "requirements", "results", "official-format", "claim-ledger", "innovation", "figure-argument", "delivery"):
            cmd.add_argument("--root", type=Path, required=True)
        if name == "delivery":
            cmd.add_argument("--allow-legacy", action="store_true", help="Explicit historical inspection only; never use to release a new run")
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
    elif args.command == "delivery":
        result = check_delivery_manifest(args.root, args.manifest, allow_legacy=args.allow_legacy)
    else:
        data = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        result = {"requirements-plan": lambda: check_requirements(args.root, data, require_artifacts=False),
                  "requirements": lambda: check_requirements(args.root, data),
                  "assumptions": lambda: check_assumptions(data),
                  "verification": lambda: check_verifications(data["verifications"], data.get("core_claims")),
                  "results": lambda: check_result_index(args.root, data),
                  "official-format": lambda: check_official_format(args.root, data),
                  "claim-ledger": lambda: check_claim_ledger(args.root, data),
                  "innovation": lambda: check_innovation_decision(args.root, data),
                  "figure-argument": lambda: check_figure_argument(args.root, data)}[args.command]()
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    raise SystemExit(int(result.get("passed") is False))


if __name__ == "__main__":
    main()
