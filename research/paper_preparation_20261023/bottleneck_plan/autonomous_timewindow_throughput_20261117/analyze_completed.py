"""Describe completed archived experiments without evaluating new routes."""
import argparse
import collections
import csv
import gzip
import json
from pathlib import Path
import random
import statistics


ROOT=Path(__file__).resolve().parent


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as f:return json.load(f)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def diagnostic(root):
    previous=Path(read(root/'authorization.json')['prior_campaign'])
    plan=read(root/'D/plan.json');summary=read(root/'D/summary.json')
    assert summary['status']=='COMPLETE'
    rows=[];totals=collections.Counter();seed_rows=collections.defaultdict(list)
    for cell in plan['cells']:
        name=cell['id'];rel=Path('D/recovered/outputs/cells')/name/'diagnostic.json.gz'
        first,second=read(previous/rel),read(root/rel)
        assert first['moves']==second['moves']
        a=next(p for p in first['passes'] if p['arm']=='REFERENCE')
        b=next(p for p in second['passes'] if p['arm']=='REFERENCE')
        assert a['verdicts']==b['verdicts'] and a['best']==b['best']
        old=next(p for p in first['passes'] if p['arm']=='FILTER')
        new=next(p for p in second['passes'] if p['arm']=='FILTER')
        reasons=collections.Counter(new['rejections']);totals.update(reasons)
        counts=dict(cuts=len(second['moves']),strict_feasible=sum(v['feasible'] for v in b['verdicts']),
                    first_rejected=old['skipped'],second_rejected=new['skipped'])
        counts['remaining_infeasible']=counts['cuts']-counts['strict_feasible']-counts['second_rejected']
        assert counts['remaining_infeasible']>=0
        ratios=[m['cpu_ratio'] for m in second['pair_metrics']]
        row=dict(block=cell['block_id'],geometry=cell['geometry'],seed=cell['block_seed'],**counts,
                 reasons=dict(reasons),cpu_ratio_median=statistics.median(ratios),
                 cpu_ratio_range=[min(ratios),max(ratios)],
                 oracle_saving=statistics.mean(m['oracle_saving'] for m in second['pair_metrics']))
        rows.append(row);seed_rows[str(cell['block_seed'])].append(row)
    aggregate={k:sum(r[k] for r in rows) for k in ('cuts','strict_feasible','first_rejected','second_rejected','remaining_infeasible')}
    result=dict(status='COMPLETE',source='archived diagnostics only',real_new_route_evaluations=0,
                reference_candidate_tables_identical=True,totals=aggregate,rejection_counts=dict(totals),blocks=rows,
                by_seed={s:dict(cpu_ratio=statistics.mean(r['cpu_ratio_median'] for r in rs),
                               oracle_saving=statistics.mean(r['oracle_saving'] for r in rs)) for s,rs in seed_rows.items()},
                timing_caveat='Short CPU measurements vary; frozen within-block median and geometry weights retained. Between-campaign timings are descriptive.')
    lines=['# 时窗筛除机制证据','',
           f"两次诊断共用相同{aggregate['cuts']:,}个不同逻辑切点，REFERENCE可行性、分值及最佳候选表逐项相同。新增筛除未改变严格可行候选集合。",'',
           '| 项目 | 第一候选 | 时窗候选 |','|---|---:|---:|',
           f"| 筛除切点 | {aggregate['first_rejected']:,} | {aggregate['second_rejected']:,} |",
           f"| 严格可行切点 | {aggregate['strict_feasible']:,} | {aggregate['strict_feasible']:,} |",'',
           f"时窗候选筛除理由：{dict(totals)}。仍有{aggregate['remaining_infeasible']:,}个严格不可行切点进入原oracle。筛除理由是必要条件证书，不表示oracle首先失败的约束。",'',
           '| 种子 | 几何等权CPU比 | 严格请求减少 |','|---|---:|---:|']
    for seed,m in result['by_seed'].items():lines.append(f"| {seed} | {m['cpu_ratio']:.6f} | {m['oracle_saving']:.2%} |")
    lines+=['','## 解释边界','',
            'n110、n125共4块没有long候选，按原规则保留为CPU比1、请求节省0。n139的CPU比为1.052294，保持未加速身份。短任务配对CPU比有波动，保留预注册的入口内中位数、几何等权和全部原始重复，不改变估计方法或门槛。',
            'D证明固定枚举量下筛除安全且通过工程加速门槛。完整60秒业务收益由B及条件C检验，不能由减少请求数或单步候选利润代替。']
    return result,'\n'.join(lines)+'\n'


