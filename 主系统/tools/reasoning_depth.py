"""Audit reasoning coverage and review freshness, not mathematical truth.

Only standard-library code. Evidence must include an exact UTF-8 excerpt so a
reviewer can trace each assertion to a concrete artifact rather than a filename.
"""
from datetime import datetime
import hashlib
import json
from pathlib import Path

if __package__:
    from .research_protocol import binds_files, protocol_digest, validated_analytic_proofs
else:
    from research_protocol import binds_files, protocol_digest, validated_analytic_proofs

REVIEW_SECTIONS = ('question', 'assumptions', 'derivation', 'candidates',
                   'comparison', 'identifiability', 'sensitivity',
                   'counterexample', 'limitations')


def review_digest(dossier, ledger):
    """Bind review to all dossier content except review itself, and entire ledger.

    Declared evidence hashes are part of this content and checked against disk.
    Re-signing is a reviewer action; computing a digest is not a review.
    """
    payload = {'dossier': {k: v for k, v in dossier.items() if k != 'semantic_review'},
               'ledger': ledger}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def check_reasoning_depth(root, dossier, ledger, studies=None, *, analytic_context=None):
    """Return {passed, errors}, failing closed for malformed or missing evidence."""
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(message)

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def records(value, label):
        if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
            raise ValueError(f'{label}: nonempty list of objects required')
        return value

    def indexed(value, label, key):
        rows = records(value, label)
        ids = [row.get(key) for row in rows]
        if not all(text(v) for v in ids) or len(set(ids)) != len(ids):
            raise ValueError(f'{label}: missing/duplicate {key}')
        return {row[key]: row for row in rows}

    try:
        root = Path(root).resolve()
        if not isinstance(dossier, dict) or not isinstance(ledger, dict):
            raise ValueError('dossier and ledger must be objects')
        require(dossier.get('schema_version') == 1, 'reasoning dossier schema_version must be 1')
        proofs = validated_analytic_proofs(root, ledger, studies, analytic_context)
        ledger_rows = indexed(ledger.get('claims'), 'ledger', 'claim_id')
        for key, row in ledger_rows.items():
            require(isinstance(row.get('critical'), bool), f'{key}: critical must be boolean')
        critical = {key for key, row in ledger_rows.items() if row.get('critical') is True}
        require(bool(critical), 'ledger requires critical claims')
        for key in critical:
            require(ledger_rows[key].get('status') == 'passed', f'{key}: critical ledger claim not passed')
        claims = indexed(dossier.get('claims'), 'dossier', 'claim_id')
        require(critical <= claims.keys(), 'dossier: missing critical claim coverage')
        require(claims.keys() <= ledger_rows.keys(), 'dossier: unknown claim IDs')

        def evidence(items, label):
            for item in records(items, label + ' evidence'):
                path_value = item.get('path')
                if not text(path_value):
                    raise ValueError(f'{label}: evidence path required')
                path = (root / path_value).resolve()
                if not path.is_relative_to(root):
                    raise ValueError(f'{label}: evidence outside workspace')
                if not path.is_file():
                    raise ValueError(f'{label}: evidence file missing: {path_value}')
                raw = path.read_bytes()
                require(bool(raw), f'{label}: empty evidence file')
                require(hashlib.sha256(raw).hexdigest() == item.get('sha256'), f'{label}: stale evidence hash')
                excerpt = item.get('excerpt')
                require(text(excerpt), f'{label}: evidence excerpt required')
                if text(excerpt):
                    require(excerpt in raw.decode('utf-8-sig'), f'{label}: excerpt absent from evidence')

        def reasoning(record, label):
            if not isinstance(record, dict):
                raise ValueError(f'{label}: object required')
            require(text(record.get('reasoning')), f'{label}: reasoning required')
            evidence(record.get('evidence'), label)

        for key, claim in claims.items():
            require(text(claim.get('question')), f'{key}: specific question required')
            for section in ('assumptions', 'derivation', 'comparison', 'limitations'):
                reasoning(claim.get(section), f'{key}/{section}')
            comparison = claim.get('comparison', {})
            comparison_id = comparison.get('comparison_id')
            proof = proofs.get(key)
            proof_reference = comparison.get('analytic_proof_sha256')
            if proof is not None:
                require(comparison_id is None and comparison.get('intervention_definition') is None,
                        f'{key}: analytic proof cannot claim a comparison')
                require(proof_reference == protocol_digest(proof), f'{key}: analytic proof reference mismatch')
                require(binds_files(claim['derivation']['evidence'], proof['proof_evidence']),
                        f'{key}: derivation does not bind reviewed proof evidence')
            elif comparison_id is not None or studies is not None:
                matched = [s for s in (studies or []) if s.get('study_id') == comparison_id and key in s.get('claim_ids', [])]
                require(len(matched) == 1, f'{key}: comparison reference missing or ambiguous')
                if len(matched) == 1:
                    require(text(comparison.get('intervention_definition')) and comparison['intervention_definition'] == matched[0].get('intervention', {}).get('definition'), f'{key}: intervention definition mismatch')
            if proof is None:
                require(proof_reference is None, f'{key}: analytic proof reference requires validated analytical context')
            candidates = indexed(claim.get('candidates'), f'{key}/candidates', 'id')
            roles = {}
            for candidate_id, candidate in candidates.items():
                reasoning(candidate, f'{key}/candidate/{candidate_id}')
                candidate_roles = candidate.get('roles')
                if not isinstance(candidate_roles, list) or not candidate_roles or not all(
                        isinstance(role, str) and role in ('selected', 'baseline', 'rival') for role in candidate_roles):
                    raise ValueError(f'{key}: invalid candidate roles')
                for role in candidate_roles:
                    roles.setdefault(role, set()).add(candidate_id)
            selected = roles.get('selected', set())
            require(len(selected) == 1, f'{key}: exactly one selected model required')
            require(bool(roles.get('baseline', set())), f'{key}: baseline required')
            if proof is None:
                require(bool(roles.get('rival', set()) - selected), f'{key}: distinct rival required')
            checks = claim.get('checks')
            if not isinstance(checks, dict):
                raise ValueError(f'{key}: checks object required')
            for name in ('identifiability', 'sensitivity', 'counterexample'):
                check = checks.get(name)
                reasoning(check, f'{key}/{name}')
                require(check.get('status') in ('performed', 'not_applicable'), f'{key}/{name}: invalid status')
            if proof is not None:
                boundary = checks['counterexample']
                require(boundary.get('status') == 'performed' and binds_files(boundary['evidence'], proof['boundary_evidence']),
                        f'{key}: counterexample check does not bind reviewed boundary evidence')

        review = dossier.get('semantic_review')
        if not isinstance(review, dict):
            raise ValueError('semantic_review object required')
        require(review.get('status') == 'accepted', 'semantic review pending or rejected')
        require(text(review.get('reviewer')), 'semantic reviewer identity required')
        require(review.get('reviewer_kind') in ('human', 'agent'), 'semantic reviewer_kind must be human or agent')
        stamp = datetime.fromisoformat(review.get('reviewed_at', '').replace('Z', '+00:00'))
        require(stamp.tzinfo is not None, 'reviewed_at requires timezone')
        require(review.get('content_sha256') == review_digest(dossier, ledger), 'stale semantic review content hash')
        reviews = indexed(review.get('claims'), 'semantic review claims', 'claim_id')
        require(reviews.keys() == claims.keys(), 'semantic review must cover exactly the dossier claims')
        for key, record in reviews.items():
            require(record.get('decision') == 'accepted', f'{key}: semantic decision not accepted')
            require(text(record.get('rationale')), f'{key}: semantic review rationale required')
            sections = record.get('sections')
            require(isinstance(sections, list) and all(isinstance(v, str) for v in sections)
                    and set(sections) == set(REVIEW_SECTIONS), f'{key}: semantic review section coverage incomplete')
    except (TypeError, ValueError, AttributeError, KeyError, OSError, OverflowError, RecursionError) as exc:
        errors.append(f'reasoning depth: invalid evidence ({type(exc).__name__}): {exc}')
    return {'passed': not errors, 'errors': errors}
