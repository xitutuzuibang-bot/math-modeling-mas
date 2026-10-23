import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import data_relations as d

class RelationTests(unittest.TestCase):
    def test_join_multiplication_and_orphan_keys(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            root = Path(directory)
            (root/'left.csv').write_text('id\na\na\nb\n', encoding='utf-8')
            (root/'right.csv').write_text('id\na\na\nc\n', encoding='utf-8')
            result = d.join_audit(root/'left.csv', root/'right.csv', key='id', relationship='many_to_one')
            self.assertFalse(result['passed'])
            self.assertEqual(result['projected_inner_rows'], 4)
            self.assertEqual(result['left_unmatched_rows'], 1)
    def test_causal_times_require_offsets_and_no_future(self):
        self.assertTrue(d.causal_times('2026-01-01T00:00:00Z','2026-01-02T00:00:00Z','2026-01-03T00:00:00Z'))
        self.assertFalse(d.causal_times('2026-01-04T00:00:00Z','2026-01-02T00:00:00Z','2026-01-03T00:00:00Z'))
        with self.assertRaises(ValueError):
            d.causal_times('2026-01-01','2026-01-02','2026-01-03')

    def test_scenario_rank_change_and_incomplete_grid(self):
        rows = [('s1','A',1.),('s1','B',2.),('s2','A',4.),('s2','B',2.)]
        result = d.scenario_stability(rows)
        self.assertFalse(result['stable_winner'])
        self.assertEqual(result['minimax_regret_action'], 'B')
        with self.assertRaises(ValueError): d.scenario_stability(rows[:-1])

if __name__ == '__main__': unittest.main()
