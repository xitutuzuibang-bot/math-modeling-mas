"""Frozen research contracts and evidence readiness; no scientific truth certification."""
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath

if __package__:
    from .comparison_study import check_comparison_study
else:
    from comparison_study import check_comparison_study


def protocol_digest(protocol: dict) -> str:
    data = json.dumps(protocol, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def _analytical_only(protocol):
    exception = protocol.get('scope', {}).get('comparison_exception')
    return isinstance(exception, dict) and exception.get('applicability') == 'analytical_only'


def check_protocol(root: Path, protocol: dict, ledger: dict, studies: list[dict]) -> dict:
    errors, warnings = [], []
    def require(ok, message):
        if not ok:
            errors.append(message)
    def text(x):
        return isinstance(x, str) and bool(x.strip())
    def ids(rows, field, label):
        result = {}
        if not isinstance(rows, list):
            errors.append(f'{label} must be a list')
            return result
        for row in rows:
            if not isinstance(row, dict) or not text(row.get(field)) or row[field] in result:
                errors.append(f'{label} has missing or duplicate {field}')
            else:
                result[row[field]] = row
        return result
    def strings(x, label):
        if not isinstance(x, list) or not x or any(not text(v) for v in x) or len(set(x)) != len(x):
            errors.append(f'{label} must contain distinct nonempty IDs')
            return []
        return x
    def files(records, label):
        if not isinstance(records, list) or not records:
            errors.append(f'{label} requires evidence files')
            return
        for record in records:
            if not isinstance(record, dict) or not text(record.get('path')) or not text(record.get('sha256')):
                errors.append(f'{label} invalid file record')
                continue
            name = record['path']
            try:
                rel, win = Path(name), PureWindowsPath(name)
                if rel.is_absolute() or win.is_absolute() or win.drive or '..' in rel.parts or '..' in win.parts:
                    raise ValueError('path escapes root')
                base = Path(root).resolve()
                target = base
                for part in rel.parts:
                    target = target / part
                    if target.is_symlink() or (hasattr(target, 'is_junction') and target.is_junction()):
                        raise ValueError('links are not allowed')
                target = target.resolve()
                if not target.is_relative_to(base) or not target.is_file():
                    raise ValueError('not a regular file inside root')
                require(hashlib.sha256(target.read_bytes()).hexdigest() == record['sha256'], f'{label} hash mismatch: {name}')
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f'{label} invalid path: {exc}')
    try:
        if not isinstance(protocol, dict) or not isinstance(ledger, dict):
            raise ValueError('protocol and ledger must be objects')
        protocol_digest(protocol)
        require(protocol.get('schema_version') == 1, 'protocol schema_version must be 1')
        require(set(protocol) == {'schema_version', 'scope', 'hypotheses', 'candidates', 'evaluation', 'budget'}, 'protocol fields must contain only frozen contract')
        scope = protocol.get('scope')
        require(isinstance(scope, dict) and text(scope.get('author')), 'scope author required')
        author = scope.get('author', '') if isinstance(scope, dict) else ''
        claims = ids(ledger.get('claims'), 'claim_id', 'ledger claims')
        candidates = ids(protocol.get('candidates'), 'id', 'candidates')
        hypotheses = ids(protocol.get('hypotheses'), 'id', 'hypotheses')
        indexed_studies = ids(studies, 'study_id', 'studies')
        covered = set()
        for hid, hypothesis in hypotheses.items():
            for field in ('question_id', 'mechanism', 'falsifiable_prediction', 'failure_condition', 'decision_implication'):
                require(text(hypothesis.get(field)), f'{hid}: {field} required')
            files(hypothesis.get('observation_evidence'), f'{hid} observation_evidence')
            for claim in strings(hypothesis.get('claim_ids'), f'{hid} claim_ids'):
                require(claim in claims, f'{hid}: unknown claim {claim}')
                if claim in claims:
                    require(hypothesis.get('question_id') in claims[claim].get('requirement_ids', []), f'{hid}: question/claim mismatch')
                    covered.add(claim)
            for cid in strings(hypothesis.get('candidate_ids'), f'{hid} candidate_ids'):
                require(cid in candidates, f'{hid}: unknown candidate {cid}')
        require({key for key, row in claims.items() if row.get('critical') is True} <= covered, 'missing critical claim coverage')
        require(bool(candidates), 'at least one candidate required')
        baselines = {key for key, value in candidates.items() if value.get('baseline_id') is None}
        require(bool(baselines), 'baseline required')
        challengers = set(candidates) - baselines
        analytical_only = _analytical_only(protocol)
        if analytical_only:
            exception = scope['comparison_exception']
            require(exception.get('kind') == 'analytic' and not challengers and not indexed_studies,
                    'analytical-only scope cannot contain a comparison')
            require(exception.get('strategy_optimality_claimed') is False,
                    'analytical-only scope cannot claim strategy optimality')
            require(all(claim.get('evidence_kind') == 'analytic' for claim in claims.values()),
                    'analytical-only scope requires all ledger claims to be analytic')
        for cid, candidate in candidates.items():
            require(set(candidate) == {'id', 'baseline_id', 'change', 'rationale', 'comparison_id'}, f'{cid}: candidate definition fields invalid')
            require(text(candidate.get('change')) and text(candidate.get('rationale')), f'{cid}: change and rationale required')
            base, sid = candidate.get('baseline_id'), candidate.get('comparison_id')
            if base is not None:
                require(base in baselines, f'{cid}: unknown baseline')
                require(sid in indexed_studies, f'{cid}: comparison not found')
                if sid in indexed_studies:
                    study = indexed_studies[sid]
                    require(study.get('candidate_id') == cid and study.get('baseline_id') == base, f'{cid}: study candidate/baseline mismatch')
                    expected_claims = {claim for h in hypotheses.values() if cid in h.get('candidate_ids', []) for claim in h.get('claim_ids', [])}
                    require(set(study.get('claim_ids', [])) == expected_claims and bool(expected_claims), f'{cid}: study claim mapping mismatch')
            else:
                require(sid is None, f'{cid}: baseline cannot reference comparison')
        for sid, study in indexed_studies.items():
            cid = study.get('candidate_id')
            require(cid in challengers and candidates[cid].get('comparison_id') == sid if cid in candidates else False, f'{sid}: unreferenced study')
        evaluation = protocol.get('evaluation')
        if not isinstance(evaluation, dict):
            evaluation = {}
        files([evaluation.get('evaluation_set')], 'evaluation_set')
        strings(evaluation.get('row_keys'), 'row_keys')
        require(text(evaluation.get('window')) or isinstance(evaluation.get('window'), dict), 'evaluation window required')
        for field in ('units', 'metric', 'direction', 'aggregation', 'constraints', 'information_availability', 'data_split', 'parameter_selection', 'initial_final_conditions', 'postprocessing', 'environment'):
            require(text(evaluation.get(field)), f'evaluation {field} required')
        budget = protocol.get('budget')
        if not isinstance(budget, dict):
            budget = {}
        for field in ('cpu_seconds', 'wall_seconds', 'max_candidates', 'concurrency', 'memory_mb'):
            value = budget.get(field)
            require(type(value) in (int, float) and math.isfinite(value) and value > 0, f'budget {field} must be positive finite number')
        require(text(budget.get('stop_rule')), 'budget stop_rule required')
        require(type(budget.get('max_candidates')) in (int, float) and budget['max_candidates'] >= len(candidates), 'candidate budget exceeded')
        if not challengers:
            exception = scope.get('comparison_exception') if isinstance(scope, dict) else None
            if not isinstance(exception, dict):
                exception = {}
            require(exception.get('kind') in ('analytic', 'no_alternative', 'budget'), 'reviewed challenger exception required')
            require(text(exception.get('reason')), 'exception reason required')
            files(exception.get('evidence'), 'exception evidence')
            reference = exception.get('review_ref')
            before = len(errors)
            files([reference], 'exception review reference')
            if before == len(errors):
                try:
                    review = json.loads((Path(root) / reference['path']).read_text(encoding='utf-8-sig'))
                    if not isinstance(review, dict):
                        raise ValueError('exception review must be an object')
                    require(text(review.get('reviewer')) and review['reviewer'].strip() != author.strip(), 'exception independent reviewer required')
                    require(text(review.get('reviewer_task_id')) and text(review.get('author_task_id')) and review['reviewer_task_id'].strip() != review['author_task_id'].strip(), 'distinct review task required')
                    require(text(review.get('scope')) and text(review.get('basis')), 'exception review scope and basis required')
                    require(review.get('content_sha256') == protocol_digest({k: v for k, v in exception.items() if k != 'review_ref'}), 'exception review digest mismatch')
                    require(review.get('ledger_sha256') == protocol_digest(ledger), 'exception ledger digest mismatch')
                except (ValueError, TypeError, OSError, KeyError):
                    errors.append('invalid exception review record')
            if not analytical_only:
                warnings.append('This exception limits closure to exploratory.')
        warnings.append('Candidate action differences and review independence require human assessment.')
    except (TypeError, ValueError, OverflowError, OSError, RecursionError, KeyError, AttributeError) as exc:
        errors.append(f'invalid protocol: {exc}')
    return {'passed': not errors, 'errors': errors, 'warnings': warnings, 'closure': 'blocked' if errors else 'exploratory', 'semantic_truth_certified': False}


