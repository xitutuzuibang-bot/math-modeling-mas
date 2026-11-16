"""Run three synthetic counterexamples; no contest-paper data are used.

These examples illustrate logical checks, not failures of any real paper/model.
Run: python examples/classic-lessons/counterexamples.py
"""
import json
import math


def symmetry_example():
    """Equal zero-threshold durations do not imply mirrored curve equality."""
    # f(-s)=1-s^2 and f(s)=1-s^4 for 0<=s<=1. Both cross zero
    # one unit from their common peak. d(s)=s^2-s^4 has its interior
    # maximum at s=1/sqrt(2); endpoints give zero error.
    left_duration = right_duration = 1.0
    offset = 1 / math.sqrt(2)
    left_value = 1 - offset ** 2
    right_value = 1 - offset ** 4
    error = abs(left_value - right_value)
    return {
        'id': 'equal_duration_without_symmetry',
        'definition': 'f(-s)=1-s^2, f(s)=1-s^4; 0<=s<=1; threshold=0',
        'proxy_pass': left_duration == right_duration,
        'full_check_pass': error <= 1e-12,
        'duration_difference': abs(left_duration - right_duration),
        'max_mirror_error': error,
        'max_error_at_offset': offset,
    }


def surrogate_example():
    """Check a candidate against the surrogate and original inequalities."""
    candidate = 1.0
    proxy_violation = max(0.0, candidate - 1)
    original_violation = max(0.0, candidate + 0.1 * candidate ** 2 - 1)
    return {
        'id': 'surrogate_feasibility',
        'definition': 'proxy: x<=1; original: x+0.1*x^2<=1',
        'candidate': candidate,
        'proxy_pass': proxy_violation <= 1e-12,
        'full_check_pass': original_violation <= 1e-12,
        'proxy_violation': proxy_violation,
        'original_violation': original_violation,
    }


def activation_example(z=0, x=0.0):
    """Compare wrong unconditional lower bound with L*z<=x<=U*z.

    Here proxy_pass labels the deliberately incorrect formulation, so a
    false proxy result with a true full check is a false rejection.
    """
    lower, upper = 2.0, 5.0
    correct_violation = max(0.0, lower * z - x, x - upper * z)
    unconditional_violation = max(0.0, lower - x, x - upper * z)
    binary = z in (0, 1)
    return {
        'id': 'activation_lower_bound',
        'definition': 'wrong: L<=x<=U*z; correct: L*z<=x<=U*z; z binary',
        'z': z, 'x': x, 'L': lower, 'U': upper,
        'proxy_pass': binary and unconditional_violation <= 1e-12,
        'full_check_pass': binary and correct_violation <= 1e-12,
        'correct_violation': correct_violation,
        'unconditional_violation': unconditional_violation,
    }


def main():
    report = {
        'synthetic': True,
        'scope': 'Artificial teaching examples, not original paper data or evidence that a real model fails.',
        'examples': [symmetry_example(), surrogate_example(), activation_example()],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
