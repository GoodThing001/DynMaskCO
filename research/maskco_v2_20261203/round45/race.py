"""Time matched two-way repair probes and continuation policies."""

import argparse
from collections import defaultdict
import ctypes
import json
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0,str(V2/'round43'))
from heat_budget import EPS, F64, I32, I64, FreightDevTask, configure, np, pack, psutil, read, split, unpack

ARMS = ('heat','distance','even','random_continue','gain_continue','gain_distance_tie')
MATRICES = ('heat','distance')
SECONDS, PROBE = .20, .02


def initialize(path):
    library = ctypes.CDLL(str(path/'regret.dll'))
    repair = configure(library)
    price = library.route_score
    price.argtypes=[F64,F64,F64,I32,ctypes.c_int]
    price.restype=ctypes.c_double
    exact = ctypes.CDLL(str(path/'split.dll')).split_order
    exact.argtypes=[F64,F64,F64,I32,ctypes.c_int,I32,I64]
    exact.restype=ctypes.c_double
    return repair,price,exact


def tournament(arm, repair, price, exact, task, inputs, maps, source, group, regret, seed, temperature, charge):
    probe_order = np.random.default_rng([seed,11]).permutation(MATRICES).tolist()
    random_winner = MATRICES[seed %2]
    branches = {m: dict(current=source.copy(),best=source.copy(),iterations=0,seconds=0.) for m in MATRICES}
    start = perf_counter()
    deadline = start + SECONDS - (0. if arm=='distance' else charge)

    def run(key, stop, index):
        remaining=min(deadline,stop)-perf_counter()
        if remaining<=0:
            return
        item=branches[key]
        stats=np.zeros(3,dtype=np.int64)
        telemetry=np.zeros(2,dtype=np.int64)
        began=perf_counter()
        repair(*inputs,maps[key],group,len(group),item['current'],item['best'],(seed+index)%2**32,remaining,
               temperature,0,regret,0,stats,0,telemetry)
        item['iterations']+=int(stats[0]); item['seconds']+=perf_counter()-began

    def value(key):
        routes=unpack(branches[key]['best'])
        items=[np.asarray(r,dtype=np.int32) for r in routes]
        return sum(price(*inputs,row,len(row)) for row in items)

    chosen=arm
    scores={}
    if arm in MATRICES:
        run(arm,deadline,0)
        winner=arm
    else:
        for m in probe_order:
            run(m,perf_counter()+PROBE,0)
        scores={m:value(m) for m in MATRICES}
        if arm=='even':
            first, second=probe_order
            run(first,(deadline+perf_counter())*.5,1)
            run(second,deadline,1)
            chosen='both'
        else:
            if arm=='random_continue':
                chosen=random_winner
            elif abs(scores['heat']-scores['distance'])<=EPS:
                chosen='distance' if arm=='gain_distance_tie' else random_winner
            else:
                chosen=max(scores,key=scores.get)
            run(chosen,deadline,1)
        final_scores={m:value(m) for m in MATRICES}
        winner=max(final_scores,key=final_scores.get)
    search_s=perf_counter()-start
    native=unpack(branches[winner]['best'])
    native_u=task.evaluate(native,audit=True)['net_benefit_U']
    if abs(native_u-value(winner))>EPS:
        raise ValueError('Native selected state differs from independent economic evaluation')
    start_split=perf_counter()
    net, routes, _=split(exact,inputs,tuple(i for route in native for i in route))
    split_s=perf_counter()-start_split
    verified=task.evaluate(routes,audit=True)['net_benefit_U']
    if abs(verified-net)>EPS or verified+EPS<native_u or not any(x['iterations'] for x in branches.values()):
        raise ValueError('Independent repair/Split result differs')
    return dict(U=verified, native_U=native_u, split_routes=routes,native_routes=native, split_s=split_s,
                charged_search_s=search_s+(0. if arm=='distance' else charge), iterations=sum(x['iterations'] for x in branches.values()),
                chosen=chosen,winner=winner,initial_probe_U=scores,probe_order=probe_order,
                by_matrix={m:{k:b[k] for k in ('seconds','iterations')} for m,b in branches.items()})


