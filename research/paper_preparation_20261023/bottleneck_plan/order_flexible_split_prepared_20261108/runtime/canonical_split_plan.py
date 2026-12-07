"""One disabled 380-cell OFS plan, using archived identities without data scoring."""
from collections import Counter
import copy,csv,datetime as dt
from pathlib import Path,PurePosixPath
from canonical_split_runtime import read,write
from ofs_budget import ARMS,GLOBAL,STAGES,CELL,POST,STATE_LIMIT

TOKEN='AUTHORIZED_ORDER_FLEXIBLE_SPLIT_ONCE'
WARM={0:'r101'}
TIME_LIMITS=dict(preparation=5400,transport_load=1800,online_nominal=22800,
    closure=7200,shared=6000,total=43200,cell_outer=68)
RECIPE=dict(version='OFS_FIXED_20261108',canonical='S_C',short_segment_max=4,
    P='fixed actual C cuts; permutations within those segments only',
    E='joint continuous-set domain; lexicographic (i,j) refinement',
    J='same joint domain; floating economic bound priority, no hard pruning',
    permutation_order='original reused, then lexicographic customer tuples',
    opportunities=8,incremental_window_s=0.5,online_s=60,improvement_tolerance_U=1e-7,
    cross_unit_cache=False,extra_backbone_forwards=0,certified_gap='UNKNOWN',
    gates=dict(RC_J_C_U=25,RC_improved=10,RC_worst_U=-25,R_J_C_min_U=0,
        equal_J_P_strict_positive=True,equal_J_E_strict_positive=True,efficiency_gate=False))


