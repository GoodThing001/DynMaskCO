"""P0-4: pair the registered methods on the additional seeds."""
from methods import bind,environment,evaluate


def run(row,cells,cpu,env):
    for cell in cells:
        yield evaluate(row,cell,cpu,env)


def qualify(rows,cpu):
    bind(cpu)
    env=environment()
    verified=[]
    for row in rows:
        if row["case"] not in ("C1_10_1_p500","road_field_pb-0068_p100","road_athens_day_4"):
            continue
        for method in ("MASKCO_V2","ALNS_cached","ALNS_plus"):
            cell=dict(case_id=row["case"],seed=75120,arm=method,scenario="BASE",
                      experiment="qualification",cell_id=f"qualification/{row['case']}/{method}",budget_s=6)
            output=evaluate(row,cell,cpu,env)
            verified.append(dict(case=row["case"],arm=method,status=output["status"]))
    return verified
