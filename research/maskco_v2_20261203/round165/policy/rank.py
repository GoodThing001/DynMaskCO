"""Rank route-coherent alternatives from information available before repair."""
import gzip
import json
from pathlib import Path
import os
import sys

HERE = Path(__file__).resolve().parent
os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, str(HERE.parent / "selection"))
from evaluate import features, FEATURES as BASE
from prior import ProjectionTask, V2, tiles, ranks, np
from scipy.stats import rankdata

ECON = (*BASE[:4], "complete_routes", "load", "window_width", "depot_distance")
NEURAL = (*ECON, BASE[4], "reconnect_mean", "reconnect_q75", "reconnect_positive")


def geo_ranks(distance):
    result = np.ones_like(distance, dtype=np.float32)
    for focal, ids in tiles(distance):
        for node in focal:
            targets = ids[(ids != node) & (ids != 0)]
            result[node, targets] = ranks(distance[node, targets])
    return result


class Parent:
    def __init__(self, task, routes, arrays):
        self.routes = tuple(map(tuple, routes))
        self.task = task
        self.heat, self.known, self.geo, self.distance = arrays
        self.nodes = np.asarray(task.ins["nodes"])
        self.owner = np.zeros(len(self.nodes), dtype=int)
        self.edges = {}
        for i, r in enumerate(self.routes):
            self.owner[list(r)] = i
            for a, v, b in zip((0,) + r, r, r[1:] + (0,)):
                self.edges[v] = (a, b)

    def describe(self, members):
        chosen = set(members)
        ids = list(members)
        x, _ = features(self.task, self.routes, ids, self.heat, self.known)
        n = self.nodes
        gross = (sum(all(v in chosen for v in r) for r in self.routes), n[ids, 3].sum(),
                 np.mean(n[ids, 5] - n[ids, 4]), self.distance[0, ids].mean())
        reconnect = []
        for v in ids:
            neighbours = np.flatnonzero(self.known[v] & (self.owner != self.owner[v]))
            alternatives = [w for w in neighbours if w not in chosen]
            if not alternatives:
                reconnect.append(0.)
                continue
            geom, delta = self.geo[v], self.heat[v]
            present = list(self.edges[v])
            base_margin = geom[present].min() - geom[alternatives].min()
            model_margin = (geom[present] + delta[present]).min() - (geom[alternatives] + delta[alternatives]).min()
            reconnect.append(float(model_margin - base_margin))
        return [*x[:4], *gross, x[4], np.mean(reconnect), np.quantile(reconnect, .75), np.mean(np.asarray(reconnect) > 0)]


def extract():
    from collections import Counter
    panel = {r["case"]: r for r in json.loads((V2 / "external_scale01/panel.json").read_text())}
    rows, audits = [], Counter()
    max_error = 0.
    for path in sorted((HERE / "sample01").glob("*.json.gz")):
        with gzip.open(path, "rt") as f:
            b = json.load(f)
        case, seed = b["case"], b["seed"]
        task = ProjectionTask(panel[case])
        archive = V2 / "round163/candidate01" / f"{case}_73811_economic_candidate.json.gz"
        with gzip.open(archive, "rt") as f:
            if json.load(f)["history"][0]["routes"] != b["opening"]["routes"]:
                raise ValueError("Economic opening for the prior differs from the new search opening")
        d = np.asarray(task.ins["distance"])
        with np.load(HERE.parent / "selection/cache01" / f"{case}.npz") as cache:
            arrays = (cache["discrepancy"], cache["known"], geo_ranks(d), d)
        for t, p in enumerate(b["parents"]):
            parent = Parent(task, p["routes"], arrays)
            def audit(routes, value, key):
                error = abs(task.evaluate(routes, audit=True)["net_benefit_U"] - value)
                if error > 1e-6:
                    raise ValueError("Strict independent replay differs")
                audits[key] += 1
                return error
            max_error = max(max_error, audit(p["routes"], p["U"], "parents"))
            if len(p["groups"]) != 8 or not p["accepted_s"] <= p["observed_s"] <= 60:
                raise ValueError("Incomplete candidate pool or invalid selection time")
            for g in p["groups"]:
                max_error = max(max_error, audit(g["repaired_routes"], g["repaired_U"], "repairs"),
                                audit(g["final_routes"], g["final_U"], "endpoints"))
                x = parent.describe(g["ids"])
                rows.append(dict(case=case, source=b["source"], seed=seed, parent=t,
                                 t=p["observed_s"], group=g["group"], steps=g["steps"],
                                 y=max(0., g["final_U"] - p["U"]), **dict(zip(NEURAL, x))))
    if len(list((HERE / "sample01").glob("*.json.gz"))) != 24:
        raise ValueError("Incomplete parent capture")
    (HERE / "independent_audit.json").write_text(json.dumps(dict(counts=audits,max_error_U=max_error), indent=2))
    return rows


