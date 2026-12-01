"""Check singleton and shared-initializer feasibility for P6 scenarios."""
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent

SCENARIOS = (
    ("base", "main_Product1", .80, 1., 1., 1., 293),
    ("slow_decay", "slow_Product3", .80, 1., 1., 1., 293),
    ("fast_decay", "fast_Product2", .80, 1., 1., 1., 293),
    ("quality_085", "main_Product1", .85, 1., 1., 1., 293),
    ("value_half", "main_Product1", .80, .5, 1., 1., 293),
    ("value_double", "main_Product1", .80, 2., 1., 1., 293),
    ("refrigeration_double", "main_Product1", .80, 1., 2., 1., 293),
    ("distance_double", "main_Product1", .80, 1., 1., 2., 293),
    ("ambient_303", "main_Product1", .80, 1., 1., 1., 303),
)


def make_model(ins, base, scenario, model_type):
    _,profile,quality,value,energy,distance,ambient = scenario
    config = deepcopy(base)
    config["quality"]["T_ambient_K"] = ambient
    money = config["money"]
    money["reference_value_U_per_kg"] *= value
    money["distance_U_per_km"] *= distance
    cold = money["refrigeration"]
    cold["coefficient_U_per_W_min"] *= energy
    cold["heat_load_W"] = (cold["conductivity_W_per_m_K"] * cold["surface_m2"] /
                          cold["wall_m"] * (ambient-config["quality"]["T_cabin_K"]))
    cold["cost_U_per_vehicle_min"] = cold["heat_load_W"] * cold["coefficient_U_per_W_min"]
    return model_type(ins,config,profile,quality)


def main():
    root = next(p for p in HERE.parents if (p/"CC_Compare/configs/methods.json").is_file())
    extension = root/"C-VRP_Cold-chainVehicleRoutingProblem"
    sys.path.insert(0,str(extension/"tools"))
    sys.path.insert(0,str(extension/"comparisons/static_coldchain/adapters"))
    from publication_model_v1_strict import PublicationModel, load_config
    from preflight_publication_model_v1 import nearest_neighbour_witness, independent_audit
    from prepare_p8 import read
    panel = read(HERE/"p8_fixed_state.json")
    base = load_config()
    output = []
    for source,cases in panel["groups"].items():
        inputs = HERE.parent / (
            "final_paper_experiments/P2_retail_analysis/inputs" if source == "RWVRP"
            else "unified_external_20261120/new_panel/inputs"
        )
        for case,states in sorted(cases.items()):
            nodes = read(inputs/f"{case}.json")["nodes"]
            distance = [[math.dist(a[1:3],b[1:3]) for b in nodes] for a in nodes]
            for scenario in SCENARIOS:
                model = make_model(dict(nodes=nodes,distance=distance),base,scenario,PublicationModel)
                singletons = [model.route((i,)) for i in range(1,101)]
                impossible = [i for i,r in enumerate(singletons,1) if not r.feasible]
                record = dict(source=source,case=case,scenario=scenario[0],
                              singleton_infeasible=len(impossible),
                              unserviceable_customers=" ".join(map(str,impossible)),
                              initializer_vehicles=None,initializer_U=None,
                              old_neural_feasible=False,old_distance_feasible=False)
                if not impossible:
                    witness = nearest_neighbour_witness(model,True)
                    u = independent_audit(model,witness,True)
                    record.update(initializer_vehicles=len(witness),initializer_U=u)
                    for key,state in zip(("old_neural_feasible","old_distance_feasible"),states[1:]):
                        record[key] = all(model.route(tuple(route)).feasible for route in state["routes"])
                output.append(record)
    with (HERE/"p6_admission.csv").open("x",newline="",encoding="utf8") as stream:
        writer = csv.DictWriter(stream,output[0].keys())
        writer.writeheader()
        writer.writerows(output)
    by_scenario = {}
    for scenario,*_ in SCENARIOS:
        values = [row for row in output if row["scenario"]==scenario]
        by_scenario[scenario] = dict(
            admitted=sum(row["singleton_infeasible"]==0 for row in values),
            old_neural_infeasible=sum(not row["old_neural_feasible"] for row in values),
            old_distance_infeasible=sum(not row["old_distance_feasible"] for row in values))
    (HERE/"p6_admission.json").write_text(json.dumps(by_scenario,indent=2),encoding="utf8")
    print(json.dumps(by_scenario))


if __name__ == "__main__":
    main()
