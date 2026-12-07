"""Disabled fixed 304-cell route-block development plan."""
from collections import Counter
import copy,csv
from pathlib import Path,PurePosixPath
from canonical_split_runtime import read,write
from rbs_budget import ARMS,GLOBAL,STAGES,CELL,POST,STATE_LIMIT

TOKEN='AUTHORIZED_RBS_FIXED_20261109_RESUME_ONCE'
WARM={0:'r101'}
TIME_LIMITS=dict(preparation=5400,transport_load=1800,online_nominal=18240,
    cell_outer_additional=2432,remote_audit=3600,local_recovery_report=3600,
    closure=7200,shared=928,total=36000,cell_outer=68)
RECIPE=dict(version='RBS_FIXED_20261109',canonical='S_C',move='one whole directed route block relocation',
    pool=dict(distance_top=8,remaining_uniform=8,replace=False,tie='full customer sequence lexicographic'),
    D_block='complete economic Split in descending distance-score order',
    G_block='positive complete economic scores first; all other candidates in distance order',
    economic_score='sum(pair Split gain over added directed adjacencies) minus sum over removed adjacencies',
    pair_subset_only=True,internal_order_unchanged=True,virtual_end_blocks=False,
    rng=dict(fields=['case_index','search_seed','trigger_ordinal','purpose'],pool_purpose=1,scoring_purpose=2,arm_in_seed=False),
    opportunities=8,incremental_window_s=.5,scoring_window_s=.15,online_s=60,
    improvement_tolerance_U=1e-7,cross_unit_cache=False,extra_backbone_forwards=0,
    gates=dict(RC_G_C_U=25,RC_improved=10,RC_worst_U=-25,R_G_C_min_U=0,
               equal_G_D_strict_positive=True,actual_economic_priority_exposure=True))


