"""Reconstruct the independent five-arm online pilot and its component gains."""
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

ACTIVE='OVERLAP_REPAIR'
OTHER=('OFS_C','BEST_REPAIR','MIX_REPAIR','ALNS')


def main():
    rec=HERE/'recovered'
    receipt=read(rec/'recovery.json')
    if receipt['exit'] or not receipt['inputs_verified'] or not receipt['download_verified']:
        raise ValueError('incomplete work or recovery')
    out=rec/'outputs'
    prod=read(out/'completion.json')
    plan=read(HERE/'plan.json')
    if (prod['accounting']['status']!='PASS' or prod['ledger']['complete']!=40
            or prod['ledger']['search_starts']!=40 or len(prod['accounting']['records'])!=81):
        raise ValueError('matrix or production fee closure')
    results=defaultdict(dict)
    mechanism=Counter()
    audits=Counter()
    for cell in plan['cells']:
        cid,arm=cell['id'],cell['arm']
        path=out/'cells'/cid
        result=read(path/'terminal.json.gz')
        post=read(out/'audit'/f'{cid}_receipt.json')
        if (read(path/'controller.json')['status']!='COMPLETE' or post['status']!='COMPLETE'
                or result['final']!=result['anytime']['60']['incumbent']['score']
                or not result['final']['independently_audited']):
            raise ValueError('missing timely audit '+cid)
        block=(cell['geometry'],cell['case'])
        if arm in results[block]:
            raise ValueError('repeated slot')
        results[block][arm]=result
        audits.update(states=post['states'],routes=post['cost']['independent'])
        if arm==ACTIVE:
            b=result['blend']
            mechanism.update(b['mechanism'])
            mechanism.update(fresh_accepted=int(b['fresh_gain_U']>EPS),retained=b['retained_fresh'],
                             repairs=len(b['tail']['history']))
    pairs=[]
    geom={}
    for g in ('RC','R'):
        cases={case:rows for (geo,case),rows in results.items() if g==geo}
        if len(cases)!=4 or any(set(v)!={ACTIVE,*OTHER} for v in cases.values()):
            raise ValueError('incomplete geometry')
        geom[g]={}
        for c in OTHER:
            rows=[]
            for case,v in cases.items():
                t,b=endpoint(v[ACTIVE]),endpoint(v[c])
                row=dict(geometry=g,case=case,comparator=c,**{k:t[k]-b[k] for k in KEYS})
                if abs(math.fsum(row[k] for k in ('U','quality_loss_U','distance_fee_U','refrigeration_U')))>EPS:
                    raise ValueError('objective decomposition')
                if c=='OFS_C':
                    blend=v[ACTIVE]['blend']
                    row.update(best_parent_U=max(blend['parent_U'])-b['U'],mix_U=blend['mix_gain_U'],
                               fresh_U=blend['fresh_gain_U'],repair_U=blend['tail']['gain_U'])
                    if abs(math.fsum(row[k] for k in ('best_parent_U','mix_U','fresh_U','repair_U'))-row['U'])>EPS:
                        raise ValueError('stage gains do not close')
                rows.append(row)
            geom[g][c]=dict(mean={k:fmean(r[k] for r in rows) for k in rows[0] if k not in ('geometry','case','comparator')},
                            improved=sum(r['U']>EPS for r in rows),worst=min(r['U'] for r in rows))
            pairs.extend(rows)
    rc,r=geom['RC'],geom['R']
    checks=dict(rc_C=rc['OFS_C']['mean']['U']>=35,rc_n=rc['OFS_C']['improved']>=3,
                rc_worst=rc['OFS_C']['worst']>=-25,r_C=r['OFS_C']['mean']['U']>=-EPS,
                rc_MIX=rc['MIX_REPAIR']['mean']['U']>=3,rc_BEST=rc['BEST_REPAIR']['mean']['U']>=8,
                both_ALNS=min(x['ALNS']['mean']['U'] for x in (rc,r))>EPS,
                macro_ALNS=fmean(x['ALNS']['mean']['U'] for x in (rc,r))>=25)
    result=dict(status='COMPLETE',decision='ADVANCE_FULL_OVERLAP' if all(checks.values()) else 'STOP_ONLINE_OVERLAP',
                checks=checks,geometry=geom,mechanism=mechanism,audits=audits,
                counts=prod['accounting']['known_receipt_totals'],remote_s=prod['elapsed_s'],
                recovered_files=len(receipt['files']))
    with (HERE/'paired.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)
    with (HERE/'summary.json').open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(result['decision'],checks,dict(mechanism),result['counts'],result['remote_s'])
    for g,v in geom.items():
        print(g,{k:(z['mean']['U'],z['improved'],z['worst']) for k,z in v.items()})


if __name__=='__main__':
    main()
