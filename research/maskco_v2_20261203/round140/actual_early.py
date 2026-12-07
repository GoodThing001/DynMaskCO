"""Compare one paid early two-level graph against the continuous and restart controls."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / folder) for folder in ('round122', 'round127')]
import full_screened as full
from paid_hierarchy import construct

CONTROLS = ('continuous', 'restart')
CANDIDATE = 'early_graph'
ARMS = (*CONTROLS, CANDIDATE)
SEED = 72707
ARM_ORDER_SEED = 72708
LATE_MODE = 'cyclic_second'
EPS = full.EPS


def checkpoint(event):
    return dict(routes=event['routes'], U=event['score']['net_benefit_U'], global_elapsed_s=event['global_elapsed_s'])


def require_valid(result, cap):
    if (result.get('failure') or not result['history'] or not result['selected_incumbent_in_budget']
            or not 0. <= result['history'][-1]['global_elapsed_s'] <= cap or not result['iterations']):
        raise ValueError('An actual ALNS phase did not preserve a timely incumbent and execute iterations')


def same_routes(left, right):
    return tuple(map(tuple, left)) == tuple(map(tuple, right))


def phase_telemetry(row):
    return {label: row[label] for label in ('iterations', 'status', 'global_elapsed_s', 'global_clock_offset_s',
                                           'timing', 'jit_insertion_calls', 'jit_route_requests')}


def graph_attempt(task, parent, exact, start, deadline):
    opened = perf_counter()
    giant, bound, variants = construct(task, tuple(map(tuple, parent['routes'])), LATE_MODE)
    built = perf_counter()
    graph = dict(started_s=opened-start, built_s=built-start, graph_s=built-opened, certificate_U=bound,
                 variants=variants, timely=False, accepted=False)
    if built >= deadline:
        return graph, None
    priced = exact(task, giant)
    gain = priced['strict_U'] - parent['U']
    if gain + EPS < bound:
        raise ValueError('The paid exact early Split violates its two-level certificate')
    # Keep the original SearchClock event score for the independently audited history.
    score = task.evaluate(priced['routes'], audit=True)
    accepted_time = datetime.now(timezone.utc).isoformat()
    done = perf_counter()
    if not score['independently_audited'] or abs(score['net_benefit_U']-priced['strict_U']) > EPS:
        raise ValueError('The strictly recomputed early graph value differs')
    timely = done <= deadline
    graph.update(strict_gain_U=gain, strict_U=priced['strict_U'], routes=priced['routes'], evaluated_s=done-start,
                 audit_error_U=priced['audit_error_U'], timely=timely, accepted=timely and gain > EPS)
    if not graph['accepted']:
        return graph, None
    event = dict(routes=[list(route) for route in priced['routes']], score=score, global_elapsed_s=done-start,
                 elapsed_s=done-start, iteration=None, completed_at_utc=accepted_time, origin=CANDIDATE)
    return graph, event


def early_prefix(mode, switch, telemetry):
    original = full.core.staged.alns_phase

    def phase(task, initial, insertion, configured, deadline, started):
        cap = deadline-started
        if mode == 'continuous':
            result = original(task, initial, insertion, configured, deadline, started)
            require_valid(result, cap)
            parent = checkpoint([s for s in result['history'] if s['global_elapsed_s'] <= switch][-1])
            telemetry.update(switch_s=switch, before_graph=parent, started_from=parent, graph=None,
                             graph_gain_U=0., upstream_gain_U=result['history'][-1]['score']['net_benefit_U']-parent['U'],
                             after_switch_mode='continuous', first_alns=phase_telemetry(result), restart_alns=None)
            return result

        first = original(task, initial, insertion, configured, started+switch, started)
        require_valid(first, switch)
        incumbent_event = first['history'][-1]
        parent = checkpoint(incumbent_event)
        graph, added = None, None
        if mode == CANDIDATE:
            with full.core.operation_scope(task):
                graph, added = graph_attempt(task, parent, full.actual_online.new_exact(), started, deadline)
            if added is not None:
                incumbent_event = added
        incumbent = checkpoint(incumbent_event)
        restart = original(task, tuple(map(tuple, incumbent['routes'])), insertion, configured, deadline, started)
        require_valid(restart, cap)
        initialization = checkpoint(restart['history'][0])
        if (restart['history'][0]['iteration'] != 0 or not same_routes(initialization['routes'], incumbent['routes'])
                or abs(initialization['U']-incumbent['U']) > EPS
                or initialization['global_elapsed_s'] < incumbent['global_elapsed_s']):
            raise ValueError('ALNS did not restart from its accepted exact incumbent')
        end = checkpoint(restart['history'][-1])
        history = first['history'] + ([added] if added is not None else []) + restart['history'][1:]
        events = {}
        for t in (1, 10, 60):
            eligible = [row for row in history if row['global_elapsed_s'] <= t]
            events[str(t)] = dict(status='NOT_REQUESTED' if t > cap else ('VALID' if eligible else 'NO_VALID_INCUMBENT'),
                                 incumbent=eligible[-1] if eligible and t <= cap else None)
        telemetry.update(switch_s=switch, before_graph=parent, started_from=incumbent,
                         graph=graph, graph_gain_U=incumbent['U']-parent['U'],
                         upstream_gain_U=end['U']-incumbent['U'], after_switch_mode='restart',
                         first_alns=phase_telemetry(first), restart_alns=phase_telemetry(restart),
                         restart_initialized=initialization)
        combined_timing = dict(restart['timing'], budget_s=cap, first=first['timing'], restart=restart['timing'],
                               initialization_s=first['timing']['initialization_s'],
                               rejected_late_candidates=first['timing']['rejected_late_candidates']
                               +restart['timing']['rejected_late_candidates'])
        finished = perf_counter()-started
        combined_timing['total_measured_s'] = finished
        combined_timing['search_finished_s'] = restart['global_clock_offset_s']+restart['timing']['search_finished_s']
        combined_timing['search_overrun_s'] = max(0., combined_timing['search_finished_s']-cap)
        return dict(restart, history=history, initial=first['initial'], anytime=events,
                    timing=combined_timing, iterations=first['iterations']+restart['iterations'],
                    jit_insertion_calls=first['jit_insertion_calls']+restart['jit_insertion_calls'],
                    jit_route_requests=first['jit_route_requests']+restart['jit_route_requests'],
                    one_time_library_loading_s=first['one_time_library_loading_s']+restart['one_time_library_loading_s'],
                    elapsed_s=finished, global_elapsed_s=finished, global_clock_offset_s=first['global_clock_offset_s'],
                    end_to_end_including_library_loading_s=finished)
    return phase


def warm_up(task, initial):
    opening = perf_counter()
    full.load_pinned_alns()
    with full.core.operation_scope(task):
        options = full.core.JitOptions(task)
        options(task, ((2,),), 1)
        full.core.local_split_value(options.nodes, options.distances, options.params, full.np.asarray([1, 2], dtype=full.np.int32))
        for factory in (full.proposals, full.cycles):
            next(factory(task, initial, 'tail_economic'), None)
        proposal, _, _ = construct(task, initial, LATE_MODE)
        full.actual_online.new_exact()(task, proposal)
    return perf_counter()-opening


def block(output, source, case, cpu, smoke, warm):
    panel = full.panel_for(source)
    task, initial, audit = panel.task(case, 500)
    warm_s = warm_up(task, initial) if warm else 0.
    total, switch, alns_end, single_end, pair_end, span = (
        (4., 1., 2.4, 2.9, 3.2, .35) if smoke else (60., 10., 45., 56., 58., .8))
    i = [(s, c) for s, c, _ in full.reference_jobs(False)].index((source, case))
    order = full.np.random.default_rng([ARM_ORDER_SEED, i]).permutation(ARMS).tolist()
    folder = output / f'{source}_{case}'
    folder.mkdir(parents=True, exist_ok=False)
    full.core.write(folder / 'plan.json', dict(source=source, case=case, cpu=cpu, seed=SEED, order=order, warm_s=warm_s,
                    total=total, switch=switch, alns_end=alns_end, single_end=single_end, pair_end=pair_end, span=span))
    for mode in order:
        early, late = {}, {}
        with (patch.object(full.core.staged, 'alns_phase', early_prefix(mode, switch, early)),
              patch.object(full, 'SCREENED', construct),
              patch.object(full.actual_online, 'tail', full.fitted_tail(LATE_MODE, span, pair_end, late))):
            row = full.run_arm(panel, (case, 500, cpu), 'alns45_bound_tail', initial, audit['net_benefit_U'],
                               total, alns_end, single_end)
        row.update(mode=mode, source=source, early=early, late=late)
        full.core.write(folder / f'{mode}.json', row)
        print(source, case, mode, round(row['U'], 6), round(early['graph_gain_U'], 6), flush=True)
    full.core.write(folder / 'complete.json', dict(status='COMPLETE', endpoints=len(ARMS)))


def arm_receipt(panel, row):
    audit = full.actual_online.audit_record(panel, row)
    early = row['early']
    before, incumbent = (early[k] for k in ('before_graph', 'started_from'))
    graph = early['graph']
    if (not 0. <= before['global_elapsed_s'] <= early['switch_s']
            or abs(row['handoff']['U']-incumbent['U']-early['upstream_gain_U']) > EPS
            or abs(incumbent['U']-before['U']-early['graph_gain_U']) > EPS
            or (graph is not None) != (row['mode'] == CANDIDATE)):
        raise ValueError('The saved early decomposition is inconsistent')
    extra = 0
    maximum = audit['max_error_U']
    if graph is not None and 'routes' in graph:
        task, _, _ = panel.task(row['case'], row['N'])
        scored = task.evaluate(graph['routes'], audit=True)
        error = abs(scored['net_benefit_U']-graph['strict_U'])
        expected = graph['evaluated_s'] <= row['first_seconds']
        if (not scored['independently_audited'] or error > EPS or graph['timely'] != expected
                or graph['accepted'] != (expected and graph['strict_gain_U'] > EPS)):
            raise ValueError('Saved early graph candidate differs from the original audit or clock')
        extra = 1
        maximum = max(maximum, error)
    stats = dict(U=row['U'], prefix_U=before['U'], start_U=incumbent['U'], direct_graph_U=early['graph_gain_U'],
                 upstream_gain_U=early['upstream_gain_U'], handoff_U=row['handoff']['U'],
                 later_gain_U=row['U']-row['handoff']['U'], first_selected_s=before['global_elapsed_s'],
                 restart_start_s=(early['restart_initialized']['global_elapsed_s'] if early['restart_alns'] is not None else None),
                 graph_paid_s=(graph['evaluated_s']-graph['started_s'] if graph and graph['timely'] else None),
                 graph_timely=(graph['timely'] if graph else None), last_selected_s=row['selected_s'],
                 last_return_s=row['search_finished_s'], tail_late=row['late_tail_calls'])
    return stats, audit['accepted_states']+3+extra, maximum


def describe(output, source, case, cpu, seconds):
    folder = output / f'{source}_{case}'
    if full.core.read(folder / 'complete.json') != dict(status='COMPLETE', endpoints=len(ARMS)):
        raise ValueError('One matched block does not have all three receipts')
    panel = full.panel_for(source)
    rows = {a: full.core.read(folder / f'{a}.json') for a in ARMS}
    receipts, audits, maximum = {}, 0, 0.
    for arm, row in rows.items():
        if (row['source'], row['case'], row['N'], row['logical_cpus'], row['seed'], row['mode'], row['seconds']) != (
                source, case, 500, [cpu], SEED, arm, seconds):
            raise ValueError('Endpoint outside the registered same-core panel')
        receipts[arm], count, error = arm_receipt(panel, row)
        audits += count
        maximum = max(maximum, error)
    upper = receipts[CANDIDATE]
    differences = {a: {k: upper[k]-receipts[a][k] for k in (
        'U', 'prefix_U', 'start_U', 'upstream_gain_U', 'handoff_U', 'later_gain_U')} for a in CONTROLS}
    same = {a: same_routes(rows[CANDIDATE]['early']['before_graph']['routes'], rows[a]['early']['before_graph']['routes'])
            for a in CONTROLS}
    return dict(source=source, case=case, cpu=cpu, arms=receipts, differences_U=differences, same_prefix=same, audits=audits,
                max_error_U=maximum, warm_s=full.core.read(folder / 'plan.json')['warm_s'])


def aggregate(rows):
    controls = {}
    for arm in CONTROLS:
        means = {k: fmean(r['differences_U'][arm][k] for r in rows) for k in rows[0]['differences_U'][arm]}
        values = [r['differences_U'][arm]['U'] for r in rows]
        same = [r for r in rows if r['same_prefix'][arm]]
        controls[arm] = dict(means_U=means, wins=sum(x > EPS for x in values), ties=sum(abs(x) <= EPS for x in values),
                             losses=sum(x < -EPS for x in values), same_prefix=len(same),
                             same_prefix_full_delta_U=fmean(r['differences_U'][arm]['U'] for r in same) if same else None)
    graph = [r['arms'][CANDIDATE] for r in rows]
    paid = [r['graph_paid_s'] for r in graph if r['graph_paid_s'] is not None]
    return dict(mothers=len(rows), controls=controls, both_wins=sum(min(
                    r['differences_U'][a]['U'] for a in CONTROLS) > EPS for r in rows),
                direct_graph_U=fmean(r['direct_graph_U'] for r in graph), timely_graphs=sum(r['graph_timely'] for r in graph),
                graph_mean_paid_s=fmean(paid) if paid else None)


def run(args):
    cpus = tuple(args.cpus)
    if len(set(cpus)) != len(cpus) or any(c not in full.SLOTS for c in cpus) or (args.smoke and len(cpus) != 1):
        raise ValueError('Declare distinct registered logical CPUs and one CPU for smoke')
    jobs = full.schedule(args.smoke, cpus)
    active = sorted({cpu for _, _, cpu in jobs})
    if args.lane is not None:
        if args.lane not in active:
            raise ValueError('Worker lane is outside the declared plan')
        full.core.psutil.Process().cpu_affinity([args.lane])
        full.core.SEED = full.core.staged.SEED = SEED
        for i, (source, case, cpu) in enumerate(j for j in jobs if j[2] == args.lane):
            block(args.output, source, case, cpu, args.smoke, i == 0)
        return

    entry = full.core.read(ROOT / 'round138/paid01/summary.json')
    if entry['status'] != 'COMPLETE' or not entry['gate']:
        raise ValueError('The registered true-prefix experiment did not pass entry')
    psutil = full.core.psutil
    loads = psutil.cpu_percent(.7, percpu=True)
    memory = psutil.virtual_memory().available
    affinity = psutil.Process().cpu_affinity()
    if memory < 1500*2**20 or any(cpu not in affinity or max(loads[cpu-1], loads[cpu]) >= 75. for cpu in active):
        raise RuntimeError('Live resource checks do not admit the selected lanes')
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    full.core.write(args.output / 'plan.json', dict(pid=os.getpid(), jobs=jobs, cpus=cpus, arms=ARMS, seed=SEED,
                    order_seed=ARM_ORDER_SEED, loads=loads, available_memory_bytes=memory, smoke=args.smoke))

    def launch(cpu):
        command = [sys.executable, '-B', '-X', 'utf8', __file__, '--output', str(args.output),
                   '--cpus', *map(str, cpus), '--lane', str(cpu)]
        if args.smoke:
            command.append('--smoke')
        with (args.output / f'cpu{cpu}.log').open('x', encoding='utf-8') as logfile:
            code = subprocess.run(command, stdout=logfile, stderr=subprocess.STDOUT).returncode
        (args.output / f'cpu{cpu}.exit').write_text(f'{code}\n', encoding='utf-8')
        if code:
            raise RuntimeError(f'Lane CPU{cpu} exited {code}')

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        list(pool.map(launch, active))
    rows = [describe(args.output, source, case, cpu, 4. if args.smoke else 60.) for source, case, cpu in jobs]
    sources = {s: aggregate([r for r in rows if r['source'] == s]) for s in ('GH', 'XTW')}
    gate = (not args.smoke and all(r['both_wins'] >= 2
            and all(c['means_U']['U'] > EPS for c in r['controls'].values()) for r in sources.values()))
    arms = [a for row in rows for a in row['arms'].values()]
    wall_s = perf_counter()-start
    result = dict(status='PASS', gate=gate, smoke=args.smoke, endpoints=len(arms), sources=sources, rows=rows,
                  audits=sum(r['audits'] for r in rows), max_error_U=max(r['max_error_U'] for r in rows), wall_s=wall_s,
                  warm_s=sum(r['warm_s'] for r in rows), latest_selected_s=max(r['last_selected_s'] for r in arms),
                  latest_return_s=max(r['last_return_s'] for r in arms), late_tail_calls=sum(r['tail_late'] for r in arms))
    full.core.write(args.output / 'summary.json', result)
    full.core.write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=len(arms), wall_s=wall_s))
    print(gate, sources, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cpus', nargs='+', required=True, type=int)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--lane', type=int)
    run(parser.parse_args())
