"""Measure one paid joint orientation at natural pair-tail exhaustion on freight200."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / folder) for folder in ('round73', 'round109', 'round68')]
from freight_full import EPS, FreightPanel, SIZE, audit_record, core, development_entries, load_pinned_alns, np, proposals, run_arm
from oriented_matching import joint_order, pack
from match_continue import direct_candidate
from actual_cycles import call_tail
import actual_online

ARMS = ('pair', 'graph')
CORES = (3, 5)
SEED = 72320
ARM_SEED = 72520
GRAPH_MIN_LEFT = .15


def tail_runner(mode, telemetry):
    def tail(task, parent, method, exact, started, deadline):
        core_best, core_history, pair_calls, pair_late = call_tail(
            task, parent, exact, started, deadline, proposals)
        ended = perf_counter()
        remaining = deadline - ended
        telemetry.update(first_terminal=core_best, pair_calls=pair_calls, pair_late=pair_late,
                         pair_return_s=ended-started, spare_s=max(remaining, 0.),
                         exposed=remaining >= GRAPH_MIN_LEFT, graph=None,
                         graph_gain_U=0., continued_gain_U=0., continued_calls=0, continued_late=0)
        if mode == 'pair' or not telemetry['exposed']:
            return core_best, core_history, pair_calls, pair_late

        routes = tuple(map(tuple, core_best['routes']))
        graph_start = perf_counter()
        order, bound, _, _, active, pairs = joint_order(pack(task, routes), len(routes))
        proposal_s = perf_counter() - graph_start
        blocks = routes + tuple(route[::-1] for route in routes)
        result = direct_candidate(task, blocks, order, bound, exact, core_best['U'])
        elapsed = perf_counter() - started
        timely = elapsed <= deadline-started
        accepted = timely and result['strict_U'] > core_best['U'] + EPS
        telemetry['graph'] = dict(**result, graph_proposal_s=proposal_s,
                                  graph_paid_s=elapsed-(graph_start-started), elapsed_s=elapsed,
                                  timely=timely, accepted=accepted, active_edges=active, matching_pairs=pairs)
        if not accepted:
            return core_best, core_history, pair_calls + 1, pair_late + int(not timely)

        improved = dict(U=result['strict_U'], routes=result['routes'], global_elapsed_s=elapsed,
                        origin='joint_orientation')
        best, trace, calls, late = call_tail(task, improved, exact, started, deadline, proposals)
        telemetry.update(graph_gain_U=improved['U']-core_best['U'], continued_gain_U=best['U']-improved['U'],
                         continued_calls=calls, continued_late=late)
        return best, core_history + [improved] + trace, pair_calls + 1 + calls, pair_late + late
    return tail


def check_telemetry(panel, row):
    task, _, _ = panel.task(row['case'], SIZE)
    data = row['tail_telemetry']
    core_best = data['first_terminal']
    expected = core_best['U'] + data['graph_gain_U'] + data['continued_gain_U']
    if (not row['single_terminal']['global_elapsed_s'] <= core_best['global_elapsed_s'] <= row['seconds']
            or abs(row['U']-expected) > EPS or data['exposed'] != (data['spare_s'] >= GRAPH_MIN_LEFT)):
        raise ValueError('First tail stage or gain accounting is inconsistent')
    observations = [(core_best['routes'], core_best['U'])]
    graph = data['graph']
    if (graph is not None) != (row['mode'] == 'graph' and data['exposed']):
        raise ValueError('Graph attempt differs from the registered timing rule')
    if graph is not None:
        observations.append((graph['routes'], graph['strict_U']))
        if (graph['accepted']
                != (graph['elapsed_s'] <= row['seconds'] and graph['strict_gain_U'] > EPS)):
            raise ValueError('Graph acceptance disagrees with actual cutoff or strict gain')
    max_error = 0.
    for routes, value in observations:
        audit = task.evaluate(routes, audit=True)
        error = abs(audit['net_benefit_U']-value)
        if not audit['independently_audited'] or error > EPS:
            raise ValueError('Original freight data disagree with a retained graph or pair decision')
        max_error = max(max_error, error)
    return len(observations), max_error


def warm_up(task, initial):
    start = perf_counter()
    load_pinned_alns()
    kernel = core.JitOptions(task)
    with core.operation_scope(task):
        kernel(task, ((2,),), 1)
        core.local_split_value(kernel.nodes, kernel.distances, kernel.params, np.array([1, 2], dtype=np.int32))
        next(proposals(task, initial, 'tail_economic'), None)
        joint_order(pack(task, initial), len(initial))
    return perf_counter() - start


def verify_graph_branch(registration, output):
    from match_continue import new_exact

    old = core.read(ROOT / 'round109/strict01/VRPPDL_vrppdl_be_fr_2_f_p100_72319.json')
    source = core.read(ROOT / old['donor'])
    task, _, _ = FreightPanel(registration).task(old['case'], SIZE)
    parent = dict(U=source['U'], routes=tuple(map(tuple, source['routes'])), global_elapsed_s=0.)
    with core.operation_scope(task):
        joint_order(pack(task, parent['routes']), len(parent['routes']))
    invoked = 0

    def exhausted_then_continue(task, state, exact, started, deadline, frontier):
        nonlocal invoked
        invoked += 1
        return state, [], 0, 0

    with core.operation_scope(task), patch.object(sys.modules[__name__], 'call_tail', exhausted_then_continue):
        started = perf_counter()
        telemetry = {}
        best, history, calls, late = tail_runner('graph', telemetry)(task, parent, 'tail_economic', new_exact(),
                                                                    started, started+2.)
    observed = task.evaluate(best['routes'], audit=True)
    if (invoked != 2 or len(history) != 1 or calls != 1 or late != 0 or not observed['independently_audited']
            or abs(observed['net_benefit_U']-best['U']) > EPS
            or abs(telemetry['graph_gain_U']-old['outcomes']['joint']['gain_U']) > EPS):
        raise ValueError('Functional graph acceptance did not reproduce the known strict orientation')
    core.write(output, dict(status='PASS', checks=['graph_after_exhaustion', 'strict_acceptance', 'restart_after_gain'],
                            original_gain_U=old['outcomes']['joint']['gain_U'], observed_gain_U=telemetry['graph_gain_U']))


def block(registration, root, case, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    core.SEED = core.staged.SEED = SEED
    panel = FreightPanel(registration)
    task, initial, audit = panel.task(case, SIZE)
    warm_s = warm_up(task, initial)
    seconds, first, cut = (4., 2., 3.) if smoke else (60., 45., 56.)
    index = sorted(development_entries()).index(case)
    order = np.random.default_rng([ARM_SEED, index]).permutation(ARMS).tolist()
    output = root / case
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(case=case, cpu=cpu, seed=SEED, order=order, seconds=seconds,
                                          first=first, cut=cut, pid=os.getpid(), warm_s=warm_s))
    for mode in order:
        telemetry = {}
        with patch.object(actual_online, 'tail', tail_runner(mode, telemetry)):
            row = run_arm(panel, (case, SIZE, cpu), 'alns45_bound_tail', initial, audit['net_benefit_U'],
                          seconds, first, cut)
        row.update(mode=mode, tail_telemetry=telemetry)
        check_telemetry(panel, row)
        core.write(output / f'{mode}.json', row)
        print(case, mode, round(row['U'], 6), 'exposed', telemetry['exposed'],
              'graph', round(telemetry['graph_gain_U'], 6), flush=True)
    core.write(output / 'complete.json', dict(status='COMPLETE', endpoints=2))


def worker(registration, output, cpu, jobs, smoke):
    with (output / f'cpu{cpu}.log').open('x', encoding='utf-8') as log:
        for case in jobs:
            command = [sys.executable, '-B', '-X', 'utf8', __file__, '--registration', str(registration),
                       '--output', str(output), '--block', case, str(cpu)]
            if smoke:
                command.append('--smoke')
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
            (output / f'{case}.exit').write_text(f'{status}\n', encoding='utf-8')
            if status:
                break
    (output / f'cpu{cpu}.exit').write_text(f'{status}\n', encoding='utf-8')
    if status:
        raise RuntimeError(f'Lane {cpu} exited {status} at {case}')


def describe(panel, folder, case, cpu, seconds):
    if core.read(folder / 'complete.json') != dict(status='COMPLETE', endpoints=2):
        raise ValueError('Unfinished day pair')
    arms = {name: core.read(folder / f'{name}.json') for name in ARMS}
    audits, max_error = 0, 0.
    for name, row in arms.items():
        if (row['case'], row['N'], row['mode'], row['seed'], row['logical_cpus'], row['seconds']) != (
                case, SIZE, name, SEED, [cpu], seconds):
            raise ValueError('Saved endpoint differs from the matched full clock and seed')
        path_check = audit_record(panel, row)
        extra, local_error = check_telemetry(panel, row)
        audits += path_check['accepted_states'] + 3 + extra
        max_error = max(max_error, path_check['max_error_U'], local_error)
    pair, graph = (arms[name] for name in ARMS)
    p, g = (r['tail_telemetry'] for r in (pair, graph))
    return dict(case=case, country=development_entries()[case]['country'],
                U={name: r['U'] for name, r in arms.items()}, delta_U=graph['U']-pair['U'],
                handoff_delta_U=graph['handoff']['U']-pair['handoff']['U'],
                single_delta_U=graph['single_terminal']['U']-pair['single_terminal']['U'],
                first_pair_delta_U=g['first_terminal']['U']-p['first_terminal']['U'],
                same_graph_parent=g['first_terminal']['routes'] == p['first_terminal']['routes'],
                graph_gain_U=g['graph_gain_U'], continued_gain_U=g['continued_gain_U'],
                pair_exposed=p['exposed'], graph_exposed=g['exposed'], graph_paid_s=(g['graph'] or {}).get('graph_paid_s'),
                graph_timely=(g['graph'] or {}).get('timely'), graph_matching_pairs=(g['graph'] or {}).get('matching_pairs'),
                pair_calls={name: r['tail_telemetry']['pair_calls'] for name, r in arms.items()},
                continued_calls=g['continued_calls'], audits=audits, max_error_U=max_error,
                latest_selected_s=max(r['selected_s'] for r in arms.values()),
                latest_return_s=max(r['search_finished_s'] for r in arms.values()))


def group_summary(group):
    metrics = ('delta_U', 'handoff_delta_U', 'single_delta_U', 'first_pair_delta_U', 'graph_gain_U', 'continued_gain_U')
    return dict(days=len(group), means={m: fmean(r[m] for r in group) for m in metrics},
                full_wins=sum(r['delta_U'] > EPS for r in group), full_losses=sum(r['delta_U'] < -EPS for r in group),
                graph_wins=sum(r['graph_gain_U'] > EPS for r in group),
                pair_exposed=sum(r['pair_exposed'] for r in group), graph_exposed=sum(r['graph_exposed'] for r in group),
                same_graph_parent=sum(r['same_graph_parent'] for r in group))


def resources(cores):
    psutil = core.psutil
    loads = psutil.cpu_percent(1.5, percpu=True)
    memory = psutil.virtual_memory().available
    allowed = psutil.Process().cpu_affinity()
    minimum = (1100 if len(cores) == 2 else 700) * 2**20
    if memory < minimum or any(cpu not in allowed or loads[cpu] >= 85 for cpu in cores):
        raise RuntimeError('The designated local timing lanes do not currently have the required resources')
    return dict(cores=cores, loads={c: loads[c] for c in cores}, available_memory_bytes=memory)


def run(args):
    cores = CORES[:1] if args.smoke else CORES
    cases = sorted(development_entries())
    if args.smoke:
        cases = cases[:1]
    jobs = [(case, cores[i % len(cores)]) for i, case in enumerate(cases)]
    admission = resources(cores)
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    core.write(args.output / 'plan.json', dict(pid=os.getpid(), seed=SEED, smoke=args.smoke, jobs=jobs,
                                              resources=admission, arms=ARMS, graph_min_spare_s=GRAPH_MIN_LEFT))
    with ThreadPoolExecutor(max_workers=len(cores)) as pool:
        pending = [pool.submit(worker, args.registration, args.output, cpu, [c for c, k in jobs if k == cpu], args.smoke)
                   for cpu in cores]
        for p in pending:
            p.result()
    panel = FreightPanel(args.registration)
    rows = [describe(panel, args.output / case, case, cpu, 4. if args.smoke else 60.) for case, cpu in jobs]
    groups = {'all': group_summary(rows)}
    for country in sorted({r['country'] for r in rows}):
        groups[country] = group_summary([r for r in rows if r['country'] == country])
    combined = groups['all']
    gate = (not args.smoke and combined['means']['delta_U'] >= 1. and combined['full_wins'] >= 3
            and all(groups[c]['means']['delta_U'] >= -EPS for c in ('BE', 'NL')))
    mechanism = (not args.smoke and combined['graph_wins'] >= 3
                 and all(groups[c]['graph_wins'] > 0 for c in ('BE', 'NL')))
    summary = dict(status='COMPLETE', smoke=args.smoke, endpoints=2*len(rows), full_gate=gate,
                   mechanism_gate=mechanism, groups=groups, rows=rows, independent_audits=sum(r['audits'] for r in rows),
                   wall_s=perf_counter()-started, latest_selected_s=max(r['latest_selected_s'] for r in rows),
                   latest_return_s=max(r['latest_return_s'] for r in rows),
                   max_audit_error_U=max(r['max_error_U'] for r in rows))
    core.write(args.output / 'summary.json', summary)
    core.write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=summary['endpoints'], wall_s=summary['wall_s']))
    print(groups, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registration', type=Path, default=ROOT / 'round70/admission01')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--block', nargs=2)
    parser.add_argument('--verify-graph', action='store_true')
    args = parser.parse_args()
    if args.verify_graph:
        core.psutil.Process().cpu_affinity([CORES[0]])
        verify_graph_branch(args.registration, args.output)
    elif args.block:
        block(args.registration, args.output, args.block[0], int(args.block[1]), args.smoke)
    else:
        run(args)
