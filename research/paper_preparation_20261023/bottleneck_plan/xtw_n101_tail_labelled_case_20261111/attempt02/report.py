"""Single-geometry paired endpoint report from final recovered originals only."""
from collections import Counter, defaultdict
import csv
import datetime as dt
import gzip
import json
import math
from pathlib import Path
from statistics import fmean
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
ARMS=('OFS_C','TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED','ALNS')
METRICS=('net_benefit_U','quality_loss_U','distance_fee_U','refrigeration_U','vehicles','depot_km','internal_km')


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as stream:return json.load(stream)
    return json.loads(path.read_text(encoding='utf-8'))


def save(path,value):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n')


def csv_write(path,rows):
    if not rows:return
    with path.open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def endpoint(terminal):
    score=terminal['final'];parts=terminal['distance_decomposition']
    return dict(net_benefit_U=score['net_benefit_U'],quality_loss_U=score['quality_loss_value_U'],
        distance_fee_U=score['distance_km'],refrigeration_U=score['refrigeration_cost_U'],
        vehicles=score['used_vehicles'],depot_km=parts['roundtrip_depot_km'],internal_km=parts['customer_internal_km'])


def gates(pairs):
    c=pairs['OFS_C'];alns=pairs['ALNS']
    return dict(L_C_mean_ge25=c['mean']['net_benefit_U']>=25,
        L_C_positive_ge7=c['positive_seeds']>=7,L_C_worst_ge_minus25=c['worst_seed_U']>=-25,
        L_PAIR_mean_positive=pairs['TAIL_PAIR']['mean']['net_benefit_U']>1e-7,
        L_TRIPLE_mean_ge_minus5=pairs['TAIL_TRIPLE']['mean']['net_benefit_U']>=-5,
        L_ALNS_mean_ge25=alns['mean']['net_benefit_U']>=25,L_ALNS_positive_ge7=alns['positive_seeds']>=7)


