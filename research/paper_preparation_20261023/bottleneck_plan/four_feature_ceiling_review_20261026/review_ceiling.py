"""Read-only ceiling of archived, exactly equal four-feature classes."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'
import csv
from collections import defaultdict
from datetime import datetime,timezone
from fractions import Fraction
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
import psutil

OUT=Path(__file__).resolve().parent
ROOT=Path('D:/PyCharm_/MASKCO-Main')
A02=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02'
CASES=('r101','r201','rc101','rc201')
TOL=1e-7
COUNTER_KEYS=('fits','weight_reads','neural_forwards','route_evaluations','independent_recomputations',
              'solver_calls','repair_calls','searches','new_labels','remote_connections')

def dump(path,data):
    with path.open('w',encoding='utf-8',newline='\n') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n');stream.flush()

def table(path,rows):
    fields=list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)

def check(ok,message):
    if not ok:raise ValueError(message)

def finite(value):
    number=float(value);check(math.isfinite(number),'missing or nonfinite required numeric field');return number

def avg(values):
    return math.fsum(values)/len(values)

def a_y(item):
    value=item['labels'][0]
    return value if value>TOL else 0.

def audited(item):
    return any(o['audit_level']=='ORIGINAL_INDEPENDENT_AUDITED_OFFER' for o in item['observations'])

def mean_metrics(items):
    result=dict(accept_U=avg([a_y(item) for item in items]),
        raw_delta_U=avg([item['labels'][0] for item in items]),
        positive_probability=sum(item['labels'][0]>TOL for item in items)/len(items),
        original_audited_probability=sum(audited(item) for item in items)/len(items),
        vehicles=avg([finite(item['vehicles']) for item in items]))
    for index,name in enumerate(('quality','distance','refrigeration'),1):
        result[name+'_gain_U']=avg([item['labels'][index] for item in items])
        result['accepted_'+name+'_gain_U']=avg([item['labels'][index] if item['labels'][0]>TOL else 0. for item in items])
    check(abs(result['accept_U']-math.fsum(result['accepted_'+name+'_gain_U'] for name in ('quality','distance','refrigeration')))<=TOL,
          'selected opportunity/component disagreement')
    return result

def read_csv(name):
    with (A02/name).open(encoding='utf-8-sig',newline='') as stream:
        return [(line,row) for line,row in enumerate(csv.DictReader(stream),2)]

def compute():
    started=time.perf_counter();times={};phase='text_reading';groups=defaultdict(list)
    completed=[];class_rows=[];sources=[];boundary_groups=[]
    result=dict(status='PARTIAL_EVIDENCE_REVIEW',decision=None,base_budget=[16,5,4,4],
                monitor='PAUSED',formal_tests=False,**{key:0 for key in COUNTER_KEYS})
    def guard():
        if time.perf_counter()-started>300:raise RuntimeError('300 second wall limit')
        if psutil.Process().memory_info().rss>2*1024**3:raise RuntimeError('2 GiB working-set limit')
    def event(name,**fields):
        with (OUT/'progress.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(event=name,elapsed_s=time.perf_counter()-started,phase=phase,**fields),ensure_ascii=False)+'\n');stream.flush()
    try:
        event('reading_started')
        with (A02/'admitted_candidates.jsonl').open(encoding='utf-8') as stream:
            for line,text in enumerate(stream,1):
                item=json.loads(text)
                if not item['group_supported']:continue
                check(item['case'] in CASES,'unexpected case in supported records')
                check(len(item['x'])==4 and len(item['labels'])==4,'feature or label dimension')
                item['x']=tuple(finite(x) for x in item['x'])
                item['labels']=tuple(finite(x) for x in item['labels'])
                check(abs(item['labels'][0]-math.fsum(item['labels'][1:]))<=TOL,'archived component conflict')
                check(bool(item['refs']) and bool(item['observations']),'missing original references/audit provenance')
                for obs in item['observations']:
                    check(obs['audit_level'] in ('ORIGINAL_STRICT_ONLY','ORIGINAL_INDEPENDENT_AUDITED_OFFER'),
                          'unknown original audit level')
                item['_line']=line;groups[item['source_group']].append(item)
                if line%256==0:guard()
        check(len(groups)==146 and sum(map(len,groups.values()))==15864,'supported scope is not 146 groups / 15864 candidates')
        group_index=read_csv('group_metrics.csv');case_index=read_csv('case_metrics.csv');collision_index=read_csv('feature_collisions.csv')
        old_group={};old_case={};old_collision={}
        for line,row in group_index:
            key=(row['source_group'],row['arm']);check(key not in old_group,'duplicate archived group metrics');old_group[key]=(line,row)
        for line,row in case_index:
            key=(row['case'],row['arm']);check(key not in old_case,'duplicate archived case metrics');old_case[key]=(line,row)
        for line,row in collision_index:
            check(row['source_group'] not in old_collision,'duplicate archived collision summary')
            old_collision[row['source_group']]=(line,row)
        times['text_reading_s']=time.perf_counter()-started;phase='aggregation';aggregation_started=time.perf_counter()
        event('fixed_scope_loaded',groups=len(groups),candidates=15864)
        for group_id,items in sorted(groups.items()):
            guard();case=items[0]['case'];check(all(item['case']==case for item in items),'mixed case in original source group')
            classes=defaultdict(list)
            for item in items:classes[item['x']].append(item)
            check(len(items)>=4,'supported group below original support')
            c_line,c_record=old_collision[group_id]
            check(int(c_record['candidates'])==len(items) and int(c_record['distinct_vectors'])==len(classes),
                  'archived exact-class coverage disagreement')
            means={x:sum((Fraction.from_float(a_y(item)) for item in members),Fraction())/len(members)
                   for x,members in classes.items()}
            best_mean=max(means.values())
            best_x=[x for x,value in means.items() if value==best_mean]
            best_ay=max(a_y(item) for item in items)
            best_items=[item for item in items if a_y(item)==best_ay]
            R=mean_metrics(items);O=mean_metrics(best_items)
            selected_metrics=[mean_metrics(classes[x]) for x in best_x]
            T={key:avg([value[key] for value in selected_metrics]) for key in selected_metrics[0]}
            T['accept_U']=float(best_mean)
            check(abs(T['accept_U']-math.fsum(T['accepted_'+name+'_gain_U'] for name in ('quality','distance','refrigeration')))<=TOL,
                  'ceiling component sum conflict')
            l_line,L=old_group[group_id,'L'];r_line,old_R=old_group[group_id,'R']
            check(L['case']==old_R['case']==case,'metric/source group case conflict')
            check(int(L['candidates'])==len(items),'old L candidate coverage conflict')
            for key,old_key in (('accept_U','accept_opportunity_U'),('raw_delta_U','delta_U')):
                check(abs(R[key]-finite(old_R[old_key]))<=TOL,'new R vs original R conflict')
            L_accept=finite(L['accept_opportunity_U'])
            check(T['accept_U']>=R['accept_U']-TOL and O['accept_U']>=T['accept_U']-TOL
                  and T['accept_U']>=L_accept-TOL,'ceiling/R/O/L inequality conflict')
            record=dict(source_group=group_id,case=case,candidates=len(items),classes=len(classes),
                positive_candidates=sum(item['labels'][0]>TOL for item in items),
                positive_classes=sum(value>0 for value in means.values()),
                original_audited_candidates=sum(audited(item) for item in items),
                strict_only_candidates=sum(not audited(item) for item in items),
                best_classes=len(best_x),candidates_in_best_classes=sum(len(classes[x]) for x in best_x),
                minimum_class_size=min(map(len,classes.values())),maximum_class_size=max(map(len,classes.values())),
                R_U=R['accept_U'],O_U=O['accept_U'],T_U=T['accept_U'],L_U=L_accept,
                T_minus_R_U=T['accept_U']-R['accept_U'],O_minus_T_U=O['accept_U']-T['accept_U'],
                T_minus_L_U=T['accept_U']-L_accept,
                L_group_metrics_ref=f'{(A02/"group_metrics.csv").as_posix()}:{l_line}',
                R_group_metrics_ref=f'{(A02/"group_metrics.csv").as_posix()}:{r_line}',
                feature_collision_ref=f'{(A02/"feature_collisions.csv").as_posix()}:{c_line}',
                candidate_jsonl_lines=';'.join(str(item['_line']) for item in items),
                original_evidence_ids=';'.join(ref for item in items for ref in item['refs']))
            for arm,values in (('R',R),('O',O),('T',T)):
                record.update({arm+'_'+key:value for key,value in values.items() if key!='accept_U'})
            for name in ('quality','distance','refrigeration'):
                record['L_accepted_'+name+'_gain_U']=finite(L['accepted_'+name+'_gain_U'])
                record['T_minus_R_accepted_'+name+'_gain_U']=T['accepted_'+name+'_gain_U']-R['accepted_'+name+'_gain_U']
            completed.append(record)
            for class_index,(x,members) in enumerate(classes.items(),1):
                values=mean_metrics(members);class_id=group_id+':C'+str(class_index)
                near_positive=sum(0<item['labels'][0]<=TOL for item in members)
                if near_positive:boundary_groups.append(dict(source_group=group_id,class_id=class_id,positive_below_or_at_cutoff=near_positive))
                class_rows.append(dict(source_group=group_id,case=case,class_id=class_id,x=json.dumps(x),
                    x_binary_exact=';'.join(value.hex() for value in x),members=len(members),
                    positive_candidates=sum(item['labels'][0]>TOL for item in members),
                    is_T_maximum=x in best_x,mean_a_y_U=float(means[x]),
                    exact_mean_numerator=means[x].numerator,exact_mean_denominator=means[x].denominator,
                    O_within_class_U=max(a_y(item) for item in members),
                    original_audited_candidates=sum(audited(item) for item in members),
                    candidate_jsonl_lines=';'.join(str(item['_line']) for item in members),
                    original_evidence_ids=';'.join(ref for item in members for ref in item['refs']),**values))
            sources.append(dict(source_group=group_id,case=case,
                a02_lines=[item['_line'] for item in items],original_provenance=[dict(refs=item['refs'],observations=item['observations']) for item in items]))
        case_rows=[]
        for case in CASES:
            selected=[row for row in completed if row['case']==case]
            expected={'r101':37,'r201':37,'rc101':48,'rc201':24}[case]
            check(len(selected)==expected,'fixed per-case group coverage disagreement')
            keys=[key for key,value in selected[0].items() if isinstance(value,(int,float)) and key not in
                  ('candidates','classes','positive_candidates','positive_classes','original_audited_candidates','strict_only_candidates','best_classes','candidates_in_best_classes','minimum_class_size','maximum_class_size')]
            row=dict(case=case,groups=len(selected),candidate_count=sum(item['candidates'] for item in selected),
                class_count=sum(item['classes'] for item in selected),positive_candidate_count=sum(item['positive_candidates'] for item in selected),
                original_audited_candidate_count=sum(item['original_audited_candidates'] for item in selected),
                positive_T_minus_R_groups=sum(item['T_minus_R_U']>TOL for item in selected),
                tied_best_class_groups=sum(item['best_classes']>1 for item in selected),
                mean_class_size=sum(item['candidates'] for item in selected)/sum(item['classes'] for item in selected),
                mean_maximum_class_size=avg([item['maximum_class_size'] for item in selected]),
                **{key:avg([item[key] for item in selected]) for key in keys})
            for arm,key in (('R','R_U'),('L','L_U')):
                source_line,old=old_case[case,arm]
                check(abs(row[key]-finite(old['accept_opportunity_U']))<=TOL,'case mean vs inherited case metrics conflict')
                row[arm+'_case_metrics_ref']=f'{(A02/"case_metrics.csv").as_posix()}:{source_line}'
            case_rows.append(row)
        macro={key:avg([row[key] for row in case_rows]) for key in case_rows[0] if isinstance(case_rows[0][key],(int,float)) and key not in ('groups','candidate_count','class_count','positive_candidate_count','original_audited_candidate_count','positive_T_minus_R_groups','tied_best_class_groups')}
        certain=sum(row['T_minus_R_U']>TOL for row in case_rows)
        possible=sum(row['T_minus_R_U']>=-TOL for row in case_rows)
        margin=macro['T_minus_R_U']-1.
        if margin>TOL and certain>=3:decision='FEATURE_CEILING_NOT_EXCLUDING'
        elif margin< -TOL or possible<3:decision='FEATURE_CEILING_FAIL'
        else:decision='FEATURE_CEILING_BOUNDARY'
        result.update(status='COMPLETE' if decision!='FEATURE_CEILING_BOUNDARY' else 'BOUNDARY_EVIDENCE_REVIEW',
            decision=decision,groups=len(completed),candidates=15864,feature_classes=len(class_rows),
            macro=macro,positive_cases_certain=certain,positive_cases_possible=possible,
            necessary_mean_gt_1=macro['T_minus_R_U']>1.,necessary_positive_cases_ge_3=certain>=3,
            exact_x_classes=True,rounding_used=False,exact_class_mean_comparison='Fraction of archived binary64 a(y)',
            best_class_tie_policy='uniform over all exactly maximizing classes, uniform within each class',
            near_cutoff_records=boundary_groups,metric_tolerance_U=TOL)
        times['aggregation_s']=time.perf_counter()-aggregation_started
        phase='export';export_started=time.perf_counter();guard()
        table(OUT/'group_ceiling.csv',completed);table(OUT/'case_ceiling.csv',case_rows);table(OUT/'feature_classes.csv',class_rows)
        dump(OUT/'source_index.json',dict(input_files=[str(A02/name) for name in ('admitted_candidates.jsonl','group_metrics.csv','case_metrics.csv','feature_collisions.csv')],
            original_protocol=str(ROOT/'research/paper_preparation_20261023/bottleneck_plan/archival_removal_ranking_plan_20261026/validation_protocol.md'),groups=sources))
        text=['# 四特征表示上限：归档诊断','',f"**{decision}**。",'',
            f"固定146个源组、15,864候选，形成{len(class_rows)}个组内精确四维类。未重新准入、排重、提取特征或拟合。",'',
            '|实例|源组|候选|R/U|L/U|T/U|O/U|T−R/U|O−T/U|T−L/U|',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for row in case_rows:
            text.append('|'+row['case']+'|'+str(row['groups'])+'|'+str(row['candidate_count'])+'|'+
                '|'.join(f"{row[key]:.6f}" for key in ('R_U','L_U','T_U','O_U','T_minus_R_U','O_minus_T_U','T_minus_L_U'))+'|')
        text+=['|四实例等权|146|15864|'+'|'.join(f"{macro[key]:.6f}" for key in ('R_U','L_U','T_U','O_U','T_minus_R_U','O_minus_T_U','T_minus_L_U'))+'|','',
            f"必要条件：T−R均值{macro['T_minus_R_U']:.6f}U（门槛>1U）；明确正向实例{certain}/4（要求至少3/4）。",'']
        if decision=='FEATURE_CEILING_NOT_EXCLUDING':
            text+=['该固定表示的乐观上界未排除原门槛；归档内存在当前L没有实现的回顾性空间，同时O−T仍量化了同特征不可区分损失。不能把未实现空间归因为损失函数问题、泛化失败或某个单独训练因素，也不批准更换模型或增加特征。','']
        elif decision=='FEATURE_CEILING_FAIL':
            text+=['即使事后知道最佳特征类，该表示和平分规则在这份有限归档支持内仍不足以达到必要门槛。此结论不外推至未访问动作或整个MASKCO研究。','']
        else:text+=['必要判据接近数值容差，保留边界，不强制作通过/失败二分。','']
        text+=['## 定义与费用选择','',
            'a(y)=y（y>1e−7U），否则为0。R为所有候选a(y)均值；O为候选最大a(y)；T为原四维等价类内a(y)均值的最大值。L直接引用a02 group_metrics.csv，不重跑模型。',
            'x按原浮点四元组精确相等分组，不四舍五入。类均值用原binary64标签的精确有理数比较；全部最大类保留。多个最大类时，对类等权，再在类内均匀，不能将不同大小的最大类合并为候选等权。类编号仅为引用，不决定选择。',
            '每项费用沿同一所选类及相同权重取均值；接受机会费用使用同一个1[y>1e−7]指示量。原完整ΔU与三费用另列，不为单项费用分别挑类。O的费用对全部最大a(y)候选等权。',
            '逐类成员数、正候选分布、精确均值、全部T最大类和原审计层级见feature_classes.csv；逐组差值、分解与L/R行引用见group_ceiling.csv。','',
            '## 推断边界','',
            'T只约束固定源组中、只使用这四个x且同特征均匀平分的规则。它允许每个源组事后独立挑类，比单一跨实例可学习函数更乐观。T不是可学习策略、在线收益或未访问动作上界；T−L不是损失函数的因果归因。',
            'O−T是此归档支持内的不可区分代价；两项差距可以同时存在，不将诊断强行解释成表示/模型二选一。',
            '原归档受接受即转移、不同候选数和最低候选数选择影响。先源组等权、再四实例等权；候选、源组和搜索种子不作为独立实例。四例及几何历史可见，不是正式测试或未见空间泛化。',
            '审计覆盖沿用原严格/独立offer字段，不升级候选资格、不重新审计。source_index.json保留原证据ID及原文件引用，但不打开这些外部原件。','',
            '## 资源与交付','',
            '单CPU/线程1、GPU禁用，工作集≤2GiB、输出≤50MiB、墙钟≤300秒；阶段耗时和峰值见timing.json/resource_observation.json。仅现有归档的读取、汇总、导出，无参数拟合、权重读取、前向、路线评价、独立复算、求解、repair、搜索、补标签或远端操作。',
            'STOP_FIXED_FOUR_FEATURE_RIDGE_RULE和全部旧STOP保持；METHOD_FINAL、12终点、16/5/4/4不变，正式测试关闭、监控PAUSED。报告后停止。','']
        (OUT/'README.md').write_text('\n'.join(text),encoding='utf-8')
        times['export_s']=time.perf_counter()-export_started
        times['analysis_wall_s']=time.perf_counter()-started
        dump(OUT/'summary.json',result);dump(OUT/'timing.json',times);event('finished',decision=decision)
        guard()
    except Exception as error:
        result.update(status='PARTIAL_EVIDENCE_REVIEW',decision=None,error=repr(error),completed_groups=len(completed))
        table(OUT/'group_ceiling_partial.csv',completed)
        dump(OUT/'summary.json',result)
        (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
        (OUT/'README.md').write_text('# 四特征表示上限\n\nPARTIAL_EVIDENCE_REVIEW\n\n'+repr(error)+'\n',encoding='utf-8')
        times['wall_at_stop_s']=time.perf_counter()-started;dump(OUT/'timing.json',times)
        return 1
    return 0

def main():
    process=psutil.Process();cpu=min(process.cpu_affinity());process.cpu_affinity([cpu])
    if '--worker' in sys.argv:return compute()
    with (OUT/'started.json').open('x',encoding='utf-8') as stream:
        json.dump(dict(utc=datetime.now(timezone.utc).isoformat(),CPU=cpu,numeric_threads=1,GPU=False,
            input_scope='a02 group_supported=true only',limits=dict(wall_s=300,RSS_GiB=2,output_MiB=50),
            python=sys.version,platform=platform.platform(),environment={key:os.environ.get(key) for key in
            ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},
            command=[sys.executable,'-B',str(Path(__file__).resolve())]),stream,ensure_ascii=False,indent=2)
    started=time.perf_counter();rss_peak=0;output_peak=0;limit=None
    with (OUT/'run.log').open('x',encoding='utf-8') as log:
        child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker'],
            stdout=log,stderr=subprocess.STDOUT,env=os.environ.copy(),creationflags=subprocess.CREATE_NO_WINDOW)
        child_process=psutil.Process(child.pid)
        while child.poll() is None:
            try:rss=process.memory_info().rss+child_process.memory_info().rss
            except psutil.NoSuchProcess:break
            rss_peak=max(rss_peak,rss)
            size=sum(path.stat().st_size for path in OUT.rglob('*') if path.is_file());output_peak=max(output_peak,size)
            if rss>2*1024**3:limit='working set'
            if size>50*1024**2:limit='output size'
            if time.perf_counter()-started>300:limit='wall time'
            if limit:child.kill();break
            time.sleep(.1)
        code=child.wait()
    if limit:
        dump(OUT/'summary.json',dict(status='PARTIAL_EVIDENCE_REVIEW',decision=None,limit=limit,**{key:0 for key in COUNTER_KEYS}))
        (OUT/'README.md').write_text('# 四特征表示上限\n\nPARTIAL_EVIDENCE_REVIEW\n\nlimit: '+limit+'\n',encoding='utf-8')
    dump(OUT/'resource_observation.json',dict(parent_plus_worker_peak_RSS_bytes=rss_peak,
        output_peak_bytes=output_peak,final_output_bytes=sum(path.stat().st_size for path in OUT.rglob('*') if path.is_file()),
        launcher_wall_s=time.perf_counter()-started,CPU=cpu,numeric_threads=1,GPU=False,limit=limit,exit_code=code))
    (OUT/'run.exit').write_text(str(code)+'\n',encoding='utf-8')
    if (OUT/'summary.json').exists():
        summary=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
        print(json.dumps({key:summary.get(key) for key in ('status','decision','groups','candidates','feature_classes','macro','positive_cases_certain','error')},ensure_ascii=False))
    return code

if __name__=='__main__':raise SystemExit(main())
