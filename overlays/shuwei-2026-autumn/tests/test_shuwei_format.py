from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import pymupdf as fitz

PATCH = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SHUWEI_BASE_ROOT")
FONT = Path(os.environ.get("SHUWEI_TEST_TIMES_TTF",
                          str(Path(os.environ.get("WINDIR", "/")) / "Fonts/times.ttf")))
sys.path.insert(0, str(PATCH))
BOUNDARY_KEYS = (
    "body_start_page", "body_end_exclusive", "ai_report_start_page",
    "ai_report_end_page", "appendix_start_page",
)
RULE_VALUES = {
    "counted_page_limit": 25,
    "summary_physical_page": 1,
    "toc_physical_page": 2,
    "body_start_physical_page": 3,
    "body_font_name": "Times New Roman",
    "body_font_size_pt": 12,
    "max_paper_size": "A4",
    "appendix_excluded_from_limit": True,
    "ai_report_excluded_from_limit": True,
    "references_count_toward_limit": True,
    "summary_page_contents": ["title", "Summary", "keywords"],
    "body_header_team_and_page_number": True,
    "paper_language": "en",
    "anonymous_paper": True,
    "charts_in_english": True,
    "figure_caption_position": "below",
    "table_caption_position": "above",
    "printed_page_number_start": 1,
    "printed_page_denominator_scope": None,
    "submission_source_programs": None,
    "ai_report_new_page": True,
    "appendix_new_page": True,
}


