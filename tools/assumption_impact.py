"""Extract same-grid sensitivity versus discretization scales from a run summary.

This compares perturbations already computed by the solver; it does not turn
chosen perturbations into empirical uncertainty intervals or validate physics.
"""
import argparse
import json
from pathlib import Path

from quality_gates import sha256


def analyze(summary):
    baselines = {int(k): v for k, v in summary["sensitivity_baselines"].items()}
    coarse_errors = {row["problem"]: abs(row["delta_stop_s"]) for row in summary["convergence"]
                     if row.get("n") == 160 and "kind" not in row}
    fine_errors = {row["problem"]: abs(row["delta_stop_s"]) for row in summary["final_convergence"]
                   if row.get("n") == 1280}
    effects = []
    for row in summary["sensitivity"]:
        problem = row["problem"]
        if row["n"] != 160:
            raise ValueError("sensitivity and baseline must use the same grid N=160")
        delta = (row["stop_h"] - baselines[problem]) * 3600
        grid = coarse_errors[problem]
        effects.append({"problem": problem, "scenario": row["scenario"],
                        "model_delta_s": delta, "same_grid_N": 160,
                        "coarse_grid_difference_s": grid,
                        "magnitude_over_coarse_grid_difference": abs(delta) / grid if grid else None})
    return {"effects": effects, "numerical_references": {
        str(p): {"N160_vs_N320_s": coarse_errors[p], "N640_vs_N1280_s": fine_errors[p]}
        for p in baselines},
        "interpretation_limits": [
            "Sensitivity perturbations are selected scenarios, not measured parameter uncertainty.",
            "N160-vs-N320 is a grid difference, not a rigorous bound on total numerical error.",
            "Latent heat, axial/end-surface transport and boundary thermodynamics have no paired model in this record."
        ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = json.loads(args.summary.read_text(encoding="utf-8-sig"))
    report = analyze(summary)
    report["summary_sha256"] = sha256(args.summary)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output), "scenarios": len(report["effects"]),
                      "summary_sha256": report["summary_sha256"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
