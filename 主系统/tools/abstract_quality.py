"""Check abstract information contracts, not prose quality or mathematical truth."""
import hashlib
import json


def ledger_digest(ledger):
    return hashlib.sha256(json.dumps(ledger, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode('utf-8')).hexdigest()


def digest(brief):
    return ledger_digest({k: v for k, v in brief.items() if k != 'quality_review'})


def check(brief, requirements, ledger, paper_sha256, minimum_version=1):
    errors = []
    profile = 'invalid'

    def require(condition, message):
        if not condition:
            errors.append('abstract quality: ' + message)

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    try:
        version = brief.get('schema_version', 1)
        require(type(minimum_version) is int and minimum_version in (1, 2, 3), 'invalid minimum version')
        require(type(version) is int and version in (1, 2, 3), 'unsupported schema version')
        if errors:
            return {'passed': False, 'errors': errors, 'profile': profile, 'semantic_quality_certified': False}
        profile = {1: 'legacy-v1', 2: 'question-evidence-v2', 3: 'title-abstract-v3'}[version]
        require(version >= minimum_version, f'legacy brief cannot satisfy the required v{minimum_version} contract')
        if version >= 2:
            if version == 3:
                policy = brief.get('length_policy', {})
                require(policy.get('basis') in ('official_confirmed', 'user', 'skill_default') and text(policy.get('source')) and text(policy.get('scope')), 'length policy basis, source and scope required')
                if policy.get('deviates_from_default'):
                    require(text(policy.get('deviation_reason')), 'length policy deviation reason required')
                titles = brief.get('title_candidates', [])
                require(isinstance(titles, list) and len(titles) >= 3 and len({x.get('text') for x in titles}) >= 3 and all(text(x.get('text')) and text(x.get('rationale')) for x in titles), 'three distinct title candidates with rationale required')
                candidates = brief.get('abstract_candidates', [])
                require(isinstance(candidates, list) and len(candidates) >= 2 and all(text(x.get('text')) and text(x.get('rationale')) and isinstance(x.get('sentence_counter_review'), list) and bool(x['sentence_counter_review']) and all(text(v) for v in x['sentence_counter_review']) for x in candidates), 'two abstract candidates with sentence counter review required')
                require(text(brief.get('independent_retelling')), 'independent reader retelling required')
            questions = {row['id'] for row in requirements['questions']}
            require(bool(questions), 'no questions')
            rows = brief['sentences']
            sentences = {row['id']: row for row in rows}
            require(len(sentences) == len(rows) and all(text(k) for k in sentences), 'duplicate/empty sentence ID')
            claims = {row['claim_id']: row for row in ledger['claims']}
            require(len(claims) == len(ledger['claims']), 'duplicate claim ID')
            summaries = brief['question_summaries']
            qids = [row['question_id'] for row in summaries]
            require(len(qids) == len(set(qids)) and set(qids) == questions, 'question summaries must cover each question exactly once')

            def references(ids, purpose, question=None):
                require(isinstance(ids, list) and bool(ids), f'{question or "validation"}: {purpose}_sentence_ids required')
                if not isinstance(ids, list):
                    return
                require(len(ids) == len(set(ids)), 'duplicate sentence reference')
                for sid in ids:
                    row = sentences.get(sid)
                    require(row is not None, f'unknown sentence {sid}')
                    if row is None:
                        continue
                    require(row.get('purpose') == purpose, f'{sid}: expected {purpose} sentence')
                    require(text(row.get('text')), f'{sid}: empty sentence')
                    if question is not None:
                        require(question in row.get('question_ids', []), f'{sid}: wrong question mapping')

            # Check every substantive sentence, not only those selected in the summary.
            for row in rows:
                qset = set(row.get('question_ids', []))
                require(qset <= questions, f'{row["id"]}: unknown question')
                if row.get('purpose') in ('result', 'interpretation', 'verification'):
                    require(bool(qset), f'{row["id"]}: substantive sentence needs question IDs')
                    cids = row.get('claim_ids', [])
                    require(bool(cids), f'{row["id"]}: evidence claim required')
                    linked_questions = set()
                    for cid in cids:
                        claim = claims.get(cid, {})
                        require(claim.get('status') == 'passed', f'{row["id"]}: unverified claim {cid}')
                        claim_questions = set(claim.get('requirement_ids', []))
                        require(bool(qset & claim_questions), f'{row["id"]}: irrelevant claim {cid}')
                        linked_questions.update(claim_questions)
                    require(qset <= linked_questions, f'{row["id"]}: claim belongs to a different question')
            for row in summaries:
                qid = row['question_id']
                for purpose in ('method', 'result', 'interpretation'):
                    references(row.get(purpose + '_sentence_ids'), purpose, qid)
                require(text(row.get('method_reason')), f'{qid}: method choice reasoning required')
                require(text(row.get('interpretation')), f'{qid}: interpretation review required')
            validation = brief['validation_summary']
            references(validation.get('sentence_ids'), 'verification')
            for key in ('scope', 'finding'):
                require(text(validation.get(key)), f'validation {key} required')

            review = brief['quality_review']
            require(text(brief.get('author')), 'author required')
            require(text(review.get('reviewer')) and review.get('reviewer') != brief.get('author'), 'independent reviewer required')
            require(review.get('reviewer_kind') in ('agent', 'human'), 'reviewer kind required')
            require(review.get('status') == 'accepted', 'quality review not accepted')
            require(review.get('content_sha256') == digest(brief), 'stale content review')
            require(text(paper_sha256) and review.get('paper_sha256') == paper_sha256, 'stale PDF review')
            require(review.get('ledger_sha256') == ledger_digest(ledger), 'stale claim ledger review')
            require(review.get('requirements_sha256') == ledger_digest(requirements), 'stale requirements review')
            reviews = review['question_reviews']
            require(set(reviews) == questions and all(text(v) for v in reviews.values()), 'substantive review of every question required')
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        errors.append(f'abstract quality: malformed evidence ({type(exc).__name__}): {exc}')
    return {'passed': not errors, 'errors': errors, 'profile': profile, 'semantic_quality_certified': False}
