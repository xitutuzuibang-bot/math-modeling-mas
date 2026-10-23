"""Small reusable building blocks for large exports, checkpoints and shared numbers."""
import argparse
import csv
import json
import os
from pathlib import Path
import re

from quality_gates import check_result_index, estimate_xlsx, sha256, within


def export_csv_sheets(sheet_files, output, *, decimals=4):
    """Preflight sizes, then select ordinary or streaming XLSX writer."""
    from openpyxl import Workbook
    output = Path(output)
    if not isinstance(decimals, int) or decimals < 0 or decimals > 12:
        raise ValueError("decimals must be an integer from 0 to 12")
    plans = []
    for name, csv_path in sheet_files:
        if len(name) > 31 or not name or any(ch in name for ch in "[]:*?/\\"):
            raise ValueError("invalid worksheet name")
        with Path(csv_path).open(newline="", encoding="utf-8-sig") as stream:
            count, width, ragged = 0, None, False
            for row in csv.reader(stream):
                count += 1
                if width is None:
                    width = len(row)
                ragged |= len(row) != width
        if not count or ragged:
            raise ValueError(f"empty or ragged CSV: {csv_path}")
        estimate_xlsx(max(count - 1, 1), width)
        plans.append({"name": name, "path": csv_path, "rows": count - 1, "columns": width})
    if len({plan["name"] for plan in plans}) != len(plans):
        raise ValueError("duplicate worksheet names")
    total_cells = sum((plan["rows"] + 1) * plan["columns"] for plan in plans)
    streaming = total_cells >= 1_000_000
    book = Workbook(write_only=streaming)
    if not streaming:
        book.remove(book.active)
    report = []
    for plan in plans:
        name, csv_path = plan["name"], plan["path"]
        sheet = book.create_sheet(name)
        rows = 0
        with Path(csv_path).open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.reader(stream):
                if rows:
                    converted = []
                    for position, value in enumerate(row):
                        if value == "":
                            converted.append(None)
                        else:
                            try:
                                number = float(value)
                            except ValueError:
                                converted.append(value)
                            else:
                                number = number if position == 0 else round(number, decimals)
                                if streaming:
                                    from openpyxl.cell import WriteOnlyCell
                                    cell = WriteOnlyCell(sheet, value=number)
                                    if position:
                                        cell.number_format = "0." + "0" * decimals
                                    converted.append(cell)
                                else:
                                    converted.append(number)
                    sheet.append(converted)
                    if not streaming:
                        for position, value in enumerate(converted[1:], 2):
                            if isinstance(value, (int, float)):
                                sheet.cell(row=rows + 1, column=position).number_format = "0." + "0" * decimals
                else:
                    sheet.append([value if position == 0 else float(value) if _is_float(value) else value
                                  for position, value in enumerate(row)])
                rows += 1
        report.append({"sheet": name, "data_rows": max(rows - 1, 0), "source_sha256": sha256(csv_path)})
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    try:
        book.save(partial)
        os.replace(partial, output)
    finally:
        partial.unlink(missing_ok=True)
    return {"path": str(output), "sha256": sha256(output), "estimated_cells": total_cells,
            "writer": "openpyxl_write_only" if streaming else "openpyxl_standard", "sheets": report}


def _is_float(value):
    try:
        float(value)
        return True
    except ValueError:
        return False


def save_checkpoint(path, state, dependencies):
    """Atomically save JSON-compatible solver state plus exact input/code hashes."""
    path = Path(path)
    if not isinstance(state, dict) or not dependencies:
        raise ValueError("checkpoint needs state and dependencies")
    rows = [{"path": str(Path(p).resolve()), "sha256": sha256(p)} for p in dependencies]
    payload = {"state": state, "dependencies": rows}
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    os.replace(partial, path)
    return payload


def load_checkpoint(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    for row in payload["dependencies"]:
        source = Path(row["path"])
        if not source.is_file() or sha256(source) != row["sha256"]:
            raise RuntimeError(f"checkpoint stale: {source}")
    return payload["state"]


def affected_by_changes(root, index):
    """Report every result and paper location whose declared dependency changed."""
    root = Path(root)
    affected = []
    for row in index.get("results", []):
        stale = []
        for file in row.get("dependencies", []) + row.get("outputs", []):
            try:
                path = within(root, file["path"])
                if not path.is_file() or sha256(path) != file["sha256"]:
                    stale.append(file["path"])
            except (KeyError, ValueError):
                stale.append("invalid dependency")
        if stale:
            affected.append({"claim_id": row.get("claim_id"), "changed": stale,
                             "outputs": [x.get("path") for x in row.get("outputs", [])],
                             "paper_locations": row.get("paper_locations", []),
                             "figures": row.get("figures", [])})
    return affected


TOKEN = re.compile(r"\{\{claim:([A-Za-z0-9_.-]+):([A-Za-z0-9_.-]+)\}\}")


def render_from_index(root, index, source_text):
    """Fill prose/figure captions from the same verified result index."""
    checked = check_result_index(root, index)
    if not checked["passed"]:
        raise RuntimeError("result index stale: " + "; ".join(checked["errors"]))
    claims = {row["claim_id"]: row for row in index["results"]}
    def replace(match):
        claim, key = match.groups()
        try:
            value = claims[claim]["values"][key]
        except KeyError as exc:
            raise ValueError(f"missing indexed value: {claim}.{key}") from exc
        if isinstance(value, dict):
            if "display" not in value:
                raise ValueError(f"missing display value: {claim}.{key}")
            return str(value["display"])
        return str(value)
    return TOKEN.sub(replace, source_text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    exp = sub.add_parser("export")
    exp.add_argument("--sheet", action="append", required=True, help="NAME=source.csv")
    exp.add_argument("--output", type=Path, required=True)
    exp.add_argument("--decimals", type=int, default=4)
    est = sub.add_parser("estimate")
    for key in ("rows", "columns", "sheets"):
        est.add_argument(key, type=int)
    stale = sub.add_parser("stale")
    stale.add_argument("index", type=Path)
    stale.add_argument("--root", type=Path, required=True)
    render = sub.add_parser("render")
    render.add_argument("index", type=Path)
    render.add_argument("source", type=Path)
    render.add_argument("--root", type=Path, required=True)
    render.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "export":
        pairs = [part.split("=", 1) for part in args.sheet]
        if any(len(pair) != 2 for pair in pairs):
            parser.error("--sheet must be NAME=path.csv")
        result = export_csv_sheets(pairs, args.output, decimals=args.decimals)
    elif args.command == "estimate":
        result = estimate_xlsx(args.rows, args.columns, args.sheets)
    elif args.command == "stale":
        result = affected_by_changes(args.root, json.loads(args.index.read_text(encoding="utf-8-sig")))
    else:
        index = json.loads(args.index.read_text(encoding="utf-8-sig"))
        output = render_from_index(args.root, index, args.source.read_text(encoding="utf-8-sig"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
        result = {"output": str(args.output), "sha256": sha256(args.output)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
