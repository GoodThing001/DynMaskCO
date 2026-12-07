"""Decompose completed endpoint scores and describe archived search traces."""
import argparse
import collections
import json
from pathlib import Path
import statistics
from analyze_completed import ROOT,read


def costs(score):
    quality=score['quality_loss_value_U'];cold=score['refrigeration_cost_U']
    distance=score['equivalent_loss_cost_U']-quality-cold
    return dict(quality=quality,distance=distance,refrigeration=cold)


def analyze(root,phase):
    folder=root/phase;plan=read(folder/'plan.json');summary=read(folder/'summary.json')
    assert summary['status']=='COMPLETE' and summary['valid_tickets']==len(plan['cells'])
    blocks=collections.defaultdict(dict);trace=collections.defaultdict(collections.Counter)
    components=collections.defaultdict(collections.Counter)
    for cell in plan['cells']:
        terminal=read(folder/'recovered/outputs/cells'/cell['id']/'terminal.json.gz')
        arm=cell['arm'];blocks[cell['block_id']][arm]=terminal
        blocks[cell['block_id']]['geometry']=cell['geometry'];blocks[cell['block_id']]['seed']=cell['block_seed']
        trace[arm]['iterations']+=terminal['iterations'];trace[arm]['cells']+=1
        for key in ('route_requests','strict_actual_computation_attempts','cache_hit','cache_miss'):
            trace[arm][key]+=terminal.get('counts',{}).get(key,0)
        for call in terminal.get('economic_calls',[]):
            trace[arm]['economic_calls']+=1
            trace[arm]['reported_call_gain_U']+=call.get('gain_U',0.)
            trace[arm]['injected_calls']+=int(call.get('feedback',{}).get('injected',False))
            for record in call.get('result',{}).get('records',[]):
                count=components[arm+'/'+record['component']]
                count['records']+=1;count['reported_gain_U']+=record.get('gain_U',0.)
                count['reported_acceptances']+=record.get('acceptances',0)
                if 'started_s' in record and 'finished_s' in record:count['wall_s']+=record['finished_s']-record['started_s']
                for key in ('route_requests','strict_requests','complete_candidates','closed_solutions','filter_checks','filtered_CAPACITY','filtered_QUALITY_AGE','filtered_DEPOT_DURATION','filtered_TIME_WINDOW'):
                    count[key]+=record.get('counts',{}).get(key,0)
                    if key in record.get('counts',{}):count['recorded_'+key]+=1
    contrasts={};same_sources=collections.Counter()
    for block,row in blocks.items():
        pcalls=row['PREFILTER'].get('economic_calls',[]);rcalls=row['REFERENCE'].get('economic_calls',[])
        for p,r in zip(pcalls,rcalls):
            same_sources['compared_calls']+=1
            if 'source_routes' in p and 'source_routes' in r and p['source_routes']==r['source_routes']:
                same_sources['identical_calls']+=1;same_sources['call_'+str(p['call'])]+=1
    for name,left,right in [('P-ALNS','PREFILTER','ALNS'),('P-R','PREFILTER','REFERENCE'),('R-ALNS','REFERENCE','ALNS')]:
        group=collections.defaultdict(list);details=[]
        for block,row in blocks.items():
            a,b=row[left]['final'],row[right]['final'];ac,bc=costs(a),costs(b)
            assert abs((a['net_benefit_U']+a['equivalent_loss_cost_U'])-(b['net_benefit_U']+b['equivalent_loss_cost_U']))<1e-7
            values={k:bc[k]-ac[k] for k in ac};values['net_gain_U']=a['net_benefit_U']-b['net_benefit_U']
            assert abs(sum(values[k] for k in ac)-values['net_gain_U'])<1e-7
            group[row['geometry']].append(values)
            details.append(dict(block_id=block,geometry=row['geometry'],seed=row['seed'],**values))
        geo={g:{k:statistics.mean(v[k] for v in rs) for k in rs[0]} for g,rs in group.items()}
        mean={k:statistics.mean(v[k] for v in geo.values()) for k in next(iter(geo.values()))}
        assert abs(mean['net_gain_U']-summary['metrics'][name]['mean_U'])<1e-7
        contrasts[name]=dict(geometry_equal_mean=mean,by_geometry=geo,blocks=details)
    result=dict(status='COMPLETE',phase=phase,new_route_evaluations=0,endpoint_cost_gains=contrasts,
                trace_totals={k:dict(v) for k,v in trace.items()},component_totals={k:dict(v) for k,v in components.items()},
                paired_source_comparison=dict(same_sources),
                scope='Endpoint cost identity is exact within tolerance; trace totals describe different trajectories and are not a causal partition of endpoint gains.')
    lines=[f'# {phase} 终态收益与搜索轨迹','',
        '| 比较 | 净效益提升U | 品质损失减少U | 距离成本减少U | 制冷成本减少U |',
        '|---|---:|---:|---:|---:|']
    for name,v in contrasts.items():
        m=v['geometry_equal_mean'];lines.append(f"| {name} | {m['net_gain_U']:+.6f} | {m['quality']:+.6f} | {m['distance']:+.6f} | {m['refrigeration']:+.6f} |")
    lines+=['','同几何、同种子的名义货值相同。以上为终态成本恒等式分解，三项成本减少之和等于净效益提高；负数表示该成本增加。',
        '', '| 组件 | 臂 | 完整候选 | 路线请求 | 报告接受数 | 累计墙钟s |', '|---|---|---:|---:|---:|---:|']
    for key,v in sorted(components.items()):
        arm,component=key.split('/')
        candidates=str(v['complete_candidates']) if v['recorded_complete_candidates'] else 'NOT_RECORDED'
        requests=str(v['route_requests']) if v['recorded_route_requests'] else 'NOT_RECORDED'
        lines.append(f"| {component} | {arm} | {candidates} | {requests} | {v['reported_acceptances']} | {v['wall_s']:.6f} |")
    lines+=['','各组件保留原计数口径。未记录的字段标记NOT_RECORDED；native的strict_requests及RR/SWAP的closed_solutions另列于JSON，不混作long的complete_candidates。',
        '',f"P/R对应经济调用中，{same_sources['identical_calls']}/{same_sources['compared_calls']}次源路线完全相同。完整原始迭代、请求、组件计数保存在同名JSON。",'',
        '这些轨迹来自各臂自身演化的源解及缓存状态，不能把组件报告的即时增益或候选数差当作最终收益差的因果分解。D提供同源固定候选量证据，B/C提供完整同时间终态比较。']
    return result,'\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['B','C']);args=parser.parse_args()
    result,report=analyze(ROOT,args.phase);out=ROOT/'analysis_existing';out.mkdir(exist_ok=True)
    (out/(args.phase+'_mechanism.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/(args.phase+'_mechanism.md')).write_text(report,encoding='utf-8')
    print(json.dumps(dict(status=result['status'],means={k:v['geometry_equal_mean'] for k,v in result['endpoint_cost_gains'].items()},
          paired_source_comparison=result['paired_source_comparison'],trace_totals=result['trace_totals']),ensure_ascii=False))


if __name__=='__main__':main()
