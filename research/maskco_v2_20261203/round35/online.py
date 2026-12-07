"""Native ORDER_SPLIT with matched regret-slot priority interventions."""

import argparse
import ast
import ctypes
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'
os.environ['JAX_PLATFORMS'] = 'cpu'
os.environ['CUDA_VISIBLE_DEVICES'] = ''

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V2 = HERE.parent
SOURCE = V2 / 'round15/bundle02/frozen_solver'
sys.path[:0] = [str(V2 / name) for name in ('round34', 'round33', 'data')] + [str(SOURCE)]
from rebuild import build, compile_library, F64, I32, I64, FreightDevTask, np, psutil, read, write
from heat_local import METADATA_SHA

CASES = ('be_fr', 'be_mo', 'nl_fr', 'nl_mo')
ARMS = ('native', 'distance_regret', 'economic_regret')


def native(output, compiler):
    setup = output / 'native'
    setup.mkdir()
    build(setup, compiler, cached=True)
    generated = (setup / 'rebuild.cpp').read_text(encoding='utf-8')
    replacements = {
        'bool physical = false;': 'bool physical = false;\n    bool distance_priority = false;\n    long long priority_ns = 0;',
        'std::vector<Slot> slots;': 'const auto started = Clock::now();\n    std::vector<Slot> slots;',
        ': heat[101*a+i] + heat[101*i+b] - heat[101*a+b];': ': e.distance_priority ? -detour : heat[101*a+i] + heat[101*i+b] - heat[101*a+b];',
        'auto distance_order =': 'e.priority_ns += std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-started).count();\n    auto distance_order =',
        'unsigned seed, double seconds, double tolerance, int related, int regret, int iteration_cap, long long* stats) {':
            'unsigned seed, double seconds, double tolerance, int related, int regret, int iteration_cap, long long* stats, int policy, long long* telemetry) {',
        'Solution state = unpack(current), record = unpack(best);':
            'economy.physical = regret && policy == 2;\n    economy.distance_priority = regret && policy == 1;\n    long long accepted = 0;\n    Solution state = unpack(current), record = unpack(best);',
        'state = std::move(next); u = new_u;': '++accepted; state = std::move(next); u = new_u;',
        'stats[0]=iterations; stats[1]=improvements; stats[2]=economy.calls;':
            'stats[0]=iterations; stats[1]=improvements; stats[2]=economy.calls;\n    telemetry[0]=accepted; telemetry[1]=economy.priority_ns;',
    }
    for before, after in replacements.items():
        if generated.count(before) != 1:
            raise ValueError(f'Expected native insertion boundary: {before}')
        generated = generated.replace(before, after)
    path = setup / 'regret.cpp'
    path.write_text(generated, encoding='utf-8')
    library = compile_library(path, setup / 'regret.dll', compiler)
    library.repair_batch.argtypes += [ctypes.c_int, I64]
    split = compile_split(setup, compiler)
    original = ast.parse((SOURCE / 'pool_search.py').read_text(encoding='utf-8'))
    names = {'pack', 'unpack', 'inputs', 'audit_kernel', 'conflict_pool', 'solve'}
    code = ast.Module(body=[n for n in original.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[])
    namespace = dict(np=np, time=time, dt=dt, json=json, HERE=SOURCE)
    exec(compile(code, str(SOURCE / 'pool_search.py'), 'exec'), namespace)
    return SimpleNamespace(**{name: namespace[name] for name in names}), library, split


def compile_split(output, compiler):
    import subprocess
    target = output / 'split.dll'
    subprocess.run([compiler, '-O3', '-std=c++17', '-static', '-shared', str(SOURCE / 'split_order.cpp'),
                    '-o', str(target)], check=True)
    handle = ctypes.CDLL(str(target))
    function = handle.split_order
    function.argtypes = [F64, F64, F64, I32, ctypes.c_int, I32, I64]
    function.restype = ctypes.c_double
    return function


class RepairPolicy:
    def __init__(self, library, index):
        self.library, self.index = library, index
        self.stats = np.zeros((2, 3), dtype=np.int64)

    def repair_batch(self, *args):
        telemetry = np.zeros(2, dtype=np.int64)
        self.library.repair_batch(*args, self.index, telemetry)
        row = self.stats[args[12]]
        row[0] += args[-1][0]
        row[1:] += telemetry


def main(args):
    process = psutil.Process()
    process.cpu_affinity([args.cpu])
    args.output.mkdir(parents=True, exist_ok=False)
    write(args.output / 'resources.json', dict(cpu=args.cpu, load=psutil.cpu_percent(1, percpu=True),
                                               available_ram_GiB=psutil.virtual_memory().available / 2**30))
    start = time.perf_counter()
    pool, library, split = native(args.output, args.compiler)
    library.route_score.argtypes = [F64, F64, F64, I32, ctypes.c_int]
    library.route_score.restype = ctypes.c_double
    sys.path.insert(0, str(ROOT / 'research/paper_preparation_20261023/bottleneck_plan/maskco_masked_reconstruction_20261118/inference_inputs'))
    from base_inputs import BaseInferenceInputs
    import experiment_scope as access
    import profit_core as core
    import profit_neural as neural
    import run_dev72_clock
    import block_split
    import jax

    checkpoint = ROOT / 'archive/project_baseline_20261203/checkpoints/f0_r0'
    training = read(checkpoint / 'checkpoint.json')['metadata']['training_tasks']
    train = [dict(case=row['case'], fold=row['fold'], role='train') for row in training]
    warm = train[0]
    cases = [f'vrppdl_{day}_2_f_p100' for day in (CASES[:1] if args.smoke else CASES)]
    registered = read(V2 / 'round15/bundle02/development_inputs.json')['cases']
    original_identity = access.identity
    def identity(case, fold, role):
        return (fold, role, case) if case in cases and (fold, role) == (0, 'development') else original_identity(case, fold, role)

    with patch.object(access, 'identity', identity):
        scope = access.Scope.from_dict(dict(schema='static-profit-scope-v1', status='ACTIVE_ACCESS_POLICY',
            scope_id='round35-original-regret-insertion', operations=['initialize', 'infer', 'search', 'warmup'],
            allowed=[dict(case=case, fold=0, role='development') for case in cases] + [warm],
            artifacts=[dict(kind='checkpoint', path=str(checkpoint / 'checkpoint.json'), sha256=METADATA_SHA, tasks=train)]))

    class Provider:
        def __init__(self, arm, policy, distance_only):
            self.forward_calls = 0
            self.forward_seconds = 0.

        def heatmap(self, task, routes, mask, variant, epoch):
            started = time.perf_counter()
            logits = neural.predict(predictor, BaseInferenceInputs(task).build(routes, mask))
            shifted = logits - logits.max(axis=1, keepdims=True)
            heat = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
            self.forward_calls += 1
            self.forward_seconds += time.perf_counter() - started
            return heat

    with patch.object(access, 'identity', identity), access.restricted_scope(scope):
        jax.config.update('jax_default_matmul_precision', 'highest')
        trainer, metadata = neural.load_checkpoint(checkpoint)
        predictor = neural.CompiledPredictor(trainer.model)
        jax.block_until_ready(predictor.state)
        del trainer
        task = core.ProfitTask(warm['case'], fold=warm['fold'], role='train')
        batch, _ = core.partial_batch(task, task.initial(), tuple(range(1, 11)), 'maskco_base')
        neural.predict(predictor, batch)
        write(args.output / 'setup.json', dict(seconds=time.perf_counter()-start, model=metadata['model'], steps=1440,
                                              backend=jax.default_backend(), jax=jax.__version__))
        with patch.object(block_split, 'library', lambda: split):
            for index, case in enumerate(cases):
                task = FreightDevTask(case)
                if task.identity() != registered[case]['identity'] or task.initial() != tuple(map(tuple, registered[case]['initial_routes'])):
                    raise ValueError('Registered source or initializer differs')
                pool.audit_kernel(library, task)
                for arm in np.random.default_rng(72359 + index).permutation(3):
                    seconds = 5.0 if args.smoke else 60.0
                    policy = RepairPolicy(library, int(arm))
                    original_clock = run_dev72_clock.clock_type
                    observed = []

                    def capture(base):
                        ctor = original_clock(base)

                        def initialize(*pos, **kw):
                            clock = ctor(*pos, **kw)
                            if clock.start != kw['start'] or clock.deadline != kw['start'] + seconds:
                                raise ValueError('Official search clock changed')
                            observed.append(clock)
                            return clock
                        return initialize

                    with patch.object(run_dev72_clock, 'clock_type', capture):
                        result = pool.solve(policy, SimpleNamespace(ProfitTask=lambda c, **kw: FreightDevTask(c)),
                            SimpleNamespace(RepairProvider=Provider), predictor, case, 'development', 72319,
                            'ORDER_SPLIT', seconds)
                    history = observed[0].events
                    for entry in history:
                        audited = task.evaluate(entry['routes'], audit=True)['net_benefit_U']
                        if entry['elapsed_s'] > seconds or abs(audited - entry['score']['net_benefit_U']) > 1e-6:
                            raise ValueError('Independent strict accepted-history audit failed')
                    if result['routes'] != history[-1]['routes'] or result['forwards'] < 1 or not policy.stats[1, 0]:
                        raise ValueError('Endpoint or required native regret path unverified')
                    result.update(policy=ARMS[arm], history=history, repair_counts=policy.stats.tolist(),
                                  repair_columns=['reconstructions', 'accepted', 'priority_ns'])
                    write(args.output / f'{case}_{ARMS[arm]}.json', result)
                    print(case, ARMS[arm], result['U'], policy.stats[:, 0].tolist(), flush=True)
    write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=len(cases)*3, smoke=args.smoke))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cpu', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--compiler', required=True)
    parser.add_argument('--smoke', action='store_true')
    main(parser.parse_args())
