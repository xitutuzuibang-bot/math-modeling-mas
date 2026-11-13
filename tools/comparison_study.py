"""Validate comparison evidence bindings, without certifying scientific truth."""
import hashlib
import math
from pathlib import Path, PureWindowsPath

if __package__:
    from .abstract_quality import ledger_digest
else:
    from abstract_quality import ledger_digest


def review_digest(study):
    """Hash the study content independently of its review record."""
    return ledger_digest({key: value for key, value in study.items() if key != 'review'})


def check_comparison_study(root: Path, study: dict, ledger: dict) -> dict:
    # Cross-study identifiers are checked by research_protocol when used in a
    # frozen contract; standalone historical studies remain supported.
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(message)

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def strings(value, name, nonempty=True):
        valid = (isinstance(value, list) and (bool(value) or not nonempty)
                 and all(text(item) for item in value)
                 and len(set(value)) == len(value))
        require(valid, f'{name} must be a list of distinct nonempty strings')
        return value if valid else []

    def files(value, name, nonempty=False):
        if not isinstance(value, list) or (nonempty and not value):
            errors.append(f'{name} must be a list of file records' + (' and nonempty' if nonempty else ''))
            return
        for record in value:
            if not isinstance(record, dict) or not text(record.get('path')) or not text(record.get('sha256')):
                errors.append(f'{name} has an invalid file record')
                continue
            path = record['path']
            try:
                relative = Path(path)
                winpath = PureWindowsPath(path)
                if relative.is_absolute() or winpath.is_absolute() or winpath.drive or '..' in relative.parts or '..' in winpath.parts:
                    raise ValueError('path must stay inside root')
                base = Path(root).resolve()
                candidate = base / relative
                # Windows sandbox may deny strict final-path resolution even for
                # readable files. Reject links and junctions before resolving.
                current = base
                for part in relative.parts:
                    current = current / part
                    if current.is_symlink() or (hasattr(current, 'is_junction') and current.is_junction()):
                        raise ValueError('links in evidence paths are not allowed')
                target = candidate.resolve()
                if not target.is_relative_to(base) or not target.is_file():
                    raise ValueError('path must identify a regular file inside root')
                actual = hashlib.sha256(target.read_bytes()).hexdigest()
                require(record['sha256'] == actual, f'{name}: hash mismatch for {path}')
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f'{name}: invalid file {path}: {exc}')

    def configuration(value, name):
        valid = isinstance(value, dict)
        if valid:
            for key, item in value.items():
                if not text(key) or not (item is None or isinstance(item, (str, bool, int, float))):
                    valid = False
                    break
                if isinstance(item, float) and not math.isfinite(item):
                    valid = False
                    break
        require(valid, f'{name} must be a flat JSON scalar dictionary with finite numbers')
        return value if valid else None

    def same(a, b):
        if isinstance(a, bool) or isinstance(b, bool):
            return type(a) is type(b) and a == b
        return a == b

    try:
        if not isinstance(study, dict) or not isinstance(ledger, dict):
            raise ValueError('study and ledger must be objects')
        require(type(study.get('schema_version')) is int and study['schema_version'] == 1, 'schema_version must be 1')
        require(study.get('status') == 'completed', 'status must be completed')
        kind = study.get('study_type')
        require(kind in ('single_factor', 'joint_intervention', 'observational', 'not_applicable'), 'invalid study_type')
        require(text(study.get('author')), 'author is required')
        claims = strings(study.get('claim_ids'), 'claim_ids')
        questions = strings(study.get('question_ids'), 'question_ids')
        rows = ledger.get('claims')
        if not isinstance(rows, list):
            raise ValueError('ledger claims must be a list')
        indexed = {}
        for row in rows:
            if not isinstance(row, dict) or not text(row.get('claim_id')) or row['claim_id'] in indexed:
                raise ValueError('ledger claims must have unique claim_id values')
            indexed[row['claim_id']] = row
        mapped_questions = set()
        for claim in claims:
            if claim not in indexed:
                errors.append(f'unknown claim: {claim}')
                continue
            ids = strings(indexed[claim].get('requirement_ids'), f'{claim} requirement_ids')
            mapped_questions.update(ids)
        require(set(questions) == mapped_questions, 'question_ids must match claim requirement_ids')

        review = study.get('review')
        if not isinstance(review, dict):
            review = {}
        require(review.get('status') == 'passed', 'review status must be passed')
        require(text(review.get('reviewer')) and text(study.get('author'))
                and review['reviewer'].strip() != study['author'].strip(), 'independent reviewer is required')
        require(text(review.get('notes')), 'review notes are required')
        require(review.get('content_sha256') == review_digest(study), 'review content digest mismatch')
        require(review.get('ledger_sha256') == ledger_digest(ledger), 'review ledger digest mismatch')

        # Opt-in audit binds declared runs, not the unknown search space.
        if 'solver_branch_audit' in study:
            audit = study['solver_branch_audit']
            if not isinstance(audit, dict):
                raise ValueError('solver_branch_audit must be an object')
            require(kind != 'not_applicable', 'branch audit requires an actual study')
            for field in ('candidate_id', 'objective', 'limitation'):
                require(text(audit.get(field)), f'branch audit {field} is required')
            if 'candidate_id' in study:
                require(audit.get('candidate_id') == study.get('candidate_id'), 'branch candidate must match study candidate')
            direction = audit.get('direction')
            require(direction in ('min', 'max'), 'invalid branch objective direction')
            def number(value):
                return type(value) in (int, float) and math.isfinite(value)
            tolerance = audit.get('tolerance')
            valid_tolerance = number(tolerance) and tolerance >= 0
            require(valid_tolerance, 'branch tolerance must be finite and nonnegative')
            declared = strings(audit.get('declared_branch_ids'), 'declared branch ids')
            scope = audit.get('reporting_scope')
            require(scope in ('bounded', 'declared_branches_checked'), 'invalid branch reporting scope')
            files(audit.get('evidence'), 'branch audit evidence', nonempty=True)
            runs = audit.get('runs')
            if not isinstance(runs, list) or not runs:
                errors.append('branch runs must be a nonempty list')
                runs = []
            indexed_runs, successful, failed = {}, [], []
            for run in runs:
                if not isinstance(run, dict):
                    errors.append('invalid branch run')
                    continue
                rid, bid, success = run.get('run_id'), run.get('branch_id'), run.get('success')
                if not text(rid) or rid in indexed_runs:
                    errors.append('branch run ids must be unique nonempty strings')
                else:
                    indexed_runs[rid] = run
                require(text(bid) and bid in declared, 'run branch must be declared')
                require(type(success) is bool, 'run success must be boolean')
                value = run.get('objective')
                require((value is None and success is False) or number(value), 'run objective must be finite when available')
                if success is True and number(value):
                    successful.append(run)
                elif success is False and number(value):
                    failed.append(run)
            selected_id = audit.get('selected_run_id')
            selected = indexed_runs.get(selected_id) if text(selected_id) else None
            require(selected in successful if selected is not None else False, 'selected run must exist and succeed with finite objective')
            if selected is not None and selected in successful and direction in ('min', 'max') and valid_tolerance:
                sign = 1 if direction == 'min' else -1
                chosen = sign * selected['objective']
                require(all(chosen <= sign * r['objective'] + tolerance for r in successful), 'selected run is not best within tolerance')
                if scope == 'declared_branches_checked':
                    require(all(r.get('objective') is not None for r in runs if isinstance(r, dict) and r.get('success') is False), 'failed runs with unknown objective require bounded scope')
                    require(set(declared) <= {r['branch_id'] for r in successful}, 'declared branches lack successful runs')
                    require(all(sign * r['objective'] >= chosen - tolerance for r in failed), 'unresolved better failed objective')
                if 'previous_objective' in audit:
                    previous = audit['previous_objective']
                    require(number(previous), 'previous objective must be finite')
                    if number(previous) and sign * previous - chosen > tolerance:
                        followup = audit.get('followup')
                        require(isinstance(followup, dict) and followup.get('status') in ('reassessed', 'restricted')
                                and text(followup.get('explanation')), 'improvement requires reassessed or restricted comparison followup')
            elif 'previous_objective' in audit:
                require(number(audit['previous_objective']), 'previous objective must be finite')
            followup = audit.get('followup')
            require(isinstance(followup, dict) and followup.get('status') in ('reassessed', 'restricted', 'pending', 'unchanged')
                    and text(followup.get('explanation')), 'branch followup status and explanation required')

        # Optional, explicitly declared estimator comparison. The enclosing review
        # digest and existing file validator bind the entire extension.
        if 'estimator_disagreement' in study:
            ext = study['estimator_disagreement']
            if not isinstance(ext, dict):
                raise ValueError('estimator_disagreement must be an object')
            require(kind != 'not_applicable', 'estimator disagreement requires an actual study')
            estimators = ext.get('estimators')
            fields = ('identity', 'estimand', 'unit', 'observation_set', 'mask',
                      'preprocessing_weighting', 'calibration', 'objective',
                      'nuisance_parameters', 'aggregation')
            valid_pair = isinstance(estimators, list) and len(estimators) == 2 and all(isinstance(e, dict) for e in estimators)
            require(valid_pair, 'two estimator records required')
            def finite_number(value):
                return type(value) in (int, float) and math.isfinite(value)
            if valid_pair:
                for index, estimator in enumerate(estimators):
                    for field in fields:
                        require(text(estimator.get(field)), f'estimator {index + 1} {field} is required')
                    require(finite_number(estimator.get('estimate')), f'estimator {index + 1} estimate must be finite numeric')
                require(estimators[0].get('identity') != estimators[1].get('identity'), 'estimator identities must differ')
                require(estimators[0].get('unit') == estimators[1].get('unit'), 'estimator units must match for a difference')
            difference, tolerance = ext.get('difference'), ext.get('tolerance')
            valid_numbers = (valid_pair and all(finite_number(e.get('estimate')) for e in estimators)
                             and finite_number(difference) and finite_number(tolerance) and tolerance >= 0)
            require(valid_numbers, 'difference and nonnegative tolerance must be finite numeric')
            if valid_numbers:
                require(abs((estimators[1]['estimate'] - estimators[0]['estimate']) - difference) <= tolerance,
                        'difference must equal second estimate minus first within tolerance')
            for field in ('comparison_basis', 'limitations', 'conclusion_scope'):
                require(text(ext.get(field)), f'estimator disagreement {field} is required')
            interpretation = ext.get('interpretation')
            require(interpretation in ('descriptive', 'absolute_accuracy'), 'invalid disagreement interpretation')
            ident = ext.get('identifiability')
            require(ident in ('identified', 'unresolved', 'nonidentifiable'), 'invalid identifiability')
            scope = ext.get('simulation_scope')
            require(scope in ('model_internal_closure', 'model_mismatch', 'external_validation'), 'invalid simulation scope')
            files(ext.get('evidence'), 'disagreement evidence', nonempty=True)
            explanations = ext.get('explanations')
            if not isinstance(explanations, list) or not explanations:
                errors.append('competing explanations required')
                explanations = []
            for explanation in explanations:
                if not isinstance(explanation, dict):
                    errors.append('invalid competing explanation')
                    continue
                require(text(explanation.get('explanation')), 'explanation text required')
                require(explanation.get('status') in ('supported', 'rejected', 'unresolved'), 'invalid explanation status')
                files(explanation.get('evidence'), 'explanation evidence', nonempty=True)
            reference = ext.get('external_reference')
            if reference is not None:
                if not isinstance(reference, dict):
                    errors.append('external reference must be an object or null')
                else:
                    files(reference.get('evidence'), 'external reference evidence', nonempty=True)
                    require(type(reference.get('compatible_contract')) is bool, 'reference compatible_contract must be boolean')
                    require(text(reference.get('basis')), 'reference compatibility basis required')
            if scope == 'external_validation':
                require(isinstance(reference, dict) and reference.get('compatible_contract') is True,
                        'external validation requires a compatible bound external reference')
            if interpretation == 'absolute_accuracy':
                require(scope == 'external_validation', 'absolute accuracy requires external validation')
                require(ident == 'identified', 'absolute accuracy requires identified estimand')
                require(all(isinstance(e, dict) and e.get('status') != 'unresolved' for e in explanations) and bool(explanations),
                        'absolute accuracy cannot leave explanations unresolved')
                require(isinstance(reference, dict) and reference.get('compatible_contract') is True,
                        'absolute accuracy requires compatible external reference')
                if valid_pair:
                    require(all(estimators[0].get(k) == estimators[1].get(k) for k in ('estimand', 'unit', 'observation_set', 'mask', 'calibration')),
                            'absolute accuracy requires compatible estimator observation, estimand and calibration contracts')
        if kind == 'not_applicable':
            require(text(study.get('reason')), 'not_applicable requires a reason')
        elif kind in ('single_factor', 'joint_intervention', 'observational'):
            for field in ('hypothesis', 'competing_explanation', 'comparison_basis', 'falsifier', 'observed_result', 'supported_interpretation'):
                require(text(study.get(field)), f'{field} is required')
            observable = study.get('observable')
            for field in ('definition', 'unit', 'decision_rule'):
                require(isinstance(observable, dict) and text(observable.get(field)), f'observable {field} is required')
            baseline = study.get('baseline') if isinstance(study.get('baseline'), dict) else {}
            intervention = study.get('intervention') if isinstance(study.get('intervention'), dict) else {}
            require(text(baseline.get('definition')), 'baseline definition is required')
            files(baseline.get('inputs'), 'baseline inputs')
            files(baseline.get('code'), 'baseline code')
            files(study.get('evidence'), 'evidence', nonempty=True)
            before = configuration(baseline.get('configuration'), 'baseline configuration')
            after = configuration(intervention.get('configuration'), 'intervention configuration')
            changed = strings(intervention.get('changed_factors'), 'changed_factors', nonempty=False)
            fixed = strings(intervention.get('fixed_factors'), 'fixed_factors', nonempty=False)
            if before is not None and after is not None:
                differences = {key for key in before.keys() | after.keys()
                               if key not in before or key not in after or not same(before[key], after[key])}
                require(differences == set(changed), 'configuration differences must equal changed_factors')
                require(all(key in before and key in after and same(before[key], after[key]) for key in fixed), 'fixed_factors must exist and agree')
            if kind == 'single_factor':
                require(len(changed) == 1, 'single_factor requires exactly one changed factor')
            if kind == 'joint_intervention':
                require(len(changed) >= 2, 'joint_intervention requires at least two changed factors')
            strings(study.get('unresolved_confounders'), 'unresolved_confounders', nonempty=kind == 'joint_intervention')
    except (TypeError, ValueError, OverflowError, OSError, RecursionError) as exc:
        errors.append(f'invalid comparison study: {exc}')
    return {'passed': not errors, 'errors': errors, 'semantic_truth_certified': False,
            'estimator_disagreement_checked': not errors and isinstance(study, dict) and 'estimator_disagreement' in study,
            'solver_branch_audit_checked': not errors and isinstance(study, dict) and 'solver_branch_audit' in study}


