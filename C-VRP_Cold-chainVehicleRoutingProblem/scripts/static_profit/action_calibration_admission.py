"""T2 admission on archived actions: sixteen forwards, twelve fits, no oracle."""
import argparse
from collections import defaultdict
from contextlib import ExitStack
import csv
import datetime
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from unittest.mock import patch

import numpy as np
from action_utility_calibration import CASES, ARMS, partial_inputs, feature_matrix, fit_one, scores, metrics, aggregate, require_target


def save(path, data):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


class Caps:
    def __init__(self, now=time.perf_counter):
        self.now, self.start = now, now()
        self.load_start = None
        self.forwards = 0
    def check(self):
        if self.now() - self.start >= 900:
            raise TimeoutError('T2 real numerical stage 900-second limit')
        if self.load_start is not None and self.now() - self.load_start >= 300:
            raise TimeoutError('loading/JIT/16-forward 300-second limit')
    def forward(self):
        self.check()
        if self.forwards >= 16:
            raise RuntimeError('no extra forward or warmup authorized')
        self.forwards += 1


def validate(plan, scope):
    if plan['authorization'] != 'AUTHORIZED_T1_T2_ONLY' or plan['T3_authorized'] is not False:
        raise ValueError('T1/T2-only authorization required')
    if plan['checkpoint']['id'] != 'f0_r0' or plan['checkpoint']['train_seed'] != 2000 or plan['checkpoint']['steps'] != 1440:
        raise ValueError('wrong fixed checkpoint')
    expected = {(0, 'train', c) for c in CASES}
    if {(x['fold'], x['role'], x['case']) for x in scope['allowed']} != expected or scope['operations'] != ['infer']:
        raise ValueError('T2 scope mismatch')
    contexts = plan['contexts']
    if len(contexts) != 16 or len({c['id'] for c in contexts}) != 16:
        raise ValueError('sixteen fixed contexts required')
    for case in CASES:
        subset = [c for c in contexts if c['case'] == case]
        if {(c['seed'], c['stage_s']) for c in subset} != {(s, t) for s in (1000, 1001) for t in (10, 50)}:
            raise ValueError('original context matrix changed')
    if any(c['case'] not in CASES for c in contexts):
        raise ValueError('case outside authorization')


def probe(plan, out):
    import shutil
    import psutil
    runtime = plan['runtime']
    lines = subprocess.run(['nvidia-smi', '--query-gpu=index,name,uuid,memory.free,utilization.gpu',
                            '--format=csv,noheader,nounits'], capture_output=True, text=True, check=True).stdout.splitlines()
    selected = next(line.split(', ') for line in lines if int(line.split(',')[0]) == runtime['gpu_index'])
    state = dict(cpu_affinity=sorted(os.sched_getaffinity(0)), cpu_model=None,
        gpu_index=int(selected[0]), gpu_name=selected[1], gpu_uuid=selected[2],
        free_vram_mib=float(selected[3]), shared_gpu_utilization_percent=float(selected[4]),
        available_ram_gib=psutil.virtual_memory().available / 2**30,
        free_disk_gib=shutil.disk_usage(out).free / 2**30, single_admission=True)
    cpuinfo = Path('/proc/cpuinfo').read_text()
    state['cpu_model'] = next((line.split(':', 1)[1].strip() for line in cpuinfo.splitlines() if line.startswith('model name')), None)
    state['passed'] = (state['cpu_affinity'] == [runtime['cpu']] and state['gpu_uuid'] == runtime['gpu_uuid']
        and '5090' in state['gpu_name'] and state['free_vram_mib'] >= 5120
        and state['available_ram_gib'] >= 4 and state['free_disk_gib'] >= 5)
    save(out / 'resource_admission.json', state)
    return state


