import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_reasoning_format_gates as fixture_module
gates = fixture_module.gates
import abstract_quality as aq
from comparison_study import review_digest as study_digest
from revision_review import review_digest as revision_digest

def build_valid_bundle(root: Path):
    self = fixture_module.NewGateTests()
    self.root = Path(root)
    self.pdf = self.root / "paper.pdf"
    (self.root / "rules.pdf").write_bytes(b"official format snapshot fixture")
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
    v3 = dict(bundle, schema_version=3)
    from test_reasoning_depth import ReasoningDepthTests
    import reasoning_depth
    import layout_quality
    specimen = ReasoningDepthTests()
    specimen.setUp()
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
    specimen.tearDown()
    requirements = files['requirements']
    brief = {'schema_version': 2, 'status': 'ready', 'author': 'writer', 'critical_review': 'checked',
        'style_pass': {'path': 'proof.txt', 'sha256': gates.sha256(self.root/'proof.txt')},
        'sentences': [{'id': 'method', 'purpose': 'method', 'text': '结果 2.0000 s', 'question_ids': ['Q1'], 'claim_ids': []},
          {'id': 'result', 'purpose': 'result', 'text': '结果 2.0000 s', 'question_ids': ['Q1'], 'claim_ids': ['C1']},
          {'id': 'interpretation', 'purpose': 'interpretation', 'text': '结果 2.0000 s', 'question_ids': ['Q1'], 'claim_ids': ['C1']},
          {'id': 'validation', 'purpose': 'verification', 'text': '结果 2.0000 s', 'question_ids': ['Q1'], 'claim_ids': ['C1']}],
        'question_summaries': [{'question_id': 'Q1', 'method_sentence_ids': ['method'], 'result_sentence_ids': ['result'],
             'interpretation_sentence_ids': ['interpretation'], 'method_reason': 'closed form applies', 'interpretation': 'bounded'}],
        'validation_summary': {'sentence_ids': ['validation'], 'scope': 'fixture', 'finding': 'checked'}}
    brief['quality_review'] = {'reviewer': 'reviewer', 'reviewer_kind': 'agent', 'status': 'accepted',
        'content_sha256': aq.digest(brief), 'paper_sha256': gates.sha256(self.pdf), 'ledger_sha256': aq.ledger_digest(ledger),
        'requirements_sha256': aq.ledger_digest(requirements), 'question_reviews': {'Q1': 'checked'}}
    (self.root / bundle['abstract_brief']).write_text(json.dumps(brief, ensure_ascii=False), encoding='utf-8')
    study = {'schema_version': 1, 'status': 'completed', 'study_type': 'not_applicable', 'author': 'author',
        'claim_ids': ['C1'], 'question_ids': ['Q1'], 'reason': 'Synthetic case',
        'review': {'status': 'passed', 'reviewer': 'reviewer', 'notes': 'checked'}}
    study['review'].update(content_sha256=study_digest(study), ledger_sha256=aq.ledger_digest(ledger))
    (self.root/'study.json').write_text(json.dumps(study), encoding='utf-8')
    rev = {'schema_version': 1, 'mode': 'first_draft', 'before': None,
        'after': {'path': 'paper.pdf', 'sha256': gates.sha256(self.pdf)}, 'body_pages': [2],
        'items': [{'id': 'i1', 'claim_ids': ['C1'], 'dimension': 'writing', 'before_pages': [], 'after_pages': [2],
            'finding': 'scope', 'action': 'checked', 'remaining_gap': 'none', 'status': 'fixed'}], 'sources': []}
    rev['review'] = {'author': 'author', 'reviewer': 'reviewer', 'status': 'passed',
        'content_sha256': revision_digest(rev), 'ledger_sha256': aq.ledger_digest(ledger),
        'pdf_sha256': gates.sha256(self.pdf), 'viewed_pages': [2], 'item_reviews': {'i1': 'checked'}}
    (self.root/'revision.json').write_text(json.dumps(rev), encoding='utf-8')
    v3.update(schema_version=4, comparison_studies=['study.json'], revision_review='revision.json')
    (self.root/'bundle.json').write_text(json.dumps(v3), encoding='utf-8')
    return v3

class DeliveryV4Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bundle = build_valid_bundle(self.root)

    def test_first_draft_v4_passes_new_gates(self):
        result = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertTrue(result['passed'], result['errors'])

    def test_v4_missing_study_fails(self):
        self.bundle['comparison_studies'] = []
        result = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertTrue(any('comparison' in e for e in result['errors']), result)

    def test_missing_critical_coverage_fails(self):
        study = json.loads((self.root/'study.json').read_text())
        study['claim_ids'] = ['unknown']
        study['review']['content_sha256'] = study_digest(study)
        (self.root/'study.json').write_text(json.dumps(study))
        result = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertTrue(any('coverage' in e for e in result['errors']), result)

    def test_v3_requires_explicit_legacy(self):
        self.bundle['schema_version'] = 3
        self.assertFalse(gates.check_delivery_bundle(self.root, self.bundle)['passed'])
        result = gates.check_delivery_bundle(self.root, self.bundle, allow_legacy=True)
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['profile'], 'historical-v3')

    def test_v4_removing_fields_cannot_downgrade(self):
        for field in ('comparison_studies', 'revision_review'):
            with self.subTest(field=field):
                bundle = dict(self.bundle)
                del bundle[field]
                result = gates.check_delivery_bundle(self.root, bundle, allow_legacy=True)
                self.assertFalse(result['passed'])
                self.assertTrue(any(field in error for error in result['errors']), result['errors'])

    def test_v4_abstract_minimum_cannot_be_downgraded(self):
        baseline = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertTrue(baseline['passed'], baseline['errors'])
        self.bundle['abstract_min_schema_version'] = 1
        for allow_legacy in (False, True):
            with self.subTest(allow_legacy=allow_legacy):
                result = gates.check_delivery_bundle(self.root, self.bundle, allow_legacy=allow_legacy)
                self.assertFalse(result['passed'])
                self.assertTrue(any('new delivery requires abstract_min_schema_version=2' in error
                                    for error in result['errors']), result['errors'])

    def test_revision_review_rejects_same_bytes_different_path(self):
        (self.root/'copy.pdf').write_bytes((self.root/'paper.pdf').read_bytes())
        path = self.root/'revision.json'
        review = json.loads(path.read_text(encoding='utf-8'))
        review['after']['path'] = 'copy.pdf'
        review['review']['content_sha256'] = revision_digest(review)
        path.write_text(json.dumps(review), encoding='utf-8')
        result = gates.check_delivery_bundle(self.root, self.bundle)
        self.assertFalse(result['passed'])
        self.assertTrue(any('paper must identify after file' in error for error in result['errors']), result['errors'])
