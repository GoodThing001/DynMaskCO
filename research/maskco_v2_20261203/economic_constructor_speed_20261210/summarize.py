"""Reduce the archived diagnosis and paired benchmark receipts."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ARMS = ("frozen", "accelerated")


def read(tag):
    with gzip.open(HERE / f"{tag}_receipts.json.gz", "rt", encoding="utf-8") as src:
        result = json.load(src)
    if result["exit"] != "0":
        raise ValueError(f"{tag} did not complete")
    return result["rows"]


def table(name, rows):
    with (HERE / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def endpoints(rows):
    paired = defaultdict(dict)
    receipts = []
    for raw in rows:
        if raw["kind"] != "endpoint":
            continue
        history = raw["history"]
        row = {k: raw[k] for k in ("case", "mother", "source", "seed", "cap", "cpu", "arm",
                                  "feasible", "wall_s")}
        row.update(first_s=history[0]["elapsed_s"] if history else None,
                   first_U=history[0]["U"] if history else None,
                   end_s=history[-1]["elapsed_s"] if history else None,
                   end_U=history[-1]["U"] if history else None,
                   loss_U=(raw["terminal_score"] or {}).get("equivalent_loss_cost_U"),
                   audited_states=raw["audit"]["states"], audited_routes=raw["audit"]["routes"])
        key = tuple(row[k] for k in ("mother", "seed", "cap"))
        if row["arm"] in paired[key]:
            raise ValueError(f"Duplicate endpoint {key}")
        paired[key][row["arm"]] = row
        receipts.append(row)
    if len(paired) != 52 or {r["cap"] for r in receipts} != {5, 60}:
        raise ValueError("Expected both time budgets for 26 paired runs")
    pairs = []
    for (mother, seed, cap), arms in sorted(paired.items()):
        base, new = (arms[arm] for arm in ARMS)
        if base["cpu"] != new["cpu"]:
            raise ValueError(f"Pair used different cores for {mother}/{seed}/{cap}")
        paired_feasible = base["feasible"] and new["feasible"]
        pairs.append(dict(mother=mother, source=base["source"], seed=seed, cap=cap, cpu=base["cpu"],
                          frozen_feasible=base["feasible"], accelerated_feasible=new["feasible"],
                          frozen_first_s=base["first_s"], accelerated_first_s=new["first_s"],
                          first_delta_s=new["first_s"]-base["first_s"] if paired_feasible else None,
                          frozen_end_U=base["end_U"], accelerated_end_U=new["end_U"],
                          end_delta_U=new["end_U"]-base["end_U"] if paired_feasible else None,
                          loss_delta_pct=100*(new["loss_U"]-base["loss_U"])/base["loss_U"]
                          if paired_feasible else None))
    return receipts, pairs


def summarize(bench):
    rows = read(bench)
    raw, pairs = endpoints(rows)
    parity = [r for r in rows if r["kind"] == "parity"]
    if len({r["case"] for r in parity}) != 13 or len(parity) != 13:
        raise ValueError("Incomplete constructor equivalence record")
    table("逐运行结果", raw)
    table("逐种子配对", pairs)
    output = {}
    mother_rows = []
    for cap in (5, 60):
        all_pairs = [r for r in pairs if r["cap"] == cap]
        comparable = [r for r in all_pairs if r["end_delta_U"] is not None]
        grouped = defaultdict(list)
        for row in comparable:
            grouped[row["mother"]].append(row)
        mothers = [dict(mother=mother, cap=cap, pairs=len(group),
                        **{key: mean(r[key] for r in group)
                           for key in ("frozen_first_s", "accelerated_first_s", "first_delta_s", "end_delta_U",
                                       "loss_delta_pct")}) for mother, group in grouped.items()]
        mother_rows.extend(mothers)
        summary = dict(common_feasible=len(comparable), faster_runs=sum(r["first_delta_s"] < 0 for r in comparable),
                       faster_mothers=sum(r["first_delta_s"] < 0 for r in mothers),
                       median_paired_delta_s=median(r["first_delta_s"] for r in mothers),
                       mean_delta_U=mean(r["end_delta_U"] for r in mothers),
                       minmax_delta_U=[min(r["end_delta_U"] for r in mothers),
                                       max(r["end_delta_U"] for r in mothers)],
                       mean_loss_delta_pct=mean(r["loss_delta_pct"] for r in mothers),
                       wtl=[sum(r["end_delta_U"] > 1e-6 for r in mothers),
                            sum(abs(r["end_delta_U"]) <= 1e-6 for r in mothers),
                            sum(r["end_delta_U"] < -1e-6 for r in mothers)])
        for arm in ARMS:
            successful = [r for r in raw if r["cap"] == cap and r["arm"] == arm and r["feasible"]]
            summary[arm] = dict(feasible=len(successful), median_s=median(r["first_s"] for r in successful),
                                mean_s=mean(r["first_s"] for r in successful),
                                mean_end_U=mean(r["end_U"] for r in successful),
                                max_s=max(r["first_s"] for r in successful))
        output[cap] = summary
    table("逐母例配对", mother_rows)
    table("构造一致性", [{**{k: r[k] for k in ("mother", "cpu", "base_first")},
                            **{f"{arm}_{k}": v for arm in ARMS for k, v in r[arm].items()}} for r in parity])
    output["parity_medians"] = {
        arm: {key: median(r[arm][key] for r in parity) for key in ("model_s", "economic_s", "fleet_audit_s")}
        for arm in ARMS}
    print(json.dumps(output, ensure_ascii=False, indent=2))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bench")
    args = parser.parse_args()
    diagnosis = sorted(read("diag01"), key=lambda r: (r["mother"], r["seed"]))
    if len(diagnosis) != 15:
        raise ValueError("Incomplete diagnosis")
    table("15次超时分段", diagnosis)
    if args.bench:
        summarize(args.bench)


if __name__ == "__main__":
    main()
