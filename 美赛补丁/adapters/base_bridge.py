"""Small, read-only bridge to the pinned modeling system; no replacement workflow."""
from __future__ import annotations

import hashlib
import importlib
import importlib.machinery
import json
import re
import subprocess
import stat
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

EXPECTED_COMMIT = 'f98e36cf40d194c49c636689bb75234f2fc19424'
EXPECTED_SYSTEM_TREE = '9b8a4d4e160c40cbd65431ff085286b851f1f1df'
EXPECTED_FILE_LOCK = '500b9450b943acd4f1f8a4bee70923ee532a00173f5b867f22a673caa1f53c36'
EXPECTED_SKILL_LOCK = 'c750f52ad52c618d06b324405b7c3ae5dcc9a5f663fb53c0b4b36fffb794775c'
SYSTEM_DIRECTORY = '主系统'
PATCH_ROOT = Path(__file__).resolve().parents[1]
RUNS_ROOT = PATCH_ROOT.parent / '测试封存' / PATCH_ROOT.name / 'runs'
CASE_RUNS_ROOT = PATCH_ROOT.parent / '测试封存/历史试验场/01-赛题训练/数维杯补丁/runs'
CONTEXT_KEYS = {'task_phase', 'research_plan', 'writing_manifest', 'audit_ready', 'local_skill_roots'}
FIGURE_PREFERENCE = ('Use English labels and captions, and follow the applicable contest rules. '
                     'Choose figure count, dimension, and palette for the evidence and final-page readability.')


def safe_resolve(path: Path, *, must_exist: bool = False) -> Path:
    """Reject redirected path components before resolving the approved layout."""
    raw = Path(path).absolute()
    if '..' in raw.parts or any(':' in part for part in raw.parts[1:]):
        raise ValueError('parent traversal and alternate data streams are not supported')
    for item in [*reversed(raw.parents), raw]:
        try:
            info = item.lstat()
        except FileNotFoundError:
            if must_exist:
                raise
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('linked or reparse path would redirect approved layout')
    return raw.resolve(strict=must_exist)


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_base_module(base_root: Path, name: str):
    """Import the real base module, retaining relative imports and source filenames.

    Caller verifies the package before executing its entry points. A separate namespace
    prevents a patch's CLI folder from shadowing the base's relative imports.
    """
    base_root = safe_resolve(base_root, must_exist=True)
    if not re.fullmatch(r'[a-z][a-z0-9_]*', name):
        raise ValueError('invalid base module name')
    module_file = safe_resolve(base_root / 'tools' / f'{name}.py', must_exist=True)
    if not module_file.is_relative_to(base_root):
        raise ValueError('base module escapes package')
    sys.dont_write_bytecode = True
    prefix = '_shuwei_base_' + hashlib.sha256(str(base_root).encode()).hexdigest()[:12]
    if prefix not in sys.modules:
        package = types.ModuleType(prefix)
        package.__path__ = [str(base_root / 'tools')]
        package.__package__ = prefix
        package.__spec__ = importlib.machinery.ModuleSpec(prefix, loader=None, is_package=True)
        sys.modules[prefix] = package
    # A few existing tools intentionally use absolute `tools.*` imports.
    if str(base_root) not in sys.path:
        sys.path.insert(0, str(base_root))
    return importlib.import_module(f'{prefix}.{name}')