def paths(project):
    local=Path(project).resolve();remote=PurePosixPath('/home/hzeng/project/MASKCO-Main/_ofs01r')
    return dict(root=str(remote),workspace=str(remote/'w'),outputs=str(remote/'outputs'),
        recovery=str(remote/'recovery'),manifest=str(remote/'w/payload_manifest.json'),
        local_attempt=str(local/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01'),
        local_recovered=str(local/'_ofs01/recovered'))


def archived_usage(project):
    root=Path(project);out=root/'_rds02/recovered/outputs'
    old=root/'_rds01/recovered/outputs'
    keys=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')
    by_arm={};rows=[];post_by_arm={}
    for directory in sorted((out/'cells').iterdir()):
        receipt=read(directory/'receipt.json');identity=read(directory/'identity.json')
        arm=identity['display_arm'];cost=receipt['cost'];rows.append(dict(id=identity['id'],arm=arm,cost=cost))
        group=by_arm.setdefault(arm,dict(cells=0,total={k:0 for k in keys},maximum={k:0 for k in keys}))
        group['cells']+=1
        for k in keys:group['total'][k]+=cost[k];group['maximum'][k]=max(group['maximum'][k],cost[k])
        post=read(out/'audit'/(identity['id']+'_receipt.json'))
        pg=post_by_arm.setdefault(arm,dict(total={k:0 for k in keys},maximum={k:0 for k in keys},maximum_states=0))
        for k in keys:pg['total'][k]+=post['cost'][k];pg['maximum'][k]=max(pg['maximum'][k],post['cost'][k])
        pg['maximum_states']=max(pg['maximum_states'],post['states'])
    if len(rows)!=304 or {k:v['cells'] for k,v in by_arm.items()}!={'C':76,'M':76,'J':76,'ALNS':76}:
        raise ValueError('archived 304 effective slots')
    return dict(effective_searches=rows,by_arm=by_arm,post_by_arm=post_by_arm,
        inherited_C=read(old/'cells/RDS_f0_r101_8300_C/receipt.json')['cost'],
        historical_failed_M=read(old/'cells/RDS_f0_r101_8300_M/receipt.json')['cost'],
        old_load=read(old/'loads/f0_r0.json')['cost'],new_load=read(out/'loads/f0_r0.json')['cost'],
        stage_a=read(root/'research/paper_preparation_20261023/bottleneck_plan/route_dispersal_economic_split_20261107/stage_a/summary.json')['quota'],
        completed_batch=read(root/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/report/summary.json')['combined_cost'],
        historical_activity=read(root/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/final_close.json'),
        transfer_to_new_budget=0)


def validate(plan,*,authorized=False):
    if plan['schema']!='order-flexible-split-v1' or plan['limits']!=GLOBAL or plan['time_limits']!=TIME_LIMITS:raise ValueError('OFS plan/budget identity')
    if any(plan[k]!=v for k,v in (('recipe',RECIPE),('stage_limits',STAGES),('cell_limits',CELL),('post_limits',POST),('state_limits',STATE_LIMIT))):raise ValueError('fixed recipe/phase budgets')
    cells=plan['cells']
    if len(cells)!=380 or len({c['id'] for c in cells})!=380:raise ValueError('380 unique slots')
    if Counter(c['arm'] for c in cells)!=Counter({a:76 for a in ARMS}):raise ValueError('arm count')
    if Counter(c['geometry'] for c in cells)!=Counter(R=230,RC=150):raise ValueError('geometry count')
    for b in range(76):
        group=cells[b*5:b*5+5]
        if tuple(c['arm'] for c in group)!=ARMS[b%5:]+ARMS[:b%5]:raise ValueError('balanced fixed rotation')
        if len({(c['case'],c['search_seed']) for c in group})!=1:raise ValueError('paired block')
    for i,c in enumerate(cells,1):
        if (c['order'],c['fold'],c['role'],c['online_seconds'])!=(i,0,'train',60) or c['search_seed'] not in (8300,8301):raise ValueError('slot identity')
        if c['arm']!='ALNS' and c['checkpoint_id']!='f0_r0':raise ValueError('checkpoint binding')
    cp=plan['checkpoints']['f0_r0']
    if (cp['train_seed'],cp['steps'])!=(2000,1440):raise ValueError('frozen endpoint')
    if any(not PurePosixPath(plan['paths'][k]).is_absolute() or '\\' in plan['paths'][k] for k in ('root','workspace','outputs','recovery')):raise ValueError('POSIX paths')
    if authorized:
        if plan['authorization']!=TOKEN or plan['enabled'] is not True:raise ValueError('explicit future authorization required')
        if not all(c['enabled'] and c['authorization']==TOKEN for c in cells):raise ValueError('disabled cell')
        if plan['runtime']['threads']!=1:raise ValueError('single thread required')
        if plan['scope_file']!=str(PurePosixPath(plan['paths']['workspace'])/'scope.json'):raise ValueError('absolute remote scope path')
        if plan['worker_remaining_s']<=380*60+3600:raise ValueError('matrix and audit reserve')
    elif plan['enabled'] or plan['authorization']!='NOT_AUTHORIZED':raise ValueError('preparation must remain disabled')
    return 'PASS_LOCAL_OFS_PLAN'


def build(project,preflight,prepared):
    project,prepared=Path(project).resolve(),Path(prepared).resolve()
    prior=read(project/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_dispersal_economic_split_20261107/attempt02/execution.json')
    cp=copy.deepcopy(prior['checkpoints']['f0_r0']);cases={}
    catalog=project/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json'
    selected=next(c for c in read(catalog)['checkpoints'] if c['id']=='f0_r0')
    if any(cp[k]!=v for k,v in selected.items()):raise ValueError('checkpoint catalog identity differs')
    for c in prior['cells']:cases[c['case']]=c['geometry']
    cells=[]
    for case,geo in cases.items():
        for seed in (8300,8301):
            b=len(cells)//5
            for arm in ARMS[b%5:]+ARMS[:b%5]:
                display=dict(zip(ARMS,('C','P','E','J','ALNS')))[arm]
                cells.append(dict(id=f'OFS_f0_{case}_{seed}_{display}',source_slot_id=f'fold0_train_{case}_{seed}_{display}',
                    order=len(cells)+1,block=b,case=case,geometry=geo,fold=0,role='train',arm=arm,display_arm=display,
                    search_seed=seed,training_repeat=0 if arm!='ALNS' else '',checkpoint_id='f0_r0' if arm!='ALNS' else '',
                    checkpoint_directory=cp['remote_directory'] if arm!='ALNS' else '',online_seconds=60,outer_seconds=68,
                    maximum_split_triggers=0 if arm=='ALNS' else 8,enabled=False,authorization='NOT_AUTHORIZED'))
    p=paths(project)
    plan=dict(schema='order-flexible-split-v1',status='PREPARED_NOT_AUTHORIZED',enabled=False,authorization='NOT_AUTHORIZED',
        stage='DEVELOP',recipe=RECIPE,project=str(project),paths=p,cells=cells,checkpoints={'f0_r0':cp},runtime=None,
        worker_entry=str(PurePosixPath(p['workspace'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py'),
        session='order_flexible_split_20261108_once',dependency_payload=prior['dependency_payload'],
        checkpoint_catalog_source=str(catalog),
        source_instances=prior['source_instances'],limits=GLOBAL,stage_limits=STAGES,time_limits=TIME_LIMITS,
        cell_limits=CELL,post_limits=POST,state_limits=STATE_LIMIT,search_starts_max=380,load_sessions_max=1,
        preparation_actual_s=None,prior_activity_s=None,worker_remaining_s=None,transport_spent_s=None,
        scope_file=str(prepared/'scope_DISABLED.json'),monitor='PAUSED',formal_tests=False,training=0,commit=False,push=False)
    metadata=read(cp['local_metadata'])
    scope=dict(schema='static-profit-scope-v1',status='DRAFT_NOT_AUTHORIZED',scope_id=plan['session'],
        allowed=[dict(fold=0,role='train',case=c) for c in cases],operations=['initialize','infer','warmup','search'],
        artifacts=[dict(path=str(PurePosixPath(cp['remote_directory'])/'checkpoint.json'),kind='checkpoint',
            sha256=cp['metadata_sha256'],tasks=metadata['metadata']['training_tasks'])])
    validate(plan);write(prepared/'plan_DISABLED.json',plan,new=True);write(prepared/'scope_DISABLED.json',scope,new=True)
    write(prepared/'recipe_DISABLED.json',RECIPE,new=True)
    write(prepared/'HISTORICAL_COST_BASIS.json',archived_usage(project),new=True)
    with (prepared/'matrix_380_DISABLED.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(cells[0]));writer.writeheader();writer.writerows(cells)
    return plan,scope


def activate(draft,scope,*,authorization,runtime,preparation_actual_s,start,remaining_s=None,transport_spent_s=0.):
    if authorization!=TOKEN:raise ValueError('future explicit authorization required')
    validate(draft);plan,scope=copy.deepcopy(draft),copy.deepcopy(scope)
    available=43200-preparation_actual_s if remaining_s is None else remaining_s
    plan.update(status='AUTHORIZED',enabled=True,authorization=TOKEN,runtime=runtime,
        preparation_actual_s=preparation_actual_s,prior_activity_s=preparation_actual_s,
        worker_remaining_s=available-3600,transport_spent_s=transport_spent_s,
        active_start_utc=start.isoformat(),scope_file=str(PurePosixPath(plan['paths']['workspace'])/'scope.json'))
    for c in plan['cells']:c.update(enabled=True,authorization=TOKEN)
    scope['status']='ACTIVE_ACCESS_POLICY';validate(plan,authorized=True);return plan,scope
