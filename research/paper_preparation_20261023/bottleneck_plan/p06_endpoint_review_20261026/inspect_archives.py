"""Linear algebra and incidence checks on saved vectors; no route scoring."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'

import csv
import json
import math
from pathlib import Path
import numpy as np
from scipy.sparse import load_npz

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
RESULTS=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_skeleton_gap_20261026'
IDENT='rc101_1006_wall60_U_iteration1112'


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def project_arc_incidence(vector,names):
    enabled=sorted(name[1] for col,name in enumerate(names) if name[0]=='enabled' and vector[col]>.5)
    selected={(name[1],name[2],name[3]) for col,name in enumerate(names) if name[0]=='arc' and vector[col]>.5}
    routes=[]
    for slot in enabled:
        arcs=[(i,j) for k,i,j in selected if k==slot]
        successor=dict(arcs)
        assert len(successor)==len(arcs)
        route=[];node=0
        while successor[node]!=-1:
            node=successor[node]
            assert node not in route
            route.append(node)
        assert len(route)+1==len(arcs)
        routes.append(route)
    return routes,selected


def main():
    archive=RESULTS/'p05_5090/download/outputs/contexts'/IDENT
    returned=RESULTS/'p06_5090/download/outputs/contexts'/IDENT
    metadata=read(archive/'model_metadata.json')
    with np.load(archive/'model_arrays.npz',allow_pickle=False) as saved:
        arrays={name:saved[name] for name in saved.files}
    with np.load(archive/'baseline_embedding.npz',allow_pickle=False) as saved:B=saved['x']
    with np.load(returned/'returned_endpoint.npz',allow_pickle=False) as saved:x=saved['x']
    matrix=load_npz(archive/'matrix.npz').tocsc()
    normalized=matrix.copy()
    normalized.data[np.abs(normalized.data)<=1e-9]=0
    normalized.eliminate_zeros()
    strict=read(returned/'endpoint.json')
    baseline=read(returned/'baseline.json')
    info=read(returned/'solver_result.json')
    native=read(returned/'runtime_adoption.json')
    values=[]
    for label,vector,state in (('B',B,baseline),('actual_returned',x,strict)):
        objective=math.fsum(float(c)*float(v) for c,v in zip(arrays['c'],vector))
        dot=float(arrays['c']@vector)
        rv=matrix@vector; nv=normalized@vector
        violation=lambda y:float(max(0.,np.max(arrays['row_lower']-y,initial=0.),np.max(y-arrays['row_upper'],initial=0.)))
        integer=arrays['integrality'].astype(bool)
        routes,arcs=project_arc_incidence(vector,metadata['variables'])
        record=dict(label=label,columns=len(vector),finite=bool(np.all(np.isfinite(vector))),
            archived_cost_dot_vector=dot,fsum_cost_products=objective,nominal_U=metadata['nominal'],
            nominal_minus_linear_cost=metadata['nominal']-objective,
            archived_audited_business_U=state['strict_score']['net_benefit_U'],
            linear_U_minus_archived_audited_U=metadata['nominal']-objective-state['strict_score']['net_benefit_U'],
            original_matrix_max_row_violation=violation(rv),normalized_matrix_max_row_violation=violation(nv),
            original_minus_normalized_activity_max=float(np.max(np.abs(rv-nv),initial=0.)),
            max_bound_violation=float(max(0.,np.max(arrays['lower']-vector,initial=0.),np.max(vector-arrays['upper'],initial=0.))),
            max_integrality_violation=float(np.max(np.abs(vector[integer]-np.rint(vector[integer])),initial=0.)),
            route_count=len(routes),route_set_equals_saved_routes=sorted(map(tuple,routes))==sorted(map(tuple,state['routes'])),
            route_list_equals_saved_routes=routes==state['routes'])
        if label=='actual_returned':
            record['linear_objective_minus_saved_native_info']=objective-info['fun']
            record['vector_projected_routes_equals_returned_routes_json']=routes==read(returned/'returned_routes.json')
        values.append(record)
    categories=[]
    for tag in sorted({name[0] for name in metadata['variables']}):
        cols=[i for i,name in enumerate(metadata['variables']) if name[0]==tag]
        bo=math.fsum(float(arrays['c'][i])*float(B[i]) for i in cols)
        xo=math.fsum(float(arrays['c'][i])*float(x[i]) for i in cols)
        categories.append(dict(tag=tag,columns=len(cols),B_cost=bo,returned_cost=xo,delta_cost=xo-bo,
            changed_columns=int(sum(B[i]!=x[i] for i in cols)),maximum_absolute_value_change=float(max(abs(B[i]-x[i]) for i in cols))))
    _,ba=project_arc_incidence(B,metadata['variables']);_,xa=project_arc_incidence(x,metadata['variables'])
    with (HERE/'changed_arc_incidence.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['slot','from','to','change']);writer.writeheader()
        for k,i,j in sorted(ba-xa):writer.writerow(dict(slot=k,**{'from':i,'to':j},change='removed'))
        for k,i,j in sorted(xa-ba):writer.writerow(dict(slot=k,**{'from':i,'to':j},change='added'))
    result=dict(context=IDENT,status='ARCHIVE_ONLY_ARITHMETIC_COMPLETE',vectors=values,cost_by_variable_tag=categories,
        saved_native_info_objective=info['fun'],start_message=native['native_start_messages'][0],
        difference_returned_linear_cost_minus_B=values[1]['fsum_cost_products']-values[0]['fsum_cost_products'],
        changed_arc_count_removed=len(ba-xa),changed_arc_count_added=len(xa-ba),
        extra_solver_calls=0,extra_native_model_loads=0,extra_route_evaluations=0,original_customer_TXT_reads=0,weights=0,forwards=0,
        imports='NumPy and scipy.sparse archive readers only; no optimizer/model/evaluator imports')
    with (HERE/'vector_evidence.json').open('w',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