def main():
    plan=read(HERE/'plan.json');out=HERE/'recovered/outputs'
    recovered=read(HERE/'RECOVERY.json')
    production=read(out/'completion.json') if (out/'completion.json').exists() else None
    failure=read(out/'failure.json') if (out/'failure.json').exists() else None
    state=production or failure or (read(out/'progress.json') if (out/'progress.json').exists() else {})
    scripts=HERE/'report_runtime'
    sys.path.insert(0,str(scripts))
    import canonical_split_runtime as runtime
    for attribute,key in [('LIMITS','limits'),('STAGES','stage_limits'),('CELL','cell_limits'),('POST','post_limits'),('STATE_LIMIT','state_limits')]:
        getattr(runtime,attribute).update(plan[key])
    from canonical_split_report import reconstruct
    accounting=reconstruct(out,state.get('quota'),plan)
    save(HERE/'accounting_reconstruction.json',accounting)
    slots=[];terminals={};mechanism=defaultdict(Counter);audit=Counter()
    for cell in plan['cells']:
        cid,arm=cell['id'],cell['arm'];folder=out/'cells'/cid
        row=dict(id=cid,search_seed=cell['search_seed'],arm=arm,status='NOT_STARTED')
        receipt=read(folder/'receipt.json') if (folder/'receipt.json').exists() else None
        if receipt:
            row.update(status='NOT_COMPLETE',**receipt['cost'])
        if (folder/'terminal.json.gz').exists():
            terminal=read(folder/'terminal.json.gz')
            controller=read(folder/'controller.json') if (folder/'controller.json').exists() else {}
            post=read(out/'audit'/(cid+'_receipt.json')) if (out/'audit'/(cid+'_receipt.json')).exists() else {}
            valid=(receipt and receipt['status']=='COMPLETE' and controller.get('status')=='COMPLETE'
                   and post.get('status')=='COMPLETE' and not terminal['failure']
                   and terminal['selected_incumbent_in_budget'] and terminal['final']['independently_audited']
                   and terminal['timing']['budget_s']==60
                   and terminal['anytime']['60']['incumbent']['score']==terminal['final'])
            row.update(status='AUDITED_COMPLETE' if valid else 'NOT_COMPLETE',**endpoint(terminal),
                online_finished_s=terminal['timing']['search_finished_s'],outer_s=controller.get('elapsed_s'),
                rebuilds=terminal['iterations'],post_states=post.get('states'),post_independent=post.get('cost',{}).get('independent'))
            if valid:terminals[cell['search_seed'],arm]=terminal
            if post.get('status')=='COMPLETE':audit.update(states=post['states'],routes=post['cost']['independent'],seconds=post['elapsed_s'])
            if valid and arm.startswith('TAIL_'):
                tail=terminal['tail'];base=[e for e in terminal['history'] if e['elapsed_s']<=55][-1]
                old=set(map(tuple,base['routes']));new=set(map(tuple,terminal['routes']))
                mechanism[arm].update(tail['counts']);mechanism[arm].update(tail['native'])
                mechanism[arm].update(tail_accepted=len(tail['history']),tail_wall_s=tail['actual_wall_s'],tail_gain_U=tail['gain_U'],final_new_routes=len(new-old))
        slots.append(row)
    csv_write(HERE/'matrix_status.csv',slots)
    expected={('load','data_admission'),('load','f0_r0')}|{(kind,c['id']) for c in plan['cells'] for kind in ('search','post')}
    actual={(r['kind'],r['id']) for r in accounting['records']}
    complete=(len(terminals)==50 and production is not None and failure is None
              and production['status']=='COMPLETE' and recovered['worker_exit']==0
              and recovered['status']=='PASS' and accounting['status']=='PASS' and actual==expected
              and not (HERE/'dispatch_failure.json').exists())
    pairs={};by_seed=[];checks={};decision='NOT_COMPLETE'
    if complete:
        for comparator in ARMS:
            if comparator=='TAIL_LABELLED':continue
            ds=[]
            for seed in range(8900,8910):
                left=endpoint(terminals[seed,'TAIL_LABELLED']);right=endpoint(terminals[seed,comparator])
                difference={k:left[k]-right[k] for k in METRICS}
                if abs(math.fsum(difference[k] for k in ('net_benefit_U','quality_loss_U','distance_fee_U','refrigeration_U')))>1e-7:
                    raise ValueError('paired economic decomposition mismatch')
                by_seed.append(dict(search_seed=seed,comparator=comparator,**difference));ds.append(difference)
            pairs[comparator]=dict(mean={k:fmean(d[k] for d in ds) for k in METRICS},
                 positive_seeds=sum(d['net_benefit_U']>1e-7 for d in ds),worst_seed_U=min(d['net_benefit_U'] for d in ds))
        checks=gates(pairs)
        decision='SINGLE_GEOMETRY_TRANSFER_SUPPORTED' if all(checks.values()) else 'STOP_FIXED_RECIPE_THIS_CASE'
        csv_write(HERE/'paired_by_seed.csv',by_seed)
        csv_write(HERE/'paired_means.csv',[dict(comparator=k,positive_seeds=v['positive_seeds'],worst_seed_U=v['worst_seed_U'],**v['mean']) for k,v in pairs.items()])
    activity=read(HERE/'activity_start.json')
    new_elapsed=time.perf_counter()-activity['started_monotonic_s']+activity.get('initial_read_upper_bound_s',0)
    cumulative=activity['historical_debit_s']+new_elapsed
    if cumulative>12600:
        complete=False;decision='NOT_COMPLETE';checks['total_wall_guard']=False
    summary=dict(status='COMPLETE' if complete else 'NOT_COMPLETE',decision=decision,
        case='XTW-n101 declared normalization',independent_geometries=1,search_seeds=10,
        valid_cells=len(terminals),matrix_size=50,paired=pairs if complete else {},checks=checks,
        mechanism=dict(mechanism),audits=dict(audit),counts=state.get('quota'),
        accounting_status=accounting['status'],recovery=recovered,first_failure=failure,
        dispatch_failure=read(HERE/'dispatch_failure.json') if (HERE/'dispatch_failure.json').exists() else None,
        cumulative_debit_s=cumulative,remaining_guard_s=12600-cumulative,
        previous_cumulative_debit_s=activity['historical_debit_s'],new_activity_charge_s=new_elapsed,
        remote_worker_s=state.get('elapsed_s','UNKNOWN'),source_preparation_actual_s='UNKNOWN',
        hardware=read(HERE/'server_selection.json'),formal_test_started=False)
    save(HERE/'summary.json',summary)
    save(HERE/'activity_close.json',dict(status=summary['status'],decision=decision,
         closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),metered_new_activity_s=time.perf_counter()-activity['started_monotonic_s'],
         initial_read_upper_bound_s=activity.get('initial_read_upper_bound_s','UNKNOWN'),
         prior_cumulative_debit_s=activity['historical_debit_s'],cumulative_debit_s=cumulative,
         cumulative_actual_s='UNKNOWN',total_guard_s=12600,remaining_s=12600-cumulative,
         charging_rule='historical upper-bound debit once plus this metered activity and initial-read upper bound; overlapping remote wall not added twice'))
    lines=['# XTW-n101 单新几何迁移案例','',f"**{summary['status']} / {decision}**",'',
        f"审计有效槽位 {len(terminals)}/50。仅一个独立空间，10个搜索种子用于同空间稳定性描述。"]
    if complete:
        for comparator,value in pairs.items():
            m=value['mean']
            lines += ['',f"## LABELLED − {comparator}",'',
                f"净效益 {m['net_benefit_U']:+.6f} U；品质损失 {m['quality_loss_U']:+.6f} U；距离费 {m['distance_fee_U']:+.6f} U；制冷费 {m['refrigeration_U']:+.6f} U；车辆 {m['vehicles']:+.3f}。",
                f"往返仓 {m['depot_km']:+.6f} km，客户间 {m['internal_km']:+.6f} km。{value['positive_seeds']}/10种子严格改善，最差种子 {value['worst_seed_U']:+.6f} U。"]
    else:lines += ['','执行或证据不完整，不据部分槽位判定方法收益。失败原件、消耗及未启动槽位分别保留。']
    lines += ['','## 证据与费用','',
        f"累计扣账 {cumulative:.6f} 秒，12600秒保护剩余 {12600-cumulative:.6f} 秒。历史累计2487.3243116秒已先扣，其中来源调研1483秒为保守扣账，完整实际费用UNKNOWN。远端工作器耗时包含在本轮活动墙钟中，不重复相加。",
        '','[逐单元](matrix_status.csv) · [逐种子配对](paired_by_seed.csv) · [费用重建](accounting_reconstruction.json) · [机器汇总](summary.json) · [回收凭证](RECOVERY.json)', '',
        '数据按批准映射构造，服务时间随源时长比例变化，采用精确欧氏距离；不是标准XTW车辆数优先目标，也不主张真实物理采样。原TAIL_LABELLED开发结论、METHOD_FINAL和既有STOP保持；正式测试与训练未启动。']
    (HERE/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    current=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/项目当前状态.md'
    prior=current.read_text(encoding='utf-8-sig')
    relative='../research/paper_preparation_20261023/bottleneck_plan/xtw_n101_tail_labelled_case_20261111/attempt02/RESULTS.md'
    entry=f"> **XTW-n101单新几何迁移：{summary['status']} / {decision}。** 审计有效{len(terminals)}/50，独立空间1个；10个种子不作多个几何。"
    if complete:entry+=f" LABELLED−C60均值{pairs['OFS_C']['mean']['net_benefit_U']:+.3f} U，LABELLED−ALNS均值{pairs['ALNS']['mean']['net_benefit_U']:+.3f} U。"
    entry+=f" 累计扣账{cumulative:.3f}秒。TAIL_LABELLED原锁及正式测试关闭保持。[完整报告]({relative})\n\n"
    current.write_text(entry+prior,encoding='utf-8')
    print(json.dumps(dict(status=summary['status'],decision=decision,valid_cells=len(terminals),paired=pairs if complete else {},cumulative_debit_s=cumulative),ensure_ascii=False))


if __name__=='__main__':main()