def percentile(sorted_values,q):
    position=(len(sorted_values)-1)*q;lo=int(position);hi=min(lo+1,len(sorted_values)-1)
    return sorted_values[lo]+(sorted_values[hi]-sorted_values[lo])*(position-lo)


def online(root,phase):
    folder=root/phase;summary=read(folder/'summary.json');plan=read(folder/'plan.json')
    assert summary['status']=='COMPLETE' and summary['valid_tickets']==len(plan['cells'])
    with (folder/'paired_blocks.csv').open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    contrasts={'P-ALNS':('PREFILTER','ALNS'),'P-R':('PREFILTER','REFERENCE'),'R-ALNS':('REFERENCE','ALNS')}
    groups=collections.defaultdict(list)
    for row in rows:
        row['differences']={name:float(row[a])-float(row[b]) for name,(a,b) in contrasts.items()}
        groups[row['geometry']].append(row)
    geos=sorted(groups);means={name:[statistics.mean(r['differences'][name] for r in groups[g]) for g in geos] for name in contrasts}
    rng=random.Random(20261117);samples={name:[] for name in contrasts}
    for _ in range(20000):
        chosen=[rng.randrange(len(geos)) for _ in geos]
        for name in contrasts:samples[name].append(statistics.mean(means[name][i] for i in chosen))
    values={}
    for name in contrasts:
        worst=min(rows,key=lambda r:r['differences'][name]);ordered=sorted(samples[name])
        center=statistics.mean(means[name]);assert abs(center-summary['metrics'][name]['mean_U'])<1e-7
        values[name]=dict(geometry_mean_U=center,descriptive_cluster_interval_95=[percentile(ordered,.025),percentile(ordered,.975)],
                          worst_block=dict(block_id=worst['block_id'],geometry=worst['geometry'],seed=worst['seed'],difference_U=worst['differences'][name]))
    result=dict(status='COMPLETE',phase=phase,real_new_route_evaluations=0,bootstrap_seed=20261117,
                resamples=20000,resampling_unit='geometry including all its fixed seed rows',contrasts=values,
                use='Descriptive only; existing development/seen geometries, no gate change or population claim')
    lines=[f'# {phase} 完整配对结果补充','',
           '| 比较 | 几何均差U | 几何整簇重采样95%描述区间U | 最差单块 |','|---|---:|---|---|']
    for name,m in values.items():
        low,high=m['descriptive_cluster_interval_95'];w=m['worst_block']
        lines.append(f"| {name} | {m['geometry_mean_U']:+.6f} | [{low:+.6f}, {high:+.6f}] | {w['geometry']} / {w['seed']}: {w['difference_U']:+.6f} U |")
    lines+=['','以几何为整簇，保留每个入选几何的全部固定种子，20,000次有放回重采样，随机种子20261117。区间只描述本面板；不改变原业务门槛，不作为未见几何总体结论或METHOD_FINAL证据。']
    return result,'\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['D','B','C']);args=parser.parse_args()
    result,report=diagnostic(ROOT) if args.phase=='D' else online(ROOT,args.phase)
    target=ROOT/'analysis_existing';target.mkdir(exist_ok=True)
    (target/(args.phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (target/(args.phase+'.md')).write_text(report,encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='blocks'},ensure_ascii=False))


if __name__=='__main__':main()
