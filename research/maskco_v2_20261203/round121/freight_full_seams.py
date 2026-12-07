"""Run the preregistered full 60-second comparison of screened route starts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from pathlib import Path
import shutil
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ('round113', 'round119', 'round120')]
from actual_graph import (FreightPanel, SIZE, actual_online, audit_record, call_tail, core, development_entries,
                          load_pinned_alns, np, proposals, run_arm)
from freight_paid import EPS, graph_order, screened_price

ARMS = ('pair', 'four', 'all_seams')
CONTROLS = ARMS[:-1]
GRAPH_MODES = ARMS[1:]
SEED = 72529
ARM_SEED = 72530
SLICE = .8
GRAPH = partial(graph_order, pricer=screened_price)


def tail_function(mode, telemetry):
    def tail(task, state, method, exact, start, deadline):
        cut = deadline if mode == 'pair' else deadline - SLICE
        parent, first, pair_calls, pair_late = call_tail(task, state, exact, start, cut, proposals)
        opened = perf_counter()
        telemetry.update(parent=parent, pair_calls=pair_calls, pair_late=pair_late, pair_return_s=opened-start,
                         graph=None, graph_gain_U=0., continued_gain_U=0., continued_calls=0, continued_late=0)
        if mode == 'pair':
            return parent, first, pair_calls, pair_late

        routes = tuple(map(tuple, parent['routes']))
        order, certificate, variants = GRAPH(task, routes, mode)
        built = perf_counter()
        graph = dict(certificate_U=certificate, variants=variants, graph_s=built-opened,
                     elapsed_s=built-start, latest_s=deadline-start, timely=False, accepted=False)
        telemetry['graph'] = graph
        incumbent, accepted, calls = parent, [], 0
        if built < deadline:
            candidate = exact(task, order)
            elapsed = perf_counter() - start
            gain = candidate['strict_U'] - parent['U']
            if gain + EPS < certificate:
                raise ValueError('Strict Split is below the paid screened graph certificate')
            timely = elapsed <= deadline-start
            graph.update(**candidate, strict_gain_U=gain, elapsed_s=elapsed, timely=timely, accepted=timely and gain > EPS)
            calls = 1
            if graph['accepted']:
                incumbent = dict(U=candidate['strict_U'], routes=candidate['routes'],
                                 global_elapsed_s=elapsed, origin=mode)
                accepted = [incumbent]
        best, continued, n, late = call_tail(task, incumbent, exact, start, deadline, proposals)
        telemetry.update(graph_gain_U=incumbent['U']-parent['U'], continued_gain_U=best['U']-incumbent['U'],
                         continued_calls=n, continued_late=late)
        return best, first + accepted + continued, pair_calls + calls + n, pair_late + int(calls and not graph['timely']) + late
    return tail


def check_telemetry(panel, row):
    task, _, _ = panel.task(row['case'], SIZE)
    trace = row['seams']
    cap = row['seconds'] if row['mode'] == 'pair' else row['seconds'] - SLICE
    parent, graph = trace['parent'], trace['graph']
    if (not row['single_terminal']['global_elapsed_s'] <= parent['global_elapsed_s'] <= cap + EPS
            or abs(row['U']-parent['U']-trace['graph_gain_U']-trace['continued_gain_U']) > EPS
            or (graph is None) != (row['mode'] == 'pair')):
        raise ValueError('Saved stage or strict gain accounting differs from the registered run')
    checks = [(parent['routes'], parent['U'])]
    if graph is not None:
        timely = 'routes' in graph and graph['elapsed_s'] <= graph['latest_s']
        if graph['timely'] != timely or graph['accepted'] != (timely and graph['strict_gain_U'] > EPS):
            raise ValueError('Saved graph timing and acceptance are inconsistent')
        if 'routes' in graph:
            checks.append((graph['routes'], graph['strict_U']))
    errors = []
    for routes, expected in checks:
        audited = task.evaluate(routes, audit=True)
        error = abs(audited['net_benefit_U'] - expected)
        if not audited['independently_audited'] or error > EPS:
            raise ValueError('Original strict model does not reproduce the saved stage')
        errors.append(error)
    return len(checks), max(errors)


def block(registration, output, case, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.SEED = core.staged.SEED = SEED
    panel = FreightPanel(registration)
    task, initial, audit = panel.task(case, SIZE)
    warm = perf_counter()
    load_pinned_alns()
    kernel = core.JitOptions(task)
    with core.operation_scope(task):
        kernel(task, ((2,),), 1)
        core.local_split_value(kernel.nodes, kernel.distances, kernel.params, np.array([1, 2], dtype=np.int32))
        next(proposals(task, initial, 'tail_economic'), None)
        for mode in GRAPH_MODES:
            GRAPH(task, initial, mode)
    warm_s = perf_counter() - warm
    seconds, first, single = (4., 2., 3.) if smoke else (60., 45., 56.)
    index = sorted(development_entries()).index(case)
    order = np.random.default_rng([ARM_SEED, index]).permutation(ARMS).tolist()
    folder = output / case
    folder.mkdir(parents=True, exist_ok=False)
    core.write(folder / 'plan.json', dict(case=case, cpu=cpu, seed=SEED, order=order, seconds=seconds,
        first=first, single_cut_s=single, graph_cut_s=seconds-SLICE, pid=os.getpid(), warm_s=warm_s))
    for mode in order:
        telemetry = {}
        with patch.object(actual_online, 'tail', tail_function(mode, telemetry)):
            row = run_arm(panel, (case, SIZE, cpu), 'alns45_bound_tail', initial, audit['net_benefit_U'],
                          seconds, first, single)
        row.update(mode=mode, seams=telemetry)
        check_telemetry(panel, row)
        core.write(folder / f'{mode}.json', row)
        graph = telemetry['graph']
        print(case, mode, round(row['U'], 6), None if graph is None else graph['timely'],
              round(telemetry['graph_gain_U'], 6), flush=True)
    core.write(folder / 'complete.json', dict(status='COMPLETE', endpoints=len(ARMS)))


def lane(args, cpu, cases):
    with (args.output / f'cpu{cpu}.log').open('x', encoding='utf-8') as log:
        for case in cases:
            command = [sys.executable, '-B', '-X', 'utf8', __file__, '--registration', str(args.registration),
                       '--output', str(args.output), '--block', case, str(cpu)]
            if args.smoke:
                command.append('--smoke')
            code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
            (args.output / f'{case}.exit').write_text(f'{code}\n', encoding='utf-8')
            if code:
                break
    (args.output / f'cpu{cpu}.exit').write_text(f'{code}\n', encoding='utf-8')
    if code:
        raise RuntimeError(f'CPU{cpu} failed at {case} with exit {code}')


def describe(panel, folder, case, cpu, seconds):
    if core.read(folder / 'complete.json') != dict(status='COMPLETE', endpoints=len(ARMS)):
        raise ValueError('An original day triplet is incomplete')
    arms = {a: core.read(folder / f'{a}.json') for a in ARMS}
    audits, max_error = 0, 0.
    for label, row in arms.items():
        if (row['case'], row['N'], row['seed'], row['logical_cpus'], row['mode'], row['seconds']) != (
                case, SIZE, SEED, [cpu], label, seconds):
            raise ValueError('A matched endpoint does not belong to the original day, clock and CPU')
        assessed = audit_record(panel, row)
        extra, error = check_telemetry(panel, row)
        audits += assessed['accepted_states'] + 3 + extra
        max_error = max(max_error, assessed['max_error_U'], error)
    primary = arms['all_seams']
    full = {a: primary['U']-arms[a]['U'] for a in CONTROLS}
    handoff = {a: primary['handoff']['U']-arms[a]['handoff']['U'] for a in CONTROLS}
    single = {a: primary['single_terminal']['U']-arms[a]['single_terminal']['U'] for a in CONTROLS}
    same_parent = primary['seams']['parent']['routes'] == arms['four']['seams']['parent']['routes']
    arm_stats = {}
    for a, row in arms.items():
        t = row['seams']
        graph = t['graph'] or {}
        arm_stats[a] = dict(U=row['U'], handoff_U=row['handoff']['U'], single_U=row['single_terminal']['U'],
            graph_parent_U=t['parent']['U'], graph_gain_U=t['graph_gain_U'], continued_gain_U=t['continued_gain_U'],
            total_tail_gain_U=row['tail_gain_U'], graph_s=graph.get('graph_s'), graph_timely=graph.get('timely'),
            graph_accepted=graph.get('accepted'), graph_paid_s=(graph['elapsed_s']-t['pair_return_s']) if graph else None,
            graph_variants=graph.get('variants'), pair_calls=t['pair_calls'], continued_calls=t['continued_calls'],
            excluded_calls=row['late_tail_calls'])
    return dict(case=case, country=development_entries()[case]['country'], full_delta_U=full, handoff_delta_U=handoff,
                single_delta_U=single, same_graph_parent=same_parent, arms=arm_stats, audits=audits,
                max_error_U=max_error, last_selected_s=max(r['selected_s'] for r in arms.values()),
                last_return_s=max(r['search_finished_s'] for r in arms.values()),
                warm_s=core.read(folder / 'plan.json')['warm_s'])


def group(rows):
    deltas = {}
    for key in ('full_delta_U', 'handoff_delta_U', 'single_delta_U'):
        deltas[key] = {a: fmean(r[key][a] for r in rows) for a in CONTROLS}
    full = {}
    for a in CONTROLS:
        col = [r['full_delta_U'][a] for r in rows]
        full[a] = dict(mean_U=deltas['full_delta_U'][a], wins=sum(d > EPS for d in col),
                       ties=sum(abs(d) <= EPS for d in col), losses=sum(d < -EPS for d in col))
    means = {a: {m: fmean(r['arms'][a][m] for r in rows)
                 for m in ('U', 'graph_gain_U', 'continued_gain_U', 'total_tail_gain_U')}
             for a in ARMS}
    for a in GRAPH_MODES:
        means[a].update(graph_timely=sum(r['arms'][a]['graph_timely'] for r in rows),
                        graph_accepted=sum(r['arms'][a]['graph_accepted'] for r in rows),
                        graph_proposal_ms=1e3 * fmean(r['arms'][a]['graph_s'] for r in rows),
                        graph_paid_ms=1e3 * fmean(r['arms'][a]['graph_paid_s'] for r in rows))
    return dict(days=len(rows), phases=means, full=full, stage_difference=deltas,
                graph_parent_delta_U=fmean(r['arms']['all_seams']['graph_parent_U']-r['arms']['four']['graph_parent_U'] for r in rows),
                both_wins=sum(min(r['full_delta_U'].values()) > EPS for r in rows),
                same_graph_parent=sum(r['same_graph_parent'] for r in rows))


def select_resources(smoke, output):
    process = core.psutil.Process()
    loads = core.psutil.cpu_percent(1.5, percpu=True)
    available = core.psutil.virtual_memory().available
    cpus = process.cpu_affinity()
    disk = shutil.disk_usage(output.parent).free
    plans = ((3,),) if smoke else ((1, 3, 5), (3, 5))
    for cores in plans:
        if (available >= (650 + 425 * (len(cores)-1)) * 2**20 and disk > 500 * 2**20
                and all(c in cpus and loads[c] < 85 for c in cores)):
            return cores, dict(cores=cores, loads={c: loads[c] for c in cores}, available_memory_bytes=available,
                               disk_free_bytes=disk)
    raise RuntimeError('Designated same-core timing lanes do not have live resources')


def run(args):
    cases = sorted(development_entries())
    cores, resources = select_resources(args.smoke, args.output)
    if args.smoke:
        cases = cases[:1]
    jobs = [(case, cores[i % len(cores)]) for i, case in enumerate(cases)]
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    core.write(args.output / 'plan.json', dict(pid=os.getpid(), seed=SEED, arm_seed=ARM_SEED, smoke=args.smoke,
        jobs=jobs, arms=ARMS, graph_slice_s=SLICE, resources=resources, registration=str(args.registration)))
    with ThreadPoolExecutor(max_workers=len(cores)) as pool:
        futures = [pool.submit(lane, args, cpu, [c for c, k in jobs if k == cpu]) for cpu in cores]
        for future in futures:
            future.result()
    panel = FreightPanel(args.registration)
    rows = [describe(panel, args.output / case, case, cpu, 4. if args.smoke else 60.) for case, cpu in jobs]
    total = group(rows)
    by_country = {c: group([r for r in rows if r['country'] == c]) for c in sorted({r['country'] for r in rows})}
    all_timely = all(total['phases'][a]['graph_timely'] == len(rows) for a in GRAPH_MODES)
    gate = (not args.smoke and all_timely and total['both_wins'] >= 3
            and min(v['mean_U'] for v in total['full'].values()) >= 1.-EPS
            and all(min(v['mean_U'] for v in g['full'].values()) >= -EPS for g in by_country.values()))
    wall_s = perf_counter() - start
    summary = dict(status='COMPLETE', smoke=args.smoke, gate=gate, all_graphs_timely=all_timely,
                   endpoints=len(rows) * len(ARMS), audits=sum(r['audits'] for r in rows), by_country=by_country,
                   total=total, rows=rows, wall_s=wall_s, warm_s=sum(r['warm_s'] for r in rows),
                   maximum_audit_error_U=max(r['max_error_U'] for r in rows),
                   latest_selected_s=max(r['last_selected_s'] for r in rows),
                   latest_return_s=max(r['last_return_s'] for r in rows))
    core.write(args.output / 'summary.json', summary)
    core.write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=summary['endpoints'], wall_s=wall_s))
    print(gate, total, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registration', type=Path, default=ROOT / 'round70/admission01')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--block', nargs=2)
    args = parser.parse_args()
    if args.block:
        block(args.registration, args.output, args.block[0], int(args.block[1]), args.smoke)
    else:
        run(args)
