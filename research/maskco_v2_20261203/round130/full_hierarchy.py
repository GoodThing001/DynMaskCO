"""Run the locked 500-customer full-budget single- and two-level ablation."""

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
sys.path[:0] = [str(ROOT / folder) for folder in ('round122', 'round127')]
import full_screened as full
from paid_hierarchy import MODES, construct

SEED = 72541
BASELINE, CANDIDATE = MODES


def history_parent(row, stage_time):
    eligible = [state for state in row['tail_history'] if state['global_elapsed_s'] <= stage_time]
    return eligible[-1] if eligible else row['single_terminal']


def describe(output, source, case, cpu, seconds):
    folder = output / f'{source}_{case}'
    if full.core.read(folder / 'complete.json') != dict(status='COMPLETE', endpoints=len(MODES)):
        raise ValueError('A registered matched block is incomplete')
    panel = full.panel_for(source)
    arms = {a: full.core.read(folder / f'{a}.json') for a in MODES}
    audits, max_error = 0, 0.
    results, graph_states = {}, {}
    for mode, row in arms.items():
        identity = (row['source'], row['case'], row['N'], row['logical_cpus'], row['seed'], row['mode'], row['seconds'])
        if identity != (source, case, 500, [cpu], SEED, mode, seconds):
            raise ValueError('A full endpoint differs from the locked matched block')
        audited = full.actual_online.audit_record(panel, row)
        telemetry = row['graph_telemetry']
        parent = history_parent(row, telemetry['triple_return_s'])
        pair = history_parent(row, telemetry['pair_return_s'])
        if (abs(parent['U']-telemetry['graph_parent_U']) > full.EPS
                or abs(parent['U']-pair['U']-telemetry['triple_gain_U']) > full.EPS
                or abs(row['U']-parent['U']-telemetry['graph_gain_U']-telemetry['after_graph_U']) > full.EPS):
            raise ValueError('Graph parent or stage differences disagree with the already audited trajectory')
        graph_states[mode] = parent['routes']
        graph = telemetry['graph_candidate'] or {}
        graph_paid_s = graph['selected_s'] - telemetry['triple_return_s'] if 'selected_s' in graph else None
        results[mode] = dict(
            U=row['U'], alns_U=row['handoff']['U'], single_U=row['single_terminal']['U'], pair_U=pair['U'],
            triple_U=parent['U'], graph_U=telemetry['graph_gain_U'], continued_U=telemetry['after_graph_U'],
            graph_timely=bool(graph.get('timely')), graph_attempted=bool(graph), graph_s=telemetry['graph_s'],
            graph_paid_s=graph_paid_s, graph_variants=graph.get('variants'),
            strict_graph_candidate_U=graph.get('strict_gain_U'), exact_tail_calls=row['tail_calls'],
            late_tail_calls=row['late_tail_calls'], selected_s=row['selected_s'], returned_s=row['search_finished_s'])
        audits += audited['accepted_states'] + 3
        max_error = max(max_error, audited['max_error_U'])
    old, new = results[BASELINE], results[CANDIDATE]
    differences = {k: new[k]-old[k] for k in ('U', 'alns_U', 'single_U', 'pair_U', 'triple_U', 'graph_U', 'continued_U')}
    return dict(source=source, case=case, cpu=cpu, arms=results, differences_U=differences,
                same_graph_parent=graph_states[BASELINE] == graph_states[CANDIDATE],
                same_single=arms[BASELINE]['single_terminal']['routes'] == arms[CANDIDATE]['single_terminal']['routes'],
                audits=audits, max_audit_error_U=max_error,
                warm_s=full.core.read(folder / 'plan.json')['warm_s'])


def group(rows):
    phase = {a: {k: fmean(r['arms'][a][k] for r in rows)
                 for k in ('U', 'graph_U', 'continued_U', 'graph_s')} for a in MODES}
    for arm, values in phase.items():
        paid = [r['arms'][arm]['graph_paid_s'] for r in rows if r['arms'][arm]['graph_paid_s'] is not None]
        values.update(timely=sum(r['arms'][arm]['graph_timely'] for r in rows),
                      attempted=sum(r['arms'][arm]['graph_attempted'] for r in rows),
                      mean_graph_paid_s=fmean(paid) if paid else None)
    by_stage = {k: fmean(r['differences_U'][k] for r in rows) for k in rows[0]['differences_U']}
    positive = [r['differences_U']['U'] for r in rows]
    paired = [r for r in rows if r['same_graph_parent']]
    return dict(mothers=len(rows), differences_U=by_stage, phases=phase,
                wins=sum(x > full.EPS for x in positive), losses=sum(x < -full.EPS for x in positive),
                ties=sum(abs(x) <= full.EPS for x in positive), same_graph_parent=len(paired),
                same_graph_parent_delta_U=fmean(r['differences_U']['U'] for r in paired) if paired else None,
                same_single=sum(r['same_single'] for r in rows))


