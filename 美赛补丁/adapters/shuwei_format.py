"""Check Shu Wei Cup paper format against physical pages and retained review evidence."""

from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
import re
import stat

from .base_bridge import PATCH_ROOT, SYSTEM_DIRECTORY, load_base_module, verify_base
from .shuwei_pdf_evidence import reconcile_layout, reviewed_non_prose, span_key


BOUNDARY_KEYS = (
    "body_start_page", "body_end_exclusive", "ai_report_start_page",
    "ai_report_end_page", "appendix_start_page",
)
CONTENTS = re.compile(r"(?:table of )?contents?", re.IGNORECASE)
CONTENTS_ENTRY = re.compile(r".+\S\s+\d+\s*$")
CONTENTS_SECTION = re.compile(r"(?:[A-Z]|\d+)(?:\.\d+)*\.?$")
CONTENTS_LEADERS = re.compile(r"(?:\.\s*){3,}\d+\s*$")
AI_REPORT = re.compile(r"AI (?:tools? (?:use|usage)|use|usage) report", re.IGNORECASE)
APPENDIX = re.compile(r"(?:appendix|appendices)(?:\s+[^.]+)?", re.IGNORECASE)
TEAM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
PDF_HYPHENS = str.maketrans({"\u00ad": "-", "\u2010": "-", "\u2011": "-"})
WORD = re.compile(r"[A-Za-z]{2,}")
A4_PT = (210 * 72 / 25.4, 297 * 72 / 25.4)
REVIEW_CHECKS = {
    "paper_language": ("shuwei_language",),
    "anonymous_paper": ("shuwei_anonymity",),
    "charts_in_english": ("shuwei_captions_and_figures",),
    "figure_caption_position": ("shuwei_captions_and_figures",),
    "table_caption_position": ("shuwei_captions_and_figures",),
    "excluded_section_scope": ("shuwei_excluded_section_scope",),
}
FORMAL_AMBIGUITIES = ("printed_page_denominator_scope", "submission_source_programs")


def _finish(result):
    pending = result["pending_checks"]
    result["technical_passed"] = not result["errors"] and not any(
        item["scope"] == "technical" for item in pending
    )
    result["passed"] = not result["errors"] and not pending
    return result


def _outcome(result, rule, status, reason, scope="technical"):
    item = {
        "id": rule["id"], "source_id": rule.get("source_id"), "locator": rule.get("locator"),
        "value": rule.get("value"), "status": status, "scope": scope, "reason": reason,
    }
    result["applied_rules"].append(item)
    if status == "pending":
        result["pending_checks"].append(item)
    if status == "fail":
        result["errors"].append(f"{rule['id']}: {reason}")


def _relative(root, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("file path must be a nonempty run-relative string")
    path = PureWindowsPath(value)
    if path.anchor or ".." in path.parts or any(":" in part for part in path.parts):
        raise ValueError(f"path must stay relative to the run: {value}")
    source = root
    for part in path.parts:
        source = source / part
        info = source.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"linked evidence path is outside the supported run layout: {value}")
    source = source.resolve()
    if not source.is_relative_to(root) or not source.is_file():
        raise ValueError(f"expected a file inside the run: {value}")
    return source


def _paper_id(problem, team):
    if not isinstance(problem, str) or problem not in {"A", "B", "C", "D"}:
        raise ValueError("problem must be one of A, B, C, D")
    if not isinstance(team, str) or not TEAM_ID.fullmatch(team):
        raise ValueError("team must be a nonempty team code")
    return problem + team


