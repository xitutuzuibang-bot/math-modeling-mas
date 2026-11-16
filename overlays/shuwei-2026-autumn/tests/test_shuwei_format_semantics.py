"""Regression tests for the targeted Shu Wei layout-evidence adapter."""
from hashlib import sha256
import json
import unittest

import pymupdf as fitz
import test_shuwei_format as fixtures


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.paper = fixtures.FormatTest("runTest")
        self.paper.setUp()
        self.addCleanup(self.paper.doCleanups)
        self.paper.make_pdf()

    def attach(self, **settings):
        self.paper.attach_review(3)
        path = self.paper.root / self.paper.spec["layout_quality"]
        layout = json.loads(path.read_text())
        review = layout.pop("review")
        review["pages"][-1]["checks"].update(captions="passed", shuwei_captions_and_figures="passed")
        for key, value in settings.items():
            layout[key] = value
        review["content_sha256"] = sha256(json.dumps(
            layout, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()).hexdigest()
        path.write_text(json.dumps({**layout, "review": review}), encoding="utf-8")

    def labels(self):
        def edit(pdf):
            page = pdf[2]
            with fitz.open() as source:
                figure = source.new_page(width=180, height=52)
                figure.draw_line((2, 33), (160, 33))
                figure.insert_text((3, 12), "No outliers.", fontname="helv", fontsize=9)
                page.show_pdf_page(fitz.Rect(285, 410, 465, 462), source, 0)
            page.insert_text((285, 480), "Figure 1: Measured observations.",
                             fontname="TNR", fontsize=12)
            page.insert_text((72, 245), "This model is stable.", fontname="helv", fontsize=9)
        self.paper.update_pdf(edit)
        with fitz.open(self.paper.root / self.paper.spec["paper"]) as pdf:
            page = pdf[2]
            objects = page.get_xobjects()
            xref = next(xref for xref, _, parent, _ in objects if parent == 0)
            spans = [span for block in page.get_text("dict")["blocks"]
                     for line in block.get("lines", ()) for span in line["spans"]]
            labels = {}
            for name in ("No outliers.", "This model is stable."):
                span = next(span for span in spans if span["text"] == name)
                labels[name] = {"page": 3, **{key: span[key] for key in ("text", "font", "size")},
                                "bbox": list(span["bbox"]),
                                "role": "figure_label", "figure": 1, "form_xref": xref,
                                "reason": "Reviewed label for the synthetic measurement figure."}
        return labels

    def test_only_the_exact_label_in_the_placed_form_can_be_classified(self):
        labels = self.labels()
        label = labels["No outliers."]
        self.attach(shuwei_non_prose_spans=[label])
        result = self.paper.result()
        self.assertEqual(result["non_prose_spans"], [label])
        self.assertTrue(any("body_font_size_pt" in error for error in result["errors"]))

    def test_body_text_cannot_be_claimed_as_a_figure_label_or_equation(self):
        labels = self.labels()
        prose = labels["This model is stable."]
        for record in (prose, {**prose, "role": "math", "source": r"(Stable)"}):
            with self.subTest(role=record["role"]):
                self.attach(shuwei_non_prose_spans=[record])
                result = self.paper.result()
                self.assertFalse(result["technical_passed"])
                self.assertTrue(any("invalid format evidence" in error for error in result["errors"]))

    def test_duplicate_and_broad_span_evidence_is_rejected(self):
        label = self.labels()["No outliers."]
        for records in ([label, label], [{**label, "bbox": [270, 410, 475, 445]}]):
            with self.subTest(records=records):
                self.attach(shuwei_non_prose_spans=records)
                result = self.paper.result()
                self.assertTrue(any("invalid format evidence" in error for error in result["errors"]))

    def test_legacy_figure_box_cannot_hide_wrong_body_text(self):
        self.labels()
        self.attach(shuwei_figure_regions=[{"page": 3, "bbox": [70, 225, 466, 465]}])
        result = self.paper.result()
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any("migrate" in error and "shuwei_non_prose_spans" in error
                            for error in result["errors"]))

    def test_optional_declared_pdf_hash_must_match_current_bytes(self):
        self.paper.spec["pdf_sha256"] = "a" * 64
        self.attach()
        result = self.paper.result()
        self.assertFalse(result["technical_passed"])
        self.assertTrue(any("PDF hash" in error for error in result["errors"]))

    def test_summary_measurement_keeps_numeric_policy_conflict_visible(self):
        self.paper.profile["competition"] = "Shu Wei Cup"
        margins = {"left": 50, "top": 20, "right": 50, "bottom": 50}
        self.paper.attach_review(3)
        path = self.paper.root / self.paper.spec["layout_quality"]
        measure = json.loads(path.read_text())["abstract_measurement"]
        measure["policy"] = {
            "source": "F, test source", "basis": None, "target_fraction": None, "tolerance": None,
        }
        self.attach(content_bounds_pt=margins, abstract_measurement=measure,
                    shuwei_summary_occupancy="measure_without_numeric_target")
        result = self.paper.result()
        self.assertTrue(result["technical_passed"], result["errors"])
        self.assertFalse(result["layout_measurement"]["base_passed"])
        self.assertEqual(len(result["layout_measurement"]["resolved_issues"]), 2)
        self.assertIn("title_to_abstract_fraction", result["layout_measurement"]["abstract_measurement"])
        self.paper.profile["competition"] = "Other Cup"
        self.assertFalse(self.paper.result()["technical_passed"])

    def test_geometry_rechecks_nominal_boxes_preserving_actual_text_overflow(self):
        def edit(pdf):
            pdf[2].insert_text((72, 650), "FLAT TITLE", fontname="TNR", fontsize=12)
            pdf[2].insert_text((300, 656), "TRUE OVERFLOW", fontname="TNR", fontsize=12)
        self.paper.update_pdf(edit)
        self.attach(
            content_bounds_pt={"left": 50, "top": 20, "right": 50, "bottom": 192},
            shuwei_verify_ink_bounds=True,
        )
        result = self.paper.result()
        self.assertFalse(result["technical_passed"])
        self.assertEqual(len(result["layout_measurement"]["resolved_issues"]), 1)
        self.assertEqual(len(result["layout_measurement"]["errors"]), 1)
        self.assertIn("text 4 overflow", result["layout_measurement"]["errors"][0])


if __name__ == "__main__":
    unittest.main()