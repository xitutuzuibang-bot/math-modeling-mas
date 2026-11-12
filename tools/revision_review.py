"""Check revision evidence bindings, not the truth of a visual or semantic review."""
import hashlib
from pathlib import Path, PureWindowsPath
from urllib.parse import urlparse

import fitz

if __package__:
    from .abstract_quality import ledger_digest
else:
    from abstract_quality import ledger_digest


def review_digest(spec):
    return ledger_digest({key: value for key, value in spec.items() if key != 'review'})


def check_revision_review(root: Path, spec: dict, ledger: dict, paper: str) -> dict:
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(message)

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def file_path(path, label):
        if not text(path):
            raise ValueError(f'{label}: path required')
        relative, windows = Path(path), PureWindowsPath(path)
        if relative.is_absolute() or windows.is_absolute() or windows.drive or '..' in relative.parts or '..' in windows.parts:
            raise ValueError(f'{label}: path escapes root')
        base = Path(root).resolve()
        current = base
        for part in relative.parts:
            current = current / part
            if current.is_symlink() or (hasattr(current, 'is_junction') and current.is_junction()):
                raise ValueError(f'{label}: links are not allowed')
        target = current.resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise ValueError(f'{label}: file missing or outside root')
        return target

    def pdf(record, label, path_field='path'):
        if not isinstance(record, dict):
            raise ValueError(f'{label}: file record required')
        target = file_path(record.get(path_field), label)
        data = target.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        require(record.get('sha256') == actual, f'{label}: hash mismatch')
        with fitz.open(stream=data, filetype='pdf') as doc:
            if not doc.is_pdf or doc.needs_pass:
                raise ValueError(f'{label}: unreadable PDF')
            count = doc.page_count
        require(count > 0, f'{label}: PDF has no pages')
        return target, actual, count

    def pages(value, count, label, nonempty=True):
        valid = (isinstance(value, list) and (bool(value) or not nonempty)
                 and all(type(p) is int and 1 <= p <= count for p in value)
                 and len(value) == len(set(value)))
        require(valid, f'{label}: invalid physical pages')
        return value if valid else []

    try:
        if not isinstance(spec, dict) or not isinstance(ledger, dict):
            raise ValueError('spec and ledger must be objects')
        require(type(spec.get('schema_version')) is int and spec['schema_version'] == 1, 'schema_version must be 1')
        mode = spec.get('mode')
        require(mode in ('revision', 'first_draft'), 'invalid mode')
        after, after_hash, after_count = pdf(spec.get('after'), 'after')
        require(file_path(paper, 'paper') == after, 'paper must identify after file')
        before_count = 0
        if mode == 'revision':
            before, before_hash, before_count = pdf(spec.get('before'), 'before')
            require(before != after and before_hash != after_hash, 'before and after must be different PDFs')
        elif mode == 'first_draft':
            require('before' in spec and spec['before'] is None, 'first_draft requires before=null')
        pages(spec.get('body_pages'), after_count, 'body_pages')
        rows = ledger.get('claims')
        if not isinstance(rows, list):
            raise ValueError('ledger claims must be a list')
        claim_ids = []
        for row in rows:
            if not isinstance(row, dict) or not text(row.get('claim_id')):
                raise ValueError('invalid ledger claim')
            claim_ids.append(row['claim_id'])
        require(len(claim_ids) == len(set(claim_ids)), 'duplicate ledger claim IDs')
        review = spec.get('review')
        if not isinstance(review, dict):
            raise ValueError('review object required')
        require(review.get('status') == 'passed', 'review status must be passed')
        author, reviewer = review.get('author'), review.get('reviewer')
        require(text(author) and text(reviewer) and author.strip() != reviewer.strip(), 'independent author and reviewer required')
        require(review.get('content_sha256') == review_digest(spec), 'review content digest mismatch')
        require(review.get('ledger_sha256') == ledger_digest(ledger), 'review ledger digest mismatch')
        require(review.get('pdf_sha256') == after_hash, 'review PDF digest mismatch')
        viewed = pages(review.get('viewed_pages'), after_count, 'viewed_pages')
        items = spec.get('items')
        if not isinstance(items, list) or not items:
            raise ValueError('items must be a nonempty list')
        reviews = review.get('item_reviews')
        if not isinstance(reviews, dict):
            raise ValueError('item_reviews must be an object')
        ids = []
        for item in items:
            if not isinstance(item, dict) or not text(item.get('id')):
                raise ValueError('item id required')
            iid = item['id']
            ids.append(iid)
            refs = item.get('claim_ids')
            require(isinstance(refs, list) and all(text(x) and x in claim_ids for x in refs)
                    and len(refs) == len(set(refs)), f'{iid}: invalid claim_ids')
            require(item.get('dimension') in ('derivation', 'mechanism', 'writing', 'layout'), f'{iid}: invalid dimension')
            pages(item.get('before_pages'), before_count, f'{iid} before_pages', nonempty=False)
            changed = pages(item.get('after_pages'), after_count, f'{iid} after_pages')
            require(set(changed) <= set(viewed), f'{iid}: after pages not viewed')
            for field in ('finding', 'action', 'remaining_gap'):
                require(text(item.get(field)), f'{iid}: {field} required')
            require(item.get('status') in ('fixed', 'bounded'), f'{iid}: pending or invalid status')
            require(text(reviews.get(iid)), f'{iid}: item review required')
        require(len(ids) == len(set(ids)), 'duplicate item IDs')
        require(set(reviews) == set(ids), 'item_reviews must match item IDs')
        sources = spec.get('sources')
        if not isinstance(sources, list):
            raise ValueError('sources must be a list')
        for source in sources:
            if not isinstance(source, dict):
                raise ValueError('invalid source')
            url = source.get('url')
            parsed = urlparse(url) if text(url) else None
            valid_url = bool(parsed and parsed.scheme in ('http', 'https')
                             and parsed.hostname and not any(c.isspace() for c in url)
                             and not parsed.netloc.endswith(':'))
            if valid_url:
                parsed.port  # Access validates numeric syntax and range.
            require(valid_url, 'source URL required')
            _, _, count = pdf(source, 'source', 'local_path')
            pages(source.get('read_pages'), count, 'source read_pages')
            for field in ('observed_pattern', 'adopt_or_reject_reason'):
                require(text(source.get(field)), f'source {field} required')
    except (TypeError, ValueError, KeyError, AttributeError, OSError, RuntimeError, OverflowError, RecursionError) as exc:
        errors.append(f'invalid revision review: {exc}')
    return {'passed': not errors, 'errors': errors, 'semantic_quality_certified': False}
