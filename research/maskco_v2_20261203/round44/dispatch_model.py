"""Learn a small, pre-inference heat dispatch policy from strict economic pairs."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[name] = '1'

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2/'data'))
from admission_dev import FreightDevTask
import numpy as np

FEATURES = ('phase_s','regret','relative_distance','relative_quality_loss','affected_route_fraction','relative_mass')
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def load():
    sweep = V2/'round43/batches01'
    receipt = read(sweep/'summary.json')
    if receipt['status'] != 'PASS' or not receipt['gate'] or receipt['blocks'] != 240:
        raise ValueError('The preregistered heat scheduling opportunity is required')
    pools = {key: row for cohort in ('round33','round41')
             for key,row in read(V2/cohort/'collect_data01/manifest.json')['pools'].items()}
    tasks = {case: FreightDevTask(case) for case in sorted({r['case'] for r in pools.values()})}
    matrix = {case: np.asarray(t.ins['distance']) for case,t in tasks.items()}
    geometry = {case: arcs[1:,1:][np.triu_indices(100,1)].mean() for case,arcs in matrix.items()}
    features = {}
    for key,r in pools.items():
        case, group = r['case'], np.asarray(r['customers'])
        task = tasks[case]
        demand = np.asarray(task.ins['nodes'])[:,3]
        loss = np.zeros(101)
        occupied = set(group)
        for src in r['parent_routes']:
            for stop in task.route(tuple(src)).stops:
                loss[stop['customer']] = (1-stop['quality'])*demand[stop['customer']]*task.model.price
        arcs = matrix[case][np.ix_(group,group)]
        features[key] = (arcs[np.triu_indices(len(group),1)].mean()/geometry[case],
            loss[group].mean()/max(loss[1:].mean(),EPS),
            sum(bool(occupied.intersection(r)) for r in r['parent_routes'])/len(r['parent_routes']),
            demand[group].mean()/demand[1:].mean())
    with (sweep/'endpoints.jsonl').open(encoding='utf-8') as stream:
        rows = list(map(json.loads,stream))
    for r in rows:
        pool = pools[r['pool']]
        if (r['seed'],r['phase'],r['case']) != (pool['seed'],pool['cutoff_s'],pool['case']):
            raise ValueError('Branch and feature provenance differ')
        r['x'] = (r['phase'], float(r['mode']=='regret'), *features[r['pool']])
    return rows


def fit(rows):
    X = np.array([r['x'] for r in rows]); mu, sd = X.mean(0), X.std(0)
    sd[sd==0]=1
    X = (X-mu)/sd
    delta = np.array([r['heat']['gain_U']-r['distance']['gain_U'] for r in rows])
    target = delta>0
    daily = defaultdict(float)
    for row, gap in zip(rows,delta): daily[row['case']]+=abs(gap) if abs(gap)>EPS else 0.
    weights = np.asarray([abs(gap)/daily[row['case']] if abs(gap)>EPS else 0. for row,gap in zip(rows,delta)])
    weights /= weights.sum()
    rng = np.random.default_rng(72370)
    params = [rng.normal(0,1/np.sqrt(6),(6,8)),np.zeros(8),rng.normal(0,1/np.sqrt(8),8),np.zeros(1)]
    first = [np.zeros_like(p) for p in params]; second = [np.zeros_like(p) for p in params]
    for step in range(1,301):
        W, b, w, c = params
        h = np.tanh(X@W+b)
        z = h@w+c
        dz = (np.exp(-np.logaddexp(0.,-z))-target)*weights
        dh = dz[:,None]*w*(1-h*h)
        grad = (X.T@dh+.001*W, dh.sum(0), h.T@dz+.001*w, np.array([dz.sum()]))
        for p,g,m,v in zip(params,grad,first,second):
            m[:] = .9*m+.1*g
            v[:] = .999*v+.001*g*g
            p -= .01*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    return mu,sd,*params


def summarize(rows):
    daily = defaultdict(list)
    fraction = fmean(r['choice']=='heat' for r in rows)
    fields = ('heat','distance','table','neural','random_matched','oracle')
    for r in rows:
        row = dict(heat=r['heat'],distance=r['distance'],table=r[r['table']],neural=r[r['choice']],
                   random_matched=fraction*r['heat']+(1-fraction)*r['distance'],oracle=max(r['heat'],r['distance']))
        daily[r['case']].append(row)
    means = {day: {a:fmean(r[a] for r in group) for a in fields} for day,group in daily.items()}
    return dict(mean={a:fmean(g[a] for g in means.values()) for a in fields}, by_day=means, heat_fraction=fraction,
                days_improving_heat=sum(r['neural']>r['heat']+EPS for r in means.values()), count=len(rows))


def main(output):
    rows = load()
    days = sorted({r['case'] for r in rows})
    output.mkdir(parents=True, exist_ok=False)
    all_results, folds = [], []
    for day in days:
        train = [r for r in rows if r['case']!=day and r['seed']==72319]
        held = [r for r in rows if r['case']==day]
        started = perf_counter()
        mu,sd,W,b,w,c = fit(train)
        train_s = perf_counter()-started
        path = output/f'{day}.npz'
        np.savez(path,mean=mu,scale=sd,W=W,b=b,w=w,c=c)
        stored = np.load(path,allow_pickle=False)
        arms = ('heat','distance')
        cells = {(phase,mode): max(reversed(arms),key=lambda a: fmean(r[a]['gain_U'] for r in train
                  if (r['phase'],r['mode'])==(phase,mode))) for phase in (10,45) for mode in ('greedy','regret')}
        started = perf_counter()
        X = (np.asarray([r['x'] for r in held])-stored['mean'])/stored['scale']
        pred = np.tanh(X@stored['W']+stored['b'])@stored['w']+stored['c']
        inference_s = perf_counter()-started
        if not np.array_equal(pred, np.tanh(((np.asarray([r['x'] for r in held])-mu)/sd)@W+b)@w+c):
            raise ValueError('Frozen weight replay differs')
        for row,score in zip(held,pred):
            all_results.append(dict(case=day,seed=row['seed'],pool=row['pool'],mode=row['mode'],features=row['x'],
                heat=row['heat']['gain_U'],distance=row['distance']['gain_U'],score=float(score),
                choice='heat' if score>0 else 'distance',table=cells[row['phase'],row['mode']]))
        folds.append(dict(case=day,train_days=sorted({r['case'] for r in train}),fit_s=train_s,predict_s=inference_s,
                          training_blocks=len(train),held_blocks=len(held),weights=path.name))
    per_seed = {s:summarize([r for r in all_results if r['seed']==s]) for s in (72318,72319,72320)}
    main_panel = summarize([r for r in all_results if r['seed']!=72319])
    gate = all(per_seed[s]['mean']['neural']>max(per_seed[s]['mean'][a] for a in ('heat','table'))+EPS
               for s in (72318,72320)) and main_panel['mean']['neural']>main_panel['mean']['random_matched']+EPS and (
               main_panel['days_improving_heat']>=5)
    summary = dict(status='PASS', features=FEATURES, parameters=65, per_seed=per_seed, primary=main_panel,
                   gate=gate, folds=folds)
    for name,value in [('summary',summary),('decisions',all_results)]:
        (output/f'{name}.json').write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(dict(gate=gate,primary=main_panel['mean'],by_seed={k:v['mean'] for k,v in per_seed.items()})))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    main(parser.parse_args().output)
