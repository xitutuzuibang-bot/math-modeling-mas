"""Run bounded synthetic cases and bind actual independent review records."""

import argparse
from collections import defaultdict
from copy import deepcopy
import csv
from datetime import datetime
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))

from tools.abstract_quality import ledger_digest
from tools.comparison_study import review_digest
from tools.experiment_runner import run_candidate, validate_receipt
from tools.research_protocol import check_protocol, check_readiness, protocol_digest
from tools.result_lineage import lineage_digest

FORECAST = 'periodic-forecast'
ALLOCATION = 'deterministic-allocation'
ANALYTIC = 'analytic-exchange'
CLAIM = {'claim_id': 'C1', 'requirement_id': 'Q1'}
AUTHOR = 'public research benchmark implementer'
AUTHOR_TASK = 'task-7-public-research-cases'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write('\n')


def ref(root, name):
    return {'path': name, 'sha256': sha256((root / name).read_bytes()).hexdigest()}


def rows(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def save_rows(path, data):
    with path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fixture(name):
    return 'fixtures/' + name


def copy_fixtures(root, names):
    (root / 'fixtures').mkdir()
    for name in names:
        shutil.copyfile(HERE / fixture(name), root / fixture(name))


def candidate(name, change, rationale, baseline=None):
    return {'id': name, 'baseline_id': baseline, 'change': change, 'rationale': rationale,
            'comparison_id': 'S1' if baseline else None}


def base_protocol(root, case, contract, caps, candidates, evidence, evaluation, description):
    mechanism, prediction, failure, implication = description
    return {'schema_version': 1, 'scope': {'author': AUTHOR, 'case': case},
            'hypotheses': [{'id': 'H1', 'question_id': CLAIM['requirement_id'],
                            'claim_ids': [CLAIM['claim_id']], 'candidate_ids': [c['id'] for c in candidates],
                            'observation_evidence': [ref(root, name) for name in evidence],
                            'mechanism': mechanism, 'falsifiable_prediction': prediction,
                            'failure_condition': failure, 'decision_implication': implication}],
            'candidates': candidates,
            'evaluation': {'evaluation_set': ref(root, evaluation), 'row_keys': ['id'],
                           'window': contract['window'], 'units': contract['unit'],
                           'metric': contract['metric'], 'direction': contract['direction'],
                           'aggregation': contract['aggregation'], 'postprocessing': 'None',
                           'environment': f'Python {sys.version.split()[0]} standard library'},
            'budget': {'wall_seconds': caps['wall_seconds_per_protocol'], 'max_candidates': contract['max_candidates'],
                       'cpu_seconds': caps['wall_seconds_per_protocol'], 'memory_mb': 128, 'concurrency': 1,
                       'stop_rule': 'One serial pass through the frozen plan. Stop on an unexpected validation failure.'}}


def ledger(case):
    claim = {'claim_id': CLAIM['claim_id'], 'requirement_ids': [CLAIM['requirement_id']], 'critical': True}
    if case == ANALYTIC:
        claim.update(evidence_kind='analytic', assumption_ids=['positive-constant-rates', 'closed-system',
                                                               'nonnegative-initial-amounts'], status='passed')
    return {'claims': [claim]}


def configured(root, protocol, evaluation, source, script, commands):
    protocol['evaluation'].update(
        inputs=[ref(root, source), ref(root, evaluation)], code=[ref(root, script)],
        candidate_configs={name: {'method': method} for name, (method, _) in commands.items()},
        candidate_argv={name: [sys.executable, '-B', script, method, source, evaluation, output]
                        for name, (method, output) in commands.items()})


def declared_causal_times(root, source, evaluation, features):
    origins = {row['id']: row for row in rows(root / evaluation)}
    return [{'feature_available_at': row['available_at'],
             'prediction_at': origins[row['id']]['prediction_at'],
             'label_start': origins[row['id']]['label_start']}
            for row in rows(root / source) if row['feature'] in features]


def prepare_comparison(root, case, contract, caps):
    if case == FORECAST:
        source, evaluation, script = map(fixture, ('forecast-features.csv', 'forecast-evaluation.csv', 'forecast.py'))
        candidates = [candidate('baseline', 'Use lag 1.', 'Persistence is the reference.'),
                      candidate('challenger', 'Use lag 3.', 'The fixture has period three.', 'baseline')]
        description = ('An approximately repeating three-step signal.', 'Lag 3 may reduce absolute error.',
                       'The challenger does not strictly improve the frozen mean.', contract['decision_rule'])
        methods = ('lag1', 'lag3')
        evaluation_notes = {'constraints': 'One finite forecast per origin; use available observations only.',
                            'information_availability': 'Both lags are known at prediction time. Late decoys and labels are unavailable to the prediction rule.',
                            'data_split': 'Six fixed chronological one-step origins; previous observed labels may become lag features.',
                            'parameter_selection': 'Fixed lags and decision threshold; no fitting on the six rows.',
                            'initial_final_conditions': 'Both rules start with the same three historical observations.'}
    else:
        source, evaluation, script = map(fixture, ('allocation-items.csv', 'allocation-evaluation.csv', 'allocate.py'))
        candidates = [candidate('baseline', 'Enumerate all subsets.', 'Exact for the small fixtures.'),
                      candidate('challenger', 'Greedy initialization followed by strict one-item exchanges.',
                                'A local-search alternative with explicit initialization and improvement stages.', 'baseline')]
        description = ('Capacity couples item selections and creates possible exchange traps.',
                       'The exchange rule may lose to exact enumeration.',
                       'The exchange rule matches the exact total on both fixtures.', contract['decision_rule'])
        methods = ('exact', 'exchange')
        evaluation_notes = {'constraints': 'Each item can be selected once; selected weight must fit capacity.',
                            'information_availability': 'Both methods receive all item weights and rewards.',
                            'data_split': 'Two fixed independent deterministic instances.',
                            'parameter_selection': 'No tuning. Strict reward-increasing swaps with deterministic ties.',
                            'initial_final_conditions': 'Same capacities and item lists. Return feasible subsets.'}
    copy_fixtures(root, [Path(path).name for path in (source, evaluation, script)])
    protocol = base_protocol(root, case, contract, caps, candidates, [source], evaluation, description)
    protocol['evaluation'].update(evaluation_notes)
    configured(root, protocol, evaluation, source, script,
               {c['id']: (method, f"outputs/{c['id']}.csv") for c, method in zip(candidates, methods)})
    if case == FORECAST:
        protocol['evaluation']['causal_times'] = declared_causal_times(root, source, evaluation, {'lag1', 'lag3'})
    study = {'schema_version': 1, 'study_id': 'S1', 'candidate_id': 'challenger', 'baseline_id': 'baseline',
             'status': 'planned', 'study_type': 'single_factor', 'claim_ids': [CLAIM['claim_id']],
             'question_ids': [CLAIM['requirement_id']], 'author': AUTHOR,
             'hypothesis': description[1], 'falsifier': description[2],
             'competing_explanation': 'A different evaluation set or constraint could change the comparison.',
             'comparison_basis': f'Same frozen rows, inputs, feasibility constraints and {contract["aggregation"]} aggregation.',
             'baseline': {'definition': candidates[0]['change'], 'inputs': protocol['evaluation']['inputs'],
                          'code': protocol['evaluation']['code'], 'configuration': {'method': methods[0]}},
             'intervention': {'definition': candidates[1]['change'], 'configuration': {'method': methods[1]},
                              'changed_factors': ['method'], 'fixed_factors': []},
             'observable': {'definition': contract['metric'], 'unit': contract['unit'],
                            'decision_rule': contract['decision_rule']},
             'unresolved_confounders': []}
    save(root / 'research-protocol.json', protocol)
    save(root / 'planned-study.json', study)
    result = check_protocol(root, protocol, ledger(case), [study])
    save(root / 'preflight.json', result)
    require(result['passed'], result['errors'])


def prepare_analytic(root, contract, caps):
    scope = fixture('exchange-scope.md')
    copy_fixtures(root, ['exchange-scope.md', 'exchange-proof.md', 'exchange-boundary.md', 'exchange-witnesses.csv'])
    description = ('Mass conservation and a first-order scalar flux equation.',
                   'Total amount is conserved; flux decays at rate a+b and amounts stay nonnegative.',
                   'An algebraic inconsistency or a counterexample inside the stated domain.',
                   contract['decision_rule'])
    protocol = base_protocol(root, ANALYTIC, contract, caps,
                             [candidate('derivation', 'Derive the closed-form flux.', 'Exact linear equations.')],
                             [scope], fixture('exchange-witnesses.csv'), description)
    protocol['evaluation'].update(constraints='Positive constant rates and nonnegative initial amounts.',
                                  information_availability='The equations and domain are given.',
                                  data_split='Analytical argument with fixed equality and boundary witnesses.',
                                  parameter_selection='Rates are symbolic on the stated domain.',
                                  initial_final_conditions='Closed system, nonnegative initial amounts and t >= 0.')
    exception = {'kind': 'analytic', 'applicability': 'analytical_only', 'strategy_optimality_claimed': False,
                 'reason': 'The question asks for a derivation about a specified equation on a restricted domain.',
                 'evidence': [ref(root, scope)]}
    protocol['scope']['comparison_exception'] = exception
    save(root / 'scope-draft.json', protocol)
    save(root / 'scope-review-request.json',
         {'author_task_id': AUTHOR_TASK, 'content_sha256': protocol_digest(exception),
          'ledger_sha256': protocol_digest(ledger(ANALYTIC)),
          'evidence': [ref(root, fixture(name)) for name in
                       ('exchange-scope.md', 'exchange-proof.md', 'exchange-boundary.md')],
          'review_fields': ['reviewer', 'reviewer_task_id', 'author_task_id', 'scope', 'basis',
                            'content_sha256', 'ledger_sha256']})


def prepare(root):
    caps = read(HERE / 'expected-contracts.json')
    root.mkdir(parents=True)
    save(root / 'expected-contracts.json', caps)
    for case, contract in caps['cases'].items():
        target = root / case
        target.mkdir()
        save(target / 'claims.json', ledger(case))
        save(target / 'state.before.json', {'budget': {'user_constraints': {
            'wall_seconds': caps['wall_seconds_per_case']}, 'observed_usage': []}})
        if case == ANALYTIC:
            prepare_analytic(target, contract, caps)
        else:
            prepare_comparison(target, case, contract, caps)
    return {'scope_review_request': str(root / ANALYTIC / 'scope-review-request.json')}


def receipt_output(receipt):
    return receipt['outputs'][0]['path']


def run_attempt(root, protocol, cid, purpose, started, case_cap):
    argv = protocol['evaluation']['candidate_argv'][cid]
    output = argv[-1]
    require(time.monotonic() - started + protocol['budget']['wall_seconds'] < case_cap,
            'insufficient case wall budget to launch a new attempt')
    require(not (root / output).exists(), f'output already exists: {output}')
    (root / output).parent.mkdir(parents=True, exist_ok=True)
    receipt = run_candidate(root, protocol, cid, argv, output)
    file = f"evidence/receipts/{receipt['id']}.json"
    save(root / file, receipt)
    validation = validate_receipt(root, receipt, protocol)
    save(root / f'evidence/attempts/{purpose}.json', {
        'purpose': purpose, 'receipt': ref(root, file), 'validation': validation})
    return receipt, ref(root, file), validation


def rejects(result, expected):
    require(not result['passed'] and any(expected in error for error in result['errors']),
            f'expected rejection containing {expected!r}: {result}')
    return result


def forecast_diagnostics(root, protocol, ledger_data, receipts, started, cap, expected):
    source = fixture('forecast-features.csv')
    evaluation = fixture('forecast-evaluation.csv')
    script = fixture('forecast.py')
    original = rows(root / source)
    origins = {row['id']: row for row in rows(root / evaluation)}
    changed = deepcopy(original)
    for row in changed:
        if row['feature'] == 'late' and row['available_at'] > origins[row['id']]['prediction_at']:
            row['value'] = str(int(row['value']) + 100)
    changed_keys = [[before['id'], before['feature']] for before, after in zip(original, changed)
                    if before['value'] != after['value']]
    causal_scope = {'changed_count': len(changed_keys), 'changed_feature_keys': changed_keys,
                    'perturbation': 'Add 100 to each tested late decoy.', 'tested_origins': list(origins)}
    if not changed_keys:
        causal_scope['status'] = 'not_applicable'
        save(root / 'causal-perturbation.json', causal_scope)
        raise ValueError('the required causal test is not applicable because no decoys changed')

    altered_source = 'diagnostics/altered-features.csv'
    (root / altered_source).parent.mkdir()
    save_rows(root / altered_source, changed)
    variants = {}
    rerun = deepcopy(protocol)
    configured(root, rerun, evaluation, altered_source, script,
               {'baseline': ('lag1', 'outputs/rerun-baseline.csv'),
                'challenger': ('lag3', 'outputs/rerun-challenger.csv')})
    variants['rerun'] = rerun
    for tag, feature_source in [('leaky-original', source), ('leaky-altered', altered_source),
                                ('batch', source), ('stale', 'diagnostics/stale-features.csv')]:
        variant = deepcopy(protocol)
        variant['candidates'] = [candidate('diagnostic', tag, 'Fault injection outside the comparison.')]
        variant['hypotheses'][0]['candidate_ids'] = ['diagnostic']
        if tag == 'stale':
            shutil.copyfile(root / source, root / feature_source)
        method = 'leaky-control' if tag.startswith('leaky') else 'lag3' if tag == 'stale' else 'batch'
        configured(root, variant, evaluation, feature_source, script,
                   {'diagnostic': (method, f'outputs/{tag}.csv')})
        if method == 'leaky-control':
            variant['evaluation']['causal_times'] = declared_causal_times(root, feature_source, evaluation, {'late'})
        variants[tag] = variant
    for tag, variant in variants.items():
        save(root / f'diagnostics/protocol-{tag}.json', variant)

    faults = {}
    history = []
    scopes = {'eligible_inputs': ('eligible_lag1', 'eligible_lag3'), 'predictions': ('prediction',),
              'decisions': ('flag',)}

    def changes(before, after):
        a = {row['id']: row for row in rows(root / receipt_output(before))}
        b = {row['id']: row for row in rows(root / receipt_output(after))}
        require(a.keys() == b.keys() == origins.keys(), 'perturbation output keys differ')
        return {name: [key for key in a if any(a[key][column] != b[key][column] for column in columns)]
                for name, columns in scopes.items()}

    causal_scope['matched_runs'] = {}
    for receipt in receipts:
        cid = receipt['candidate_id']
        replay, record, validation = run_attempt(root, rerun, cid, f'rerun-{cid}', started, cap)
        history.append(record)
        require(validation['passed'], validation['errors'])
        differences = changes(receipt, replay)
        require(not any(differences.values()), f'future-only perturbation changed {cid}: {differences}')
        causal_scope['matched_runs'][cid] = {'original_receipt_id': receipt['id'],
                                             'perturbed_receipt_id': replay['id'], 'changed_rows': differences}

    leaky = []
    for tag in ('leaky-original', 'leaky-altered'):
        diagnostic, record, validation = run_attempt(root, variants[tag], 'diagnostic', tag, started, cap)
        history.append(record)
        require(diagnostic['exit_status'] == 0, 'leaky control did not produce output')
        leaky.append(diagnostic)
        faults[tag] = rejects(validation, expected['future-feature'])
    differences = changes(*leaky)
    require(bool(differences['predictions']) and bool(differences['decisions']),
            'the leaky positive control did not change predictions and decisions')
    causal_scope['positive_control'] = {'receipt_ids': [receipt['id'] for receipt in leaky],
                                        'changed_rows': differences}
    causal_scope['status'] = 'passed'
    save(root / 'causal-perturbation.json', causal_scope)

    for tag, column in [('wrong-unit', 'unit'), ('wrong-window', 'window')]:
        broken_output = f'diagnostics/{tag}.csv'
        original_rows = rows(root / receipt_output(receipts[0]))
        original_rows[0][column] = 'incorrect'
        save_rows(root / broken_output, original_rows)
        faulty_receipt = dict(receipts[0], outputs=[ref(root, broken_output)])
        save(root / f'diagnostics/{tag}-receipt.json', faulty_receipt)
        faults[tag] = rejects(validate_receipt(root, faulty_receipt, protocol), expected[tag])

    with (root / 'diagnostics/stale-features.csv').open('a', encoding='utf-8') as stream:
        stream.write('\n')
    try:
        run_attempt(root, variants['stale'], 'diagnostic', 'stale', started, cap)
    except ValueError as exc:
        faults['stale-input'] = rejects({'passed': False, 'errors': [str(exc)]}, expected['stale-input'])
    else:
        raise ValueError('stale input unexpectedly launched')

    batch_protocol = variants['batch']
    batch, record, validation = run_attempt(root, batch_protocol, 'diagnostic', 'batch', started, cap)
    history.append(record)
    require(validation['passed'], validation['errors'])
    batch_claim = {'schema_version': 1, 'protocol_sha256': protocol_digest(batch_protocol), 'closure': 'ready',
                   'receipts': [batch], 'study_sha256': {},
                   'candidate_outcomes': [{'candidate_id': 'diagnostic', 'status': 'retained',
                                           'receipt_ids': [batch['id']], 'resource_cost': batch['wall_seconds']}]}
    save(root / 'diagnostics/batch-claim.json', batch_claim)
    faults['unregistered-batch'] = {
        'low_level_validation': validation, 'batch_outputs': batch['outputs'] + [ref(root, 'outputs/batch.lag1.csv')],
        'readiness': rejects(check_readiness(root, batch_protocol, batch_claim, ledger_data, []),
                             expected['unregistered-batch'])}
    return faults, history


def verify_forecast(root, receipts):
    evaluation = rows(root / fixture('forecast-evaluation.csv'))
    features = {(row['id'], row['feature']): int(row['value'])
                for row in rows(root / fixture('forecast-features.csv'))}
    results = {}
    for receipt in receipts:
        method = receipt['configuration']['method']
        output = {row['id']: row for row in rows(root / receipt_output(receipt))}
        errors = []
        for row in evaluation:
            prediction = features[row['id'], method]
            observed = output[row['id']]
            error = abs(prediction - int(row['actual']))
            require((int(observed['prediction']), int(observed['absolute_error']), int(observed['flag']))
                    == (prediction, error, int(prediction >= 10)), f'forecast arithmetic differs: {row["id"]}')
            errors.append(error)
        mean = math.fsum(errors) / len(errors)
        require(mean == receipt['metrics']['absolute_error'], 'independent mean differs from receipt')
        results[receipt['candidate_id']] = {'row_errors': errors, 'mean_absolute_error': mean}
    return results


def verify_allocation(root, receipts):
    instances = defaultdict(dict)
    for row in rows(root / fixture('allocation-items.csv')):
        instances[row['id']][row['item']] = (int(row['weight']), int(row['reward']))
    capacities = {row['id']: int(row['capacity']) for row in rows(root / fixture('allocation-evaluation.csv'))}
    optimum = {}
    for key, capacity in capacities.items():
        best = [0] * (capacity + 1)
        for weight, reward in instances[key].values():
            for remaining in range(capacity, weight - 1, -1):
                best[remaining] = max(best[remaining], best[remaining - weight] + reward)
        optimum[key] = best[-1]
    results = {}
    for receipt in receipts:
        cid = receipt['candidate_id']
        results[cid] = {}
        for row in rows(root / receipt_output(receipt)):
            key = row['id']
            selection = row['selection'].split('|') if row['selection'] else []
            weights_rewards = [instances[key][item] for item in selection]
            weight = sum(pair[0] for pair in weights_rewards)
            reward = sum(pair[1] for pair in weights_rewards)
            require(len(set(selection)) == len(selection) and weight <= capacities[key]
                    and (weight, reward) == (int(row['weight']), int(row['reward'])), f'invalid selection: {key}')
            require(cid != 'baseline' or reward == optimum[key], f'enumeration disagrees with recurrence: {key}')
            results[cid][key] = {'selection': selection, 'weight': weight, 'reward': reward}
        require(sum(row['reward'] for row in results[cid].values()) == receipt['metrics']['reward'],
                'independent reward sum differs from receipt')
    results['capacity_recurrence_optimum'] = optimum
    return results


def verify_analytic(root):
    witnesses = {}
    for row in rows(root / fixture('exchange-witnesses.csv')):
        a, b, initial_a, initial_b = (int(row[key]) for key in ('a', 'b', 'initial_a', 'initial_b'))
        total, rate = initial_a + initial_b, a + b
        flux = a * initial_a - b * initial_b
        da, db = -flux, flux
        if rate:
            equilibrium_a, equilibrium_b = Fraction(b * total, rate), Fraction(a * total, rate)
            require((da, db) == (-rate * (initial_a - equilibrium_a), -rate * (initial_b - equilibrium_b))
                    and equilibrium_a + equilibrium_b == total, f'inconsistent derivative at {row["id"]}')
        require(da + db == 0 and a * da - b * db == -rate * flux, f'inconsistent flux at {row["id"]}')
        witnesses[row['id']] = {'initial_total': total, 'decay_rate': rate, 'initial_flux': flux,
                                'initial_derivatives': [da, db]}
    require(witnesses['equilibrium']['initial_derivatives'] == [0, 0], 'equilibrium witness differs')
    require(witnesses['one-zero']['initial_derivatives'] == [2, -2], 'one-zero witness differs')
    require(witnesses['both-zero']['decay_rate'] == 0
            and witnesses['both-zero']['initial_derivatives'] == [0, 0], 'zero-rates witness differs')
    require(witnesses['negative-rate']['initial_derivatives'][1] < 0, 'boundary witness differs')
    return witnesses


def freeze_analytic(root, scope_review):
    protocol = read(root / 'scope-draft.json')
    ledger_data = read(root / 'claims.json')
    raw_review = scope_review.read_bytes()
    require(json.loads(raw_review.decode('utf-8-sig'))['author_task_id'] == AUTHOR_TASK,
            'scope review must name the actual author task')
    with (root / 'scope-review.json').open('xb') as stream:
        stream.write(raw_review)
    protocol['scope']['comparison_exception']['review_ref'] = ref(root, 'scope-review.json')
    preflight = check_protocol(root, protocol, ledger_data, [])
    save(root / 'preflight.json', preflight)
    require(preflight['passed'], preflight['errors'])
    save(root / 'research-protocol.json', protocol)


def outcome(receipt, status):
    return {'candidate_id': receipt['candidate_id'], 'status': status, 'receipt_ids': [receipt['id']],
            'resource_cost': receipt['wall_seconds'],
            'transitions': [{'from': 'planned', 'to': 'run'}, {'from': 'run', 'to': status}]}


def execute_comparison(root, case, contract, cap, started, protocol, ledger_data):
    current = []
    receipts = []
    study = read(root / 'planned-study.json')
    for candidate_id in ('baseline', 'challenger'):
        receipt, record, validation = run_attempt(root, protocol, candidate_id, candidate_id, started, cap)
        require(validation['passed'], validation['errors'])
        receipts.append(receipt)
        current.append(record)
    baseline, challenger = receipts
    metric = contract['metric']
    baseline_value = baseline['metrics'][metric]
    challenger_value = challenger['metrics'][metric]
    if contract['direction'] == 'min':
        improved = challenger_value < baseline_value
    else:
        improved = challenger_value > baseline_value
    selected = 'challenger' if improved else 'baseline'
    observed = f'{contract["aggregation"]} {metric}: {baseline_value:g} for the baseline and {challenger_value:g} for the challenger.'
    interpretation = ('The challenger strictly improved the frozen objective.' if improved
                      else 'The challenger did not improve the frozen objective. Retain the baseline.')
    if case == FORECAST:
        numbers = verify_forecast(root, receipts)
        faults, history = forecast_diagnostics(root, protocol, ledger_data, receipts, started, cap, contract['faults'])
        boundary = 'These six synthetic origins and the tested future-only perturbation.'
    else:
        numbers = verify_allocation(root, receipts)
        faults, history = {}, []
        boundary = 'These two synthetic item sets and this specific exchange rule.'

    evidence = [ref(root, receipt_output(receipt)) for receipt in receipts]
    result = {**CLAIM, 'status': 'passed', 'outputs': evidence, 'output_lineage': {
        receipt_output(receipt): {'kind': 'receipt', 'receipt_id': receipt['id']}
        for receipt in receipts}}
    save(root / 'result-index.json', {'results': [result]})
    study.update(status='completed', evidence=evidence,
                 result_claim_ids=[{**CLAIM, 'lineage_sha256': lineage_digest(result)}],
                 baseline_receipt_id=baseline['id'], candidate_receipt_id=challenger['id'],
                 observed_result=observed, supported_interpretation=f'{interpretation} Scope: {boundary}')
    save(root / 'study.pending.json', study)
    save(root / 'measurements.json', {'checks': numbers, 'observed_result': observed, 'selected': selected,
                                     'interpretation': interpretation, 'scope': boundary})
    baseline_status = 'run' if improved else 'retained'
    baseline_outcome = outcome(baseline, baseline_status)
    if baseline_status == 'run':
        baseline_outcome['transitions'].pop()
    challenger_outcome = outcome(challenger, 'retained' if improved else 'rejected')
    if not improved:
        challenger_outcome['failure_followup'] = {
            'decision': 'stop', 'stop_reason': f'{interpretation} No additional candidate was preregistered.',
            'remaining_risk': boundary, 'diagnostic_evidence': [ref(root, 'measurements.json')],
            'budget_evidence': [ref(root, 'state.before.json'), *current]}
    execution = {'candidate_outcomes': [baseline_outcome, challenger_outcome], 'receipts': receipts,
                 'study_sha256': {'S1': protocol_digest(study)}, 'result_indexes': [ref(root, 'result-index.json')]}
    return execution, [study], current, history, faults


def execute_analytic(root, started):
    witness_checks = verify_analytic(root)
    save(root / 'measurements.json', {'checks': witness_checks, 'statistical_interval': 'not_applicable',
                                     'scope': 'Exact witness arithmetic under the stated linear equations.'})
    proof = {'claim_id': CLAIM['claim_id'], 'status': 'completed', 'conclusion_kind': 'restricted_derivation',
             'domain': 'Real amounts, positive constant rates and t >= 0.',
             'assumptions': 'Closed system with nonnegative initial amounts.',
             'assumption_ids': ledger(ANALYTIC)['claims'][0]['assumption_ids'],
             'boundary_or_counterexample': 'Equilibrium gives zero flux. Both-zero rates require a separate case. A negative rate can produce a negative amount.',
             'restricted_conclusion': 'For the stated closed linear model, total amount is conserved, amounts stay nonnegative, and signed net flux satisfies J(t)=J(0) exp(-(a+b)t).',
             'proof_evidence': [ref(root, fixture('exchange-proof.md'))],
             'boundary_evidence': [ref(root, fixture('exchange-boundary.md')), ref(root, 'measurements.json')]}
    execution = {'receipts': [], 'study_sha256': {}, 'analytic_proofs': [proof], 'candidate_outcomes': [
        {'candidate_id': 'derivation', 'status': 'proof_completed', 'receipt_ids': [],
         'resource_cost': time.monotonic() - started, 'transitions': [{'from': 'planned', 'to': 'proof_completed'}]}]}
    return execution, [], [], [], {}


def review_request(root, case):
    names = ['research-protocol.json', 'claims.json', 'preflight.json', 'research-execution.pending.json',
             'state.pending.json', 'attempt-inventory.json', 'measurements.json', 'faults.before-review.json']
    if case != ANALYTIC:
        names.extend(['planned-study.json', 'study.pending.json', 'result-index.json'])
    if case == FORECAST:
        names.append('causal-perturbation.json')
    if case == ANALYTIC:
        names.extend(['scope-review.json', fixture('exchange-proof.md'), fixture('exchange-boundary.md')])
    return {'case': case, 'author_task_id': AUTHOR_TASK, 'evidence': [ref(root, name) for name in names]}


def execute(root, scope_review):
    caps = read(root / 'expected-contracts.json')
    freeze_analytic(root / ANALYTIC, scope_review)
    save(root / 'execution-started.json', {'caps': caps['wall_seconds_per_case'], 'started_at': datetime.now().astimezone().isoformat()})
    for case, contract in caps['cases'].items():
        started = time.monotonic()
        target = root / case
        protocol = read(target / 'research-protocol.json')
        ledger_data = read(target / 'claims.json')
        state = read(target / 'state.before.json')
        cap = state['budget']['user_constraints']['wall_seconds']
        require(cap == caps['wall_seconds_per_case'], f'run cap differs from frozen contract for {case}')
        save(target / 'state.json', state)
        if case == ANALYTIC:
            execution, studies, current, history, faults = execute_analytic(target, started)
        else:
            execution, studies, current, history, faults = execute_comparison(
                target, case, contract, cap, started, protocol, ledger_data)
        execution.update(schema_version=1, protocol_sha256=protocol_digest(protocol), closure='ready')
        state['budget']['observed_usage'] = history
        timings = [read(target / record['path'])['wall_seconds'] for record in current + history]
        elapsed = time.monotonic() - started
        require(elapsed <= cap and math.fsum(timings) <= cap, f'wall budget exceeded for {case}')
        save(target / 'attempt-inventory.json',
             {'current': current, 'other_protocols': history, 'receipt_wall_seconds': math.fsum(timings),
              'execution_stage_wall_seconds': elapsed, 'case_cap_seconds': cap})
        save(target / 'state.pending.json', state)
        save(target / 'research-execution.pending.json', execution)
        save(target / 'faults.before-review.json', faults)
        checked = check_readiness(target, protocol, execution, ledger_data, studies)
        require(not checked['passed'], f'{case}: unsigned execution unexpectedly ready')
        save(target / 'readiness.before-review.json', checked)
        save(target / 'execution-review-request.json', review_request(target, case))
    return {'execution_review_requests': [str(root / case / 'execution-review-request.json')
                                         for case in caps['cases']]}


def apply_review(root, case, approval):
    request = review_request(root, case)
    require(request == read(root / 'execution-review-request.json')
            and approval['request_sha256'] == protocol_digest(request),
            f'{case}: approval does not bind the staged evidence')
    identity = {key: approval[key] for key in ('reviewer', 'reviewer_task_id', 'author_task_id')}
    require(identity['author_task_id'] == AUTHOR_TASK and identity['reviewer'] != AUTHOR
            and identity['reviewer_task_id'] != AUTHOR_TASK
            and all(isinstance(value, str) and value.strip() for value in identity.values()),
            f'{case}: actual independent reviewer required')
    ledger_data = read(root / 'claims.json')
    execution = read(root / 'research-execution.pending.json')
    state = read(root / 'state.pending.json')
    budget = state['budget']
    require(approval['history_complete'] is True, f'{case}: complete budget review required')
    budget['review'] = {**identity, 'status': 'passed', 'notes': approval['budget_notes'],
                        'history_complete': True, 'content_sha256': protocol_digest(budget)}
    execution['budget_history_sha256'] = protocol_digest(budget)
    studies = []
    if case != ANALYTIC:
        study = read(root / 'study.pending.json')
        study['review'] = {**identity, 'status': 'passed', 'notes': approval['study_notes'],
                           'content_sha256': review_digest(study), 'ledger_sha256': ledger_digest(ledger_data)}
        studies.append(study)
        execution['study_sha256'] = {'S1': protocol_digest(study)}
    review = {**identity, 'status': 'passed', 'notes': approval['execution_notes'],
              'content_sha256': protocol_digest(execution)}
    if case == ANALYTIC:
        review['proof_claims'] = approval['proof_claims']
    execution['review'] = review
    return ledger_data, execution, state, studies


def finalize(root, approvals):
    caps = read(root / 'expected-contracts.json')
    summary = {}
    for case, contract in caps['cases'].items():
        target = root / case
        protocol = read(target / 'research-protocol.json')
        ledger_data, execution, state, studies = apply_review(target, case, approvals[case])
        save(target / 'approval.json', approvals[case])
        save(target / 'state.reviewed.json', state)
        staged_state = target / 'state.next.json'
        save(staged_state, state)
        staged_state.replace(target / 'state.json')
        if studies:
            save(target / 'comparison-study.json', studies[0])
        save(target / 'research-execution.json', execution)
        ready = check_readiness(target, protocol, execution, ledger_data, studies)
        save(target / 'readiness.json', ready)
        require(ready['passed'] and ready['closure'] == 'ready' and not ready['semantic_truth_certified'], ready)

        faults = read(target / 'faults.before-review.json')
        if case == ALLOCATION:
            fake = deepcopy(execution)
            fake['candidate_outcomes'][0].update(status='run', transitions=[{'from': 'planned', 'to': 'run'}])
            save(target / 'diagnostics/fake-ready.json', fake)
            faults['fake-ready'] = rejects(check_readiness(target, protocol, fake, ledger_data, studies),
                                           contract['faults']['fake-ready'])
        if case == ANALYTIC:
            fake = dict(execution, analytic_proofs=[])
            save(target / 'diagnostics/missing-proof.json', fake)
            faults['missing-proof'] = rejects(check_readiness(target, protocol, fake, ledger_data, studies),
                                             contract['faults']['missing-proof'])
        save(target / 'faults.json', faults)
        measurements = read(target / 'measurements.json')
        summary[case] = {'structure': ready, 'numerical_checks': measurements['checks'],
                         'comparison': {key: measurements[key] for key in ('selected', 'observed_result', 'interpretation')
                                        if key in measurements},
                         'faults': faults, 'tested_scope': measurements['scope'],
                         'budget': read(target / 'attempt-inventory.json'),
                         'unverified': ['Generalization outside the fixed synthetic domain and fixtures.',
                                        'CPU and peak memory measurements.',
                                        'Scientific truth beyond the stated proof or executed checks.']}
        if case == FORECAST:
            summary[case]['causal_perturbation'] = read(target / 'causal-perturbation.json')
        if case == ANALYTIC:
            summary[case]['statistical_interval'] = measurements['statistical_interval']
    save(root / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare_parser = commands.add_parser('prepare', help='freeze the comparison plans and request scope review')
    prepare_parser.add_argument('--output', type=Path, required=True)
    execute_parser = commands.add_parser('execute', help='run the frozen cases and request evidence review')
    execute_parser.add_argument('--output', type=Path, required=True)
    execute_parser.add_argument('--scope-review', type=Path, required=True)
    finalize_parser = commands.add_parser('finalize', help='bind independent review and check readiness')
    finalize_parser.add_argument('--output', type=Path, required=True)
    finalize_parser.add_argument('--review', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    if root.is_relative_to(REPO):
        parser.error('runtime files require an output directory outside the repository')
    try:
        if args.command == 'prepare':
            result = prepare(root)
        elif args.command == 'execute':
            result = execute(root, args.scope_review)
        else:
            result = finalize(root, read(args.review))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
