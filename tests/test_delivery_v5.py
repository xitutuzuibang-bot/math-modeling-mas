"""Complete synthetic releases exercising the same files at each formal gate."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import fitz

from tools import abstract_quality, layout_quality, quality_gates, reasoning_depth, research_handoff, revision_review
from tools.research_protocol import protocol_digest
from test_delivery_audit_dependencies import (
    REPO, binding, install_audit_dependencies, read_json, write_json,
)
from test_delivery_v4 import build_valid_bundle
import test_research_protocol
from test_source_bound_format import RULES, install_format


def build_release(root, route):
    bundle = dict(build_valid_bundle(root), schema_version=5)
    ledger = read_json(root, bundle['claim_ledger'])
    requirements = read_json(root, bundle['requirements'])
    research = test_research_protocol.ResearchProtocolTests()
    research.root = root
    compared = route == 'comparison'
    unit = 'u' if compared else 'unitless'
    condition = 'Candidate maximum' if compared else 'Lower bound'
    display = '3.0000' if compared else '1.0000'
    result_line = f'{condition}: {display} {unit}.'
    question = ('How does subtracting one unit change the maximum of two values?'
                if compared else 'Derive a sharp lower bound for x*x+1 over the real numbers.')
    assumption = ('Both measurements are feasible and share the same units and window.'
                  if compared else 'x is a real number with the usual order.')
    question_path = 'question.pdf'
    with fitz.open() as document:
        document.new_page().insert_text((55, 80), f'Q1 {question}')
        document.save(root / question_path)
    attachments = ['input.csv'] if compared else ['domain.txt']
    if not compared:
        (root / 'domain.txt').write_text(assumption, encoding='utf-8')
    requirement_source = binding(root, question_path)
    requirements.update(source=requirement_source, source_question_pattern=r'^(Q\d+)')
    requirements['questions'][0].update(source_basis=question, quantities=[condition])
    requirements['questions'][0]['artifact_ids'] = ['Q1']
    requirements['artifacts'][0]['requirement_id'] = 'Q1'
    requirements['artifacts'][0]['time'] = {'start': 1, 'stop': 2 if compared else 1, 'step': 1}
    requirements['questions'][0]['time'] = 'two matched observations' if compared else 'equality witness'
    write_json(root, bundle['requirements'], requirements)
    write_json(root, bundle['assumptions'], {'assumptions': [{'id': 'A1', 'statement': assumption,
        'basis': question, 'affects': ['C1'], 'risk': 'low'}]})
    claim = ledger['claims'][0]
    claim.update(data_sources=[question_path, *attachments], derivation_or_method=question,
                 falsifier='A matched maximum differs' if compared else 'A real counterexample below one',
                 limitations='Only these two rows' if compared else 'Only the real domain')
    for mention in claim['paper_mentions']:
        mention.update(page=2 if mention['role'] == 'abstract' else 3, unit=unit, condition=condition)
    research.initialize(ledger)
    research.protocol['hypotheses'][0].update(
        observation_evidence=[requirement_source], mechanism=question, falsifiable_prediction=result_line,
        failure_condition=claim['falsifier'], decision_implication=claim['limitations'])
    if compared:
        research.protocol['scope'].pop('comparison_exception')
        research.make_compared_execution(with_prior=True)
        with (root / 'trial.csv').open(encoding='utf-8', newline='') as stream:
            values = [float(row['value']) for row in csv.DictReader(stream)]
        assert max(values) == 3
        finding = 'The maximum falls by 1.0000 u on the two matched rows.'
        method = 'We subtract one unit from each of two matched observations.'
        validation = 'Independent arithmetic reproduces both maxima.'
        (root / 'verify.py').write_text(
            'import csv, pathlib\n'
            'expected = {"base.csv": 4, "trial.csv": 3}\n'
            'with open("comparison.csv", "w", newline="") as target:\n'
            '    writer = csv.writer(target)\n'
            '    writer.writerow(["observed", "reference"])\n'
            '    for name, reference in expected.items():\n'
            '        rows = list(csv.DictReader(pathlib.Path(name).read_text().splitlines()))\n'
            '        writer.writerow([max(float(row["value"]) for row in rows), reference])\n',
            encoding='utf-8')
        subprocess.run([sys.executable, '-B', 'verify.py'], cwd=root, check=True)
        study = research.studies[0]
        study.update(hypothesis=question, competing_explanation='A different row set could shift the maximum.',
                     observed_result=finding, supported_interpretation=claim['limitations'])
        study['review']['notes'] = 'The two receipts share rows and only the subtraction differs.'
        source = binding(root, 'trial.csv')
        verification = {'kind': 'numeric_comparison', **binding(root, 'comparison.csv'), 'atol': 0, 'rtol': 0,
                        'input_files': [binding(root, path) for path in ('input.csv', 'base.csv', 'trial.csv')],
                        'code_files': [binding(root, 'verify.py')]}
        support = ['runner.py', 'verify.py']
        claim['evidence'] = [source, binding(root, 'comparison.csv')]
    else:
        values = [1.0]
        method = 'The square of a real number is nonnegative.'
        finding = 'For real x, x*x+1 >= 1.'
        validation = 'Equality holds at zero, so the lower bound is sharp.'
        # This script records the equality witness. The derivation establishes the bound.
        (root / 'witness.py').write_text(
            'from pathlib import Path\nx = 0\n'
            'Path("result.csv").write_text(f"time,value\\n1,{x*x+1}\\n", encoding="utf-8")\n',
            encoding='utf-8')
        subprocess.run([sys.executable, '-B', 'witness.py'], cwd=root, check=True)
        support = ['witness.py']
        research.make_analytical_execution()
        proof = research.execution['analytic_proofs'][0]
        claim['evidence'] = proof['proof_evidence'] + proof['boundary_evidence']
        verification = {'kind': 'analytic_review', **proof['proof_evidence'][0], 'human_review': {
            'status': 'passed', 'reviewer': 'synthetic human verification record',
            'notes': 'Fixture models review of nonnegativity over the reals and equality at zero.'}}
        # Applicability review must bind the final claim evidence and mention plan.
        research.make_analytical_execution()
    if compared:
        (root / 'result.csv').write_text('time,value\n' + ''.join(
            f'{i},{value}\n' for i, value in enumerate(values, 1)), encoding='utf-8')
    result_paths = ['result.csv', 'trial.csv'] if compared else ['result.csv']
    dependencies = [requirement_source, binding(root, 'input.csv')] if compared else [requirement_source]
    index = {'results': [{'claim_id': 'C1', 'requirement_id': 'Q1', 'status': 'passed',
        'values': {'result': {'display': display}}, 'dependencies': dependencies,
        'outputs': [binding(root, path) for path in result_paths]}]}
    if compared:
        trial_id = study['candidate_receipt_id']
        row = index['results'][0]
        row['output_lineage'] = {
            'trial.csv': {'kind': 'receipt', 'receipt_id': trial_id},
            'result.csv': {'kind': 'csv_projection', 'receipt_id': trial_id,
                           'columns': {'time': {'ordinal': True}, 'value': 'value'}},
        }
        row['values']['result'].update(unit=unit, condition=condition,
            lineage={'receipt_id': trial_id, 'metric': 'value', 'decimals': 4})
        test_research_protocol.bind_study_lineage(study, row, ledger)
    write_json(root, bundle['results'], index)
    write_json(root, bundle['claim_ledger'], ledger)
    write_json(root, bundle['verification'], {'core_claims': ['C1'], 'verifications': [{
        'claim_id': 'C1', 'tier': 'external_principle', 'status': 'passed',
        'method': validation, 'shares_main_rhs': False, 'evidence': verification}]})
    write_json(root, bundle['solver'], {'records': [{'task_id': 'C1', 'success': True, 'finite': True,
        'event_required': False, 'constraints': [], 'input_hashes': {row['path']: row['sha256'] for row in dependencies},
        'code_hashes': {path: binding(root, path)['sha256'] for path in support}}]})
    bundle.update(research_protocol='research-protocol.json', research_execution='research-execution.json',
                  research_handoff='research-handoff.json', comparison_studies=[])
    if compared:
        write_json(root, 'study.json', study)
        bundle['comparison_studies'].append('study.json')
        research.execution.update(study_sha256={'S': protocol_digest(study)},
                                  result_indexes=[binding(root, bundle['results'])])
    research.sign_execution()
    write_json(root, bundle['research_protocol'], research.protocol)
    write_json(root, bundle['research_execution'], research.execution)

    def draw_figure(page):
        for index, value in enumerate(values):
            colors = [(17 / 255, 34 / 255, 51 / 255), (68 / 255, 85 / 255, 102 / 255)]
            color = colors[index if compared else 1]
            x = 65 + index * 75
            page.draw_rect(fitz.Rect(x, 400 - 25 * value, x + 30, 400), fill=color, color=color)
            page.insert_text((x, 417), f'Row {index + 1}', fontsize=8)
        page.insert_text((65, 440), f'Figure 1. Recorded values ({unit}).')

    title = 'Two matched measurements' if compared else 'A sharp real lower bound'
    abstract_lines = (method, f'Abstract. {result_line}', finding, validation)
    body_lines = (question, result_line, finding, validation, assumption)
    spec, audit = install_format(root, bundle, cover=title, abstract_lines=abstract_lines,
                                 body_lines=body_lines, support_files=support, draw_figure=draw_figure)
    with fitz.open() as document:
        page = document.new_page()
        for index, (excerpt, _) in enumerate(RULES.values()):
            page.insert_text((50, 60 + 25 * index), excerpt, fontsize=9)
        document.save(root / 'format-source.pdf')
    spec.update(official_source='https://contest.example.invalid/electronic-paper',
                rules_snapshot=binding(root, 'format-source.pdf'), abstract_markers=['Abstract'],
                support_archive='support.zip', support_files=support, support_not_applicable_reason=None)
    with ZipFile(root / 'support.zip', 'w') as archive:
        for path in support:
            archive.write(root / path, path)
    spec['page_boundary_review'] = {'status':'accepted', 'paper_sha256':binding(root, bundle['paper'])['sha256'],
        'body_start_page':spec['body_start_page'], 'appendix_start_page':spec['appendix_start_page'],
        'reviewer':'boundary-reviewer', 'reviewer_kind':'agent', 'notes':'Reviewed the abstract, body and appendix boundary pages.'}
    write_json(root, bundle['official_format'], spec)
    audit['review']['files'] = [spec['rules_snapshot']]
    for row in audit['requirements']:
        row['source'] = f'format-source.pdf#{row["format_rule"]}'
    write_json(root, bundle['self_audit'], audit)

    argument = root / 'argument.txt'
    argument.write_text('\n'.join(body_lines), encoding='utf-8')
    def evidence(path):
        return {**binding(root, path), 'excerpt': (root / path).read_bytes().decode('utf-8').strip()}

    derive = evidence('argument.txt' if compared else 'derivation.txt')
    boundary = evidence('comparison.csv' if compared else 'boundary.txt')
    dossier = read_json(root, bundle['reasoning_depth'])
    row = dossier['claims'][0]
    row['question'] = question
    for field, content in {'assumptions': assumption, 'derivation': method, 'limitations': claim['limitations'],
                           'comparison': finding}.items():
        row[field] = {'reasoning': content, 'evidence': [derive]}
    row['candidates'] = [{'id': 'B', 'roles': ['baseline', 'rival'] if compared else ['selected', 'baseline'],
                          'reasoning': 'Keep the given values.' if compared else method, 'evidence': [derive]}]
    if compared:
        row['candidates'].append({'id': 'T', 'roles': ['selected'], 'reasoning': method, 'evidence': [derive]})
    for check_name, check in row['checks'].items():
        check.update(reasoning=validation if check_name == 'counterexample' else claim['limitations'],
                     evidence=[boundary], status='performed' if check_name == 'counterexample' else 'not_applicable')
    ref = ({'comparison_id': 'S', 'intervention_definition': study['intervention']['definition']} if compared else
           {'analytic_proof_sha256': protocol_digest(research.execution['analytic_proofs'][0])})
    row['comparison'].update(ref)
    dossier['semantic_review']['claims'][0]['rationale'] = validation
    dossier['semantic_review']['content_sha256'] = reasoning_depth.review_digest(dossier, ledger)
    write_json(root, bundle['reasoning_depth'], dossier)
    paper_hash = binding(root, bundle['paper'])['sha256']
    handoff = {'schema_version': 2, 'units': [dict(ref, claim_id='C1', author='fixture-author',
        question=question, derivation=method, method_choice=method, finding=finding,
        strongest_objection=claim['falsifier'], test_performed=validation, test_result=validation,
        scope=claim['limitations'], disposition='bounded', paper_section='results', paper_page=3,
        paper_excerpt=finding, paper_anchors=[{'role': role, 'page': 3, 'excerpt': excerpt} for role, excerpt in zip(('derivation','mechanism','validation','scope'), (question, assumption, validation, finding))], anchors=[dict(derive, kind='derivation', supports=method),
                                       dict(boundary, kind='validation', supports=validation)])]}
    handoff['review'] = {'reviewer': 'fixture-handoff-reviewer', 'reviewer_kind': 'agent',
        'status': 'accepted', 'content_sha256': research_handoff.digest(handoff),
        'ledger_sha256': abstract_quality.ledger_digest(ledger), 'paper_sha256': paper_hash,
        'units': {'C1': validation}, 'body_bounds': [spec['body_start_page'], spec['appendix_start_page']], 'paper_anchor_reviews': {'C1': {role: {'status': 'accepted', 'supports': role + ': ' + validation} for role in ('derivation','mechanism','validation','scope')}}}
    write_json(root, bundle['research_handoff'], handoff)
    brief = read_json(root, bundle['abstract_brief'])
    user_layout = 'user-layout.txt'
    (root / user_layout).write_text('Synthetic user requests five-sixths page occupancy with a 0.04 tolerance.',
                                    encoding='utf-8')
    brief['length_policy']['source'] = user_layout
    brief['question_summaries'][0].update(method_reason=method, interpretation=claim['limitations'])
    brief['validation_summary'].update(scope=claim['limitations'], finding=validation)
    brief['title_candidates'][0]['text'] = title
    brief['abstract_candidates'][0]['text'] = ' '.join(abstract_lines)
    brief['independent_retelling'] = f'{method} {finding}'
    brief['style_pass'] = binding(root, 'argument.txt')
    brief['quality_review'].update(content_sha256=abstract_quality.digest(brief), paper_sha256=paper_hash,
        ledger_sha256=abstract_quality.ledger_digest(ledger),
        requirements_sha256=abstract_quality.ledger_digest(requirements), question_reviews={'Q1': validation})
    write_json(root, bundle['abstract_brief'], brief)
    layout = read_json(root, bundle['layout_quality'])
    layout['schema_version'] = 3
    layout['body_whitespace'] = {'body_start_page': spec['body_start_page'], 'appendix_start_page': spec['appendix_start_page'], 'policy': {'source': 'fixture run policy', 'threshold_pt': 200}, 'pages': [{'page': 3, 'observation':'Body ends after the figure.', 'reason':'Appendix begins on a separate page.', 'justification':'No further body text remains.', 'disposition':'accepted'}]}
    layout['abstract_measurement']['policy']['source'] = user_layout
    layout['review']['content_sha256'] = layout_quality.review_digest(layout)
    write_json(root, bundle['layout_quality'], layout)
    revision = read_json(root, bundle['revision_review'])
    revision.update(after=binding(root, bundle['paper']), body_pages=[3])
    revision['items'][0].update(after_pages=[3], finding=claim['limitations'], action='State the scope in the paper.')
    revision['review'].update(content_sha256=revision_review.review_digest(revision),
        ledger_sha256=abstract_quality.ledger_digest(ledger), pdf_sha256=paper_hash, viewed_pages=[3],
        item_reviews={'i1': validation})
    write_json(root, bundle['revision_review'], revision)

    figure = {'id': 'F1', 'body_or_gallery': 'body', 'research_question': question,
        'distinct_contribution': 'Shows the matched values.' if compared else 'Shows the equality witness.',
        'dimension': '2D', 'verification': validation, 'source_data': binding(root, 'result.csv'),
        'units': unit, 'palette_id': 'fixture', 'norm': 'linear', 'vmin': min(values) if compared else 0,
        'vmax': max(values), 'center': None, 'missing_encoding': 'hatched', 'encoding_kind': 'sequential'}
    material = {'paper': [bundle['paper']], 'problem': [question_path], 'attachments': attachments,
                'code': support, 'results': result_paths}
    install_audit_dependencies(root, bundle, material=material, figure_rows=[figure],
        extra_sources={'argument.txt': 'run_material', bundle['research_protocol']: 'run_material',
                       user_layout: 'run_material'})
    write_json(root, 'bundle.json', bundle)
    write_json(root, 'writing.json', {'claims': bundle['claim_ledger'], **{
        key: bundle[key] for key in ('results', 'reasoning_depth', 'research_protocol', 'research_execution',
                                     'research_handoff', 'comparison_studies')},
        'verifications': read_json(root, bundle['verification'])['verifications']})
    write_json(root, 'outline.json', {'document_type': 'paper-outline', 'status': 'ready',
        'sections': [{'title': 'Results', 'purpose': question, 'requirement_ids': ['Q1']}],
        'research_review': {'run_root': '.', 'dossier': bundle['reasoning_depth'], 'ledger': bundle['claim_ledger'],
                            'handoff': bundle['research_handoff'], 'writing_manifest': 'writing.json'}})
    return bundle


class FullV5ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def command(self, *args):
        result = subprocess.run([sys.executable, '-B', *args], cwd=REPO, text=True, encoding='utf-8',
                                capture_output=True)
        self.assertFalse(result.stderr, result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_actual_compared_release_passes_through_packets_and_cli(self):
        bundle = build_release(self.root, 'comparison')
        result = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['gates']['research_readiness']['route'], 'comparison')
        self.assertEqual(result['gates']['research_readiness']['run_budget']['prior_attempts'], 1)
        planned = read_json(self.root, 'study.json')
        planned['status'] = 'planned'
        for key in ('baseline_receipt_id', 'candidate_receipt_id', 'review'):
            planned.pop(key)
        write_json(self.root, 'planned-study.json', planned)
        plan = {'claims': bundle['claim_ledger'], 'research_protocol': bundle['research_protocol'],
                'comparison_studies': ['planned-study.json']}
        write_json(self.root, 'plan.json', plan)
        code, solver = self.command('tools/mm.py', 'packet', 'solver', '--run-root', str(self.root),
                                    '--research-plan', 'plan.json', '--output', 'tasks/solver')
        self.assertEqual(code, 0, solver)
        self.assertIn(str(self.root / 'planned-study.json'), solver['inputs'])
        self.assertEqual(solver['formal_context']['kind'], 'research_plan')
        write_json(self.root, 'invalid-protocol.json', {'candidates': []})
        write_json(self.root, 'invalid-plan.json', dict(plan, research_protocol='invalid-protocol.json'))
        code, rejected = self.command('tools/mm.py', 'packet', 'research', '--run-root', str(self.root),
                                      '--research-plan', 'invalid-plan.json', '--output', 'tasks/invalid')
        self.assertEqual(code, 1, rejected)
        self.assertIn('research_plan failed', rejected['error'])
        self.assertFalse((self.root / 'tasks' / 'invalid').exists())
        code, packet = self.command('tools/mm.py', 'packet', 'writer', '--run-root', str(self.root),
                                    '--input', 'outline.json', '--output', 'tasks/writer')
        self.assertEqual(code, 0, packet)
        self.assertIn(str(self.root / 'study.json'), packet['inputs'])
        self.assertIn(str(self.root / 'research-protocol.json'), packet['inputs'])
        for command in (('tools/check_delivery.py',), ('-m', 'tools.check_delivery'),
                        ('tools/quality_gates.py', 'delivery')):
            code, report = self.command(*command, 'bundle.json', '--root', str(self.root))
            self.assertEqual(code, 0, report)
            self.assertTrue(report['passed'])
            self.assertEqual(report['profile'], 'hardened-v5')
        for from_stage, stage, kind, manifest in (
            ('verification', 'writing', 'writing', 'writing.json'),
            ('writing', 'audit', 'audit_ready', 'audit-ready.json'),
            ('audit', 'delivery', 'delivery', 'bundle.json'),
        ):
            state = read_json(self.root, 'state.json')
            write_json(self.root, 'state.json', dict(state, stage=from_stage))
            write_json(self.root, 'gate.json', binding(self.root, manifest, kind=kind))
            code, state = self.command('tools/run_control.py', 'transition', '--root', str(self.root),
                                       '--path', 'state.json', '--next-stage', stage, '--gate', 'gate.json')
            self.assertEqual(code, 0, state)
            self.assertEqual(state['stage'], stage)

    def test_release_uses_the_result_index_reviewed_with_executed_comparison(self):
        bundle = build_release(self.root, 'comparison')
        baseline = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertTrue(baseline['passed'], baseline['errors'])
        other_path = 'replacement-results.json'
        write_json(self.root, other_path, read_json(self.root, bundle['results']))
        bundle['results'] = other_path
        rejected = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertFalse(rejected['passed'])
        self.assertTrue(any('result index' in error for error in rejected['errors']), rejected['errors'])

    def test_detached_output_and_false_display_fail_despite_refreshed_hashes(self):
        from tools.run_control import check_writing

        bundle = build_release(self.root, 'comparison')
        path = bundle['results']
        index = read_json(self.root, path)
        execution = read_json(self.root, bundle['research_execution'])
        manifest = read_json(self.root, 'writing.json')
        self.assertTrue(check_writing(self.root, manifest)['passed'])
        for fault in ('unrelated output', 'false display with the executed output present', 'forged projection'):
            with self.subTest(fault=fault):
                import copy
                changed = copy.deepcopy(index)
                row = changed['results'][0]
                if fault == 'unrelated output':
                    (self.root / 'unrelated.csv').write_text('time,value\n1,999\n2,999\n', encoding='utf-8')
                    row['outputs'] = [binding(self.root, 'unrelated.csv')]
                elif fault == 'false display with the executed output present':
                    row['values']['result']['display'] = '999.0000'
                else:
                    (self.root / 'result.csv').write_text('time,value\n1,999\n2,999\n', encoding='utf-8')
                    row['outputs'][0] = binding(self.root, 'result.csv')
                write_json(self.root, path, changed)
                execution['result_indexes'] = [binding(self.root, path)]
                execution['review']['content_sha256'] = protocol_digest({
                    key: value for key, value in execution.items() if key != 'review'})
                write_json(self.root, bundle['research_execution'], execution)
                result = check_writing(self.root, manifest)
                self.assertFalse(result['passed'], result)
                self.assertIn('lineage', ' '.join(result['errors']))

    def test_delivery_cli_rejects_exhausted_cumulative_run_cap(self):
        bundle = build_release(self.root, 'comparison')
        execution_path = bundle['research_execution']
        execution = read_json(self.root, execution_path)
        usage = read_json(self.root, 'state.json')['budget']['observed_usage']
        prior_seconds = read_json(self.root, usage[0]['path'])['wall_seconds']
        current_seconds = sum(receipt['wall_seconds'] for receipt in execution['receipts'])
        test_research_protocol.bind_run_budget(
            self.root, execution, usage=usage, constraints={'wall_seconds': current_seconds + prior_seconds / 2})
        execution['review']['content_sha256'] = protocol_digest({
            key: value for key, value in execution.items() if key != 'review'})
        write_json(self.root, execution_path, execution)
        code, report = self.command('tools/check_delivery.py', 'bundle.json', '--root', str(self.root))
        self.assertEqual(code, 1, report)
        budget = report['gates']['research_readiness']['run_budget']
        self.assertEqual(budget['status'], 'failed')
        self.assertIn('exceeds run cap', ' '.join(budget['errors']))

    def test_generic_cli_uses_explicit_historical_mode(self):
        build_valid_bundle(self.root)
        for flags, expected in (((), 1), (('--allow-legacy',), 0)):
            code, report = self.command('tools/check_delivery.py', 'bundle.json', '--root', str(self.root), *flags)
            self.assertEqual(code, expected, report)
            self.assertEqual(report['profile'], 'historical-v4')

    def test_release_rejects_a_packet_relabeled_exploratory(self):
        bundle = build_release(self.root, 'analytic')
        provenance = read_json(self.root, bundle['provenance'])
        packet_ref = provenance['self_audit_skill_snapshot_lock']
        path = packet_ref['packet_path']
        write_json(self.root, path, dict(read_json(self.root, path), task_phase='exploratory'))
        packet_ref['packet_sha256'] = binding(self.root, path)['sha256']
        write_json(self.root, bundle['provenance'], provenance)
        result = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertFalse(result['passed'])
        self.assertIn('formal auditor', str(result['gates']['self_audit']['errors']))

    def test_release_requires_pdf_bound_boundary_review(self):
        bundle = build_release(self.root, 'analytic')
        spec = read_json(self.root, bundle['official_format'])
        spec.pop('page_boundary_review', None)
        write_json(self.root, bundle['official_format'], spec)
        result = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertFalse(result['gates']['official_format']['passed'])

    def test_boundary_review_rejects_appendix_relabeled_as_body(self):
        bundle = build_release(self.root, 'analytic')
        spec = read_json(self.root, bundle['official_format'])
        paper = self.root / bundle['paper']
        with fitz.open(paper) as document:
            document[3].insert_text((100, 350), 'Appendix A')
            document.new_page().insert_text((100,100), 'Appendix')
            document.saveIncr()
        spec['appendix_start_page'] = 5
        spec['appendix_markers'] = ['Appendix']
        spec['page_boundary_review'] = {'status':'accepted', 'paper_sha256':binding(self.root,bundle['paper'])['sha256'],
            'body_start_page':3, 'appendix_start_page':5, 'reviewer':'reviewer', 'reviewer_kind':'agent', 'notes':'reviewed'}
        self.assertFalse(quality_gates.check_page_boundary_review(self.root,spec)['passed'])

    def test_actual_analytic_release_passes(self):
        bundle = build_release(self.root, 'analytic')
        result = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['gates']['research_readiness']['route'], 'analytic')
        self.assertFalse(result['gates']['research_handoff']['semantic_truth_certified'])

    def test_each_preexisting_required_field_is_necessary(self):
        bundle = build_release(self.root, 'analytic')
        baseline = quality_gates.check_delivery_bundle(self.root, bundle)
        self.assertTrue(baseline['passed'], baseline['errors'])
        for field in ('requirements', 'assumptions', 'verification', 'results', 'solver', 'official_format',
                      'claim_ledger', 'innovation', 'figure_argument', 'abstract_brief', 'reasoning_depth',
                      'layout_quality', 'comparison_studies', 'revision_review', 'provenance', 'paper'):
            with self.subTest(field=field):
                changed = {key: value for key, value in bundle.items() if key != field}
                result = quality_gates.check_delivery_bundle(self.root, changed)
                self.assertFalse(result['passed'])
                self.assertTrue(any(field in error for error in result['errors']), result['errors'])

    def test_packet_missing_protocol_and_formal_audit_dependency(self):
        for role, field in (('solver', 'research_plan'), ('auditor', 'audit_ready')):
            code, report = self.command('tools/mm.py', 'packet', role, '--run-root', str(self.root),
                                        '--output', f'tasks/{role}', '--task-phase', 'formal')
            self.assertEqual(code, 1, report)
            self.assertIn(field, report['error'])
            self.assertFalse((self.root / 'tasks' / role).exists())

    def test_exploratory_packet_only_uses_draft_output(self):
        code, packet = self.command('tools/mm.py', 'packet', 'writer', '--run-root', str(self.root),
                                    '--output', 'drafts/writer', '--task-phase', 'exploratory')
        self.assertEqual(code, 0, packet)
        self.assertEqual(packet['task_phase'], 'exploratory')
        code, report = self.command('tools/mm.py', 'packet', 'writer', '--run-root', str(self.root),
                                    '--output', 'deliverables', '--task-phase', 'exploratory')
        self.assertEqual(code, 1, report)
        self.assertFalse((self.root / 'deliverables').exists())
