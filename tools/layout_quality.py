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


def check_layout_quality(root, spec, *, minimum_version=1, source_rules=None, body_bounds=None):
    """Return passed/errors; malformed evidence fails closed, without raising."""
    try:
        return _check(root, spec, minimum_version, source_rules, body_bounds)
    except (TypeError, AttributeError, KeyError, ValueError, OverflowError, OSError, RuntimeError, ImportError) as exc:
        return {'passed': False, 'errors': [f'layout quality: invalid evidence ({type(exc).__name__}): {exc}']}


def _check(root, spec, minimum_version, source_rules, body_bounds):
    import fitz
    errors = []
    version = spec.get('schema_version')
    if version not in (1, 2, 3):
        errors.append('layout review schema_version must be 1, 2 or 3')
    elif type(version) is not int or version < minimum_version:
        errors.append(f'delivery requires layout review schema version {minimum_version}')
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
    if source_rules is not None:
        required_margins = source_rules.get('margins', {}).get('parameters')
        if required_margins is None:
            errors.append('layout requires confirmed margin rules')
        elif any(margins[side] < required_margins[side] for side in ('left', 'top', 'right', 'bottom')):
            errors.append('layout margins weaker than confirmed format rule')
        abstract_page = source_rules.get('abstract_page', {}).get('parameters', {}).get('page')
        if abstract_page is None or abstracts != [abstract_page]:
            errors.append('layout must review the confirmed abstract page')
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
        measurement_result = None
        if version in (2, 3):
            measure = spec.get('abstract_measurement', {})
            policy = measure.get('policy', {})
            if not (_text(policy.get('source')) and policy.get('basis') in ('user','official_confirmed','skill_default') and type(policy.get('target_fraction')) in (int,float) and 0 < policy['target_fraction'] <= 1 and type(policy.get('tolerance')) in (int,float) and 0 <= policy['tolerance'] <= 0.25):
                errors.append('abstract measurement policy requires source, basis and target fraction')
            try:
                page_no = measure['page']
                if page_no not in abstracts or type(page_no) is not int: raise ValueError('measurement page must be an abstract page')
                page = doc[page_no - 1]
                spans = page.get_texttrace()
                boxes = {}
                selected = []
                for key in ('title', 'abstract', 'keywords'):
                    indices = measure[key + '_text_indices']
                    if not isinstance(indices, list) or not indices or any(type(i) is not int or i < 0 or i >= len(spans) for i in indices): raise ValueError(key + ' needs actual PDF text indices')
                    for i in indices:
                        span = spans[i]
                        chars = span.get('chars', ())
                        if span.get('type') in (3, 7) or span.get('opacity', 1) <= 0 or not any(not chr(c[0]).isspace() for c in chars):
                            raise ValueError(key + ' contains invisible or blank text')
                        if (page_no, 'text', i) in excluded:
                            raise ValueError(key + ' includes excluded text')
                    selected += indices
                    boxes[key] = [min(spans[i]['bbox'][1] for i in indices), max(spans[i]['bbox'][3] for i in indices)]
                if len(selected) != len(set(selected)) or not (boxes['title'][0] <= boxes['title'][1] <= boxes['abstract'][0] <= boxes['abstract'][1] <= boxes['keywords'][0] <= boxes['keywords'][1]): raise ValueError('measurement selections overlap or are out of order')
                height = page.rect.height
                measurement_result = {'page_height_pt': height, 'title_top_pt': boxes['title'][0], 'abstract_bottom_pt': boxes['abstract'][1], 'keywords_bottom_pt': boxes['keywords'][1], 'title_to_abstract_fraction': (boxes['abstract'][1]-boxes['title'][0])/height, 'title_to_keywords_fraction': (boxes['keywords'][1]-boxes['title'][0])/height}
                actual = measurement_result['title_to_abstract_fraction']
                target = policy.get('target_fraction')
                tolerance = policy.get('tolerance')
                valid_target = type(target) in (int,float) and type(tolerance) in (int,float) and 0 < target <= 1 and 0 <= tolerance <= .25
                target_met = valid_target and abs(actual - target) <= tolerance
                measurement_result['target_met'] = bool(target_met)
                if not target_met:
                    override = measure.get('target_override', {})
                    if not (override.get('basis') in ('official_confirmed','user') and override.get('confirmed') is True and _text(override.get('source')) and _text(override.get('reason'))):
                        errors.append('abstract measurement target outside tolerance; confirmed sourced override required')
                if not _text(measure.get('visual_observation')): errors.append('abstract measurement needs rendered-page visual observation')
                if not _text(measure.get('target_assessment')): errors.append('abstract measurement needs target assessment and reason where appropriate')
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                errors.append(f'abstract measurement invalid: {exc}')
        whitespace = []
        if version == 3:
            body = spec.get('body_whitespace', {})
            policy = body.get('policy', {})
            threshold = policy.get('threshold_pt')
            valid_bounds = (isinstance(body_bounds,(tuple,list)) and len(body_bounds)==2 and
                            all(type(n) is int for n in body_bounds) and 1 <= body_bounds[0] < body_bounds[1] <= len(doc)+1)
            if not valid_bounds or [body.get('body_start_page'),body.get('appendix_start_page')] != list(body_bounds or []):
                errors.append('layout requires confirmed body bounds')
            if not (_text(policy.get('source')) and type(threshold) in (int,float) and math.isfinite(threshold) and threshold > 0):
                errors.append('body whitespace needs sourced positive run policy threshold')
                threshold = None
            dispositions = body.get('pages', [])
            if not isinstance(dispositions,list):
                raise ValueError('body whitespace pages must be a list')
            disposition_pages=[item.get('page') for item in dispositions]
            if len(disposition_pages)!=len(set(disposition_pages)):
                errors.append('body whitespace reviews must be distinct')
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
            visible_bottom = None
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
                    visible = not (kind == 'text' and (item.get('type') in (3,7) or item.get('opacity',1) <= 0 or (item.get('color') and all(v >= .999 for v in item['color'])) or not any(not chr(c[0]).isspace() for c in item.get('chars',()))))
                    if kind == 'drawing':
                        def painted_part(color, opacity):
                            return color is not None and opacity > 0 and not all(v >= .999 for v in color)
                        visible = (painted_part(item.get('fill'),item.get('fill_opacity',1)) or
                                   painted_part(item.get('color'),item.get('stroke_opacity',1)))
                    if visible and bbox[1] < bounds[3] and bbox[3] > bounds[1]:
                        visible_bottom=max(visible_bottom or bounds[1], min(bbox[3],bounds[3]))
            if version == 3 and valid_bounds and body_bounds[0] <= number < body_bounds[1]:
                if threshold is not None and threshold > (bounds[3]-bounds[1])/2:
                    errors.append(f'page {number}: whitespace run threshold exceeds half the content height')
                empty=max(0, bounds[3]-(visible_bottom if visible_bottom is not None else bounds[1]))
                triggered=threshold is not None and empty > threshold
                whitespace.append({'page':number,'content_bottom_pt':visible_bottom,'empty_pt':empty,'triggered':triggered})
                matches=[item for item in dispositions if item.get('page') == number]
                if triggered and (len(matches)!=1 or not all(_text(matches[0].get(field)) for field in ('observation','reason','justification')) or matches[0].get('disposition') != 'accepted'):
                    errors.append(f'page {number}: sparse body requires reason and accepted disposition')
    if set(excluded) != seen_exclusions:
        errors.append('exclusion references a missing PDF object')
    return {'passed': not errors, 'errors': errors, 'objects': objects, 'abstract_measurement': measurement_result, 'body_whitespace': whitespace}
