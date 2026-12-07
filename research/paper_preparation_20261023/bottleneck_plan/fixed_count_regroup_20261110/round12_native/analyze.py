"""Close the native replay with full-source and operation reconciliations."""
from collections import Counter,defaultdict
import json
from pathlib import Path
from statistics import fmean
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from two_parent_overlap import overlap_components

ARMS=('PAIR','TRIPLE','LABELLED')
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
    sources={r['id']:r for r in read(HERE/'plan.json')['sources']}
    if len(rows)!=76 or set(sources)!={r['id'] for r in rows}:
        raise ValueError('wrong source cohort')
    strict,native=Counter(),Counter()
    mechanics=defaultdict(Counter)
    groups=defaultdict(dict)
    for row in rows:
        src=sources[row['id']]
        if any(row[k]!=src[k] for k in ('case','seed','geometry','c60')) or abs(row['u55']-src['u55'])>EPS:
            raise ValueError('source identity')
        strict.update(row['setup'])
        result={}
        for arm in row['results']:
            a=arm['arm']
            result[a]=arm['gain_U']
            cost=Counter(arm['counts'])
            if cost['strict_requests']!=cost['cache_hit']+cost['cache_miss']:
                raise ValueError('unclosed strict counts')
            strict.update(cost)
            native.update(arm['native'])
            mechanics[a].update(arm['native'])
            previous=src['routes']
            value=row['u55']
            for event in arm['history']:
                if event['elapsed_s']>5 or not event['score']['independently_audited']:
                    raise ValueError('late or unaudited accepted state')
                if event['score']['net_benefit_U']<=value+EPS:
                    raise ValueError('non-improving accepted state')
                for before,after in overlap_components(previous,event['routes']):
                    if set(before)!=set(after):
                        mechanics[a][f'changed_components_from_{len(before)}']+=1
                previous=event['routes']
                value=event['score']['net_benefit_U']
            if abs(value-row['u55']-arm['gain_U'])>EPS:
                raise ValueError('terminal audit difference')
        if set(result)!=set(ARMS) or strict!=Counter(row['cumulative']):
            raise ValueError('unclosed paired row')
        groups[row['geometry'],row['case']][row['seed']]=dict(
            {a:result[a]+row['u55']-row['c60'] for a in ARMS},
            beyond_pair=result['LABELLED']-result['PAIR'],beyond_unlabelled=result['LABELLED']-result['TRIPLE'])
    if strict!=Counter(end['strict']) or native!=Counter(end['native']):
        raise ValueError('global fee reconciliation')
    geom={}
    for g,n in (('RC',15),('R',23)):
        cases={}
        for (geo,c),rs in groups.items():
            if geo!=g:continue
            if set(rs)!={8501,8502}:raise ValueError('paired seed')
            cases[c]={k:fmean(r[k] for r in rs.values()) for k in next(iter(rs.values()))}
        if len(cases)!=n:raise ValueError('geometry count')
        geom[g]=dict(mean={k:fmean(r[k] for r in cases.values()) for k in next(iter(cases.values()))},
                    improved=sum(r['LABELLED']>EPS for r in cases.values()),
                    worst=min(r['LABELLED'] for r in cases.values()),instances=cases)
    rc,r=geom['RC'],geom['R']
    checks=dict(rc_mean=rc['mean']['LABELLED']>=35,rc_positive=rc['improved']>=10,
                rc_worst=rc['worst']>=-25,r_mean=r['mean']['LABELLED']>=-EPS,
                rc_triple_increment=rc['mean']['beyond_pair']>=5)
    result=dict(status='COMPLETE',decision='PROCEED_ONLINE_NATIVE' if all(checks.values()) else 'STOP_NATIVE_SCREEN',
                checks=checks,geometry=geom,mechanisms=mechanics,strict=strict,native=native,remote_s=end['elapsed_s'])
    with (HERE/'summary.json').open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(result['decision'],checks,dict(strict),dict(native),result['remote_s'])
    for g,v in geom.items():
        print(g,v['mean'],v['improved'],v['worst'])


if __name__=='__main__':
    main()
