"""Matched fixed-domain results, excluding any truncated pair from parity claims."""
from collections import Counter,defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import median

HERE=Path(__file__).resolve().parent
EPS=1e-7


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def main():
    rec=HERE/'recovered'
    receipt=read(rec/'recovery.json')
    if receipt['exit'] or not receipt['inputs_verified'] or not receipt['download_verified']:
        raise ValueError('mechanism run incomplete')
    out=rec/'outputs'
    end=read(out/'completion.json')
    rows=[json.loads(line) for line in (out/'records.jsonl').read_text().splitlines()]
    inputs={r['id']:r for r in read(HERE/'plan.json')['sources']}
    if (len(rows)!=304 or len({(r['id'],tuple(r['group'])) for r in rows})!=304
            or Counter(r['id'] for r in rows)!=Counter({k:4 for k in inputs})):
        raise ValueError('fixed groups incomplete')
    strict,native=Counter(),Counter()
    records=[]
    groups=defaultdict(list)
    for row in rows:
        src=inputs[row['id']]
        a={r['labelled']:r for r in row['results']}
        if set(a)!={False,True} or len(a)!=len(row['results']):
            raise ValueError('missing matched arm')
        strict.update(row['setup'])
        for r in a.values():
            cost=Counter(r['costs'])
            if cost['strict_requests']!=cost['cache_hit']+cost['cache_miss'] or not r['score']['independently_audited']:
                raise ValueError('strict ledger or audit')
            strict.update(cost)
            native.update(r['stats'])
        if strict!=Counter(row['cumulative']):
            raise ValueError('row accounting mismatch')
        if row['source']!=sorted(src['routes'][i] for i in row['group']):
            raise ValueError('fixed neighbour assignment changed')
        x,y=a[False],a[True]
        closed=not (x['stats']['native_truncated'] or y['stats']['native_truncated'])
        if closed and abs(x['u']-y['u'])>EPS:
            raise ValueError('closed objective differs')
        r=dict(case=row['case'],seed=row['seed'],geometry=row['geometry'],
               group=';'.join(map(str,row['group'])),closed=closed,delta_U=y['u']-x['u'],
               unlabelled_prefixes=x['stats']['native_prefixes'],labelled_prefixes=y['stats']['native_prefixes'],
               directly_dominated=y['stats']['native_dominated'],unlabelled_s=x['wall_s'],labelled_s=y['wall_s'])
        groups[row['geometry']].append(r)
        groups['ALL'].append(r)
        records.append(r)
    if strict!=Counter(end['strict']) or native!=Counter(end['native']):
        raise ValueError('global accounting mismatch')
    summary={}
    for group,v in groups.items():
        closed=[r for r in v if r['closed']]
        plain=sum(r['unlabelled_prefixes'] for r in closed)
        pruned=sum(r['labelled_prefixes'] for r in closed)
        t0=math.fsum(r['unlabelled_s'] for r in closed)
        t1=math.fsum(r['labelled_s'] for r in closed)
        summary[group]=dict(pairs=len(v),closed=len(closed),
            max_abs_closed_delta_U=max(abs(r['delta_U']) for r in closed),
            unlabelled_prefixes=plain,labelled_prefixes=pruned,prefix_reduction=1-pruned/plain,
            directly_dominated=sum(r['directly_dominated'] for r in closed),
            unlabelled_s=t0,labelled_s=t1,ratio_plain_to_labelled=t0/t1,
            median_labelled_to_plain=median(r['labelled_s']/r['unlabelled_s'] for r in closed))
    with (HERE/'paired_groups.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    with (HERE/'summary.json').open('x',encoding='utf8') as f:
        json.dump(dict(status='COMPLETE',groups=summary,strict=strict,native=native,
                       remote_s=end['elapsed_s']),f,indent=2,allow_nan=False)
    print(summary,dict(strict),end['elapsed_s'])


if __name__=='__main__':
    main()
