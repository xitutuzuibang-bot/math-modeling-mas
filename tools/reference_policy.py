from pathlib import Path
import json

POLICIES = ('standard', 'official_and_methods')

def effective_policy(requested=None, run_root=None):
    if requested is not None and requested not in POLICIES:
        raise ValueError('unknown reference policy')
    saved = None
    if run_root is not None:
        state = Path(run_root) / 'state.json'
        if state.is_file():
            saved = json.loads(state.read_text(encoding='utf-8-sig')).get('reference_policy')
            if saved is not None and saved not in POLICIES:
                raise ValueError('unknown state reference policy')
    if saved == 'official_and_methods' or requested == 'official_and_methods':
        return 'official_and_methods'
    return 'standard'

def exemplar_guide(path):
    value = path.replace('\\', '/').lower()
    return value.startswith('references/style-study/') or value.startswith('docs/classic-paper-')
