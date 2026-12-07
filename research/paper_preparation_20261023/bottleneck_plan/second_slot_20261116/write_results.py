"""Publish completeness, decisions, paired effects and recorded expenditure."""
from collections import Counter
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    close=read(ROOT/'campaign_close.json')
    lines=['# 第二次经济调用预算分配结果','',f"状态 **{close['status']}**；判定 **{close['decision']}**。",
        f"登记至关账{close['wall_used_s']:.3f}/18100秒。",'']
    totals=Counter()
    for phase,label in [('screen','A筛查'),('dev','B开发'),('confirm','C确认')]:
        folder=ROOT/'online'/phase
        lines += ['## '+label,'']
        if not (folder/'summary.json').exists():
            lines += ['NOT_COMPLETE' if (folder/'phase_start.json').exists() else 'NOT_RUN',''];continue
        data=read(folder/'summary.json')
        lines += [f"{data['status']}；{data['decision']}；完成{data['valid']}/{data['expected']}。",'']
        if data.get('selected'): lines.append('选定策略：'+data['selected']+'。')
        totals.update(data.get('request_totals') or {})
        if data['status']=='COMPLETE':
            lines += ['| 比较 | 几何等权均差U | 改善几何 | 最差U | 描述95%区间U |','|---|---:|---:|---:|---|']
            for key,m in data['comparisons'].items():
                left,right=({'SINGLE':('SINGLE','SPLIT'),'EARLY_SECOND':('EARLY_SECOND','SPLIT'),
                    'EARLY_MINUS_SINGLE':('EARLY_SECOND','SINGLE')} if phase=='screen' else
                    {'ALNS':('SELECTED','ALNS'),'LATE':('SELECTED','LATE'),'LATE_ALNS':('LATE','ALNS')})[key]
                lines.append(f"| {left}−{right} | {m['mean']['U']:+.6f} | {m['improved']}/{len(m['by_geometry'])} | {m['worst']:+.6f} | [{m['interval'][0]:+.6f}, {m['interval'][1]:+.6f}] |")
            lines += ['','逐种子几何宏均差：']
            for seed,values in data['by_seed'].items(): lines.append('- '+str(seed)+'：'+'；'.join(f"{k} {v['mean']['U']:+.6f} U" for k,v in values.items()))
            lines += ['','门槛：','```json',json.dumps(data['checks'],ensure_ascii=False,indent=2),'```','']
        else:
            failure=folder/'recovered/outputs/failure.json'
            if failure.exists():
                f=read(failure)
                lines += ['失败现场：','```json',json.dumps({k:f.get(k) for k in ('phase','current','ledger','elapsed_s','error')},ensure_ascii=False,indent=2),'```','']
                receipts=failure.parent/'receipts.jsonl'
                if receipts.exists():
                    partial=Counter()
                    for row in receipts.read_text(encoding='utf-8').splitlines(): partial.update(json.loads(row)['cost'])
                    lines += ['已发生请求费用（完整阶段账本仍UNKNOWN）：','```json',json.dumps(dict(partial),indent=2),'```','']
    lines += ['## 费用与解释','', '完整阶段请求累计：','```json',json.dumps(dict(totals) if totals else 'UNKNOWN',indent=2),'```','',
        '请求含缓存访问；未运行阶段不填零收益。0训练、0权重加载、0前向。'
        '两阶段开发证据与保留几何确认分别报告，先几何内平均种子再几何等权；'
        'A不包含同期ALNS，不据A宣称超过ALNS。METHOD_FINAL与论文就绪均为false。','']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    (ROOT/'LIVE_STATUS.md').write_text(f"# 当前状态\n\n{close['status']} / {close['decision']}；{close['closed_utc']}。\n\n本轮已收口，详见RESULTS.md。\n",encoding='utf-8')


if __name__=='__main__': main()