def verify_base(base_root: Path, expected_commit: str | None = None) -> dict:
    result = {'passed': False, 'commit': None, 'system_tree': None, 'file_lock_sha256': None,
              'skill_lock_sha256': None, 'errors': []}
    try:
        base_root = safe_resolve(base_root, must_exist=True)
        def git(*args):
            proc = subprocess.run(['git', '--no-optional-locks', '-C', str(base_root), *args], capture_output=True,
                                  text=True, encoding='utf-8', errors='replace', check=False)
            if proc.returncode:
                raise ValueError(proc.stderr.strip() or 'base git check failed')
            return proc.stdout.strip()
        result['commit'] = git('rev-parse', 'HEAD')
        if expected_commit is not None and result['commit'] != expected_commit:
            raise ValueError('base commit differs from the run pin')
        git_root = safe_resolve(Path(git('rev-parse', '--show-toplevel')), must_exist=True)
        if base_root == git_root:
            if result['commit'] != EXPECTED_COMMIT:
                raise ValueError('legacy base commit differs from reviewed pin')
            tree_ref = 'HEAD^{tree}'
        elif base_root == git_root / SYSTEM_DIRECTORY:
            tree_ref = f'HEAD:{SYSTEM_DIRECTORY}'
        else:
            raise ValueError('base must use the reviewed root or system directory layout')
        result['system_tree'] = git('rev-parse', tree_ref)
        if result['system_tree'] != EXPECTED_SYSTEM_TREE:
            raise ValueError('base system tree differs from reviewed pin')
        if git('status', '--porcelain', '--untracked-files=normal'):
            raise ValueError('base working tree is not clean; review changes before reuse')
        for field, relative, expected in (
            ('file_lock_sha256', 'registry/file-lock.json', EXPECTED_FILE_LOCK),
            ('skill_lock_sha256', 'registry/skills.json', EXPECTED_SKILL_LOCK),
        ):
            result[field] = sha256(base_root / relative)
            if result[field] != expected:
                raise ValueError(f'{field} differs from reviewed pin')
        result['errors'].extend(load_base_module(base_root, 'mm').validate(base_root))
    except (OSError, ValueError, ImportError) as exc:
        result['errors'].append(str(exc))
    result['passed'] = not result['errors']
    return result


def _paths(base_root: Path, patch_root: Path, run_root: Path) -> tuple[Path, Path, Path]:
    base, patch, run = (safe_resolve(p) for p in (base_root, patch_root, run_root))
    if patch != PATCH_ROOT:
        raise ValueError('patch root must identify this installed patch')
    for first, second in ((base, patch), (base, run), (patch, run)):
        if first.is_relative_to(second) or second.is_relative_to(first):
            raise ValueError('base, patch and run roots must be separate')
    if not allowed_run_root(run):
        raise ValueError('run must stay under approved development or Shuwei case runs roots')
    return base, patch, run


def allowed_run_root(run_root: Path) -> bool:
    """Restrict new work to isolated runs; existing historical cases stay untouched."""
    run = safe_resolve(run_root)
    return any(run != root and run.is_relative_to(root)
               for root in (safe_resolve(RUNS_ROOT), safe_resolve(CASE_RUNS_ROOT)))


def _checked_profile(profile_path: Path, patch_root: Path, supplied: dict | None = None) -> dict:
    from .profile import load_profile, check_profile
    path = safe_resolve(profile_path, must_exist=True)
    if not path.is_relative_to(patch_root / 'profiles'):
        raise ValueError('profile must be in this patch profiles directory')
    data = load_profile(path)
    if supplied is not None and data != supplied:
        raise ValueError('profile argument differs from retained profile')
    result = check_profile(data, patch_root / 'requirements/sources')
    if not result['passed']:
        raise ValueError('invalid profile: ' + '; '.join(result['errors']))
    return data


def adaptation_refs(patch_root: Path, *, include_english_style: bool = True) -> dict:
    """Bind the applicable host configuration and English guidance by content."""
    files = {'host_model_policy': 'config/host-model-policy.json',
             'figure_guidelines': 'docs/figure-guidelines.md'}
    if include_english_style:
        files['english_academic_style'] = 'skills/english-academic-style/SKILL.md'
    refs = {}
    for key, relative in files.items():
        path = safe_resolve(patch_root / relative, must_exist=True)
        refs[key] = {'path': str(path), 'sha256': sha256(path)}
    return refs


