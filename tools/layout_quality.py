"""Inspect PDF content bounds and require an explicit, hash-bound visual review.

This is not an official-rule checker or an automatic aesthetic judgement.
"""
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

CHECKS = ('readability', 'hierarchy', 'captions', 'tables', 'formulas', 'abstract')


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _box(value):
    return (isinstance(value, (list, tuple)) and len(value) == 4 and
            all(type(v) in (int, float) and math.isfinite(v) for v in value) and
            value[0] <= value[2] and value[1] <= value[3])


def review_digest(spec):
    """Bind the visual judgement to both PDF identity and layout policy."""
    payload = {key: value for key, value in spec.items() if key != "review"}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def check_layout_quality(root, spec):
    """Return passed/errors; malformed evidence fails closed, without raising."""
    try:
        return _check(root, spec)
    except (TypeError, AttributeError, KeyError, ValueError, OverflowError, OSError, RuntimeError, ImportError) as exc:
        return {'passed': False, 'errors': [f'layout quality: invalid evidence ({type(exc).__name__}): {exc}']}


def _check(root, spec):
    import fitz
    errors = []
    if spec.get('schema_version') != 1:
        errors.append('layout review schema_version must be 1')
    base = Path(root).resolve()
    pdf = spec['pdf']
    path = (base / pdf['path']).resolve()
    if not path.is_relative_to(base):
        raise ValueError('layout PDF outside workspace')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if pdf.get('sha256') != digest:
        errors.append('layout PDF sha256 is stale or missing')
    margins = spec['content_bounds_pt']
    values = [margins[k] for k in ('left', 'top', 'right', 'bottom')]
    if not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in values):
        raise ValueError('content_bounds_pt must contain positive finite margins')
    review = spec['review']
    if review.get('content_sha256') != review_digest(spec):
        errors.append('visual review content_sha256 is stale or missing (layout policy changed)')
    if review.get('status') != 'passed' or not _text(review.get('reviewer')):
        errors.append('visual review must be explicitly passed by a named reviewer')
    if review.get('pdf_sha256') != digest:
        errors.append('visual review PDF sha256 is stale or missing')
    timestamp = datetime.fromisoformat(review.get('reviewed_at', '').replace('Z', '+00:00'))
    if timestamp.tzinfo is None:
        errors.append('visual review reviewed_at must include timezone')
    pages = review['pages']
    if not isinstance(pages, list):
        raise ValueError('review pages must be a list')
    abstracts = spec['abstract_pages']
    if (not isinstance(abstracts, list) or not abstracts or
            any(type(n) is not int for n in abstracts) or len(set(abstracts)) != len(abstracts)):
        raise ValueError('abstract_pages must list distinct actual abstract page numbers')
    exclusions = spec.get('exclusions', [])
    if not isinstance(exclusions, list):
        raise ValueError('exclusions must be a list')
    excluded = {}
    for item in exclusions:
        key = (item['page'], item['kind'], item['index'])
        if (type(key[0]) is not int or type(key[2]) is not int or key[2] < 0 or
                key[1] not in ('drawing', 'image', 'text') or key in excluded):
            raise ValueError('exclusion must identify one distinct page/kind/index object')
        if (not _box(item.get('bbox')) or item.get('purpose') not in ('background', 'header', 'footer') or
                not _text(item.get('reason')) or not _text(item.get('reviewer')) or
                item.get('pdf_sha256') != digest):
            raise ValueError('exclusion needs exact bbox, decoration purpose, reason, reviewer and current PDF hash')
        if key[1] == 'text' and item['purpose'] == 'background':
            raise ValueError('text cannot be excluded as background')
        excluded[key] = item
    seen_exclusions = set()
    objects = []
    with fitz.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass or doc.page_count == 0:
            raise ValueError('layout artifact must be a readable nonempty PDF')
        actual_pages = set(range(1, doc.page_count + 1))
        page_ids = [item['page'] for item in pages]
        if (any(type(n) is not int for n in page_ids) or len(set(page_ids)) != len(page_ids) or
                set(page_ids) != actual_pages):
            errors.append('visual review must cover every PDF page exactly once')
        if not set(abstracts).issubset(actual_pages):
            errors.append('abstract_pages contains nonexistent pages')
        for item in pages:
            checks = item['checks']
            if not _text(item.get('notes')):
                errors.append(f'page {item["page"]}: visual review needs observations')
            for key in CHECKS:
                allowed = ('passed',) if key in ('readability', 'hierarchy') or (key == 'abstract' and item['page'] in abstracts) else ('passed', 'not_applicable')
                if checks.get(key) not in allowed:
                    errors.append(f'page {item["page"]}: {key} review pending, absent or failed')
        for number, page in enumerate(doc, 1):
            # PDF extraction coordinates are unrotated. Rotated papers need a
            # deliberate normalization before review, not a silent wrong check.
            if page.rotation:
                errors.append(f'page {number}: rotated page must be normalized before layout review')
            rect = page.rect
            left, top, right, bottom = values
            bounds = (rect.x0 + left, rect.y0 + top, rect.x1 - right, rect.y1 - bottom)
            if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
                raise ValueError('margins leave no content area')
            groups = {'text': page.get_texttrace(), 'image': page.get_image_info(), 'drawing': page.get_drawings()}
            for kind, items in groups.items():
                for index, item in enumerate(items):
                    bbox = tuple(item['rect'] if kind == 'drawing' else item['bbox'])
                    if not _box(bbox):
                        errors.append(f'page {number}: invalid {kind} bounds')
                        continue
                    key = (number, kind, index)
                    if key in excluded:
                        ex = excluded[key]
                        seen_exclusions.add(key)
                        if any(abs(a - b) > 0.05 for a, b in zip(bbox, ex['bbox'])):
                            errors.append(f'page {number}: exclusion bbox does not match {kind} {index}')
                        elif ex['purpose'] == 'header' and bbox[3] > bounds[1] + 1:
                            errors.append(f'page {number}: excluded header crosses content region')
                        elif ex['purpose'] == 'footer' and bbox[1] < bounds[3] - 1:
                            errors.append(f'page {number}: excluded footer crosses content region')
                        else:
                            continue
                    # A stroke can extend beyond the drawing path's bbox.
                    padding = (item.get('width') or 0) / 2 if kind == 'drawing' and 's' in item.get('type', '') else 0
                    painted = (bbox[0]-padding, bbox[1]-padding, bbox[2]+padding, bbox[3]+padding)
                    if (painted[0] < bounds[0]-1 or painted[1] < bounds[1]-1 or
                            painted[2] > bounds[2]+1 or painted[3] > bounds[3]+1):
                        errors.append(f'page {number}: {kind} {index} overflow bbox={list(bbox)}')
                    objects.append({'page': number, 'kind': kind, 'index': index, 'bbox': list(bbox)})
    if set(excluded) != seen_exclusions:
        errors.append('exclusion references a missing PDF object')
    return {'passed': not errors, 'errors': errors, 'objects': objects}