def normalized(x):
    return (rankdata(x, method="average", axis=0) - 1.) / (len(x) - 1)


def main():
    import pandas as pd
    from sklearn.ensemble import HistGradientBoostingRegressor
    if "--from-features" in sys.argv:
        a = pd.read_csv(HERE / "features.csv", float_precision="round_trip")
    else:
        a = pd.DataFrame(extract())
        a.to_csv(HERE / "features.csv", index=False)
    keys = ["case", "source", "seed", "parent"]
    all_pools = []
    for key, pool in a.groupby(keys, sort=True):
        pool = pool.sort_values("group")
        x = normalized(pool[list(NEURAL)].to_numpy())
        y = pool.y.to_numpy()
        all_pools.append((key, x, y))
    def mean_mother(df):
        return df.groupby(["source", "case", "seed"]).mean(numeric_only=True).groupby(["source", "case"]).mean()
    choices = [dict(zip(keys, key), uniform=float(y.mean()), oracle=float(y.max()), distance=float(y[x[:, 0].argmax()]))
               for key, x, y in all_pools]
    mothers = mean_mother(pd.DataFrame(choices))
    positive = (mothers.oracle - mothers.uniform > 1e-7).groupby("source").sum()
    qualified = (len(mothers) == 8 and all(a.groupby("case").seed.nunique() >= 2) and
                 set(positive.index) == {"GH", "XLTW"} and bool((positive >= 3).all()))
    if qualified:
        for case in sorted(a.case.unique()):
            train = [(key, x, y) for key, x, y in all_pools if key[0] != case]
            size = {k:sum(len(y) for key, x, y in train if key[0] == k) for k in {key[0] for key,x,y in train}}
            xx = np.concatenate([x for key, x, y in train])
            yy = np.concatenate([y / (1. + y.mean()) for key, x, y in train])
            weights = np.concatenate([np.full(len(y), len(yy) / (len(size) * size[key[0]])) for key,x,y in train])
            for method, columns in (("economic", ECON), ("maskco", NEURAL)):
                model = HistGradientBoostingRegressor(max_iter=64, learning_rate=.05, max_leaf_nodes=7,
                            min_samples_leaf=24, l2_regularization=1., early_stopping=False, random_state=73960)
                model.fit(xx[:, :len(columns)], yy, sample_weight=weights)
                for record, (key, x, y) in zip(choices, all_pools):
                    if key[0] == case:
                        record[method] = float(y[model.predict(x[:, :len(columns)]).argmax()])
    choice = pd.DataFrame(choices)
    choice.to_csv(HERE / "predictions.csv", index=False)
    mothers = mean_mother(choice).drop(columns="parent")
    mothers.to_csv(HERE / "mothers.csv")
    means = mothers.groupby("source").mean()
    effects = {}
    if qualified:
        for method, controls in (("maskco", ("economic", "uniform")), ("economic", ("distance", "uniform"))):
            effects[method] = all(bool((means[method] > means[c]).all()) and
                                  int((mothers[method] - mothers[c] > 1e-7).sum()) >= 5 for c in controls)
    report = dict(jobs=24, parents=len(choices), groups=len(a), training_admission=qualified,
                  positive_mothers=positive.to_dict(), online_admission=effects,
                  hit_step_cap=int((a.steps == 48).sum()), means=means.to_dict(orient="index"),
                  all=mothers.mean().to_dict())
    (HERE / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
