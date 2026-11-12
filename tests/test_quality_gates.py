"""Failure injection for contest delivery gates."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "quality_gates.py"


class QualityGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(TOOL.parent))
        spec = importlib.util.spec_from_file_location("quality_gates", TOOL)
        cls.gates = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.gates)
        import artifact_pipeline
        import assumption_impact
        cls.pipeline = artifact_pipeline
        cls.impact = assumption_impact

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "result.csv").write_text("time,value\n1,2\n2,3\n3,4\n", encoding="utf-8")
        self.requirements = {"problem": "fixture", "source": {"path": "question.txt", "sha256": None},
            "question_count": 1, "questions": [{"id": "1", "source_basis": "fixture question", "quantities": ["value"],
                "time": "1 to 3 seconds", "space": "single location", "artifact_ids": ["R1"],
                "paper_tables": [], "precision_decimals": 4}],
            "interpretations": [{"requirement": "R1", "basis": "Question 1", "decision": "seconds 1 through 3"}],
            "artifacts": [{"requirement_id": "R1", "path": "result.csv", "format": "csv", "columns": 2,
                "header": ["time", "value"], "time": {"start": 1, "stop": 3, "step": 1, "include_stop": True}}]}
        (self.root / "question.txt").write_text("Fixture question", encoding="utf-8")
        self.requirements["source"]["sha256"] = self.gates.sha256(self.root / "question.txt")

    def tearDown(self):
        self.temp.cleanup()

    def test_complete_and_truncated_export(self):
        self.assertTrue(self.gates.check_requirements(self.root, self.requirements)["passed"])
        (self.root / "result.csv").write_text("time,value\n1,2.12345\n2,3\n3,4\n", encoding="utf-8")
        self.assertFalse(self.gates.check_requirements(self.root, self.requirements)["passed"])
        (self.root / "result.csv").write_text("time,value\n1,2\n2,3\n", encoding="utf-8")
        result = self.gates.check_requirements(self.root, self.requirements)
        self.assertFalse(result["passed"])
        self.assertTrue(any("time" in e or "rows" in e for e in result["errors"]))

    def test_pre_solve_plan_works_before_output_and_rejects_missing_question(self):
        (self.root / "result.csv").unlink()
        self.assertTrue(self.gates.check_requirements(self.root, self.requirements, require_artifacts=False)["passed"])
        self.assertFalse(self.gates.check_requirements(self.root, self.requirements)["passed"])
        self.requirements["question_count"] = 2
        self.assertFalse(self.gates.check_requirements(self.root, self.requirements, require_artifacts=False)["passed"])

    def test_missing_sheet_and_wrong_sampling(self):
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.title = "temperature"
        sheet.append(["time", "value"])
        for t in (1, 2, 3):
            sheet.append([t, t * 2])
        book.save(self.root / "result.xlsx")
        item = self.requirements["artifacts"][0]
        item.update(path="result.xlsx", format="xlsx", sheets=[{"name": "moisture", "columns": 2,
            "header": ["time", "value"], "time": {"start": 1, "stop": 3, "step": 1, "include_stop": True}}])
        self.assertFalse(self.gates.check_requirements(self.root, self.requirements)["passed"])
        item["sheets"][0]["name"] = "temperature"
        item["sheets"][0]["time"]["step"] = 2
        self.assertFalse(self.gates.check_requirements(self.root, self.requirements)["passed"])

    def test_paper_caption_without_rows_is_not_a_table(self):
        item = {"table_checks": [{"caption": "Table 1 Results", "row_labels": ["1.0000", "2.0000"],
                                  "min_numeric_cells": 6}]}
        errors = []
        self.gates._check_paper_tables("We discuss Table 1 Results later. Table 2 Other.", item, "paper", errors)
        self.assertTrue(errors)
        errors.clear()
        self.gates._check_paper_tables("Table 1 Results Time A B 1.0000 2.1000 3.0000 2.0000 2.2000 3.1000 Table 2 Other", item, "paper", errors)
        self.assertFalse(errors)

    def test_solver_failure_event_and_nonfinite_are_fatal(self):
        class Solution:
            success = False
            t_events = [[1.0]]
            t = [1.0]
            y = [[1.0]]
        with self.assertRaisesRegex(RuntimeError, "solver"):
            self.gates.guard_solution(Solution(), require_event=True)
        Solution.success = True
        Solution.t_events = [[]]
        with self.assertRaisesRegex(RuntimeError, "event"):
            self.gates.guard_solution(Solution(), require_event=True)
        Solution.t_events = [[1.0]]
        Solution.y = [[float("nan")]]
        with self.assertRaisesRegex(RuntimeError, "nonfinite"):
            self.gates.guard_solution(Solution(), require_event=True)

    def test_short_continuation_checks_end_and_strict_threshold(self):
        import numpy as np
        class Solution:
            success = True
            status = 0
            t = np.array([1.2, 2.0])
            y = np.array([[30., 30.], [.151, .149]])
        self.gates.guard_strict_threshold(Solution(), threshold=.15, concentration_rows=[1], expected_end=2)
        Solution.t = np.array([1.2, 1.8])
        with self.assertRaisesRegex(RuntimeError, "expected end"):
            self.gates.guard_strict_threshold(Solution(), threshold=.15, concentration_rows=[1], expected_end=2)
        Solution.t = np.array([1.2, 2.0])
        Solution.y = np.array([[30., 30.], [.151, .150]])
        with self.assertRaisesRegex(RuntimeError, "strict threshold"):
            self.gates.guard_strict_threshold(Solution(), threshold=.15, concentration_rows=[1], expected_end=2)

    def test_short_continuation_wrapper_does_not_expose_failed_result(self):
        import numpy as np
        class Failed:
            success = False
            t = np.array([1.2])
            y = np.array([[30.], [.151]])
        with self.assertRaisesRegex(RuntimeError, "solver reported failure"):
            self.gates.continue_to_strict_second(lambda t, y: y, start=1.2, end=2,
                state=np.array([30., .151]), concentration_rows=[1], threshold=.15,
                integrator=lambda *args, **kwargs: Failed())

    def test_assumption_impact_before_refinement(self):
        register = {"assumptions": [{"id": "A1", "statement": "no latent heat", "basis": "simplification",
            "affects": ["stop_time"], "risk": "high", "probe": {"status": "pending"}}]}
        self.assertFalse(self.gates.check_assumptions(register)["passed"])
        register["assumptions"][0]["probe"] = {"status": "done", "model_delta": 8.0,
            "numerical_error": 0.2, "units": "s", "method": "coarse paired model"}
        result = self.gates.check_assumptions(register)
        self.assertTrue(result["passed"])
        self.assertEqual(result["comparisons"][0]["dominant"], "assumption")

    def test_verification_agent_is_not_method_independence(self):
        record = {"claim_id": "C1", "tier": "independent_method", "agent": "other-agent",
            "method": "continued integration", "shares_main_rhs": True, "status": "passed"}
        self.assertFalse(self.gates.check_verifications([record])["passed"])
        record.update(tier="same_implementation")
        self.assertTrue(self.gates.check_verifications([record])["passed"])

    def test_stale_dependency_and_delivery_stop(self):
        source = self.root / "question.txt"
        index = {"results": [{"claim_id": "C1", "status": "passed", "dependencies":
            [{"path": "question.txt", "sha256": self.gates.sha256(source)}],
            "outputs": [{"path": "result.csv", "sha256": self.gates.sha256(self.root / "result.csv")}]}]}
        self.assertTrue(self.gates.check_result_index(self.root, index)["passed"])
        source.write_text("Changed question", encoding="utf-8")
        self.assertFalse(self.gates.check_result_index(self.root, index)["passed"])

    def test_stream_export_checkpoint_and_shared_number(self):
        source = self.root / "question.txt"
        checkpoint = self.root / "checkpoint.json"
        self.pipeline.save_checkpoint(checkpoint, {"t": 2, "y": [1.0, 2.0]}, [source])
        self.assertEqual(self.pipeline.load_checkpoint(checkpoint)["t"], 2)
        (self.root / "table.csv").write_text("time,0,0.1\n1,1.234567,2.00001\n2,3.4,4.5\n", encoding="utf-8")
        report = self.pipeline.export_csv_sheets([("temperature", self.root / "table.csv")], self.root / "table.xlsx")
        self.assertEqual(report["sheets"][0]["data_rows"], 2)
        manifest = {"problem": "fixture", "source": {"path": "question.txt", "sha256": self.gates.sha256(source)},
            "question_count": 1, "questions": [{"id": "1", "source_basis": "fixture", "quantities": ["value"],
                "time": "1-2", "space": "0-0.1", "artifact_ids": ["R"], "paper_tables": [], "precision_decimals": 4}],
            "artifacts": [{"requirement_id": "R", "path": "table.xlsx", "format": "xlsx", "sheets": [{"name": "temperature", "columns": 3,
                "space": {"start": 0, "stop": 0.1, "step": 0.1}, "precision_decimals": 4,
                "time": {"start": 1, "stop": 2, "step": 1}}]}]}
        self.assertTrue(self.gates.check_requirements(self.root, manifest)["passed"])
        index = {"results": [{"claim_id": "C", "status": "passed", "values": {"stop": {"display": "2.0000"}},
            "dependencies": [{"path": "question.txt", "sha256": self.gates.sha256(source)}],
            "outputs": [{"path": "table.xlsx", "sha256": report["sha256"]}],
            "paper_locations": ["table 1"]}]}
        self.assertEqual(self.pipeline.render_from_index(self.root, index, "end={{claim:C:stop}}"), "end=2.0000")
        source.write_text("changed", encoding="utf-8")
        self.assertEqual(self.pipeline.affected_by_changes(self.root, index)[0]["paper_locations"], ["table 1"])
        with self.assertRaisesRegex(RuntimeError, "stale"):
            self.pipeline.load_checkpoint(checkpoint)
        with self.assertRaisesRegex(RuntimeError, "stale"):
            self.pipeline.render_from_index(self.root, index, "{{claim:C:stop}}")

    def test_delivery_bundle_blocks_failed_solver_and_missing_event(self):
        source_hash = self.gates.sha256(self.root / "question.txt")
        output_hash = self.gates.sha256(self.root / "result.csv")
        files = {
            "requirements.json": self.requirements,
            "assumptions.json": {"assumptions": [{"id": "A", "statement": "constant parameter", "basis": "fixture",
                "affects": ["C"], "risk": "low"}]},
            "verification.json": {"core_claims": ["C"], "verifications": [{"claim_id": "C", "tier": "external_principle",
                "method": "analytic bound", "shares_main_rhs": False, "status": "passed"}]},
            "results.json": {"results": [{"claim_id": "C", "requirement_id": "R1", "status": "passed",
                "dependencies": [{"path": "question.txt", "sha256": source_hash}],
                "outputs": [{"path": "result.csv", "sha256": output_hash}]}]},
            "solver.json": {"records": [{"task_id": "C", "success": False, "finite": True,
                "event_required": True, "event_triggered": False,
                "input_hashes": {"question.txt": source_hash}, "code_hashes": {"result.csv": output_hash},
                "constraints": [{"name": "bound", "passed": True}]}]},
            "provenance.json": {"system_commit": "fixture", "skill_lock_sha256": "fixture",
                "question_inputs": [{"path": "question.txt", "sha256": source_hash}]}
        }
        for name, data in files.items():
            (self.root / name).write_text(json.dumps(data), encoding="utf-8")
        (self.root / "paper.txt").write_text("draft", encoding="utf-8")
        bundle = {key: key + ".json" for key in ("requirements", "assumptions", "verification", "results", "solver", "provenance")}
        bundle["paper"] = "paper.txt"
        result = self.gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)
        self.assertFalse(result["passed"])
        self.assertTrue(any("solver did not" in error for error in result["errors"]))
        files["solver.json"]["records"][0]["success"] = True
        (self.root / "solver.json").write_text(json.dumps(files["solver.json"]), encoding="utf-8")
        result = self.gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)
        self.assertFalse(result["passed"])
        self.assertTrue(any("required event missing" in error for error in result["errors"]))
        files["solver.json"]["records"][0]["event_triggered"] = True
        (self.root / "solver.json").write_text(json.dumps(files["solver.json"]), encoding="utf-8")
        self.assertTrue(self.gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)["passed"])
        files["results.json"]["results"][0]["requirement_id"] = "wrong-question"
        (self.root / "results.json").write_text(json.dumps(files["results.json"]), encoding="utf-8")
        self.assertTrue(any("cross-reference" in error for error in
                            self.gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)["errors"]))

    def test_assumption_report_uses_same_grid_baseline(self):
        summary = {"sensitivity_baselines": {"3": 10.0},
            "convergence": [{"problem": 3, "n": 160, "delta_stop_s": 2.0}],
            "final_convergence": [{"problem": 3, "n": 1280, "delta_stop_s": .1}],
            "sensitivity": [{"problem": 3, "n": 160, "scenario": "alternative", "stop_h": 10.01}]}
        report = self.impact.analyze(summary)
        self.assertAlmostEqual(report["effects"][0]["model_delta_s"], 36)
        self.assertAlmostEqual(report["effects"][0]["magnitude_over_coarse_grid_difference"], 18)
        summary["sensitivity"][0]["n"] = 320
        with self.assertRaisesRegex(ValueError, "same grid"):
            self.impact.analyze(summary)

    def test_provenance_uses_relative_input_paths(self):
        snapshot = self.gates.snapshot_provenance(TOOL.parent.parent, [self.root / "question.txt"], self.root)
        self.assertEqual(snapshot["question_inputs"][0]["path"], "question.txt")
        self.assertEqual(len(snapshot["system_commit"]), 40)


if __name__ == "__main__":
    unittest.main()
