"""Exercise full iteration records with NumPy operator indices."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import numpy as np

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'run'))
sys.path.insert(0,str(ROOT))
import diagnostic_worker as worker


def main():
    completed=[]
    old_clock=worker.time
    previous_search=sys.modules.get('profit_search')
    sys.modules['profit_search']=SimpleNamespace(check_time=lambda deadline:None)
    worker.time=SimpleNamespace(perf_counter=lambda:2. if completed else 0.)
    class State:
        routes=((1,),)
        def objective(self):return 10.
    class Selector:
        def __init__(self):self.weights=np.array([1.])
        def __call__(self,*args):return np.int64(0),np.int64(0)
        def update(self,*args):pass
    class Engine:
        _rng=np.random.default_rng(7)
        destroy_operators=[('destroy',lambda state,rng:state)]
        repair_operators=[('repair',lambda state,rng:state)]
        def _eval_cand(self,accept,best,current,candidate):
            return best,candidate,SimpleNamespace(name='ACCEPT')
    runtime=SimpleNamespace(iteration_start=lambda i:None,mark=lambda op:None,
        heartbeat=lambda *args:None,iteration_complete=lambda i:completed.append(i))
    state=State()
    bundle=dict(engine=Engine(),best=state,current=state,selector=Selector(),
                accept=SimpleNamespace(_temperature=np.float64(1.)),nominal=20.)
    try:
        trace=worker.advance_until(bundle,SimpleNamespace(origin=0.),1.,1e30,runtime)
        assert len(trace)==1 and type(trace[0]['destroy']) is int and type(trace[0]['repair']) is int
        assert json.loads(json.dumps(trace,allow_nan=False))[0]['state']['best_U']==10.
        assert 'destroy=d, repair=r' in (ROOT/'run/diagnostic_worker.py').read_text()
        result=dict(status='PASS',full_iteration_record=True,numpy_int64_indices=True,
                    strict_json_roundtrip=True,research_data_loaded=False,
                    numerical_retries=0,executed_worker_unchanged=True)
        (ROOT/'trace_serialization_acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result))
    finally:
        worker.time=old_clock
        if previous_search is None:sys.modules.pop('profit_search',None)
        else:sys.modules['profit_search']=previous_search


if __name__=='__main__':main()