def init_run(base_root: Path, patch_root: Path, run_root: Path, profile: dict) -> Path:
    base, patch, run = _paths(base_root, patch_root, run_root)
    if (run / 'state.json').exists():
        raise ValueError('state already exists; refusing to overwrite run or budget')
    profile_path = patch / 'profiles/shuwei-2026-autumn.json'
    _checked_profile(profile_path, patch, profile)
    verification = verify_base(base)
    if not verification['passed']:
        raise ValueError('invalid base: ' + '; '.join(verification['errors']))
    state = json.loads((base / 'templates/state.json').read_text(encoding='utf-8-sig'))
    state.update(run_id=run.name, mode='training', execution_mode='host_agents',
                 competition=profile['competition'], year=2026,
                 deadline='2026-11-20T09:00:00+08:00', reference_policy='official_and_methods')
    state['budget']['user_constraints'] = {'wall_seconds': 86400}
    state['figures']['preference'] = FIGURE_PREFERENCE
    overlay = patch / 'workflows/shuwei-overlay.md'
    state['patch_context'] = {
        'profile_id': profile['profile_id'], 'profile_path': str(profile_path),
        'profile_sha256': sha256(profile_path), 'overlay_path': str(overlay),
        'overlay_sha256': sha256(overlay), 'base_root': str(base),
        'base_commit': verification['commit'], 'base_system_tree': verification['system_tree'],
        'file_lock_sha256': verification['file_lock_sha256'],
        'skill_lock_sha256': verification['skill_lock_sha256'],
        'created_at': datetime.now(timezone.utc).isoformat(),
        'draft_stop_stage': 'audit', 'max_parallel_agents': 3,
        'agent_task_wall_seconds_cap': 86400,
        'agent_timing_ledger': 'evidence/agent-timing.json',
        **adaptation_refs(patch),
    }
    from .profile import check_profile
    source_check = check_profile(profile, patch / 'requirements/sources')
    if not source_check['passed']:
        raise ValueError('invalid sources: ' + '; '.join(source_check['errors']))
    state['patch_context']['source_index_sha256'] = source_check['source_index_sha256']
    state['next_action'] = 'Inspect official problem inputs using original research role; apply Shuwei overlay.'
    run.mkdir(parents=True, exist_ok=True)
    for name in ('inputs', 'tasks', 'evidence', 'drafts', 'build', 'deliverables', 'tmp'):
        target = (run / name).resolve()
        if not target.is_relative_to(run):
            raise ValueError('run subdirectory escapes run root')
    for name in ('inputs', 'tasks', 'evidence', 'drafts', 'build', 'deliverables', 'tmp'):
        (run / name).mkdir(exist_ok=True)
    path = run / 'state.json'
    with path.open('x', encoding='utf-8') as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return path


def check_run_binding(run_root: Path, profile_path: Path, overlay_path: Path,
                      base_root: Path | None = None) -> dict:
    """Verify one run keeps the exact reviewed rule, provenance and base identity."""
    from .profile import check_profile
    run = safe_resolve(run_root, must_exist=True)
    if not allowed_run_root(run):
        raise ValueError('unapproved run root')
    profile = _checked_profile(profile_path, PATCH_ROOT)
    overlay = safe_resolve(overlay_path, must_exist=True)
    if overlay != safe_resolve(PATCH_ROOT / 'workflows/shuwei-overlay.md', must_exist=True):
        raise ValueError('overlay must be the retained Shuwei workflow delta')
    state = json.loads(safe_resolve(run / 'state.json', must_exist=True).read_text(encoding='utf-8-sig'))
    if not isinstance(state, dict) or not isinstance(state.get('patch_context'), dict):
        raise ValueError('run state and patch_context must be objects')
    pin = state.get('patch_context', {})
    source_check = check_profile(profile, PATCH_ROOT / 'requirements/sources')
    if not source_check['passed']:
        raise ValueError('invalid sources: ' + '; '.join(source_check['errors']))
    bound_base = pin.get('base_root')
    bound_commit = pin.get('base_commit')
    if not isinstance(bound_base, str) or not isinstance(bound_commit, str) or not bound_base or not bound_commit:
        raise ValueError('run lacks an exact base path and commit pin')
    base, _, _ = _paths(Path(bound_base) if base_root is None else base_root, PATCH_ROOT, run)
    verification = verify_base(base, expected_commit=bound_commit)
    if not verification['passed']:
        raise ValueError('invalid base: ' + '; '.join(verification['errors']))
    expected = {'base_commit': verification['commit'], 'base_root': str(base),
                'file_lock_sha256': EXPECTED_FILE_LOCK, 'skill_lock_sha256': EXPECTED_SKILL_LOCK,
                'profile_sha256': sha256(profile_path), 'overlay_sha256': sha256(overlay),
                'source_index_sha256': source_check['source_index_sha256'],
                **adaptation_refs(PATCH_ROOT, include_english_style='english_academic_style' in pin)}
    if bound_commit != EXPECTED_COMMIT or 'base_system_tree' in pin:
        expected['base_system_tree'] = verification['system_tree']
    if any(pin.get(key) != value for key, value in expected.items()):
        raise ValueError('run pin differs from retained base/profile/overlay/sources or adaptation files; invalidate and review first')
    if state.get('reference_policy') != 'official_and_methods' or state.get('mode') != 'training':
        raise ValueError('this patch entry requires training and official_and_methods')
    return state


