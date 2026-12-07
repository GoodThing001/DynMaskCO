"""Independent paired-teacher result audit. Never trains or starts searches."""
import argparse
import json
import math
from pathlib import Path
import statistics
from unittest.mock import patch
import numpy as np
from teacher4_pair_study import E,ROOT,O,PLAN,TRAIN,FOUR,L,read,save,sha,csvout,CASES
from teacher4_pair import compare_teacher_rows,INDICES
from experiment_scope import Scope,restricted_scope
from profit_core import ProfitTask,partial_batch
from gvns_replay_engineering import independent_components

D=L/'outputs/pair'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--verify',action='store_true');args=parser.parse_args()
    plan=read(PLAN);assert sha(PLAN)==PLAN.with_suffix('.sha256').read_text().split()[0]
    for n,h in plan['source_sha256'].items():assert sha(E/'scripts/static_profit'/n)==h,n
    for arm,p in plan['teacher_files'].items():assert sha(E/p)==plan['teacher_file_sha256'][arm]
    direct=compare_teacher_rows(read(E/plan['teacher_files']['control']),read(E/plan['teacher_files']['candidate']))
    assert direct==plan['teacher_comparison']
    manifest=read(L/'output_manifest.json')
    for name,h in manifest.items():
        if name.endswith('/weights.npz') or name.endswith('/optimizer.npz'):continue
        assert sha(L/name)==h,name
    if int((L/'run.exit').read_text())!=0 or not (D/'completion.json').exists():
        missing=[i for i in range(16) if not (D/f'cell_{i:02d}.json').exists()]
        failure=read(D/'failure.json') if (D/'failure.json').exists() else {'error':'external timeout/exit before completion'}
        report=dict(status='INCOMPLETE_STOP_NO_RETRY',exit_code=int((L/'run.exit').read_text()),missing_cells=missing,failure=failure,
            new_validation=0,parent_used=12,next_execution_authorized=False)
        if not args.verify:save(O/'audit.json',report)
        print(json.dumps(report));return
    complete=read(D/'completion.json');paired=read(D/'paired_data.json')
    assert complete['cells']==16 and complete['optimizer_updates']==2880 and complete['diagnostic_forwards']==128
    assert complete['extra_warmup_forwards']==2 and complete['total_worker_s']<=5400
    assert paired['teacher_comparison']==direct and paired['sample_indices']==plan['schedule']
    assert paired['exposure']==dict(zip(map(str,INDICES),(6,7,6,7)))
    rng=np.random.default_rng(1000)
    assert paired['masks']==[[int(x) for x in rng.choice(np.arange(1,101),20,replace=False)] for _ in range(1440)]
    training=[read(D/f'{arm}_training.json') for arm in ('control','candidate')]
    assert training[0]['initial_parameters']==training[1]['initial_parameters']
    assert paired['batch_comparison']['unchanged_teacher_steps']==1414
    for r in training:
        assert r['steps']==1440 and r['elapsed_s']<=1800 and r['matmul_precision']=='default' and r['extra_optimizer_updates']==0
        assert len(r['losses'])==1440 and [row['step'] for row in r['losses']]==list(range(1,1441))
        assert [row['teacher_index'] for row in r['losses']]==plan['schedule']
        arm=r['arm'];meta=read(D/arm/'checkpoint/checkpoint.json')
        assert meta['steps']==1440 and meta['model']==dict(variant='maskco_base',profile='maskco_256',seed=1000)
        assert all(x['fold']==0 and x['role']=='train' for x in meta['metadata']['training_tasks'])
        assert meta['metadata']['teacher_file_sha256']==plan['teacher_file_sha256'][arm]
        for name,h in meta['files'].items():assert manifest[f'outputs/pair/{arm}/checkpoint/{name}']==h
    diagnostics=[];groups=[]
    # Both models' metrics are recomputed against each identical, old common label tensor.
    for i,spec in enumerate(plan['diagnostic_runs']):
        assert spec['case'] in CASES
        path=E/spec['source'];assert sha(path)==spec['sha256']
        with np.load(path) as z:data={k:z[k].copy() for k in z.files}
        for arm in ('control','candidate'):
            r=read(D/'diagnostic'/f'{arm}_{i:02d}.json')
            with np.load(D/'diagnostic'/f'{arm}_{i:02d}.npz') as z:logit=z['logits'].astype(np.float64)
            lp=logit-np.logaddexp.reduce(logit,axis=1)[:,None]
            ce=-(data['targets']*lp).sum(axis=1);np.testing.assert_allclose(ce,r['row_ce'],atol=1e-10,rtol=0)
            assert abs(ce[1:].mean()-r['total_loss'])<1e-10
            truth=data['targets']>0;order=np.argsort(-logit,axis=1,kind='stable')
            for row in r['groups']:
                selected=data[row['group']];n=int(selected.sum())
                assert row['rows']==n and abs(row['total_loss_contribution']-ce[selected].sum()/100)<1e-10
                for k in (2,8):
                    rec=np.take_along_axis(truth,order[:,:k],axis=1).sum(axis=1)/np.maximum(truth.sum(axis=1),1)
                    assert abs(row[f'recall_at{k}_sum']-rec[selected].sum())<1e-10
                groups.append(dict(arm=arm,case=spec['case'],pair=spec['pair'],mask=spec['mask'],**row))
            diagnostics.append(dict(arm=arm,case=spec['case'],pair=spec['pair'],mask=spec['mask'],total_loss=r['total_loss'],forward_s=r['forward_s']))
    rows=[];diff=[];endpoints=[];tasks={};cache={};routes=[];firsts={};raw={};events=0;trace_count=0
    fields=('net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_km','refrigeration_cost_U','used_vehicles','minimum_quality')
    with restricted_scope(Scope.from_dict(read(FOUR))),patch.object(ProfitTask,'initial',side_effect=AssertionError('audit never initializes')):
        for i,spec in enumerate(plan['runs']):
            r=read(D/f'cell_{i:02d}.json');raw[i]=r
            assert r['paired_model_spec']==spec and not r['failure'] and r['history']
            assert r['refresh_forwards']==0 and r['cpu_affinity']==complete['cpu_affinity']
            case=spec['case']
            if case not in tasks:tasks[case]=ProfitTask(case,fold=0,role='train')
            task=tasks[case];assert task.identity()==r['task']
            def audit(route,expected):
                key=(case,tuple(sorted(tuple(x) for x in route)))
                if key not in cache:
                    score=task.evaluate(key[1],audit=True);ind=independent_components(task,key[1])
                    for k in fields:assert abs(score[k]-ind[k])<=1e-7,(i,k)
                    cache[key]=ind;routes.append(dict(case=case,routes=key[1],independent=ind))
                value=cache[key]
                for k in fields:assert abs(value[k]-expected[k])<=1e-6,(i,k)
                return value
            previous=-math.inf;last=-1
            for e in r['history']:
                v=audit(e['routes'],e['score']);events+=1
                assert last<=e['elapsed_s']<=60 and v['net_benefit_U']>previous+1e-7
                last=e['elapsed_s'];previous=v['net_benefit_U'];assert e['score']['independently_audited']
            final=audit(r['routes'],r['final']);assert r['routes']==r['history'][-1]['routes']
            rng=np.random.default_rng(spec['seed']);current=tuple(tuple(x) for x in r['history'][0]['routes']);completed=0
            for t in r['trace']:
                trace_count+=1;assert tuple(tuple(x) for x in t['before_routes'])==current
                assert t['removed']==[int(x) for x in rng.choice(np.arange(1,101),10,replace=False)] and t['refresh'] is None
                if t['candidate_routes'] is not None:audit(t['candidate_routes'],t['candidate_score'])
                if t['accepted']:current=tuple(tuple(x) for x in t['candidate_routes'])
                completed+=t['completed']
            assert completed==r['iterations'] and r['forward_calls']==r['initial_forwards']
            for t in (1,10,60):
                eligible=[e for e in r['history'] if e['elapsed_s']<=t];e=eligible[-1] if eligible else None
                assert r['anytime'][str(t)]==e
                endpoints.append(dict(**spec,seconds=t,net_benefit_U=e['score']['net_benefit_U'] if e else None,completed_s=e['elapsed_s'] if e else None))
            with np.load(D/f'cell_{i:02d}_first.npz') as z:firsts[i]={k:z[k].copy() for k in z.files}
            expected,_=partial_batch(task,r['history'][0]['routes'],r['trace'][0]['removed'],'maskco_base')
            for k in ('features','adjacency','timestep'):np.testing.assert_array_equal(expected[k],firsts[i][k])
            rows.append(dict(**spec,**{k:final[k] for k in fields},distance_cost_U=final['distance_km']*task.c['money']['distance_U_per_km'],
                iterations=r['iterations'],attempts=len(r['trace']),forward_calls=r['forward_calls'],accepted=len(r['history'])-1,
                route_requests=r['route_work']['route_requests'],cache_misses=r['route_work']['misses'],
                exact_positions=r['operator_counts'].get('exact_positions',0),ranked_positions=r['operator_counts'].get('ranked_positions',0),
                initialization_s=r['timing']['initialization_s'],problem_loading_s=r['timing']['problem_loading_in_budget_s'],
                feature_s=r['feature_seconds'],forward_s=r['forward_sync_transfer_seconds'],
                total_s=r['timing']['total_measured_s'],overrun_s=r['timing']['search_overrun_s'],closing_s=r['timing']['closing_audit_s']))
        for pair in range(8):
            ia,ib=[i for i,s in enumerate(plan['runs']) if s['pair']==pair]
            for k in ('features','adjacency','timestep'):np.testing.assert_array_equal(firsts[ia][k],firsts[ib][k])
            assert raw[ia]['history'][0]['routes']==raw[ib]['history'][0]['routes']
            for x,y in zip(raw[ia]['trace'],raw[ib]['trace']):assert x['removed']==y['removed']
    for case in CASES:
        for seed in (1000,1001):
            rr={r['model_arm']:r for r in rows if r['case']==case and r['seed']==seed};a,b=rr['candidate'],rr['control']
            diff.append(dict(case=case,seed=seed,**{k:a[k]-b[k] for k in ('net_benefit_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles','iterations','forward_calls')},
                loss_cost_reduction_pct=100*(b['equivalent_loss_cost_U']-a['equivalent_loss_cost_U'])/b['equivalent_loss_cost_U']))
    mean=statistics.mean(r['net_benefit_U'] for r in diff)
    case_means={c:statistics.mean(r['net_benefit_U'] for r in diff if r['case']==c) for c in CASES}
    gates=dict(complete_and_integrity=True,mean_greater_than_1=mean>1,positive_cases_at_least_3=sum(v>0 for v in case_means.values())>=3)
    summary=[]
    for arm in ('control','candidate'):
        rr=[r for r in rows if r['model_arm']==arm]
        summary.append(dict(arm=arm,**{k:statistics.mean(r[k] for r in rr) for k in rows[0] if k not in ('case','seed','pair','model_arm')}))
    signal=[]
    for arm in ('control','candidate'):
        for mask in (20,10):
            for group in ('masked','visible_boundary','visible_internal'):
                rr=[r for r in groups if r['arm']==arm and r['mask']==mask and r['group']==group];n=sum(r['rows'] for r in rr)
                signal.append(dict(arm=arm,mask=mask,group=group,mean_ce=sum(r['ce_sum'] for r in rr)/n,
                    loss_contribution=statistics.mean(r['total_loss_contribution'] for r in rr),
                    recall_at2=sum(r['recall_at2_sum'] for r in rr)/n,recall_at8=sum(r['recall_at8_sum'] for r in rr)/n))
    result=dict(status='COMPLETE_INDEPENDENTLY_AUDITED_TEACHER4_PAIR',direction='RETAIN_TRAIN_CANDIDATE' if all(gates.values()) else 'STOP',
        gates=gates,mean_delta_U=mean,case_mean_delta_U=case_means,summary=summary,signal=signal,
        events_audited=events,candidate_traces=trace_count,unique_route_sets=len(cache),completion=complete,
        new_validation=0,parent_used=12,formal_test_open=False,next_execution_authorized=False)
    if args.verify:
        old=read(O/'audit.json')
        for k in ('gates','mean_delta_U','case_mean_delta_U','events_audited','unique_route_sets','direction'):assert old[k]==result[k],k
    else:
        save(O/'audit.json',result);save(O/'independent_routes.json',routes)
        csvout(O/'per_cell.csv',rows);csvout(O/'paired_differences.csv',diff);csvout(O/'anytime.csv',endpoints)
        csvout(O/'diagnostic_forwards.csv',diagnostics);csvout(O/'diagnostic_groups.csv',groups);csvout(O/'diagnostic_summary.csv',signal)
    print(json.dumps({k:result[k] for k in ('status','direction','mean_delta_U','case_mean_delta_U','gates','unique_route_sets')}))
if __name__=='__main__':main()
