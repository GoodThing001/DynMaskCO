"""Measure held-out-mother selection effects using the registered strict labels."""
import argparse
import csv
import gzip
import json
from statistics import fmean

from prior import HERE, V2, ProjectionTask, np

FEATURES = ("distance_saved", "released_loss_U", "routes_affected", "internal_edges", "maskco_disagreement")


def features(task, routes, members, heat, known):
    chosen = set(members)
    distance = task.ins["distance"]
    saved = released = internal = affected = 0
    local = []
    covered = 0
    for r in routes:
        kept = tuple(i for i in r if i not in chosen)
        if len(kept) == len(r):
            continue
        affected += 1
        after = task.route(kept) if kept else None
        if after and not after.feasible:
            raise ValueError("Partial route is infeasible under the strict model")
        released += (after.net_benefit if after else 0.) - task.route(r).net_benefit
        for prev, node, nxt in zip((0,) + r, r, r[1:] + (0,)):
            if node not in chosen:
                continue
            saved += distance[prev][node] + distance[node][nxt] - distance[prev][nxt]
            released += task.model.price * task.ins["nodes"][node][3]
            internal += int(nxt in chosen)
            local.extend([heat[node, prev], heat[node, nxt]])
            covered += int(known[node, prev]) + int(known[node, nxt])
    return (saved, released, affected, internal, fmean(map(float, local))), covered / len(local)


def tables(name):
    raw = HERE.parent / ("diagnostic/batch01" if name == "seven" else "route_groups/batch02")
    panel = {r["case"]: r for r in json.loads((V2 / "external_scale01/panel.json").read_text())}
    pools = []
    for path in sorted(raw.glob("*.json.gz")):
        with gzip.open(path, "rt") as stream:
            block = json.load(stream)
        case = block["case"]
        task = ProjectionTask(panel[case])
        with np.load(HERE / "cache01" / (case + ".npz")) as cache:
            heat, known = cache["discrepancy"], cache["known"]
        for parent in block["parents"]:
            entries = []
            routes = tuple(map(tuple, parent["routes"]))
            for group in sorted(parent["groups"], key=lambda g: g["group"]):
                if group.get("mode", "route") != "route":
                    continue
                x, covered = features(task, routes, group["ids"], heat, known)
                if "distance_score" in group and abs(group["distance_score"] - x[0]) > 1e-7:
                    raise ValueError("Feature differs from the registered distance arm")
                entries.append(dict(case=case, source=block["source"], seed=parent["seed"], cutoff=parent["cutoff_s"],
                                    group=group["group"], y=max(0., group["final_U"] - parent["U"]),
                                    covered=covered, **dict(zip(FEATURES, x))))
            if [r["group"] for r in entries] != list(range(8)):
                raise ValueError("Missing candidate from registered pool")
            pools.append(entries)
    if len(pools) != 32 or len({p[0]["case"] for p in pools}) != 8:
        raise ValueError("Unfinished diagnostic panel")
    return pools


def fit(train, cols):
    xx, yy = [], []
    for pool in train:
        x = np.array([[r[k] for k in cols] for r in pool])
        y = np.array([r["y"] for r in pool])
        xx.extend(x - x.mean(0))
        yy.extend((y - y.mean()) / (y.std() or 1.))
    x = np.array(xx)
    sd = x.std(0)
    sd[sd == 0] = 1.
    z = x / sd
    return np.linalg.solve(z.T @ z + np.eye(len(cols)), z.T @ yy) / sd


def write_csv(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evaluate(name, pools, previous):
    def headroom(pool):
        y = [r["y"] for r in pool]
        return max(y) - fmean(y)
    cases = sorted({p[0]["case"] for p in pools})
    source = {p[0]["case"]: p[0]["source"] for p in pools}
    mothers = {c: fmean(headroom(p) for p in pools if p[0]["case"] == c) for c in cases}
    by_source = {s: [mothers[c] for c in cases if source[c] == s] for s in sorted(set(source.values()))}
    gate = all(sum(x > 1e-7 for x in values) >= 3 and fmean(values) > previous.get(s, 0.)
               for s, values in by_source.items())
    outputs, weights = [], {}
    for case in cases:
        train = [p for p in pools if p[0]["case"] != case]
        weights[case] = ({key: fit(train, cols).tolist() for key, cols in
                          (("economic_ridge", FEATURES[:4]), ("maskco_ridge", FEATURES))} if gate else {})
        for pool in (p for p in pools if p[0]["case"] == case):
            y = np.array([r["y"] for r in pool])
            x = np.array([[r[k] for k in FEATURES] for r in pool])
            record = {k: pool[0][k] for k in ("case", "source", "seed", "cutoff")}
            record.update(uniform=float(y.mean()), oracle=float(y.max()), distance=y[x[:, 0].argmax()],
                          direct_heat=y[x[:, -1].argmax()])
            for key, coef in weights[case].items():
                record[key] = y[(x[:, :len(coef)] @ coef).argmax()]
            outputs.append(record)
    values = list(outputs[0])[4:]
    by_mother = []
    for case in cases:
        rows = [r for r in outputs if r["case"] == case]
        by_mother.append(dict(case=case, source=source[case], **{k: fmean(r[k] for r in rows) for k in values}))
    scopes = {s: [r for r in by_mother if r["source"] == s] for s in by_source}
    scopes["all"] = by_mother
    means = {s: {k: fmean(r[k] for r in subset) for k in values} for s, subset in scopes.items()}
    online = {}
    for method, controls in (("economic_ridge", ("uniform", "distance")), ("maskco_ridge", ("uniform", "economic_ridge"))):
        if gate:
            online[method] = all(all(means[s][method] > means[s][control] for s in by_source) and
                                 sum(r[method] > r[control] + 1e-7 for r in by_mother) >= 5 for control in controls)
    write_csv(name + "_features.csv", [r for p in pools for r in p])
    write_csv(name + "_pools.csv", outputs)
    write_csv(name + "_mothers.csv", by_mother)
    result = dict(training_admission=gate, online_admission=online, source_means=means,
                  oracle_minus_uniform={s: fmean(v) for s, v in by_source.items()},
                  pair_coverage=fmean(r["covered"] for p in pools for r in p), fold_coefficients=weights)
    (HERE / (name + "_result.json")).write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=("seven", "route18"))
    name = parser.parse_args().name
    prior = {} if name == "seven" else json.loads((HERE / "seven_result.json").read_text())["oracle_minus_uniform"]
    result = evaluate(name, tables(name), prior)
    print(result["training_admission"], result["online_admission"], result["source_means"])
