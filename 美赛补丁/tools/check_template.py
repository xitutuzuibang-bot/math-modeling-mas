"""Compile a synthetic Shu Wei template fixture and check extracted layout.

Builds live only in system temp. This is a template regression check, not a
signed contest-paper layout review and not an invocation of the base system.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
PATCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PATCH))
from adapters.shuwei_format import (  # noqa: E402
    _embedded_times, _font_name, _has_complete_contents, _header, _lines,
)

TITLE = "A Reproducible Model for Evidence-Based Decisions"
SUMMARY = (
    "We construct a mathematical model that connects observed measurements with practical decisions. "
    "The model distinguishes uncertainty in the data from uncertainty in its parameters. "
    "Independent validation compares predicted outcomes with retained observations, and sensitivity "
    "analysis identifies the assumptions that influence the conclusions. The results provide a "
    "reproducible basis for selecting an appropriate decision under the stated constraints."
)
KEYWORDS = "mathematical modeling; validation; sensitivity analysis"
BODY = r"""\section{Introduction}
This verification fixture checks the layout of a short English paper. The prose uses the required twelve-point Times New Roman font. The evidence retained with the template concerns physical layout and does not represent a contest solution.
\subsection{A deliberately long subsection heading that wraps across more than one line in the table of contents and tests the official numbered layout}
The numerical method connects a clearly stated objective with the constraints that define feasible decisions. Its conclusions depend on the stated assumptions, the observations retained for validation, and the sensitivity of the resulting estimates.
\begin{table}[htbp]\centering
\caption{An illustrative comparison of model outputs}
\begin{tabular}{lr}\toprule Quantity & Value \\\midrule Scenario A & 1.0 \\ Scenario B & 2.0 \\\bottomrule\end{tabular}
\end{table}
\begin{figure}[htbp]\centering\fbox{\rule{0pt}{20mm}\rule{60mm}{0pt}}
\caption{A placeholder for a verified model diagram}
\end{figure}
\section{Validation and limitations}
This fixture confirms that the body begins on the third physical page. It checks section numbering, a complete table of contents, embedded fonts, caption placement, and sequential printed page numbers.
"""


def compile_twice(folder, stem):
    logs = []
    for _ in range(2):
        result = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", stem + ".tex"],
            cwd=folder, capture_output=True, encoding="utf-8", errors="replace",
        )
        if result.returncode:
            raise RuntimeError(result.stdout[-4000:] + result.stderr[-1000:])
        logs.append(result.stdout)
    warnings = [line for line in logs[-1].splitlines()
                if any(term in line for term in ("Overfull", "undefined", "Warning"))]
    return warnings


def spans(page):
    return [s for b in page.get_text("dict")["blocks"]
            for line in b.get("lines", []) for s in line["spans"] if s["text"].strip()]


def anchors(doc):
    result = {}
    for page_no, labels in ((1, ("Problem Chosen", "2026", "ShuWei Cup", "Summary Sheet",
                                  "Team Control Number", TITLE, "Summary")),
                            (2, ("Contents", "Content")),
                            (3, ("Introduction", "Team # SWBMCM2600001"))):
        for item in spans(doc[page_no - 1]):
            if item["text"].strip() in labels:
                label = "Contents" if item["text"].strip() == "Content" else item["text"].strip()
                result.setdefault(f"p{page_no}:{label}", {
                    "bbox": [round(x, 3) for x in item["bbox"]],
                    "origin": [round(x, 3) for x in item["origin"]],
                    "font": item["font"], "size_pt": round(item["size"], 3),
                })
    return result


def main():
    import fitz
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    source = PATCH / "templates/shuwei-paper.tex"
    text = source.read_text(encoding="utf-8")
    values = {"ProblemID": "A", "TeamCode": "SWBMCM2600001", "PaperTitle": TITLE,
              "PaperSummary": SUMMARY, "PaperKeywords": KEYWORDS}
    for key, value in values.items():
        text = text.replace("\\newcommand{\\" + key + "}{}",
                            "\\newcommand{\\" + key + "}{" + value + "}")
    text = text.replace("% BODY", BODY)
    with tempfile.TemporaryDirectory(prefix="shuwei-template-") as temp:
        folder = Path(temp)
        (folder / "patched.tex").write_text(text, encoding="utf-8")
        warnings = compile_twice(folder, "patched")
        doc = fitz.open(folder / "patched.pdf")
        rows = [_lines(p, fitz.TEXTFLAGS_DICT) for p in doc]
        checks = {
            "summary_on_physical_page_1": "\nSummary\n" in doc[0].get_text(),
            "contents_dedicated_physical_page_2": _has_complete_contents(rows[1]),
            "body_physical_page_3_and_printed_page_1": _header(rows[2], doc[2].rect.height, "ASWBMCM2600001", "SWBMCM2600001", 1),
            "A4_all_pages": all(abs(p.rect.width - 595.276) < .5 and abs(p.rect.height - 841.89) < .5 for p in doc),
            "embedded_Times_New_Roman_body": "timesnewroman" in _embedded_times(doc, doc[2], "timesnewroman"),
            "no_overfull_or_unresolved_warning": not warnings,
        }
        # Match the official singular heading and dotted section number, with
        # a genuinely wrapped entry. Incomplete continuation must still fail.
        wrapped = [(80, "Content", []), (100, "1. A heading", [
            {"text": "1.", "origin": (70, 100), "size": 12, "bbox": (70, 90, 80, 102)},
            {"text": "A heading", "origin": (90, 100), "size": 12, "bbox": (90, 90, 140, 102)}]),
            (115, "continues . . . 1", [
                {"text": "continues . . . 1", "origin": (90, 115), "size": 12, "bbox": (90, 105, 500, 117)}])]
        checks["official_wrapped_dotted_contents_accepted"] = _has_complete_contents(wrapped)
        wrapped[2][2][0]["origin"] = (70, 115)
        checks["official_left_aligned_continuation_accepted"] = _has_complete_contents(wrapped)
        checks["unfinished_contents_still_rejected"] = not _has_complete_contents(wrapped[:-1])
        body_spans = [s for p in list(doc)[2:] for s in spans(p)
                      if s["bbox"][1] > 70 and _font_name(s["font"]) == "timesnewroman"]
        checks["regular_prose_12_tex_points"] = all(abs(s["size"] - 12) <= .1 for s in body_spans)
        output = {"passed": all(checks.values()), "checks": checks, "warnings": warnings,
                  "template_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                  "fixture_pdf_sha256": hashlib.sha256((folder / "patched.pdf").read_bytes()).hexdigest(),
                  "pages": len(doc), "patched_anchors": anchors(doc),
                  "contents_rows": rows[1],
                  "scope": "Synthetic fixture only; signed full-paper review still required."}
        # Use the retained official class as a coordinate reference, with the
        # same metadata and prose. Only its published 2026 sources are extracted.
        with zipfile.ZipFile(PATCH / "requirements/sources/official-template-2026.zip") as archive:
            for name in archive.namelist():
                if name.endswith((".cls", ".cfg")):
                    (folder / Path(name).name).write_bytes(archive.read(name))
        reference = (r"\documentclass{swmcmthesis}\title{" + TITLE
                     + r"}\baominghao{SWBMCM2600001}\zubie{A}\date{2026}\abstract{" + SUMMARY
                     + r"}\keywords{" + KEYWORDS + r"}\begin{document}\maketitle\tableofcontents"
                     + r"\newpage\setcounter{page}{1}" + BODY + r"\end{document}")
        (folder / "reference.tex").write_text(reference, encoding="utf-8")
        output["official_reference_warnings"] = compile_twice(folder, "reference")
        ref = fitz.open(folder / "reference.pdf")
        output["official_anchors"] = anchors(ref)
        output["anchor_origin_delta_pt"] = {
            key: [round(a - b, 3) for a, b in zip(item["origin"], output["official_anchors"][key]["origin"])]
            for key, item in output["patched_anchors"].items() if key in output["official_anchors"]
        }
        output["checks"]["official_cover_anchor_baselines_within_0_2pt"] = all(
            abs(delta[1]) <= .2 for key, delta in output["anchor_origin_delta_pt"].items()
            if key.startswith("p1:")
        )
        output["checks"]["official_body_heading_origin_matched"] = all(
            abs(v) <= .02 for v in output["anchor_origin_delta_pt"]["p3:Introduction"]
        )
        output["passed"] = all(output["checks"].values())
        if args.preview:
            from PIL import Image
            images = []
            for current in (ref, doc):
                pix = current[0].get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False)
                images.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
            result = Image.new("RGB", (images[0].width * 2, images[0].height), "#eeeeee")
            result.paste(images[0], (0, 0)); result.paste(images[1], (images[0].width, 0))
            args.preview.parent.mkdir(parents=True, exist_ok=True)
            result.save(args.preview)
            Image.merge("RGB", (images[0].convert("L"), images[1].convert("L"),
                                images[1].convert("L"))).save(
                args.preview.with_name(args.preview.stem + "-overlay.png"))
            # Keep the remaining synthetic pages available for visual QA.
            for i in range(1, len(doc)):
                doc[i].get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False).save(
                    args.preview.with_name(args.preview.stem + f"-page-{i + 1}.png"))
        if args.evidence:
            args.evidence.parent.mkdir(parents=True, exist_ok=True)
            args.evidence.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(output, ensure_ascii=False, indent=2))
        doc.close(); ref.close()
    return 0 if output["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