def paths(project):
    local=Path(project).resolve();remote=PurePosixPath('/home/hzeng/project/MASKCO-Main/_rbs01r')
    return dict(root=str(remote),workspace=str(remote/'w'),outputs=str(remote/'outputs'),
        recovery=str(remote/'recovery'),manifest=str(remote/'w/payload_manifest.json'),
        local_attempt=str(local/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/route_block_economic_split_20261109/attempt01'),
        local_recovered=str(local/'_rbs01/recovered'))


def archived_usage(project):
    root=Path(project);prior=root/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/order_flexible_split_20261108/attempt01'
    out=root/'_ofs01/recovered/outputs';by={};post={};rows=[]
    for d in sorted((out/'cells').iterdir()):
        c=read(d/'identity.json');r=read(d/'receipt.json');a=c['display_arm'];rows.append(dict(id=c['id'],arm=a,cost=r['cost']))
        group=by.setdefault(a,dict(cells=0,total={k:0 for k in r['cost']},maximum={k:0 for k in r['cost']}))
        group['cells']+=1
        for k,v in r['cost'].items():group['total'][k]+=v;group['maximum'][k]=max(group['maximum'][k],v)
        au=read(out/'audit'/(c['id']+'_receipt.json'));g=post.setdefault(a,dict(total={k:0 for k in r['cost']},maximum={k:0 for k in r['cost']},maximum_states=0))
        for k,v in au['cost'].items():g['total'][k]+=v;g['maximum'][k]=max(g['maximum'][k],v)
        g['maximum_states']=max(g['maximum_states'],au['states'])
    if len(rows)!=380 or any(g['cells']!=76 for g in by.values()):raise ValueError('completed OFS cost provenance')
    return dict(source=str(prior),by_arm=by,post_by_arm=post,effective_searches=rows,
        load=read(out/'loads/f0_r0.json')['cost'],combined_cost=read(prior/'report/summary.json')['accounting']['known_receipt_totals'],
        closed_activity=read(prior/'delivery_close.json'),transferred_cost_s=0,
        historical_failed_searches=0,comment='OFS complete batch; older campaign costs retain their own identity and are not debited here')


def validate(plan,*,authorized=False):
    if plan['schema']!='route-block-split-v1' or plan['limits']!=GLOBAL or plan['time_limits']!=TIME_LIMITS:raise ValueError('RBS fixed budget identity')
    if any(plan[k]!=v for k,v in [('recipe',RECIPE),('stage_limits',STAGES),('cell_limits',CELL),('post_limits',POST),('state_limits',STATE_LIMIT)]):raise ValueError('fixed recipe/phase budgets')
    cells=plan['cells']
    if len(cells)!=304 or len({c['id'] for c in cells})!=304:raise ValueError('304 unique cells')
    if Counter(c['arm'] for c in cells)!=Counter({a:76 for a in ARMS}):raise ValueError('four balanced arms')
    if Counter(c['geometry'] for c in cells)!=Counter(R=184,RC=120):raise ValueError('geometry count')
    identities=plan['case_identities']
    if len(identities)!=38 or len({c['case'] for c in identities})!=38:raise ValueError('case identity')
    for b in range(76):
        group=cells[b*4:b*4+4];identity=identities[b//2]
        if tuple(c['arm'] for c in group)!=ARMS[b%4:]+ARMS[:b%4]:raise ValueError('fixed four-arm rotation')
        if any((c['case'],c['geometry'],c['case_index'],c['search_seed'])!=(identity['case'],identity['geometry'],b//2,8400+b%2) for c in group):raise ValueError('paired case/seed block')
    for i,c in enumerate(cells,1):
        if (c['order'],c['fold'],c['role'],c['online_seconds'],c['outer_seconds'])!=(i,0,'train',60,68):raise ValueError('timed slot identity')
        if c['arm']!='ALNS' and c['checkpoint_id']!='f0_r0':raise ValueError('checkpoint binding')
    cp=plan['checkpoints']['f0_r0']
    if (cp['train_seed'],cp['steps'])!=(2000,1440):raise ValueError('frozen checkpoint endpoint')
    for value in [*(plan['paths'][k] for k in ('root','workspace','outputs','recovery','manifest')),plan['worker_entry'],cp['remote_directory']]:
        if not PurePosixPath(value).is_absolute() or '\\' in value:raise ValueError('remote POSIX absolute path')
    if authorized:
        if plan['authorization']!=TOKEN or plan['enabled'] is not True:raise ValueError('explicit future authorization required')
        if not all(c['enabled'] and c['authorization']==TOKEN for c in cells):raise ValueError('disabled cell')
        if plan['runtime']['threads']!=1:raise ValueError('single thread required')
        if plan['scope_file']!=str(PurePosixPath(plan['paths']['workspace'])/'scope.json'):raise ValueError('remote scope path')
        if plan['worker_remaining_s']<(117 if plan.get('resume') else 304)*68+3600:raise ValueError('remaining matrix and remote audit reserve')
    elif plan['enabled'] or plan['authorization']!='NOT_AUTHORIZED':raise ValueError('preparation remains disabled')
    return 'PASS_LOCAL_RBS_PLAN'


def build(project,preflight,prepared):
    project,prepared=Path(project).resolve(),Path(prepared).resolve()
    prior=read(project/'research/paper_preparation_20261023/bottleneck_plan/order_flexible_split_prepared_20261108/plan_DISABLED.json')
    cp=copy.deepcopy(prior['checkpoints']['f0_r0']);cases={}
    catalog=Path(prior['checkpoint_catalog_source'])
    source=next(c for c in read(catalog)['checkpoints'] if c['id']=='f0_r0')
    if any(cp[k]!=v for k,v in source.items()):raise ValueError('f0_r0 catalog mapping')
    for c in prior['cells']:cases[c['case']]=c['geometry']
    cells=[]
    for ci,(case,geo) in enumerate(cases.items()):
        for seed in (8400,8401):
            b=len(cells)//4
            for arm in ARMS[b%4:]+ARMS[:b%4]:
                display=dict(zip(ARMS,('C','D_block','G_block','ALNS')))[arm]
                cells.append(dict(id=f'RBS_f0_{case}_{seed}_{display}',source_slot_id=f'fold0_train_{case}_{seed}_{display}',
                    order=len(cells)+1,block=b,case=case,case_index=ci,geometry=geo,fold=0,role='train',arm=arm,display_arm=display,
                    search_seed=seed,training_repeat=0 if arm!='ALNS' else '',checkpoint_id='f0_r0' if arm!='ALNS' else '',
                    checkpoint_directory=cp['remote_directory'] if arm!='ALNS' else '',online_seconds=60,outer_seconds=68,
                    maximum_split_triggers=0 if arm=='ALNS' else 8,enabled=False,authorization='NOT_AUTHORIZED'))
    p=paths(project)
    plan=dict(schema='route-block-split-v1',status='PREPARED_NOT_AUTHORIZED',enabled=False,authorization='NOT_AUTHORIZED',
        stage='DEVELOP',recipe=RECIPE,project=str(project),paths=p,cells=cells,case_identities=[dict(case=c,geometry=g) for c,g in cases.items()],
        checkpoints={'f0_r0':cp},runtime=None,
        worker_entry=str(PurePosixPath(p['workspace'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/canonical_split_entry.py'),
        session='route_block_economic_split_20261109_once',dependency_payload=prior['dependency_payload'],
        checkpoint_catalog_source=str(catalog),source_instances=prior['source_instances'],limits=GLOBAL,stage_limits=STAGES,time_limits=TIME_LIMITS,
        cell_limits=CELL,post_limits=POST,state_limits=STATE_LIMIT,search_starts_max=304,load_sessions_max=1,
        preparation_actual_s='UNKNOWN',prior_activity_s=None,worker_remaining_s=None,transport_spent_s=None,
        scope_file=str(prepared/'scope_DISABLED.json'),monitor='PAUSED',formal_tests=False,training=0,commit=False,push=False)
    metadata=read(cp['local_metadata'])
    scope=dict(schema='static-profit-scope-v1',status='DRAFT_NOT_AUTHORIZED',scope_id=plan['session'],
        allowed=[dict(fold=0,role='train',case=c) for c in cases],operations=['initialize','infer','warmup','search'],
        artifacts=[dict(path=str(PurePosixPath(cp['remote_directory'])/'checkpoint.json'),kind='checkpoint',
            sha256=cp['metadata_sha256'],tasks=metadata['metadata']['training_tasks'])])
    validate(plan);write(prepared/'plan_DISABLED.json',plan,new=True);write(prepared/'scope_DISABLED.json',scope,new=True)
    write(prepared/'recipe_DISABLED.json',RECIPE,new=True);write(prepared/'HISTORICAL_COST_BASIS.json',archived_usage(project),new=True)
    with (prepared/'matrix_304_DISABLED.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(cells[0]));w.writeheader();w.writerows(cells)
    return plan,scope


def activate(draft,scope,*,authorization,runtime,prior_activity_s,start,remaining_s=None,transport_spent_s=0.):
    if authorization!=TOKEN:raise ValueError('future explicit authorization required')
    validate(draft);plan,scope=copy.deepcopy(draft),copy.deepcopy(scope)
    available=36000-prior_activity_s if remaining_s is None else remaining_s
    plan.update(status='AUTHORIZED',enabled=True,authorization=TOKEN,runtime=runtime,prior_activity_s=prior_activity_s,
        worker_remaining_s=available-3600,transport_spent_s=transport_spent_s,
        active_start_utc=start.isoformat(),scope_file=str(PurePosixPath(plan['paths']['workspace'])/'scope.json'))
    for c in plan['cells']:c.update(enabled=True,authorization=TOKEN)
    scope['status']='ACTIVE_ACCESS_POLICY';validate(plan,authorized=True);return plan,scope
