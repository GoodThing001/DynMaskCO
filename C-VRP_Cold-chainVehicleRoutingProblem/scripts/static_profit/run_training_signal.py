"""Exactly 64 frozen-weight forward calls; no optimizer updates or search."""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project_paths import EXTENSION_ROOT as E, configure_imports
configure_imports(('static_profit',))
from experiment_scope import current_scope, artifact_json
from profit_core import ProfitTask, digest
from training_signal import diagnostic_batch, metrics


def dump(path, value):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, allow_nan=False); f.write('\n')


def forbidden(*a, **k):
    raise AssertionError('Training-signal diagnostic cannot initialize, train or search')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True); args = p.parse_args()
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    assert digest(args.plan) == args.plan.with_suffix('.sha256').read_text().split()[0]
    assert plan['forward_calls'] == 64 and len(plan['runs']) == 64
    scope = current_scope()
    assert scope.allowed == frozenset((0, 'train', c) for c in plan['cases'])
    assert scope.operations == frozenset(('infer',))
    import jax
    import jax.numpy as jnp
    import numpy as np
    from profit_neural import load_checkpoint, CompiledPredictor, predict, parameter_digest, Trainer
    jax.config.update('jax_default_matmul_precision', 'highest')
    assert jax.default_backend() == 'gpu'
    args.out.mkdir(parents=True, exist_ok=False)
    calls = 0
    with patch.object(Trainer, 'step', forbidden), patch.object(ProfitTask, 'initial', forbidden):
        try:
            t = time.perf_counter()
            trainer, record = load_checkpoint(plan['checkpoint']['path'])
            assert trainer.steps == 1440 and record['model']['variant'] == 'maskco_base'
            before = parameter_digest(trainer.model)
            model = CompiledPredictor(trainer.model)
            model.state = jax.block_until_ready(model.state)
            load_s = time.perf_counter() - t
            teachers = artifact_json(E / plan['teachers'], 'teachers')
            tasks = {}; routes = {}
            for row in teachers:
                ident = row['task']; assert ident['condition'] == plan['condition']
                task = ProfitTask(ident['case'], fold=0, role='train', **plan['condition'])
                assert task.identity() == ident
                task.evaluate(row['routes'], audit=True)
                tasks[ident['case']] = task; routes[ident['case']] = row['routes']
            assert set(tasks) == set(plan['cases'])
            forward_seconds = []; rows = []
            for i, spec in enumerate(plan['runs']):
                t = time.perf_counter()
                inp, targets, weights, groups = diagnostic_batch(tasks[spec['case']], routes[spec['case']], spec['removed'])
                feature_s = time.perf_counter() - t
                t = time.perf_counter(); logits = predict(model, inp); calls += 1
                forward_s = time.perf_counter() - t; forward_seconds.append(forward_s)
                result = metrics(logits, targets, weights, groups)
                # Exact expression used by Trainer, with unchanged uniform customer weights.
                ce = -(jnp.asarray(targets) * jax.nn.log_softmax(jnp.asarray(logits), axis=-1)).sum(axis=-1)
                actual = float((ce * jnp.asarray(weights)).sum() / jnp.asarray(weights).sum())
                assert abs(actual - result['total_loss']) <= 1e-5
                rows.append(dict(index=i, **spec, **result, training_float32_loss=actual,
                                 feature_s=feature_s, forward_s=forward_s))
                np.savez_compressed(args.out / f'forward_{i:02d}.npz', **inp, logits=logits,
                                    targets=targets, row_weights=weights,
                                    **{name: selected for name, selected in groups.items()})
                dump(args.out / f'metrics_{i:02d}.json', rows[-1])
                print(json.dumps(dict(forwards=calls, case=spec['case'], mask=spec['mask'], loss=actual)), flush=True)
            assert calls == 64 and trainer.steps == 1440 and parameter_digest(trainer.model) == before
            for name, h in plan['checkpoint']['sha256'].items():
                assert digest(Path(plan['checkpoint']['path']) / name) == h
            import os
            dump(args.out / 'completion.json', dict(status='COMPLETE_64_FROZEN_FORWARDS', calls=calls,
                steps_before=1440, steps_after=trainer.steps, parameters_before=before,
                parameters_after=parameter_digest(trainer.model), training_updates=0, new_searches=0,
                initialization_calls=0, warmup_extra_forwards=0, backend=jax.default_backend(),
                devices=[str(d) for d in jax.devices()], cpu_affinity=sorted(os.sched_getaffinity(0)),
                checkpoint_load_s=load_s, first_forward_includes_JIT_s=forward_seconds[0],
                all_forward_s=sum(forward_seconds), versions={n:md.version(n) for n in ('jax','jaxlib','numpy','flax','optax')}))
        except Exception as exc:
            dump(args.out / 'failure.json', dict(completed_forwards=calls, error=type(exc).__name__+': '+str(exc)))
            raise


if __name__ == '__main__': main()
