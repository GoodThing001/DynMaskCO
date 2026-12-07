"""Paired correctness, throughput, and same-time development gates."""
import collections
import csv
import gzip
import json
from pathlib import Path
import statistics
import traceback


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as f:return json.load(f)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def contrast(rows,left,right):
    gs=collections.defaultdict(list);ss=collections.defaultdict(list)
    for row in rows:
        d=row[left]-row[right];gs[row['geometry']].append(d);ss[str(row['seed'])].append(d)
    geo={g:statistics.mean(v) for g,v in gs.items()}
    return dict(mean_U=statistics.mean(geo.values()),improved=sum(v>1e-7 for v in geo.values()),
                worst_U=min(geo.values()),by_geometry=geo,by_seed={s:statistics.mean(v) for s,v in ss.items()})


def decide(phase,metrics):
    if phase=='D':
        checks=dict(all_equivalent=metrics['all_equivalent'],oracle_saving_ge15pct=metrics['oracle_saving']>=.15,
                    cpu_ratio_le85pct=metrics['cpu_ratio']<=.85,faster_ge8=metrics['faster_geometries']>=8)
        return ('RUN_SCREEN' if all(checks.values()) else 'STOP_THROUGHPUT'),checks
    a,r=metrics['P-ALNS'],metrics['P-R']
    checks=dict(alns_mean_ge25=a['mean_U']>=25,alns_improved=a['improved']>=(8 if phase=='B' else 6),
                alns_every_seed_positive=all(v>0 for v in a['by_seed'].values()),
                reference_mean_ge5=r['mean_U']>=5,reference_improved=r['improved']>=(6 if phase=='B' else 5),
                reference_every_seed_positive=all(v>0 for v in r['by_seed'].values()),reference_worst_ge_minus25=r['worst_U']>=-25)
    return (('RUN_REPLICATION' if phase=='B' else 'REPLICATION_SUPPORTED') if all(checks.values()) else 'STOP_'+phase),checks


