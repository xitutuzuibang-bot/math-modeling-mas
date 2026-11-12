"""Select studied paper references by mechanism, without certifying caller reading."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlparse

if __package__:
    from .reference_policy import effective_policy
else:
    import importlib.util
    _policy_spec = importlib.util.spec_from_file_location('_paper_reference_policy', Path(__file__).with_name('reference_policy.py'))
    _policy_module = importlib.util.module_from_spec(_policy_spec)
    _policy_spec.loader.exec_module(_policy_module)
    effective_policy = _policy_module.effective_policy

ROOT = Path(__file__).resolve().parents[1]


def shortlist(root, tags, limit=3, reference_policy=None, run_root=None):
    policy = effective_policy(reference_policy, run_root)
    if policy == "official_and_methods":
        return {"status": "disabled", "reference_policy": policy, "papers": [], "warning": "Competition solution exemplar retrieval is disabled."}
    root = Path(root).resolve()
    if type(limit) is not int or not 1 <= limit <= 6:
        raise ValueError('limit must be 1..6')
    if not isinstance(tags, list) or not tags or any(not isinstance(t, str) or not t.strip() for t in tags):
        raise ValueError('nonempty mechanism tags required')
    rows = json.loads((root/'references/style-study/classic-papers.json').read_text(encoding='utf-8-sig'))['papers']
    ids = [p['id'] for p in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate paper id')
    candidates = []
    for paper in rows:
        url = urlparse(paper['source_url'])
        if url.scheme != 'https' or url.hostname != 'dxs.moe.gov.cn' or paper['source_kind'] != 'organizer_display':
            raise ValueError('catalog requires organizer display provenance')
        notes = (root/paper['notes']).resolve()
        if not notes.is_relative_to(root) or not notes.is_file():
            raise ValueError('study notes missing or outside repository')
        pages = paper['studied_pages']
        if not pages or any(type(n) is not int or not 1 <= n <= paper['gallery_page_count'] for n in pages) or len(set(pages)) != len(pages):
            raise ValueError('invalid studied page inventory')
        evidence = paper['page_evidence']
        if len(evidence) != len(pages) or {e['page'] for e in evidence} != set(pages):
            raise ValueError('studied pages and evidence differ')
        if paper['review_scope'] != 'selected_pages' or any(not re.fullmatch(r'[0-9a-f]{64}', e['sha256']) for e in evidence):
            raise ValueError('invalid reading scope or evidence hash')
        matched = sorted(set(tags) & set(paper['tags']))
        if matched:
            candidates.append({**paper, 'matched_tags': matched})
    candidates.sort(key=lambda p: (-len(p['matched_tags']), p['id']))
    return {'status': 'shortlist_only', 'papers': candidates[:limit],
            'unmatched_tags': sorted(set(tags)-{t for p in candidates for t in p['matched_tags']}),
            'warning': 'Tag overlap is routing, not quality. Read the notes/pages; full-paper review and award level are unverified.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--tags', nargs='+', required=True)
    parser.add_argument('--limit', type=int, default=3)
    parser.add_argument('--reference-policy', choices=['standard', 'official_and_methods'])
    parser.add_argument('--run-root', type=Path)
    args = parser.parse_args()
    try:
        result = shortlist(args.root, args.tags, args.limit, args.reference_policy, args.run_root)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        result = {'status': 'failed', 'error': str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(result['status'] == 'failed')


if __name__ == '__main__':
    main()
