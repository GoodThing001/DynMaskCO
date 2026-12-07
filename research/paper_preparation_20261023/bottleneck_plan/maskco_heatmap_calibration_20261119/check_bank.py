"""Verify individual masked heatmaps against the existing protected-slot operator."""
from unittest.mock import patch
import json
from pathlib import Path
import numpy as np
import pool_search as pool

HERE=Path(__file__).resolve().parent
def main():
    study=pool.study
    access,core,source,locked=study.setup("SLOT")
    model,_=study.load("SLOT",access,core,source,locked,"c205")
    import profit_search as ps
    lib=pool.library()
    lib.repair_by_customer.argtypes=[pool.F64,pool.F64,pool.F64,pool.F64,pool.I32,pool.ctypes.c_int,pool.I32,pool.I32]
    lib.repair_by_customer.restype=None
    scope=access.Scope("indexed-r101",frozenset([(0,"train","r101")]),frozenset(["initialize","infer","search"]))
    with access.restricted_scope(scope):
        task=core.ProfitTask("r101",fold=0,role="train");state=task.initial()
        nodes,dist,p=pool.inputs(task)
        rng=np.random.default_rng(1003)
        provider=locked.RepairProvider("BANKTEST",model,False)
        cached=np.repeat((-dist)[None],101,axis=0)
        for j,group in enumerate(rng.permutation(np.arange(1,101)).reshape(10,10)):
            cached[group]=provider.heatmap(task,state,group,"maskco_base",j)
        base=locked.make_slot_index(ps.InsertionIndex,dist)
        class ReferenceIndex(base):
            def options(self,customer):
                self.heatmap=cached[customer]
                return super().options(customer)
        error=[]
        for _ in range(6):
            mask=np.asarray(rng.choice(np.arange(1,101),10,False),np.int32)
            ids=tuple(map(int,mask));part=ps.remove_customers(state,ids)
            with patch.object(ps,"InsertionIndex",ReferenceIndex):
                original=ps.repair(task,part,ids,heatmap=-dist,topk=8,regret=True,implementation="vectorized",fallback=False)
            buf=pool.pack(state);answer=buf.copy()
            lib.repair_by_customer(nodes,dist,p,cached,mask,len(ids),buf,answer)
            err=task.evaluate(pool.unpack(answer),audit=True)["net_benefit_U"]-task.evaluate(original,audit=True)["net_benefit_U"]
            if abs(err)>1e-6:raise ValueError(err)
            error.append(err);state=original
        arms={m:pool.solve(lib,core,locked,model,"r101","train",1003,m,4.) for m in ("BANK","BANK_D","BANKREG","BANKREG_D")}
    (HERE/"out/0.json").write_text(json.dumps(dict(per_customer_error=error,arms=arms)))
if __name__=="__main__":main()
