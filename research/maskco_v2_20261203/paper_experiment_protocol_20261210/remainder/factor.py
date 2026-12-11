"""Run the three missing search-factor arms on P0-1's own parent and core."""
import ctypes
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "p0_1_objective_20261210/run02"
sys.path.insert(0, str(PREVIOUS))
from campaign import bind, coefficients, full_score, load_kernel, read, runtime, search


class SmallGroup:
    def __init__(self, _):
        self.calls = 0

    def __call__(self, rng, near, peers, distance, parent):
        self.calls += 1
        anchor = int(rng.integers(1, len(distance)))
        return [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]


def original_lib(n, trial):
    lib = load_kernel(n, trial)
    original = lib.granular_step
    original.argtypes = lib.granular_reuse.argtypes
    original.restype = None
    return lib, SimpleNamespace(granular_reuse=original, repair_exact_cached=lib.repair_exact_cached)


def factor_screen(rows, cpu):
    from campaign import make_parent
    bind(cpu)
    trial, _, task_type, _ = runtime()
    records = []
    for row in rows:
        n = row["N"]
        lib, base = original_lib(n, trial)
        parent = make_parent(row, cpu, trial, task_type)
        task = task_type(row)
        nodes = np.asarray(task.ins["nodes"], np.float64)
        distance = np.asarray(task.ins["distance"], np.float64)
        near = np.argsort(distance, axis=1, kind="stable")
        peers = np.array([v[(v!=0)&(v!=i)][:16] for i,v in enumerate(near)], np.int32)
        p = coefficients(np.array([task.c["routing"]["speed_km_per_min"], task.model.rate,
                         task.model.minimum, task.model.price, task.c["money"]["distance_U_per_km"],
                         task.model.cold, task.c["routing"]["capacity_kg"]]), "A_FULL")
        fleet = tuple(map(tuple,parent["routes"]))
        for seed in (75101,75102,75103):
            order = np.random.default_rng(seed).permutation(np.arange(1,n+1,dtype=np.int32))
            outputs = []
            for op in (base,lib):
                out = np.full(2*n+1,-1,np.int32)
                stats = np.zeros(2,np.int64)
                op.granular_reuse(nodes,distance,p,peers,16,order,trial.packed(fleet,n),5.,out,stats)
                if stats[0]:
                    score = full_score(task,trial.unpacked(out))["net_benefit_U"]
                    outputs.append((int(stats[0]),score,trial.unpacked(out)))
                else:
                    outputs.append((0,None,None))
            if outputs[0]!=outputs[1]:
                raise ValueError(f"Factor changed the fixed-work strict local move: {n}/{seed}")
            records.append(dict(N=n,seed=seed,move=outputs[0][0],U=outputs[0][1]))
    return records


def run(row, cells, cpu, environment):
    trial, spatial, task_type, specialize = environment
    n = row["N"]
    lib, base = original_lib(n, trial)
    parent = read(PREVIOUS/"parents"/f"{row['case']}.json.gz")
    seed = cells[0]["seed"]
    full = read(PREVIOUS/"cells"/f"{row['case']}_{seed}_A_FULL.json.gz")
    if full["cpu"] != cpu or full["charged_construction_s"] != parent["construction_s"]:
        raise ValueError("Shared complete arm differs in core or charged parent")
    task = task_type(row)
    distance = np.asarray(task.ins["distance"], dtype=np.float64)
    for cell in cells:
        kernel = lib if cell["arm"][1]=="1" else base
        choice = spatial if cell["arm"][-1]=="1" else SmallGroup
        result = search(row,dict(cell,arm="A_FULL"),parent,task,distance,kernel,trial,choice,specialize,cpu,60)
        yield dict(result, arm=cell["arm"], case_id=cell["case_id"], experiment=cell["experiment"],
                   shared_full_endpoint=full["cell_id"], scenario=cell["scenario"])
