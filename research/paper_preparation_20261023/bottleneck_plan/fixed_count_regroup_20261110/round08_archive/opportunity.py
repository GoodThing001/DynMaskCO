"""Read-only candidate opportunity from already audited C trajectories."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import fmean
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from pool_cover import augmented_mix

FULL = HERE.parent/'round06_full'
OUTPUTS = FULL/'recovered/outputs'
CUTOFFS = ((9,19,29,39),(4,8,12,16))


def read_json(path):
    return json.loads(path.read_text(encoding='utf8'))


def read_cell(cid):
    with gzip.open(OUTPUTS/'cells'/cid/'terminal.json.gz','rt',encoding='utf8') as f:
        terminal = json.load(f)
    values = {}
    with gzip.open(OUTPUTS/'audit'/f'{cid}.jsonl.gz','rt',encoding='utf8') as f:
        for line in f:
            row = json.loads(line)
            route = tuple(row['route'])
            if route in values and abs(values[route]-row['net_benefit']) > 1e-7:
                raise ValueError('same directed route differs in original audit')
            values[route] = row['net_benefit']
    return terminal, values


def snapshots(terminal, cutoffs):
    return [tuple(map(tuple,[e for e in terminal['history']
             if e['elapsed_s'] <= t and e['score']['independently_audited']][-1]['routes'])) for t in cutoffs]


def main():
    p = read_json(FULL/'plan.json')
    if read_json(FULL/'summary.json')['status'] != 'COMPLETE':
        raise ValueError('original comparison not closed')
    cells = {(c['case'],c['search_seed']):c for c in p['cells'] if c['arm']=='OFS_C'}
    records = []
    for case in sorted({c for c,s in cells}):
        data = {s:read_cell(cells[case,s]['id']) for s in (8501,8502)}
        for s in (8501,8502):
            first,a = data[s]
            second,b = data[17003-s]
            if any(abs(a[r]-b[r])>1e-7 for r in a.keys()&b.keys()):
                raise ValueError('parent audit amounts do not agree')
            costs = a | b
            first_set,second_set = snapshots(first,CUTOFFS[0]),snapshots(second,CUTOFFS[1])
            extra = {r for snap in first_set[:-1]+second_set[:-1] for r in snap}
            routes, stats = augmented_mix(first_set[-1],second_set[-1],extra,costs.__getitem__,
                                          deadline=time.perf_counter()+0.35)
            if sorted(c for r in routes for c in r) != list(range(1,101)):
                raise ValueError('pool loses customer coverage')
            records.append(dict(case=case,seed=s,geometry=cells[case,s]['geometry'],
                                U_gain=stats['pool_U']-stats['pair_U'], **stats))
    if len(records) != 76:
        raise ValueError('archive source count')
    groups = {}
    for g in ('RC','R'):
        by_case = defaultdict(list)
        for row in records:
            if row['geometry'] == g:
                by_case[row['case']].append(row['U_gain'])
        averages = {c:fmean(v) for c,v in by_case.items()}
        groups[g] = dict(mean_U=fmean(averages.values()), improved=sum(v>1e-7 for v in averages.values()),
                         instances=averages)
    with (HERE/'opportunity.json').open('x',encoding='utf8') as f:
        json.dump(dict(status='ARCHIVE_OPPORTUNITY',geometry=groups,records=records),f,indent=2,allow_nan=False)
    print(groups)


if __name__=='__main__':
    main()
