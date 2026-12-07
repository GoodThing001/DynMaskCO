"""Time fresh-process MASKCO heat maps and compare compilation reuse on train only."""
import time
START = time.perf_counter()
CPU = time.process_time()

import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"benchmark01"
sys.path.insert(0,str(BASE))


def cell(label):
    import numpy as np
    import external_common as common
    import jax
    if jax.default_backend()!="cpu":
        raise ValueError("Expected CPU runtime")
    jax.config.update("jax_default_matmul_precision", "highest")
    reuse = not label.startswith("original")
    jax.config.update("jax_enable_compilation_cache", reuse)
    if reuse:
        jax.config.update("jax_compilation_cache_dir", str(HERE/"compiled"))
        jax.config.update("jax_persistent_cache_min_compile_time_secs", 0.)
        jax.config.update("jax_persistent_cache_min_entry_size_bytes", 0)
    key,_,access,core,_,locked=common.install("ORDER_SPLIT", {"candidate":"ORDER_SPLIT","matched":"ORDER_SPLIT_D"}, True)
    expected_scope,checkpoint,training_case=locked.scope_for([])
    if training_case!="r101" or key!="SLOT": raise ValueError((training_case,key))
    with access.restricted_scope(expected_scope):
        models,load_breakdown=locked.panel.load_models({"BASE":checkpoint},training_case,0)
        task=core.ProfitTask(training_case,fold=0,role="train")
        fleet=task.initial()
        engine=locked.RepairProvider("ORDER_SPLIT",models["BASE"],False)
        rng=np.random.default_rng(65201)
        arrays=[]
        for index in range(2):
            removed=rng.choice(np.arange(1,101),size=40,replace=False).astype(np.int32)
            arrays.append(np.asarray(engine.heatmap(task,fleet,removed,"maskco_base",index)).copy())
        engine.sync()
    wall=time.perf_counter()-START
    cpu=time.process_time()-CPU
    np.save(HERE/(label+".npy"),np.stack(arrays))
    record=dict(label=label,wall_s=wall,cpu_s=cpu,core=sorted(os.sched_getaffinity(0)),training_case=training_case,
                forwards=engine.forward_calls,setup_detail=load_breakdown["BASE"])
    (HERE/(label+".json")).write_text(json.dumps(record))


def run():
    import numpy as np
    # This runner accepts reservations from other campaigns, including hyperthread siblings.
    sys.path.insert(0,str(HERE.parent/"prospective01"))
    from unified_runner import available
    excluded=set()
    for batch in ("benchmark01","prospective01","trajectory01","retail01"):
        path=HERE.parent/batch/"status.json"
        if path.exists():
            status=json.loads(path.read_text())
            if not status["end"]: excluded.update(status["cores"])
    eligible,_,ram=available(48,excluded)
    if len(eligible)<5:
        raise RuntimeError(f"Fewer than five idle cores: {eligible}")
    core=eligible[0]
    env=dict(os.environ,CUDA_VISIBLE_DEVICES="",JAX_PLATFORMS="cpu",OMP_NUM_THREADS="1",
             MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1")
    env.pop("STATIC_PROFIT_SCOPE_FILE",None)
    with (HERE/"resource.json").open("x") as f:
        json.dump(dict(core=core,eligible=eligible,excluded=sorted(excluded),ram_gib=ram),f)
    labels=("build","original1","reuse1","reuse2","original2","original3","reuse3")
    for label in labels:
        subprocess.run(["taskset","-c",str(core),sys.executable,"-B",str(Path(__file__).resolve()),label],
                       env=env,timeout=150,check=True)
    records={k:json.loads((HERE/(k+".json")).read_text()) for k in labels}
    ref=np.load(HERE/"original1.npy")
    index=np.eye(ref.shape[-1],dtype=bool)
    ordered=lambda a:np.argsort(np.where(index,-np.inf,a),axis=-1,kind="stable")[:,:,-8:]
    ref_rank=ordered(ref)
    maxerr=0.
    all_match=True
    for label in labels:
        other=np.load(HERE/(label+".npy"))
        if other.shape!=ref.shape or not np.isfinite(other[:,~index]).all(): raise ValueError("Invalid off-diagonal")
        maxerr=max(maxerr,float(np.abs(other[:,~index]-ref[:,~index]).max()))
        all_match=all_match and np.array_equal(ref_rank,ordered(other))
    walk=lambda name,field:[records[f"{name}{j}"][field] for j in (1,2,3)]
    fractions={k:float(1-np.median(walk("reuse",k))/np.median(walk("original",k))) for k in ("wall_s","cpu_s")}
    matched=all(a>b for a,b in zip(walk("original","wall_s"),walk("reuse","wall_s")))
    ok=bool(maxerr<=1e-6 and all_match and matched and min(fractions.values())>=.20)
    cached=list((HERE/"compiled").rglob("*"))
    result=dict(status="COMPLETE",passed=ok,records=records,maximum_error=maxerr,top8_identical=bool(all_match),
                median_reductions=fractions,every_pair_faster=matched,
                compiled_files=sum(x.is_file() for x in cached),cache_bytes=sum(x.stat().st_size for x in cached if x.is_file()))
    (HERE/"summary.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    if len(sys.argv)==1: run()
    else: cell(sys.argv[1])
