"""Qualify nested 200-customer projections of the existing freight development days."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import sys
from time import perf_counter

HERE=Path(__file__).resolve().parent
V2=HERE.parent
sys.path[:0]=[str(V2/folder) for folder in ('round48','data')]
from admission_dev import FreightDevTask, arc, delivery_day, development_entries
from scale_search import core, new_exact
from jit_sized import dimension_adjusted, load_size_adapter, operation_scope

SIZE=200


def projection(size):
    return dimension_adjusted(delivery_day, (('len(eligible)<100',f'len(eligible)<{size}',1),
                                             ('eligible[:100]',f'eligible[:{size}]',1)))


def create(case,size):
    entry=development_entries()[case]
    prototype=FreightDevTask(case)
    name=case.removesuffix('p100')+f'p{size}'
    nodes,ids,coordinates,eligible=projection(size)(entry['source_delivery_day'])
    if (ids[:101]!=prototype.source_node_ids or eligible!=entry['eligible_requests']
        or nodes[:101]!=prototype.ins['nodes'] or len(set(ids))!=size+1):
        raise ValueError('Expanded development projection is not a nested original request set')

    def original(requested, *, fold, role):
        if requested!=name or fold!=0 or role not in ('external_test','development'):
            raise ValueError('The freight projection is restricted to one declared development task')
        return prototype

    adapter=load_size_adapter()
    factory,_=adapter(None,original,dict(N=size,case=name,nodes=nodes))
    task=factory(name,fold=0,role='development')
    task.ins['name']=name
    points=coordinates[1:]
    geometry=sha256(json.dumps(sorted(points),separators=(',', ':')).encode('utf-8')).hexdigest()
    shared=prototype.ins['geometry_sha256']
    task.ins['geometry_sha256']=geometry
    task.source_node_ids=ids
    task.identity=lambda:dict(case=name,role='development',source_case=case,size=size,N=size,
        source_sha256=entry['raw_sha256'],source_delivery_day=entry['source_delivery_day'],
        source_node_ids=ids,projection_geometry=geometry,mother_geometry=shared,condition=task.condition)
    return task,coordinates


def run(output,cpu):
    core.psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    rows,locations=[],{}
    for case,entry in sorted(development_entries().items()):
        task,coordinates=create(case,SIZE)
        locations[case]=Counter(coordinates[1:])
        error=max(abs(task.ins['distance'][i][j]/arc(coordinates[i],coordinates[j])[0]-1)
                  for i,j in combinations(range(SIZE+1),2) if coordinates[i]!=coordinates[j])
        failed=[]
        for node in range(1,SIZE+1):
            result=task.route((node,))
            if not result.feasible:
                failed.append(dict(source_node=task.source_node_ids[node],reason=result.reason))
        report=dict(identity=task.identity(),country=entry['country'],eligible=entry['eligible_requests'],
                    failed_singletons=failed,projection_relative_error=error)
        if not failed and error<=.001:
            with operation_scope(task):
                initial=task.initial()
                strict=task.evaluate(initial,audit=True)
                split=new_exact()(task,tuple(i for r in initial for i in r))
            if not strict['independently_audited'] or split['strict_U']+1e-6<strict['net_benefit_U']:
                raise ValueError('Nested freight initializer or strict Split failed independent evaluation')
            report.update(status='ADMITTED',initial=initial,initial_audit=strict,
                          split_U=split['strict_U'],split_error_U=split['audit_error_U'])
        else:
            report.update(status='INADMISSIBLE')
        core.write(output/f'{task.ins["name"]}.json',report)
        rows.append(report)
    overlapping=[dict(first=x,second=y,overlap=sum((locations[x]&locations[y]).values()))
                 for x,y in combinations(sorted(locations),2) if locations[x]&locations[y]]
    summary=dict(status='COMPLETE',size=SIZE,cpu=cpu,days=len(rows),confirmation_days_used=0,
                 admitted=sum(r['status']=='ADMITTED' for r in rows),overlapping_development_days=overlapping,
                 wall_s=perf_counter()-started,rows=rows)
    core.write(output/'summary.json',summary)
    print(summary['admitted'],overlapping,[(r['identity']['case'],len(r['failed_singletons'])) for r in rows],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    run(args.output,args.cpu)
