"""Exact fixed-candidate-budget comparison of route-block orientation choices."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ('round105', 'round99')]
from boundary_dp import block_values, dp_edges
from match_continue import EPS, core, matching_pairs, new_exact, np, optimal_order, pack, registered_states

ARMS = ('fixed', 'solo', 'joint')


def oriented_graph(args):
    nodes, distances, params, order, offsets, refs = args
    sizes = np.diff(offsets)
    m = len(refs)
    reverse = np.concatenate([order[a:b][::-1] for a, b in zip(offsets, offsets[1:])])
    doubled = np.concatenate((order, reverse))
    cuts = np.concatenate((offsets, len(order) + offsets[1:]))
    baseline = np.tile(refs, 2)
    prefix, _, _ = block_values(nodes, distances, params, doubled, cuts)
    scores = prefix[np.arange(2 * m), np.tile(sizes, 2)] - baseline
    prefer_reverse = scores[m:] > scores[:m]
    solo_gain = np.maximum(scores[:m], scores[m:])
    best_blocks = tuple(i + m * int(reverse) for i, reverse in enumerate(prefer_reverse))
    gain, _, _, _ = dp_edges(nodes, distances, params, doubled, cuts, baseline)
    options = np.stack((gain[:m, :m], gain[:m, m:], gain[m:, :m], gain[m:, m:]))
    selected = np.argmax(options, axis=0)
    net = np.max(options, axis=0) - solo_gain[:, None] - solo_gain[None, :]
    np.fill_diagonal(net, 0.)
    return best_blocks, solo_gain, selected, net


def fixed_order(args):
    fixed_graph = dp_edges(*args)[0]
    np.fill_diagonal(fixed_graph, 0.)
    return optimal_order(fixed_graph)


def joint_order(args, m):
    solos, solo_gain, variants, joint_graph = oriented_graph(args)
    pairs, added_gain, active = matching_pairs(joint_graph)
    pieces = {}
    used = set()
    for a, b in pairs:
        flip_a, flip_b = divmod(int(variants[a, b]), 2)
        pieces[min(a, b)] = (a + m * flip_a, b + m * flip_b)
        used.update((a, b))
    pieces.update((i, (solos[i],)) for i in range(m) if i not in used)
    combined = tuple(block for i in sorted(pieces) for block in pieces[i])
    solo_total = float(np.sum(solo_gain))
    return combined, solo_total + added_gain, solos, solo_total, active, len(pairs)


def orders(args, m):
    t = perf_counter()
    fixed, fixed_gain, _, fixed_pairs = fixed_order(args)
    fixed_s = perf_counter() - t
    t = perf_counter()
    combined, joint_gain, solos, solo_total, active, pairs = joint_order(args, m)
    joint_s = perf_counter() - t
    return dict(fixed=(fixed, fixed_gain), solo=(solos, solo_total),
                joint=(combined, joint_gain)), dict(
                    fixed_s=fixed_s, joint_s=joint_s, fixed_pairs=fixed_pairs, joint_pairs=pairs,
                    joint_positive_edges=active, solo_reversed=sum(i >= m for i in solos),
                    joint_reversed=sum(i >= m for i in combined))


def evaluate(donor):
    task, _, _ = donor['panel'].task(donor['case'], donor['size'])
    if task.identity() != donor['identity']:
        raise ValueError('Original data identity changed')
    state = donor['state']
    routes = tuple(map(tuple, state['routes']))
    blocks = routes + tuple(route[::-1] for route in routes)
    audit = task.evaluate(routes, audit=True)
    if not audit['independently_audited'] or abs(audit['net_benefit_U'] - state['U']) > EPS:
        raise ValueError('Original parent fails strict audit')
    with core.operation_scope(task):
        t = perf_counter()
        choices, counts = orders(pack(task, routes), len(routes))
        counts['proposal_s'] = perf_counter() - t
        exact = new_exact()
        outcomes = {}
        for arm, (order, certificate) in choices.items():
            sequence = tuple(node for i in order for node in blocks[i])
            if len(sequence) != donor['size'] or len(set(sequence)) != len(sequence):
                raise ValueError('Orientation proposal changes customer coverage')
            t = perf_counter()
            outcome = exact(task, sequence)
            gain = outcome['strict_U'] - state['U']
            if gain + EPS < certificate:
                raise ValueError('Strict Split is below the disjoint construction')
            outcomes[arm] = dict(gain_U=gain, certificate_U=certificate,
                                 residual_U=gain - certificate, split_s=perf_counter() - t,
                                 order=order, routes=outcome['routes'],
                                 audit_error_U=outcome['audit_error_U'])
    return dict(case=donor['case'], source=donor['source'], seed=donor['seed'], N=donor['size'],
                donor=donor['history_file'], costs=counts, outcomes=outcomes, audits=4)


def summarize(rows):
    record = {}
    for source in sorted({r['source'] for r in rows}):
        group = [r for r in rows if r['source'] == source]
        cases = {}
        for case in sorted({r['case'] for r in group}):
            local = [r for r in group if r['case'] == case]
            cases[case] = {arm: fmean(r['outcomes'][arm]['gain_U'] for r in local) for arm in ARMS}
        deltas = {arm: fmean(x['joint'] - x[arm] for x in cases.values()) for arm in ('fixed', 'solo')}
        wins = sum(x['joint'] > max(x['fixed'], x['solo']) + EPS for x in cases.values())
        record[source] = dict(means={m: fmean(x[m] for x in cases.values()) for m in ARMS},
                              delta=deltas, joint_mothers=wins, cases=cases, states=len(group),
                              graph_ms={m: 1e3 * fmean(r['costs'][m] for r in group)
                                        for m in ('fixed_s', 'joint_s')},
                              gate=min(deltas.values()) >= 1. and wins >= 2)
    return record


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t = perf_counter()
    donors = list(registered_states())
    if smoke:
        donors = [next(d for d in donors if d['source'] == s) for s in ('VRPPDL', 'GH', 'XTW')]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output / 'plan.json', dict(cpu=cpu, smoke=smoke, arms=ARMS, count=len(donors)))
    warm_t = perf_counter()
    evaluate(donors[0])
    warm_s = perf_counter() - warm_t
    rows = []
    for donor in donors:
        row = evaluate(donor)
        core.write(output / f"{row['source']}_{row['case']}_{row['seed']}.json", row)
        rows.append(row)
        print(row['source'], row['case'], row['seed'],
              {a: round(x['gain_U'], 6) for a, x in row['outcomes'].items()}, flush=True)
    stats = summarize(rows)
    result = dict(status='COMPLETE', states=len(rows), audits=sum(r['audits'] for r in rows),
                  gate=all(stats[s]['gate'] for s in ('GH', 'XTW')), by_source=stats,
                  cpu=cpu, warm_s=warm_s, wall_s=perf_counter() - t)
    core.write(output / 'summary.json', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=1)
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    run(args.output, args.cpu, args.smoke)
