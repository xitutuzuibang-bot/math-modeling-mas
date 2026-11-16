"""CLI glue for a competition delta over the existing modeling system."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
PATCH_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PATCH_ROOT))

from adapters.base_bridge import allowed_run_root, check_run_binding, init_run, make_packet, sha256, safe_resolve
from adapters.profile import check_profile, load_profile


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def within(run: Path, relative: str) -> Path:
    path = safe_resolve(run / relative)
    if Path(relative).is_absolute() or not path.is_relative_to(run) or path == run:
        raise ValueError('output/input must be a relative path inside this run')
    return path


def write_json(run: Path, relative: str, value: dict):
    path = within(run, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(encoded)


def publish_review(run: Path, relative: str, result: dict):
    """Publish the ready report last, after its evidence snapshot exists."""
    output = within(run, relative)
    frozen_path = output.with_name(output.stem + '-files.json')
    ready = result['ready_for_team_review']
    targets = [output, frozen_path] if ready else [output]
    reviewed = {within(run, item['path']) for item in result.get('reviewed_files', [])}
    for target in targets:
        if target in reviewed:
            raise ValueError('review outputs cannot replace reviewed evidence')
        if target.exists():
            raise FileExistsError(f'review output already exists: {target}')
    if ready:
        encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
        write_json(run, frozen_path.relative_to(run).as_posix(), {
            'kind': 'first-draft-review-snapshot', 'formal_release': False,
            'files': result['reviewed_files'],
            'report': {'path': relative, 'sha256': hashlib.sha256(encoded).hexdigest()},
        })
    write_json(run, relative, result)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('init', 'packet', 'format', 'review'):
        sub = commands.add_parser(name)
        sub.add_argument('--run-root', required=True, type=Path)
        sub.add_argument('--profile', type=Path, default=PATCH_ROOT / 'profiles/shuwei-2026-autumn.json')
        if name in ('init', 'packet', 'review'):
            sub.add_argument('--base', required=True, type=Path)
        if name == 'packet':
            sub.add_argument('role')
            sub.add_argument('--input', action='append', default=[])
            sub.add_argument('--output', required=True)
            sub.add_argument('--context-json', type=Path)
        if name in ('format', 'review'):
            sub.add_argument('--spec' if name == 'format' else '--manifest', required=True)
            sub.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        run = safe_resolve(args.run_root)
        if not allowed_run_root(run):
            raise ValueError('run must be under approved development or Shuwei case runs roots')
        profile_path = safe_resolve(args.profile, must_exist=True)
        if profile_path != safe_resolve(PATCH_ROOT / 'profiles/shuwei-2026-autumn.json', must_exist=True):
            raise ValueError('profile must be the retained reviewed competition profile')
        profile = load_profile(profile_path)
        checked = check_profile(profile, PATCH_ROOT / 'requirements/sources')
        if not checked['passed']:
            raise ValueError('profile failed: ' + '; '.join(checked['errors']))
        if args.command in ('format', 'review'):
            bound_state = check_run_binding(run, profile_path, PATCH_ROOT / 'workflows/shuwei-overlay.md',
                                           getattr(args, 'base', None))
        # Do not change machine environment. Children inherit only this process's paths.
        for key, relative in (('TEMP', 'tmp'), ('TMP', 'tmp'), ('MPLCONFIGDIR', 'tmp/mpl')):
            target = within(run, relative)
            os.environ[key] = str(target)
        os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
        if args.command == 'init':
            result = {'state': str(init_run(args.base, PATCH_ROOT, run, profile)), 'initialized': True}
            code = 0
        elif args.command == 'packet':
            context = read_json(args.context_json) if args.context_json else {}
            packet_path = within(run, args.output) / 'packet.json'
            if packet_path.exists():
                raise ValueError('packet already exists; select a new task directory')
            result = make_packet(args.base, run, args.profile, PATCH_ROOT / 'workflows/shuwei-overlay.md',
                                 args.role, args.input, args.output, context)
            write_json(run, packet_path.relative_to(run).as_posix(), result)
            code = 0
        elif args.command == 'format':
            from adapters.shuwei_format import check_pdf
            spec = read_json(within(run, args.spec))
            if within(run, args.output) == within(run, args.spec):
                raise ValueError('report must not replace its input spec')
            result = check_pdf(run, spec, profile, base_root=Path(bound_state['patch_context']['base_root']))
            code = 1 if result['errors'] else (2 if result['pending_checks'] else 0)
            write_json(run, args.output, result)
        else:
            from adapters.draft_review import review_first_draft
            manifest_path = within(run, args.manifest)
            context_files = [manifest_path, within(run, 'state.json')]
            context_hashes = {p.relative_to(run).as_posix(): sha256(p) for p in context_files}
            manifest = read_json(manifest_path)
            if within(run, args.output) == within(run, args.manifest):
                raise ValueError('report must not replace its manifest')
            result = review_first_draft(args.base, run, manifest, profile)
            for relative, digest in context_hashes.items():
                if sha256(within(run, relative)) != digest:
                    raise ValueError('review context changed while checking evidence')
            if result['ready_for_team_review']:
                result['next_action'] = 'Team reads the first draft and provides improvement ideas; apply the original invalidation workflow before revising affected evidence.'
                frozen = {item['path']: item['sha256'] for item in result['reviewed_files']}
                frozen.update(context_hashes)
                result['reviewed_files'] = [{'path': path, 'sha256': digest} for path, digest in sorted(frozen.items())]
            publish_review(run, args.output, result)
            code = 0 if result['ready_for_team_review'] else 1
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return code
    except (OSError, ValueError, TypeError, KeyError, ImportError) as exc:
        print(json.dumps({'error': str(exc), 'command': args.command}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
