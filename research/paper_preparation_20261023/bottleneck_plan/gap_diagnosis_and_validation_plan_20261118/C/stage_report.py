"""Close the preregistered diagnostic, development and independent panels."""
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import mean,stdev
import traceback

EPS=1e-6
TARGETS={'XTW-n106','XTW-n181','XTW-n190'}


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as stream:return json.load(stream)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def contrast(rows,left,right=None):
    gs=defaultdict(list);ss=defaultdict(list)
    for row in rows:
        value=row[left]-(row[right] if right else 0.)
        gs[row['geometry']].append(value);ss[str(row['seed'])].append(value)
    geos={g:mean(v) for g,v in gs.items()}
    return dict(mean_U=mean(geos.values()),improved=sum(x>EPS for x in geos.values()),
        worst_U=min(geos.values()),by_geometry=geos,by_seed={s:mean(v) for s,v in ss.items()},
        worst_block=min((dict(block_id=r['block_id'],geometry=r['geometry'],seed=r['seed'],
            difference_U=r[left]-(r[right] if right else 0.)) for r in rows),key=lambda r:r['difference_U']))


def intervals(metric):
    import numpy as np
    from scipy.stats import t
    values=list(metric['by_geometry'].values());n=len(values)
    half=float(t.ppf(.975,n-1))*stdev(values)/(n**.5)
    rng=np.random.default_rng(20261118)
    bs=rng.choice(values,(20000,n),replace=True).mean(axis=1)
    metric.update(paired_t_95=[mean(values)-half,mean(values)+half],
                  descriptive_cluster_bootstrap_95=np.quantile(bs,[.025,.975]).tolist())


def decide(phase,metrics):
    if phase=='D':
        exact,bounded=metrics['EXHAUSTIVE'],metrics['BOUNDED']
        checks=dict(exact_mean=exact['mean_U']>=5,positive_geometries=exact['improved']>=4,
            target_opportunity=any(v>=10 for g,v in exact['by_geometry'].items() if g in TARGETS),
            bounded_retention=exact['mean_U']>0 and bounded['mean_U']>=.9*exact['mean_U'])
        return ('RUN_B' if all(checks.values()) else 'LOCK_P'),checks
    a,r=metrics['M-ALNS'],metrics['M-REFERENCE']
    checks=dict(alns_mean=a['mean_U']>=25,alns_improved=a['improved']>=(14 if phase=='B' else 7),
        alns_seed_means=all(v>0 for v in a['by_seed'].values()),
        incremental_mean=r['mean_U']>=5,incremental_improved=r['improved']>=(10 if phase=='B' else 6),
        incremental_seed_means=all(v>0 for v in r['by_seed'].values()),worst_increment=r['worst_U']>=-25)
    if phase=='B':
        target=[v for g,v in r['by_geometry'].items() if g in TARGETS]
        checks.update(target_mean=mean(target)>=5,target_nonnegative=sum(v>=-EPS for v in target)>=2,target_worst=min(target)>=-10)
    else:
        checks.update(alns_interval=a['paired_t_95'][0]>0,incremental_interval=r['paired_t_95'][0]>0)
    return (('LOCK_S' if phase=='B' else 'INDEPENDENT_PANEL_SUPPORTED') if all(checks.values()) else ('LOCK_P' if phase=='B' else 'STOP_INDEPENDENT_PANEL')),checks


