"""Check that both original policies deliver independently audited routes on training r101."""
from pathlib import Path
import json
import sys
from other_methods import prepare, search
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
from profit_core import ProfitTask
from experiment_scope import Scope, restricted_scope
from timed_search import SearchClock


def main(method, seconds):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    policy = prepare(method, ROOT)
    case = "r101"
    with restricted_scope(Scope("recent5-other-training-acceptance", frozenset([(0,"train",case)]),
                                frozenset(["initialize","infer","search","warmup"]))):
        task = ProfitTask(case, fold=0, role="train")
        clock = SearchClock(task,seconds)
        clock.initialize()
        stats = search(policy, task, clock, 56801)
        result = clock.finish(method, stats["decoded_fleets"])
        if stats["audited_in_time"] == 0 or not result["final"]["independently_audited"]:
            raise ValueError(f"No independently audited native proposal, {stats}")
        receipt = {"method":method,"training_case":case,"seconds":seconds,
                   "policy":type(policy.model).__name__,"stats":stats,
                   "initial_U":clock.initial_score["net_benefit_U"],
                   "endpoint_U":result["final"]["net_benefit_U"]}
        (HERE/f"{method}_acceptance.json").write_text(json.dumps(receipt, indent=2),encoding="utf8")
        print(receipt)


if __name__ == "__main__":
    main(sys.argv[1],float(sys.argv[2]))
