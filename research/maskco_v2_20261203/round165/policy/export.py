"""Export fixed development-only folds and check tree scores before online use."""
import json
import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from policy_model import ensemble, Selector
from rank import ECON, HERE, V2, ProjectionTask, normalized
import gzip


def main():
    frame = pd.read_csv(HERE / "features.csv", float_precision="round_trip")
    pools = [(k[0], normalized(g.sort_values("group")[list(ECON)].to_numpy()), g.sort_values("group").y.to_numpy())
             for k,g in frame.groupby(["case", "seed", "parent"])]
    output, err = {}, 0.
    for omit in [*sorted(frame.case.unique()), "full"]:
        train = [(c, x, y) for c, x, y in pools if c != omit]
        count = {c:sum(len(y) for v,x,y in train if v == c) for c in {t[0] for t in train}}
        xx = np.concatenate([x for c,x,y in train])
        yy = np.concatenate([y / (1 + y.mean()) for c,x,y in train])
        w = np.concatenate([np.full(len(y),len(yy) / (len(count)*count[c])) for c,x,y in train])
        est = HistGradientBoostingRegressor(max_iter=64, learning_rate=.05, max_leaf_nodes=7, min_samples_leaf=24,
                    l2_regularization=1., early_stopping=False, random_state=73960).fit(xx, yy, sample_weight=w)
        trees = np.zeros((64,13,5))
        for t, predictors in enumerate(est._predictors):
            for i, node in enumerate(predictors[0].nodes):
                trees[t,i] = (-1 if node["is_leaf"] else node["feature_idx"], node["num_threshold"],
                              node["left"], node["right"], node["value"])
        base = float(est._baseline_prediction[0,0])
        x = np.concatenate([x for c,x,y in pools])
        err = max(err, np.max(abs(ensemble(x, trees, base) - est.predict(x))))
        output[omit] = dict(base=base, trees=trees.tolist())
    if err > 1e-10:
        raise ValueError("Exported scores differ from training implementation")
    panel = {r["case"]:r for r in json.loads((V2 / "external_scale01/panel.json").read_text())}
    maximum = 0.
    for path in sorted((HERE / "sample01").glob("*.json.gz")):
        with gzip.open(path,"rt") as f:
            b = json.load(f)
        case, seed = b["case"], b["seed"]
        task = ProjectionTask(panel[case])
        d = np.asarray(task.ins["distance"])
        chooser = Selector(task, output[case], ensemble, "economic_policy")
        for p, record in enumerate(b["parents"]):
            parent = tuple(map(tuple, record["routes"]))
            chooser.choose(np.random.default_rng(170), None, None, d, parent)
            actual = normalized(np.array([chooser.describe(g["ids"]) for g in record["groups"]]))
            expected = normalized(frame[(frame.case==case)&(frame.seed==seed)&(frame.parent==p)].sort_values("group")[list(ECON)].to_numpy())
            maximum = max(maximum, np.max(abs(actual - expected)))
    if maximum > 1e-10:
        raise ValueError(f"Deployment feature ranking differs by {maximum}")
    (HERE / "trees.json").write_text(json.dumps(output, separators=(",", ":"), allow_nan=False))
    (HERE / "export_check.json").write_text(json.dumps(dict(pools=len(pools), models=len(output),
                  max_prediction_error=err,max_rank_error=maximum), indent=2))
    print(len(output), err, maximum)


if __name__ == "__main__":
    main()
