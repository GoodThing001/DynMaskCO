"""Compare original and x86 denormal-flush arithmetic on training r101."""
from pathlib import Path
from types import SimpleNamespace
import json
import time
import torch

from check_other_methods import ROOT, Scope, restricted_scope, ProfitTask
from other_methods import Batch, MaskOracle, features, prepare, rrnco_decode, rrnco_input

HERE = Path(__file__).resolve().parent


@torch.inference_mode()
def check():
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    method = prepare("RRNCO", ROOT)
    seed = 56801
    count = 0
    for tensor in method.model.encoder.parameters():
        if tensor.dtype == torch.float32:
            # Mask off the sign bit so negative subnormal numbers count too.
            magnitude = tensor.detach().contiguous().view(torch.int32).bitwise_and(0x7fffffff)
            count += int(((magnitude > 0) & (magnitude < 0x800000)).sum())
    receipt = {"case":"r101","role":"train","rrnco_encoder_subnormal_weights":count,
               "seed":seed,"encodings":[],"fleets":[]}
    with restricted_scope(Scope("rrnco-training-cpu-equivalence", frozenset([(0,"train","r101")]),
                                frozenset(["initialize","infer","search","warmup"]))):
        task = ProfitTask("r101",fold=0,role="train")
        f = features(task)
        oracle = MaskOracle(task,torch.device("cpu"))
        started = time.perf_counter()
        env = method.env(generator_params={"num_loc":100},check_solution=False,normalize=True)
        td = env.reset(rrnco_input(f,0))
        receipt["environment_and_reset_s"] = time.perf_counter()-started
        reference = None
        for flush in (False, True, False):
            if not torch.set_flush_denormal(flush):
                raise RuntimeError("CPU does not support denormal control")
            torch.manual_seed(seed)
            started = time.perf_counter()
            row,col = method.model.encoder(td,phase="val")
            duration = time.perf_counter()-started
            if reference is None:
                reference = (row.clone(),col.clone())
            difference = [float((x-y).abs().max()) for x,y in zip((row,col),reference)]
            receipt["encodings"].append(dict(flush_denormal=flush,elapsed_s=duration,max_abs_error=difference))
            if max(difference)>1e-6:
                raise ValueError(f"Encoder precision differs: {difference}")
        trajectories = []
        for flush in (False,True):
            torch.set_flush_denormal(flush)
            torch.manual_seed(seed)
            fleets = []
            def offer(routes, index):
                result = task.evaluate(routes,audit=True)
                if not result["independently_audited"]:
                    raise ValueError("Invalid proposal")
                fleets.append((routes,result["net_benefit_U"]))
                return False
            clock = SimpleNamespace(offer=offer, deadline=time.perf_counter()+120)
            stats = dict(decoded_fleets=0, accepted_improvements=0, audited_in_time=0,
                         decoder_steps=0, encoder_s=0.)
            batch = Batch(clock,oracle,torch.arange(1,9,dtype=torch.long),stats)
            started = time.perf_counter()
            rrnco_decode(method, f, batch, 0)
            receipt["fleets"].append(dict(flush_denormal=flush,elapsed_s=time.perf_counter()-started,
                                          **stats,net_benefits_U=[v for r,v in fleets]))
            trajectories.append(fleets)
        if len(trajectories[0])!=8 or trajectories[0]!=trajectories[1]:
            raise ValueError("Native greedy fleet outputs differ")
        receipt["identical_routes_and_audited_scores"] = len(trajectories[0])
    print(json.dumps(receipt,indent=2))
    (HERE/"RRNCO_cpu_equivalence.json").write_text(json.dumps(receipt,indent=2),encoding="utf8")


if __name__ == "__main__":
    check()
