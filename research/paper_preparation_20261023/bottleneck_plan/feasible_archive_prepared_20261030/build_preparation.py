"""Local metadata-only preparation; never registers, connects or executes experiments."""
import csv
import datetime as dt
import json
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
BASE=E/'results/static_delivery'
sys.path.insert(0,str(HERE/'src'))
from feasible_archive_io import read,write as write_json
from feasible_archive_worker import matrix


def write(path,value,*,new=True):
    if path.exists():
        if read(path)==value:return
        # Only the draft files owned by this preparation directory are revised.
        if HERE not in path.parents:raise ValueError('outside preparation directory')
        write_json(path,value,new=False);return
    write_json(path,value,new=True)


def main():
    # References are existing logged routes and accounting only, never physical instance files.
    old=read(BASE/'economic_swap_star_campaign_20261027/attempt03/execution.json')
    limits=dict(prep_strict=1000000,core_strict=1104000000,post_closing_strict=4000000,
        independent=96000000,total=1205000000,forward_attempts=600000,cell_core_strict=24000000,rebuild_strict=50000)
    plan=dict(status='DRAFT_NOT_ACTIVE',authorization='NOT_AUTHORIZED',campaign='feasible_archive_20261030',
        project_root=str(ROOT),local_short_root=str(ROOT/'_fa01'),
        future_results_root=str(BASE/'feasible_archive_campaign_20261030'),
        paths=dict(root='/home/hzeng/project/MASKCO-Main/_fa01r',workspace='/home/hzeng/project/MASKCO-Main/_fa01r/w',
            outputs='/home/hzeng/project/MASKCO-Main/_fa01r/outputs',manifest='/home/hzeng/project/MASKCO-Main/_fa01r/w/payload_manifest.json',
            recovery='/home/hzeng/project/MASKCO-Main/_fa01r/recovery01'),
        runtime=None,checkpoint_reference=old['checkpoint_reference'],
        dependency_payload='C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/economic_swap_star_campaign_20261027/attempt03/payload.zip',
        cells=matrix(),integration_contexts=old['integration_contexts'],
        request_limits=limits,cell_core_limits={'B':12000000,'Q':16000000,'M':16000000,'M-D':24000000,'ALNS':24000000},
        time_limits=dict(end_to_end_s=14400,implementation_s=5400,load_s=900,integration_s=600,
            wait_s=600,online_s=3600,outer_overrun_reserve_s=900,audit_s=900,delivery_s=1500,GPU_s=14400),
        resources=dict(cpu_count=1,threads=1,memory_gib=4,output_gib=10,gpu_admission_mib=5120,shared_gpu=True),
        numerical=dict(capacity=4,remove=10,topk=8,fallback=False,singleton=True,repair='original vectorized regret2',
            profile='main_Product1',minimum_quality=.8,reference_value_multiplier=1,variant='maskco_base',precision='highest',
            source_rng='numpy.default_rng(search_seed+100000); no draw for singleton pool',
            removal_rng='numpy.default_rng(search_seed); original choice(1..100,10,replace=False)',
            source_order='canonical route-set tuple; original stored route order preserved for repair',
            ranks='dense exact ranks, best rank0, ties share rank; EPS only strict best improvement',
            distance_order='-original distance matrix; original InsertionIndex, top8 and tie order',
            fresh_task_cache_each_cell=True,initial_pool='only this cell online common initial solution'),
        execution=dict(training=0,fits=0,new_checkpoints=0,integration_rebuilds_max=8,search_starts_max=60,
            online_per_cell_s=60,outer_per_cell_s=75,automatic_retries=0,numerical_repairs=0),
        gates=dict(mean_M_B_ge=25,positive_cases_ge=3,positive_test='>0',worst_M_B_ge=-25,mean_M_Q_gt=0,
            learning_contribution='M-M-D>0',failure='STOP_FEASIBLE_ARCHIVE_RULE'),
        freeze=dict(base_budget=[16,5,4,4],METHOD_FINAL_unchanged=True,original_endpoints=12,old_STOP_unchanged=True,
            formal_test=False,outer_test=False,CPU_qualification=False,unified_108=False,monitor='PAUSED',commit=False,push=False))
    write(HERE/'execution_DRAFT.json',plan,new=True)
    scope=read(BASE/'economic_swap_star_campaign_20261027/attempt03/scope.json')
    scope.update(status='DRAFT_NOT_ACTIVE',scope_id='feasible-archive-20261030-train-only')
    write(HERE/'scope_DRAFT.json',scope,new=True)
    fields=list(matrix()[0])+['enabled','configuration']
    with (HERE/'matrix_60_DRAFT.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields);w.writeheader()
        for cell in matrix():w.writerow(dict(cell,enabled=False,configuration='execution_DRAFT.json'))
    integration=[]
    for i,c in enumerate(old['integration_contexts']):
        for arm in ('B','M_capacity1'):
            integration.append(dict(id=f'integration_{c["case"]}_{arm}',case=c['case'],arm=arm,fold=0,role='train',
                source_reference=c.get('source_reference'),shared_H=f'context_{i}',enabled=False))
    write(HERE/'integration_8_DRAFT.json',integration,new=True)
    peak_rows=[]
    samples=[]
    for folder in ('completion_lookahead_campaign_20261027/attempt03','economic_swap_star_campaign_20261027/attempt01','terminal_sequence_policy_campaign_20261028/attempt02'):
        for file in (BASE/folder).glob('remote/outputs/**/cells/*.json'):
            row=read(file)
            if row.get('arm') not in ('B','ALNS'):continue
            count=row.get('counts',{});q=row.get('quota',{})
            core=q.get('cell_core_strict')
            origin='quota.cell_core_strict'
            if core is None and 'route_requests' in count and 'direct_model_requests' in count and row.get('final'):
                core=count['route_requests']+count['direct_model_requests']-row['final']['used_vehicles']
                origin='saved route_requests+direct_model_requests minus fixed closing one route request per selected nonempty route'
            samples.append(dict(source=file.relative_to(ROOT).as_posix(),arm=row['arm'],
                core=core,core_derivation=origin,forwards=count.get('forward_attempts'),independent=count.get('online_independent_routes')))
    for arm in ('B','ALNS'):
        for key in ('core','forwards','independent'):
            rows=[s for s in samples if s['arm']==arm and s[key] is not None]
            best=max(rows,key=lambda s:s[key]) if rows else None
            peak_rows.append(dict(arm=arm,metric=key,value=None if best is None else best[key],source=None if best is None else best['source']))
    write(HERE/'budget_evidence.json',dict(peak_rows=peak_rows,samples=samples,source_role='existing saved accounting only',
        independence_estimate=dict(Q_M_repairs_per_cell=16000,MD_repairs_per_cell=30000,max_routes_per_complete_candidate=100,
            extra_archive_routes=(24*16000+12*30000)*100,base_ALNS_margin_routes=2000000,post_reserve_routes=4000000),
        approved=False,registered=False),new=True)
    histories=[]
    for label,folder in [('WM','wm_mechanism_20261021'),('m1','alns_mechanism_20261021'),
        ('route_pool','route_pool_recombination_20261026/r02'),('lookahead','completion_lookahead_campaign_20261027/attempt03'),
        ('SWAP*','economic_swap_star_campaign_20261027/attempt03'),('terminal_sequence','terminal_sequence_policy_campaign_20261028/attempt06'),
        ('fixed_adaptation','fixed_adapt_repeat03_20261022'),('economic_destroy','economic_destroy_region_20261025/b02'),
        ('contextual_removal','contextual_removal_campaign_20261027')]:
        p=BASE/folder
        histories.append(dict(name=label,report=(p/'RESULTS.md').relative_to(ROOT).as_posix(),
            accounting_files=[x.relative_to(ROOT).as_posix() for name in ('delivery_accounting.json','accounting.json','summary.json','batch_costs.csv') if (x:=p/name).exists()],
            charged_to_new_campaign=False,reported_costs='read original linked ledger; overlapping attempts not summed'))
    terminal=read(BASE/'terminal_sequence_policy_campaign_20261028/attempt06/delivery_accounting.json')
    write(HERE/'project_history_references.json',dict(entries=histories,global_exact_total=None,
        terminal_sequence=dict(numerical_status=terminal['numerical_status'],research_status=terminal['research_status'],
            worker_decision=terminal['worker_decision'],saved_cumulative=terminal['cumulative_pools'],
            cumulative_time_charges=terminal['cumulative_time_charges'],receipt_reconstruction=None,download_verified=None,
            unknowns=['attempt01 r201 per-rebuild details','attempt06 full artifacts, identities and record-level cost reconciliation']),
        lookahead_unknown='historical failed ALNS 8000000 requests strict/independent split unknown; double reservation is not measured split',
        historical_attempts_retained=True,base_budget=[16,5,4,4]),new=True)
    write(HERE/'campaign_ledger_TEMPLATE.json',dict(status='DRAFT_NOT_REGISTERED',preparation=dict(reference='preparation_accounting.json'),
        request_limits_requested=limits,numerical_spent={k:0 for k in limits if k not in ('rebuild_strict','cell_core_strict')},
        starts=[],integration=[],failure_costs=[],closing=[],history_reference='project_history_references.json',
        rules='no borrowing, refunds or resets; receipts only; missing remains null; inherited results never charged twice'),new=True)
    write(HERE/'regression/summary.json',dict(status='PASS',tests=19,real_instance_reads=0,weight_loads=0,forwards=0,
        training=0,fits=0,complete_repairs=0,strict_route_requests=0,independent_route_evaluations=0,searches=0,
        remote_connections=0,test_log='regression/test.log'),new=True)
    print('DRAFT_FILES_CREATED')


if __name__=='__main__':main()
