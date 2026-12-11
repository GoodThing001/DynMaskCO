"""Compare exact two-layer graph reuse under matched paid suffix clocks."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'round131'))
from reuse_hierarchy import (EPS, MODES, SOURCES, bank, compose, core, cyclic_family, exact_terms,
                             finish_graph, new_exact, pack, pack_variants, price, reuse_graph, second_families)
from match_continue import audit, call_tail, proposals

CLOCKS = ('0.12', '0.8')


def first_layer(task, routes):
    args = pack(task, routes)
    families = tuple(cyclic_family(route) for route in routes)
    layout = pack_variants(families, args[-1])
    terms = exact_terms(*args[:3], *layout[:2])
    graph = finish_graph(args, layout, terms)
    second, refs, owners, certificate = second_families(families, args[-1], graph)
    return (*args[:-1], refs), second, owners, layout, terms, graph, certificate


def second_layer(mode, first):
    args, families, owners, old_layout, old_terms, old_graph, first_certificate = first
    reused = 0
    if mode == 'cached':
        graph, reused = reuse_graph(args, families, owners, old_layout, old_terms, old_graph)
    else:
        graph = price(args, families, 'economic_screen')
    blocks, values, n_pairs = compose(families, graph, args[-1])
    certificate = float(values.sum())
    if certificate < first_certificate - EPS:
        raise ValueError('The second graph loses the first-layer strict certificate')
    order = tuple(customer for block in blocks for customer in block)
    return order, certificate, n_pairs, reused


def endpoint(task, parent, mode, budget):
    task.route.cache_clear()
    exact = new_exact()
    with core.operation_scope(task):
        started = perf_counter()
        deadline = started + budget
        first = first_layer(task, parent['routes'])
        first_done = perf_counter()
        stages = dict(first_graph_s=first_done-started, first_graph_timely=first_done <= deadline,
                      second_graph_s=None, second_graph_timely=False, exact_and_acceptance_s=None,
                      exact_timely=False, graph_accepted=False, pair_s=0.)
        candidate = None
        incumbent = parent
        history = []
        if first_done <= deadline:
            order, certificate, pairs, reused = second_layer(mode, first)
            built = perf_counter()
            stages.update(second_graph_s=built-first_done, second_graph_timely=built <= deadline)
            candidate = dict(order=order, certificate_U=certificate, pairs=pairs, reused_positive_edges=reused,
                             built_s=built-started, exact=None)
            if built <= deadline:
                result = exact(task, order)
                checked = perf_counter()
                gain = result['strict_U'] - parent['U']
                if result['strict_U'] < certificate - EPS:
                    raise ValueError('The full strict objective falls below the exact graph certificate')
                stages.update(exact_and_acceptance_s=checked-built, exact_timely=checked <= deadline)
                candidate['exact'] = dict(strict_U=result['strict_U'], gain_U=gain,
                                          audit_error_U=result['audit_error_U'], elapsed_s=checked-started)
                if checked <= deadline and gain > EPS:
                    incumbent = dict(U=result['strict_U'], routes=result['routes'],
                                     global_elapsed_s=checked-started, origin='graph')
                    stages['graph_accepted'] = True
                    history.append(incumbent)
        pair_started = perf_counter()
        best, trace, calls, late = call_tail(task, incumbent, exact, started, deadline, proposals)
        ended = perf_counter()
        stages['pair_s'] = ended-pair_started
    return dict(best=best, history=history+trace, stages=stages, candidate=candidate,
                first_certificate_U=first[-1], graph_gain_U=incumbent['U']-parent['U'],
                tail_gain_U=best['U']-incumbent['U'], gain_U=best['U']-parent['U'],
                tail_calls=calls, late_pair=late, wall_s=ended-started)


def warm(task, parent):
    with core.operation_scope(task):
        first = first_layer(task, parent['routes'])
        exact = new_exact()
        for arm in MODES:
            order, _, _, _ = second_layer(arm, first)
            exact(task, order)
        next(proposals(task, parent['routes'], 'tail_economic'), None)


def verify_endpoint(verifier, parent, arm, seconds, expected):
    if any(event['global_elapsed_s'] > seconds for event in (*arm['history'], arm['best'])):
        raise ValueError('A selected state exceeded the absolute paid deadline')
    proposal = arm['candidate']
    if proposal is not None:
        if (list(proposal['order']) != expected['order']
                or abs(proposal['certificate_U'] - expected['certificate_U']) > EPS):
            raise ValueError('A paid graph differs from the registered exact R131 candidate')
        strict = proposal['exact']
        if strict is not None and abs(strict['strict_U'] - expected['strict_U']) > EPS:
            raise ValueError('The paid strict candidate differs from the registered exact R131 result')
    t = perf_counter()
    with core.operation_scope(verifier):
        arm['post_budget_audits'] = audit(verifier, parent, arm)
    arm['post_budget_audit_s'] = perf_counter() - t


def summarize(rows, clock):
    arms = {m: [row['clocks'][clock][m] for row in rows] for m in MODES}
    mothers = {
        case: {m: fmean(row['clocks'][clock][m]['gain_U'] for row in rows if row['case'] == case) for m in MODES}
        for case in sorted({r['case'] for r in rows})
    }
    delta = [row['cached'] - row['uncached'] for row in mothers.values()]
    out = dict(parents=len(rows), mothers=mothers, terminal_mean_U={m: fmean(row[m] for row in mothers.values())
               for m in MODES}, terminal_delta_U=fmean(delta), wins=sum(d > EPS for d in delta),
               losses=sum(d < -EPS for d in delta), ties=sum(abs(d) <= EPS for d in delta))
    for stage in ('first_graph_timely', 'second_graph_timely', 'exact_timely', 'graph_accepted'):
        out[stage] = {m: sum(a['stages'][stage] for a in arms[m]) for m in MODES}
    for stage in ('first_graph_s', 'second_graph_s', 'exact_and_acceptance_s', 'pair_s'):
        values = {m: [a['stages'][stage] for a in arms[m] if a['stages'][stage] is not None] for m in MODES}
        out[f'{stage}_mean_ms'] = {m: 1e3 * fmean(x) if x else None for m, x in values.items()}
    out['graph_dropped'] = {m: len(rows) - out['exact_timely'][m] for m in MODES}
    out['graph_gain_U'] = {m: fmean(a['graph_gain_U'] for a in arms[m]) for m in MODES}
    out['pair_gain_U'] = {m: fmean(a['tail_gain_U'] for a in arms[m]) for m in MODES}
    out['pair_calls'] = {m: sum(a['tail_calls'] for a in arms[m]) for m in MODES}
    out['late_pair'] = {m: sum(a['late_pair'] for a in arms[m]) for m in MODES}
    out['pair_overran_s_max'] = {m: max(0., max(a['wall_s'] - float(clock) for a in arms[m])) for m in MODES}
    return out


def run(output, cpu, smoke):
    process = core.psutil.Process()
    process.cpu_affinity([cpu])
    t, tcpu = perf_counter(), process_time()
    registered = list(bank())
    proof = ROOT / 'round131' / 'actual01'
    proof_receipt = core.read(proof/'summary.json')
    if (proof_receipt['status'], proof_receipt['parents'], proof_receipt['gate']) != ('COMPLETE', 42, True):
        raise ValueError('R131 exact equivalence must be completed before paid replay')
    keys = [(d['bank'], d['source'], d['case'], d['seed']) for d in registered]
    if [list(k) for k in keys] != core.read(proof/'plan.json')['parents']:
        raise ValueError('R137 requires the exact R131 registered parents and order')
    if smoke:
        registered = [next(d for d in registered if d['source'] == source) for source in SOURCES]
    output.mkdir(parents=True, exist_ok=False)
    core.write(output/'plan.json', dict(pid=process.pid, cpu=process.cpu_affinity(), arms=MODES, clocks=CLOCKS,
                                        smoke=smoke, parents=[d['donor'] for d in registered]))
    d = registered[0]
    task, _, _ = d['panel'].task(d['case'], d['size'])
    w = perf_counter()
    warm(task, dict(d['state'], routes=tuple(map(tuple, d['state']['routes']))))
    warm_s = perf_counter() - w
    rows = []
    for i, donor in enumerate(registered):
        task, _, _ = donor['panel'].task(donor['case'], donor['size'])
        verifier, _, _ = donor['panel'].task(donor['case'], donor['size'])
        if task.identity() != donor['identity'] or verifier.identity() != donor['identity']:
            raise ValueError('The original task identity differs from the registered parent')
        original = donor['state']
        parent = dict(U=original['U'], routes=tuple(map(tuple, original['routes'])), global_elapsed_s=0.)
        name = f"{donor['bank']}_{donor['source']}_{donor['case']}_{donor['seed']}"
        exact = core.read(proof/f'{name}.json')
        expected = exact['outcomes']['cached']
        if abs(exact['parent_U'] - parent['U']) > EPS or exact['donor'] != donor['donor']:
            raise ValueError('The original paid replay parent differs from the R131 exact proof')
        clock_order = CLOCKS if i % 2 == 0 else CLOCKS[::-1]
        clocks, order = {}, {}
        for clock in clock_order:
            order[clock] = MODES if (i+CLOCKS.index(clock)) % 2 == 0 else MODES[::-1]
            seconds = float(clock)
            clocks[clock] = {arm: endpoint(task, parent, arm, seconds) for arm in order[clock]}
            for result in clocks[clock].values():
                verify_endpoint(verifier, parent, result, seconds, expected)
        row = dict(name=name, bank=donor['bank'], source=donor['source'], case=donor['case'], seed=donor['seed'],
                   donor=donor['donor'], parent=parent, clock_order=clock_order, arm_order=order, clocks=clocks)
        core.write(output/f'{name}.json', row)
        rows.append(row)
        print(name, {clock: {m: (round(x['gain_U'], 4), x['stages']['exact_timely'])
                            for m, x in results.items()} for clock, results in clocks.items()}, flush=True)
    stats = {clock: {source: summarize(group, clock) for source in SOURCES
                     if (group := [r for r in rows if r['source'] == source])} for clock in CLOCKS}
    phases = {clock: {phase: {source: summarize(group, clock) for source in SOURCES
                             if (group := [r for r in rows if r['bank'] == phase and r['source'] == source])}
                      for phase in ('switch', 'terminal')} for clock in CLOCKS}
    short = [stats['0.12'][s] for s in SOURCES[:2]]
    long = [stats['0.8'][s] for s in SOURCES[:2]]
    short_delta = [x['exact_timely']['cached']-x['exact_timely']['uncached'] for x in short]
    short_nonnegative = min(short_delta) >= 0
    short_benefit = max(short_delta) > 0 or max(x['terminal_delta_U'] for x in short) > EPS
    long_nonnegative = min(x['terminal_delta_U'] for x in long) >= -EPS
    all_arms = [a for row in rows for clock in row['clocks'].values() for a in clock.values()]
    core.write(output/'summary.json', dict(status='COMPLETE', cpu=cpu, parents=len(rows), endpoints=len(all_arms),
        gate=short_nonnegative and short_benefit and long_nonnegative, short_nonnegative=short_nonnegative,
        short_benefit=short_benefit, long_nonnegative=long_nonnegative, sources=stats, phases=phases,
        audited_states=sum(a['post_budget_audits'] for a in all_arms),
        post_budget_audit_s=sum(a['post_budget_audit_s'] for a in all_arms),
        warm_s=warm_s, wall_s=perf_counter()-t, cpu_s=process_time()-tcpu))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output', type=Path, required=True)
    cli.add_argument('--cpu', type=int, default=7, choices=[7])
    cli.add_argument('--smoke', action='store_true')
    options = cli.parse_args()
    run(options.output, options.cpu, options.smoke)
