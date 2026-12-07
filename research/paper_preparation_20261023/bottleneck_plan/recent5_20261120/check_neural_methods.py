"""Run a technical acceptance on a historical training case using original source tensors."""
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import sys
import torch

from neural_methods import Tour, encode, logits, prepare, search, source_features, MaskOracle
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/"C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit"))
from profit_core import ProfitTask
from experiment_scope import Scope,restricted_scope
from timed_search import SearchClock


def check(method):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    policy=prepare(method,ROOT)
    receipt=json.loads((HERE/"neural_assets"/method/"provenance.json").read_text())
    original=ROOT/"CC_Compare/models"/method
    copied=HERE/"neural_assets"/method
    verified=sum(1 for p in copied.rglob("*.py") if p.read_bytes()==(original/p.relative_to(copied)).read_bytes())
    if verified!=len(list(copied.rglob("*.py"))):raise ValueError("Differing author source")
    with restricted_scope(Scope("recent-baseline-training-acceptance",frozenset([(0,"train","r101")]),frozenset(["initialize","infer","search","warmup"]))),torch.inference_mode():
        task=ProfitTask("r101",fold=0,role="train")
        td,units=source_features(task,0)
        states=[Tour(100) for _ in range(8)]
        for i,s in enumerate(states,1):s.take(i,task,units)
        mask=MaskOracle(task,torch.device("cpu")).allowed(states)
        for j,state in enumerate(states):
            expected=[bool(state.current)]+[(i in state.remaining and task.route(state.current+(i,)).feasible) for i in range(1,101)]
            if mask[j].tolist()!=expected:raise ValueError("Strict leg mask differs")
        l=logits(policy,encode(policy,td),td,states,mask)
        if not torch.isfinite(l[mask]).all() or torch.isfinite(l[~mask]).any():raise ValueError("Wrong masked model logits")
        if method=="RouteFinder":
            ck=torch.load(ROOT/receipt["original_checkpoint"],map_location="cpu",weights_only=False)
            ref=ck["hyper_parameters"]["policy"]
            ref.load_state_dict({k.removeprefix('policy.'):v for k,v in ck['state_dict'].items() if k.startswith('policy.')},strict=True)
            src=SimpleNamespace(method=method,policy=ref.eval(),native=None)
        else:
            rf_libraries=ROOT/"CC_Compare/results/ten_methods_20261021/run01/envs/RouteFinder/Lib/site-packages"
            sys.path.extend([str(original/"100"),str(original),str(rf_libraries)])
            ck=torch.load(ROOT/receipt["original_checkpoint"],map_location="cpu",weights_only=False)
            spec=importlib.util.spec_from_file_location("cada_direct_reference",original/"100/model.py")
            native=importlib.util.module_from_spec(spec)
            sys.modules[spec.name]=native
            spec.loader.exec_module(native)
            ref=native.VRPModel(policy.policy.args)
            ref.load_state_dict(ck["model_state_dict"],strict=True)
            src=SimpleNamespace(method=method,policy=ref.eval(),native=native)
        matching=logits(src,encode(src,td),td,states,mask)
        error=float((l[mask]-matching[mask]).abs().max())
        if error>2e-5:raise ValueError(f"Author checkpoint inference differs by {error}")
        clock=SearchClock(task,5)
        clock.candidate_source=method
        stats=search(policy,task,clock,56801)
        if not stats["decoded_fleets"] or not stats["forward_calls"]:raise ValueError("No audited learned proposal")
        final=clock.finish(method,stats["decoded_fleets"])
        if not final["selected_incumbent_in_budget"] or not final["final"]["independently_audited"]:raise ValueError("No accepted strict result")
    rec=dict(method=method,case="r101",role="training qualification",seconds=5,author_tensors=receipt["included_tensors"],author_module_files=verified,reference_logit_abs_error=error,hard_mask_equal_to_oracle=True,stats=stats,endpoint_U=final["final"]["net_benefit_U"],executable=sys.executable)
    (HERE/f"{method}_acceptance.json").write_text(json.dumps(rec,indent=2),encoding="utf8")
    print(rec)

if __name__=="__main__":
    check(sys.argv[1])