def check_execution_binding(root, study, protocol, receipts):
    """Bind a strategy comparison to two independently validated executions."""
    if __package__:
        from .experiment_runner import validate_receipt
    else:
        from experiment_runner import validate_receipt
    errors = []
    try:
        if 'baseline_value' in study or 'candidate_value' in study:
            raise ValueError('comparison must reference receipt metrics, not duplicate values')
        index = {r['id']: r for r in receipts}
        if len(index) != len(receipts): raise ValueError('duplicate receipt ID')
        ids = [study['baseline_receipt_id'], study['candidate_receipt_id']]
        if len(set(ids)) != 2 or study['baseline_id'] == study['candidate_id']:
            raise ValueError('distinct candidate executions required')
        for rid, cid, part in zip(ids, (study['baseline_id'], study['candidate_id']), ('baseline', 'intervention')):
            receipt = index[rid]
            if receipt['candidate_id'] != cid or receipt['configuration'] != study[part]['configuration']:
                raise ValueError('receipt candidate or configuration mismatch')
            result = validate_receipt(root, receipt, protocol)
            if not result['passed']: raise ValueError('invalid receipt: ' + '; '.join(result['errors']))
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(str(exc))
    return {'passed': not errors, 'errors': errors, 'semantic_truth_certified': False}
