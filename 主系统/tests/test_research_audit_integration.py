import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import run_control as control
from test_self_audit import AuditFixture
import test_research_protocol as protocol_tests
from test_delivery_v4 import build_valid_bundle
from abstract_quality import ledger_digest
import reasoning_depth
import research_handoff
from research_protocol import protocol_digest


class ResearchWritingIntegrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.bundle = build_valid_bundle(self.root)
        self.ledger = self.load('claim_ledger.json')
        self.research = protocol_tests.ResearchProtocolTests()
        self.research.root = self.root
        self.research.initialize(self.ledger)
        self.dossier = self.load('reasoning_depth.json')
        self.manifest = {'claims': 'claim_ledger.json', 'results': 'results.json',
                         'verifications': self.load('verification.json')['verifications'],
                         'reasoning_depth': 'reasoning_depth.json', 'research_handoff': 'research-handoff.json',
                         'research_protocol': 'research-protocol.json', 'research_execution': 'research-execution.json'}

    def load(self, name):
        return json.loads((self.root / name).read_text(encoding='utf-8'))

    def write(self, name, data):
        (self.root / name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

    def prepare(self, route):
        if route == 'compared':
            for mention in self.ledger['claims'][0]['paper_mentions']:
                mention.update(unit='u', condition='Candidate maximum')
            self.research.make_compared_execution()
            study = self.research.studies[0]
            receipt_id = study['candidate_receipt_id']
            index = self.load('results.json')
            row = index['results'][0]
            row.update(requirement_id='Q1',
                       outputs=[{'path': 'trial.csv', 'sha256': control.sha256(self.root / 'trial.csv')}],
                       output_lineage={'trial.csv': {'kind': 'receipt', 'receipt_id': receipt_id}},
                       values={'result': {'display': '3.0000', 'unit': 'u', 'condition': 'Candidate maximum',
                                           'lineage': {'receipt_id': receipt_id, 'metric': 'value', 'decimals': 4}}})
            protocol_tests.bind_study_lineage(study, row, self.ledger)
            self.research.execution['study_sha256'][study['study_id']] = protocol_digest(study)
            self.write('results.json', index)
            self.research.execution['result_indexes'] = [{'path': 'results.json',
                'sha256': control.sha256(self.root / 'results.json')}]
            self.research.sign_execution()
        if route == 'analytic':
            self.research.make_analytical_execution()
        self.manifest['comparison_studies'] = []
        for study in self.research.studies:
            name = study['study_id'] + '.json'
            self.write(name, study)
            self.manifest['comparison_studies'].append(name)
        claim = self.dossier['claims'][0]
        anchor = dict(claim['derivation']['evidence'][0], supports='Claim derivation and bounded validation')
        self.unit = {'claim_id': 'C1', 'author': 'author', 'question': 'Bound the result',
                     'derivation': 'Apply the derivation under the specified assumptions', 'method_choice': 'Direct evaluation',
                     'finding': 'A bounded result for the specified setting', 'strongest_objection': 'Outside the domain',
                     'test_performed': 'Checked the boundary', 'test_result': 'The domain matters',
                     'scope': 'Specified setting only', 'disposition': 'bounded', 'paper_section': 'results',
                     'paper_page': 2, 'paper_excerpt': '2.0000 s',
                     'anchors': [dict(anchor, kind='derivation'), dict(anchor, kind='validation')]}
        if route == 'compared':
            import fitz
            text = 'Candidate maximum 3.0000 u'
            with fitz.open(self.root / 'paper.pdf') as document:
                document[1].insert_text((100, 220), text)
                document.saveIncr()
            reference = {'comparison_id': 'S', 'intervention_definition': 'Subtract one from each value'}
            claim['comparison'].update(reference)
            self.unit.update(reference, paper_excerpt=text)
        if route == 'analytic':
            import fitz
            proof = self.research.execution['analytic_proofs'][0]
            proof_hash = protocol_digest(proof)
            verification = {'claim_id': 'C1', 'tier': 'external_principle', 'status': 'passed',
                            'method': 'Check the real-number nonnegativity argument and equality condition',
                            'shares_main_rhs': False,
                            'evidence': {'kind': 'analytic_review', **proof['proof_evidence'][0],
                                         'human_review': {'status': 'passed', 'reviewer': 'verification-reviewer',
                                                          'notes': 'Nonnegativity holds over the real numbers and equality is at zero.'}}}
            self.manifest['verifications'] = [verification]
            self.write('verification.json', {'core_claims': ['C1'], 'verifications': [verification]})
            claim['comparison'].update(analytic_proof_sha256=proof_hash, reasoning='The stated inequality follows directly.')
            claim['candidates'] = [dict(claim['candidates'][0], roles=['selected', 'baseline'])]
            for section, records in ((claim['derivation'], proof['proof_evidence']),
                                     (claim['checks']['counterexample'], proof['boundary_evidence'])):
                section['evidence'] = [dict(record, excerpt=(self.root / record['path']).read_text(encoding='utf-8'))
                                       for record in records]
            with fitz.open(self.root / 'paper.pdf') as document:
                document[1].insert_text((100, 220), proof['restricted_conclusion'])
                document.saveIncr()
            self.unit.update(analytic_proof_sha256=proof_hash, finding=proof['restricted_conclusion'],
                             paper_excerpt=proof['restricted_conclusion'],
                             anchors=[dict(claim['derivation']['evidence'][0], supports='Derivation', kind='derivation'),
                                      dict(claim['checks']['counterexample']['evidence'][0], supports='Boundary', kind='validation')])
        self.write('claim_ledger.json', self.ledger)
        self.write('research-protocol.json', self.research.protocol)
        self.write('research-execution.json', self.research.execution)
        self.write_dossier()
        self.write_handoff()

    def write_dossier(self):
        self.dossier['semantic_review']['content_sha256'] = reasoning_depth.review_digest(self.dossier, self.ledger)
        self.write('reasoning_depth.json', self.dossier)

    def write_handoff(self):
        data = {'schema_version': 2 if getattr(self, 'release_handoff', False) else 1, 'units': [self.unit]}
        data['review'] = {'reviewer': 'handoff-reviewer', 'reviewer_kind': 'agent', 'status': 'accepted',
                          'content_sha256': research_handoff.digest(data),
                          'ledger_sha256': ledger_digest(self.ledger),
                          'paper_sha256': control.sha256(self.root / 'paper.pdf'),
                          'units': {'C1': 'Reviewed the argument and boundary within the stated scope.'}}
        if getattr(self, 'release_handoff', False):
            data['review']['body_bounds'] = [2, 3]
            data['review']['paper_anchor_reviews'] = {'C1': {role: {'status':'accepted', 'supports':role+' reviewed in the context of this claim.'} for role in ('derivation','mechanism','validation','scope')}}
        self.write('research-handoff.json', data)

    def transition(self):
        self.write('writing.json', self.manifest)
        gate = {'kind': 'writing', 'path': 'writing.json', 'sha256': control.sha256(self.root / 'writing.json')}
        return control.transition(self.root, {'stage': 'verification'}, 'writing', gate)

    def test_formal_writing_accepts_actual_comparison_and_binds_intervention(self):
        self.prepare('compared')
        self.assertEqual(self.transition()['stage'], 'writing')
        self.unit['intervention_definition'] = 'Different intervention'
        self.write_handoff()
        with self.assertRaisesRegex(ValueError, 'intervention definition mismatch'):
            self.transition()

    def test_formal_writing_accepts_reviewed_analytic_proof_and_binds_reasoning(self):
        self.prepare('analytic')
        self.assertEqual(self.transition()['stage'], 'writing')
        claim = self.dossier['claims'][0]
        claim['comparison']['analytic_proof_sha256'] = '0' * 64
        self.write_dossier()
        with self.assertRaisesRegex(ValueError, 'analytic proof reference'):
            self.transition()

    def test_formal_writing_rejects_missing_compared_study(self):
        self.prepare('compared')
        self.manifest['comparison_studies'] = []
        with self.assertRaisesRegex(ValueError, 'comparison'):
            self.transition()

    def test_formal_writing_keeps_prior_numeric_verification_checks(self):
        self.prepare('compared')
        (self.root / 'comparison.csv').write_text('observed,reference\n0,2\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'verification'):
            self.transition()

    def test_formal_writing_requires_reviewed_run_history(self):
        self.prepare('compared')
        self.assertEqual(self.transition()['stage'], 'writing')
        state = self.load('state.json')
        state['budget'].pop('review')
        self.write('state.json', state)
        with self.assertRaisesRegex(ValueError, 'run budget pending'):
            self.transition()

    def test_exploratory_draft_not_formal_writing(self):
        self.prepare('exploratory')
        result = self.research.readiness()
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['closure'], 'exploratory')
        with self.assertRaisesRegex(ValueError, 'ready closure'):
            self.transition()

    def v5_bundle(self):
        bundle = dict(self.bundle, schema_version=5)
        for key in ('research_protocol', 'research_execution', 'research_handoff', 'comparison_studies'):
            bundle[key] = self.manifest[key]
        return bundle

    def test_v5_release_rejects_legacy_handoff_and_layout(self):
        from quality_gates import check_delivery_bundle
        self.prepare('compared')
        result = check_delivery_bundle(self.root, self.v5_bundle())
        self.assertFalse(result['gates']['research_handoff']['passed'])
        self.assertFalse(result['gates']['layout_quality']['passed'])

    def upgrade_handoff(self):
        import fitz
        excerpts = ('shared derivation', 'method rationale', 'validation result', 'scope limitation')
        with fitz.open(self.root / 'paper.pdf') as document:
            for index, excerpt in enumerate(excerpts):
                document[1].insert_text((100, 300 + index * 20), excerpt)
            document.saveIncr()
        self.unit['paper_anchors'] = [{'role':role, 'page':2, 'excerpt':excerpt} for role, excerpt in zip(('derivation','mechanism','validation','scope'), excerpts)]
        self.release_handoff = True
        self.write_handoff()

    def test_v5_compared_route_uses_actual_study(self):
        from quality_gates import check_delivery_bundle
        self.prepare('compared')
        self.upgrade_handoff()
        bundle = self.v5_bundle()
        result = check_delivery_bundle(self.root, bundle)
        self.assertEqual(result['gates']['research_readiness']['route'], 'comparison')
        self.assertTrue(result['gates']['reasoning_depth']['passed'], result['errors'])
        self.assertTrue(result['gates']['research_handoff']['passed'], result['errors'])
        bundle['comparison_studies'] = ['study.json']
        rejected = check_delivery_bundle(self.root, bundle)
        self.assertFalse(rejected['gates']['research_readiness']['passed'])

    def test_v5_binds_analytical_reasoning_and_handoff_to_release_paper(self):
        from quality_gates import check_delivery_bundle
        self.prepare('analytic')
        self.upgrade_handoff()
        bundle = self.v5_bundle()
        result = check_delivery_bundle(self.root, bundle)
        for name in ('research_readiness', 'reasoning_depth', 'research_handoff'):
            self.assertTrue(result['gates'][name]['passed'], result['errors'])
        self.assertFalse(result['passed'])
        self.assertTrue(any('self_audit' in error for error in result['errors']))
        self.unit['paper_excerpt'] = 'This text is absent from the paper'
        self.write_handoff()
        result = check_delivery_bundle(self.root, bundle)
        self.assertFalse(result['gates']['research_handoff']['passed'])
        self.assertTrue(any('argument missing from final PDF' in error for error in result['errors']))


class AuditReadyIntegrationTests(AuditFixture):
    def test_enter_audit_with_findings(self):
        root = self.root
        import fitz
        doc = fitz.open()
        doc.new_page().insert_text((72, 72), 'Synthetic paper')
        doc.save(root / 'paper.pdf')
        doc.close()
        self.audit['review']['files'][0]['sha256'] = control.sha256(root / 'paper.pdf')
        self.audit['mode'] = 'precheck'
        self.audit['findings'] = [{'id': 'F1', 'check_ids': ['A01'], 'location': 'p1',
            'excerpt': 'problem', 'basis': 'review', 'priority': 'P0', 'confidence': 'high',
            'impact': 'claim', 'action': 'fix', 'status': 'issue', 'closure_evidence': None}]
        (root / 'audit.json').write_text(json.dumps(self.audit), encoding='utf-8')
        binding = lambda name: {'path': name, 'sha256': control.sha256(root / name)}
        manifest = {'paper': binding('paper.pdf'), 'inputs': [binding('problem.txt')], 'precheck': binding('audit.json')}
        (root / 'audit-ready.json').write_text(json.dumps(manifest), encoding='utf-8')
        gate = {'kind': 'audit_ready', **binding('audit-ready.json')}
        self.assertEqual(control.transition(root, {'stage': 'writing'}, 'audit', gate)['stage'], 'audit')
        (root / 'problem.txt').write_text('changed', encoding='utf-8')
        with self.assertRaises(ValueError):
            control.transition(root, {'stage': 'writing'}, 'audit', gate)

class DeliveryPolicyTests(unittest.TestCase):
    def test_v4_requires_explicit_historical_mode(self):
        import tempfile
        from test_delivery_v4 import build_valid_bundle
        from quality_gates import check_delivery_bundle
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = build_valid_bundle(root)
            self.assertFalse(check_delivery_bundle(root, bundle)['passed'])
            historical = check_delivery_bundle(root, bundle, allow_legacy=True)
            self.assertTrue(historical['passed'], historical['errors'])
            self.assertEqual(historical['profile'], 'historical-v4')

    def test_v5_requires_research_files(self):
        import tempfile
        from test_delivery_v4 import build_valid_bundle
        from quality_gates import check_delivery_bundle
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = build_valid_bundle(root)
            bundle['schema_version'] = 5
            result = check_delivery_bundle(root, bundle)
            for field in ('research_protocol', 'research_execution', 'research_handoff', 'self_audit'):
                self.assertTrue(any(field in error for error in result['errors']), result['errors'])
