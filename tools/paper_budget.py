"""Check the user's body-page target separately from official compliance."""
import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from .quality_gates import within
else:
    from quality_gates import within


def check_budget(root, spec, target=28, limit=30):
    result = {'passed': False, 'errors': [], 'content_quality_certified': False,
              'target_body_pages': target, 'official_limit_used': limit}
    try:
        import fitz
        if type(target) is not int or type(limit) is not int or not 0 < target <= limit:
            raise ValueError('positive integer target <= limit required')
        path = within(Path(root).resolve(), spec['paper'])
        start, appendix = spec['body_start_page'], spec['appendix_start_page']
        if 'no_appendix' in spec and type(spec['no_appendix']) is not bool:
            raise ValueError('no_appendix must be boolean')
        if spec.get('no_appendix') is True and appendix is not None:
            raise ValueError('contradictory appendix declaration')
        absent = appendix is None and spec.get('no_appendix') is True
        if type(start) is not int or (not absent and type(appendix) is not int):
            raise ValueError('explicit integer physical page boundaries required')
        with fitz.open(path) as doc:
            total = len(doc)
            end = total + 1 if absent else appendix
            if not 1 <= start < end <= total + int(absent):
                raise ValueError('body/appendix boundaries outside PDF')
            markers = spec.get('appendix_markers')
            if not absent and (not isinstance(markers, list) or not markers or not all(
                    isinstance(x, str) and x.strip() for x in markers)):
                raise ValueError('appendix title markers required')
            # This confirms presence, not whether the declared boundary is semantically correct.
            if not absent and not any(x in doc[appendix-1].get_text() for x in markers):
                raise ValueError('declared appendix page lacks its title marker')
            body = end - start
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            result.update(total_pages=total, body_pages=body,
                          front_pages=start-1, appendix_pages=total-end+1,
                          reserve_pages=limit-body, paper_sha256=digest,
                          boundary_review_required=True)
            review = spec.get('page_boundary_review', {})
            reviewed = (isinstance(review, dict) and review.get('status') == 'accepted'
                        and review.get('paper_sha256') == digest
                        and type(review.get('body_start_page')) is int
                        and (review.get('appendix_start_page') is None if absent
                             else type(review.get('appendix_start_page')) is int)
                        and review.get('body_start_page') == start
                        and review.get('appendix_start_page') == appendix
                        and review.get('reviewer_kind') in ('human', 'agent')
                        and isinstance(review.get('reviewer'), str) and bool(review['reviewer'].strip())
                        and isinstance(review.get('notes'), str) and bool(review['notes'].strip()))
            result['boundary_review_required'] = not reviewed
            result['measured_target_met'] = body == target
            if not reviewed:
                result['errors'].append('page boundaries need a PDF-hash-bound review; markers alone are insufficient')
            if body != target:
                result['errors'].append(f'body has {body} pages; user target is {target}')
            if body > limit:
                result['errors'].append(f'body exceeds configured limit {limit}')
        result['passed'] = not result['errors']
    except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError) as exc:
        result['errors'].append(str(exc))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('format_manifest', type=Path)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--target', type=int, default=28)
    parser.add_argument('--limit', type=int, default=30)
    args = parser.parse_args()
    spec = json.loads(within(args.root.resolve(), str(args.format_manifest)).read_text(encoding='utf-8-sig'))
    report = check_budget(args.root, spec, args.target, args.limit)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(not report['passed'])


if __name__ == '__main__':
    main()
