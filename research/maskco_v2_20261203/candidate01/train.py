"""Train the unchanged compact preference recipe on all admitted development days."""

import argparse
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
sys.path[:0] = [str(PROJ / name) for name in ("round03", "round02")]
from customer_training import fit_neural, make_pairs, PreferenceModel, read_jsonl, write_json, np, psutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    psutil.Process().cpu_affinity([5])
    old = read_jsonl(PROJ / "round01/result01/actions.jsonl")
    freight = read_jsonl(PROJ / "round03/customer_training01/actions.jsonl")
    days = sorted({r["source_delivery_day"] for r in freight})
    if len(old) != 68 or len(freight) != 40 or len(days) != 10:
        raise ValueError("Expected the unchanged admitted local-action training corpus")
    if {r["geometry"] for r in old} & {r["geometry"] for r in freight}:
        raise ValueError("Training-source geometry groups overlap")
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    X, winners, losers, weights, sources = make_pairs({"R_RC": old, "VRPPDL": freight}, "learned", economic=True)
    model, trace = fit_neural(X, winners, losers, weights)
    model.save(args.output / "model.npz")
    restored = PreferenceModel.load(args.output / "model.npz")
    np.testing.assert_allclose(restored.predict(X), model.predict(X), atol=1e-12, rtol=0)
    write_json(args.output / "manifest.json", dict(
        status="DEVELOPMENT_CANDIDATE", protocol_locked_for_confirmation=False,
        recipe="original224parameter economicgap-weighted all-pair raw-input preference",
        seed=12204, epochs=300, learning_rate=.01, L2=.001, parameters=224,
        training_days=days, source_roles="previously exposed development only", confirmation_days_used=0,
        sources=sources, labeled_actions=len(X), strict_pairs=len(winners),
        training_source_files=["round01/result01/actions.jsonl", "round03/customer_training01/actions.jsonl"],
        search=dict(total_seconds=60, ALNS_seconds=45, ALNS_cooling=.995, ALNS_remove_customers=10,
                    refinement="cached unique customer frontier; 8distance+8neural per16 exact candidates"),
        loss_trace=trace, training_s=perf_counter() - started, verified_reload_predictions=len(X), cpu=[5],
    ))
    print(dict(status="DEVELOPMENT_CANDIDATE", days=days, actions=len(X), pairs=len(winners),
               seconds=perf_counter() - started))


if __name__ == "__main__":
    main()
