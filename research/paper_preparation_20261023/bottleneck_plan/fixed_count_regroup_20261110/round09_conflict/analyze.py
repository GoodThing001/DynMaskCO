"""Reconcile the paired conflict-component screen."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import fmean

HERE=Path(__file__).resolve().parent
EPS=1e-7


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def main():
    rec=HERE/'recovered'
    receipt=read(rec/'recovery.json')
    if receipt['exit'] or not receipt['inputs_verified'] or not receipt['download_verified']:
        raise ValueError('recovery incomplete')
    end=read(rec/'outputs/completion.json')
    rows=[json.loads(s) for s in (rec/'outputs/records.jsonl').read_text().splitlines()]
    inputs={r['id']:r for r in read(HERE/'plan.json')['sources']}
    if len(rows)!=76 or set(inputs)!={r['id'] for r in rows}:
        raise ValueError('wrong matrix')
    counts,mechanism=Counter(),Counter()
    grouped=defaultdict(dict)
    for row in rows:
        src=inputs[row['id']]
        if any(row[k]!=src[k] for k in ('case','seed','geometry','c60')):
            raise ValueError('source identity changed')
        counts.update(row['base_counts'])
        arms={r['arm']:r for r in row['results']}
        for arm in arms.values():
            cost=Counter(arm['counts'])
            if cost['strict_requests']!=cost['cache_hit']+cost['cache_miss']:
                raise ValueError('strict calls do not close')
            if any(h['elapsed_s']>5 or not h['score']['independently_audited'] for h in arm['tail']['history']):
                raise ValueError('late or unaudited incumbent')
            counts.update(cost)
        if counts!=Counter(row['cumulative']):
            raise ValueError('row fees do not close')
        c=arms['OVERLAP_REPAIR']
        m=arms['MIX_REPAIR']
        mechanism.update(c['mechanism'])
        grouped[row['geometry'],row['case']][row['seed']]=dict(
            against_C=c['terminal_U']-row['c60'], mix_against_C=m['terminal_U']-row['c60'],
            beyond_MIX=c['terminal_U']-m['terminal_U'], fresh_gain=c['initial_U']-c['pair_U'])
    if counts!=Counter(end['counts']):
        raise ValueError('global costs do not close')
    groups={}
    for g,n in (('RC',15),('R',23)):
        values={}
        for (geometry,case),v in grouped.items():
            if geometry==g:
                if set(v)!={8501,8502}:raise ValueError('unpaired case')
                values[case]={k:fmean(row[k] for row in v.values()) for k in next(iter(v.values()))}
        if len(values)!=n:raise ValueError('wrong geometry count')
        groups[g]=dict(mean={k:fmean(v[k] for v in values.values()) for k in next(iter(values.values()))},
                       improved=sum(v['against_C']>EPS for v in values.values()),
                       worst=min(v['against_C'] for v in values.values()),instances=values)
    rc,r=groups['RC'],groups['R']
    checks=dict(rc_C=rc['mean']['against_C']>=35,rc_n=rc['improved']>=10,rc_worst=rc['worst']>=-25,
                r_C=r['mean']['against_C']>EPS,rc_MIX=rc['mean']['beyond_MIX']>=3)
    result=dict(status='COMPLETE',decision='PROCEED_ONLINE_OVERLAP' if all(checks.values()) else 'STOP_OVERLAP_SCREEN',
                checks=checks,geometry=groups,mechanism=mechanism,counts=counts,remote_s=end['elapsed_s'])
    with (HERE/'summary.json').open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(result['decision'],checks,dict(mechanism),dict(counts),result['remote_s'])
    for g,v in groups.items():
        print(g,v['mean'],v['improved'],v['worst'])


if __name__=='__main__':
    main()
