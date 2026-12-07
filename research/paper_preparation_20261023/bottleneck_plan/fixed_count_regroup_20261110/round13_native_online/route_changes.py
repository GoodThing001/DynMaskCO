"""Decompose credited tail moves using only the recovered audit records."""
from collections import Counter
import csv
import gzip
import json
import math
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from two_parent_overlap import overlap_components


def main():
    plan=json.loads((HERE/'plan.json').read_text(encoding='utf8'))
    out=HERE/'recovered/outputs'
    rows=[]
    group_stats=Counter()
    for cell in plan['cells']:
        if cell['arm']!='TAIL_LABELLED':continue
        cid=cell['id']
        with gzip.open(out/'cells'/cid/'terminal.json.gz','rt',encoding='utf8') as f:
            terminal=json.load(f)
        costs={}
        with gzip.open(out/'audit'/f'{cid}.jsonl.gz','rt',encoding='utf8') as f:
            for line in f:
                r=json.loads(line)
                route=tuple(r['route'])
                val=r['net_benefit']
                if route in costs and abs(costs[route]-val)>1e-7:
                    raise ValueError('same route audit cost differs')
                costs[route]=val
        last=[h for h in terminal['history'] if h['elapsed_s']<=55][-1]
        final_routes=set(map(tuple,terminal['routes']))
        for i,change in enumerate(terminal['tail']['history'],1):
            amounts=[]
            for old,new in overlap_components(last['routes'],change['routes']):
                if set(old)==set(new):continue
                gain=math.fsum(costs[r] for r in new)-math.fsum(costs[r] for r in old)
                amounts.append(gain)
                size=len(old)
                g=cell['geometry']
                group_stats[g,size,'groups']+=1
                group_stats[g,size,'gain_U']+=gain
                retained=set(new)-set(old)
                retained &= final_routes
                group_stats[g,size,'retained_routes']+=len(retained)
                rows.append(dict(id=cid,case=cell['case'],geometry=g,seed=cell['search_seed'],pass_n=i,
                                 from_routes=size,to_routes=len(new),gain_U=gain,retained=len(retained),
                                 old=json.dumps(old),new=json.dumps(new)))
            expected=change['score']['net_benefit_U']-last['score']['net_benefit_U']
            if abs(math.fsum(amounts)-expected)>1e-7:
                raise ValueError('credited change does not close by component')
            last=change
    with (HERE/'accepted_components.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    stats={g:{n:{k:v for (geo,n0,k),v in group_stats.items() if (geo,n0)==(g,n)}
              for n in sorted({n for geo,n,k in group_stats if geo==g})} for g in ('RC','R')}
    with (HERE/'accepted_components.json').open('x',encoding='utf8') as f:
        json.dump(stats,f,indent=2,allow_nan=False)
    print(stats)


if __name__=='__main__':
    main()