class FormatTest(unittest.TestCase):
    def setUp(self):
        if not BASE or not FONT.is_file():
            self.skipTest("set SHUWEI_BASE_ROOT and install Times New Roman or set SHUWEI_TEST_TIMES_TTF")
        self.assertTrue(
            (PATCH / "adapters/shuwei_format.py").is_file(), "format adapter missing"
        )
        from adapters.shuwei_format import check_names, check_pdf

        self.check = check_pdf
        self.names = check_names
        self.profile = {
            "rules": [
                {
                    "id": rule_id, "kind": "machine", "value": value,
                    "source_id": "F", "locator": "test source",
                    "status": "pending" if value is None else "confirmed",
                }
                for rule_id, value in RULE_VALUES.items()
            ]
        }
        work = TemporaryDirectory(prefix="shuwei_format_")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.spec = {
            "paper": "ASIM7.pdf", "problem": "A", "team": "SIM7",
            "body_start_page": 3, "body_end_exclusive": 4,
            "appendix_start_page": None,
            "ai_report_start_page": None, "ai_report_end_page": None,
        }

    def make_pdf(self, pages=3, replacements=None, password=False, large=False,
                 font="TNR", fontsize=12, owner_only=False):
        replacements = replacements or {}
        with fitz.open() as doc:
            for physical in range(1, pages + 1):
                page = doc.new_page(width=700 if large else 595.28, height=841.89)
                if font == "TNR":
                    page.insert_font(fontname=font, fontfile=str(FONT))
                texts = {
                    1: ["Problem Chosen: A", "Team Control Number: SIM7",
                        "Verification of a Synthetic Series", "Summary",
                        "This fixture verifies three independent arithmetic cases.",
                        "Keywords: arithmetic, verification"],
                    2: ["Contents", "1 Test method .......... 1", "2 Findings .......... 2"],
                }.get(physical, [
                    f"Team # SIM7                 Page {physical-2} of {pages-2}",
                    "1 Test method" if physical == 3 else "Test findings",
                    "The three observations were checked against an independently generated series.",
                ])
                for index, item in enumerate(replacements.get(physical, texts)):
                    if isinstance(item, tuple):
                        x, y, line = item
                    else:
                        line, x = item, 72
                        y = 34 if physical >= 3 and index == 0 and line.startswith("Team") else 90 + 24 * index
                    page.insert_text((x, y), line, fontname=font, fontsize=fontsize)
            kwargs = {
                "encryption": fitz.PDF_ENCRYPT_AES_256,
                "owner_pw": "test-owner", "user_pw": "" if owner_only else "test-user",
            } if password else {}
            doc.save(self.root / self.spec["paper"], **kwargs)

    def attach_review(self, pages, figure_regions=()):
        digest = sha256((self.root / self.spec["paper"]).read_bytes()).hexdigest()
        layout = {
            "schema_version": 3,
            "pdf": {"path": self.spec["paper"], "sha256": digest},
            "shuwei_format": {key: self.spec[key] for key in BOUNDARY_KEYS},
            "content_bounds_pt": {"left": 50, "top": 20, "right": 50, "bottom": 50},
            "abstract_pages": [1],
            "exclusions": [],
            "abstract_measurement": {
                "page": 1, "policy": {
                    "basis": "skill_default", "source": "Short synthetic test fixture",
                    "target_fraction": 0.07, "tolerance": 0.01,
                },
                "title_text_indices": [2], "abstract_text_indices": [3, 4],
                "keywords_text_indices": [5],
                "visual_observation": "Synthetic fixture with a compact summary below its title.",
                "target_assessment": "Measured using actual PDF bounds in this synthetic test.",
            },
            "body_whitespace": {
                "body_start_page": 3, "appendix_start_page": self.spec["body_end_exclusive"],
                "policy": {"source": "Sparse synthetic test pages", "threshold_pt": 300},
                "pages": [
                    {"page": page, "observation": "Sparse arithmetic fixture.",
                     "reason": "Body page is intentionally short.",
                     "justification": "This page exercises counts, not a paper draft.",
                     "disposition": "accepted"}
                    for page in range(3, self.spec["body_end_exclusive"])
                ],
            },
        }
        if figure_regions:
            layout["shuwei_figure_regions"] = list(figure_regions)
        content = json.dumps(layout, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        layout["review"] = {
            "status": "passed", "reviewer": "synthetic test fixture", "reviewer_kind": "agent",
            "reviewed_at": "2026-11-16T12:00:00+08:00", "pdf_sha256": digest,
            "content_sha256": sha256(content.encode()).hexdigest(),
            "pages": [
                {
                    "page": page,
                    "notes": "Synthetic evidence fixture for scope and freshness checks.",
                    "checks": {
                        "readability": "passed", "hierarchy": "passed",
                        "abstract": "passed" if page == 1 else "not_applicable",
                        "tables": "not_applicable", "formulas": "not_applicable",
                        "captions": "not_applicable",
                        "shuwei_language": "passed", "shuwei_anonymity": "passed",
                        "shuwei_captions_and_figures": "passed" if any(
                            region["page"] == page for region in figure_regions
                        ) else "not_applicable",
                        "shuwei_excluded_section_scope": "passed",
                    },
                }
                for page in range(1, pages + 1)
            ],
        }
        (self.root / "layout-review.json").write_text(json.dumps(layout), encoding="utf-8")
        self.spec["layout_quality"] = "layout-review.json"

    def result(self):
        return self.check(self.root, self.spec, self.profile, base_root=Path(BASE))

    def test_25_counted_pages_with_independent_ai_report_and_appendix(self):
        self.spec.update(body_end_exclusive=26, ai_report_start_page=26,
                         ai_report_end_page=26, appendix_start_page=27)
        self.make_pdf(27, {
            26: ["AI Tool Use Report", "Tool disclosure and verification of outputs."],
            27: ["Appendix A: Supplement", "Supplementary implementation notes."],
        })
        self.attach_review(27)
        result = self.result()
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["technical_passed"])
        self.assertEqual(result["counted_pages"], 25)
        self.assertEqual(result["body_bounds"], [3, 26])
        self.assertEqual(result["section_bounds"]["appendix_start_page"], 27)
        self.assertEqual({item["id"] for item in result["pending_checks"]},
                         {"printed_page_denominator_scope", "submission_source_programs"})
        self.assertFalse(result["passed"])

    def test_26_counts_physical_pages_despite_reset_printed_numbers(self):
        self.spec["body_end_exclusive"] = 27
        self.make_pdf(26)
        result = self.result()
        self.assertFalse(result["technical_passed"])
        self.assertEqual(result["counted_pages"], 26)
        self.assertTrue(any("26" in error and "25" in error for error in result["errors"]))

    def test_missing_and_spilling_contents_fail(self):
        for replacements in (
            {2: ["Acknowledgements", "Material unrelated to contents."]},
            {3: ["Team # SIM7 Page 1 of 2", "3 Findings .......... 3",
                 "4 Conclusion .......... 4",
                 "This prose is present but the contents have spilled."]},
            {2: ["Contents", "1 Test method .......... 1",
                 "A paragraph of methods text spilled onto this dedicated page."]},
        ):
            with self.subTest(replacements=replacements):
                self.make_pdf(replacements=replacements)
                result = self.result()
                self.assertTrue(any("contents" in error.lower() for error in result["errors"]))

    def test_report_boundary_overlap_and_substantive_page_cannot_be_exempted(self):
        self.spec.update(body_end_exclusive=4, ai_report_start_page=3, ai_report_end_page=4)
        self.make_pdf(4)
        self.assertTrue(any("boundar" in error for error in self.result()["errors"]))
        self.spec["ai_report_start_page"] = 4
        self.make_pdf(4, {4: ["Team # SIM7 Page 2 of 2", "Main Results",
                              "AI Tool Use Report", "The results are the answer to the problem."]})
        self.assertTrue(any("AI report" in error for error in self.result()["errors"]))
        self.make_pdf(4, {4: ["AI Tool Use Report", "4 Main Results",
                              "The results are the answer to the problem."]})
        result = self.result()
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any(item["id"] == "excluded_section_scope" for item in result["pending_checks"]))

    def test_stale_and_incomplete_visual_evidence_never_passes(self):
        self.make_pdf()
        result = self.result()
        self.assertEqual(result["errors"], [])
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any(item["scope"] == "technical" for item in result["pending_checks"]))
        self.attach_review(3)
        review_path = self.root / self.spec["layout_quality"]
        layout = json.loads(review_path.read_text())
        layout["review"]["pages"][2]["checks"].pop("shuwei_captions_and_figures")
        review_path.write_text(json.dumps(layout))
        self.assertFalse(self.result()["technical_passed"])
        self.attach_review(3)
        self.make_pdf(replacements={
            3: ["Team # SIM7 Page 1 of 1", "1 Test method",
                "This changed paragraph represents a revised observation after review."],
        })
        self.assertTrue(any("stale" in error for error in self.result()["errors"]))

    def test_non_pdf_encrypted_and_textless_pdfs_fail(self):
        (self.root / self.spec["paper"]).write_text("text masquerading as PDF", encoding="utf-8")
        self.assertFalse(self.result()["technical_passed"])
        self.make_pdf(password=True)
        self.assertFalse(self.result()["technical_passed"])
        self.make_pdf(password=True, owner_only=True)
        self.assertTrue(any("unencrypted" in error for error in self.result()["errors"]))
        self.make_pdf(replacements={1: [], 2: [], 3: []})
        self.assertFalse(self.result()["technical_passed"])

    def test_size_and_prose_fonts(self):
        for options, message in (({"large": True}, "A4"), ({"font": "helv"}, "font"),
                                 ({"fontsize": 10}, "font")):
            with self.subTest(options=options):
                self.make_pdf(**options)
                self.assertTrue(any(message.lower() in error.lower()
                                    for error in self.result()["errors"]))

    def test_cover_and_body_header_must_match_problem_and_team(self):
        for problem, team in (("B", "SIM7"), ("A", "SIM8"), ("A", "SIM7-OTHER")):
            with self.subTest(problem=problem, team=team):
                self.make_pdf(replacements={
                    1: [f"Problem Chosen: {problem}", f"Team Control Number: {team}",
                        "Verification of a Synthetic Series", "Summary",
                        "This fixture verifies three independent arithmetic cases.",
                        "Keywords: arithmetic, verification"],
                })
                key = "problem" if problem != "A" else "team"
                self.assertTrue(any("cover " + key in error.lower() for error in self.result()["errors"]))
        self.make_pdf(replacements={
            3: ["Team # SIM8 Page 1 of 1", "1 Test method",
                "The observations were independently checked in a separate computation."]
        })
        self.assertTrue(any("header" in error for error in self.result()["errors"]))

    def test_names_require_paper_and_scope_missing_commitment_by_phase(self):
        files = {"paper": "papers/ASIM7.pdf", "support": "support/ASIM7fj.zip"}
        result = self.names("A", "SIM7", files)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["pending_checks"][0]["id"], "signed_commitment")
        self.assertFalse(self.names("A", "SIM7", files, phase="formal")["passed"])
        formal = {**files, "cns": "ASIM7cns.png"}
        declared = self.names("A", "SIM7", formal, phase="formal")
        self.assertFalse(declared["passed"])
        self.assertTrue(any(item["id"] == "paper_presence" for item in declared["pending_checks"]))
        missing = self.names("A", "SIM7", formal, phase="formal", run_root=self.root)
        self.assertTrue(any("paper_presence" in error for error in missing["errors"]))
        for filename in formal.values():
            path = self.root / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        present = self.names("A", "SIM7", formal, phase="formal", run_root=self.root)
        self.assertEqual(present["errors"], [])
        self.assertFalse(present["passed"])
        self.assertEqual([item["id"] for item in present["pending_checks"]], ["signed_commitment"])
        self.assertTrue(self.names("A", "SIM7", {
            "paper": "BSIM7.pdf", "support": "ASIM7fj.pdf"
        })["errors"])
        self.assertTrue(self.names("E", "SIM7", files)["errors"])
        self.assertTrue(self.names("A", "../SIM7", files)["errors"])

    def update_pdf(self, edit):
        path = self.root / self.spec["paper"]
        with fitz.open(stream=path.read_bytes(), filetype="pdf") as pdf:
            edit(pdf)
            path.write_bytes(pdf.tobytes())

    def test_known_identity_in_author_metadata_overrides_visual_pass(self):
        self.make_pdf()
        self.update_pdf(lambda pdf: pdf.set_metadata({
            **pdf.metadata, "author": "Fixture Person, Fixture University"
        }))
        self.spec["identity_terms"] = ["fixture university"]
        self.attach_review(3)
        result = self.result()
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any("anonymous_paper" in error and "metadata" in error
                            for error in result["errors"]))

    def test_short_prose_cannot_use_a_different_font_or_size(self):
        self.make_pdf()
        self.update_pdf(lambda pdf: pdf[2].insert_text(
            (72, 240), "This model is stable.", fontname="helv", fontsize=9,
        ))
        self.attach_review(3)
        result = self.result()
        self.assertTrue(any("body_font_name" in error for error in result["errors"]))
        self.assertTrue(any("body_font_size_pt" in error for error in result["errors"]))

    def test_signed_review_requires_base_layout_measurements(self):
        self.make_pdf()
        self.attach_review(3)
        path = self.root / self.spec["layout_quality"]
        layout = json.loads(path.read_text())
        layout.pop("abstract_measurement")
        review = layout.pop("review")
        canonical = json.dumps(layout, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        review["content_sha256"] = sha256(canonical.encode()).hexdigest()
        path.write_text(json.dumps({**layout, "review": review}), encoding="utf-8")
        result = self.result()
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any("layout_quality" in error and "abstract measurement" in error
                            for error in result["errors"]))

    def test_wrapped_entry_on_dedicated_contents_page(self):
        self.make_pdf(replacements={
            2: ["Contents",
                (72, 114, "1"), (90, 114, "Synthetic Data and a Detailed Explanation of the Data Collection"),
                (90, 128, "and Verification Methods"), (510, 128, "1"),
                (72, 152, "2"), (90, 152, "Findings"), (510, 152, "2")],
        })
        result = self.result()
        toc = next(rule for rule in result["applied_rules"] if rule["id"] == "toc_physical_page")
        self.assertEqual(toc["status"], "pass", result["errors"])

    def test_layout_checker_refuses_a_different_base_checkout(self):
        self.make_pdf()
        self.attach_review(3)
        other = self.root / "different-base"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        subprocess.run([
            "git", "-C", str(other), "-c", "user.name=Test Fixture",
            "-c", "user.email=fixture@example.invalid", "commit", "-q",
            "--allow-empty", "-m", "Different base revision",
        ], check=True)
        result = self.check(self.root, self.spec, self.profile, base_root=other)
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any("base commit differs" in error for error in result["errors"]))

    def test_small_vector_label_requires_migrated_exact_span_evidence(self):
        self.make_pdf()

        def add_vector_figure(pdf):
            with fitz.open() as source:
                figure = source.new_page(width=100, height=26)
                figure.draw_line((2, 20), (90, 20))
                figure.insert_text((3, 12), "No outliers.", fontname="helv", fontsize=9)
                pdf[2].show_pdf_page(fitz.Rect(285, 410, 385, 436), source, 0)
            pdf[2].insert_text((285, 454), "Figure 1: Synthetic samples.",
                               fontname="TNR", fontsize=12)

        self.update_pdf(add_vector_figure)
        self.attach_review(3, figure_regions=({"page": 3, "bbox": [285, 410, 385, 436]},))
        old = self.result()
        self.assertFalse(old["technical_passed"])
        self.assertTrue(any("migrate shuwei_figure_regions" in error for error in old["errors"]))

        path = self.root / self.spec["layout_quality"]
        layout = json.loads(path.read_text())
        review = layout.pop("review")
        layout.pop("shuwei_figure_regions")
        review["pages"][-1]["checks"]["captions"] = "passed"
        with fitz.open(self.root / self.spec["paper"]) as pdf:
            page = pdf[2]
            form = next(xref for xref, _, parent, _ in page.get_xobjects() if parent == 0)
            span = next(span for block in page.get_text("dict")["blocks"]
                        for line in block.get("lines", ()) for span in line["spans"]
                        if span["text"] == "No outliers.")
        layout["shuwei_non_prose_spans"] = [{
            "page": 3, "role": "figure_label", "figure": 1, "form_xref": form,
            "text": span["text"], "size": span["size"], "font": span["font"],
            "bbox": list(span["bbox"]), "reason": "Reviewed label inside synthetic placed figure.",
        }]
        canonical = json.dumps(layout, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        review["content_sha256"] = sha256(canonical.encode()).hexdigest()
        path.write_text(json.dumps({**layout, "review": review}), encoding="utf-8")
        current = self.result()
        self.assertTrue(current["technical_passed"], current["errors"])


    def test_missing_profile_limit_and_path_escape_fail_closed(self):
        self.make_pdf()
        broken = deepcopy(self.profile)
        broken["rules"] = [rule for rule in broken["rules"] if rule["id"] != "counted_page_limit"]
        self.assertTrue(self.check(self.root, self.spec, broken)["errors"])
        self.spec["paper"] = "../ASIM7.pdf"
        self.assertTrue(any("relative" in error or "outside" in error for error in self.result()["errors"]))


if __name__ == "__main__":
    unittest.main()
