from pathlib import Path
from types import SimpleNamespace
import ast
import time
import pair_repair
import reinsertion
from stage_plan import save,stage_plan

class Task:
    def __init__(self):
        self.ins=dict(distance=[[0,1,2,3],[1,0,1,2],[2,1,0,1],[3,2,1,0]],nodes=[[i,0,0,1,0,100,0] for i in range(4)])
        self.model=SimpleNamespace(price=1)
    def route(self,r):
        return SimpleNamespace(feasible=True,net_benefit=100 if tuple(r)==(1,3,2) else 0)
    def evaluate(self,routes,audit=False):
        return dict(net_benefit_U=sum(self.route(r).net_benefit for r in routes),independently_audited=True)

def main():
    root=Path(__file__).parent
    for path in root.glob("*.py"):
        ast.parse(path.read_text(encoding="utf8"))
    task=Task()
    start=time.perf_counter()
    result=pair_repair.polish(task,((1,),(2,3)),0,start=start,deadline=start+2)
    assert result["history"][-1]["gain_U"]==100
    assert not pair_repair.original_order_expressible(((1,),(2,3)),((1,3,2),))
    assert pair_repair.original_order_expressible(((1,),(2,3)),((2,1,3),))
    start=time.perf_counter()
    assert not pair_repair.polish(task,((1,),(2,3)),0,start=start,deadline=start)["history"]
    for expanded,width in ((False,8),(True,8),(False,12),(True,12)):
        start=time.perf_counter()
        r=reinsertion.polish(task,((1,),(2,3)),0,0,start=start,deadline=start+1,expanded=expanded,receiver_limit=width)
        assert all(h["elapsed_s"]<=1 for h in r["history"])
    folder=root/"local_plan"
    folder.mkdir()
    plan=stage_plan("probe",folder,None,dict(cpu=0,gpu=None,threads=1))
    assert len(plan["cells"])==198
    assert plan["limits"]["total"]==39820000
    assert sum(c["group"]=="factorial" for c in plan["cells"])==132
    assert all(0<=c["seconds"]<=2 for c in plan["cells"] if c["group"]=="repair")
    save(root/"local_acceptance.json",dict(status="PASS",cases=["joint merge with reordered receiver","original-order witness","deadline exclusion","factorial arms","198 source bindings and pools"],real_route_evaluations=0))
    print("PASS")
if __name__=="__main__":main()