def make_packet(base_root: Path, run_root: Path, profile_path: Path, overlay_path: Path,
                role: str, inputs: list[str], output: str, context: dict) -> dict:
    base, patch, run = _paths(base_root, PATCH_ROOT, run_root)
    if not isinstance(context, dict) or context.keys() - CONTEXT_KEYS:
        raise ValueError('unknown context keys; pipeline/policy overrides are not supported')
    if not isinstance(inputs, list) or any(not isinstance(x, str) for x in inputs):
        raise ValueError('inputs must be a list of run-relative paths')
    profile = _checked_profile(profile_path, patch)
    overlay = safe_resolve(overlay_path, must_exist=True)
    if overlay != (patch / 'workflows/shuwei-overlay.md').resolve():
        raise ValueError('overlay must be the retained Shuwei workflow delta')
    pins = check_run_binding(run, profile_path, overlay, base)['patch_context']
    for relative in [*inputs, output]:
        if Path(relative).is_absolute() or not (run / relative).resolve().is_relative_to(run):
            raise ValueError('task input/output escapes run root')
    local_skills = context.get('local_skill_roots') or {}
    if not isinstance(local_skills, dict):
        raise ValueError('local_skill_roots must be a mapping')
    for entry in local_skills.values():
        if not isinstance(entry, dict) or any(
            not Path(entry.get(key, '')).resolve().is_relative_to(run) for key in ('root', 'lock')
        ):
            raise ValueError('external skill snapshots and locks must be retained in the run')
    packet = load_base_module(base, 'mm').packet(
        base, role, None, inputs, output, run_root=run,
        reference_policy='official_and_methods', **context)
    packet['competition_overlay'] = {
        'profile_id': profile['profile_id'], 'profile_path': str(Path(profile_path).resolve()),
        'profile_sha256': sha256(profile_path), 'overlay_path': str(overlay),
        'overlay_sha256': sha256(overlay), 'base_commit': pins['base_commit'],
        'base_system_tree': EXPECTED_SYSTEM_TREE,
        'figure_guidelines': pins['figure_guidelines'],
        'instructions': 'Read this competition delta after the original role and protocol; '
                        'read the English figure guidelines after any base figure defaults; '
                        'keep original research gates and stop first draft at audit, before human feedback.',
    }
    packet['host_model_policy'] = pins['host_model_policy']
    if role == 'style_editor' and 'english_academic_style' in pins:
        style_skill = pins['english_academic_style']
        packet['competition_overlay']['english_academic_style'] = style_skill
        packet['instructions'] += (
            f" After the original role and skills, read {style_skill['path']} and apply it "
            "to the English manuscript in this style-editor pass. Record the skill as a reference "
            "actually read in the original style-pass.json."
        )
    return packet
