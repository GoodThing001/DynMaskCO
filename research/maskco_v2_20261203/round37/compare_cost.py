"""Compare equal native regret work before and after cache optimizations."""

import argparse
import ctypes
import json
import os
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter

for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path[:0] = [str(V2 / name) for name in ('round33', 'data')]
from collect_native import F64, I32, I64, compile_library, np, pack, psutil, unpack
from admission_dev import FreightDevTask
from fast_source import generate

ITERATIONS = 128
REPEATS = 5
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def configure(library):
    repair = library.repair_batch
    repair.argtypes = [F64, F64, F64, F64, I32, ctypes.c_int, I32, I32, ctypes.c_uint,
                       ctypes.c_double, ctypes.c_double, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                       I64, ctypes.c_int, I64]
    repair.restype = None
    return repair


def run(repair, arrays, heat, group, parent, seed):
    current, best = parent.copy(), parent.copy()
    stats, telemetry = np.zeros(3, dtype=np.int64), np.zeros(2, dtype=np.int64)
    began = perf_counter()
    repair(*arrays, heat, group, len(group), current, best, seed, 10., 1.5, 0, 1,
           ITERATIONS, stats, 2, telemetry)
    elapsed = perf_counter() - began
    if stats[0] != ITERATIONS:
        raise ValueError('Regret batch did not finish its fixed iteration budget')
    return dict(current=unpack(current), best=unpack(best), iterations=int(stats[0]),
                improvements=int(stats[1]), strict_route_calls=int(stats[2]), accepts=int(telemetry[0]),
                priority_s=int(telemetry[1])/1e9, wall_s=elapsed)


def main(output, compiler, cpu):
    psutil.Process().cpu_affinity([cpu])
    output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    generated = output / 'regret_fast.cpp'
    generate(generated)
    arms = {'optimized': configure(compile_library(generated, output / 'regret_fast.dll', compiler)),
            'original': configure(ctypes.CDLL(str(V2 / 'round35/pilot01/native/regret.dll')))}
    build_s = perf_counter()-started
    source = V2 / 'round33/collect_data01'
    pools = read(source / 'manifest.json')['pools']
    arrays = {case: tuple(np.ascontiguousarray(item[k], dtype=np.float64) for k in ('nodes', 'distance', 'params'))
              for case, item in read(source / 'inputs.json').items()}
    tasks = {case: FreightDevTask(case) for case in arrays}
    rows = []
    with np.load(V2 / 'round33/heat_bank01/heatmaps.npz', allow_pickle=False) as maps:
        for index, (key, record) in enumerate(pools.items()):
            case, group = record['case'], np.asarray(record['customers'], dtype=np.int32)
            parent, heat = pack(record['parent_routes']), np.ascontiguousarray(maps[key])
            for replicate in range(REPEATS):
                rng = np.random.default_rng([72361, index, replicate])
                seed = int(rng.integers(2**32))
                outcomes = {arm: run(arms[arm], arrays[case], heat, group, parent, seed)
                            for arm in rng.permutation(list(arms))}
                a, b = outcomes['original'], outcomes['optimized']
                if any(a[field] != b[field] for field in ('current', 'best', 'iterations', 'improvements',
                                                          'strict_route_calls', 'accepts')):
                    raise ValueError(f'Optimized economic repair changed fixed work at {key}/{replicate}')
                for result in outcomes.values():
                    for field in ('current', 'best'):
                        result[field + '_U'] = tasks[case].evaluate(result[field], audit=True)['net_benefit_U']
                    if result['best_U'] + EPS < max(result['current_U'], record['parent_U']):
                        raise ValueError('Regret batch lost its protected incumbent')
                rows.append(dict(pool=key, case=case, seed=seed, replicate=replicate, outcomes=outcomes))
    fields = ('wall_s', 'priority_s')
    per_pool = {pool: {field: median(row['outcomes']['optimized'][field] / row['outcomes']['original'][field]
                                    for row in rows if row['pool'] == pool) for field in fields} for pool in pools}
    daily = {case: {field: fmean(per_pool[key][field] for key in pools if pools[key]['case'] == case)
                    for field in fields} for case in tasks}
    report = dict(status='PASS', pools=len(pools), paired_batches=len(rows), iterations=ITERATIONS,
                  route_audits=4*len(rows), cpu=cpu, build_s=build_s, elapsed_s=perf_counter()-started,
                  optimized_over_original={field: fmean(values[field] for values in daily.values()) for field in fields},
                  mean_arm={arm: {field: fmean(row['outcomes'][arm][field] for row in rows) for field in fields}
                            for arm in arms}, daily=daily)
    for name, data in (('summary', report), ('batches', rows)):
        with (output / f'{name}.json').open('x', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
    print(json.dumps(report['optimized_over_original']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--compiler', required=True)
    parser.add_argument('--cpu', type=int, required=True)
    args = parser.parse_args()
    main(args.output.resolve(), args.compiler, args.cpu)
