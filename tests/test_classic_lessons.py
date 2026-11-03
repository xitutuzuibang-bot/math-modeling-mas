"""Analytic checks for synthetic teaching examples, without external data."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'examples/classic-lessons/counterexamples.py'


class ClassicLessonsTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), 'Teaching counterexamples script is missing')
        spec = importlib.util.spec_from_file_location('classic_counterexamples', SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_equal_times_do_not_prove_shape_symmetry(self):
        result = self.module.symmetry_example()
        self.assertTrue(result['proxy_pass'])
        self.assertFalse(result['full_check_pass'])
        self.assertEqual(result['duration_difference'], 0)
        # d(s)=s^2-s^4 reaches 1/4 when s^2=1/2.
        self.assertAlmostEqual(result['max_mirror_error'], 0.25)
        self.assertAlmostEqual(result['max_error_at_offset'], 2 ** -0.5)

    def test_surrogate_feasible_candidate_violates_original_constraint(self):
        result = self.module.surrogate_example()
        self.assertTrue(result['proxy_pass'])
        self.assertFalse(result['full_check_pass'])
        self.assertEqual(result['proxy_violation'], 0)
        self.assertAlmostEqual(result['original_violation'], 0.1)

    def test_activation_checks_both_states_and_bounds(self):
        for z, x, correct, unconditional in [
            (0, 0, True, False), (1, 2, True, True),
            (1, 5, True, True), (1, 1, False, False),
            (1, 6, False, False), (0, 2, False, False),
        ]:
            with self.subTest(z=z, x=x):
                result = self.module.activation_example(z=z, x=x)
                self.assertEqual(result['full_check_pass'], correct)
                self.assertEqual(result['proxy_pass'], unconditional)
        result = self.module.activation_example()
        self.assertEqual(result['correct_violation'], 0)
        self.assertEqual(result['unconditional_violation'], 2)

    def test_cli_emits_three_synthetic_examples_as_json(self):
        completed = subprocess.run([sys.executable, str(SCRIPT)], check=True,
                                   capture_output=True, text=True, encoding='utf-8')
        report = json.loads(completed.stdout)
        self.assertTrue(report['synthetic'])
        self.assertEqual(len(report['examples']), 3)
        self.assertEqual(sum(case['full_check_pass'] for case in report['examples']), 1)


if __name__ == '__main__':
    unittest.main()
