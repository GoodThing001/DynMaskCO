"""Frozen paired contrasts, completeness checks and A-to-B admission."""
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path
import statistics
import traceback


def read(p):
    if p.suffix=='.gz':
        with gzip.open(p,'rt',encoding='utf-8') as f:return json.load(f)
    return json.loads(p.read_text(encoding='utf-8-sig'))


def contrast(rows,left,right):
    geos=defaultdict(list);seeds=defaultdict(list)
    for r in rows:
        value=r[left]-r[right];geos[r['geometry']].append(value);seeds[str(r['seed'])].append(value)
    g={k:statistics.mean(v) for k,v in geos.items()}
    return dict(mean_U=statistics.mean(g.values()),improved=sum(v>1e-7 for v in g.values()),
                worst_U=min(g.values()),by_geometry=g,by_seed={k:statistics.mean(v) for k,v in seeds.items()})


def decide(phase,comparisons,local_blocks=0,local_geometries=0):
    def positive(m):return all(v>0 for v in m['by_seed'].values())
    if phase=='A':
        m= comparisons['L-R'];g=comparisons['L-G']
        checks=dict(mean_ge5=m['mean_U']>=5,improved_ge6=m['improved']>=6,
            each_seed_positive=positive(m),worst_ge_minus25=m['worst_U']>=-25,
            local_gate_mean_ge2=g['mean_U']>=2,local_gate_seeds_nonnegative=all(v>=0 for v in g['by_seed'].values()),
            local_blocks_ge4=local_blocks>=4,local_geometries_ge3=local_geometries>=3)
        decision='RUN_DEVELOPMENT' if all(checks.values()) else (
            'STOP_INSUFFICIENT_LOCAL_OPPORTUNITY' if local_blocks<4 or local_geometries<3 else 'STOP_MECHANISM')
    else:
        m=comparisons['L-ALNS'];r=comparisons['L-R']
        checks=dict(alns_mean_ge25=m['mean_U']>=25,alns_improved_ge8=m['improved']>=8,
            alns_each_seed_positive=positive(m),reference_mean_ge10=r['mean_U']>=10,
            reference_improved_ge6=r['improved']>=6,reference_each_seed_positive=positive(r),
            reference_worst_ge_minus25=r['worst_U']>=-25)
        decision='DEVELOPMENT_SUPPORTED' if all(checks.values()) else 'STOP_DEVELOPMENT'
    return decision,checks


