"""Compare the native regret operator with the archived Python repair on training masks."""
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import numpy as np
import pool_search as pool

HERE=Path(__file__).resolve().parent
def check():
    study=pool.study
    access,core,source,locked=study.setup("SLOT")
    model,_=study.load("SLOT",access,core,source,locked,"c205")
    import profit_search as ps
    lib=pool.library()
    lib.repair_fixed.argtypes=[pool.F64,pool.F64,pool.F64,pool.F64,pool.I32,pool.ctypes.c_int,pool.I32,pool.I32]
    lib.repair_fixed.restype=None
    scope=access.Scope("matched-regret-train",frozenset([(0,"train","r101")]),frozenset(["initialize","infer","search"]))
    records=[]
    with access.restricted_scope(scope):
        task=core.ProfitTask("r101",fold=0,role="train")
        state=task.initial();nodes,dist,parameters=pool.inputs(task)
        neural=locked.RepairProvider("regret",model,False)
        rng=np.random.default_rng(143196)
        for k in range(10):
            mask=tuple(map(int,rng.choice(np.arange(1,101),size=10,replace=False)))
            heat=neural.heatmap(task,state,mask,"maskco_base",k)
            part=ps.remove_customers(state,mask)
            for name,h in (("distance",-dist),("neural",heat)):
                h=np.ascontiguousarray(h,dtype=float)
                with ExitStack() as stack:
                    locked.setup_operators(stack,neural,"SLOT")
                    old=ps.repair(task,part,mask,heatmap=h,topk=8,regret=True,implementation="vectorized",fallback=False)
                buf=pool.pack(state);answer=buf.copy()
                lib.repair_fixed(nodes,dist,parameters,h,np.asarray(mask,np.int32),len(mask),buf,answer)
                new=pool.unpack(answer)
                gain=task.evaluate(new,audit=True)["net_benefit_U"]-task.evaluate(old,audit=True)["net_benefit_U"]
                records.append(dict(mask=k,method=name,delta_U=gain))
                if abs(gain)>1e-6:raise ValueError(records[-1])
            state=old
        runs={m:pool.solve(lib,core,locked,model,"r101","train",1000,m,4.) for m in ("REGRET","REGRET_D")}
    (HERE/"out/0.json").write_text(json.dumps(dict(agreement=records,arms=runs)))
if __name__=="__main__":check()
