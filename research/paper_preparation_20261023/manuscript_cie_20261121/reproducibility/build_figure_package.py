"""Extract the numerical supplement from the two prospective experiment archives."""
import csv
import json
import math
from pathlib import Path
import sys
import zipfile


HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
ARCHIVE = PAPER.parent / "bottleneck_plan" / "unified_external_20261120" / "results"
SOURCES = ("VRPPDL-p100", "XTW-p100", "RWVRP-p100")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_route_example(data):
    from draw_route_example import draw
    adapter = PAPER.parents[2] / "C-VRP_Cold-chainVehicleRoutingProblem" / "comparisons" / "static_coldchain" / "adapters"
    sys.path.insert(0,str(adapter))
    from publication_model_v1_strict import PublicationModel, load_config
    study = ARCHIVE.parent
    panel = study / "new_panel"
    case, seed = "vrppdl_be_mo_1_f_p100", 65001
    nodes = read(panel / "inputs" / (case+".json"))["nodes"]
    model = PublicationModel({"nodes":nodes,"name":case,
                               "distance":[[math.dist(a[1:3],b[1:3]) for b in nodes] for a in nodes]},
                             load_config(),"main_Product1",.8)
    focus = max(nodes[1:], key=lambda r:(r[3],-r[0]))[0]
    block = next(i for i,b in enumerate(read(panel/"matrix.json")["blocks"])
                 if b["case"]==case and b["seed"]==seed)
    fleets = {}
    for m in ("ALNS","ORDER_SPLIT"):
        row = read(ARCHIVE / "prospective01" / "out" / f"{block}_{m}.json")
        if row["status"] != "AUDITED" or row["case"] != case or row["seed"] != seed or row["method"] != m:
            raise ValueError("Unexpected endpoint in route example")
        routes = row["routes"]
        route = next(r for r in routes if focus in r)
        schedule = model.route(tuple(route))
        stop = next(c for c in schedule.stops if c["customer"] == focus)
        rec = row["endpoint"]
        fleets[m] = {"routes":routes, "net_benefit_U":row["U"],
                     "distance_km":rec["distance_km"], "quality_loss_U":rec["quality_loss_value_U"],
                     "refrigeration_U":rec["refrigeration_cost_U"],
                     "focus_departure_to_completion_min":stop["completion"]-schedule.departure,
                     "focus_quality":stop["quality"]}
    payload = {"case":case, "seed":seed, "selected_customer":focus, "fleets":fleets}
    (data/"route_example.json").write_text(json.dumps(payload, indent=2)+"\n",encoding="utf8")
    raw = study.parent / "maskco_perishable_external_20261119" / "source_external" / "vrppdl_large" / "BE_MO_1_F.txt"
    draw(payload,raw,PAPER/"overleaf"/"figures"/"route_example.pdf")


def main():
    data = HERE / "data"
    data.mkdir(exist_ok=True)
    cases, panels = [], {}
    for run in ("prospective01", "retail01"):
        summary = read(ARCHIVE / run / "analysis.json")
        audit = read(ARCHIVE / run / "independent_audit.json")
        if summary["status"] != "COMPLETE" or audit["status"] != "PASS":
            raise ValueError(f"Missing independent validation for {run}")
        for s in summary["primary_sources"]:
            panels[s] = summary["panels"][s]
        cases.extend(row for row in read_csv(ARCHIVE / run / "endpoints.csv") if row["dataset"] in SOURCES)
    unit_ids = {}
    for s, prefix in zip(SOURCES, "VXR"):
        for i, gid in enumerate(sorted({r["geometry"] for r in cases if r["dataset"] == s}), 1):
            unit_ids[s, gid] = f"{prefix}{i:02d}"
    cities = read_csv(ARCHIVE / "retail01" / "cities.csv")
    city_names = {r["case"]: r["city"] for r in cities}
    fields = {"U":"net_benefit_U", "initial_U":"initial_net_benefit_U",
              "selected_s":"selected_s", "cpu_s":"cpu_s", "wall_s":"wall_s",
              "vehicles":"vehicles", "distance_km":"distance_km", "quality_loss_U":"quality_loss_U",
              "refrigeration_U":"refrigeration_U", "minimum_quality":"minimum_quality"}
    rows = []
    for r in cases:
        s, case = r["dataset"], r["case"]
        identity = {"source":s, "unit":unit_ids[s,r["geometry"]], "case":case,
                    "unit_name":city_names.get(case, case), "seed":r["seed"], "method":r["method"]}
        rows.append({**identity, **{new:r[old] for old, new in fields.items()}})
    rows.sort(key=lambda r:(SOURCES.index(r["source"]),r["unit"],r["seed"],r["method"]))
    with (data / "audited_endpoints.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    stats = {}
    for s in SOURCES:
        p = panels[s]
        names = (p["strongest_external"], "ORDER_SPLIT_D")
        pairs = {}
        for m in names:
            v = p["contrasts"][m]
            pairs[m] = {"mean":v["mean"], "ci95":v["ci95"],
                        "by_geometry":{unit_ids[s,u]:x for u,x in v["by_geometry"].items()}}
        stats[s] = {"strongest_external":p["strongest_external"],
                    "external_plus_candidate_ranks":p["external_plus_candidate_ranks"], "contrasts":pairs}
    overall = {k:{f:v[f] for f in ("mean_U","interval_U")}
               for k,v in read(ARCHIVE / "three_sources.json")["equal_source"].items()}
    payload = {"panels":stats, "equal_source":overall,
               "cities":[{"city":r["city"], "delta_panel_best":float(r["delta_panel_best"]),
                          "delta_matched":float(r["delta_matched"])} for r in cities]}
    (data / "figure_values.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",
                                             encoding="utf-8")
    build_route_example(data)
    pdf_names = ("mechanism", "paired_effects", "benchmark_ranks", "retail_heterogeneity", "route_example")
    with zipfile.ZipFile(PAPER / "Figure_data_and_code.zip", "w", zipfile.ZIP_DEFLATED) as out:
        out.write(HERE / "figure_README.md", "README.md")
        for name in ("draw_figures.py","draw_route_example.py","draw_graphical_abstract.py","verify_data.py"):
            out.write(HERE / name, name)
        for name in ("audited_endpoints.csv", "figure_values.json", "route_example.json"):
            out.write(data / name, "data/" + name)
        for stem in pdf_names:
            out.write(PAPER / "overleaf" / "figures" / (stem+".pdf"), "reference/" + stem + ".pdf")
        out.write(PAPER / "overleaf" / "submission" / "graphical_abstract.pdf", "reference/graphical_abstract.pdf")


if __name__ == "__main__":
    main()
