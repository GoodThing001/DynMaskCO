"""Compare four routing services from script entry on archived development inputs."""
import time
ENTRY=time.perf_counter()

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
CASES=("dk_data100_a","xtw_n298_p100","gh_c1_6_1_p100")
ARMS=("ORIGINAL","CACHED","LEAN_DISTANCE","ALNS")


def read(path):
    return json.loads(path.read_text())


def cell(case,seed,arm):
    import external_common as common
    from future_dispatch import check
    method={"ORIGINAL":"ORDER_SPLIT","CACHED":"ORDER_SPLIT","LEAN_DISTANCE":"ORDER_SPLIT_D","ALNS":"ALNS"}[arm]
    config=dict(training_only=False,seconds=60)
    original=common.install
    clocks=[]
    with ExitStack() as stack:
        def attach(*args):
            result=original(*args)
            import run_dev72_clock
            maker=run_dev72_clock.clock_type
            def collect(base):
                class Traced(maker(base)):
                    def __init__(self,*a,**kw):
                        super().__init__(*a,**kw)
                        clocks.append(self)
                return Traced
            stack.enter_context(patch.object(run_dev72_clock,"clock_type",collect))
            return result
        stack.enter_context(patch.object(common,"install",attach))
        if arm=="LEAN_DISTANCE":
            stack.enter_context(patch.object(common.study,"load",lambda *a:(None,None)))
        row=common.endpoint(method,case,seed,config)
    check(row,method,dict(case=case,seed=seed),sorted(os.sched_getaffinity(0)))
    if len(clocks)!=1:raise ValueError("Expected one search clock")
    clock=clocks[0]
    startup=clock.start-ENTRY
    eligible=[p for p in clock.events if p["elapsed_s"]+startup<=60.]
    point=eligible[-1] if eligible else None
    row.update(service=arm,startup_sec=startup,first_request=None if point is None else dict(
               U=point["score"]["net_benefit_U"],routes=point["routes"],wall_s=startup+point["elapsed_s"]))
    with (HERE/f"{case}_{seed}_{arm}.json").open("x") as f:
        json.dump(row,f,allow_nan=False)


def stage():
    existing=HERE.parent/"benchmark01"
    prior=HERE.parents[1]/"_maskco_perishable_external_20261119"/"replicate01"
    registered=read(prior/"heldout_sources.json")
    admit=read(prior/"heldout_admission.json")
    if admit["status"]!="PASS" or not set(CASES)<=set(registered["cases"]):
        raise ValueError("Development assets not admitted")
    for n in set(read(existing/"phase.json")["reused_recent_files"])|{"future_dispatch.py","locked_method.json"}:
        shutil.copy2(existing/n,HERE/n)
    for n in ("heldout_sources.json","heldout_admission.json"):
        shutil.copy2(prior/n,HERE/n)
    for case in CASES:
        name=registered["derived_instances"][case]["file"]
        (HERE/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(prior/name,HERE/name)


def main():
    stage()
    sys.path.insert(0,str(HERE.parent/"prospective01"))
    from unified_runner import available
    peers=[HERE.parent/p/"status.json" for p in ("benchmark01","prospective01","trajectory01","retail01")]
    while True:
        if all(p.is_file() for p in peers):
            excluded=set()
            for path in peers:
                state=read(path)
                if not state["end"]:excluded.update(state["cores"])
            idle,_,_=available(48,excluded)
            cores=idle[:max(0,min(2,len(idle)-4))]
            if len(cores)==2:break
        time.sleep(30)
    (HERE/"resource.json").write_text(json.dumps(dict(cores=cores,excluded=sorted(excluded))))
    compiled=HERE.parent/"startup02"/"compiled"
    if not any(compiled.iterdir()):raise ValueError("No pre-built training-case cache")
    blocks=[(c,s) for s in (65211,65212) for c in CASES]
    def lane(ix):
        for block_id in range(ix,len(blocks),len(cores)):
            case,seed=blocks[block_id]
            start=block_id%len(ARMS)
            for arm in ARMS[start:]+ARMS[:start]:
                env=dict(os.environ,CUDA_VISIBLE_DEVICES="",JAX_PLATFORMS="cpu",OMP_NUM_THREADS="1",
                         OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1",
                         JAX_ENABLE_COMPILATION_CACHE="true" if arm=="CACHED" else "false",
                         JAX_COMPILATION_CACHE_DIR=str(compiled),JAX_PERSISTENT_CACHE_MIN_COMPILE_TIME_SECS="0",
                         JAX_PERSISTENT_CACHE_MIN_ENTRY_SIZE_BYTES="0")
                env.pop("STATIC_PROFIT_SCOPE_FILE",None)
                subprocess.run(["taskset","-c",str(cores[ix]),sys.executable,"-B",str(Path(__file__).resolve()),case,str(seed),arm],
                                env=env,timeout=240,check=True)
    with ThreadPoolExecutor(max_workers=len(cores)) as pool:list(pool.map(lane,range(len(cores))))


if __name__=="__main__":
    if len(sys.argv)==1:main()
    else:cell(sys.argv[1],int(sys.argv[2]),sys.argv[3])
