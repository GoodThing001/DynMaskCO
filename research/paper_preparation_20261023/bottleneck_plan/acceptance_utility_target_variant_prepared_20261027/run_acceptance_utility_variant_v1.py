"""One finite archival acceptance-target variant; no neural or route calls."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
ROOT=Path('D:/PyCharm_/MASKCO-Main')
A02=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02'
OUT=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/acceptance_utility_target_variant_20261027/v01'
CASES=('r101','r201','rc101','rc201')
ARMS=('A','S_A')
EPS=1e-7
VERSION='acceptance-utility-target-v1-v01'

class NotReady(Exception):
    pass

def require(ok,message):
    if not ok:raise NotReady(message)

def write_json(path,value):
    with Path(path).open('w',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n');stream.flush()

def write_csv(path,rows):
    fields=list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)

def read_csv(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        return [(line,row) for line,row in enumerate(csv.DictReader(stream),2)]

def finite(value):
    require(value not in (None,''),'missing numeric field')
    value=float(value);require(math.isfinite(value),'nonfinite numeric field');return value

def average(values):
    return math.fsum(values)/len(values)

def utility(value):
    value=finite(value)
    return value if value>EPS else 0.

def standardized_rows(rows,mean,std):
    require(len(mean)==len(std)==4 and all(finite(v)>0 for v in std),'missing original input statistics')
    require(all(len(row)==4 for row in rows),'stored x must have four entries')
    return [[(finite(row[j])-mean[j])/std[j] for j in range(4)] for row in rows]

def centered_utility(raw_y,scale,order=None):
    require(finite(scale)>0,'original raw-y target scale required')
    values=[utility(value) for value in raw_y]
    if order is not None:
        require(sorted(order)==list(range(len(values))),'stored permutation is not the required bijection')
        values=[values[i] for i in order]
    group_mean=average(values)
    return [(value-group_mean)/scale for value in values]

def tied_maxima(scores):
    best=max(scores)
    return [i for i,value in enumerate(scores) if abs(float(value)-float(best))<=1e-12]

class Progress:
    def __init__(self,out):
        self.out=out;self.started=time.perf_counter();self.phase='prepare';self.phase_started=self.started
        self.phase_times=Counter();self.counts=Counter(fits_started=0,fits_completed=0,fit_row_exposures=0,
            heldout_linear_scores=0,admitted_jsonl_rows=0,loaded_supported_candidates=0)
        self.stream=(out/'progress.jsonl').open('a',encoding='utf-8')

    def event(self,name,**fields):
        record=dict(event=name,utc=datetime.now(timezone.utc).isoformat(),phase=self.phase,
            elapsed_s=time.perf_counter()-self.started,phase_elapsed_s=time.perf_counter()-self.phase_started,
            counts=dict(self.counts),**fields)
        self.stream.write(json.dumps(record,ensure_ascii=False)+'\n');self.stream.flush()
        write_json(self.out/'live.json',record)

    def change(self,phase):
        self.phase_times[self.phase]+=time.perf_counter()-self.phase_started
        self.phase=phase;self.phase_started=time.perf_counter();self.event('phase_start')

    def check(self):
        limits={'prepare':180,'fit':30,'score':120,'export':60}
        if time.perf_counter()-self.started>900 or time.perf_counter()-self.phase_started>limits[self.phase]:
            raise RuntimeError('registered phase/total time limit reached')

    def finish(self,result):
        self.phase_times[self.phase]+=time.perf_counter()-self.phase_started
        result.update(counts=dict(self.counts),phase_seconds=dict(self.phase_times),
            worker_wall_s=time.perf_counter()-self.started,neural_weight_reads=0,neural_forwards=0,
            neural_updates=0,route_evaluations=0,independent_recomputations=0,solver_calls=0,
            repair_calls=0,searches=0,new_labels=0,remote_connections=0,feature_extractions=0,
            original_control_fits=0,original_control_scores=0,new_admission=0,new_deduplication=0,new_purging=0,
            base_budget=[16,5,4,4],validation_added=0,monitor='PAUSED',formal_tests=False)
        write_json(self.out/'result.json',result)
        self.event('finished',status=result['status']);self.stream.close()

def load_fixed_panel(request,progress):
    manifest=json.loads((HERE/'reference_inventory.json').read_text(encoding='utf-8'))
    require(request['proposal_id']=='ARCHIVAL_ACCEPTANCE_UTILITY_TARGET_V1_20261027','wrong locked proposal')
    require(request['data']['groups']==146 and request['data']['candidates']==15864,'wrong panel specification')
    require(request['model']['ridge_lambda']==1.0 and request['model']['intercept'] is False,'wrong model specification')
    original_group={};original_case={};original_macro={};collisions={};expected_order={}
    for line,row in read_csv(A02/'group_metrics.csv'):
        if row['arm'] not in ('L','R','F','O'):continue
        row['_source_line']=line;original_group[row['source_group'],row['arm']]=row
        if row['arm']=='R':expected_order[row['source_group']]=row['selected_evidence_ids'].split(';')
    for line,row in read_csv(A02/'case_metrics.csv'):
        if row['arm'] in ('L','R','F','O'):row['_source_line']=line;original_case[row['case'],row['arm']]=row
    for line,row in read_csv(A02/'macro_metrics.csv'):
        if row['arm'] in ('L','R','F','O'):row['_source_line']=line;original_macro[row['arm']]=row
    for line,row in read_csv(A02/'feature_collisions.csv'):
        row['_source_line']=line;collisions[row['source_group']]=row
    require(set(expected_order)==set(manifest['group_inventory']) and len(expected_order)==146,'fixed source groups differ')
    records={gid:{} for gid in expected_order}
    with Path(request['data']['source']).open(encoding='utf-8') as stream:
        for line,text in enumerate(stream,1):
            progress.counts['admitted_jsonl_rows']+=1
            if progress.counts['admitted_jsonl_rows']>20000:raise RuntimeError('admitted JSONL read cap')
            item=json.loads(text)
            if not item['group_supported']:continue
            required=('source_group','case','x','labels','refs','observations','vehicles')
            require(all(key in item for key in required),'missing fixed record field')
            gid=item['source_group'];require(gid in records,'unexpected supported group')
            require(item['case']==manifest['group_inventory'][gid]['case'],'case/reference mismatch')
            require(len(item['x'])==len(item['labels'])==4 and bool(item['refs']) and bool(item['observations']),
                'stored feature/label/provenance missing')
            require(all(math.isfinite(float(value)) for value in item['x']+item['labels']),'nonfinite archival input')
            evidence=item['refs'][0];require(evidence not in records[gid],'duplicate fixed evidence ID')
            item['_input_line']=line;records[gid][evidence]=item
            progress.counts['loaded_supported_candidates']+=1
            if line%256==0:progress.check()
    require(progress.counts['loaded_supported_candidates']==15864,'fixed candidate scope differs')
    groups={}
    for gid,ids in expected_order.items():
        require(len(ids)==len(set(ids)) and set(ids)==set(records[gid]),'candidate order/reference mismatch')
        groups[gid]=[records[gid][evidence] for evidence in ids]
        require(len(groups[gid])==manifest['group_inventory'][gid]['candidate_count'],'candidate membership differs')
    split_data=[]
    for index,reference in enumerate(manifest['split_scale_permutation_references']):
        case=CASES[index];require(reference['heldout_case']==case,'holdout order mismatch')
        L=json.loads(Path(reference['L_parameter_record']).read_text(encoding='utf-8'))
        S=json.loads(Path(reference['S_parameter_record']).read_text(encoding='utf-8'))
        for name in ('mean','std','target_RMS','train_group_ids','training_row_count'):
            require(L[name]==S[name],'original L/S train reference conflict')
        require(L['mean']==reference['feature_mean'] and L['std']==reference['feature_std']
            and L['target_RMS']==reference['raw_target_scale'],'original stored scales differ from prepared references')
        require(len(L['mean'])==len(L['std'])==4 and all(finite(v)>0 for v in L['std']) and finite(L['target_RMS'])>0,
            'original statistics unavailable')
        train_ids=reference['training_group_ids'];eval_ids=reference['evaluation_group_ids']
        require(train_ids==L['train_group_ids'] and len(set(train_ids))==len(train_ids),'original training group mapping')
        require(set(train_ids).isdisjoint(eval_ids) and set(train_ids)|set(eval_ids)==set(groups),'frozen split coverage conflict')
        require(all(groups[gid][0]['case']!=case for gid in train_ids)
            and all(groups[gid][0]['case']==case for gid in eval_ids),'case leakage')
        require(S['shuffle_seed']==41000+index and set(S['label_tuple_permutations'])==set(train_ids),
            'original permutation provenance mismatch')
        for gid,order in S['label_tuple_permutations'].items():
            require(sorted(order)==list(range(len(groups[gid]))),'original permutation membership conflict')
        require(sum(len(groups[gid]) for gid in train_ids)==reference['training_rows'],'original train row count differs')
        split_data.append(dict(case=case,training=sorted(train_ids),evaluation=eval_ids,mean=L['mean'],std=L['std'],
            scale=L['target_RMS'],permutations=S['label_tuple_permutations'],shuffle_seed=S['shuffle_seed'],reference=reference))
    matrix=read_csv(HERE/'matrix8_DRAFT.csv')
    require([(row['heldout_case'],row['arm']) for _,row in matrix]==[(case,arm) for case in CASES for arm in ARMS],
        'predeclared matrix order mismatch')
    progress.check();progress.event('fixed_references_linked',groups=146,candidates=15864,scale_reestimated=False,permutation_draws=0)
    write_json(progress.out/'fixed_panel_identity.json',dict(status='PASS',source=str(A02/'admitted_candidates.jsonl'),
        groups=146,candidates=15864,reference_inventory=str(HERE/'reference_inventory.json'),
        split_references=[split['reference'] for split in split_data],new_admission=False,new_purge=False,new_dedup=False,
        raw_labels_preserved=True,mean_std_and_raw_y_scale_reused=True,permutation_arrays_reused=True))
    return groups,split_data,original_group,original_case,original_macro,collisions

def fit_eight(groups,splits,progress):
    import numpy as np
    write_json(progress.out/'numeric_environment.json',dict(numpy=np.__version__,numpy_path=np.__file__,dtype='float64'))
    models={}
    for split in splits:
        case=split['case'];training=split['training'];case_group_counts=Counter(groups[gid][0]['case'] for gid in training)
        for arm in ARMS:
            progress.change('fit');progress.check();begin=time.perf_counter()
            if progress.counts['fits_started']>=8:raise RuntimeError('eight-fit limit')
            X=[];target=[];weights=[];fitted_groups=[]
            for gid in training:
                items=groups[gid];x=standardized_rows([item['x'] for item in items],split['mean'],split['std'])
                z=np.asarray(x,dtype=np.float64);z-=z.mean(axis=0)
                t=centered_utility([item['labels'][0] for item in items],split['scale'],
                    split['permutations'][gid] if arm=='S_A' else None)
                X.extend(z.tolist());target.extend(t)
                weights.extend([1/(3*case_group_counts[items[0]['case']]*len(items))]*len(items))
                fitted_groups.append(gid)
            X=np.asarray(X,dtype=np.float64);target=np.asarray(target,dtype=np.float64);weights=np.asarray(weights,dtype=np.float64)
            progress.counts['fit_row_exposures']+=len(target)
            if progress.counts['fit_row_exposures']>160000:raise RuntimeError('fit exposure limit')
            progress.check();progress.counts['fits_started']+=1;progress.event('fit_start',heldout_case=case,arm=arm)
            w=np.linalg.solve(X.T@(weights[:,None]*X)+np.eye(4),X.T@(weights*target))
            progress.check();require(bool(np.isfinite(w).all()),'nonfinite fitted coefficient')
            progress.counts['fits_completed']+=1;models[case,arm]=w.tolist()
            write_json(progress.out/f'parameters_{case}_{arm}.json',dict(heldout_case=case,arm=arm,w=w.tolist(),
                mean=split['mean'],std=split['std'],original_raw_y_target_RMS=split['scale'],ridge_lambda=1.0,intercept=False,
                target='a(y), centered within training source group',original_y_unchanged=True,
                training_group_ids=fitted_groups,training_rows=len(target),
                permutation_seed=split['shuffle_seed'] if arm=='S_A' else None,
                permutation_reference=split['reference']['permutation_reference'] if arm=='S_A' else None,
                permutation_regenerated=False,training_scale_reestimated=False,
                input_statistics_reference=split['reference']['L_parameter_record'],fit_elapsed_s=time.perf_counter()-begin))
            progress.event('fit_complete',heldout_case=case,arm=arm)
    return models

def selection_metrics(items,indices,oracle_raw):
    selected=[items[i] for i in indices]
    def audited(item):return any(obs['audit_level']=='ORIGINAL_INDEPENDENT_AUDITED_OFFER' for obs in item['observations'])
    record=dict(delta_U=average([finite(item['labels'][0]) for item in selected]),
        accept_opportunity_U=average([utility(item['labels'][0]) for item in selected]),
        vehicles=average([finite(item['vehicles']) for item in selected]),tie_size=len(indices),
        original_audited_selected_probability=sum(audited(item) for item in selected)/len(selected),
        strict_only_selected_probability=sum(not audited(item) for item in selected)/len(selected))
    record['regret_U']=oracle_raw-record['delta_U']
    for j,name in enumerate(('quality','distance','refrigeration'),1):
        record[name+'_gain_U']=average([finite(item['labels'][j]) for item in selected])
        record['accepted_'+name+'_gain_U']=average([finite(item['labels'][j]) if finite(item['labels'][0])>EPS else 0. for item in selected])
    return record

def score_models(groups,splits,models,old_group,old_case,old_macro,collisions,progress):
    import numpy as np
    progress.change('score');group_rows=[];case_rows=[]
    with (progress.out/'candidate_scores.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        fields=('case','source_group','arm','evidence_id','input_line','score','selected','raw_delta_U',
            'quality_gain_U','distance_gain_U','refrigeration_gain_U','vehicles','audit_levels')
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        for split in splits:
            case=split['case'];eval_ids=split['evaluation']
            for gid in eval_ids:
                progress.check();items=groups[gid];Z=standardized_rows([item['x'] for item in items],split['mean'],split['std'])
                fresh={}
                for arm in ARMS:
                    progress.counts['heldout_linear_scores']+=len(items)
                    if progress.counts['heldout_linear_scores']>40000:raise RuntimeError('heldout score limit')
                    w=models[case,arm]
                    scores=(np.asarray(Z,dtype=np.float64)@np.asarray(w,dtype=np.float64)).tolist();chosen=tied_maxima(scores)
                    fresh[arm]=selection_metrics(items,chosen,finite(old_group[gid,'O']['delta_U']))
                    for i,item in enumerate(items):
                        writer.writerow(dict(case=case,source_group=gid,arm=arm,evidence_id=item['refs'][0],
                            input_line=item['_input_line'],score=scores[i],selected=i in chosen,raw_delta_U=item['labels'][0],
                            quality_gain_U=item['labels'][1],distance_gain_U=item['labels'][2],refrigeration_gain_U=item['labels'][3],
                            vehicles=item['vehicles'],audit_levels=';'.join(sorted({o['audit_level'] for o in item['observations']}))))
                    row=dict(case=case,source_group=gid,arm=arm,candidates=len(items),**fresh[arm],
                        selected_evidence_ids=';'.join(items[i]['refs'][0] for i in chosen),
                        distinct_feature_vectors=collisions[gid]['distinct_vectors'],collision_candidates=collisions[gid]['collision_candidates'])
                    for control in ('L','R','F'):
                        row['accept_delta_vs_'+control+'_U']=row['accept_opportunity_U']-finite(old_group[gid,control]['accept_opportunity_U'])
                        row['raw_delta_vs_'+control+'_U']=row['delta_U']-finite(old_group[gid,control]['delta_U'])
                    row['original_control_reference']=str(A02/'group_metrics.csv')
                    group_rows.append(row)
                for row in group_rows[-2:]:row['accept_delta_vs_S_A_U']=row['accept_opportunity_U']-fresh['S_A']['accept_opportunity_U']
            for arm in ARMS:
                rows=[row for row in group_rows if row['case']==case and row['arm']==arm]
                keys=[key for key in rows[0] if isinstance(rows[0][key],(int,float))]
                row=dict(case=case,arm=arm,groups=len(rows),**{key:average([r[key] for r in rows]) for key in keys})
                for control in ('L','R','F'):
                    row['accept_delta_vs_'+control+'_U']=row['accept_opportunity_U']-finite(old_case[case,control]['accept_opportunity_U'])
                case_rows.append(row)
    macro=[]
    for arm in ARMS:
        rows=[row for row in case_rows if row['arm']==arm];keys=[key for key in rows[0] if isinstance(rows[0][key],(int,float)) and key!='groups']
        row=dict(arm=arm,**{key:average([r[key] for r in rows]) for key in keys})
        for control in ('L','R','F'):
            row['accept_delta_vs_'+control+'_U']=row['accept_opportunity_U']-finite(old_macro[control]['accept_opportunity_U'])
        macro.append(row)
    A=macro[0];S=macro[1]
    gates=dict(complete=progress.counts['fits_completed']==8,primary_A_minus_R_gt_1=A['accept_delta_vs_R_U']>1,
        positive_cases_ge_3=sum(row['accept_delta_vs_R_U']>0 for row in case_rows if row['arm']=='A')>=3,
        A_ge_F=A['accept_delta_vs_F_U']>=0,A_gt_S_A=A['accept_opportunity_U']>S['accept_opportunity_U'],
        raw_regret_A_le_R=A['regret_U']<=finite(old_macro['R']['regret_U']))
    progress.check();progress.change('export')
    write_csv(progress.out/'group_metrics.csv',group_rows);write_csv(progress.out/'case_metrics.csv',case_rows)
    write_csv(progress.out/'macro_metrics.csv',macro)
    return dict(status='COMPLETE',decision='PASS_REQUEST_ONLY' if all(gates.values()) else 'STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE',
        primary_U=A['accept_delta_vs_R_U'],A_minus_L_U=A['accept_delta_vs_L_U'],gates=gates,
        case_metrics=case_rows,macro_metrics=macro,
        inherited_macro_controls={arm:{k:v for k,v in row.items() if k!='_source_line'} for arm,row in old_macro.items()})

def save_report(out,result):
    lines=['# 接受收益目标变体v01','',f"**{result['status']}**。",'']
    if result['status']=='COMPLETE':
        lines +=[f"结论：**{result['decision']}**。",'',f"唯一主要指标D_accept(A−R)={result['primary_U']:+.9f}U；A−原L={result['A_minus_L_U']:+.9f}U。",'',
            '|实例|源组|D_accept(A−R)/U|A−L/U|A−F/U|A−S_A/U|A原完整ΔU/U|A遗憾/U|车辆数|',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for row in result['case_metrics']:
            if row['arm']=='A':lines.append('|'+row['case']+'|'+str(row['groups'])+'|'+
                '|'.join(f"{row[k]:.6f}" for k in ('accept_delta_vs_R_U','accept_delta_vs_L_U','accept_delta_vs_F_U',
                    'accept_delta_vs_S_A_U','delta_U','regret_U','vehicles'))+'|')
        lines+=['','## 费用分解','',
            '|处理|a(y)/U|原完整ΔU/U|品质gain/U|距离gain/U|制冷gain/U|接受品质gain/U|接受距离gain/U|接受制冷gain/U|',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for row in result['macro_metrics']:
            lines.append('|'+row['arm']+'|'+'|'.join(f"{row[k]:.6f}" for k in ('accept_opportunity_U','delta_U','quality_gain_U',
                'distance_gain_U','refrigeration_gain_U','accepted_quality_gain_U','accepted_distance_gain_U','accepted_refrigeration_gain_U'))+'|')
        lines+=['','费用gain正值表示费用减少。接受机会三费用始终使用同一个1[y>1e−7]和同一选择集合；原y和费用没有改写。','',
            '## 一次性门槛','', '|门槛|通过|','|---|---|']+[f'|{key}|{value}|' for key,value in result['gates'].items()]
    if result.get('failure'):lines+=['','## 停止原因','',result['failure']]
    lines+=['','## 固定定义与范围','',
        '原a02已支持146组/15864候选、原四维x、四个实例留出、源组权重、mean/std、原始y尺度s_y和固定置换全部继承；不重新准入、排重、隔离或生成特征。',
        '唯一改动为训练监督由y变为a(y)。组中心化跟随该目标变化，目标尺度保持原y的训练侧值。S_A使用原order映射，无重新抽样。L/R/F/O原结果直接对接，没有重拟合或重新打分。',
        '本批结果是四个历史可见fold0/train实例的已访问候选池内回顾性选择机会，不是在线收益或空间泛化。源转移、候选数不等和最低组支持筛选偏差仍在；搜索种子、源组与候选不是独立实例。',
        'T仅为原上界参照，未重算；目标变体结果不将旧失败全部归因为损失函数。即使通过，也仅允许提出后续申请。',
        '原审计层级、引用与候选ID保留于candidate_scores.csv、group_metrics.csv和a02原记录；原独立offer不扩授给严格层级候选。平分按全部最高分±1e−12集合均匀处理。原表示碰撞统计引用a02 feature_collisions.csv。','',
        '## 资源与保全','',
        '实际拟合计数、阶段耗时见result.json/progress.jsonl；原尺度与训练组记录见parameters_*及fixed_panel_identity.json；CPU、线程、内存和输出观测见resource_observation.json。',
        '本地单CPU/线程1、GPU关闭，2GiB/100MiB/900秒保护，逐拟合≤30秒。失败零自动重试。',
        'a01/a02历史原件及原STOP_FIXED_FOUR_FEATURE_RIDGE_RULE保持；METHOD_FINAL、12终点、16/5/4/4及其他STOP不变。无validation、正式测试或在线实验，监控PAUSED，不提交推送。报告后停止。','']
    (out/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')

def numerical(request_path,out):
    progress=Progress(out);result=dict(status='NOT_COMPLETE',primary_U=None)
    try:
        request=json.loads(request_path.read_text(encoding='utf-8'));progress.event('numeric_start',version=VERSION)
        groups,splits,og,oc,om,collisions=load_fixed_panel(request,progress)
        models=fit_eight(groups,splits,progress)
        result.update(score_models(groups,splits,models,og,oc,om,collisions,progress))
    except NotReady as error:
        result.update(status='NOT_READY',failure=str(error));progress.event('reference_rejected',reason=str(error))
    except Exception as error:
        result.update(status='NOT_COMPLETE',failure=repr(error))
        (out/'failure_traceback.txt').write_text(traceback.format_exc(),encoding='utf-8');progress.event('failed',reason=repr(error))
    finally:
        save_report(out,result);progress.finish(result)
    return 0 if result['status'] in ('COMPLETE','NOT_READY') else 1

def self_test(out):
    import unittest
    class Checks(unittest.TestCase):
        def test_target_and_centering_keep_raw_y(self):
            raw=[-2.,2.,4.];self.assertEqual(centered_utility(raw,2.),[-1.,0.,1.]);self.assertEqual(raw,[-2.,2.,4.])
            self.assertEqual([utility(v) for v in (-2.,0.,EPS,2*EPS)],[0.,0.,0.,2*EPS])
        def test_stored_permutation_direction_and_scale(self):
            self.assertEqual(centered_utility([-2.,2.,4.],2.,[2,0,1]),[1.,-1.,0.])
            with self.assertRaises(NotReady):centered_utility([1.,2.],2.,[0,0])
            with self.assertRaises(NotReady):centered_utility([1.,2.],0.)
        def test_fixed_input_statistics_and_no_score_clipping(self):
            mean=[1.,2.,3.,4.];std=[2.,2.,2.,2.]
            self.assertEqual(standardized_rows([[3.,0.,5.,2.]],mean,std),[[1.,-1.,1.,-1.]])
            self.assertEqual(mean,[1.,2.,3.,4.]);self.assertEqual(std,[2.,2.,2.,2.])
            self.assertEqual(tied_maxima([-2.,-2.,-3.]),[0,1])
        def test_same_candidate_accept_costs_and_uniform_ties(self):
            items=[dict(labels=[3.,1.,1.,1.],vehicles=2,observations=[dict(audit_level='ORIGINAL_STRICT_ONLY')]),
                dict(labels=[-3.,-1.,-1.,-1.],vehicles=3,observations=[dict(audit_level='ORIGINAL_STRICT_ONLY')])]
            values=selection_metrics(items,[0,1],3.)
            self.assertEqual(values['delta_U'],0.);self.assertEqual(values['accept_opportunity_U'],1.5)
            self.assertEqual(sum(values['accepted_'+k+'_gain_U'] for k in ('quality','distance','refrigeration')),1.5)
        def test_real_progress_and_missing_field_stop_record(self):
            scratch=out/'scratch'/'data_free_progress';scratch.mkdir(parents=True,exist_ok=False)
            progress=Progress(scratch)
            with self.assertRaises(NotReady):finite(None)
            progress.event('reference_rejected',reason='artificial missing value')
            progress.finish(dict(status='NOT_READY',primary_U=None))
            record=json.loads((scratch/'result.json').read_text(encoding='utf-8'))
            events=[json.loads(line) for line in (scratch/'progress.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(record['counts']['fits_started'],0);self.assertEqual(record['status'],'NOT_READY')
            self.assertEqual(events[-1]['event'],'finished');self.assertIn('elapsed_s',events[-1])
    start=time.perf_counter()
    with (out/'data_free_tests.log').open('x',encoding='utf-8') as log:
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',tests=result.testsRun,failures=len(result.failures),
        errors=len(result.errors),wall_s=time.perf_counter()-start,artificial_samples_only=True,fits=0,
        numpy_imported='numpy' in sys.modules,archive_reads=0,neural_forwards=0,route_evaluations=0)
    write_json(out/'data_free_tests.json',record);return 0 if result.wasSuccessful() else 1

def launcher(request,out):
    if out.resolve()!=OUT.resolve():raise RuntimeError('only the approved v01 directory is allowed')
    out.mkdir(parents=True,exist_ok=False)
    import psutil
    own=psutil.Process();cpu=min(own.cpu_affinity());own.cpu_affinity([cpu]);start=time.perf_counter()
    write_json(out/'execution.json',dict(version=VERSION,authorization='user one-time acceptance utility target variant',
        frozen_request=json.loads(request.read_text(encoding='utf-8')),CPU=cpu,numeric_threads=1,GPU=False,
        python=sys.version,platform=platform.platform(),environment={k:os.environ.get(k) for k in
            ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','CUDA_VISIBLE_DEVICES','JAX_PLATFORMS')},
        command=[sys.executable,'-B',str(Path(__file__).resolve()),'--request',str(request),'--output',str(out)],
        automatic_retries=0))
    snapshot=out/'source_snapshot';snapshot.mkdir()
    for source in (Path(__file__),request,HERE/'reference_inventory.json',HERE/'matrix8_DRAFT.csv'):
        shutil.copyfile(source,snapshot/source.name)
    peak=0;output_peak=0;limit=None;active=None
    try:
        with (out/'run.log').open('x',encoding='utf-8') as log:
            for mode in ('--self-test','--worker'):
                write_json(out/('test_started.json' if mode=='--self-test' else 'numeric_started.json'),
                    dict(utc=datetime.now(timezone.utc).isoformat(),mode=mode))
                active=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--request',str(request),'--output',str(out),mode],
                    stdout=log,stderr=subprocess.STDOUT,env=os.environ.copy(),creationflags=subprocess.CREATE_NO_WINDOW)
                proc=psutil.Process(active.pid);phase_begin=time.perf_counter()
                while active.poll() is None:
                    try:rss=own.memory_info().rss+proc.memory_info().rss
                    except psutil.NoSuchProcess:break
                    peak=max(peak,rss);size=sum(p.stat().st_size for p in out.rglob('*') if p.is_file());output_peak=max(output_peak,size)
                    if rss>2*1024**3:limit='working set cap'
                    if size>100*1024**2:limit='output cap'
                    if time.perf_counter()-start>900:limit='total time cap'
                    if mode=='--self-test' and time.perf_counter()-phase_begin>180:limit='preparation test time cap'
                    live=out/'live.json'
                    if mode=='--worker' and live.exists():
                        try:
                            state=json.loads(live.read_text(encoding='utf-8'))
                            elapsed=time.perf_counter()-phase_begin-state['elapsed_s']+state['phase_elapsed_s']
                            if elapsed>{'prepare':180,'fit':30,'score':120,'export':60}[state['phase']]+1:limit='stage cap'
                        except json.JSONDecodeError:pass
                    if limit:active.kill();break
                    time.sleep(.1)
                code=active.wait()
                if code or limit:break
        if code or limit:
            if not (out/'result.json').exists():
                write_json(out/'result.json',dict(status='NOT_COMPLETE',primary_U=None,
                    failure=limit or 'data-free checks/worker failed',fits_started=0 if not (out/'numeric_started.json').exists() else None))
                (out/'REPORT.md').write_text('# 接受收益目标变体v01\n\nNOT_COMPLETE\n\n'+str(limit or 'pre-numerical checks failed')+'\n',encoding='utf-8')
    except Exception:
        if active is not None and active.poll() is None:active.kill();active.wait()
        code=1;(out/'launcher_failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
        if not (out/'REPORT.md').exists():(out/'REPORT.md').write_text('# 接受收益目标变体v01\n\nNOT_COMPLETE\n',encoding='utf-8')
    write_json(out/'resource_observation.json',dict(CPU=cpu,numeric_threads=1,GPU=False,peak_parent_plus_child_RSS_bytes=peak,
        output_peak_bytes=output_peak,launcher_wall_s=time.perf_counter()-start,limit_failure=limit,exit_code=code))
    (out/'run.exit').write_text(str(code)+'\n',encoding='utf-8')
    if (out/'result.json').exists():
        value=json.loads((out/'result.json').read_text(encoding='utf-8'))
        print(json.dumps({key:value.get(key) for key in ('status','decision','primary_U','A_minus_L_U','gates','counts','failure')},ensure_ascii=False))
    return code

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--request',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--self-test',action='store_true');parser.add_argument('--worker',action='store_true');args=parser.parse_args()
    if args.self_test or args.worker:
        import psutil
        process=psutil.Process();process.cpu_affinity([min(process.cpu_affinity())])
    raise SystemExit(self_test(args.output) if args.self_test else numerical(args.request,args.output) if args.worker else launcher(args.request,args.output))
