"""Run the registered three-arm comparison and audit saved fleets in a fresh process."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from random import Random
from statistics import fmean
import subprocess
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ARMS = ('v1', 'v2', 'alns60')
SEEDS = (72318, 72319, 72320)
ARM_ORDER_SEED = 72336
BOOTSTRAP_SEED = 72337
EPS = 1e-6


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n')


def fleet(routes):
    return tuple(map(tuple, routes))


def task_module():
    sys.path.insert(0, str(HERE.parent / 'data'))
    from admission_dev import FreightDevTask, development_entries
    return FreightDevTask, development_entries()


def tasks(cpus, smoke):
    _, entries = task_module()
    days = sorted(entries)
    seconds = 60
    seeds = SEEDS
    if smoke:
        days = [next(case for case in days if entries[case]['country'] == country) for country in ('BE', 'NL')]
        seconds, seeds = 4, (72319,)
    blocks = []
    for i, (seed, case) in enumerate((seed, case) for seed in seeds for case in days):
        order = list(ARMS)
        Random(ARM_ORDER_SEED + i).shuffle(order)
        blocks.append(dict(case=case, seed=seed, cpu=cpus[i % len(cpus)], country=entries[case]['country'],
                           seconds=seconds, arm_order=order, key=f'{case}_{seed}'))
    return dict(blocks=blocks, cpus=cpus, smoke=smoke, arms=ARMS, confirmation_days_used=0,
                clock='warm runtime; arm-specific setup, search and strict acceptance charged; independent replay outside')


def work(output, cpu):
    os.sched_setaffinity(0, {cpu})
    task_type, _ = task_module()
    import v1_native
    import v2_arms

    plan = read(output / 'plan.json')
    for block in plan['blocks']:
        if block['cpu'] != cpu:
            continue
        task = task_type(block['case'])
        initial = fleet(task.initial())
        score = task.evaluate(initial, audit=True)
        row = dict(block, identity=task.identity(), initial_routes=initial, initial_U=score['net_benefit_U'], arms={})
        setup = perf_counter()
        prepared_v1 = v1_native.prepare(task, initial)
        prepared_v2 = v2_arms.prepare(task, initial)
        if plan['smoke']:
            row['v1_native_qualification'] = v1_native.qualify(task, initial, prepared_v1)
        row['warmup_outside_clock_s'] = perf_counter() - setup
        for arm in block['arm_order']:
            task.route.cache_clear()
            t, c = perf_counter(), process_time()
            if arm == 'v1':
                result = v1_native.run(task, initial, block['seed'], block['seconds'], prepared_v1)
            else:
                result = v2_arms.run(task, initial, block['seed'], block['seconds'], arm, prepared_v2, started=t)
            result.update(managed_wall_s=perf_counter()-t, cpu_s=process_time()-c,
                          cpu_affinity=sorted(os.sched_getaffinity(0)), budget_s=block['seconds'])
            row['arms'][arm] = result
        write(output / 'blocks' / f"{block['key']}.json", row)
        print(block['key'], {arm: round(row['arms'][arm]['U'], 5) for arm in ARMS}, flush=True)


def within(value, expected, message):
    if not abs(value - expected) <= EPS:
        raise ValueError(f'{message}: {value} != {expected}')


def audit_arm(task, block, arm, result, common, common_u):
    cap = block['seconds']
    if (result['cpu_affinity'] != [block['cpu']] or result['budget_s'] != cap or result['online_budget_s'] != cap
            or result['seed'] != block['seed']
            or fleet(result['initial_routes']) != common or not 0 <= result['selected_s'] <= cap
            or result['elapsed_s'] < result['selected_s'] or result['elapsed_s'] > result['managed_wall_s'] + EPS):
        raise ValueError(f'Timing, CPU affinity or common initial mismatch in {block["key"]}/{arm}')
    within(result['clock_deadline_perf_counter']-result['clock_start_perf_counter'], cap, 'Online deadline mismatch')
    if arm == 'v1' and (result['method'] != 'ORDER_SPLIT' or result['forwards'] < 1):
        raise ValueError('Frozen model did not run the neural search path')
    if arm != 'v1' and (result['telemetry']['alns_iterations'] < 1 or not result['accepted_current']):
        raise ValueError('Enhanced ALNS did not record actual accepts')
    if arm == 'v2' and result['graph'] is None:
        raise ValueError('V2 is missing the two-layer stage receipt')
    within(result['initial_U'], common_u, 'Initial objective mismatch')
    history = result['history']
    if not history or fleet(history[0]['routes']) != common:
        raise ValueError(f'Common initial missing from accepted history in {block["key"]}/{arm}')
    if (fleet(history[-1]['routes']) != fleet(result['routes'])
            or abs(history[-1]['elapsed_s'] - result['selected_s']) > EPS):
        raise ValueError(f'Selected result missing from accepted history in {block["key"]}/{arm}')
    checks, error, prior_s, prior_u = 0, 0., 0., float('-inf')
    for event in history:
        if not prior_s <= event['elapsed_s'] <= cap or event['U'] + EPS < prior_u:
            raise ValueError(f'Accepted timeline not monotone or beyond deadline in {block["key"]}/{arm}')
        audit = task.evaluate(event['routes'], audit=True)
        within(audit['net_benefit_U'], event['U'], 'Saved accepted objective differs')
        error = max(error, abs(audit['net_benefit_U'] - event['U']))
        checks += 1
        prior_s, prior_u = event['elapsed_s'], event['U']
    prior_s = 0.
    for event in result.get('accepted_current', ()):
        if not prior_s <= event['elapsed_s'] <= result['telemetry']['alns_cutoff_s']:
            raise ValueError('An accepted walk state is beyond the common deadline')
        audit = task.evaluate(event['routes'], audit=True)
        within(audit['net_benefit_U'], event['U'], 'Saved accepted walk objective differs')
        error = max(error, abs(audit['net_benefit_U'] - event['U']))
        checks += 1
        prior_s = event['elapsed_s']
    terminal = task.evaluate(result['routes'], audit=True)
    within(terminal['net_benefit_U'], result['U'], 'Terminal objective differs')
    return dict(U=terminal['net_benefit_U'], selected_s=result['selected_s'], elapsed_s=result['elapsed_s'],
                strict_states=checks, strict_routes=sum(len(event['routes']) for event in history) +
                sum(len(event['routes']) for event in result.get('accepted_current', ())), max_error_U=error,
                graph=result.get('graph'), telemetry=result.get('telemetry'))


def audit_run(output, receipt):
    task_type, _ = task_module()
    plan = read(output / 'plan.json')
    expected = 2 if plan['smoke'] else 30
    filenames = {path.stem for path in (output / 'blocks').glob('*.json')}
    if len(plan['blocks']) != expected or filenames != {block['key'] for block in plan['blocks']}:
        raise ValueError(f'Expected {expected} paired blocks, received {len(filenames)}.')
    records = []
    for block in plan['blocks']:
        row = read(output / 'blocks' / f"{block['key']}.json")
        task = task_type(block['case'])
        common = fleet(task.initial())
        u0 = task.evaluate(common, audit=True)['net_benefit_U']
        if any(row[key] != value for key, value in block.items()) or row['identity'] != task.identity() \
                or fleet(row['initial_routes']) != common or set(row['arms']) != set(ARMS):
            raise ValueError(f'Source identity, three arms or paired initial differs for {block["key"]}')
        within(row['initial_U'], u0, 'Block initial objective differs')
        arms = {arm: audit_arm(task, block, arm, row['arms'][arm], common, u0) for arm in ARMS}
        records.append(dict(block, arms=arms))
    items = [value for row in records for value in row['arms'].values()]
    summary = dict(status='PASS', smoke=plan['smoke'], blocks=len(plan['blocks']), endpoints=len(items),
                   strict_states=sum(x['strict_states'] for x in items), strict_routes=sum(x['strict_routes'] for x in items),
                   max_error_U=max(x['max_error_U'] for x in items), records=records)
    if not plan['smoke']:
        summary['contrasts'] = contrasts(records)
    write(receipt, summary)
    print({k: v for k, v in summary.items() if k != 'records'}, flush=True)


def contrasts(records):
    import numpy as np

    groups = {}
    for row in records:
        groups.setdefault((row['country'], row['case']), []).append({k: a['U'] for k, a in row['arms'].items()})
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    results = {}
    for reference in ('v1', 'alns60'):
        by_day = {case: fmean(r['v2'] - r[reference] for r in observations)
                  for (_, case), observations in groups.items()}
        by_country = {nation: [by_day[case] for country, case in groups if country == nation] for nation in ('BE', 'NL')}
        draw = [rng.choice(v, size=(10000, len(v)), replace=True).mean(axis=1) for v in by_country.values()]
        counts = Counter('win' if value > EPS else 'loss' if value < -EPS else 'tie' for value in by_day.values())
        results[reference] = dict(equal_country_delta_U=fmean(map(fmean, by_country.values())),
                                  interval_95_U=np.percentile((draw[0] + draw[1]) / 2, [2.5, 97.5]).tolist(),
                                  country_delta_U={country: fmean(v) for country, v in by_country.items()},
                                  by_day=by_day, day_wins=counts['win'], day_ties=counts['tie'], day_losses=counts['loss'])
    return results


def batch(output, cpus, smoke):
    output.mkdir(parents=True, exist_ok=False)
    (output / 'blocks').mkdir()
    write(output / 'plan.json', tasks(cpus, smoke))
    lanes = []
    for cpu in cpus:
        log = (output / f'cpu{cpu}.log').open('x', encoding='utf-8')
        cmd = ['taskset', '-c', str(cpu), sys.executable, '-B', __file__, '--output', str(output), '--worker', str(cpu)]
        lanes.append((cpu, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), log))
    for cpu, process, log in lanes:
        code = process.wait()
        log.close()
        (output / f'cpu{cpu}.exit').write_text(f'{code}\n', encoding='ascii')
    if any(process.returncode for _, process, _ in lanes):
        raise RuntimeError('At least one work lane failed. See individual logs and exit receipts.')
    subprocess.run(['taskset', '-c', str(cpus[0]), sys.executable, '-B', __file__, '--output', str(output),
                    '--audit', str(output / 'summary.json')], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cpus', type=int, nargs='+')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--worker', type=int)
    parser.add_argument('--audit', type=Path)
    args = parser.parse_args()
    if args.worker is not None:
        work(args.output, args.worker)
    elif args.audit is not None:
        audit_run(args.output, args.audit)
    else:
        batch(args.output, args.cpus, args.smoke)


if __name__ == '__main__':
    main()