def check_readiness(root: Path, protocol: dict, execution: dict, ledger: dict, studies: list[dict]) -> dict:
    result = check_protocol(root, protocol, ledger, studies)
    errors, warnings = result['errors'], result['warnings']
    def require(ok, message):
        if not ok:
            errors.append(message)
    def text(x):
        return isinstance(x, str) and bool(x.strip())
    def check_files(records, name, *, nonempty=False):
        if not isinstance(records, list) or not records:
            errors.append(f'{name}: evidence required')
            return
        for rec in records:
            try:
                path = rec['path']; rel = Path(path); win = PureWindowsPath(path); base = Path(root).resolve()
                if rel.is_absolute() or win.is_absolute() or win.drive or '..' in rel.parts or '..' in win.parts:
                    raise ValueError('path escapes root')
                target = base
                for part in rel.parts:
                    target /= part
                    if target.is_symlink() or (hasattr(target, 'is_junction') and target.is_junction()):
                        raise ValueError('link')
                target = target.resolve()
                if (not target.is_relative_to(base) or not target.is_file() or (nonempty and not target.stat().st_size)
                        or hashlib.sha256(target.read_bytes()).hexdigest() != rec['sha256']):
                    raise ValueError('missing or stale')
            except (TypeError, KeyError, OSError, ValueError, RuntimeError):
                errors.append(f'{name}: invalid evidence')
    closure, route = 'blocked', None
    try:
        if not isinstance(execution, dict):
            raise ValueError('execution must be an object')
        require(execution.get('schema_version') == 1, 'execution schema_version must be 1')
        digest = protocol_digest(protocol)
        require(execution.get('protocol_sha256') == digest, 'protocol digest mismatch')
        closure = execution.get('closure')
        analytic_ready = closure == 'ready' and _analytical_only(protocol)
        candidates = {x['id']: x for x in protocol.get('candidates', []) if isinstance(x, dict) and 'id' in x}
        outcomes = execution.get('candidate_outcomes')
        if not isinstance(outcomes, list):
            outcomes = []; errors.append('candidate_outcomes must be a list')
        outcome_ids = [x.get('candidate_id') for x in outcomes if isinstance(x, dict)]
        require(len(outcome_ids) == len(outcomes) and len(set(outcome_ids)) == len(outcome_ids) and set(outcome_ids) == set(candidates), 'candidate outcomes must match candidates uniquely')
        receipts = execution.get('receipts')
        if not isinstance(receipts, list):
            receipts = []; errors.append('receipts must be a list')
        index = {}
        for rec in receipts:
            if not isinstance(rec, dict) or not text(rec.get('id')) or rec['id'] in index:
                errors.append('invalid or duplicate receipt'); continue
            index[rec['id']] = rec
            require(rec.get('candidate_id') in candidates, 'receipt candidate unknown')
            require(rec.get('protocol_sha256') == digest, 'receipt protocol mismatch')
            require(type(rec.get('exit_status')) is int or rec.get('timed_out') is True or rec.get('launch_failed') is True, 'receipt exit_status required')
        study_index = {s['study_id']: s for s in studies if isinstance(s, dict) and 'study_id' in s}
        claims = {row['claim_id']: row for row in ledger.get('claims', [])}
        critical = {key for key, row in claims.items() if row.get('critical') is True}
        hashes = execution.get('study_sha256')
        if not isinstance(hashes, dict):
            hashes = {}; errors.append('study_sha256 must be an object')
        require(set(hashes) == set(study_index), 'study hashes must match studies')
        for sid, study in study_index.items():
            require(hashes.get(sid) == protocol_digest(study), f'{sid}: study hash mismatch')
        result_rows = {}
        result_indexes = execution.get('result_indexes', [])
        if study_index:
            check_files(result_indexes, 'result indexes')
        elif not isinstance(result_indexes, list):
            errors.append('result_indexes must be a list')
            result_indexes = []
        for record in result_indexes if isinstance(result_indexes, list) else []:
            before = len(errors)
            check_files([record], 'result index')
            if len(errors) != before:
                continue
            try:
                data = json.loads((Path(root) / record['path']).read_text(encoding='utf-8-sig'))
                rows = data['results']
                if not isinstance(rows, list): raise ValueError('results must be a list')
                for row in rows:
                    key = (row['claim_id'], row['requirement_id'])
                    if not all(text(x) for x in key) or key in result_rows:
                        raise ValueError('duplicate or invalid result key')
                    result_rows[key] = row
                    claim = next((c for c in ledger.get('claims', []) if c.get('claim_id') == key[0]), None)
                    require(claim is not None and key[1] in claim.get('requirement_ids', []), 'result claim/requirement mismatch')
                    require(row.get('status') == 'passed', 'result must have passed status')
                    check_files(row.get('outputs'), 'result outputs')
            except (KeyError, TypeError, ValueError, OSError) as exc:
                errors.append(f'invalid result index: {exc}')
        for sid, study in study_index.items():
            refs = study.get('result_claim_ids')
            if not isinstance(refs, list) or not refs:
                errors.append(f'{sid}: result references required')
                continue
            seen = set()
            for ref in refs:
                if not isinstance(ref, dict):
                    errors.append(f'{sid}: invalid result reference'); continue
                key = (ref.get('claim_id'), ref.get('requirement_id'))
                require(all(text(x) for x in key) and key not in seen and key in result_rows, f'{sid}: unresolved or duplicate result reference')
                seen.add(key)
            require({key[0] for key in seen} == set(study.get('claim_ids', [])), f'{sid}: result claims must match study claims')
        if __package__:
            from .experiment_runner import validate_receipt
            from .comparison_study import check_execution_binding
        else:
            from experiment_runner import validate_receipt
            from comparison_study import check_execution_binding
        def successful(rid):
            return rid in index and validate_receipt(root, index[rid], protocol)['passed']
        retained_studies = set()
        outcomes_by_candidate = {outcome['candidate_id']: outcome for outcome in outcomes if isinstance(outcome, dict)}
        for outcome in outcomes:
            if not isinstance(outcome, dict):
                continue
            cid = outcome.get('candidate_id'); status = outcome.get('status')
            require(status in ('planned', 'run', 'retained', 'rejected', 'deferred')
                    or (analytic_ready and status == 'proof_completed'), f'{cid}: invalid status')
            rids = outcome.get('receipt_ids')
            if not isinstance(rids, list) or any(not text(x) for x in rids) or len(set(rids)) != len(rids):
                errors.append(f'{cid}: invalid receipt_ids'); rids = []
            require(all(r in index and index[r].get('candidate_id') == cid for r in rids), f'{cid}: unknown or mismatched receipt')
            cost = outcome.get('resource_cost')
            require(type(cost) in (int, float) and math.isfinite(cost) and cost >= 0, f'{cid}: resource cost invalid')
            transitions = outcome.get('transitions', [])
            allowed = {('planned', 'run'), ('planned', 'deferred'), ('run', 'retained'), ('run', 'rejected'), ('run', 'deferred')}
            if analytic_ready:
                allowed.add(('planned', 'proof_completed'))
            require(isinstance(transitions, list) and all(isinstance(t, dict) and (t.get('from'), t.get('to')) in allowed for t in transitions), f'{cid}: invalid transition')
            if isinstance(transitions, list) and transitions and all(isinstance(t, dict) for t in transitions):
                require(transitions[0].get('from') == 'planned' and all(transitions[i-1].get('to') == transitions[i].get('from') for i in range(1, len(transitions))) and transitions[-1].get('to') == status, f'{cid}: transition chain mismatch')
            if status == 'run':
                require(any(successful(r) for r in rids), f'{cid}: successful run receipt required')
            if status == 'retained':
                require(any(successful(r) for r in rids), f'{cid}: successful receipt required')
                candidate = candidates.get(cid, {}); sid = candidate.get('comparison_id')
                require(sid in study_index, f'{cid}: completed comparison required')
                if sid in study_index:
                    require(study_index[sid].get('study_type') in ('single_factor', 'joint_intervention'), f'{sid}: retained candidate requires an actual intervention comparison')
                    retained_studies.add(sid)
            if status in ('rejected', 'deferred'):
                followup = outcome.get('failure_followup')
                if not isinstance(followup, dict): followup = {}
                diagnostic = followup.get('diagnostic_evidence')
                alternative = followup.get('alternative_receipt_id')
                stop = text(followup.get('stop_reason')) and text(followup.get('remaining_risk')) and followup.get('decision') == 'stop'
                if diagnostic and alternative in index and index[alternative].get('candidate_id') != cid and any(r in index and index[r].get('exit_status') != 0 for r in rids):
                    check_files(diagnostic, f'{cid} diagnostic')
                elif stop:
                    check_files(followup.get('budget_evidence'), f'{cid} budget evidence')
                else:
                    errors.append(f'{cid}: failure requires diagnosis and alternative or explicit stop')
        covered = set()
        for sid in study_index if closure == 'ready' else retained_studies:
            study = study_index[sid]
            before = len(errors)
            require(study.get('study_type') != 'not_applicable', f'{sid}: an actual comparison is required')
            checked = check_comparison_study(root, study, ledger)
            errors.extend(f'{sid}: {error}' for error in checked['errors'])
            for role in ('candidate', 'baseline'):
                outcome = outcomes_by_candidate.get(study.get(f'{role}_id'), {})
                require(study.get(f'{role}_receipt_id') in outcome.get('receipt_ids', []),
                        f'{sid}: {role} receipt must belong to its candidate outcome')
            binding = check_execution_binding(root, study, protocol, receipts)
            errors.extend(f'{sid}: {error}' for error in binding['errors'])
            if len(errors) == before:
                covered.update(study['claim_ids'])

        require(closure in ('ready', 'exploratory', 'blocked'), 'invalid closure')
        review = execution.get('review') if isinstance(execution.get('review'), dict) else {}
        if closure in ('ready', 'exploratory'):
            author = protocol.get('scope', {}).get('author')
            require(review.get('status') == 'passed' and text(review.get('reviewer')) and review['reviewer'].strip() != str(author).strip() and text(review.get('notes')), 'execution independent review required')
            require(text(review.get('reviewer_task_id')) and text(review.get('author_task_id')) and review['reviewer_task_id'].strip() != review['author_task_id'].strip(), 'execution distinct review task required')
            require(review.get('content_sha256') == protocol_digest({k: v for k, v in execution.items() if k != 'review'}), 'execution review digest mismatch')
            require(all(o.get('status') != 'planned' for o in outcomes if isinstance(o, dict)), 'unfinished candidate')
        if analytic_ready:
            route = 'analytic'
            require(not receipts and not study_index, 'analytical-only closure requires no comparison studies or candidate receipts')
            require(all(o.get('status') == 'proof_completed' and o.get('receipt_ids') == []
                        for o in outcomes_by_candidate.values()), 'analytical-only outcomes must record completed proof')
            proofs = execution.get('analytic_proofs')
            if not isinstance(proofs, list):
                raise ValueError('analytic_proofs must be a list')
            proof_ids = set()
            for proof in proofs:
                key = proof['claim_id']
                if key not in claims or key in proof_ids:
                    raise ValueError('analytic_proofs must identify distinct ledger claims')
                proof_ids.add(key)
                require(proof.get('status') == 'completed' and claims[key].get('status') == 'passed',
                        f'{key}: completed analytic proof and passed ledger claim required')
                for field in ('domain', 'assumptions', 'boundary_or_counterexample', 'restricted_conclusion'):
                    require(text(proof.get(field)), f'{key}: analytic proof {field} required')
                assumptions = proof.get('assumption_ids')
                require(isinstance(assumptions, list) and bool(assumptions) and all(text(x) for x in assumptions)
                        and len(set(assumptions)) == len(assumptions)
                        and set(assumptions) == set(claims[key].get('assumption_ids', [])),
                        f'{key}: analytic proof must bind ledger assumptions')
                require(proof.get('conclusion_kind') == 'restricted_derivation',
                        f'{key}: analytic proof requires a restricted derivation conclusion')
                check_files(proof.get('proof_evidence'), f'{key} analytic proof', nonempty=True)
                check_files(proof.get('boundary_evidence'), f'{key} analytic boundary', nonempty=True)
            require(bool(critical) and critical <= proof_ids, 'analytic proof missing critical claim coverage')
            reviewed = review.get('proof_claims')
            require(isinstance(reviewed, dict) and reviewed.keys() == proof_ids and all(text(x) for x in reviewed.values()),
                    'independent review must explicitly cover each analytic proof')
            warnings.append('Analytic proof coverage and evidence hashes do not certify mathematical validity.')
        elif closure == 'ready':
            route = 'comparison'
            wall = [receipt.get('wall_seconds') for receipt in index.values()]
            if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in wall):
                errors.append('cumulative wall accounting requires each receipt duration')
            else:
                require(math.fsum(wall) <= protocol['budget']['wall_seconds'],
                        'cumulative wall budget exceeded, including failed pilots and reruns')
            require(any(c.get('baseline_id') is not None for c in candidates.values()), 'exception cannot claim ready')
            for base_id, base in candidates.items():
                if base.get('baseline_id') is None:
                    base_outcome = next((o for o in outcomes if isinstance(o, dict) and o.get('candidate_id') == base_id), {})
                    require(base_outcome.get('status') in ('run', 'retained') and any(successful(r) for r in base_outcome.get('receipt_ids', [])), f'{base_id}: successful baseline receipt required')
            require(any(o.get('status') == 'retained' for o in outcomes if isinstance(o, dict)), 'retained candidate required')
            for key in sorted(critical - covered):
                errors.append(f'{key}: comparison coverage missing for critical claim')
        if closure == 'blocked': errors.append('execution closure is blocked')
    except (TypeError, ValueError, OverflowError, OSError, RecursionError, KeyError, AttributeError) as exc:
        errors.append(f'invalid execution: {exc}')
    result.update(passed=not errors, closure='blocked' if errors else closure, route=None if errors else route)
    return result


def validated_analytic_proofs(root, ledger, studies, analytic_context):
    """Recheck raw protocol and execution before a consumer can use proof coverage."""
    if analytic_context is None:
        return {}
    if studies != []:
        raise ValueError('analytic context requires an explicit empty comparison study list')
    protocol, execution = analytic_context
    result = check_readiness(root, protocol, execution, ledger, studies)
    if not result['passed'] or result['closure'] != 'ready' or result['route'] != 'analytic':
        raise ValueError('validated analytical-only closure required: ' + '; '.join(result['errors']))
    return {proof['claim_id']: proof for proof in execution['analytic_proofs']}


def binds_files(anchors, evidence):
    return {(record['path'], record['sha256']) for record in evidence} <= {
        (anchor['path'], anchor['sha256']) for anchor in anchors}