def summarize(rows):
    cases=defaultdict(list)
    for r in rows: cases[r['case']].append(r)
    by_day={d:{a:fmean(r['arms'][a]['U']-r['parent_U'] for r in items) for a in ARMS} for d,items in cases.items()}
    cost={a:{f:fmean(r['arms'][a][f] for r in rows) for f in ('charged_search_s','split_s','iterations')} for a in ARMS}
    return dict(mean={a:fmean(r[a] for r in by_day.values()) for a in ARMS},by_day=by_day,cost=cost,
        days_over_random=sum(r['gain_continue']>r['random_continue']+EPS for r in by_day.values()),
        tie_count=sum(abs(r['arms']['gain_continue']['initial_probe_U']['heat']-
                          r['arms']['gain_continue']['initial_probe_U']['distance'])<=EPS for r in rows),contexts=len(rows))


def main(output,cpu):
    psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True,exist_ok=False)
    started=perf_counter()
    repair,price,exact=initialize(V2/'round35/pilot01/native')
    cohort=V2/'round41'
    base=cohort/'collect_data01'
    pools=read(base/'manifest.json')['pools']
    heat_metadata=read(cohort/'heat_bank01/metadata.json')['pools']
    if len(pools)!=80 or set(pools)!=set(heat_metadata):
        raise ValueError('Expected the two registered replication seeds')
    data={case:tuple(np.ascontiguousarray(row[k],dtype=np.float64) for k in ('nodes','distance','params'))
          for case,row in read(base/'inputs.json').items()}
    distance={c:np.ascontiguousarray(-arrays[1]) for c,arrays in data.items()}
    tasks={c:FreightDevTask(c) for c in data}
    rows=[]
    with np.load(cohort/'heat_bank01/heatmaps.npz',allow_pickle=False) as bank, (output/'endpoints.jsonl').open('x',encoding='utf-8') as stream:
        for index,(key,pool) in enumerate(sorted(pools.items())):
            case=pool['case'];task=tasks[case]
            initial=task.evaluate(pool['parent_routes'],audit=True)['net_benefit_U']
            source=pack(pool['parent_routes']);group=np.asarray(pool['customers'],dtype=np.int32)
            maps=dict(heat=np.ascontiguousarray(bank[key]),distance=distance[case])
            charge=heat_metadata[key]['measured_heatmap_s']/8
            for regret in (0,1):
                rng=np.random.default_rng([72372,index,regret]);seed=int(rng.integers(2**32))
                order=rng.permutation(ARMS).tolist()
                arms={arm:tournament(arm,repair,price,exact,task,data[case],maps,source,group,regret,
                    seed,2.5*max(.1,1-pool['cutoff_s']/60),charge) for arm in order}
                if any(r['native_U']+EPS<initial for r in arms.values()):
                    raise ValueError('The native parent was not retained')
                row=dict(case=case,pool=key,seed=pool['seed'],phase=pool['cutoff_s'],mode=regret,
                         repair_seed=seed,parent_U=initial,arm_order=order,arms=arms)
                rows.append(row);stream.write(json.dumps(row,allow_nan=False)+'\n');stream.flush()
    per_seed={seed:summarize([r for r in rows if r['seed']==seed]) for seed in (72318,72320)}
    pooled=summarize(rows)
    gate=all(r['mean']['gain_continue']>max(r['mean'][a] for a in ('heat','distance','random_continue'))+EPS
             for r in per_seed.values()) and pooled['days_over_random']>=5
    report=dict(status='PASS',blocks=len(rows),endpoint_audits=len(rows)*len(ARMS)*2,wall_s=perf_counter()-started,
                per_seed=per_seed,primary=pooled,gate=gate,cpu=cpu)
    (output/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(dict(gate=gate,mean=pooled['mean'],days=pooled['days_over_random'])))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--cpu',type=int,required=True)
    args=parser.parse_args()
    main(args.output,args.cpu)