def check_names(problem: str, team: str, files: dict[str, str], *,
                phase: str = "draft", support_required: bool = True,
                run_root: Path | None = None) -> dict:
    """Check attachment names and, for formal use, find the files in the run."""
    result = {"errors": [], "pending_checks": [], "applied_rules": []}
    try:
        prefix = _paper_id(problem, team)
        if phase not in ("draft", "formal") or type(support_required) is not bool:
            raise ValueError("invalid phase or support_required")
        root = Path(run_root).resolve() if phase == "formal" and run_root is not None else None
        for role, suffix, extensions, required, locator in (
            ("paper", "", {".pdf"}, True, "p2, submission rule 2"),
            ("cns", "cns", {".pdf", ".jpg", ".png"}, phase == "formal", "p2, submission rule 3"),
            ("support", "fj", {".zip", ".rar"}, support_required, "pp2–3, submission rule 4"),
        ):
            rule = {"id": f"{role}_filename", "source_id": "F", "locator": locator}
            value = files.get(role)
            if value is None and required:
                _outcome(result, rule, "fail", f"missing required {role} file declaration")
            elif value is None and role == "cns":
                rule["id"] = "signed_commitment"
                _outcome(result, rule, "pending", "signed commitment has not been provided", "formal_release")
            elif value is None:
                _outcome(result, rule, "not_applicable", "support attachment declared optional")
            else:
                path = PureWindowsPath(value)
                valid = path.stem == prefix + suffix and path.suffix.lower() in extensions
                _outcome(result, rule, "pass" if valid else "fail",
                         f"expected {prefix + suffix} with extension {', '.join(sorted(extensions))}")
                if phase != "formal" or not valid:
                    continue
                presence = {**rule, "id": f"{role}_presence"}
                if root is None:
                    _outcome(result, presence, "pending", "run root needed to check file exists", "formal_release")
                else:
                    try:
                        _relative(root, value)
                    except (TypeError, ValueError, OSError) as exc:
                        _outcome(result, presence, "fail", str(exc), "formal_release")
                    else:
                        _outcome(result, presence, "pass", "file exists inside the run", "formal_release")
                if role == "cns":
                    _outcome(result, {**rule, "id": "signed_commitment"}, "pending",
                             "file presence and name cannot verify actual signatures", "formal_release")
    except (TypeError, AttributeError, ValueError) as exc:
        result["errors"].append(str(exc))
    return _finish(result)


def _physical_boundaries(spec, count, start):
    bounds = {key: spec[key] for key in BOUNDARY_KEYS}
    end, ai_start, ai_end, appendix = (bounds[key] for key in BOUNDARY_KEYS[1:])
    if (type(bounds["body_start_page"]) is not int or bounds["body_start_page"] != start
            or type(end) is not int or not start < end <= count + 1):
        raise ValueError("physical body boundaries must start at the configured body page and include at least one page")
    if ai_start is None and ai_end is None:
        after_report = end
    elif (type(ai_start) is int and type(ai_end) is int
          and ai_start == end and ai_start <= ai_end <= count):
        after_report = ai_end + 1
    else:
        raise ValueError("AI report boundaries must follow the body without overlap or gaps")
    if appendix is None and after_report == count + 1:
        return bounds
    if type(appendix) is int and appendix == after_report and appendix <= count:
        return bounds
    raise ValueError("Appendix boundary must follow the body or AI report and account for all remaining pages")


