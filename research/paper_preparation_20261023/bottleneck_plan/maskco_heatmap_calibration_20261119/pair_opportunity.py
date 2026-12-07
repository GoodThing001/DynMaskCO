"""Recall of new edges in independently constructed ALNS solutions on development cases."""
import json
from pathlib import Path
import sys
import numpy as np
import pool_search as pool

HERE=Path(__file__).resolve().parent
def edges(routes):
    return {tuple(sorted((a,b))) for r in routes for a,b in zip(r,r[1:])}
def main(i):
    b=json.loads((HERE/"phase.json").read_text())["blocks"][i]
    case=b["case"];seed=1000
    policy_study=pool.study
    access,core,src,locked=policy_study.setup("SLOT")
    model,scope=policy_study.load("SLOT",access,core,src,locked,case)
    def cell(m):return json.loads((pool.OLD/"crossmain01/cells"/f"{case}_{seed}_{m}.json").read_text())
    reference=edges(cell("ALNS")["routes"])
    dist_rec=cell("DIST_SLOT")
    rng=np.random.default_rng(261119017)
    records=[]
    with access.restricted_scope(scope):
        task=core.ProfitTask(case,fold=0,role="validation");d=np.array(task.ins["distance"])
        provider=locked.RepairProvider("pair",model,False)
        for name,routes in (("initial",dist_rec["initial_routes"]),("distance_endpoint",dist_rec["routes"])):
            known=edges(routes);target=reference-known
            for rep in range(12):
                group=rng.choice(np.arange(1,101),size=40,replace=False)
                heat=provider.heatmap(task,routes,group,"maskco_base",rep)
                for j in group:
                    candidates=[int(k) for k in group if k!=j and tuple(sorted((int(j),int(k)))) not in known]
                    true={k for k in candidates if tuple(sorted((int(j),k))) in target}
                    if not true:continue
                    row=dict(anchor=name)
                    for m,h in (("learned",heat),("distance",-d)):
                        ranked=sorted(candidates,key=lambda k:(-h[int(j),k],k))
                        rank=min(ranked.index(k)+1 for k in true)
                        row[m]=[int(rank==1),int(rank<=3),1/rank]
                    records.append(row)
    (HERE/"out"/f"{i}.json").write_text(json.dumps(dict(case=case,forwards=provider.forward_calls,observations=records)))
if __name__=="__main__":main(int(sys.argv[1]))
