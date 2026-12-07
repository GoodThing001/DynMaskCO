"""Compare one/two matching levels inside the paid suffix on ten full freight days."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / directory) for directory in ('round121', 'round127')]
from freight_full_seams import (EPS, actual_online, audit_record, call_tail, core, development_entries,
                                load_pinned_alns, np, proposals, run_arm)
from freight200 import create
from paid_hierarchy import MODES, construct


REGISTRATION = ROOT / 'round129/admission02'
SEED, GRAPH_SLICE = 72553, .8
CPU_SLOTS = (1, 3, 5, 7)
BASELINE = 'pair'
ONE_LEVEL, TWO_LEVEL = MODES
ARMS = (BASELINE, *MODES)
CONTROLS = ARMS[:-1]


class FullFreightPanel:
    def __init__(self):
        entries = development_entries()
        receipt = core.read(REGISTRATION / 'summary.json')
        self.counts = {case: entry['eligible_requests'] for case, entry in entries.items()}
        if (receipt['status'], receipt['admitted'], receipt['mothers'], receipt['confirmation_days_used'], receipt['counts'],
            receipt['min_N'], receipt['max_N']) != ('COMPLETE', 10, 10, 0, self.counts, 270, 430):
            raise ValueError('Expected the ten admitted full-size development delivery days')

    def task(self, case, size):
        if self.counts.get(case) != size:
            raise ValueError('Case and size differ from the full original request list')
        row = core.read(REGISTRATION / f'{case}.json')
        task, _ = create(case, size)
        if (row['case'], row['N'], row['identity'], row['status']) != (case, size, task.identity(), 'ADMITTED'):
            raise ValueError('Original full-order task differs from its admitted identity')
        initial = tuple(map(tuple, row['initial']))
        original = task.evaluate(initial, audit=True)
        if not original['independently_audited'] or abs(original['net_benefit_U'] - row['initial_U']) > EPS:
            raise ValueError('Registered full-size common initialization differs under the strict audit')
        return task, initial, original


def schedule(smoke, cpus):
    panel = FullFreightPanel()
    cases = sorted(panel.counts)
    if smoke:
        cases = cases[:1]
    return [(case, panel.counts[case], cpus[i % len(cpus)]) for i, case in enumerate(cases)]


def arm_order(case):
    index = sorted(development_entries()).index(case)
    return np.random.default_rng([SEED, index]).permutation(ARMS).tolist()


def tail_function(mode, telemetry):
    def tail(task, current, method, exact, start, deadline):
        begin = perf_counter()
        cut = deadline if mode == BASELINE else deadline - GRAPH_SLICE
        parent, history, pair_calls, pair_late = call_tail(task, current, exact, start, cut, proposals)
        opened = perf_counter()
        telemetry.update(tail_begin_s=begin-start, parent=parent, pair_return_s=opened-start, pair_calls=pair_calls,
                         pair_late=pair_late, graph=None, graph_gain_U=0., continued_gain_U=0., continued_calls=0,
                         continued_late=0, continued_return_s=opened-start)
        if mode == BASELINE:
            return parent, history, pair_calls, pair_late

        graph = dict(attempted=opened < deadline, timely=False, accepted=False, elapsed_s=opened-start,
                     latest_s=deadline-start)
        telemetry['graph'] = graph
        incumbent, accepted, scored = parent, [], 0
        if graph['attempted']:
            routes = tuple(map(tuple, parent['routes']))
            order, certificate, variants = construct(task, routes, mode)
            built = perf_counter()
            graph.update(graph_s=built-opened, graph_ready_s=built-start, elapsed_s=built-start,
                         certificate_U=certificate, variants=variants)
            if built < deadline:
                candidate = exact(task, order)
                done = perf_counter()
                gain = candidate['strict_U'] - parent['U']
                if gain + EPS < certificate:
                    raise ValueError('Strict Split value fell below the matching certificate')
                timely = done <= deadline
                graph.update(**candidate, elapsed_s=done-start, strict_gain_U=gain,
                             timely=timely, accepted=timely and gain > EPS)
                scored = 1
                if graph['accepted']:
                    incumbent = dict(U=candidate['strict_U'], routes=candidate['routes'], global_elapsed_s=done-start,
                                     origin=mode)
                    accepted.append(incumbent)
        best, continued, calls, late = call_tail(task, incumbent, exact, start, deadline, proposals)
        telemetry.update(graph_gain_U=incumbent['U']-parent['U'], continued_gain_U=best['U']-incumbent['U'],
                         continued_calls=calls, continued_late=late, continued_return_s=perf_counter()-start)
        return best, history + accepted + continued, pair_calls + scored + calls, pair_late + int(scored and not graph['timely']) + late
    return tail


def block(output, job, smoke):
    case, size, cpu = job
    core.psutil.Process().cpu_affinity([cpu])
    core.SEED = core.staged.SEED = SEED
    panel = FullFreightPanel()
    task, initial, check = panel.task(case, size)
    began = perf_counter()
    load_pinned_alns()
    options = core.JitOptions(task)
    with core.operation_scope(task):
        options(task, ((2,),), 1)
        core.local_split_value(options.nodes, options.distances, options.params, np.asarray([1, 2], dtype=np.int32))
        next(proposals(task, initial, 'tail_economic'), None)
        for mode in MODES:
            construct(task, initial, mode)
    warm_s = perf_counter() - began
    seconds, first, single = (4., 2., 3.) if smoke else (60., 45., 56.)
    order = arm_order(case)
    folder = output / case
    folder.mkdir(exist_ok=False)
    core.write(folder / 'plan.json', dict(case=case, N=size, cpu=cpu, seed=SEED, order=order, seconds=seconds,
        first=first, single_cut_s=single, graph_cut_s=seconds-GRAPH_SLICE, warm_s=warm_s,
        pid=os.getpid(), initial_U=check['net_benefit_U'], identity=task.identity()))
    for mode in order:
        telemetry = {}
        with patch.object(actual_online, 'tail', tail_function(mode, telemetry)):
            row = run_arm(panel, job, 'alns45_bound_tail', initial, check['net_benefit_U'], seconds, first, single)
        row.update(mode=mode, seams=telemetry)
        core.write(folder / f'{mode}.json', row)
        graph = telemetry['graph']
        print(case, size, mode, f'U={row["U"]:.6f}', 'graph', None if graph is None else graph['timely'], flush=True)
    core.write(folder / 'complete.json', dict(status='COMPLETE', endpoints=len(ARMS)))


def check_stage(panel, row):
    task, _, _ = panel.task(row['case'], row['N'])
    t = row['seams']
    parent, graph = t['parent'], t['graph']
    cap = row['seconds'] if row['mode'] == BASELINE else row['seconds'] - GRAPH_SLICE
    if (not row['single_terminal']['global_elapsed_s'] <= parent['global_elapsed_s'] <= cap + EPS
        or not t['tail_begin_s'] <= t['pair_return_s'] <= t['continued_return_s'] <= row['search_finished_s']
        or abs(row['U']-parent['U']-t['graph_gain_U']-t['continued_gain_U']) > EPS
        or (graph is None) != (row['mode'] == BASELINE)):
        raise ValueError('Paid stage or strict gain accounting differs from the accepted timeline')
    observed_parent = [state for state in row['tail_history'] if state['global_elapsed_s'] <= t['pair_return_s']]
    if parent != (observed_parent[-1] if observed_parent else row['single_terminal']):
        raise ValueError('Recorded graph parent differs from the independently accepted pair-tail trajectory')
    evaluations = [(parent['routes'], parent['U'])]
    if graph is not None:
        timely = 'routes' in graph and graph['elapsed_s'] <= graph['latest_s']
        if graph['timely'] != timely or graph['accepted'] != (timely and graph['strict_gain_U'] > EPS):
            raise ValueError('Graph acceptance or cutoff differs from its strict observation')
        if 'routes' in graph:
            if (abs(graph['strict_U'] - parent['U'] - graph['strict_gain_U']) > EPS
                or graph['strict_gain_U'] + EPS < graph['certificate_U']):
                raise ValueError('Graph certificate and strict gain disagree')
            evaluations.append((graph['routes'], graph['strict_U']))
        accepted = [event for event in row['tail_history'] if event['origin'] == row['mode']]
        if ((len(accepted) != int(graph['accepted'])) or (accepted and
             (accepted[0]['routes'], accepted[0]['U'], accepted[0]['global_elapsed_s']) !=
             (graph['routes'], graph['strict_U'], graph['elapsed_s']))):
            raise ValueError('An unaccepted or late graph entered the retained trajectory')
    equality = 0.
    for routes, score in evaluations:
        original = task.evaluate(routes, audit=True)
        equality = max(equality, abs(original['net_benefit_U'] - score))
        if not original['independently_audited'] or equality > EPS:
            raise ValueError('Original full-size strict price differs from a retained graph or pair state')
    return len(evaluations), equality


def describe(panel, output, job, smoke):
    case, size, cpu = job
    folder = output / case
    plan = core.read(folder / 'plan.json')
    if core.read(folder / 'complete.json') != dict(status='COMPLETE', endpoints=len(ARMS)) or plan['order'] != arm_order(case):
        raise ValueError('A registered full-order matched block is incomplete')
    arms, graph_parents, audits, error = {}, {}, 0, 0.
    for mode in ARMS:
        row = core.read(folder / f'{mode}.json')
        seconds, first, single = (4., 2., 3.) if smoke else (60., 45., 56.)
        if (row['case'], row['N'], row['seed'], row['logical_cpus'], row['mode'], row['seconds'],
            row['first_seconds'], row['single_cut_s']) != (case, size, SEED, [cpu], mode, seconds, first, single):
            raise ValueError('Original day, CPU, seed, phase cut or global horizon differs')
        general = audit_record(panel, row)
        checked, delta = check_stage(panel, row)
        audits += general['accepted_states'] + 3 + checked
        error = max(error, general['max_error_U'], delta)
        t, phase, suffix = row['seams'], row['phase_one'], row['suffix']
        g = t['graph'] or {}
        graph_parents[mode] = t['parent']['routes']
        arms[mode] = dict(U=row['U'], alns_U=row['handoff']['U'], single_U=row['single_terminal']['U'],
            pair_U=t['parent']['U'], graph_gain_U=t['graph_gain_U'], continued_gain_U=t['continued_gain_U'],
            graph_timely=g.get('timely'), graph_attempted=g.get('attempted'), graph_accepted=g.get('accepted'),
            graph_s=g.get('graph_s'), graph_variants=g.get('variants'), strict_graph_gain_U=g.get('strict_gain_U'),
            graph_paid_s=(g['elapsed_s']-t['pair_return_s']) if g else None,
            alns_return_s=phase['global_elapsed_s'], single_begin_s=suffix['started_global_s'], tail_begin_s=t['tail_begin_s'],
            pair_return_s=t['pair_return_s'], graph_ready_s=g.get('graph_ready_s'),
            graph_checked_s=g.get('elapsed_s') if 'routes' in g else None, continued_return_s=t['continued_return_s'],
            selected_s=row['selected_s'], returned_s=row['search_finished_s'], tail_calls=row['tail_calls'],
            late_tail_calls=row['late_tail_calls'])
    deltas = {arm: arms[TWO_LEVEL]['U']-arms[arm]['U'] for arm in CONTROLS}
    phases = ('alns_U', 'single_U', 'pair_U', 'graph_gain_U', 'continued_gain_U')
    return dict(case=case, N=size, cpu=cpu, country=development_entries()[case]['country'], arms=arms,
        end_deltas_U=deltas, stage_deltas_U={arm: {name: arms[TWO_LEVEL][name]-arms[arm][name] for name in phases}
                                           for arm in CONTROLS},
        same_graph_parent=graph_parents[ONE_LEVEL] == graph_parents[TWO_LEVEL], audits=audits,
        max_error_U=error, warm_s=plan['warm_s'])


def group(rows):
    differences = {}
    for mode in CONTROLS:
        gains = [row['end_deltas_U'][mode] for row in rows]
        differences[mode] = dict(mean_U=fmean(gains), wins=sum(x > EPS for x in gains),
                                 ties=sum(abs(x) <= EPS for x in gains), losses=sum(x < -EPS for x in gains))
    return dict(days=len(rows), deltas=differences,
                means_U={mode: fmean(row['arms'][mode]['U'] for row in rows) for mode in ARMS},
                both_wins=sum(min(row['end_deltas_U'].values()) > EPS for row in rows),
                same_graph_parent=sum(row['same_graph_parent'] for row in rows),
                timely={mode: sum(row['arms'][mode]['graph_timely'] is True for row in rows) for mode in MODES})


def run(args, jobs):
    psutil = core.psutil
    active = sorted({cpu for _, _, cpu in jobs})
    affinity = psutil.Process().cpu_affinity()
    loads = psutil.cpu_percent(.7, percpu=True)
    memory, disk = psutil.virtual_memory().available, shutil.disk_usage(args.output.parent).free
    # Same per-lane headroom convention as the R121 predecessor.
    if memory < (650 + 425 * (len(active)-1)) * 2**20 or disk < 500 * 2**20 or any(
        cpu not in affinity or max(loads[cpu-1], loads[cpu]) >= 85. for cpu in active
    ):
        raise RuntimeError('Current memory or allocated physical-core lanes do not admit this matched run')
    args.output.mkdir(parents=True, exist_ok=False)
    t = perf_counter()
    core.write(args.output / 'plan.json', dict(pid=os.getpid(), jobs=jobs, arms=ARMS, seed=SEED, smoke=args.smoke,
        registration=REGISTRATION.relative_to(ROOT).as_posix(), graph_slice_s=GRAPH_SLICE, loads=loads,
        available_memory_bytes=memory, disk_free_bytes=disk))

    def lane(cpu):
        with (args.output / f'cpu{cpu}.log').open('x', encoding='utf8') as stream:
            for case, _, assigned in jobs:
                if assigned != cpu:
                    continue
                command = [sys.executable, '-B', '-X', 'utf8', __file__, '--output', str(args.output),
                           '--cpus', *map(str, args.cpus), '--block', case]
                if args.smoke:
                    command.append('--smoke')
                code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
                (args.output / f'{case}.exit').write_text(f'{code}\n', encoding='utf8')
                if code:
                    break
        (args.output / f'cpu{cpu}.exit').write_text(f'{code}\n', encoding='utf8')
        if code:
            raise RuntimeError(f'Registered CPU{cpu} worker exit {code} at {case}')

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        list(pool.map(lane, active))
    panel = FullFreightPanel()
    rows = [describe(panel, args.output, job, args.smoke) for job in jobs]
    total = group(rows)
    countries = {c: group([row for row in rows if row['country'] == c]) for c in sorted({r['country'] for r in rows})}
    timely = all(total['timely'][mode] == len(rows) for mode in MODES)
    gate = (not args.smoke and timely and total['both_wins'] >= 3
            and all(g['mean_U'] >= 1.-EPS for g in total['deltas'].values())
            and all(v['mean_U'] >= -EPS for g in countries.values() for v in g['deltas'].values()))
    wall = perf_counter()-t
    summary = dict(status='PASS', smoke=args.smoke, gate=gate, endpoints=len(rows)*len(ARMS), total=total,
        by_country=countries, rows=rows, all_graphs_timely=timely, audits=sum(row['audits'] for row in rows),
        max_error_U=max(row['max_error_U'] for row in rows), wall_s=wall)
    core.write(args.output / 'summary.json', summary)
    core.write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=summary['endpoints'], wall_s=wall))
    print(gate, total, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--cpus', nargs='+', type=int, required=True)
    parser.add_argument('--smoke', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--block')
    mode.add_argument('--plan-only', action='store_true')
    args = parser.parse_args()
    if len(set(args.cpus)) != len(args.cpus) or not set(args.cpus) <= set(CPU_SLOTS) or (args.smoke and len(args.cpus) != 1):
        parser.error('Use distinct registered logical CPU lanes and only one lane in smoke')
    jobs = schedule(args.smoke, args.cpus)
    if args.plan_only:
        print(json.dumps(dict(seed=SEED, jobs=jobs, order={case: arm_order(case) for case, _, _ in jobs}), indent=2))
        return
    if args.output is None:
        parser.error('--output is required for an execution')
    args.output = args.output.resolve()
    if args.block is None:
        run(args, jobs)
    else:
        block(args.output, next(job for job in jobs if job[0] == args.block), args.smoke)


if __name__ == '__main__':
    main()
