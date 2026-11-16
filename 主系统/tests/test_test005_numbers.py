"""Regression tests for repeated numerical mentions in extracted PDF text."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import fitz

TOOL = Path(__file__).resolve().parents[1] / "tools" / "quality_gates.py"
spec = importlib.util.spec_from_file_location("quality_gates_test005", TOOL)
gates = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gates)


class RepeatedNumberTests(unittest.TestCase):
    def check_text(self, lines):
        with tempfile.TemporaryDirectory(dir=TOOL.parent.parent / "tests") as tmp:
            root = Path(tmp)
            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((50, 50), "摘要", fontname="china-s", fontsize=10)
            for i, line in enumerate(lines):
                page.insert_text((50, 70 + 20 * i), line, fontsize=10)
            doc.save(root / "paper.pdf")
            doc.close()
            ledger = {"claims": [{"claim_id": "X", "critical": True, "paper_mentions": [
                {"role": "body", "page": 1, "value_key": "value", "unit": "kg", "condition": "heated"}]}]}
            index = {"results": [{"claim_id": "X", "values": {"value": {"display": "2.0000"}}}]}
            return gates.check_paper_numbers(root, "paper.pdf", ledger, index)

    def test_later_complete_occurrence_is_accepted(self):
        result = self.check_text(["Table value 2.0000", "x" * 70, "x" * 70,
                                  "heated result 2.0000 kg"])
        self.assertTrue(result["passed"], result["errors"])

    def test_tokens_from_distinct_nearby_occurrences_are_not_combined(self):
        result = self.check_text(["heated 2.0000", "x" * 30, "2.0000 kg"])
        self.assertFalse(result["passed"], result)

    def test_wrong_unit_or_number_is_rejected(self):
        for text in ("heated result 2.0000 seconds", "heated result 12.0000 kg"):
            with self.subTest(text=text):
                self.assertFalse(self.check_text([text])["passed"])


if __name__ == "__main__":
    unittest.main()
