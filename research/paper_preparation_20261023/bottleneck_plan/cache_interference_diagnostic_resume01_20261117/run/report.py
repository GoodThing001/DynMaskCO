"""Close complete paired cache diagnostics without promoting partial branches."""
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import fmean

ROOT=Path(__file__).resolve().parent
PAIRS={'TIME':('WAIT_KEEP','CONTINUE'),'CLEAR':('WAIT_CLEAR','WAIT_KEEP'),
       'INJECT_COLD':('INJECT_CLEAR','WAIT_CLEAR'),'INJECT_WARM':('INJECT_KEEP','WAIT_KEEP'),
       'KEEP':('INJECT_KEEP','INJECT_CLEAR')}
def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as f:return json.load(f)
    return json.loads(path.read_text(encoding='utf-8-sig'))

def metrics(blocks):
    result={}
    for label,(left,right) in PAIRS.items():
        geos=defaultdict(list);seeds=defaultdict(list)
        for b in blocks:
            value=b[left]-b[right];geos[b['geometry']].append(value);seeds[b['seed']].append(value)
        means={g:fmean(v) for g,v in geos.items()}
        result[label]=dict(mean_U=fmean(means.values()),improved=sum(v>1e-7 for v in means.values()),
            worst_U=min(means.values()),by_geometry=means,by_seed={s:fmean(v) for s,v in seeds.items()})
    result['INTERACTION']=dict(mean_U=result['INJECT_WARM']['mean_U']-result['INJECT_COLD']['mean_U'])
    return result

def close():
    folder=ROOT/'run';out=folder/'recovered/outputs';plan=read(folder/'plan.json')
    receipts=[json.loads(x) for x in (out/'receipts.jsonl').read_text().splitlines()] if (out/'receipts.jsonl').exists() else []
    totals=Counter()
    for r in receipts:totals.update(r['cost'])
    result=dict(status='NOT_COMPLETE',decision='NOT_COMPLETE',expected_tickets=84,
        valid_tickets=0,valid_blocks=0,request_totals=dict(totals),comparisons=None)
    errors=[];blocks=[];injections=0;terminals={}
    try:
        if not (out/'completion.json').exists():
            failure=read(out/'failure.json') if (out/'failure.json').exists() else {'error':'Failure evidence UNKNOWN'}
            result['failure']=failure
            result['failure_cost_reconciled']=bool(failure.get('quota')) and all(
                failure['quota'].get(k)==v for k,v in totals.items())
            raise RuntimeError(failure['error'])
        recovery=read(folder/'RECOVERY.json');completion=read(out/'completion.json')
        assert recovery['status']=='PASS' and recovery['worker_exit']==0 and recovery['worker_exited']
        assert completion['status']=='COMPLETE' and completion['accounting']['status']=='PASS'
        expected={('search',c['id']) for c in plan['cells']}|{('post',c['id']) for c in plan['cells']}|{('load','data_admission_'+x) for x in plan['derived_instances']}
        assert len(receipts)==len(expected) and {(r['kind'],r['id']) for r in receipts}==expected
        assert dict(totals)==completion['accounting']['known_receipt_totals']
        for cell in plan['cells']:
            p=out/'cells'/cell['id'];t=read(p/'terminal.json.gz')
            assert all(read(f)['status']=='COMPLETE' for f in [p/'receipt.json',p/'controller.json',out/'audit'/(cell['id']+'_receipt.json')])
            assert not t['failure'] and t['final']['independently_audited'] and t['selected_incumbent_in_budget']
            assert all(e['score']['independently_audited'] and 0<=e['elapsed_s']<=cell['seconds'] for e in t['history'])
            terminals[cell['id']]=t;result['valid_tickets']+=1
        for b in plan['blocks']:
            prefix=terminals[b['prefix_id']];probe=terminals[b['probe_id']]
            assert probe['source_state']==prefix['source_state'] and probe['cache_before']==prefix['cache_before']
            arms={next(c['arm'] for c in plan['cells'] if c['id']==cid):terminals[cid] for cid in b['branch_ids']}
            row=dict(geometry=b['geometry'],seed=str(b['seed']),block_id=b['id'])
            candidate=probe['economic_candidate'];injections+=int(candidate is not None)
            for arm,t in arms.items():
                assert t['source_state']==prefix['source_state']
                assert t['cache_before']==prefix['cache_before']
                assert t['economic_candidate']==candidate and t['scientific_window_s']==31
                if arm in ('WAIT_CLEAR','INJECT_CLEAR'):assert t['cache_after_intervention']['currsize']==0
                else:assert t['cache_after_intervention']==t['cache_before']
                if arm!='CONTINUE':assert 1<=t['continuation_started_s']<31
                if arm.startswith('INJECT'):assert bool(t['feedback']['injected'])==(candidate is not None)
                row[arm]=t['final']['net_benefit_U']
            for left,right in [('WAIT_KEEP','WAIT_CLEAR'),('INJECT_CLEAR','INJECT_KEEP')]:
                xs,ys=arms[left]['trace'],arms[right]['trace']
                assert xs and ys
                for x,y in zip(xs,ys):
                    assert {k:v for k,v in x.items() if k!='elapsed_s'}=={k:v for k,v in y.items() if k!='elapsed_s'}
            blocks.append(row);result['valid_blocks']+=1
        assert len(blocks)==12
        comparisons=metrics(blocks);m=comparisons['KEEP']
        checks=dict(mean_ge5=m['mean_U']>=5,improved_ge4=m['improved']>=4,
            each_seed_positive=all(v>0 for v in m['by_seed'].values()),worst_ge_minus25=m['worst_U']>=-25,
            injected_blocks_ge4=injections>=4)
        result.update(status='COMPLETE',decision='CACHE_DIAGNOSTIC_SUPPORTED' if all(checks.values()) else 'STOP_CACHE_DIAGNOSTIC',
            comparisons=comparisons,checks=checks,injected_blocks=injections,
            cpu_s=completion['total_process_tree_cpu_s'],worker_wall_s=completion['elapsed_s'])
        with (ROOT/'paired_blocks.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(blocks[0]));w.writeheader();w.writerows(blocks)
    except BaseException as exc:
        import traceback
        errors.append(traceback.format_exc())
    result['errors']=errors
    (ROOT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# 缓存扰动诊断结果','',f"{result['status']} / {result['decision']}；完整票据{result['valid_tickets']}/84，完整配对块{result['valid_blocks']}/12。",'']
    if result['comparisons']:
        lines+=['| 对比 | 几何等权差U | 改善几何 | 最差U |','|---|---:|---:|---:|']
        for k,m in result['comparisons'].items():
            if k!='INTERACTION':lines.append(f"| {k} | {m['mean_U']:+.6f} | {m['improved']}/6 | {m['worst_U']:+.6f} |")
        lines+=['','逐种子与门槛：','```json',json.dumps(result['comparisons']['KEEP']['by_seed'],indent=2),json.dumps(result['checks'],indent=2),'```']
    else:
        lines+=['数值结论NOT_COMPLETE；部分分支不构成机制结果。']
    lines+=['',f'已回收请求合计{sum(totals.values())}次（含缓存访问）；不完整作业的缺失费用保持UNKNOWN。',
            '```json',json.dumps(dict(totals),indent=2),'```','',
            '固定共同前缀与同一候选的机制诊断；不等同完整60秒算法性能比较。无训练、权重加载、前向或正式测试。旧STOP和失败记录保持，未启动后续性能阶段。','']
    if errors:lines+=['## 未完成原因','```',*errors,'```']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    return result

if __name__=='__main__':print(json.dumps(close(),ensure_ascii=False))
