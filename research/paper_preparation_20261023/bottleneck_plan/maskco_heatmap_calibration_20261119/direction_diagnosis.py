"""Value of removing directionally impossible consecutive visits before shortlisting."""
from pathlib import Path
import sys,json
import numpy as np
import pool_search as pool

HERE=Path(__file__).resolve().parent
def run(i):
    block=json.loads((HERE/"phase.json").read_text())["blocks"][i]
    case=block["case"];seed=block["seed"]
    study=pool.study
    access,core,source,locked=study.setup("SLOT")
    model,scope=study.load("SLOT",access,core,source,locked,case)
    from profit_search import remove_customers
    rec=json.loads((pool.OLD/"crossmain01/cells"/f"{case}_{seed}_DIST_SLOT.json").read_text())
    rng=np.random.default_rng(261119191);stats=[]
    with access.restricted_scope(scope):
        task=core.ProfitTask(case,fold=0,role="validation")
        d=np.asarray(task.ins["distance"]);provider=locked.RepairProvider("direction",model,False)
        feasible=np.ones((101,101),bool)
        for a in range(1,101):
            for b in range(1,101):
                if b!=a:feasible[a,b]=task.route((a,b)).feasible
        for origin in ("initial_routes","routes"):
            routes=tuple(tuple(r) for r in rec[origin])
            for rep in range(6):
                hidden=rng.choice(np.arange(1,101),40,replace=False)
                h=provider.heatmap(task,routes,hidden,"maskco_base",rep)
                mask=tuple(map(int,rng.choice(hidden,12,replace=False)))
                part=remove_customers(routes,mask)
                for customer in mask:
                    slots=[];values=[]
                    for r in part:
                        if sum(task.ins["nodes"][a][3] for a in r)+task.ins["nodes"][customer][3]>20000+1e-7:continue
                        for pos,(a,b) in enumerate(zip((0,)+r,r+(0,))):
                            scored=task.route(r[:pos]+(customer,)+r[pos:])
                            slots.append((a,b))
                            values.append(scored.net_benefit-task.route(r).net_benefit if scored.feasible else -np.inf)
                    if not slots:continue
                    a,b=np.asarray(slots).T;values=np.asarray(values)
                    permitted=feasible[a,customer]&feasible[customer,b]
                    if np.any(np.isfinite(values)&~permitted):raise ValueError("Directional screen rejected a feasible insertion")
                    single=task.route((customer,)).net_benefit;oracle=max(single,values.max())
                    spatial=d[a,customer]+d[customer,b]-d[a,b]
                    neural=h[a,customer]+h[customer,b]-h[a,b]
                    row={}
                    for name,eligible in (("raw",np.arange(len(a))),("filtered",np.flatnonzero(permitted))):
                        first=eligible[np.argsort(spatial[eligible],kind="stable")]
                        row[name]={}
                        for arm,score in (("learned",neural),("distance",-spatial)):
                            rest=first[6:]
                            ids=np.concatenate((first[:6],rest[np.argsort(-score[rest],kind="stable")[:6]]))
                            best=max(single,values[ids].max(initial=-np.inf))
                            row[name][arm]=[oracle-best,int(np.sum(~permitted[ids]))]
                    stats.append(row)
    record=dict(case=case,slots=len(stats),forwards=provider.forward_calls,
                means={k:{m:np.mean([r[k][m] for r in stats],axis=0).tolist() for m in ("learned","distance")} for k in ("raw","filtered")})
    (HERE/"out"/f"{i}.json").write_text(json.dumps(record,allow_nan=False))
if __name__=="__main__":run(int(sys.argv[1]))