def close(folder):
    folder=Path(folder);plan=read(folder/'plan.json');out=folder/'recovered/outputs';phase=plan['phase']
    result=dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',phase=phase,valid_tickets=0,
                expected_tickets=len(plan['cells']),errors=[],metrics=None,method_final=False)
    totals=collections.Counter();rows=[]
    try:
        receipts=[json.loads(x) for x in (out/'receipts.jsonl').read_text().splitlines()]
        for r in receipts:totals.update(r['cost'])
        if not (out/'completion.json').exists():
            if (out/'failure.json').exists():result['failure']=read(out/'failure.json')
            raise RuntimeError('Complete worker delivery missing')
        recovery=read(folder/'RECOVERY.json');completion=read(out/'completion.json')
        assert recovery['status']=='PASS' and recovery['worker_exit']==0 and recovery['worker_exited']
        assert completion['status']=='COMPLETE' and completion['accounting']['status']=='PASS'
        expected={('search',c['id']) for c in plan['cells']}|{('post',c['id']) for c in plan['cells']}|{('load','data_admission_'+c) for c in plan['derived_instances']}
        assert len(receipts)==len(expected) and {(r['kind'],r['id']) for r in receipts}==expected
        assert dict(totals)==completion['accounting']['known_receipt_totals']
        terminals={};post_states=0;maxerror=0.
        for c in plan['cells']:
            path=out/'cells'/c['id'];t=read(path/'terminal.json.gz');post=read(out/'audit'/(c['id']+'_receipt.json'))
            assert read(path/'receipt.json')['status']=='COMPLETE' and read(path/'controller.json')['status']=='COMPLETE'
            assert post['status']=='COMPLETE';post_states+=post['states'];maxerror=max(maxerror,post['maximum_absolute_error'])
            assert not t['failure'] and t['selected_incumbent_in_budget'] and t['final']['independently_audited']
            assert all(t['task'][k]==v for k,v in c['task_identity'].items())
            assert all(e['score']['independently_audited'] and 0<=e['elapsed_s']<=c['seconds'] for e in t['history'])
            assert abs(max(e['score']['net_benefit_U'] for e in t['history'])-t['final']['net_benefit_U'])<=1e-7
            terminals[c['id']]=t;result['valid_tickets']+=1
        if phase=='D':
            for c in plan['cells']:
                d=terminals[c['id']]['diagnostic'];v=d['verification']
                assert v['status']=='PASS' and v['false_prunes']==0 and v['complete_passes']==6
                assert v['selected_candidate_equal'] and v['feasible_candidate_set_equal']
                assert [x['arm'] for x in d['passes']]==c['orders'] and len(d['pair_metrics'])==3
                cpu=1. if d['empty_domain'] else statistics.median(x['cpu_ratio'] for x in d['pair_metrics'])
                saving=0. if d['empty_domain'] else statistics.mean(x['oracle_saving'] for x in d['pair_metrics'])
                rows.append(dict(block_id=c['block_id'],geometry=c['geometry'],seed=c['block_seed'],
                                 cpu_ratio=cpu,oracle_saving=saving,moves_count=d['moves_count'],empty_domain=d['empty_domain']))
            grouped={g:{key:statistics.mean(r[key] for r in rows if r['geometry']==g) for key in ('cpu_ratio','oracle_saving')}
                     for g in sorted({r['geometry'] for r in rows})}
            assert len(rows)==22 and len(grouped)==11
            metrics=dict(all_equivalent=True,cpu_ratio=statistics.mean(v['cpu_ratio'] for v in grouped.values()),
                         oracle_saving=statistics.mean(v['oracle_saving'] for v in grouped.values()),
                         faster_geometries=sum(v['cpu_ratio']<1 for v in grouped.values()),by_geometry=grouped,
                         empty_blocks=sum(r['empty_domain'] for r in rows))
        else:
            grouped={}
            for c in plan['cells']:
                t=terminals[c['id']];row=grouped.setdefault(c['block_id'],dict(block_id=c['block_id'],geometry=c['geometry'],seed=c['block_seed']))
                row[c['arm']]=t['final']['net_benefit_U']
                if c['arm']!='ALNS':
                    assert t['component']=='FULL' and t['feedback_mode']=='BEST_GLOBAL' and t['variant']==c['arm']
                    assert len(t['economic_calls'])==2
                    for call,(begin,end) in zip(t['economic_calls'],((29,30),(58,59))):
                        assert (call['scheduled_start_s'],call['scheduled_end_s'])==(begin,end)
                        cont=call['continuation'];assert not cont['reheated'] and cont['before_temperature']==cont['after_temperature']
                        assert cont['destroy_weights_before']==cont['destroy_weights_after'] and cont['repair_weights_before']==cont['repair_weights_after']
            rows=list(grouped.values());assert len(rows)==(22 if phase=='B' else 27)
            metrics={key:contrast(rows,*pair) for key,pair in {'P-ALNS':('PREFILTER','ALNS'),'P-R':('PREFILTER','REFERENCE'),'R-ALNS':('REFERENCE','ALNS')}.items()}
        decision,checks=decide(phase,metrics)
        result.update(status='COMPLETE',decision=decision,metrics=metrics,checks=checks,audited_tickets=len(terminals),
                      post_states=post_states,max_audit_error_U=maxerror,worker_wall_s=completion['elapsed_s'],
                      cpu_s=completion.get('total_process_tree_cpu_s'),valid_blocks=len(rows))
        with (folder/'paired_blocks.csv').open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    except BaseException:result['errors'].append(traceback.format_exc())
    result['known_request_totals']=dict(totals)
    (folder/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=[f'# 安全筛除吞吐实验 {phase}','',f"{result['status']} / {result['decision']}；完整票据{result['valid_tickets']}/{result['expected_tickets']}。",'']
    if result['metrics']:
        if phase=='D':
            m=result['metrics'];lines.append(f"几何等权CPU比值{m['cpu_ratio']:.6f}，严格请求减少{m['oracle_saving']:.2%}，加速几何{m['faster_geometries']}/11；空候选块{m['empty_blocks']}，比值按1计。")
        else:
            lines+=['| 比较 | 几何均差U | 改善几何 | 最差U | 逐种子U |','|---|---:|---:|---:|---|']
            for name,m in result['metrics'].items():
                lines.append(f"| {name} | {m['mean_U']:+.6f} | {m['improved']}/{len(m['by_geometry'])} | {m['worst_U']:+.6f} | {json.dumps(m['by_seed'])} |")
        lines+=['','门槛：'+json.dumps(result['checks']),f"工作器墙钟{result['worker_wall_s']:.3f}秒，CPU {result['cpu_s']}秒。"]
    lines+=['',f'请求总计{sum(totals.values()):,}（含缓存访问）。',json.dumps(dict(totals)),'',
            'D为固定候选量工程诊断；B为开发比较；C为已见几何的新种子复核，不是未见几何确认。METHOD_FINAL=False。']
    if result['errors']:lines+=['','```',*result['errors'],'```']
    (folder/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return result
