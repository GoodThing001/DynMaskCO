"""Finite archival ranking admission and four fixed case holdouts."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'
import argparse
from collections import Counter, defaultdict
import ctypes
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import random
import shutil
import subprocess
import sys
import time
import traceback
from removal_features import FeatureInput, topology_features, GroupProvenance, purge_overlapping_train_groups, CASES

HERE=Path(__file__).resolve().parent
ROOT=Path('D:/PyCharm_/MASKCO-Main')
EXT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
BATCH=EXT/'results/static_delivery/economic_destroy_region_20261025/b02'
DETAIL=ROOT/'research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/reconstruction_details.csv'
OUTPUT=EXT/'results/static_delivery/archival_removal_ranking_20261026/a02'
TOL=1e-7
VERSION='archival-removal-ranking-v1-a02'

class NotReady(Exception):
    pass

def require(ok, message, **context):
    if not ok:
        raise NotReady(json.dumps(dict(message=message, **context),ensure_ascii=False))

def write_json(path, value):
    with Path(path).open('w',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write('\n');stream.flush()

def write_csv(path, rows):
    if not rows:
        Path(path).write_text('',encoding='utf-8');return
    names=list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=names);writer.writeheader();writer.writerows(rows)

class Progress:
    def __init__(self, out):
        self.out=Path(out);self.started=time.perf_counter();self.phase='prepare'
        self.phase_started=self.started;self.events=(self.out/'progress.jsonl').open('a',encoding='utf-8')
        self.counts=Counter(fits_started=0,fits_completed=0,real_features=0,unique_U_candidates=0,
            raw_index_rows=0,fit_row_exposures=0,heldout_linear_scores=0)
        self.timings=defaultdict(float)

    def event(self, name, **fields):
        now=time.perf_counter()
        record=dict(event=name,utc=datetime.now(timezone.utc).isoformat(),elapsed_s=now-self.started,
            phase=self.phase,phase_elapsed_s=now-self.phase_started,**fields)
        self.events.write(json.dumps(record,ensure_ascii=False)+'\n');self.events.flush()
        write_json(self.out/'live.json',dict(record,counts=dict(self.counts)))

    def change(self, phase):
        self.timings[self.phase]+=time.perf_counter()-self.phase_started
        self.phase=phase;self.phase_started=time.perf_counter();self.event('phase_start')

    def check(self):
        now=time.perf_counter()
        cap={'prepare':180,'fit':30,'score':120,'export':60}[self.phase]
        if now-self.started>900 or now-self.phase_started>cap:
            raise RuntimeError('registered phase or total time limit reached')

def bind_cpu():
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.SetProcessAffinityMask.argtypes=(ctypes.c_void_p,ctypes.c_size_t)
    kernel.GetProcessAffinityMask.argtypes=(ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t))
    process=kernel.GetCurrentProcess();current=ctypes.c_size_t();system=ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(process,ctypes.byref(current),ctypes.byref(system)):
        raise ctypes.WinError(ctypes.get_last_error())
    selected=current.value & -current.value
    if not kernel.SetProcessAffinityMask(process,selected):raise ctypes.WinError(ctypes.get_last_error())
    return selected

def finite_number(row, key):
    require(row.get(key) not in ('',None),'missing monetary field',field=key)
    number=float(row[key]);require(math.isfinite(number),'non-finite field',field=key)
    return number

def close(a,b,message):
    require(abs(float(a)-float(b))<=TOL,message,left=a,right=b)

def directed(routes):
    return tuple(tuple(route) for route in routes)

def signature(routes):
    return tuple(sorted(directed(routes)))

def validate_money(row):
    values=[finite_number(row,key) for key in ('delta_U','quality_gain_U','distance_gain_U','refrigeration_gain_U')]
    source=[finite_number(row,'source_'+key) for key in ('U','quality_loss_U','distance_cost_U','refrigeration_cost_U')]
    target=[finite_number(row,'candidate_'+key) for key in ('U','quality_loss_U','distance_cost_U','refrigeration_cost_U')]
    close(values[0],target[0]-source[0],'delta vs original U')
    close(values[0],math.fsum(values[1:]),'component sum vs delta')
    for i in range(1,4):close(values[i],source[i]-target[i],'component vs original costs')
    close(source[0]+math.fsum(source[1:]),target[0]+math.fsum(target[1:]),'original value conservation')
    return values,source,target

def verify_score(score, numbers, vehicles):
    for key,value in zip(('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U'),numbers):
        close(score[key],value,'original score/index identity: '+key)
    require(score['used_vehicles']==int(vehicles),'vehicle identity conflict')

def check_same_input(old,new):
    require(old['endpoint']==new['endpoint'],'same source/removed has different endpoint',
        original=old['refs'][0],other=new['refs'][0])
    for a,b in zip(old['labels'],new['labels']):close(a,b,'same input label conflict')
    for a,b in zip(old['target'],new['target']):close(a,b,'same input amount conflict')

def reference_index(reference, path, section):
    prefix=path.as_posix()+'#'+section+'/'
    require(reference.startswith(prefix),'reference outside prescribed cell section',reference=reference)
    return int(reference[len(prefix):].split(';')[0])

def candidate_line(reference,path):
    prefix=path.as_posix()+':'
    require(reference.startswith(prefix),'candidate reference outside prescribed unit',reference=reference)
    return int(reference[len(prefix):])

def load_admission(request, progress):
    out=progress.out;groups={};excluded=Counter();counts=Counter();rows=[]
    index=Path(request['input']['index'])
    with index.open(encoding='utf-8-sig',newline='') as stream:
        for line,row in enumerate(csv.DictReader(stream),2):
            progress.counts['raw_index_rows']+=1
            if progress.counts['raw_index_rows']>50000:raise RuntimeError('index row cap')
            if row['relation']!='B02_OBSERVED_BRANCH' or row['arm']!='U' or row['regime']!='wall60':
                excluded['outside_U_wall60']+=1;continue
            require(row['case'] in CASES and row['search_seed'] in ('1006','1007') and row['fold']=='0'
                and row['role']=='train' and row['weight_identity']=='f0_r0:seed2000:step1440'
                and row['condition']=='main_Product1/.8/value1','index identity mismatch',evidence=row['csv_evidence_id'])
            reason=next((key for key,wanted in (('completion_status','COMPLETE_RECORD'),
                ('attempt_within_budget','True'),('completion_counter_qualified','True')) if row[key]!=wanted),None)
            if reason:excluded[reason+':'+row[reason]]+=1;continue
            require(row['selection_complete']=='True' and row['candidate_feasibility']=='ORIGINAL_EVALUATOR_PASSED',
                'complete candidate lacks archived evaluator qualification',evidence=row['csv_evidence_id'])
            row['_line']=line;rows.append(row)
            if line%256==0:progress.check()
    progress.event('index_filtered',eligible_observations=len(rows),exclusions=dict(excluded))
    execution=json.loads((BATCH/'execution.json').read_text(encoding='utf-8'))
    cp=execution['checkpoint_reference']
    require((cp['id'],cp['train_seed'],cp['steps'])==('f0_r0',2000,1440),'archived checkpoint identity')
    detail_needed={int(row['source_detail_record'].rsplit(':',1)[1]) for row in rows}
    details={}
    with DETAIL.open(encoding='utf-8-sig',newline='') as stream:
        for line,row in enumerate(csv.DictReader(stream),2):
            if line in detail_needed:details[line]=row
            if line%512==0:progress.check()
    require(len(details)==len(detail_needed),'missing referenced detail records')
    by_unit=defaultdict(list)
    for row in rows:by_unit[row['unit_id']].append(row)
    provenance=[]
    for unit, unit_rows in sorted(by_unit.items()):
        progress.check();case,seed,regime,arm=unit.split('_')
        require(case in CASES and seed in ('1006','1007') and regime=='wall60' and arm=='U','unit identity')
        cell_path=BATCH/'outputs/cells'/f'{unit}.json'
        candidate_path=BATCH/'outputs/candidates'/f'{unit}.jsonl'
        cell=json.loads(cell_path.read_text(encoding='utf-8'))
        require(cell['id']==unit and cell['case']==case and cell['seed']==int(seed) and cell['arm']=='U'
            and cell['regime']=='wall60' and cell['task']['case']==case and cell['task']['fold']==0
            and cell['task']['role']=='train' and cell['task']['condition']==
            dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),'cell identity conflict',unit=unit)
        needed=set()
        for row in unit_rows:
            needed.add(candidate_line(row['candidate_record'],candidate_path))
            if row['audit_record']:needed.add(candidate_line(row['audit_record'],candidate_path))
        candidates={}
        with candidate_path.open(encoding='utf-8') as stream:
            for line,text in enumerate(stream,1):
                if line in needed:candidates[line]=json.loads(text)
                if line%256==0:progress.check()
        require(len(candidates)==len(needed),'missing archived candidate lines',unit=unit)
        for row in unit_rows:
            progress.check();iteration=int(row['iteration'])
            history=cell['history'][reference_index(row['source_record'],cell_path,'history')]
            selection=cell['selection_records'][reference_index(row['selection_record'],cell_path,'selection_records')]
            attempt=cell['attempts'][reference_index(row['attempt_record'],cell_path,'attempts')]
            require(selection['iteration']==attempt['iteration']==iteration and history['iteration']<iteration,
                'source/selection/attempt linkage mismatch',evidence=row['csv_evidence_id'])
            require(int(row['source_record'].rsplit('iteration=',1)[1])==history['iteration'],'source iteration mismatch')
            require(attempt['within_budget'] is True and selection['reconstruction_complete'] is True,'budget linkage')
            removed=tuple(json.loads(row['removed']))
            require(removed==tuple(selection['removed'])==tuple(attempt['removed']) and len(removed)==10,'removed identity')
            source=directed(history['routes'])
            require(sorted(node for route in source for node in route)==list(range(1,101)),'source original100 coverage')
            candidate=candidates[candidate_line(row['candidate_record'],candidate_path)]
            require(candidate['id']==unit and candidate['kind']=='candidate' and candidate['reconstruction']==iteration,
                'candidate linkage mismatch')
            require(sorted(node for route in candidate['routes'] for node in route)==list(range(1,101)),
                'candidate original100 coverage')
            values,source_money,target=validate_money(row)
            verify_score(history['score'],source_money,row['source_vehicles'])
            verify_score(candidate['score'],target,row['candidate_vehicles'])
            detail_line=int(row['source_detail_record'].rsplit(':',1)[1]);detail=details[detail_line]
            require(row['source_detail_record'].rsplit(':',1)[0]==DETAIL.as_posix(),'detail reference path')
            require(detail['id']==unit and int(detail['iteration'])==iteration
                and int(detail['source_incumbent_iteration'])==history['iteration']
                and detail['candidate_record']==candidate_path.relative_to(ROOT).as_posix()+':'+str(candidate_line(row['candidate_record'],candidate_path)),
                'detail join identity')
            for key,value in zip(('delta_U','quality_gain_U','distance_gain_U','refrigeration_gain_U'),values):
                close(detail[key],value,'detail monetary identity')
            if row['audit_level']=='ORIGINAL_INDEPENDENT_AUDITED_OFFER':
                offer=candidates[candidate_line(row['audit_record'],candidate_path)]
                require(offer['kind']=='audited_offer' and offer['iteration']==iteration
                    and directed(offer['routes'])==directed(candidate['routes'])
                    and offer['score']['independently_audited'] is True,'original offer identity')
                verify_score(offer['score'],target,row['candidate_vehicles'])
            else:require(row['audit_level']=='ORIGINAL_STRICT_ONLY','unknown original audit level')
            group_id=row['source_group']
            if group_id not in groups:
                groups[group_id]=dict(id=group_id,case=case,source=source,source_money=source_money,
                    source_signature=signature(source),items={})
                if len(groups)>1000:raise RuntimeError('source group cap')
            group=groups[group_id]
            require(group['case']==case and group['source']==source,'same source group route identity')
            for a,b in zip(group['source_money'],source_money):close(a,b,'same source group money')
            item=dict(removed=tuple(sorted(removed)),endpoint=signature(candidate['routes']),labels=values,
                target=target,source_money=source_money,vehicles=int(row['candidate_vehicles']),
                source_vehicles=int(row['source_vehicles']),refs=[row['csv_evidence_id']],
                observations=[{k:row[k] for k in ('csv_evidence_id','search_seed','iteration','source_record',
                    'selection_record','candidate_record','source_detail_record','audit_level','audit_record',
                    'accepted','original_candidate_independently_audited','attempt_within_budget','completion_counter_qualified')}])
            key=item['removed']
            if key in group['items']:
                old=group['items'][key];check_same_input(old,item)
                old['refs']+=item['refs'];old['observations']+=item['observations'];counts['duplicate_observations']+=1
            else:
                progress.counts['unique_U_candidates']+=1
                if progress.counts['unique_U_candidates']>20000:raise RuntimeError('unique U candidate cap')
                item['x']=topology_features(FeatureInput.from_mapping(dict(source_routes=source,removed=removed)))
                progress.counts['real_features']+=1;group['items'][key]=item
        provenance.append(dict(unit=unit,cell=cell_path.as_posix(),candidate=candidate_path.as_posix(),qualified_rows=len(unit_rows)))
        progress.event('unit_linked',unit=unit,groups=len(groups),unique_candidates=progress.counts['unique_U_candidates'])
    for group in groups.values():group['items']=sorted(group['items'].values(),key=lambda item:item['refs'][0])
    supported={key:group for key,group in groups.items() if len(group['items'])>=4}
    group_rows=[dict(source_group=g['id'],case=g['case'],distinct_removed=len(g['items']),eligible=len(g['items'])>=4,
        observations=sum(len(item['refs']) for item in g['items']),
        source_record=g['items'][0]['observations'][0]['source_record']) for g in groups.values()]
    write_csv(out/'group_coverage.csv',group_rows)
    write_json(out/'source_provenance.json',dict(units=provenance,checkpoint_reference=cp,index=index.as_posix(),detail=DETAIL.as_posix()))
    with (out/'admitted_candidates.jsonl').open('x',encoding='utf-8') as stream:
        for group in groups.values():
            for item in group['items']:
                stream.write(json.dumps(dict(source_group=group['id'],case=group['case'],group_supported=group['id'] in supported,
                    **{key:value for key,value in item.items() if key!='endpoint'}),ensure_ascii=False)+'\n')
    splits=[];support=[]
    group_provenance={key:GroupProvenance(key,g['case'],g['source_signature'],
        frozenset(item['endpoint'] for item in g['items'])) for key,g in supported.items()}
    for case in CASES:
        evaluation=[g for g in supported.values() if g['case']==case]
        training=[g for g in supported.values() if g['case']!=case]
        purged=set(purge_overlapping_train_groups([group_provenance[g['id']] for g in training],
            [group_provenance[g['id']] for g in evaluation]))
        training=[g for g in training if g['id'] not in purged]
        train_counts={other:sum(g['case']==other for g in training) for other in CASES if other!=case}
        support.append(dict(heldout_case=case,evaluation_groups=len(evaluation),training_groups=train_counts,
            purged_groups=sorted(purged),pass_support=len(evaluation)>=20 and all(n>=20 for n in train_counts.values())))
        splits.append((case,training,evaluation))
    report=dict(status='PASS' if all(row['pass_support'] for row in support) else 'NOT_READY',
        qualified_observations=len(rows),unique_candidates=progress.counts['unique_U_candidates'],
        source_groups=len(groups),supported_groups=len(supported),counts=dict(counts),exclusions=dict(excluded),splits=support,
        monetary_tolerance_U=TOL,identity_money_and_duplicate_checks='PASS',inherited_source_groups=True)
    write_json(out/'admission.json',report);progress.event('admission_complete',status=report['status'])
    return report,splits

def select_indices(scores,tolerance=1e-12):
    best=max(scores)
    return [i for i,value in enumerate(scores) if abs(value-best)<=tolerance]

def support_ready(report):
    return report['status']=='PASS' and all(row['pass_support'] for row in report['splits'])

def mean(values):
    return math.fsum(values)/len(values)

def metrics(items, indices):
    selected=[items[i] for i in indices]
    y=mean([item['labels'][0] for item in selected]);best=max(item['labels'][0] for item in items)
    result=dict(delta_U=y,accept_opportunity_U=mean([item['labels'][0] if item['labels'][0]>TOL else 0 for item in selected]),
        regret_U=best-y,vehicles=mean([item['vehicles'] for item in selected]),tie_size=len(indices))
    for i,key in enumerate(('quality_gain_U','distance_gain_U','refrigeration_gain_U'),1):
        result[key]=mean([item['labels'][i] for item in selected])
        result['accepted_'+key]=mean([item['labels'][i] if item['labels'][0]>TOL else 0 for item in selected])
    result['strict_only_selected_candidates']=sum(all(o['audit_level']=='ORIGINAL_STRICT_ONLY' for o in item['observations']) for item in selected)
    result['original_audited_selected_candidates']=len(selected)-result['strict_only_selected_candidates']
    return result

def fit_and_score(splits,progress):
    import numpy as np
    write_json(progress.out/'numpy_environment.json',dict(version=np.__version__,file=np.__file__))
    trained=[]
    for split_index,(case,training,evaluation) in enumerate(splits):
        progress.change('fit')
        weights=[];X=[];Y=[];slices=[]
        n_groups=Counter(g['case'] for g in training);offset=0
        for group in sorted(training,key=lambda g:g['id']):
            items=group['items'];n=len(items)
            X.extend(item['x'] for item in items);Y.extend(item['labels'] for item in items)
            weights.extend([1/(3*n_groups[group['case']]*n)]*n)
            slices.append((offset,offset+n,group['id']));offset+=n
        X=np.asarray(X,dtype=np.float64);Y=np.asarray(Y,dtype=np.float64);weights=np.asarray(weights,dtype=np.float64)
        mu=np.sum(X*weights[:,None],axis=0);sigma=np.sqrt(np.sum((X-mu)**2*weights[:,None],axis=0));sigma[sigma==0]=1
        Z=(X-mu)/sigma;centered=Z.copy();target=Y[:,0].copy()
        for lo,hi,_ in slices:
            centered[lo:hi]-=Z[lo:hi].mean(axis=0);target[lo:hi]-=target[lo:hi].mean()
        sy=float(np.sqrt(np.sum(weights*target**2)));sy=sy if sy!=0 else 1.
        parameters={}
        for arm in ('L','S'):
            progress.change('fit');progress.check()
            if progress.counts['fits_started']>=8:raise RuntimeError('fit cap')
            progress.counts['fit_row_exposures']+=len(X)
            if progress.counts['fit_row_exposures']>160000:raise RuntimeError('fit exposure cap')
            actual_Y=Y.copy();permutations={}
            if arm=='S':
                rng=random.Random(41000+split_index)
                for lo,hi,gid in slices:
                    order=list(range(hi-lo));rng.shuffle(order)
                    actual_Y[lo:hi]=Y[lo:hi][order];permutations[gid]=order
            t=actual_Y[:,0].copy()
            for lo,hi,_ in slices:t[lo:hi]-=t[lo:hi].mean()
            t/=sy
            progress.counts['fits_started']+=1;progress.event('fit_start',heldout_case=case,arm=arm)
            w=np.linalg.solve(centered.T@(weights[:,None]*centered)+np.eye(4),centered.T@(weights*t))
            progress.check();require(np.isfinite(w).all(),'nonfinite fitted coefficient')
            progress.counts['fits_completed']+=1
            parameters[arm]=w
            record=dict(heldout_case=case,arm=arm,w=w.tolist(),mean=mu.tolist(),std=sigma.tolist(),target_RMS=sy,
                ridge_lambda=1.,intercept=False,train_group_ids=[g['id'] for g in training],
                training_row_count=len(X),shuffle_seed=41000+split_index if arm=='S' else None,
                label_tuple_permutations=permutations,fit_elapsed_s=time.perf_counter()-progress.phase_started)
            write_json(progress.out/f'parameters_{case}_{arm}.json',record)
            progress.event('fit_complete',heldout_case=case,arm=arm)
        trained.append((case,evaluation,parameters,mu,sigma))
    progress.change('score');group_results=[];case_results=[];collision_rows=[]
    for case,evaluation,parameters,mu,sigma in trained:
        case_rows=[]
        for group in evaluation:
            progress.check();items=group['items'];X=np.array([item['x'] for item in items]);Z=(X-mu)/sigma
            by_x=defaultdict(list)
            for i,item in enumerate(items):by_x[tuple(item['x'])].append(i)
            collided=[idx for idx in by_x.values() if len(idx)>1]
            collision_rows.append(dict(case=case,source_group=group['id'],candidates=len(items),
                distinct_vectors=len(by_x),collision_candidates=sum(map(len,collided)),
                maximum_collision_delta_range_U=max([max(items[i]['labels'][0] for i in idx)-min(items[i]['labels'][0] for i in idx) for idx in collided],default=0)))
            selection={'R':list(range(len(items))),'F':select_indices(X[:,0]),
                'O':select_indices([item['labels'][0] for item in items],0.)}
            for arm in ('L','S'):
                progress.counts['heldout_linear_scores']+=len(items)
                if progress.counts['heldout_linear_scores']>40000:raise RuntimeError('heldout score cap')
                selection[arm]=select_indices(Z@parameters[arm])
            measurements={arm:metrics(items,indices) for arm,indices in selection.items()}
            for arm,values in measurements.items():
                row=dict(case=case,source_group=group['id'],arm=arm,candidates=len(items),**values)
                row['raw_delta_vs_R_U']=values['delta_U']-measurements['R']['delta_U']
                row['accept_delta_vs_R_U']=values['accept_opportunity_U']-measurements['R']['accept_opportunity_U']
                row['selected_evidence_ids']=';'.join(items[i]['refs'][0] for i in selection[arm])
                group_results.append(row);case_rows.append(row)
        for arm in ('L','S','F','R','O'):
            arm_rows=[row for row in case_rows if row['arm']==arm]
            fields=[k for k in arm_rows[0] if isinstance(arm_rows[0][k],(int,float))]
            case_results.append(dict(case=case,arm=arm,groups=len(arm_rows),**{key:mean([row[key] for row in arm_rows]) for key in fields}))
    macro=[]
    for arm in ('L','S','F','R','O'):
        rows=[row for row in case_results if row['arm']==arm]
        fields=[k for k in rows[0] if isinstance(rows[0][k],(int,float)) and k!='groups']
        macro.append(dict(arm=arm,**{key:mean([row[key] for row in rows]) for key in fields}))
    by_arm={row['arm']:row for row in macro};by_case={(row['case'],row['arm']):row for row in case_results}
    gates=dict(complete=True,primary_gt_1=by_arm['L']['accept_delta_vs_R_U']>1,
        positive_cases_ge_3=sum(by_case[c,'L']['accept_delta_vs_R_U']>0 for c in CASES)>=3,
        L_ge_F=by_arm['L']['accept_opportunity_U']>=by_arm['F']['accept_opportunity_U'],
        L_gt_S=by_arm['L']['accept_opportunity_U']>by_arm['S']['accept_opportunity_U'],
        regret_L_le_R=by_arm['L']['regret_U']<=by_arm['R']['regret_U'])
    progress.check();progress.change('export')
    write_csv(progress.out/'group_metrics.csv',group_results);write_csv(progress.out/'case_metrics.csv',case_results)
    write_csv(progress.out/'macro_metrics.csv',macro);write_csv(progress.out/'feature_collisions.csv',collision_rows)
    return dict(status='COMPLETE',decision='PASS_REQUEST_ONLY' if all(gates.values()) else 'STOP_FIXED_FOUR_FEATURE_RIDGE_RULE',
        gates=gates,macro=macro,case_metrics=case_results,primary_U=by_arm['L']['accept_delta_vs_R_U'])

def save_result(out, result, progress):
    elapsed=time.perf_counter()-progress.started
    result.update(counts=dict(progress.counts),phase_seconds=dict(progress.timings),elapsed_s=elapsed,
        neural_weight_reads=0,neural_forwards=0,neural_updates=0,route_evaluations=0,independent_recomputations=0,
        solver_calls=0,repair_calls=0,searches=0,new_labels=0,remote_calls=0,base_budget=[16,5,4,4],
        monitor='PAUSED',formal_tests=False)
    write_json(out/'result.json',result)
    lines=['# 归档移除候选排序：a02','',f"状态：**{result['status']}**。",'',
        f"拟合启动/完成：{progress.counts['fits_started']}/{progress.counts['fits_completed']}，原上限8次。",'',
        f"数值工作墙钟：{elapsed:.6f}秒。",'']
    if 'admission' in result:
        a=result['admission'];lines+=['## 数据准入','',
            f"合格观测{a['qualified_observations']}条；同mask去重后{a['unique_candidates']}候选；源组{a['source_groups']}，至少4候选的组{a['supported_groups']}。",'',
            '|留出实例|有效评估源组|隔离后各训练实例源组|支持量|','|---|---:|---|---|']
        for row in a['splits']:lines.append(f"|{row['heldout_case']}|{row['evaluation_groups']}|{row['training_groups']}|{'PASS' if row['pass_support'] else 'FAIL'}|")
        lines+=['',f"原身份、金额及重复标签检查：{a['identity_money_and_duplicate_checks']}；金额容差1e−7U。",'']
    if result['status']=='NOT_READY':
        lines+=['数据支持未达到锁定门槛，未拟合、未计算排序收益；主要指标为空，不作配方效果判定。','']
    elif result['status']=='COMPLETE':
        lines +=[f"唯一主要指标D_accept(L−R)：{result['primary_U']:.9f}U。",'',f"一次性结论：{result['decision']}。",'',
            '|条件|通过|','|---|---|']+[f'|{key}|{value}|' for key,value in result['gates'].items()]
    if result.get('failure'):lines+=['','## 失败记录','',result['failure'],'']
    lines+=['','## 证据范围与成本','',
        '仅四个历史可见fold0/train实例的已访问U/wall60候选。停止式访问、候选数不等和去重后的选择偏差保留。',
        '随机基线是已访问不同removed的均匀期望；a(y)只表示回顾性改善机会，不是在线收益。',
        '来源、去重、隔离及原审计层级见admission.json、group_coverage.csv、admitted_candidates.jsonl和source_provenance.json。',
        '未重新评分或独立复算路线，原严格与独立offer身份分开保留。',
        '运行资源见resource_record.json/resource_observation.json；阶段、实际调用数见result.json和progress.jsonl。',
        'METHOD_FINAL、12终点、16/5/4/4、旧STOP保持；正式测试关闭、监控PAUSED。','']
    (out/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    progress.event('finished',status=result['status'])

def child(request_path,out):
    progress=Progress(out);result=dict(status='NOT_COMPLETE',primary_U=None)
    try:
        bind_cpu();request=json.loads(request_path.read_text(encoding='utf-8'))
        progress.event('numeric_start',version=VERSION)
        admission,splits=load_admission(request,progress)
        result['admission']=admission
        if not support_ready(admission):result['status']='NOT_READY';progress.change('export')
        else:result.update(fit_and_score(splits,progress))
    except NotReady as error:
        result.update(status='NOT_READY',failure=str(error));progress.event('data_admission_rejected',reason=str(error))
    except Exception as error:
        result.update(status='NOT_COMPLETE',failure=repr(error));(out/'failure_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8')
        progress.event('execution_failed',reason=repr(error))
    finally:
        progress.timings[progress.phase]+=time.perf_counter()-progress.phase_started
        save_result(out,result,progress)
        progress.events.close()
    return 0 if result['status'] in ('COMPLETE','NOT_READY') else 1

def parser():
    p=argparse.ArgumentParser();p.add_argument('--request',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--worker',action='store_true');return p

def launcher(request,out):
    if out.resolve()!=OUTPUT.resolve():raise RuntimeError('only the authorized a02 output is permitted')
    if not out.is_dir() or (out/'execution.json').exists():
        raise RuntimeError('a02 must be prepared once and not previously executed')
    import psutil
    start=time.perf_counter();affinity=bind_cpu()
    write_json(out/'resource_record.json',dict(version=VERSION,python=sys.version,executable=sys.executable,
        platform=platform.platform(),CPU=platform.processor(),CPU_affinity_mask=affinity,
        environment={k:os.environ.get(k) for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS',
            'NUMEXPR_NUM_THREADS','CUDA_VISIBLE_DEVICES','JAX_PLATFORMS')},psutil_version=psutil.__version__,
        disk_free_bytes=shutil.disk_usage(str(out)).free,working_set_cap_bytes=2*1024**3,
        output_cap_bytes=100*1024**2,total_s=900))
    config=json.loads(request.read_text(encoding='utf-8'))
    write_json(out/'execution.json',dict(version=VERSION,authorization='user one-time a02 archival validation',
        frozen_request=config,scope_heatmap_confirmed='frozen H_B(s,R;theta) generator, numeric H may differ',
        actual_command=[sys.executable,'-B',str(Path(__file__).resolve()),'--request',str(request),'--output',str(out)],
        fits_max=8,automatic_retries=0,base_budget=[16,5,4,4],validation_added=0))
    snapshot=out/'source_snapshot';snapshot.mkdir()
    for file in (Path(__file__),HERE/'removal_features.py',HERE/'test_worker_integration.py',request):
        shutil.copyfile(file,snapshot/file.name)
    peak=0;output_peak=0;failure=None;process=None
    try:
        with (out/'run.log').open('x',encoding='utf-8') as log:
            process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--request',str(request),'--output',str(out),'--worker'],
                stdout=log,stderr=subprocess.STDOUT,env=os.environ.copy(),creationflags=subprocess.CREATE_NO_WINDOW)
            child_process=psutil.Process(process.pid);own=psutil.Process()
            while process.poll() is None:
                rss=own.memory_info().rss+child_process.memory_info().rss;peak=max(peak,rss)
                size=sum(path.stat().st_size for path in out.rglob('*') if path.is_file());output_peak=max(output_peak,size)
                if rss>2*1024**3:failure='working set cap'
                if size>100*1024**2:failure='output cap'
                if time.perf_counter()-start>900:failure='total time cap'
                live=out/'live.json'
                if live.exists():
                    try:
                        info=json.loads(live.read_text(encoding='utf-8'))
                        limit={'prepare':180,'fit':30,'score':120,'export':60}[info['phase']]
                        if time.perf_counter()-start-info['elapsed_s']+info['phase_elapsed_s']>limit+1:
                            failure='stage time cap: '+info['phase']
                    except json.JSONDecodeError:pass
                if failure:process.kill();process.wait();break
                time.sleep(.2)
            code=process.wait()
        if failure or not (out/'result.json').exists():
            write_json(out/'launcher_failure.json',dict(status='NOT_COMPLETE',reason=failure or 'worker exited without result',exit_code=code))
            if not (out/'RESULTS.md').exists():(out/'RESULTS.md').write_text('# 归档移除候选排序：a02\n\nNOT_COMPLETE\n\n'+str(failure or code),encoding='utf-8')
    except Exception:
        if process is not None and process.poll() is None:process.kill();process.wait()
        (out/'launcher_failure.txt').write_text(traceback.format_exc(),encoding='utf-8');code=1
    write_json(out/'resource_observation.json',dict(parent_and_worker_peak_RSS_bytes=peak,output_peak_bytes=output_peak,
        launcher_wall_s=time.perf_counter()-start,exit_code=code,limit_failure=failure))
    (out/'run.exit').write_text(str(code)+'\n',encoding='utf-8')
    print((out/'result.json').read_text(encoding='utf-8') if (out/'result.json').exists() else 'NOT_COMPLETE')
    return code

if __name__=='__main__':
    args=parser().parse_args()
    raise SystemExit(child(args.request,args.output) if args.worker else launcher(args.request,args.output))
