"""Run only the sixteen P0 tensor/interface cases on one logical CPU."""
import argparse
import datetime
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from project_paths import EXTENSION_ROOT


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def worker(out):
    import psutil
    sys.path.insert(0, str(EXTENSION_ROOT / 'scripts/static_profit'))
    sys.path.insert(0, str(EXTENSION_ROOT / 'scripts/tests'))
    started = time.perf_counter()
    import unittest
    import jax
    jax.config.update('jax_default_matmul_precision', 'highest')
    import test_economic_action_readout as tests
    process = psutil.Process()
    if len(process.cpu_affinity()) != 1 or any(d.platform != 'cpu' for d in jax.devices()):
        raise RuntimeError('P0 requires one logical CPU and CPU backend only')
    suite = unittest.TestSuite(tests.ReadoutPreparationTests(name) for name in tests.CASES)
    if suite.countTestCases() != 16:
        raise RuntimeError('the explicit sixteen-case whitelist changed')
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2, failfast=True).run(suite)
    forbidden_imports = sorted(set(sys.modules) & {'profit_core', 'profit_neural', 'profit_search', 'timed_search', 'models.TSPModel', 'models.CVRPModel'})
    report = dict(status='PASS_P0_DATAFREE_ONLY' if result.wasSuccessful() and not forbidden_imports else 'FAILED_P0',
        pure_tensor_interface_tests=result.testsRun, test_whitelist=list(tests.CASES),
        failures=len(result.failures), errors=len(result.errors),
        complete_maskco_forwards=0, real_instance_reads=0, checkpoint_reads=0,
        real_embedding_extractions=0, real_head_fits=0, optimizer_updates=0,
        route_evaluations=0, route_searches=0, new_labels=0, new_validation_configurations=0,
        abstract_callbacks='token-array embedding callback only; upstream feature2logit and RMSNorm components only',
        forbidden_model_or_routing_imports=forbidden_imports,
        affinity=process.cpu_affinity(), devices=[str(d) for d in jax.devices()],
        thread_controls={k: os.environ.get(k) for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'TF_NUM_INTRAOP_THREADS', 'TF_NUM_INTEROP_THREADS', 'XLA_FLAGS')},
        process_threads_observed=process.num_threads(), worker_wall_seconds=time.perf_counter() - started,
        versions={n: importlib.metadata.version(n) for n in ('numpy', 'jax', 'jaxlib', 'flax', 'psutil')},
        budget_unchanged=[16, 5, 4, 4], preparation_status='PREPARED_NOT_AUTHORIZED',
        P1_authorized=False, P2_authorized=False)
    save(out / 'tests.json', report)
    return 0 if report['status'] == 'PASS_P0_DATAFREE_ONLY' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        raise SystemExit(worker(args.out))
    started = time.perf_counter()
    args.out.mkdir(parents=True, exist_ok=False)
    import psutil
    process = psutil.Process()
    affinity_before = process.cpu_affinity()
    process.cpu_affinity([min(affinity_before)])
    os.environ.update(JAX_PLATFORMS='cpu', CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS='1',
        OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1',
        TF_NUM_INTRAOP_THREADS='1', TF_NUM_INTEROP_THREADS='1', PYTHONDONTWRITEBYTECODE='1',
        PYTHONUTF8='1', XLA_PYTHON_CLIENT_PREALLOCATE='false',
        XLA_FLAGS='--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1 --xla_force_host_platform_device_count=1')
    save(args.out / 'execution.json', dict(status='DATAFREE_TESTS_ONLY',
        started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        cpu=process.cpu_affinity(), initial_affinity=affinity_before,
        seconds_protection=300, whitelist_count=16, numerical_stage_authorized=False))
    command = [sys.executable, '-B', str(Path(__file__).resolve()), '--worker', '--out', str(args.out.resolve())]
    try:
        with (args.out / 'tests.log').open('w', encoding='utf-8') as log:
            completed = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                timeout=max(.001, 300 - (time.perf_counter() - started)), check=False)
        code, status = completed.returncode, 'FINISHED'
    except subprocess.TimeoutExpired:
        code, status = 124, 'P0_PROTECTION_300_SECONDS'
    elapsed = time.perf_counter() - started
    save(args.out / 'completion.json', dict(status=status, exit_code=code,
        total_wall_seconds=elapsed, limit_seconds=300, cpu=process.cpu_affinity(),
        python=sys.executable, command=command, automatic_retry=False))
    print(json.dumps(dict(status=status, exit_code=code, wall_seconds=elapsed, output=str(args.out))))
    raise SystemExit(code)


if __name__ == '__main__':
    main()