def run(plan, policy, out):
    import importlib.metadata as md
    import psutil
    validate(plan, policy)
    caps = Caps()
    events = out / 'progress.jsonl'
    def log(phase, **data):
        record = dict(phase=phase, elapsed_s=caps.now() - caps.start,
                      utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **data)
        with events.open('a', encoding='utf-8') as f:
            f.write(json.dumps(record) + '\n')
        print(json.dumps(record), flush=True)
    def deadline(signum, frame):
        raise TimeoutError('T2 stage alarm')
    signal.signal(signal.SIGALRM, deadline)
    signal.setitimer(signal.ITIMER_REAL, 900)
    log('resource_admission')
    resource = probe(plan, out)
    if not resource['passed']:
        save(out / 'completion.json', dict(status='WAITING_RESOURCE', no_retry=True, forwards=0, fits=0))
        return
    stop = threading.Event()
    observed = []
    def sample():
        while not stop.is_set():
            item = dict(elapsed_s=caps.now() - caps.start, affinity=sorted(os.sched_getaffinity(0)),
                        rss_mib=psutil.Process().memory_info().rss / 2**20)
            p = subprocess.run(['nvidia-smi', '-i', str(plan['runtime']['gpu_index']),
                '--query-gpu=memory.free,utilization.gpu', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=5)
            item['gpu_snapshot'] = p.stdout.strip()
            observed.append(item)
            with (out / 'shared_resources.jsonl').open('a') as f:
                f.write(json.dumps(item) + '\n')
            stop.wait(5)
    telemetry = threading.Thread(target=sample, daemon=True)
    telemetry.start()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from project_paths import EXTENSION_ROOT
    from experiment_scope import Scope, restricted_scope, require_operation
    scope = Scope.from_dict(policy)
    counts = dict(route_evaluations=0, searches=0, optimizer_updates=0, new_action_labels=0,
                  extra_warmup_forwards=0, fits=0)
    def forbidden(*args, **kwargs):
        counts['forbidden_calls'] = counts.get('forbidden_calls', 0) + 1
        raise RuntimeError('T2 forbids route evaluation, search and optimizer updates')
    try:
        log('data_prepare_start')
        with restricted_scope(scope), ExitStack() as stack:
            import profit_core as core
            import publication_model_v1 as original
            import publication_model_v1_strict as strict
            for obj, name in ((original.PublicationModel, 'route'), (original.PublicationModel, 'solution'),
                              (strict.PublicationModel, 'route'), (core.ProfitTask, '__init__'),
                              (core.ProfitTask, 'evaluate'), (core.ProfitTask, 'initial'),
                              (core, 'partial_batch'), (core, 'independent_audit'), (core, 'nearest_neighbour_witness')):
                stack.enter_context(patch.object(obj, name, side_effect=forbidden))
            config = core.load_config()
            problem = {case: require_target(case, lambda c: core.load_original(c, config)) for case in CASES}
            q = config['quality']
            p = q['profiles']['main_Product1']
            rate = 60 * p['k_ref_per_s'] * math.exp(-p['Ea_J_per_mol'] / q['R_J_per_mol_K'] * (1 / q['T_cabin_K'] - 1 / q['T_ref_K']))
            price = config['money']['reference_value_U_per_kg']
            cold = config['money']['refrigeration']['cost_U_per_vehicle_min']
            speed = config['routing']['speed_km_per_min']
            cd = config['money']['distance_U_per_km']
            source = defaultdict(list)
            with Path(plan['positions_path']).open(encoding='utf-8-sig', newline='') as f:
                for row in csv.DictReader(f):
                    if row['case'] not in CASES or row['context'] not in {c['id'] for c in plan['contexts']}:
                        raise ValueError('archived action outside allowed contexts')
                    action = {key: int(row[key]) for key in ('route_id', 'position', 'a', 'b')}
                    action.update(feasible=row['feasible'] == 'True',
                        delta_U=float(row['delta_U']) if row['delta_U'] else None,
                        reason=row['reason'], kind=row['kind'])
                    if action['feasible'] != (action['delta_U'] is not None):
                        raise ValueError('archived label missingness changed')
                    source[(row['context'], int(row['customer']))].append(action)
            bases = {}
            for case, ins in problem.items():
                rows = ins['nodes']
                base = np.zeros((len(rows), 16), np.float32)
                for i, row in enumerate(rows):
                    base[i, :11] = [(row[1] - rows[0][1]) / 1440, (row[2] - rows[0][2]) / 1440,
                        row[3] / 20000, row[4] / 1440, row[5] / 1440, row[6] / 1440,
                        rate * 1440, 0.8, math.log1p(price * 20000 / 1440), cold, 1]
                bases[case] = base
            log('data_prepare_end', contexts=16, original_actions=sum(map(len, source.values())))
            caps.check()
            log('load_start')
            caps.load_start = caps.now()
            signal.setitimer(signal.ITIMER_REAL, min(300, 900 - (caps.now() - caps.start)))
            import jax
            from profit_neural import load_checkpoint, CompiledPredictor, predict, Trainer
            import profit_neural
            stack.enter_context(patch.object(Trainer, 'step', side_effect=forbidden))
            stack.enter_context(patch.object(profit_neural, 'save_checkpoint', side_effect=forbidden))
            jax.config.update('jax_default_matmul_precision', 'highest')
            checkpoint = plan['checkpoint']
            trainer, meta = load_checkpoint(Path(checkpoint['remote_directory']))
            if meta['steps'] != 1440 or meta['model']['seed'] != 2000 or meta['model']['variant'] != 'maskco_base' or meta['files'] != checkpoint['files']:
                raise ValueError('f0_r0 checkpoint identity mismatch')
            if meta['metadata']['seed_identity']['id'] != 'f0_r0':
                raise ValueError('checkpoint seed identity mismatch')
            predictor = CompiledPredictor(trainer.model)
            predictor.state = jax.block_until_ready(predictor.state)
            save(out / 'identity.json', dict(checkpoint_id='f0_r0', checkpoint_path=checkpoint['remote_directory'],
                checkpoint_files=checkpoint['files'], steps=trainer.steps, root_seed=2000,
                inference_precision='highest', training_precision='default',
                backend=[str(d) for d in jax.devices()],
                versions={n:md.version(n) for n in ('jax','jaxlib','numpy','flax','optax','psutil')},
                cpu_affinity=sorted(os.sched_getaffinity(0)), weights_saved=False))
            log('load_end')
            groups = []
            forwards = []
            for ordinal, ctx in enumerate(plan['contexts']):
                caps.check()
                case = ctx['case']
                ins = problem[case]
                before = tuple(tuple(r) for r in ctx['before_routes'])
                removed = ctx['removed']
                if sorted(i for r in before for i in r) != list(range(1,101)) or len(set(removed)) != 10:
                    raise ValueError('archived source coverage mismatch')
                inputs, partial = partial_inputs(bases[case], before, removed)
                require_operation('infer')
                caps.forward()
                begin = caps.now()
                logits = predict(predictor, inputs)
                elapsed = caps.now() - begin
                caps.check()
                shifted = logits - logits.max(axis=1, keepdims=True)
                heat = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
                np.savez(out / ('heat_' + ctx['id'] + '.npz'), logprob=heat)
                for customer in sorted(removed):
                    actions = source[(ctx['id'], customer)]
                    positions = [a for a in actions if a['kind'] == 'existing']
                    singleton = [a for a in actions if a['kind'] == 'singleton']
                    if len(singleton) != 1:
                        raise ValueError('exactly one archived singleton required')
                    entries = [(a['route_id'], a['position'], a['a'], a['b']) for a in positions]
                    x = feature_matrix(ins['nodes'], ins['distance'], partial, customer, entries, heat,
                        speed=speed, price=price, rate=rate, distance_cost=cd)
                    groups.append(dict(case=case, context=ctx['id'], context_index=ordinal, customer=customer,
                                       positions=positions, singleton=singleton[0], x=x))
                forwards.append(dict(context=ctx['id'], forward_s=elapsed, actual_forward=ordinal+1, first_includes_JIT=ordinal==0))
                log('forward_complete', context=ctx['id'], forward=ordinal+1, forward_s=elapsed)
            load_forward_s = caps.now() - caps.load_start
            if caps.forwards != 16:
                raise ValueError('sixteen forwards not completed')
            caps.check()
            caps.load_start = None
            signal.setitimer(signal.ITIMER_REAL, max(.001, 900 - (caps.now() - caps.start)))
            save(out / 'forward_records.json', forwards)
            log('fit_start', load_JIT_and_forwards_s=load_forward_s)
            models = []
            for target in CASES:
                for arm in ARMS:
                    caps.check()
                    model = fit_one(groups, target, arm)
                    models.append(model)
                    counts['fits'] += 1
                    log('fit_complete', target=target, arm=arm, fit=counts['fits'])
            save(out / 'parameters.json', dict(models=models, deployable_full_data_ranker=False,
                target_mapping={case:[m for m in models if m['target_case']==case] for case in CASES}))
            lookup = {(m['target_case'], m['arm']):m for m in models}
            rows = []
            for group in groups:
                caps.check()
                priorities = {'H':group['x'][:,0]}
                priorities.update({arm:scores(lookup[(group['case'], arm)], group) for arm in ARMS})
                for arm, priority in priorities.items():
                    row = metrics(group['positions'], group['singleton'], priority)
                    row.update(case=group['case'], context=group['context'], customer=group['customer'], arm=arm)
                    rows.append(row)
            report = aggregate(rows)
            report.update(status='COMPLETE_T2_ARCHIVED_TRUTH_ONLY', contexts=16, action_sets=len(groups),
                original_existing_positions=sum(len(g['positions']) for g in groups),
                feasible_existing_positions=sum(sum(p['feasible'] for p in g['positions']) for g in groups),
                forwards=caps.forwards, counts=counts, actual_T2_elapsed_s=caps.now()-caps.start,
                load_JIT_and_forwards_s=load_forward_s, full_data_refits=0,
                budget_unchanged=[16,5,4,4], validation_added=0, monitor='PAUSED',
                posthoc_oracle_recomputations=0, candidate_generation=0)
            save(out / 'per_action_set.json', rows)
            with (out / 'per_case.csv').open('x', newline='', encoding='utf-8-sig') as f:
                writer = None
                for arm, value in report['arms'].items():
                    for case, values in value['per_case'].items():
                        row = dict(case=case, arm=arm, **values)
                        if writer is None:
                            writer = csv.DictWriter(f, fieldnames=list(row)); writer.writeheader()
                        writer.writerow(row)
            caps.check()
            save(out / 'RESULTS.json', report)
            log('complete', decision=report['decision'], forwards=caps.forwards, fits=counts['fits'])
            save(out / 'completion.json', dict(status='COMPLETE', decision=report['decision'],
                forwards=caps.forwards, fits=counts['fits'], optimizer_updates=0, route_evaluations=0, T3_started=False))
    finally:
        stop.set()
        telemetry.join(timeout=7)
        signal.setitimer(signal.ITIMER_REAL, 0)
        save(out / 'resource_summary.json', dict(samples=len(observed),
            peak_sampled_rss_mib=max((x['rss_mib'] for x in observed),default=None),
            all_samples_single_cpu=all(x['affinity']==[plan['runtime']['cpu']] for x in observed),
            GPU_memory_own_peak=None, shared_load_is_not_own_energy=True,
            complete_process_elapsed_s=caps.now()-caps.start, counts=counts, forwards=caps.forwards))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execution', required=True)
    parser.add_argument('--scope', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    plan, scope = (json.loads(Path(p).read_text(encoding='utf-8')) for p in (args.execution,args.scope))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    try:
        run(plan, scope, out)
    except BaseException as exc:
        save(out / 'failure.json', dict(status='STOP_NO_RETRY', error=type(exc).__name__+': '+str(exc)))
        raise


if __name__ == '__main__':
    main()
