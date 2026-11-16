"""Reconcile precisely identified PDF spans with the signed Shu Wei review."""

from collections import Counter
from hashlib import sha256
from math import isfinite
import re
import unicodedata


OCCUPANCY_ERRORS = {
    "abstract measurement policy requires source, basis and target fraction",
    "abstract measurement target outside tolerance; confirmed sourced override required",
}
TEXT_OVERFLOW = re.compile(r"page (\d+): text (\d+) overflow bbox=")
MATH_FACE = re.compile(r"(?:[A-Z]{6}\+)?CMMI\d+")
MATH_WORD = re.compile(r"[^\W\d_]{2,4}")


def reconcile_layout(doc, layout, profile, base_result):
    """Keep the base checker result and verify only the scoped Shu Wei differences."""
    summary_policy = layout.get("shuwei_summary_occupancy")
    measure = layout.get("abstract_measurement", {})
    measured = base_result.get("abstract_measurement")
    summary_without_target = False
    if summary_policy is not None:
        rule = next(rule for rule in profile["rules"] if rule["id"] == "summary_physical_page")
        policy = measure["policy"]
        summary_without_target = (
            summary_policy == "measure_without_numeric_target"
            and profile.get("competition") == "Shu Wei Cup"
            and rule["status"] == "confirmed" and rule["value"] == 1
            and policy["source"] == f"{rule['source_id']}, {rule['locator']}"
            and layout["abstract_pages"] == [1] and measure["page"] == 1
            and all(policy[key] is None for key in ("basis", "target_fraction", "tolerance"))
            and "target_override" not in measure
        )
        if not summary_without_target:
            raise ValueError("Summary occupancy policy must cite the confirmed Shu Wei page rule")

    check_ink = layout.get("shuwei_verify_ink_bounds", False)
    if type(check_ink) is not bool:
        raise ValueError("shuwei_verify_ink_bounds must be boolean")
    objects = {(item["page"], item["kind"], item["index"]): item["bbox"]
               for item in base_result.get("objects", [])}
    resolved, remaining = [], []
    display_lists = {}
    for error in base_result["errors"]:
        if summary_without_target and measured and error in OCCUPANCY_ERRORS:
            resolved.append({"original_error": error, "basis": "Shu Wei Summary rule has no numeric target"})
            continue
        match = TEXT_OVERFLOW.match(error) if check_ink else None
        if match:
            page, index = map(int, match.groups())
            bbox = objects.get((page, "text", index))
            if bbox is not None and _text_inside_ink_bounds(
                doc[page - 1], bbox, layout["content_bounds_pt"], display_lists
            ):
                resolved.append({"original_error": error, "basis": "no rendered ink in escaped bounds at 576 dpi"})
                continue
        remaining.append(error)
    return {
        "passed": not remaining, "errors": remaining, "resolved_issues": resolved,
        "base_passed": base_result["passed"], "base_errors": base_result["errors"],
        "abstract_measurement": measured, "body_whitespace": base_result.get("body_whitespace", []),
    }


def _text_inside_ink_bounds(page, bbox, margins, display_lists):
    from pymupdf import Rect, Matrix, csGRAY

    frame = page.rect
    box = Rect(bbox)
    if box.is_empty or box not in frame:
        return False
    # Keep the base gate's 1-point tolerance. The display list renders the
    # actual page without annotations, so adjacent ink can only veto a correction.
    allowed = Rect(frame.x0 + margins["left"] - 1, frame.y0 + margins["top"] - 1,
                   frame.x1 - margins["right"] + 1, frame.y1 - margins["bottom"] + 1)
    interior = box & allowed
    if interior.is_empty:
        return False
    display = display_lists.get(page.number)
    if display is None:
        display = display_lists[page.number] = page.get_displaylist(annots=False)
    matrix = Matrix(8, 8)

    def ink(clip):
        return 255 != min(display.get_pixmap(matrix=matrix, colorspace=csGRAY, clip=clip).samples,
                          default=255)

    outside = (
        Rect(box.x0, box.y0, interior.x0, box.y1),
        Rect(box.x0, box.y0, box.x1, interior.y0),
        Rect(interior.x1, box.y0, box.x1, box.y1),
        Rect(box.x0, interior.y1, box.x1, box.y1),
    )
    return not any(ink(clip) for clip in outside if not clip.is_empty) and ink(interior)


def span_key(span):
    return (span["text"], span["font"], round(span["size"], 4),
            tuple(round(value, 3) for value in span["bbox"]))