def source_ready():
    folder = ROOT / 'round122/actual01'
    complete = full.core.read(folder / 'complete.json')
    summary = full.core.read(folder / 'summary.json')
    plan = full.core.read(folder / 'plan.json')
    if (complete['status'], complete['endpoints'], summary['status'], summary['endpoints']) != ('COMPLETE', 24, 'PASS', 24):
        raise ValueError('The completed and audited round122 actual matrix is required before benchmarking')
    psutil = full.core.psutil
    active = False
    try:
        active = any(Path(arg).name == 'full_screened.py' for arg in psutil.Process(plan['pid']).cmdline())
    except psutil.NoSuchProcess:
        pass
    if active or any(int((folder / f'cpu{c}.exit').read_text()) != 0 for c in plan['cpus']):
        raise RuntimeError('Original round122 lanes have not safely stopped')


def run_lane(args, jobs):
    cpu = args.lane
    full.core.psutil.Process().cpu_affinity([cpu])
    full.core.SEED = full.core.staged.SEED = SEED
    # Keep the R122 trajectory, timing, and arm-order logic with the R127 construction.
    with patch.multiple(full, ARMS=MODES, SEED=SEED, SCREENED=construct):
        for i, (source, case, _) in enumerate(jobs):
            full.block(args.output, source, case, cpu, args.smoke, i == 0)


def run(args):
    cpus = tuple(args.cpus)
    if (len(set(cpus)) != len(cpus) or any(c not in full.SLOTS for c in cpus)
            or (args.smoke and len(cpus) != 1)):
        raise ValueError('Use distinct registered logical CPUs and one CPU for functional smoke')
    jobs = full.schedule(args.smoke, cpus)
    active = sorted({cpu for _, _, cpu in jobs})
    if args.lane is not None:
        if args.lane not in active:
            raise ValueError('The worker is outside the declared lanes')
        run_lane(args, [job for job in jobs if job[2] == args.lane])
        return

    source_ready()
    psutil = full.core.psutil
    loads = psutil.cpu_percent(.7, percpu=True)
    memory = psutil.virtual_memory().available
    affinity = psutil.Process().cpu_affinity()
    if memory < 1500 * 2**20 or any(c not in affinity or max(loads[c-1], loads[c]) >= 75. for c in active):
        raise RuntimeError('Designated CPUs or memory do not currently admit the matched experiment')
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    full.core.write(args.output / 'plan.json', dict(pid=os.getpid(), jobs=jobs, cpus=cpus, arms=MODES, seed=SEED,
        load=loads, memory=memory, smoke=args.smoke))

    def launch(cpu):
        command = [sys.executable, '-B', '-X', 'utf8', __file__, '--output', str(args.output),
                   '--lane', str(cpu), '--cpus', *map(str, cpus)]
        if args.smoke:
            command.append('--smoke')
        with (args.output / f'cpu{cpu}.log').open('x', encoding='utf-8') as log:
            status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
        (args.output / f'cpu{cpu}.exit').write_text(f'{status}\n', encoding='utf-8')
        if status:
            raise RuntimeError(f'Registered lane CPU{cpu} exited {status}')

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        list(pool.map(launch, active))
    rows = [describe(args.output, source, case, cpu, 4. if args.smoke else 60.) for source, case, cpu in jobs]
    sources = {s: group([row for row in rows if row['source'] == s]) for s in ('GH', 'XTW')}
    if not args.smoke and (sources['GH']['mothers'], sources['XTW']['mothers']) != (5, 3):
        raise ValueError('The predeclared panel needs five GH and three XTW mothers')
    gate = (not args.smoke and all(s['differences_U']['U'] > full.EPS and s['wins'] >= 2 for s in sources.values()))
    endpoints = [arm for row in rows for arm in row['arms'].values()]
    wall_s = perf_counter() - start
    summary = dict(status='PASS', gate=gate, smoke=args.smoke, endpoints=len(endpoints), sources=sources, rows=rows,
                   audits=sum(r['audits'] for r in rows), max_audit_error_U=max(r['max_audit_error_U'] for r in rows),
                   warm_s=sum(r['warm_s'] for r in rows), wall_s=wall_s,
                   last_selected_s=max(a['selected_s'] for a in endpoints), last_return_s=max(a['returned_s'] for a in endpoints),
                   late_tail_calls=sum(a['late_tail_calls'] for a in endpoints))
    full.core.write(args.output / 'summary.json', summary)
    full.core.write(args.output / 'complete.json', dict(status='COMPLETE', endpoints=len(endpoints), wall_s=wall_s))
    print(gate, sources, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--cpus', nargs='+', required=True, type=int)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--lane', type=int)
    run(parser.parse_args())
