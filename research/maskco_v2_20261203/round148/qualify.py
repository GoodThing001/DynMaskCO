"""Compare frozen and optimized native code at fixed paid work."""

from math import sqrt
from pathlib import Path
from statistics import median
from time import perf_counter
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'round142'))
from runner import read, task_module, within, write

import kernel


def run(library, args, heat, group, parent, seed, related, regret, cap):
    state, best = parent.copy(), parent.copy()
    stats = np.zeros(3, dtype=np.int64)
    start = perf_counter()
    library.repair_batch(*args, heat, group, len(group), state, best, seed, 20.,
                         1.5, related, regret, cap, stats)
    return state, best, stats, perf_counter() - start


def qualify(frozen, cached, manifest, heatfile, receipt):
    import v1_native

    pool = v1_native._asset_modules()[0]
    kernels = {'frozen': kernel.load(frozen), 'cached': kernel.load(cached)}
    contexts = read(manifest)['pools']
    task_type, entries = task_module()
    if len(contexts) != 40 or {row['case'] for row in contexts.values()} != set(entries):
        raise ValueError('Expected the original 40 development heatmaps')
    tasks = {case: task_type(case) for case in entries}
    inputs = {case: pool.inputs(task) for case, task in tasks.items()}
    rows = []
    with np.load(heatfile, allow_pickle=False) as heatmaps:
        for index, (key, row) in enumerate(contexts.items()):
            task = tasks[row['case']]
            if row['identity'] != task.identity():
                raise ValueError('Different source task in the paired kernel test')
            within(task.evaluate(row['parent_routes'], audit=True)['net_benefit_U'],
                   row['parent_U'], 'Different archived search parent')
            heat = np.ascontiguousarray(heatmaps[key], dtype=np.float64)
            group = np.asarray(row['customers'], dtype=np.int32)
            parent = pool.pack(row['parent_routes'])
            for mode, cap in (('greedy', 96), ('regret', 32)):
                timings = {name: [] for name in kernels}
                for repetition in range(3):
                    names = ('frozen', 'cached') if (index+repetition)%2 == 0 else ('cached', 'frozen')
                    result = {name: run(kernels[name], inputs[row['case']], heat, group, parent,
                                        int(row['repair_seed']), index%2, mode=='regret', cap) for name in names}
                    a, b = result['frozen'], result['cached']
                    if a[2][0] != cap or any(not np.array_equal(x, y) for x, y in zip(a[:3], b[:3])):
                        raise ValueError(f'Fixed-work search parity differs in {key}/{mode}')
                    if repetition == 0:
                        for buffer in a[:2]:
                            routes = pool.unpack(buffer)
                            strict = task.evaluate(routes, audit=True)
                            if not strict['independently_audited']:
                                raise ValueError(f'Incorrect fixed-work route in {key}/{mode}')
                    for name in names:
                        timings[name].append(result[name][-1])
                rows.append(dict(context=key, mode=mode, calls=int(a[2][2]),
                                 timings_s=timings, speedup=median(timings['frozen'])/median(timings['cached'])))
    by_mode = {mode: median(row['speedup'] for row in rows if row['mode']==mode)
               for mode in ('greedy','regret')}
    write(receipt, dict(pairs=len(rows), parity=True, by_mode=by_mode,
                        gate=min(by_mode.values())>=.98 and sqrt(by_mode['greedy']*by_mode['regret'])>=1.06, records=rows))
    print(by_mode, flush=True)
