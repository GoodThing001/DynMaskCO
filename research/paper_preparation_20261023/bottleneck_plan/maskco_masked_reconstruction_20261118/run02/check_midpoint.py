"""Exercise the halfway point, hidden inputs, identical replay and business gates without a model."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

from midpoint import MidpointProvider,assess

seen=[]
def make_batch(task,routes,pending,variant):
    seen.append((routes,tuple(pending)))
    return dict(mask=tuple(pending)),None

def fake_heat(batch):
    return np.array([len(batch["mask"])],dtype=float)

initial=tuple((i,) for i in range(1,101))
visible=tuple((i,) for i in range(1,96))
for arm,output in [("SINGLE",10),("REPLAY",10),("REFRESH",5)]:
    p=MidpointProvider(arm,None,record_prefix=True)
    p.predict_heat=fake_heat
    with patch.dict(sys.modules,profit_core=SimpleNamespace(partial_batch=make_batch)):
        p.heatmap(None,initial,tuple(range(91,101)),"maskco_base",0)
        for _ in range(5):assert p.for_partial(visible)[0]==10
        assert p.for_partial(visible)[0]==output
        assert p.for_partial(visible)[0]==output
        assert p.first_calls==1 and p.second_calls==(arm!="SINGLE")
        if arm!="SINGLE":
            routes,mask=seen[-1]
            assert tuple(range(96,101))==mask and all((i,) in routes for i in mask)
spec=json.loads((Path(__file__).with_name("plan.json")).read_text(encoding="utf8"))
cases=spec["geometries"];seeds=spec["search_seeds"]
rows=[dict(case=c,seed=s,arm=a,status="AUDITED",selected_s=55,initial_routes=[[1]],U=u,iterations=1,
           forward_s=1,first_forwards=1,second_forwards=int(a!="SINGLE"),cpu_s=1)
      for c in cases for s in seeds for a,u in [("SINGLE",0),("REPLAY",10),("REFRESH",25)]]
assert assess(rows,cases,seeds)["pass_gate"]
for r in rows:
    if r["arm"]=="REPLAY":r["U"]=11
assert not assess(rows,cases,seeds)["pass_gate"]
try:assess(rows[:-1],cases,seeds)
except ValueError:pass
else:raise AssertionError("Incomplete accepted")
print("PASS: five-customer boundary, conditional inputs, sham, call counts and paired thresholds")