def close(folder):
    folder=Path(folder);plan=read(folder/'plan.json');out=folder/'recovered/outputs';phase=plan['phase']
    result=dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',phase=phase,valid_tickets=0,
        expected_tickets=len(plan['cells']),errors=[],metrics=None,METHOD_FINAL=False)
    receipts=[];totals=Counter();rows=[]
    try:
        if (out/'receipts.jsonl').exists():
            receipts=[json.loads(x) for x in (out/'receipts.jsonl').read_text().splitlines()]
            for receipt in receipts:totals.update(receipt['cost'])
        if not (out/'completion.json').exists():
            result['failure']=read(out/'failure.json') if (out/'failure.json').exists() else {'status':'UNKNOWN'}
            raise RuntimeError('Complete worker delivery missing')
        recovery=read(folder/'RECOVERY.json');completion=read(out/'completion.json')
        assert recovery['status']=='PASS' and recovery['worker_exit']==0 and recovery['worker_exited']
        assert completion['status']=='COMPLETE' and completion['accounting']['status']=='PASS'
        expected={('search',c['id']) for c in plan['cells']}|{('post',c['id']) for c in plan['cells']}|{('load','data_admission_'+c) for c in plan['derived_instances']}
        assert len(receipts)==len(expected) and {(r['kind'],r['id']) for r in receipts}==expected
        assert dict(totals)==completion['accounting']['known_receipt_totals']
        terminals={};post_states=0
        for c in plan['cells']:
            path=out/'cells'/c['id'];terminal=read(path/'terminal.json.gz')
            audit=read(out/'audit'/(c['id']+'_receipt.json'))
            assert all(read(path/name)['status']=='COMPLETE' for name in ('receipt.json','controller.json'))
            assert audit['status']=='COMPLETE';post_states+=audit['states']
            assert not terminal['failure'] and terminal['selected_incumbent_in_budget'] and terminal['final']['independently_audited']
            assert all(terminal['task'][k]==v for k,v in c['task_identity'].items())
            assert all(e['score']['independently_audited'] and 0<=e['elapsed_s']<=c['seconds'] for e in terminal['history'])
            assert abs(max(e['score']['net_benefit_U'] for e in terminal['history'])-terminal['final']['net_benefit_U'])<1e-7
            terminals[c['id']]=terminal;result['valid_tickets']+=1
        if phase=='D':
            for block in plan['blocks']:
                prefix=terminals[block['prefix_id']];probe=terminals[block['probe_id']]
                assert prefix['source_state']==probe['source_state'] and prefix['cache_before']==probe['cache_before']
                arms={next(c['arm'] for c in plan['cells'] if c['id']==cid):terminals[cid] for cid in block['branch_ids']}
                for arm,terminal in arms.items():
                    assert terminal['source_state']==prefix['source_state'] and terminal['cache_before']==prefix['cache_before']
                    assert terminal['charged_generation_s']==(0 if arm=='NATIVE' else probe['generation_s'])
                    assert terminal['economic_candidate']==probe['economic_candidate']
                    if arm=='NATIVE':assert terminal['cache_after_intervention']==terminal['cache_before']
                    else:assert terminal['cache_after_intervention']['currsize']==0
                    if arm=='ARCHIVE_ONLY':assert terminal['feedback'] is None
                n=arms['NATIVE']['final']['net_benefit_U'];a=arms['ARCHIVE_ONLY']['native_final_U']
                archived=arms['ARCHIVE_ONLY']['final']['net_benefit_U'];i=arms['INJECT_BOTH']['final']['net_benefit_U']
                row=dict(block_id=block['id'],geometry=block['geometry'],seed=block['seed'],N=n,A_native=a,A=archived,I=i,T=a-n,V=archived-a,F=i-archived)
                assert abs(row['T']+row['V']+row['F']-(i-n))<1e-7
                rows.append(row)
            metrics={key:contrast(rows,key) for key in ('T','V','F')}
            metrics['diagnostic_labels']={}
            for key in ('T','F'):
                m=contrast([r for r in rows if r['geometry'] in TARGETS],key)
                metrics['diagnostic_labels'][key]=dict(metrics=m,identified=m['mean_U']<=-5 and sum(v<0 for v in m['by_geometry'].values())>=2 and all(v<0 for v in m['by_seed'].values()))
            sources=[]
            for c in plan['cells']:
                if c['arm']!='SOURCE':continue
                terminal=terminals[c['id']];diagnostic=terminal['split_diagnostic']
                assert diagnostic['exhaustive']['complete_scan']
                bounded=diagnostic['bounded'];assert not bounded['history'] or (not bounded['late'] and bounded['history'][-1]['score']['independently_audited'])
                sources.append(dict(block_id=c['id'],geometry=c['geometry'],seed=c['block_seed'],
                    EXHAUSTIVE=diagnostic['exhaustive']['selected']['score']['net_benefit_U']-terminal['source_U'],
                    BOUNDED=bounded['selected']['score']['net_benefit_U']-terminal['source_U']))
            assert len(rows)==12 and len(sources)==98
            for key in ('EXHAUSTIVE','BOUNDED'):metrics[key]=contrast(sources,key)
            result['source_states']=len(sources)
            (folder/'split_opportunities.json').write_text(json.dumps(sources,indent=2),encoding='utf-8')
        else:
            grouped={}
            for c in plan['cells']:
                t=terminals[c['id']];row=grouped.setdefault(c['block_id'],dict(block_id=c['block_id'],geometry=c['geometry'],seed=c['block_seed']))
                row[c['arm']]=t['final']['net_benefit_U']
                if c['arm']!='ALNS':
                    assert t['component']=='FULL' and t['feedback_mode']=='BEST_GLOBAL'
                    assert len(t['economic_calls'])==2
                    for call,window in zip(t['economic_calls'],((29,30),(58,59))):
                        assert (call['scheduled_start_s'],call['scheduled_end_s'])==window
                        cont=call['continuation'];assert not cont['reheated'] and cont['before_temperature']==cont['after_temperature']
                        assert cont['destroy_weights_before']==cont['destroy_weights_after'] and cont['repair_weights_before']==cont['repair_weights_after']
            rows=list(grouped.values());assert len(rows)==(40 if phase=='B' else 30)
            selected='SPLIT_PREFILTER' if phase=='B' or plan['selected_method']=='S' else 'PREFILTER'
            reference='PREFILTER' if selected=='SPLIT_PREFILTER' else 'REFERENCE'
            metrics={'M-ALNS':contrast(rows,selected,'ALNS'),'M-REFERENCE':contrast(rows,selected,reference),'REFERENCE-ALNS':contrast(rows,reference,'ALNS')}
            if phase=='C':
                assert read(folder/'source_admission.json')['status']=='PASS_METADATA'
                for metric in metrics.values():intervals(metric)
        decision,checks=decide(phase,metrics)
        result.update(status='COMPLETE',decision=decision,metrics=metrics,checks=checks,
            valid_blocks=len(rows),audited_tickets=len(terminals),post_states=post_states,
            worker_wall_s=completion['elapsed_s'],cpu_s=completion.get('total_process_tree_cpu_s'))
        with (folder/'paired_blocks.csv').open('w',encoding='utf-8',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    except BaseException:result['errors'].append(traceback.format_exc())
    result['known_request_totals']=dict(totals)
    (folder/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    text=[f'# 单路线经济拆分 {phase}', '',f"{result['status']} / {result['decision']}",f"票据 {result['valid_tickets']}/{result['expected_tickets']}。",'']
    if result['metrics']:
        for key,m in result['metrics'].items():
            if 'mean_U' in m:text.append(f"{key}：{m['mean_U']:+.6f} U；改善 {m['improved']}/{len(m['by_geometry'])}；最差 {m['worst_U']:+.6f} U；逐种子 {m['by_seed']}。")
        text += ['', '门槛：'+json.dumps(result['checks']),f"CPU {result['cpu_s']} 秒；工作器墙钟 {result['worker_wall_s']:.3f} 秒。"]
    text += ['',f'已知请求：{sum(totals.values()):,}。',json.dumps(dict(totals)), '', 'METHOD_FINAL=False。完整性不足时不解释部分数值。']
    if result['errors']:text += ['','```',*result['errors'],'```']
    (folder/'RESULTS.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    return result
