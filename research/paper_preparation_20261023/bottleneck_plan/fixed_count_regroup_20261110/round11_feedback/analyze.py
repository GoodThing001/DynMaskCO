"""Close the paired 60-second shadow and feedback comparison."""
from collections import Counter,defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import fmean
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round05_online'))
from analyze import EPS,KEYS,endpoint,read

ARMS=('OFS_C','SHADOW','FEEDBACK','ALNS')


def main():
    rec=HERE/'recovered'
    receipt=read(rec/'recovery.json')
    if receipt['exit'] or not receipt['inputs_verified'] or not receipt['download_verified']:
        raise ValueError('recovery incomplete')
    out=rec/'outputs'
    prod=read(out/'completion.json')
    if (prod['ledger']['search_starts']!=32 or prod['ledger']['complete']!=32
            or prod['accounting']['status']!='PASS' or len(prod['accounting']['records'])!=65):
        raise ValueError('matrix or costs incomplete')
    plan=read(HERE/'plan.json')
    groups=defaultdict(dict)
    audits=Counter()
    for cell in plan['cells']:
        cid,arm=cell['id'],cell['arm']
        path=out/'cells'/cid
        status=read(path/'controller.json')
        r=read(path/'terminal.json.gz')
        a=read(out/'audit'/f'{cid}_receipt.json')
        if (status['status']!='COMPLETE' or a['status']!='COMPLETE'
                or r['final']!=r['anytime']['60']['incumbent']['score']
                or not r['final']['independently_audited']):
            raise ValueError('no timely audited result '+cid)
        g=(cell['geometry'],cell['case'])
        if arm in groups[g]:raise ValueError('repeated arm')
        groups[g][arm]=r
        audits.update(states=a['states'],routes=a['cost']['independent'])
    paired=[]
    stats={}
    mechanisms={}
    for g in ('RC','R'):
        cases={case:rr for (geo,case),rr in groups.items() if geo==g}
        if len(cases)!=4 or any(set(r)!=set(ARMS) for r in cases.values()):
            raise ValueError('unpaired comparison')
        stats[g]={}
        mechanisms[g]={}
        for a in ('FEEDBACK','SHADOW'):
            rs=[r[a] for r in cases.values()]
            mechanisms[g][a]=dict(
                middle_gain=fmean(r['phases']['middle']['gain_U'] for r in rs),
                tail_gain=fmean(r['phases']['tail']['gain_U'] for r in rs),
                middle_wall=fmean(r['phases']['middle']['wall_s'] for r in rs),
                tail_wall=fmean(r['phases']['tail']['wall_s'] for r in rs),
                middle_accepts=sum(len(r['phases']['middle']['history']) for r in rs),
                tail_accepts=sum(len(r['phases']['tail']['history']) for r in rs))
        for a in ('OFS_C','SHADOW','ALNS'):
            rows=[]
            for case,rs in cases.items():
                x,y=endpoint(rs['FEEDBACK']),endpoint(rs[a])
                row=dict(geometry=g,case=case,comparator=a,**{k:x[k]-y[k] for k in KEYS})
                if abs(math.fsum(row[k] for k in ('U','quality_loss_U','distance_fee_U','refrigeration_U')))>EPS:
                    raise ValueError('fee decomposition')
                rows.append(row)
            stats[g][a]=dict(mean={k:fmean(r[k] for r in rows) for k in KEYS},
                            improved=sum(r['U']>EPS for r in rows),worst=min(r['U'] for r in rows))
            paired.extend(rows)
    rc,r=stats['RC'],stats['R']
    checks=dict(rc_C=rc['OFS_C']['mean']['U']>=25,rc_n=rc['OFS_C']['improved']>=3,
                rc_worst=rc['OFS_C']['worst']>=-25,r_C=r['OFS_C']['mean']['U']>=-EPS,
                rc_shadow=rc['SHADOW']['mean']['U']>=5,
                both_ALNS=min(z['ALNS']['mean']['U'] for z in (rc,r))>EPS,
                macro_ALNS=fmean(z['ALNS']['mean']['U'] for z in (rc,r))>=25)
    result=dict(status='COMPLETE',decision='ADVANCE_FULL_FEEDBACK' if all(checks.values()) else 'STOP_FEEDBACK',
                checks=checks,geometry=stats,mechanisms=mechanisms,audits=audits,
                counts=prod['accounting']['known_receipt_totals'],remote_s=prod['elapsed_s'],
                recovered_files=len(receipt['files']))
    with (HERE/'paired.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(paired[0]));w.writeheader();w.writerows(paired)
    with (HERE/'summary.json').open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(result['decision'],checks,result['counts'],result['remote_s'])
    for g,v in stats.items():
        print(g,{a:(z['mean']['U'],z['improved'],z['worst']) for a,z in v.items()},mechanisms[g])


if __name__=='__main__':
    main()
