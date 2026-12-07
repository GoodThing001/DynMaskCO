"""Finite read-only comparison of exact archived feature-class pairs."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'
import csv
from collections import Counter,defaultdict
from datetime import datetime,timezone
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import traceback
import psutil

ROOT=Path('D:/PyCharm_/MASKCO-Main');OUT=Path(__file__).resolve().parent
SOURCE=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a02/admitted_candidates.jsonl'
DRAFT=ROOT/'research/paper_preparation_20261023/bottleneck_plan/acceptance_utility_post_review_20261027/后续方向_DRAFT.md'
CASES=('r101','r201','rc101','rc201');EPS=1e-7
FEES=('quality','distance','refrigeration')
METRICS=('accept_U','raw_U','nonaccept_U','quality_gain_U','distance_gain_U','refrigeration_gain_U',
         'accepted_quality_gain_U','accepted_distance_gain_U','accepted_refrigeration_gain_U',
         'nonaccept_quality_gain_U','nonaccept_distance_gain_U','nonaccept_refrigeration_gain_U')

class Partial(Exception):pass
class NotReady(Exception):pass

def require(ok,message):
    if not ok:raise NotReady(message)

def average(values):return math.fsum(values)/len(values)

def dump(path,value):
    with path.open('w',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n');stream.flush()

def table(path,rows):
    if not rows:path.write_text('',encoding='utf-8');return
    names=list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=names);writer.writeheader();writer.writerows(rows)

def class_values(items):
    result={}
    accepted=[item['labels'][0] if item['labels'][0]>EPS else 0. for item in items]
    result['accept_U']=average(accepted);result['raw_U']=average([item['labels'][0] for item in items])
    result['nonaccept_U']=result['raw_U']-result['accept_U']
    for index,fee in enumerate(FEES,1):
        result[fee+'_gain_U']=average([item['labels'][index] for item in items])
        result['accepted_'+fee+'_gain_U']=average([item['labels'][index] if item['labels'][0]>EPS else 0. for item in items])
        result['nonaccept_'+fee+'_gain_U']=result[fee+'_gain_U']-result['accepted_'+fee+'_gain_U']
    return result

def sign(value):return 1 if value>EPS else -1 if value< -EPS else 0

def worker():
    started=time.perf_counter();phase='reading';groups=defaultdict(list);pair_records={};contributions=0
    completed_groups=[];class_rows=[];timing={};holdout_rows=[];direction_rows=[]
    result=dict(status='PARTIAL_EVIDENCE_REVIEW',rc201_decision=None,groups_complete=0,
        base_budget=[16,5,4,4],monitor='PAUSED',formal_tests=False,
        fits=0,linear_scores=0,neural_weights=0,forwards=0,route_evaluations=0,
        independent_recomputations=0,solvers=0,repair=0,searches=0,new_labels=0,remote_connections=0)
    def event(name,**fields):
        with (OUT/'progress.jsonl').open('a',encoding='utf-8') as log:
            log.write(json.dumps(dict(event=name,phase=phase,elapsed_s=time.perf_counter()-started,
                distinct_pairs=len(pair_records),source_pair_contributions=contributions,**fields),ensure_ascii=False)+'\n');log.flush()
    def guard():
        if time.perf_counter()-started>=300:raise Partial('300 second wall limit')
        if psutil.Process().memory_info().rss>=2*1024**3:raise Partial('2 GiB working-set limit')
        if sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file())>=50*1024**2:raise Partial('50 MiB output limit')
    try:
        event('read_start')
        with SOURCE.open(encoding='utf-8') as stream:
            for line,text in enumerate(stream,1):
                item=json.loads(text)
                if not item['group_supported']:continue
                require(item['case'] in CASES and len(item['x'])==4 and len(item['labels'])==4,'fixed record identity unavailable')
                require(bool(item['refs']) and bool(item['observations']),'missing source or audit references')
                item['x']=tuple(float(v) for v in item['x']);item['labels']=tuple(float(v) for v in item['labels'])
                require(all(math.isfinite(v) for v in item['x']+item['labels']),'missing or nonfinite original values')
                item['_line']=line;groups[item['source_group']].append(item)
                if line%512==0:guard()
        require(len(groups)==146 and sum(map(len,groups.values()))==15864,'fixed 146/15864 scope unavailable')
        require(Counter(items[0]['case'] for items in groups.values())==dict(r101=37,r201=37,rc101=48,rc201=24),
            'fixed per-case group identity mismatch')
        for items in groups.values():require(len({item['case'] for item in items})==1,'mixed-case source group')
        timing['text_reading_s']=time.perf_counter()-started
        phase='pair_aggregation';aggregation_started=time.perf_counter();event('scope_loaded',groups=146,candidates=15864)
        group_classes={}
        with (OUT/'source_pair_contributions.csv').open('x',encoding='utf-8-sig',newline='') as stream:
            names=['pair_id','case','source_group','class_low_x','class_high_x','low_size','high_size']+list(METRICS)
            writer=csv.DictWriter(stream,fieldnames=names);writer.writeheader()
            for gid,items in sorted(groups.items()):
                guard();case=items[0]['case'];classes=defaultdict(list)
                for item in items:classes[item['x']].append(item)
                group_classes[gid]=classes;class_means={x:class_values(members) for x,members in classes.items()}
                for x,members in classes.items():
                    class_rows.append(dict(case=case,source_group=gid,x=json.dumps(x),x_binary=';'.join(v.hex() for v in x),
                        candidates=len(members),positive_candidates=sum(item['labels'][0]>EPS for item in members),
                        original_audited_candidates=sum(any(o['audit_level']=='ORIGINAL_INDEPENDENT_AUDITED_OFFER' for o in item['observations']) for item in members),
                        input_lines=';'.join(str(item['_line']) for item in members),
                        evidence_ids=';'.join(ref for item in members for ref in item['refs']),**class_means[x]))
                for lo,hi in itertools.combinations(sorted(classes),2):
                    key=(lo,hi)
                    if key not in pair_records:pair_records[key]=dict(id=f'P{len(pair_records)+1:05d}',cases=defaultdict(list))
                    record=pair_records[key]
                    difference={metric:class_means[lo][metric]-class_means[hi][metric] for metric in METRICS}
                    record['cases'][case].append(dict(group=gid,metrics=difference))
                    contributions+=1
                    writer.writerow(dict(pair_id=record['id'],case=case,source_group=gid,
                        class_low_x=json.dumps(lo),class_high_x=json.dumps(hi),
                        low_size=len(classes[lo]),high_size=len(classes[hi]),**difference))
                    if contributions%256==0:stream.flush();guard()
                    if len(pair_records)>=10000 or contributions>=200000:
                        stream.flush();raise Partial('registered class-pair or source-contribution count limit')
                completed_groups.append(gid)
                if len(completed_groups)%16==0:event('groups_aggregated',completed_groups=len(completed_groups))
        # All four instances need at least three distinct source groups for a shared pair.
        eligible={key:record for key,record in pair_records.items()
            if all(len(record['cases'].get(case,[]))>=3 for case in CASES)}
        support_rows=[];case_pair_means={}
        for key,record in pair_records.items():
            row=dict(pair_id=record['id'],class_low_x=json.dumps(key[0]),class_high_x=json.dumps(key[1]),common_support=key in eligible)
            for case in CASES:
                items=record['cases'].get(case,[]);row[case+'_source_groups']=len(items)
                case_pair_means[key,case]={metric:average([item['metrics'][metric] for item in items]) for metric in METRICS} if items else None
                for metric in METRICS:row[case+'_'+metric]=case_pair_means[key,case][metric] if items else None
            support_rows.append(row)
        for heldout in CASES:
            rows=[];covered_groups=set();covered_candidates=set();direction_groups=set();direction_candidates=set()
            for key,record in eligible.items():
                guard();train={metric:average([case_pair_means[key,case][metric] for case in CASES if case!=heldout]) for metric in METRICS}
                test=case_pair_means[key,heldout]
                train_sign=sign(train['accept_U']);test_sign=sign(test['accept_U'])
                direction='near_zero' if train_sign==0 or test_sign==0 else 'reversed' if train_sign!=test_sign else 'same'
                row=dict(heldout_case=heldout,pair_id=record['id'],class_low_x=json.dumps(key[0]),class_high_x=json.dumps(key[1]),
                    train_source_groups=sum(len(record['cases'][case]) for case in CASES if case!=heldout),
                    heldout_source_groups=len(record['cases'][heldout]),train_sign=train_sign,heldout_sign=test_sign,direction=direction)
                row.update({'train_'+metric:train[metric] for metric in METRICS})
                row.update({'heldout_'+metric:test[metric] for metric in METRICS})
                row.update({'heldout_minus_train_'+metric:test[metric]-train[metric] for metric in METRICS})
                rows.append(row);direction_rows.append(row)
                for source in record['cases'][heldout]:
                    gid=source['group'];covered_groups.add(gid)
                    lines={item['_line'] for x in key for item in group_classes[gid][x]}
                    covered_candidates.update(lines)
                    if direction!='near_zero':direction_groups.add(gid);direction_candidates.update(lines)
            comparable=[row for row in rows if row['direction']!='near_zero'];reversed_count=sum(row['direction']=='reversed' for row in comparable)
            support_ok=len(eligible)>=20 and len(comparable)>=20
            ratio=reversed_count/len(comparable) if comparable else None
            status='NOT_READY' if not support_ok else 'ORDER_INCONSISTENCY_OBSERVED' if ratio>.5 else 'ORDER_INCONSISTENCY_NOT_SUPPORTED'
            total_groups=sum(items[0]['case']==heldout for items in groups.values());total_candidates=sum(len(items) for items in groups.values() if items[0]['case']==heldout)
            holdout_rows.append(dict(heldout_case=heldout,status=status,common_support_pairs=len(eligible),
                direction_comparable_pairs=len(comparable),near_zero_pairs=len(rows)-len(comparable),
                reversed_pairs=reversed_count,same_direction_pairs=len(comparable)-reversed_count,reversal_fraction=ratio,
                total_groups=total_groups,total_candidates=total_candidates,common_covered_groups=len(covered_groups),
                common_covered_candidates=len(covered_candidates),direction_covered_groups=len(direction_groups),
                direction_covered_candidates=len(direction_candidates),min_groups_per_case_per_pair=3,
                sufficient_pairs_threshold=20,statement_threshold=.5))
        timing['pair_aggregation_s']=time.perf_counter()-aggregation_started
        phase='export';export_started=time.perf_counter();guard()
        table(OUT/'feature_class_summary.csv',class_rows);table(OUT/'pair_support.csv',support_rows)
        table(OUT/'holdout_pair_directions.csv',direction_rows);table(OUT/'holdout_summary.csv',holdout_rows)
        insufficient=any(row['status']=='NOT_READY' for row in holdout_rows)
        rc=next(row for row in holdout_rows if row['heldout_case']=='rc201')
        result.update(status='NOT_READY' if insufficient else 'COMPLETE_READ_ONLY_DIAGNOSTIC',
            rc201_decision=rc['status'],fixed_groups=146,fixed_candidates=15864,feature_classes=len(class_rows),
            distinct_pairs=len(pair_records),source_pair_contributions=contributions,common_support_pairs=len(eligible),
            holdouts=holdout_rows,groups_complete=len(completed_groups),original_x_exact=True,
            original_labels_unchanged=True,aggregation='class members uniform -> source groups equal -> three train cases equal',
            direction_definition='low-x class mean minus high-x class mean; abs>1e-7 both sides',
            reversal_denominator='only pairs with defined nonzero train and heldout directions',
            interpretation='descriptive relation on shared archival support; no independent-pair inference')
        dump(OUT/'summary.json',result)
        lines=['# 跨实例同特征经济排序一致性：只读诊断','',f"**{result['status']}**。rc201：**{rc['status']}**。",'',
            f"固定146个源组、15,864候选；组内精确四维类{len(class_rows)}个；不同类对{len(pair_records)}个、源内类对贡献{contributions}条，共同支持类对{len(eligible)}个。",'',
            '|留出|共同支持类对|可判方向|近零|反向|同向|反向比例|结论|',
            '|---|---:|---:|---:|---:|---:|---:|---|']
        for row in holdout_rows:
            ratio='未知' if row['reversal_fraction'] is None else f"{row['reversal_fraction']:.6f}"
            lines.append(f"|{row['heldout_case']}|{row['common_support_pairs']}|{row['direction_comparable_pairs']}|{row['near_zero_pairs']}|{row['reversed_pairs']}|{row['same_direction_pairs']}|{ratio}|{row['status']}|")
        lines+=['','每实例至少3个原源组同时出现同一类对才进入共同支持。两侧组均值差的绝对值均>1e−7U才判方向，近零单列；反向比例分母为可判方向对。至少20个合格可判方向对才有草案中的描述资格。类对、源组、候选和种子均不是独立实例，不作显著性检验。','',
            '## 覆盖','', '|留出|共同支持覆盖源组/全部|覆盖候选/全部|可判方向覆盖源组|可判方向覆盖候选|',
            '|---|---:|---:|---:|---:|']
        for row in holdout_rows:lines.append(f"|{row['heldout_case']}|{row['common_covered_groups']}/{row['total_groups']}|{row['common_covered_candidates']}/{row['total_candidates']}|{row['direction_covered_groups']}|{row['direction_covered_candidates']}|")
        if insufficient:
            lines+=['','## 判断','',
                '共同支持或可判方向支持不足，保留NOT_READY；不把有限对中的反向比例解释成rc201迁移失配或关系稳定。没有放宽每实例3源组、20合格类对或近零规则。全部已完成关系仍保留供核查。']
        else:
            lines+=['','## 判断','',
                'rc201的预定描述结论为'+rc['status']+'。这仅反映原共同支持内、同特征类对的经济差方向；不能单独证明跨实例迁移失配是A的失败原因，也不能证明原表示或监督目标必然无效。']
        lines+=['','## 经济分解与来源','',
            '每源组的两类差统一取低字典序x类减高字典序x类；类内对原候选均匀。原完整ΔU、a(y)、未接受部分以及品质/距离/制冷差均沿同一两类定义。源组等权后形成每实例类对均值，再对训练三实例等权。',
            '逐源原差与费用见source_pair_contributions.csv；全部类对及各实例支持/费用均值见pair_support.csv；全部留出方向及费用差见holdout_pair_directions.csv。不是按费用分别挑类，也没有把近零填成缺失数据的0。',
            '原x不四舍五入、不重新生成；类ID使用原四元组本身，pair_id仅用于交叉引用。feature_class_summary.csv保留源JSONL行号、原证据ID与原独立offer覆盖；本次不打开引用的其他原件或追加审计。',
            f'唯一数据输入：{SOURCE.as_posix()}，仅原group_supported=true；原草案：{DRAFT.as_posix()}。','',
            '## 边界与停止','',
            '这是四个历史可见fold0/train实例的归档描述。停止式源访问、候选数不等、同特征但物理/源状态不同及未访问分支缺失仍在。按共同支持选择本身也会限制覆盖。',
            '没有拟合、打分、权重读取、神经前向、路线评价、独立复算、求解、repair、搜索、新标签或远端调用，不安装依赖，不修改原件。',
            'STOP_ACCEPTANCE_UTILITY_TARGET_VARIANT_RULE、STOP_FIXED_FOUR_FEATURE_RIDGE_RULE及全部旧STOP保持。METHOD_FINAL、12终点、16/5/4/4不变，正式测试关闭、监控PAUSED；不提交推送。诊断交付后停止，不自动提出实现或执行新模型。','',
            '单CPU/线程1、GPU关闭，2GiB/50MiB/300秒；读取、汇总、导出耗时见timing.json，实际资源见resource_observation.json。']
        (OUT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
        timing['export_s']=time.perf_counter()-export_started;timing['worker_wall_s']=time.perf_counter()-started
        dump(OUT/'timing.json',timing);event('finished',status=result['status'],rc201_decision=rc['status']);guard()
    except (Partial,NotReady,Exception) as error:
        status='PARTIAL_EVIDENCE_REVIEW' if not isinstance(error,NotReady) else 'NOT_READY'
        result.update(status=status,rc201_decision=None,reason=repr(error),groups_complete=len(completed_groups),
            distinct_pairs=len(pair_records),source_pair_contributions=contributions,completed_group_ids=completed_groups)
        dump(OUT/'summary.json',result);table(OUT/'feature_class_summary_partial.csv',class_rows)
        table(OUT/'pair_support_partial.csv',[dict(pair_id=r['id'],x_low=json.dumps(key[0]),x_high=json.dumps(key[1]),
            **{case+'_completed_groups':len(r['cases'].get(case,[])) for case in CASES}) for key,r in pair_records.items()])
        (OUT/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')
        (OUT/'README.md').write_text('# 跨实例同特征经济排序一致性\n\n'+status+'\n\n'+repr(error)+'\n\n已完成范围保留；不推断完整共同支持，不扩额或重试。全部STOP、16/5/4/4及监控PAUSED保持。\n',encoding='utf-8')
        timing['stop_wall_s']=time.perf_counter()-started;dump(OUT/'timing.json',timing)
        return 1
    return 0

def main():
    process=psutil.Process();cpu=min(process.cpu_affinity());process.cpu_affinity([cpu])
    if '--worker' in sys.argv:return worker()
    with (OUT/'started.json').open('x',encoding='utf-8') as stream:
        json.dump(dict(utc=datetime.now(timezone.utc).isoformat(),CPU=cpu,threads=1,GPU=False,
            limits=dict(wall_s=300,RSS_GiB=2,output_MiB=50,distinct_pairs=10000,source_contributions=200000),
            authorization='user one-time read-only shared-feature order diagnostic',draft=str(DRAFT),
            original_panel_groups=146,original_panel_candidates=15864,automatic_retries=0,
            environment={key:os.environ.get(key) for key in ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')}),stream,ensure_ascii=False,indent=2)
    start=time.perf_counter();peak=0;output_peak=0;limit=None
    with (OUT/'run.log').open('x',encoding='utf-8') as log:
        child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker'],stdout=log,stderr=subprocess.STDOUT,
            env=os.environ.copy(),creationflags=subprocess.CREATE_NO_WINDOW)
        proc=psutil.Process(child.pid)
        while child.poll() is None:
            try:rss=process.memory_info().rss+proc.memory_info().rss
            except psutil.NoSuchProcess:break
            peak=max(peak,rss);size=sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file());output_peak=max(output_peak,size)
            if rss>=2*1024**3:limit='working set limit'
            if size>=50*1024**2:limit='output size limit'
            if time.perf_counter()-start>=300:limit='wall time limit'
            if limit:child.kill();break
            time.sleep(.1)
        code=child.wait()
    if limit:
        dump(OUT/'resource_limit.json',dict(status='PARTIAL_EVIDENCE_REVIEW',reason=limit,automatic_retries=0))
        dump(OUT/'summary.json',dict(status='PARTIAL_EVIDENCE_REVIEW',rc201_decision=None,reason=limit))
        (OUT/'README.md').write_text('# 跨实例同特征经济排序一致性\n\nPARTIAL_EVIDENCE_REVIEW\n\n'+limit+'\n\n已完成原件保留，不扩额或重试。\n',encoding='utf-8')
    dump(OUT/'resource_observation.json',dict(CPU=cpu,threads=1,GPU=False,peak_parent_plus_worker_RSS_bytes=peak,
        output_peak_bytes=output_peak,final_output_bytes=sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file()),
        launcher_wall_s=time.perf_counter()-start,limit=limit,exit_code=code))
    (OUT/'run.exit').write_text(str(code)+'\n',encoding='utf-8')
    if (OUT/'summary.json').exists():
        result=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
        print(json.dumps({key:result.get(key) for key in ('status','rc201_decision','distinct_pairs','source_pair_contributions','common_support_pairs','holdouts','reason')},ensure_ascii=False))
    return code

if __name__=='__main__':raise SystemExit(main())
