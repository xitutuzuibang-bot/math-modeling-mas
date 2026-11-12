"""Three synthetic numerical cases for the evidence upgrade."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.comparison_study import check_comparison_study, ledger_digest, review_digest


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def euler_error(steps):
    approximation = (1 - 1 / steps) ** steps
    return abs(approximation - math.exp(-1))


def run(output):
    training = [("A-train-1", "A", 10), ("A-train-2", "A", 12),
                ("B-train-1", "B", 30), ("B-train-2", "B", 32)]
    held_out = [("A-hold-1", "A", 11), ("B-hold-1", "B", 31)]
    pooled = mean(value for _, _, value in training)
    group_mean = {
        group: mean(value for _, name, value in training if name == group)
        for group in ("A", "B")
    }
    pooled_mae = mean(abs(value - pooled) for _, _, value in held_out)
    grouped_mae = mean(abs(value - group_mean[group]) for _, group, value in held_out)

    def objective(pair):
        x, y = pair
        return 4 * x + 3 * y

    capacity = 7
    feasible = [(x, y) for x in range(capacity // 3 + 1)
                for y in range((capacity - 3 * x) // 2 + 1)]
    greedy_x = capacity // 3
    greedy = (greedy_x, (capacity - 3 * greedy_x) // 2)
    optimum = max(feasible, key=objective)

    cases = [
        ("euler-grid", "step_count", 4, 8, "Endpoint absolute error", "state units",
         "Smaller Euler step reduces endpoint error.",
         "A different initial value or endpoint could explain a changed error.",
         "Same decay equation, initial value 1, endpoint 1 and exact reference exp(-1).",
         "Only this explicit Euler linear decay example and these steps.",
         "new < old",
         {"baseline": euler_error(4), "candidate": euler_error(8), "reference": math.exp(-1)}),
        ("grouped-prediction", "predictor", "pooled_mean", "group_mean", "Hold-out mean absolute error", "response units",
         "Training group means reduce held-out error in this toy dataset.",
         "Changing the held-out entities could manufacture the error difference.",
         "Both predictors fit only the training set and score the same held-out entities. "
         "Entity IDs are disjoint, and groups A and B occur in both sets.",
         "Two synthetic held-out entities only.",
         "new < old",
         {"baseline": pooled_mae, "candidate": grouped_mae, "training": training, "held_out": held_out}),
        ("constraint-optimization", "solver", "greedy", "exhaustive", "Feasible objective 4x + 3y", "score units",
         "Enumeration improves the score of greedy fill on this instance.",
         "Relaxing the capacity or changing the score could produce an unrelated gain.",
         "Same integer domain, constraint 3x + 2y <= 7, and score 4x + 3y.",
         "Small finite instance with every feasible pair enumerated.",
         "new > old and both feasible",
         {"baseline": objective(greedy), "candidate": objective(optimum),
          "greedy_pair": greedy, "optimal_pair": optimum, "feasible_pairs": feasible}),
    ]

    summary = {}
    for case in cases:
        name, factor, old, new, metric, unit, hypothesis, alternative, basis, scope, rule, values = case
        root = output / name
        root.mkdir(parents=True, exist_ok=True)
        ledger = {"claims": [{"claim_id": "claim-1", "requirement_ids": ["Q1"], "critical": True}]}
        write(root / "claim-ledger.json", ledger)
        write(root / "measurements.json", values)
        expected_hash = sha256((root / "measurements.json").read_bytes()).hexdigest()
        study = {
            "schema_version": 1, "status": "completed", "study_type": "single_factor",
            "author": "synthetic-author-id", "claim_ids": ["claim-1"], "question_ids": ["Q1"],
            "hypothesis": hypothesis, "competing_explanation": alternative,
            "baseline": {"definition": str(old), "inputs": [], "code": [],
                         "configuration": {factor: old, "comparison_scope": "fixed"}},
            "intervention": {"changed_factors": [factor], "fixed_factors": ["comparison_scope"],
                             "configuration": {factor: new, "comparison_scope": "fixed"}},
            "observable": {"definition": metric, "unit": unit, "decision_rule": rule},
            "comparison_basis": basis, "falsifier": "Fail the declared directional or feasibility rule.",
            "evidence": [{"path": "measurements.json", "sha256": expected_hash}],
            "observed_result": f"{values['baseline']} to {values['candidate']} {unit}",
            "supported_interpretation": scope, "unresolved_confounders": [],
            "review": {"status": "passed", "reviewer": "synthetic-review-id",
                       "notes": "Synthetic reviewer identity used to exercise evidence binding.",
                       "ledger_sha256": ledger_digest(ledger)},
        }
        study["review"]["content_sha256"] = review_digest(study)
        hidden = deepcopy(study)
        hidden["intervention"]["configuration"]["comparison_scope"] = "changed"
        hidden["review"]["content_sha256"] = review_digest(hidden)
        stale = deepcopy(study)
        write(root / "measurements-recompiled.json", {**values, "candidate": values["baseline"]})
        stale["evidence"][0]["path"] = "measurements-recompiled.json"
        stale["review"]["content_sha256"] = review_digest(stale)

        records = {"valid": study, "hidden-change": hidden, "stale-evidence": stale}
        for label, record in records.items():
            write(root / f"{label}.json", record)
        results = {label: check_comparison_study(root, record, ledger) for label, record in records.items()}
        write(root / "gate-results.json", results)
        if not results["valid"]["passed"]:
            raise RuntimeError(f"{name}: valid record failed: {results['valid']['errors']}")
        for label, expected in (
            ("hidden-change", "configuration differences"),
            ("stale-evidence", "hash mismatch"),
        ):
            result = results[label]
            if result["passed"] or not any(expected in error for error in result["errors"]):
                raise RuntimeError(f"{name}: unexpected {label} result: {result}")
        if any(result["semantic_truth_certified"] is not False for result in results.values()):
            raise RuntimeError(f"{name}: comparison gate claimed semantic certification")
        summary[name] = {"baseline": values["baseline"], "candidate": values["candidate"],
                         "valid": True, "hidden_change_rejected": True, "stale_evidence_rejected": True}

    assert euler_error(8) < euler_error(4)
    assert {entity for entity, _, _ in training}.isdisjoint(entity for entity, _, _ in held_out)
    assert {group for _, group, _ in training} == {group for _, group, _ in held_out}
    assert grouped_mae < pooled_mae
    assert greedy in feasible and optimum in feasible and objective(optimum) > objective(greedy)
    write(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="directory for synthetic evidence and results")
    args = parser.parse_args()
    run(args.output.resolve())


if __name__ == "__main__":
    main()
