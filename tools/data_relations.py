"""Exact disk-backed join preflight and causal timestamp checks."""
import csv
from datetime import datetime
from pathlib import Path
import sqlite3
import tempfile
import math

def join_audit(left, right, *, key, relationship):
    if relationship not in ('one_to_one', 'many_to_one', 'one_to_many'):
        raise ValueError('declare a supported relationship; many-to-many needs a separate design')
    with tempfile.TemporaryDirectory(dir=Path(left).resolve().parent) as scratch:
        db = sqlite3.connect(str(Path(scratch)/'join.sqlite'))
        missing = 0
        try:
            db.execute('PRAGMA cache_size=-8192')
            for table, path in (('l', left), ('r', right)):
                db.execute(f'CREATE TABLE {table}(key TEXT PRIMARY KEY, n INTEGER) WITHOUT ROWID')
                with Path(path).open(encoding='utf-8-sig', newline='') as stream:
                    reader = csv.DictReader(stream, strict=True)
                    if not reader.fieldnames or key not in reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
                        raise ValueError('missing join key or duplicate header')
                    for row in reader:
                        if None in row or any(value is None for value in row.values()):
                            raise ValueError('malformed CSV')
                        value = row[key]
                        if not value.strip(): missing += 1
                        else: db.execute(f'INSERT INTO {table} VALUES (?,1) ON CONFLICT(key) DO UPDATE SET n=n+1', (value,))
            scalar = lambda sql: db.execute(sql).fetchone()[0] or 0
            left_duplicates = scalar('SELECT count(*) FROM l WHERE n>1')
            right_duplicates = scalar('SELECT count(*) FROM r WHERE n>1')
            okay = not missing and not (left_duplicates if relationship in ('one_to_one','one_to_many') else 0) and not (right_duplicates if relationship in ('one_to_one','many_to_one') else 0)
            return {'passed': bool(okay), 'projected_inner_rows': scalar('SELECT sum(l.n*r.n) FROM l JOIN r USING(key)'),
                    'left_unmatched_rows': scalar('SELECT sum(l.n) FROM l LEFT JOIN r USING(key) WHERE r.key IS NULL'),
                    'right_unmatched_rows': scalar('SELECT sum(r.n) FROM r LEFT JOIN l USING(key) WHERE l.key IS NULL'),
                    'left_duplicate_keys': left_duplicates, 'right_duplicate_keys': right_duplicates, 'missing_key_rows': missing}
        finally:
            db.close()

def causal_times(feature_available_at, prediction_at, label_start):
    values = [datetime.fromisoformat(value.replace('Z', '+00:00')) for value in (feature_available_at, prediction_at, label_start)]
    if any(value.tzinfo is None for value in values):
        raise ValueError('explicit timezone required')
    return values[0] <= values[1] <= values[2]

def scenario_stability(rows):
    """Minimize declared scenario costs; scenarios are not probability samples."""
    scenarios = {}
    for scenario, action, value in rows:
        if not scenario or not action or type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('finite scenario costs and named actions required')
        values = scenarios.setdefault(scenario, {})
        if action in values: raise ValueError('duplicate scenario/action')
        values[action] = value
    if not scenarios: raise ValueError('scenario grid empty')
    actions = set(next(iter(scenarios.values())))
    if any(set(values) != actions for values in scenarios.values()):
        raise ValueError('incomplete scenario/action grid')
    winners, regrets = {}, dict.fromkeys(sorted(actions), 0.)
    common = set(actions)
    for scenario, values in scenarios.items():
        optimum = min(values.values())
        winners[scenario] = sorted(action for action in actions if values[action] == optimum)
        common &= set(winners[scenario])
        for action in actions: regrets[action] = max(regrets[action], values[action]-optimum)
    return {'stable_winner': bool(common), 'common_winners': sorted(common), 'scenario_winners': winners,
            'max_regret': regrets, 'minimax_regret_action': min(regrets, key=regrets.get),
            'scope':'declared scenarios only; no coverage probability or statistical confidence claim'}