def reviewed_non_prose(doc, rows, layout, body_bounds, text_flags, lines, resolve):
    """Return only individually identified mathematical or placed-form spans."""
    records = layout.get("shuwei_non_prose_spans", [])
    if not isinstance(records, list):
        raise ValueError("shuwei_non_prose_spans must contain individual span records")
    first, end = body_bounds
    page_checks = {item["page"]: item["checks"] for item in layout["review"]["pages"]}
    page_spans, resolved, figures, sources = {}, {}, {}, {}
    for record in records:
        page = record["page"]
        if (type(page) is not int or not first <= page < end
                or not isinstance(record.get("reason"), str) or not record["reason"].strip()
                or type(record["size"]) not in (float, int) or not 0 < record["size"] < 100
                or not isinstance(record["bbox"], list) or len(record["bbox"]) != 4
                or not all(type(v) in (float, int) and isfinite(v) for v in record["bbox"])):
            raise ValueError("non-prose span needs exact body page, text metrics and a review reason")
        if page not in page_spans:
            page_spans[page] = Counter(span_key(span) for _, _, spans in rows[page - 1] for span in spans)
        key = span_key(record)
        if page_spans[page][key] != 1 or (page, key) in resolved:
            raise ValueError(f"page {page}: non-prose record must match exactly one distinct PDF span")
        checks = page_checks[page]
        if record["role"] == "math" and checks.get("formulas") == "passed":
            _validate_math(record, resolve, sources)
        elif record["role"] == "figure_label" and checks.get("captions") == "passed" and (
            checks.get("shuwei_captions_and_figures") == "passed"
        ):
            figure = (page, record["form_xref"], record["figure"])
            if figure not in figures:
                figures[figure] = _placed_figure(doc, rows[page - 1], figure, text_flags, lines)
            if figures[figure][key] != 1:
                raise ValueError(f"page {page}: label is not uniquely painted by the reviewed figure")
        else:
            raise ValueError(f"page {page}: non-prose span requires matching formula or caption review")
        resolved[page, key] = record
    return resolved, {path: digest for path, (digest, _) in sources.items()}


def _validate_math(record, resolve, sources):
    token = record["text"].strip()
    if not (MATH_FACE.fullmatch(record["font"]) and MATH_WORD.fullmatch(token)):
        raise ValueError("math span must be a short TeX math-italic symbol token")
    source = record["source"]
    path = source["path"]
    if path not in sources:
        artifact = resolve(path)
        if artifact.suffix.lower() != ".tex":
            raise ValueError("math source must be a bound TeX source file")
        data = artifact.read_bytes()
        sources[path] = (sha256(data).hexdigest(), data.decode("utf-8-sig"))
    digest, text = sources[path]
    fragment = source["fragment"]
    if (source["sha256"] != digest or fragment not in text
            or not re.fullmatch(r"\\\(.+\\\)|\\\[.+\\\]", fragment)):
        raise ValueError("math span requires the exact math fragment in a current source file")

    def greek(command):
        try:
            return unicodedata.lookup("GREEK SMALL LETTER " + command[1].upper())
        except KeyError:
            return ""

    letters = re.sub(r"\\([A-Za-z]+)", greek, fragment)
    if token not in "".join(letters.split()):
        raise ValueError("math source fragment does not contain the PDF token")


def _placed_figure(doc, rows, figure, text_flags, lines):
    # Remove one actual top-level Form invocation in an in-memory copy. Text
    # which stays on the page cannot be promoted to a label by drawing a box.
    import pymupdf as fitz
    from pypdf.generic import ContentStream

    number, xref, label = figure
    page = doc[number - 1]
    names = ["/" + name for ref, name, parent, _ in page.get_xobjects() if ref == xref and parent == 0]
    if type(xref) is not int or type(label) is not int or label <= 0 or len(names) != 1:
        raise ValueError("figure label needs a placed Form XObject and a positive figure number")
    contents = ContentStream(None, None)
    contents.set_data(page.read_contents())
    operations = contents.operations
    remove = [i for i, (args, operator) in enumerate(operations) if operator == b"Do" and args == names]
    if len(remove) != 1:
        raise ValueError("reviewed figure needs exactly one page-level Form invocation")
    contents.operations = [operation for i, operation in enumerate(operations) if i != remove[0]]

    def graphic_boxes(current):
        return Counter([tuple(item["rect"]) for item in current.get_drawings()]
                       + [tuple(item["bbox"]) for item in current.get_image_info()])

    with fitz.open(stream=doc.tobytes(), filetype="pdf") as stripped:
        stripped_page = stripped[number - 1]
        stream = stripped.get_new_xref()
        stripped.update_object(stream, "<<>>")
        stripped.update_stream(stream, contents.get_data())
        stripped_page.set_contents(stream)
        other_rows = lines(stripped_page, text_flags)
        graphics = graphic_boxes(page) - graphic_boxes(stripped_page)
    caption = [y for y, text, _ in other_rows if re.match(rf"Figure\s+{label}[:.](?:\s|$)", text, re.I)]
    if not graphics or len(caption) != 1 or max(box[3] for box in graphics) >= caption[0]:
        raise ValueError("reviewed label needs actual graphics and a matching caption below the placed form")
    before = Counter(span_key(span) for _, _, spans in rows for span in spans)
    after = Counter(span_key(span) for _, _, spans in other_rows for span in spans)
    if after - before:
        raise ValueError("figure attribution changed other page text")
    return Counter({key: count for key, count in (before - after).items()
                    if key[-1][3] < caption[0]})