def _lines(page, text_flags):
    """Join text parts on a shared baseline, including separately extracted TOC labels and numbers."""
    rows = {}
    for block in page.get_text("dict", flags=text_flags)["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                if span["text"].strip():
                    x, y = span["origin"]
                    rows.setdefault(round(y, 1), []).append((x, span))
    result = []
    for y, spans in sorted(rows.items()):
        spans = [span for _, span in sorted(spans, key=lambda pair: pair[0])]
        result.append((y, " ".join(" ".join(span["text"].split()) for span in spans), spans))
    return result


def _header(rows, height, prefix, team, number):
    top = [line for y, line, _ in rows if y < height * 0.14]
    # The official example embeds the problem letter in the header's team code.
    team_label = re.compile(rf"\bTeam\s*#?\s+(?:{re.escape(prefix)}|{re.escape(team)})(?=\s|$)", re.I)
    page_label = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b", re.I)
    top_text = " ".join(top).translate(PDF_HYPHENS)
    page = page_label.search(top_text)
    return bool(team_label.search(top_text) and page and int(page[1]) == number and int(page[2]) >= number)


def _body_rows(rows, height):
    return [
        (y, line, spans) for y, line, spans in rows
        if not (y < height * 0.14 and re.fullmatch(
            r"(?:Team\s*#?\s+[A-Za-z0-9][A-Za-z0-9_-]*(?:\s+Page\s+\d+\s+of\s+\d+)?"
            r"|Page\s+\d+\s+of\s+\d+)", line, re.I
        ))
    ]


def _font_name(name):
    letters = re.sub(r"[^a-z]", "", name.split("+")[-1].lower())
    return re.sub(r"(?:ps)?(bolditalic|bold|italic|regular)?(?:mt)?$", r"\1", letters).removesuffix("regular")


def _embedded_times(doc, page, expected):
    installed = set()
    for xref, _, _, name, *_ in page.get_fonts():
        normalized = _font_name(name)
        if normalized in {expected, expected + "bold", expected + "italic", expected + "bolditalic"} and doc.extract_font(xref)[3]:
            installed.add(normalized)
    return installed


def _has_complete_contents(rows):
    if len(rows) < 2 or not CONTENTS.fullmatch(rows[0][1]):
        return False
    continuation_x = None
    prior_y = rows[0][0]
    for y, line, spans in rows[1:]:
        complete = bool(CONTENTS_ENTRY.fullmatch(line))
        if continuation_x is not None:
            if (not any(abs(spans[0]["origin"][0] - x) <= 1 for x in continuation_x)
                    or y - prior_y > 1.8 * spans[0]["size"]):
                return False
            if complete:
                standalone_number = (
                    len(spans) >= 2
                    and spans[-1]["text"].strip().isdigit()
                    and spans[-1]["bbox"][0] - spans[-2]["bbox"][2] > 5
                )
                if standalone_number or CONTENTS_LEADERS.search(line):
                    continuation_x = None
        elif not complete:
            if (len(spans) < 2 or not CONTENTS_SECTION.fullmatch(spans[0]["text"].strip())
                    or spans[1]["origin"][0] - spans[0]["origin"][0] < 5):
                return False
            # Official titletoc wraps back to the entry's left indent;
            # article-style TOCs hang from the title text instead.
            continuation_x = (spans[0]["origin"][0], spans[1]["origin"][0])
        prior_y = y
    return continuation_x is None


def _known_identity_locations(doc, rows, terms):
    if not isinstance(terms, list) or any(not isinstance(term, str) or not term.strip() for term in terms):
        raise ValueError("identity_terms must be a list of nonempty strings")

    def normalize(text):
        return " ".join(text.casefold().translate(PDF_HYPHENS).split())

    terms = [normalize(term) for term in terms]
    if not terms:
        return []
    locations = {
        f"physical page {number}": " ".join(line for _, line, _ in page_rows)
        for number, page_rows in enumerate(rows, 1)
    }
    locations.update({
        f"metadata field {key}": value for key, value in doc.metadata.items() if isinstance(value, str)
    })
    locations["XMP metadata"] = doc.get_xml_metadata() or ""
    return [location for location, text in locations.items() if any(term in normalize(text) for term in terms)]

def _format_review(root, base_root, spec, paper, profile, rules, result, identity_locations, doc):
    section_bounds = result["section_bounds"]
    total = result["physical_pages"]
    digest = result["pdf_sha256"]
    layout_path = spec.get("layout_quality")
    applicable = dict(REVIEW_CHECKS)
    layout_rule = {"id": "layout_quality", "locator": "base docs/layout-quality.md"}
    if identity_locations:
        applicable.pop("anonymous_paper")
        _outcome(result, rules["anonymous_paper"], "fail",
                 f"known identity terms found in {', '.join(identity_locations)}")
    if section_bounds["body_end_exclusive"] == total + 1:
        applicable.pop("excluded_section_scope")
        _outcome(result, {"id": "excluded_section_scope"}, "not_applicable", "no excluded sections")
    if not layout_path:
        _outcome(result, layout_rule, "pending", "requires the original layout v3 review")
        for rule_id in applicable:
            _outcome(result, rules.get(rule_id, {"id": rule_id}), "pending",
                     "requires rendered-page observations bound to the PDF and its section boundaries")
        return
    layout = json.loads(_relative(root, layout_path).read_text(encoding="utf-8-sig"))
    if "shuwei_figure_regions" in layout:
        raise ValueError("migrate shuwei_figure_regions to exact shuwei_non_prose_spans with placed figure evidence")
    review = layout["review"]
    pdf = layout["pdf"]
    verified = verify_base(base_root)
    if not verified["passed"]:
        raise ValueError(f"layout requires the pinned base: {'; '.join(verified['errors'])}")
    base_layout = load_base_module(base_root, "layout_quality")
    if (_relative(root, pdf["path"]) != paper or pdf.get("sha256") != digest
            or review.get("pdf_sha256") != digest
            or review.get("content_sha256") != base_layout.review_digest(layout)
            or layout.get("shuwei_format") != section_bounds):
        raise ValueError("layout review is stale or bound to another PDF, layout policy or section boundaries")
    if review.get("status") == "failed":
        raise ValueError("layout reviewer reported a failure")
    pages = review.get("pages", [])
    page_ids = [item["page"] for item in pages]
    stamp = review.get("reviewed_at", "")
    signed = (
        layout.get("schema_version") == 3 and review.get("status") == "passed"
        and review.get("reviewer_kind") in ("agent", "human")
        and bool(review.get("reviewer", "").strip()) and bool(stamp)
        and datetime.fromisoformat(stamp.replace("Z", "+00:00")).utcoffset() is not None
        and all(type(number) is int for number in page_ids)
        and sorted(page_ids) == list(range(1, total + 1))
        and all(item.get("notes", "").strip() for item in pages)
    )
    layout_passed = False
    if signed:
        layout_result = base_layout.check_layout_quality(
            root, layout, minimum_version=3, body_bounds=tuple(result["body_bounds"])
        )
        measurement = reconcile_layout(doc, layout, profile, layout_result)
        result["layout_measurement"] = measurement
        layout_passed = measurement["passed"]
        _outcome(result, layout_rule, "pass" if layout_passed else "fail",
                 "original layout v3 review passed" if measurement["base_passed"] else
                 "Shu Wei layout adaptation passed with the original result retained" if layout_passed
                 else "; ".join(measurement["errors"]))
    else:
        _outcome(result, layout_rule, "pending", "original layout v3 review signature or coverage incomplete")
    for rule_id, keys in applicable.items():
        candidates = pages if rule_id != "excluded_section_scope" else [
            item for item in pages if item["page"] >= section_bounds["body_end_exclusive"]
        ]
        incomplete = []
        failed = []
        for item in candidates:
            for key in keys:
                status = item.get("checks", {}).get(key)
                optional = key == "shuwei_captions_and_figures"
                if status == "failed":
                    failed.append(item["page"])
                elif status != "passed" and not (optional and status == "not_applicable"):
                    incomplete.append(item["page"])
        rule = rules.get(rule_id, {"id": rule_id})
        if failed:
            _outcome(result, rule, "fail", f"rendered review failed on physical pages {sorted(set(failed))}")
        elif not signed or incomplete:
            _outcome(result, rule, "pending",
                     f"review signature/page coverage or scoped checks incomplete; pages {sorted(set(incomplete))}")
        else:
            _outcome(result, rule, "pass", f"observations bound to PDF SHA-256 {digest}")


    return layout if signed else None


def _check_pdf(root, base_root, spec, profile, result):
    import pymupdf as fitz

    rules = {rule["id"]: rule for rule in profile["rules"]}
    if len(rules) != len(profile["rules"]):
        raise ValueError("duplicate profile rules")

    def value(key):
        rule = rules[key]
        if rule.get("status") in ("pending", "unresolved"):
            raise ValueError(f"required machine rule is unresolved: {key}")
        return rule["value"]

    def check(key, condition, reason):
        _outcome(result, rules[key], "pass" if condition else "fail", reason)

    prefix = _paper_id(spec["problem"], spec["team"])
    paper = _relative(root, spec["paper"])
    if paper.stem != prefix or paper.suffix.lower() != ".pdf":
        raise ValueError(f"paper filename must match problem and team: {prefix}.pdf")

    summary, toc, first_body, limit = (
        value(key) for key in (
            "summary_physical_page", "toc_physical_page", "body_start_physical_page", "counted_page_limit"
        )
    )
    if ((summary, toc, first_body) != (1, 2, 3)
            or any(type(number) is not int for number in (summary, toc, first_body, limit))
            or limit < first_body):
        raise ValueError("profile must define Summary/Contents/body physical pages 1/2/3 and a valid page limit")
    if value("max_paper_size") != "A4":
        raise ValueError("profile must define A4 as the paper size limit")
    name, size = value("body_font_name"), value("body_font_size_pt")
    if not isinstance(name, str) or not name.strip() or type(size) not in (int, float) or not 0 < size < 100:
        raise ValueError("invalid profile body font")

    data = paper.read_bytes()
    digest = sha256(data).hexdigest()
    result["pdf_sha256"] = digest
    if "pdf_sha256" in spec and spec["pdf_sha256"] != digest:
        raise ValueError("declared PDF hash differs from the current paper bytes")
    with fitz.open(stream=data, filetype="pdf") as doc:
        if (not doc.is_pdf or doc.needs_pass or doc.is_encrypted or not doc.page_count
                or doc.xref_get_key(-1, "Encrypt")[0] != "null"):
            raise ValueError("paper must be a readable, unencrypted, nonempty PDF")
        text_flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
        total = doc.page_count
        bounds = _physical_boundaries(spec, total, first_body)
        end = bounds["body_end_exclusive"]
        result.update(physical_pages=total, section_bounds=bounds, body_bounds=[first_body, end])
        ai_start, ai_end, appendix = (bounds[key] for key in BOUNDARY_KEYS[2:])
        counted = (
            end - 1
            + (ai_end - ai_start + 1 if ai_start and not value("ai_report_excluded_from_limit") else 0)
            + (total - appendix + 1 if appendix and not value("appendix_excluded_from_limit") else 0)
        )
        result["counted_pages"] = counted
        check("counted_page_limit", counted <= limit, f"{counted} counted physical pages; limit {limit}")
        check("body_start_physical_page", True, f"body spans physical pages {first_body} to {end - 1}")
        check("references_count_toward_limit", value("references_count_toward_limit") is True,
              "all pages through the reference list are counted; excluded content also requires review")

        rows = [_lines(page, text_flags) for page in doc]
        missing_text = [n for n, page_rows in enumerate(rows, 1) if not page_rows]
        if missing_text:
            result["errors"].append(f"physical pages without extractable text: {missing_text}")
        oversize = []
        rotated = []
        for number, page in enumerate(doc, 1):
            for box in (page.rect, page.mediabox):
                if any(actual > maximum + 0.5 for actual, maximum in zip(sorted((box.width, box.height)), A4_PT)):
                    oversize.append(number)
                    break
            if page.rotation:
                rotated.append(number)
        check("max_paper_size", not oversize, f"maximum A4; oversized physical pages {oversize}")
        if rotated:
            result["errors"].append(f"rotated physical pages need normalization: {rotated}")

        cover = [line for _, line, _ in rows[summary - 1]]
        # The official layout reads each cover column vertically. Baseline ordering
        # is still appropriate for the position of title, Summary and keywords.
        cover_text = re.split(r"^\s*Summary\s*$", doc[summary - 1].get_text(), maxsplit=1,
                              flags=re.IGNORECASE | re.MULTILINE)[0].translate(PDF_HYPHENS)
        problem_label = re.compile(rf"\bProblem(?:\s+Chosen)?\s*[:#]?\s+{spec['problem']}\b", re.I)
        team_label = re.compile(rf"\bTeam(?:\s+Control\s+Number)?\s*[:#]?\s+{re.escape(spec['team'])}(?=\s|$)", re.I)
        if not problem_label.search(cover_text):
            result["errors"].append("Summary cover problem label does not match the specified problem")
        if not team_label.search(cover_text):
            result["errors"].append("Summary cover team label does not match the specified team")
        summary_index = next((i for i, text in enumerate(cover) if text.casefold() == "summary"), -1)
        key_index = next((i for i, text in enumerate(cover)
                          if re.match(r"key\s*words\s*:\s*\S", text, re.I)), -1)
        check("summary_physical_page", summary_index >= 0 and not any(
            line.casefold() == "summary" for page_rows in rows[summary:] for _, line, _ in page_rows
        ), f"Summary heading must occur on physical page {summary} only")
        check("summary_page_contents", summary_index >= 3 and key_index > summary_index + 1,
              "cover must contain an identifiable title, Summary text and keywords")

        spilled = [n for n, page_rows in enumerate(rows, 1) if n != toc and any(
            CONTENTS.fullmatch(line) or CONTENTS_LEADERS.search(line) for _, line, _ in page_rows
        )]
        check("toc_physical_page", _has_complete_contents(rows[toc - 1]) and not spilled,
              f"Contents must fill only its dedicated physical page {toc}; other Contents rows: {spilled}")

        identity_locations = _known_identity_locations(doc, rows, spec.get("identity_terms", []))
        layout = _format_review(root, base_root, spec, paper, profile, rules, result, identity_locations, doc)
        non_prose = {}
        if layout is not None and "shuwei_non_prose_spans" in layout:
            non_prose, sources = reviewed_non_prose(
                doc, rows, layout, result["body_bounds"], text_flags, _lines,
                lambda relative: _relative(root, relative),
            )
            result["non_prose_spans"] = list(non_prose.values())
            result["non_prose_source_hashes"] = sources

        bad_headers = []
        bad_faces, bad_sizes = set(), set()
        prose_count = 0
        expected_face = _font_name(name)
        printed_start = value("printed_page_number_start")
        for number in range(first_body, end):
            page = doc[number - 1]
            page_rows = rows[number - 1]
            if not _header(page_rows, page.rect.height, prefix, spec["team"], printed_start + number - first_body):
                bad_headers.append(number)
            embedded = _embedded_times(doc, page, expected_face)
            for _, line, spans in _body_rows(page_rows, page.rect.height):
                words = len(WORD.findall(line))
                sentence_end = line.endswith((".", "?", "!"))
                if (words < (2 if sentence_end else 5)
                        or (spans[0]["flags"] & fitz.TEXT_FONT_BOLD and not sentence_end)):
                    continue
                for span in spans:
                    if not WORD.search(span["text"]) or (number, span_key(span)) in non_prose:
                        continue
                    prose_count += 1
                    if _font_name(span["font"]) not in embedded:
                        bad_faces.add((number, span["font"]))
                    if abs(span["size"] - size) > 0.1:
                        bad_sizes.add((number, round(span["size"], 2)))
        check("body_header_team_and_page_number", not bad_headers,
              f"expected team and printed page number near the top; invalid physical pages {bad_headers}")
        check("printed_page_number_start", not bad_headers,
              f"body printed numbering starts at {printed_start} and increments by physical page")
        check("body_font_name", bool(prose_count) and not bad_faces,
              f"expected embedded {name} prose font; checked spans {prose_count}; mismatches {sorted(bad_faces)}")
        check("body_font_size_pt", bool(prose_count) and not bad_sizes,
              f"expected {size}pt prose font within PDF unit tolerance; mismatches {sorted(bad_sizes)}")

        for label, page_no, marker, rule_id, exclusion_rule in (
            ("AI report", ai_start, AI_REPORT, "ai_report_new_page", "ai_report_excluded_from_limit"),
            ("Appendix", appendix, APPENDIX, "appendix_new_page", "appendix_excluded_from_limit"),
        ):
            if page_no is None:
                for key in (rule_id, exclusion_rule):
                    _outcome(result, rules[key], "not_applicable", f"no {label} in PDF")
                continue
            page_rows = _body_rows(rows[page_no - 1], doc[page_no - 1].rect.height)
            heading = bool(page_rows and marker.fullmatch(page_rows[0][1]))
            check(rule_id, heading, f"{label} heading must open its own physical page {page_no}")
            check(exclusion_rule, heading, f"{label} has a declared independent boundary at page {page_no}")


        for rule_id in FORMAL_AMBIGUITIES:
            rule = rules.get(rule_id)
            if rule and rule.get("status") in ("pending", "unresolved"):
                _outcome(result, rule, "pending", profile.get("unresolved", {}).get(rule_id, "requires authoritative clarification"),
                         "formal_release")


def check_pdf(run_root: Path, spec: dict, profile: dict, *, base_root: Path | None = None) -> dict:
    """Check actual PDF bytes and distinguish technical review from submission ambiguity.

    Section bounds use one-based physical pages. The body end is exclusive;
    the AI report end is inclusive. Absent sections have null endpoints.
    Layout evidence uses the verified base checkout provided by the caller,
    defaulting to the sibling base for standalone adapter use.
    """
    result = {"errors": [], "pending_checks": [], "applied_rules": []}
    try:
        if base_root is None:
            sibling = PATCH_ROOT.parent / SYSTEM_DIRECTORY
            base_root = sibling if sibling.exists() else PATCH_ROOT.parent / "math-modeling-mas-github"
        base = Path(base_root)
        _check_pdf(Path(run_root).resolve(), base, spec, profile, result)
    except (AttributeError, ImportError, IndexError, KeyError, OSError, OverflowError, RuntimeError,
            TypeError, ValueError) as exc:
        result["errors"].append(f"invalid format evidence ({type(exc).__name__}): {exc}")
    return _finish(result)
