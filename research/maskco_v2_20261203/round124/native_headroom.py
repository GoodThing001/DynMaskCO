"""Run actual matched suffix interventions after the frozen v1 development endpoints."""

import argparse
from functools import partial
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ('round123', 'round120', 'data')]
from admission_dev import FreightDevTask, development_entries
from fragment_matching import EPS, core, fragmentation, graph_offer, np, pack, proposed_cuts
from freight_paid import endpoint, pair_endpoint, verify

MODES = ('pair', 'intact', 'split_cost', 'bridge')


def native_donors():
    folder = ROOT / 'round15/batch_return01'
    audit = core.read(ROOT / 'round15/local_audit01.json')
    if audit['status'] != 'PASS' or audit['local_original_source_final_audits'] != 90:
        raise ValueError('Frozen original v1 matrix has no complete original-source audit')
    for case, entry in sorted(development_entries().items()):
        for seed in (72318, 72319, 72320):
            source = folder / 'matched90' / f'{case}_{seed}' / 'v1.json'
            row = core.read(source)
            if (row['case'], row['seed'], row['method'], row['matched_seconds']) != (case, seed, 'ORDER_SPLIT', 60):
                raise ValueError('Wrong frozen v1 endpoint')
            yield dict(case=case, seed=seed, country=entry['country'], donor=source.relative_to(ROOT).as_posix(),
                       state=dict(U=row['U'], routes=tuple(map(tuple, row['routes'])), global_elapsed_s=0.))


def construct(task, routes, mode, parent_u):
    if mode != 'intact':
        cuts = proposed_cuts(*pack(task, routes))
        routes = fragmentation(routes, cuts[:, MODES.index(mode) - 1])
    return graph_offer(task, routes, parent_u)


def run_arm(task, state, mode):
    if mode == 'pair':
        return pair_endpoint(task, state)
    return endpoint(task, state, mode, construct=partial(construct, parent_u=state['U']))


def summarize(rows):
    means = {}
    for panel in ('BE', 'NL', 'ALL'):
        group = [r for r in rows if panel == 'ALL' or r['country'] == panel]
        if not group:
            continue
        daily = {}
        for case in sorted({r['case'] for r in group}):
            local = [r for r in group if r['case'] == case]
            values = {m: fmean(r['arms'][m]['gain_U'] for r in local) for m in MODES}
            values['oracle'] = fmean(max(r['arms'][m]['gain_U'] for m in MODES[1:]) for r in local)
            daily[case] = values
        avg = {m: fmean(x[m] for x in daily.values()) for m in (*MODES, 'oracle')}
        best = max(MODES[1:], key=avg.__getitem__)
        means[panel] = dict(means_U=avg, delta_vs_pair_U={m: avg[m]-avg['pair'] for m in MODES[1:]},
            wins={m: sum(x[m] > x['pair']+EPS for x in daily.values()) for m in MODES[1:]}, daily=daily,
            best_graph=best, oracle_over_best_U=avg['oracle']-avg[best],
            graph_ms={m: 1e3*fmean(r['arms'][m]['graph_s'] for r in group) for m in MODES[1:]},
            late_graph={m: sum(not r['arms'][m]['graph_candidate']['timely'] for r in group) for m in MODES[1:]})
    return means


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, t_cpu = perf_counter(), process_time()
    donors = list(native_donors())
    if smoke:
        donors = [next(d for d in donors if d['country'] == x) for x in ('BE', 'NL')]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output/'plan.json', dict(cpu=cpu, smoke=smoke, arms=MODES, donors=[d['donor'] for d in donors]))
    warm_t = perf_counter()
    warm = donors[0]
    task = FreightDevTask(warm['case'])
    run_arm(task, warm['state'], 'bridge')
    warm_s = perf_counter() - warm_t
    rows, audits = [], 0
    for i, donor in enumerate(donors):
        task, verify_task = FreightDevTask(donor['case']), FreightDevTask(donor['case'])
        parent = donor['state']
        order = np.random.default_rng([72561, i]).permutation(MODES).tolist()
        arms = {}
        for mode in order:
            out = run_arm(task, parent, mode)
            count = verify(verify_task, parent, out)
            out['audits'] = count
            arms[mode] = out
            audits += count
        row = dict(donor, arm_order=order, arms=arms)
        core.write(output/f"{row['case']}_{row['seed']}.json", row)
        rows.append(row)
        print(row['case'], row['seed'], {m: round(o['gain_U'], 5) for m,o in arms.items()}, flush=True)
    report = summarize(rows)
    scores = report['ALL']
    eligible = [m for m in MODES[1:] if scores['delta_vs_pair_U'][m] >= 1. and scores['wins'][m] >= 5
                and all(report[c]['delta_vs_pair_U'][m] >= -EPS for c in ('BE', 'NL'))]
    core.write(output/'summary.json', dict(status='COMPLETE', parents=len(rows), endpoints=len(rows)*len(MODES),
        audits=audits, gate=bool(eligible), eligible=eligible, report=report, cpu=cpu,
        wall_s=perf_counter()-t, cpu_s=process_time()-t_cpu, warm_s=warm_s))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--cpu', type=int, default=7)
    p.add_argument('--smoke', action='store_true')
    a = p.parse_args()
    run(a.output, a.cpu, a.smoke)
