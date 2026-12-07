"""Fixed-group matched-cost evaluation of the native prefix dominance rule."""
from collections import Counter
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
import time
import traceback

import numpy as np

from kernel import EPS,save
from native_kernel import Native,groups,qualify
from tail_kernel import Quota


def main(workspace,out):
    start=time.perf_counter()
    quota=Quota()
    native=Counter()
    completed,active=0,None
    try:
        plan=json.loads((workspace/'plan.json').read_text())
        sys.path.insert(0,str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
        from action_calibration_search import Meter
        from experiment_scope import Scope,require_operation,restricted_scope
        from ofs_accounting import instrument
        from profit_core import ProfitTask

        scope=Scope.from_dict(json.loads((workspace/'scope.json').read_text()))
        with restricted_scope(scope),(out/'records.jsonl').open('x',encoding='utf8') as stream:
            require_operation('search')
            for row in plan['sources']:
                active=row['id']
                task=ProfitTask(row['case'],fold=0,role='train')
                identity=task.identity()
                if any(identity[k]!=v for k,v in row['task'].items()):
                    raise ValueError('source identity')
                model=task.model
                m=Native(workspace/'regroup.so',task.ins['distance'],np.asarray(task.ins['nodes'])[:,3:7],
                         [task.c['routing']['speed_km_per_min'],model.rate,model.minimum,model.price,
                          task.c['money']['distance_U_per_km'],model.cold,task.c['routing']['capacity_kg']])
                routes=tuple(map(tuple,row['routes']))
                selected=[g for g in groups(task,routes,True,time.perf_counter()+1)
                          if len(g)==3 and sum(len(routes[i]) for i in g)<=12][:4]
                if len(selected)!=4:
                    raise ValueError('missing fixed component groups')
                before=quota.operations.copy()
                with ExitStack() as stack:
                    cached=instrument(task,quota,Meter(),stack)
                    base=task.evaluate(routes,audit=True)
                    if abs(base['net_benefit_U']-row['u55'])>EPS:
                        raise ValueError('archive score')
                    costs=[task.route(r).net_benefit for r in routes]
                    setup=dict(quota.operations-before)
                    for g in selected:
                        ordered=sorted(g,key=routes.__getitem__)
                        local=tuple(routes[i] for i in ordered)
                        values=tuple(costs[i] for i in ordered)
                        old=math.fsum(values)
                        rest=tuple(r for i,r in enumerate(routes) if i not in g)
                        results=[]
                        for labelled in ((False,True) if completed%2==0 else (True,False)):
                            cached.cache_clear()
                            before=quota.operations.copy()
                            t=time.perf_counter()
                            new,u,stats=m.solve(local,values,2_000_000,labelled,.5)
                            elapsed=time.perf_counter()-t
                            native.update(stats)
                            if not new:
                                if not stats['native_truncated']:
                                    raise ValueError('closed domain must contain the input coverage')
                                new,u=local,old
                            final=task.evaluate(rest+new,audit=True)
                            if abs(final['net_benefit_U']-(base['net_benefit_U']+u-old))>EPS:
                                raise ValueError('frozen audit and native cover disagree')
                            results.append(dict(labelled=labelled,u=u,wall_s=elapsed,stats=stats,
                                costs=dict(quota.operations-before),routes=new,score=final))
                        x,y=results
                        if not (x['stats']['native_truncated'] or y['stats']['native_truncated']) and abs(x['u']-y['u'])>EPS:
                            raise ValueError('closed fixed-domain objectives differ')
                        stream.write(json.dumps(dict(id=active,case=row['case'],seed=row['seed'],geometry=row['geometry'],
                            group=g,source=local,setup=setup,results=results,cumulative=dict(quota.operations)),
                            allow_nan=False)+'\n')
                        stream.flush()
                        setup={}
                        completed+=1
        save(out/'completion.json',dict(status='COMPLETE',groups=completed,strict=dict(quota.operations),
            native=dict(native),elapsed_s=time.perf_counter()-start))
    except BaseException:
        save(out/'failure.json',dict(status='NOT_COMPLETE',source=active,complete=completed,strict=dict(quota.operations),
            native=dict(native),error=traceback.format_exc()))
        raise


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))