def close(folder):
    folder=Path(folder);plan=read(folder/'plan.json');out=folder/'recovered/outputs'
    result=dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',phase=plan['phase'],valid_tickets=0,
                expected_tickets=len(plan['cells']),comparisons=None,errors=[])
    totals=defaultdict(int);receipts=[];rows=[]
    try:
        for line in (out/'receipts.jsonl').read_text().splitlines():
            r=json.loads(line);receipts.append(r)
            for k,v in r['cost'].items():totals[k]+=v
        if not (out/'completion.json').exists():
            if (out/'failure.json').exists():result['failure']=read(out/'failure.json')
            raise RuntimeError('No complete worker delivery')
        recovery=read(folder/'RECOVERY.json');completion=read(out/'completion.json')
        assert recovery['status']=='PASS' and recovery['worker_exit']==0 and recovery['worker_exited']
        assert completion['status']=='COMPLETE' and completion['accounting']['status']=='PASS'
        expected={('search',c['id']) for c in plan['cells']}|{('post',c['id']) for c in plan['cells']}|{('load','data_admission_'+c) for c in plan['derived_instances']}
        assert len(receipts)==len(expected) and {(r['kind'],r['id']) for r in receipts}==expected
        assert dict(totals)==completion['accounting']['known_receipt_totals']
        terminals={};post_states=0;max_error=0.
        for cell in plan['cells']:
            p=out/'cells'/cell['id'];t=read(p/'terminal.json.gz');post=read(out/'audit'/(cell['id']+'_receipt.json'))
            assert all(read(f)['status']=='COMPLETE' for f in [p/'receipt.json',p/'controller.json'])
            assert post['status']=='COMPLETE';post_states+=post['states'];max_error=max(max_error,post['maximum_absolute_error'])
            assert not t['failure'] and t['selected_incumbent_in_budget'] and t['final']['independently_audited']
            assert all(t['task'][k]==v for k,v in cell['task_identity'].items())
            assert all(e['score']['independently_audited'] and 0<=e['elapsed_s']<=cell['seconds'] for e in t['history'])
            assert abs(max(e['score']['net_benefit_U'] for e in t['history'])-t['final']['net_benefit_U'])<=1e-7
            terminals[cell['id']]=t;result['valid_tickets']+=1
        local_blocks=0;local_geos=set()
        if plan['phase']=='A':
            for b in plan['blocks']:
                prefix=terminals[b['prefix_id']];source=prefix['source_state'];probes={}
                for cid in b['probe_ids']:
                    t=terminals[cid];assert t['source_state']==source and t['cache_before']==prefix['cache_before']
                    q=t['economic_candidate']
                    if q is not None:assert 0<=q['elapsed_s']<=1 and q['score']['independently_audited']
                    probes[t['research_arm']]=q
                row=dict(geometry=b['geometry'],seed=b['seed'],block_id=b['id'])
                arms={terminals[cid]['research_arm']:terminals[cid] for cid in b['branch_ids']}
                for arm,t in arms.items():
                    assert t['source_state']==source and t['cache_before']==prefix['cache_before']
                    assert t['cache_after_intervention']['currsize']==0 and t['scientific_window_s']==30
                    q=probes['PROBE_BEST' if arm=='BEST_GLOBAL' else 'PROBE_CURRENT']
                    assert t['economic_candidate']==q
                    threshold=source['current_U'] if arm=='CURRENT_LOCAL' else source['best_U']
                    injected=q is not None and q['score']['net_benefit_U']>threshold+1e-7
                    receipt=t['feedback'];assert receipt['injected']==injected
                    after=t['feedback_state']
                    assert all(after[k]==source[k] for k in ('rng','selector','accept'))
                    assert after['best_U']>=source['best_U']-1e-7
                    assert after['current_routes']==(q['routes'] if injected else source['current_routes'])
                    assert after['best_routes']==(q['routes'] if receipt['best_replaced'] else source['best_routes'])
                    row[arm]=t['final']['net_benefit_U']
                local=arms['CURRENT_LOCAL']['feedback']['local_only']
                if local:local_blocks+=1;local_geos.add(b['geometry'])
                if not local:
                    for x,y in zip(arms['CURRENT_GLOBAL']['trace'],arms['CURRENT_LOCAL']['trace']):
                        assert {k:v for k,v in x.items() if k!='elapsed_s'}=={k:v for k,v in y.items() if k!='elapsed_s'}
                rows.append(row)
            assert len(rows)==22
            comparisons={name:contrast(rows,*pair) for name,pair in {'G-R':('CURRENT_GLOBAL','BEST_GLOBAL'),'L-G':('CURRENT_LOCAL','CURRENT_GLOBAL'),'L-R':('CURRENT_LOCAL','BEST_GLOBAL')}.items()}
        else:
            grouped={}
            for c in plan['cells']:
                t=terminals[c['id']];r=grouped.setdefault(c['block_id'],dict(geometry=c['geometry'],seed=c['block_seed'],block_id=c['block_id']))
                r[c['arm']]=t['final']['net_benefit_U']
                if c['arm']!='ALNS':
                    assert t['component']=='FULL' and t['feedback_mode']==c['arm']
                    assert len(t['economic_calls'])==2
                    for call in t['economic_calls']:
                        cont=call['continuation']
                        assert not cont['reheated'] and cont['before_temperature']==cont['after_temperature']
                        assert cont['destroy_weights_before']==cont['destroy_weights_after'] and cont['repair_weights_before']==cont['repair_weights_after']
            rows=list(grouped.values());assert len(rows)==33
            comparisons={name:contrast(rows,*pair) for name,pair in {'L-ALNS':('CURRENT_LOCAL','ALNS'),'L-R':('CURRENT_LOCAL','BEST_GLOBAL'),'R-ALNS':('BEST_GLOBAL','ALNS')}.items()}
        decision,checks=decide(plan['phase'],comparisons,local_blocks,len(local_geos))
        result.update(status='COMPLETE',decision=decision,comparisons=comparisons,checks=checks,
            local_only_blocks=local_blocks,local_only_geometries=sorted(local_geos),valid_blocks=len(rows),
            audited_tickets=len(plan['cells']),post_states=post_states,max_audit_error_U=max_error,
            worker_wall_s=completion['elapsed_s'],cpu_s=completion.get('total_process_tree_cpu_s'))
        with (folder/'paired_blocks.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    except BaseException:result['errors'].append(traceback.format_exc())
    result['known_request_totals']=dict(totals)
    (folder/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=[f"# 当前解经济重优化 {plan['phase']} 阶段",'',f"{result['status']} / {result['decision']}，完整票据{result['valid_tickets']}/{len(plan['cells'])}。",'']
    if result['comparisons']:
        lines+=['| 比较 | 几何均差U | 改善几何 | 最差U | 种子均差U |','|---|---:|---:|---:|---|']
        for k,m in result['comparisons'].items():lines.append(f"| {k} | {m['mean_U']:+.6f} | {m['improved']}/11 | {m['worst_U']:+.6f} | {json.dumps(m['by_seed'])} |")
        lines+=['','门槛：```'+json.dumps(result['checks'])+'```',f"局部准入覆盖{local_blocks}块、{len(local_geos)}几何（A机制指标）。",
                f"工作器墙钟{result['worker_wall_s']:.3f}秒，CPU {result['cpu_s']}秒。"]
    lines+=['',f'已回收请求{sum(totals.values()):,}次（含缓存访问）；缺失证据保持UNKNOWN。',json.dumps(dict(totals)),
            '', 'A为固定前缀机制证据；B为开发面板同时间比较。未运行C，不宣称独立确认或METHOD_FINAL。']
    if result['errors']:lines+=['','## 未完成原因','```',*result['errors'],'```']
    (folder/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return result
