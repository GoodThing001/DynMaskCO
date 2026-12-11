"""Measure route-coherent restart groups under the from-instance solver clock."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parents[1] / "round163_from_raw/candidate01"
sys.path.insert(0, str(PRIOR))
import trial
from native_size import sized_evaluator, specialize

ARMS = ("economic", "spatial18", "route18", "mixed18")
SEEDS = (73811, 73812)


class Choice:
    def __init__(self, mode):
        self.mode = mode
        self.calls = self.large = 0
        self.parent = None

    def __call__(self, rng, near, peers, distance, parent):
        self.calls += 1
        a = int(rng.integers(1, len(distance)))
        if self.mode=="mixed18" and self.calls % 4:
            return [a, *map(int, peers[a,:int(rng.integers(3,10))])]
        self.large += 1
        if self.mode=="spatial18":
            line = near[a]
            return [a,*map(int,line[(line!=0)&(line!=a)][:17])]
        if self.parent is not parent:
            self.owner = {x:i for i,r in enumerate(parent) for x in r}
            self.parent = parent
        current = self.owner[a]
        ordered = sorted((i for i in range(len(parent)) if i!=current),key=lambda i:min(distance[a,x] for x in parent[i]))
        ids = [a]
        for i in (current,*ordered):
            line = sorted((x for x in parent[i] if x!=a), key=lambda x:(distance[a,x],x))
            ids.extend(line[:18-len(ids)])
            if len(ids)==18:
                break
        return ids


def blocks():
    return [(row, seed) for seed in SEEDS for row in trial.panel() if row["N"]==500]


def lane(output, index):
    row, seed = blocks()[index]
    sized_evaluator(500)
    kernel = trial.search_kernel(500)
    old = '            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]'
    new = '            ids = choose(rng, near, peers, distance, history[-1]["routes"])'
    for arm in Random(165031+index).sample(ARMS,len(ARMS)):
        modifier = nullcontext()
        if arm!="economic":
            choice = Choice(arm)
            improved = specialize(trial.improve, [(old,new)], dict(trial.improve.__globals__,choose=choice))
            modifier = patch.object(trial, "improve", improved)
        with modifier:
            result = trial.solve(row, "economic", seed, 60, kernel, None)
        if arm!="economic":
            result["search"].update(group_choices=choice.calls, large_groups=choice.large)
        result.update(arm=arm,recipe="economic",time_policy="fixed")
        trial.write_result(output / f"{row['case']}_{seed}_{arm}.json.gz",result)
        print(row["case"],seed,arm,result["terminal_U"],flush=True)


if __name__ == "__main__":
    if sys.argv[1]=="lane":
        _, _, folder, idx = sys.argv
        lane(HERE / folder, int(idx))
    else:
        name,*cpus = sys.argv[1:]
        out = HERE / name
        out.mkdir()
        matrix = blocks()
        def worker(slot):
            for i in range(slot,len(matrix),len(cpus)):
                with (out / f"block{i:02}.log").open("w") as stream:
                    subprocess.run(["taskset","-c",cpus[slot],sys.executable,"-B",str(Path(__file__).resolve()),
                                    "lane",name,str(i)],stdout=stream,stderr=subprocess.STDOUT,check=True)
        with ThreadPoolExecutor(len(cpus)) as workers:
            list(workers.map(worker,range(len(cpus))))
        if len(list(out.glob("*.json.gz")))!=len(matrix)*len(ARMS):
            raise ValueError("Incomplete group-construction matrix")
