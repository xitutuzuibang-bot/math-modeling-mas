"""Fast evidence gate for a completed modeling workspace; does not rerun the model."""
import argparse
import hashlib
import json
from pathlib import Path


def check(workspace):
    workspace = Path(workspace).resolve()
    errors = []
    required = ["state.json", "evidence/summary.json", "evidence/workbook_verification.json",
                "tasks/model_audit/final_audit.md", "tasks/final_auditor/final_audit.md",
                "deliverables/交付清单.json",
                "deliverables/A题论文_第一版.pdf", "deliverables/result1.xlsx",
                "deliverables/result2.xlsx", "deliverables/result3.xlsx", "deliverables/result4.xlsx"]
    for name in required:
        if not (workspace / name).is_file():
            errors.append("missing: " + name)
    if errors:
        return {"passed": False, "errors": errors}
    state = json.loads((workspace / "state.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((workspace / "evidence/summary.json").read_text(encoding="utf-8-sig"))
    wb = json.loads((workspace / "evidence/workbook_verification.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((workspace / "deliverables/交付清单.json").read_text(encoding="utf-8-sig"))
    if state.get("stage") != "delivered_for_human_review":
        errors.append("workspace not marked delivered_for_human_review")
    if wb.get("status") != "passed" or any(x.get("status") != "passed" for x in wb.get("checks", [])):
        errors.append("workbook readback evidence failed")
    if len(wb.get("checks", [])) != 7:
        errors.append("expected seven workbook sheet checks including surface position")
    expected = {"result1.xlsx": 1800, "result2.xlsx": 205810, "result3.xlsx": 3431, "result4.xlsx": 3050}
    seen = {name: [] for name in expected}
    for item in wb.get("checks", []):
        name = item.get("file")
        if name in expected:
            seen[name].append(item.get("data_rows"))
    for name, rows in expected.items():
        if not seen[name] or any(n != rows for n in seen[name]):
            errors.append("row coverage mismatch: " + name)
    for key in ("3", "4"):
        result = state.get("results", {}).get(key, {})
        numerical = summary.get("primary", {}).get(key, {})
        if result.get("strict_integer_s") != numerical.get("accepted_integer_s"):
            errors.append("stop time mismatch: problem " + key)
        if not numerical.get("integer_max_C", 1) < 0.15:
            errors.append("strict threshold not verified: problem " + key)
    tracked = {r.get("path"): r for r in manifest if isinstance(r, dict) and str(r.get("path", "")).startswith("deliverables/")}
    for name in ["A题论文_第一版.pdf", *expected]:
        path = workspace / "deliverables" / name
        entry = tracked.get("deliverables/" + name)
        if not entry:
            errors.append("missing delivery manifest entry: " + name)
        elif entry.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest():
            errors.append("delivery hash mismatch: " + name)
    return {"passed": not errors, "errors": errors,
            "scope": "artifact_presence_hashes_recorded_rows_and_stop_consistency_only",
            "human_review": state.get("human_review"),
            "not_checked": ["PDE recomputation", "physical model validity", "full spreadsheet cell readback", "competition rules"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    result = check(parser.parse_args().workspace)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(int(not result["passed"]))
