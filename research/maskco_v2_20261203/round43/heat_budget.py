"""Collect paired strict economic outcomes with equal charged repair windows."""

import argparse
from collections import defaultdict
import ctypes
import json
import os
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

for variable in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[variable] = '1'

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / f) for f in ('round33', 'data', 'round37', 'round15/bundle02/frozen_solver')]
from collect_native import F64, I32, I64, np, psutil, pack, unpack
from admission_dev import FreightDevTask
from block_split import split
from compare_cost import configure

SECONDS = .20
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def summarize(rows):
    data = defaultdict(list)
    for row in rows:
        data[row['case']].append(row)
    fields = ('gain_U', 'repair_s', 'charged_forward_s', 'iterations', 'strict_route_calls', 'split_s')
    arms = ('heat', 'distance')
    by_day = {day: dict(**{arm: {f: fmean(r[arm][f] for r in group) for f in fields} for arm in arms},
                       oracle_U=fmean(max(r[arm]['gain_U'] for arm in arms) for r in group))
              for day, group in data.items()}
    strategy = {arm: {f: fmean(g[arm][f] for g in by_day.values()) for f in fields} for arm in arms}
    oracle = fmean(g['oracle_U'] for g in by_day.values())
    return dict(contexts=len(rows), by_day=by_day, arms=strategy, oracle_U=oracle,
                oracle_advantage_U=oracle - max(strategy[arm]['gain_U'] for arm in arms),
                oracle_positive_days=sum(g['oracle_U'] > max(g[arm]['gain_U'] for arm in arms)+EPS for g in by_day.values()))


def main(output, cpu):
    process = psutil.Process()
    process.cpu_affinity([cpu])
    output.mkdir(parents=True, exist_ok=False)
    resources = dict(cpu=cpu, load=psutil.cpu_percent(.7, percpu=True),
                     ram_GiB=psutil.virtual_memory().available/2**30, pid=process.pid)
    (output/'resources.json').write_text(json.dumps(resources, indent=2), encoding='utf-8')
    path = V2/'round35/pilot01/native'
    repair = configure(ctypes.CDLL(str(path/'regret.dll')))
    exact = ctypes.CDLL(str(path/'split.dll')).split_order
    exact.argtypes = [F64,F64,F64,I32,ctypes.c_int,I32,I64]
    exact.restype = ctypes.c_double
    tasks, rows = {}, []
    started = perf_counter()
    with (output/'endpoints.jsonl').open('x', encoding='utf-8') as progress:
        for cohort, count in [('round33', 40), ('round41', 80)]:
            source = V2/cohort/'collect_data01'
            pools = read(source/'manifest.json')['pools']
            metadata = read(V2/cohort/'heat_bank01/metadata.json')['pools']
            if len(pools) != count or set(metadata) != set(pools) or read(source/'summary.json')['status'] != 'COMPLETE':
                raise ValueError('The registered pool or heatmap bank is incomplete')
            arrays = {case: tuple(np.ascontiguousarray(item[k], dtype=np.float64) for k in ('nodes','distance','params'))
                      for case, item in read(source/'inputs.json').items()}
            distances = {case: np.ascontiguousarray(-item[1]) for case, item in arrays.items()}
            with np.load(V2/cohort/'heat_bank01/heatmaps.npz', allow_pickle=False) as maps:
                for index, (pool, record) in enumerate(sorted(pools.items())):
                    case = record['case']
                    if case not in tasks:
                        tasks[case] = FreightDevTask(case)
                    task, data = tasks[case], arrays[case]
                    initial = task.evaluate(record['parent_routes'], audit=True)['net_benefit_U']
                    if abs(initial-record['parent_U']) > EPS:
                        raise ValueError('Registered source parent value differs')
                    parent = pack(record['parent_routes'])
                    group = np.asarray(record['customers'], dtype=np.int32)
                    heat = np.ascontiguousarray(maps[pool])
                    charge = metadata[pool]['measured_heatmap_s']/8
                    if not 0 < charge < SECONDS:
                        raise ValueError('Measured heat cost is outside the frozen budget')
                    for regret in (0, 1):
                        rng = np.random.default_rng([72369, count, index, regret])
                        seed = int(rng.integers(2**32))
                        row = dict(case=case, pool=pool, seed=record['seed'], repair_seed=seed,
                                   phase=record['cutoff_s'], mode='regret' if regret else 'greedy')
                        order = rng.permutation(['heat','distance']).tolist()
                        for arm in order:
                            spent = charge if arm == 'heat' else 0.
                            current, best = parent.copy(), parent.copy()
                            stats = np.zeros(3, dtype=np.int64)
                            telemetry = np.zeros(2, dtype=np.int64)
                            start = perf_counter()
                            repair(*data, heat if arm == 'heat' else distances[case], group, len(group), current, best,
                                   seed, SECONDS-spent, 2.5*max(.1, 1-record['cutoff_s']/60), 0, regret, 0, stats, 0, telemetry)
                            repair_s = perf_counter()-start
                            routes = unpack(best)
                            native = task.evaluate(routes, audit=True)['net_benefit_U']
                            start = perf_counter()
                            split_U, partition, _ = split(exact, data, tuple(i for route in routes for i in route))
                            split_s = perf_counter()-start
                            verified = task.evaluate(partition, audit=True)['net_benefit_U']
                            if abs(verified-split_U)>EPS or native+EPS < initial or verified+EPS < native or stats[0] < 1:
                                raise ValueError(f'Strict batch or Split audit failed: {pool}, {arm}')
                            row[arm] = dict(gain_U=verified-initial, native_gain_U=native-initial, repair_s=repair_s,
                                charged_forward_s=spent, iterations=int(stats[0]), strict_route_calls=int(stats[2]),
                                split_s=split_s, routes=routes, split_routes=partition)
                        rows.append(row)
                        progress.write(json.dumps(row, allow_nan=False)+'\n')
                        progress.flush()
    if len(rows)!=240 or {r['seed'] for r in rows}!={72318,72319,72320}:
        raise ValueError('The registered three-seed matrix is incomplete')
    per_seed = {s: summarize([r for r in rows if r['seed']==s]) for s in (72318,72319,72320)}
    primary = summarize([r for r in rows if r['seed']!=72319])
    report = dict(status='PASS', blocks=len(rows), endpoint_audits=4*len(rows), wall_s=perf_counter()-started,
        per_seed=per_seed, replication=primary, gate=all(per_seed[s]['oracle_advantage_U']>EPS for s in (72318,72320))
        and primary['oracle_positive_days']>=5)
    (output/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(dict(gate=report['gate'], primary={k:v for k,v in primary.items() if k!='by_day'})))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cpu',required=True,type=int)
    args = parser.parse_args()
    main(args.output,args.cpu)
