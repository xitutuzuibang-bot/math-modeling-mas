"""Fault injection for the new paper-format and reasoning gates."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

import fitz

TOOL = Path(__file__).resolve().parents[1] / "tools" / "quality_gates.py"
sys.path.insert(0, str(TOOL.parent))
spec = importlib.util.spec_from_file_location("quality_gates", TOOL)
gates = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gates)


class NewGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=TOOL.parent.parent / "tests")
        self.root = Path(self.temp.name)
        self.pdf = self.root / "paper.pdf"
        (self.root / "rules.pdf").write_bytes(b"official format snapshot fixture")
        self.make_pdf()

    def tearDown(self):
        self.temp.cleanup()

    def make_pdf(self, first="摘要", second="一、问题分析", third="附录 支撑材料 本论文没有用到程序", title="Paper", x=80):
        doc = fitz.open()
        for label in (first, second, third):
            page = doc.new_page(width=595, height=842)
            page.insert_text((x, 90), label, fontname="china-s", fontsize=12)
        doc.set_metadata({"title": title})
        doc.save(self.pdf)
        doc.close()

    def format_spec(self):
        return {"rules_year": 2026, "official_source": "https://www.mcm.edu.cn/html_cn/node/4cd596519c9eb9fbd866398f6df0caa3.html",
                "rules_snapshot": {"path": "rules.pdf", "sha256": gates.sha256(self.root / "rules.pdf")},
                "paper": "paper.pdf", "abstract_markers": ["摘要"], "appendix_markers": ["附录"],
                "body_start_page": 2, "appendix_start_page": 3, "identity_terms": ["某某大学"],
                "support_archive": None, "support_not_applicable_reason": "fixture has no code",
                "human_review": {name: {"status": "not_applicable", "reason": "synthetic fixture"} for name in
                    ("page_numbering", "image_identity", "identity_text", "support_identity", "paper_electronic_equivalence", "code_executability")}}

    def test_format_accepts_valid_pdf_and_rejects_wrong_first_page(self):
        self.assertTrue(gates.check_official_format(self.root, self.format_spec())["passed"])
        self.make_pdf(first="承诺书")
        self.assertFalse(gates.check_official_format(self.root, self.format_spec())["passed"])

    def test_format_rejects_toc_and_identity_metadata(self):
        self.make_pdf(second="目录 一、问题分析", title="某某大学的论文")
        errors = gates.check_official_format(self.root, self.format_spec())["errors"]
        self.assertTrue(any("目录" in e for e in errors))
        self.assertTrue(any("身份" in e for e in errors))

    def test_format_rejects_margin_and_missing_appendix_contents(self):
        self.make_pdf(third="附录", x=20)
        errors = gates.check_official_format(self.root, self.format_spec())["errors"]
        self.assertTrue(any("margin" in e for e in errors))
        self.assertTrue(any("appendix" in e for e in errors))

    def test_claim_ledger_requires_evidence_and_falsifier(self):
        evidence = self.root / "evidence.txt"
        evidence.write_text("independent check", encoding="utf-8")
        claim = {"claim_id": "C1", "critical": True, "abstract_required": True, "status": "passed", "requirement_ids": ["Q1"],
                 "assumption_ids": ["A1"], "data_sources": ["question.txt"], "derivation_or_method": "balance equation",
                 "evidence": [{"path": "evidence.txt", "sha256": gates.sha256(evidence)}],
                 "falsifier": "mass balance residual exceeds tolerance", "limitations": "constant coefficients",
                 "paper_locations": ["摘要", "表1"]}
        ledger = {"claims": [claim]}
        self.assertTrue(gates.check_claim_ledger(self.root, ledger)["passed"])
        claim["falsifier"] = ""
        self.assertFalse(gates.check_claim_ledger(self.root, ledger)["passed"])
        claim["falsifier"] = "mass balance residual exceeds tolerance"
        evidence.write_text("changed", encoding="utf-8")
        self.assertFalse(gates.check_claim_ledger(self.root, ledger)["passed"])

    def test_pending_core_claim_and_manual_review_block_delivery(self):
        ledger = {"claims": [{"claim_id": "C1", "critical": True, "status": "pending"}]}
        self.assertFalse(gates.check_claim_ledger(self.root, ledger)["passed"])
        spec = self.format_spec()
        spec["human_review"]["page_numbering"] = {"status": "pending"}
        self.assertFalse(gates.check_official_format(self.root, spec)["passed"])

    def test_unextractable_text_requires_manual_numeric_evidence(self):
        self.assertFalse(gates._text_extractable("ժ�ҩ�� " * 20))
        self.assertTrue(gates._text_extractable("摘要 结果 2.0000 s"))
        self.assertFalse(gates._pdf_text_reliable(["ҩ�ĺ�ɹ��̵ķ��������", "正文"]))
        self.assertTrue(gates._pdf_text_reliable(["摘 要 结果 2.0000 s", "正文"]))

    def test_innovation_rejects_unsupported_selected_candidate(self):
        evidence = self.root / "comparison.txt"
        evidence.write_text("baseline=0.3; new=0.2", encoding="utf-8")
        candidate = {"id": "I1", "status": "selected", "baseline": "simple finite difference",
                     "change": "adaptive grid", "benefit_type": "accuracy", "target_claim_id": "C1",
                     "comparison": {"status": "done", "baseline_value": 0.3, "candidate_value": 0.2,
                                    "metric": "absolute error", "direction": "lower", "units": "s",
                                    "control_conditions": "same mesh and time budget", "predeclared_success_rule": "candidate error < baseline error",
                                    "ablation": "remove adaptive grid while retaining all else",
                                    "evidence": {"path": "comparison.txt", "sha256": gates.sha256(evidence)}},
                     "cost": "same compute budget", "decision_rationale": "reduced error at same compute budget",
                     "novelty_wording": "our adaptive grid"}
        plan = {"baseline_status": "passed", "candidates": [candidate]}
        self.assertTrue(gates.check_innovation_decision(self.root, plan)["passed"])
        candidate["comparison"]["candidate_value"] = 0.4
        self.assertFalse(gates.check_innovation_decision(self.root, plan)["passed"])
        candidate["comparison"]["candidate_value"] = 0.2
        candidate["novelty_wording"] = "首次提出自适应网格"
        self.assertFalse(gates.check_innovation_decision(self.root, plan)["passed"])
        candidate["novelty_wording"] = "our adaptive grid"
        candidate["comparison"]["predeclared_success_rule"] = ""
        self.assertFalse(gates.check_innovation_decision(self.root, plan)["passed"])

    def test_version_two_delivery_cannot_omit_new_gates(self):
        result = gates.check_delivery_bundle(self.root, {"schema_version": 2, "paper": "paper.pdf"}, allow_legacy=True)
        self.assertTrue(any("official_format" in error for error in result["errors"]))
        self.assertTrue(any("claim_ledger" in error for error in result["errors"]))
        self.assertTrue(any("innovation" in error for error in result["errors"]))

    def test_pdf_number_must_match_result_index_and_location(self):
        self.make_pdf(first="摘要 结果 2.0000 s", second="一、问题分析 结果 2.0000 s")
        ledger = {"claims": [{"claim_id": "C1", "critical": True, "abstract_required": True, "paper_mentions": [
            {"role": "abstract", "page": 1, "value_key": "stop", "unit": "s", "condition": "结果"},
            {"role": "body", "page": 2, "value_key": "stop", "unit": "s", "condition": "结果"}]}]}
        index = {"results": [{"claim_id": "C1", "values": {"stop": {"display": "2.0000"}}}]}
        self.assertTrue(gates.check_paper_numbers(self.root, "paper.pdf", ledger, index)["passed"])
        self.make_pdf(first="摘要 结果 3.0000 s", second="一、问题分析 结果 2.0000 s")
        self.assertFalse(gates.check_paper_numbers(self.root, "paper.pdf", ledger, index)["passed"])
        self.make_pdf(first="摘要 结果 12.0000 s", second="一、问题分析 结果 2.0000 s")
        self.assertFalse(gates.check_paper_numbers(self.root, "paper.pdf", ledger, index)["passed"])

    def test_3d_quantitative_figure_needs_paired_view_and_distinct_purpose(self):
        source = self.root / "field.csv"
        source.write_text("x,y,z\n1,2,3", encoding="utf-8")
        figure = {"id": "F1", "body_or_gallery": "body", "research_question": "where is peak?",
                  "distinct_contribution": "shows peak location", "dimension": "3D", "quantitative": True,
                  "source_data": {"path": "field.csv", "sha256": gates.sha256(source)},
                  "verification": "checked coordinates", "paired_view": "F2"}
        paired = {"id": "F2", "body_or_gallery": "body", "research_question": "how high is peak?",
                  "distinct_contribution": "shows exact value", "dimension": "2D", "quantitative": True,
                  "source_data": {"path": "field.csv", "sha256": gates.sha256(source)},
                  "verification": "checked values"}
        self.assertTrue(gates.check_figure_argument(self.root, {"figures": [figure, paired]})["passed"])
        figure["paired_view"] = "missing"
        self.assertFalse(gates.check_figure_argument(self.root, {"figures": [figure, paired]})["passed"])
        figure["paired_view"] = "F1"
        self.assertFalse(gates.check_figure_argument(self.root, {"figures": [figure, paired]})["passed"])

    def test_valid_v2_bundle_passes_without_innovation_quota(self):
        self.make_pdf(first="摘要 结果 2.0000 s", second="一、问题分析 结果 2.0000 s")
        (self.root / "question.txt").write_text("Q1", encoding="utf-8")
        (self.root / "result.csv").write_text("time,value\n1,1\n2,2\n", encoding="utf-8")
        (self.root / "proof.txt").write_text("independent proof", encoding="utf-8")
        (self.root / "comparison.csv").write_text("observed,reference\n2,2\n", encoding="utf-8")
        qh = gates.sha256(self.root / "question.txt")
        rh = gates.sha256(self.root / "result.csv")
        ledger = {"claims": [{"claim_id": "C1", "critical": True, "abstract_required": True, "status": "passed", "requirement_ids": ["Q1"],
            "assumption_ids": ["A1"], "data_sources": ["question.txt"], "derivation_or_method": "closed form",
            "evidence": [{"path": "proof.txt", "sha256": gates.sha256(self.root / "proof.txt")}],
            "falsifier": "residual > 0", "limitations": "two samples", "paper_locations": ["abstract", "body"],
            "paper_mentions": [{"role": role, "page": page, "value_key": "result", "unit": "s", "condition": "结果"}
                for role, page in (("abstract", 1), ("body", 2))]}]}
        files = {
            "requirements": {"problem": "fixture", "source": {"path": "question.txt", "sha256": qh},
                "question_count": 1, "questions": [{"id": "Q1", "source_basis": "Q1", "quantities": ["value"],
                "time": "1-2", "space": "point", "artifact_ids": ["R1"], "paper_tables": [], "precision_decimals": 4}],
                "artifacts": [{"requirement_id": "R1", "path": "result.csv", "format": "csv", "columns": 2,
                "time": {"start": 1, "stop": 2, "step": 1}}]},
            "assumptions": {"assumptions": [{"id": "A1", "statement": "constant", "basis": "fixture", "affects": ["C1"], "risk": "low"}]},
            "verification": {"core_claims": ["C1"], "verifications": [{"claim_id": "C1", "tier": "external_principle", "method": "closed form", "shares_main_rhs": False, "status": "passed",
                "evidence": {"kind":"numeric_comparison", "path":"comparison.csv", "sha256":gates.sha256(self.root/'comparison.csv'), "atol":0., "rtol":0.,
                "input_files":[{"path":"question.txt","sha256":qh}], "code_files":[{"path":"proof.txt","sha256":gates.sha256(self.root/'proof.txt')}]}}]},
            "results": {"results": [{"claim_id": "C1", "requirement_id": "R1", "status": "passed", "values": {"result": {"display": "2.0000"}},
                "dependencies": [{"path": "question.txt", "sha256": qh}], "outputs": [{"path": "result.csv", "sha256": rh}]}]},
            "solver": {"records": [{"task_id": "C1", "success": True, "finite": True, "event_required": False,
                "input_hashes": {"question.txt": qh}, "code_hashes": {"result.csv": rh}, "constraints": []}]},
            "provenance": {"system_commit": "fixture", "skill_lock_sha256": "fixture", "question_inputs": [{"path": "question.txt", "sha256": qh}]},
            "official_format": self.format_spec(), "claim_ledger": ledger,
            "innovation": {"baseline_status": "passed", "candidates": []}, "figure_argument": {"figures": []},
            "abstract_brief": {"status": "ready", "sentences": [{"id": "S1", "purpose": "result", "text": "结果 2.0000 s",
                "question_ids": ["Q1"], "claim_ids": ["C1"]}], "critical_review": "checked scope and strength",
                "style_pass": {"path": "proof.txt", "sha256": gates.sha256(self.root / "proof.txt")}}}
        bundle = {"schema_version": 2, "paper": "paper.pdf"}
        for key, value in files.items():
            path = f"{key}.json"
            (self.root / path).write_text(__import__("json").dumps(value, ensure_ascii=False), encoding="utf-8")
            bundle[key] = path
        result = gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)
        self.assertTrue(result["passed"], result["errors"])
        self.assertEqual(result["profile"], "historical-v2")
        # Upgrade the same delivered artifacts; extra gates cannot be omitted.
        import copy
        import json
        v3 = dict(bundle, schema_version=3)
        self.assertFalse(gates.check_delivery_bundle(self.root, v3)['passed'])
        from test_reasoning_depth import ReasoningDepthTests
        import reasoning_depth
        import layout_quality
        specimen = ReasoningDepthTests()
        specimen.setUp()
        try:
            (self.root/'analysis.txt').write_bytes((specimen.root/'analysis.txt').read_bytes())
            dossier = specimen.dossier
            dossier['semantic_review']['content_sha256'] = reasoning_depth.review_digest(dossier, ledger)
            layout = {'schema_version': 1, 'pdf': {'path': 'paper.pdf', 'sha256': gates.sha256(self.pdf)},
                'content_bounds_pt': {'left': 70.8, 'right': 70.8, 'top': 70.8, 'bottom': 70.8},
                'abstract_pages': [1], 'exclusions': [],
                'review': {'status': 'passed', 'reviewer': 'synthetic fixture', 'reviewer_kind': 'agent',
                    'reviewed_at': '2026-11-03T12:00:00+08:00', 'pdf_sha256': gates.sha256(self.pdf),
                    'pages': [{'page': n, 'checks': {k: 'passed' for k in layout_quality.CHECKS},
                               'notes': 'Synthetic page checked for test only.'} for n in (1, 2, 3)]}}
            layout['review']['content_sha256'] = layout_quality.review_digest(layout)
            for key, value in (('reasoning_depth', dossier), ('layout_quality', layout)):
                v3[key] = f'{key}.json'
                (self.root/v3[key]).write_text(json.dumps(value), encoding='utf-8')
            v3["abstract_min_schema_version"] = 2
            checked = gates.check_delivery_bundle(self.root, v3, allow_legacy=True)
            self.assertFalse(checked['passed'])
            self.assertTrue(any('legacy brief' in e for e in checked['errors']))
            v3.pop("abstract_min_schema_version")
            checked = gates.check_delivery_bundle(self.root, v3, allow_legacy=True)
            self.assertTrue(checked['passed'], checked['errors'])
            self.assertEqual(checked['profile'], 'historical-v3')
            self.assertTrue(checked['gates']['reasoning_depth']['passed'])
            self.assertTrue(checked['gates']['layout_quality']['passed'])
            v3['abstract_min_schema_version'] = 2
            tightened = gates.check_delivery_bundle(self.root, v3, allow_legacy=True)
            self.assertFalse(tightened['passed'])
            self.assertTrue(any('legacy brief' in e for e in tightened['errors']))
            v3['abstract_min_schema_version'] = 1
            self.assertFalse(gates.check_delivery_bundle(self.root, v3)['passed'])
            v3.pop('abstract_min_schema_version')
            layout['content_bounds_pt']['left'] = 1
            layout['review']['content_sha256'] = layout_quality.review_digest(layout)
            (self.root/v3['layout_quality']).write_text(json.dumps(layout), encoding='utf-8')
            checked = gates.check_delivery_bundle(self.root, v3, allow_legacy=True)
            self.assertFalse(checked['passed'])
            self.assertTrue(any('margins weaker' in e for e in checked['errors']))
            layout['content_bounds_pt']['left'] = 70.8
            (self.root/'copy.pdf').write_bytes(self.pdf.read_bytes())
            layout['pdf']['path'] = 'copy.pdf'
            layout['review']['content_sha256'] = layout_quality.review_digest(layout)
            (self.root/v3['layout_quality']).write_text(json.dumps(layout), encoding='utf-8')
            checked = gates.check_delivery_bundle(self.root, v3, allow_legacy=True)
            self.assertFalse(checked['passed'])
            self.assertTrue(any('layout PDF differs' in e for e in checked['errors']))
        finally:
            specimen.tearDown()
        import copy
        import json
        mutations = [
            ("official_format", lambda data: data.update(paper="other.pdf"), "paper"),
            ("verification", lambda data: data.update(core_claims=[]), "core"),
            ("claim_ledger", lambda data: data['claims'][0].update(requirement_ids=['unknown']), "question"),
        ]
        (self.root / "other.pdf").write_bytes(self.pdf.read_bytes())
        for key, mutate, expected in mutations:
            changed = copy.deepcopy(files[key])
            mutate(changed)
            path = self.root / bundle[key]
            path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
            with self.subTest(cross_reference=key):
                check = gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)
                self.assertFalse(check['passed'])
                self.assertTrue(any(expected in error for error in check['errors']), check['errors'])
            path.write_text(json.dumps(files[key], ensure_ascii=False), encoding="utf-8")

    def test_abstract_brief_rejects_omitted_question_and_unsupported_claim(self):
        self.make_pdf(first="摘要 结果 2.0000 s")
        requirements = {"questions": [{"id": "Q1"}, {"id": "Q2"}]}
        ledger = {"claims": [{"claim_id": "C1", "critical": True, "abstract_required": True, "status": "passed"}]}
        brief = {"status": "ready", "sentences": [{"id": "S1", "purpose": "result", "text": "结果 2.0000 s",
                 "question_ids": ["Q1"], "claim_ids": ["C1"]}], "critical_review": "checked"}
        errors = gates.check_abstract_brief(self.root, brief, requirements, ledger, "paper.pdf")["errors"]
        self.assertTrue(any("Q2" in error for error in errors))
        brief["sentences"][0]["claim_ids"] = ["invented"]
        errors = gates.check_abstract_brief(self.root, brief, requirements, ledger, "paper.pdf")["errors"]
        self.assertTrue(any("invented" in error for error in errors))

    def test_nonfeatured_core_claim_need_not_fill_abstract(self):
        self.make_pdf(first="摘要 结果 2.0000 s", second="正文 2.0000 s")
        ledger = {"claims": [{"claim_id": "C1", "critical": True, "abstract_required": True, "status": "passed"},
                             {"claim_id": "C2", "critical": True, "abstract_required": False, "status": "passed"}]}
        requirements = {"questions": [{"id": "Q1"}]}
        proof = self.root / "proof.txt"
        proof.write_text("style pass", encoding="utf-8")
        brief = {"status": "ready", "critical_review": "selected strongest result", "style_pass": {"path": "proof.txt", "sha256": gates.sha256(proof)},
            "sentences": [{"id": "S1", "purpose": "result", "text": "结果 2.0000 s", "question_ids": ["Q1"], "claim_ids": ["C1"]}]}
        self.assertTrue(gates.check_abstract_brief(self.root, brief, requirements, ledger, "paper.pdf")["passed"])


if __name__ == "__main__":
    unittest.main()
