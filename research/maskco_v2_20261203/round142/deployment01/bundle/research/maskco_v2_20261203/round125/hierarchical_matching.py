"""Compose two levels of exact screened economic matches before global Split."""

import argparse
from pathlib import Path
from statistics import fmean
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ('round123', 'round114')]
from fragment_matching import EPS, bank, core, cyclic_family, new_exact, np, pack, price
from fused_seams import matching_pairs

MODES = ('one_level', 'fixed_second', 'cyclic_second')


def compose(families, graph, refs):
    gain, chosen, best, solo, _, _ = graph
    pairs, total, _ = matching_pairs(gain)
    flat = tuple(variant[0] for family in families for variant in family)
    solo_values = refs + solo
    used = set()
    pieces = {}
    for a, b in pairs:
        i, j = chosen[a, b]
        pieces[min(a, b)] = (flat[i]+flat[j], solo_values[a]+solo_values[b]+gain[a,b])
        used.update((a, b))
    pieces.update((i, (flat[j], solo_values[i])) for i, j in enumerate(best) if i not in used)
    blocks = tuple(pieces[i][0] for i in sorted(pieces))
    values = np.asarray([pieces[i][1] for i in sorted(pieces)])
    if abs(float(values.sum())-float(solo_values.sum())-total) > EPS:
        raise ValueError('Hierarchical block value differs from its matching construction')
    return blocks, values, len(pairs)


def evaluate_parent(donor, index):
    task, _, _ = donor['panel'].task(donor['case'], donor['size'])
    state = donor['state']
    routes = tuple(map(tuple, state['routes']))
    checked = task.evaluate(routes, audit=True)
    if (task.identity() != donor['identity'] or not checked['independently_audited']
            or abs(checked['net_benefit_U']-state['U']) > EPS):
        raise ValueError('Wrong archived original route parent')
    with core.operation_scope(task):
        args = pack(task, routes)
        t = perf_counter()
        families = tuple(cyclic_family(r) for r in routes)
        graph = price(args, families, 'economic_screen')
        blocks, base, number = compose(families, graph, args[-1])
        first_s = perf_counter()-t
        candidates = {'one_level': (blocks, base, number, first_s)}
        next_args = (*args[:-1], base)
        for mode in ('fixed_second', 'cyclic_second'):
            t = perf_counter()
            choices = (tuple(((r,0,0),) for r in blocks) if mode == 'fixed_second' else
                       tuple(cyclic_family(r) for r in blocks))
            result = price(next_args, choices, 'economic_screen')
            updated, costs, edges = compose(choices, result, base)
            if costs.sum() < base.sum()-EPS:
                raise ValueError('Second level did not preserve the first-level strict certificate')
            candidates[mode] = updated, costs, edges, first_s + perf_counter()-t
        exact = new_exact()
        outcomes = {}
        for mode in np.random.default_rng([72591,index]).permutation(MODES).tolist():
            selected, values, pairs, graph_s = candidates[mode]
            order = tuple(c for r in selected for c in r)
            t = perf_counter()
            result = exact(task, order)
            if result['strict_U'] < values.sum()-EPS:
                raise ValueError('Full strict Split below a feasible multi-level certificate')
            outcomes[mode] = dict(gain_U=result['strict_U']-state['U'], bound_U=float(values.sum())-state['U'],
                                  graph_s=graph_s, split_s=perf_counter()-t, pairs=pairs,
                                  audit_error_U=result['audit_error_U'], order=order, routes=result['routes'])
    return dict(bank=donor['bank'], case=donor['case'], source=donor['source'], seed=donor['seed'],
                donor=donor['donor'], arms=outcomes, audits=4)


def summarize(rows):
    output = {}
    for phase in ('switch', 'terminal'):
        output[phase] = {}
        for source in ('GH', 'XTW', 'VRPPDL'):
            group = [r for r in rows if r['bank'] == phase and r['source'] == source]
            if not group:
                continue
            by_mother = {}
            for mother in sorted({r['case'] for r in group}):
                local = [r for r in group if r['case'] == mother]
                values = {m: fmean(r['arms'][m]['gain_U'] for r in local) for m in MODES}
                values['oracle'] = fmean(max(r['arms'][m]['gain_U'] for m in MODES) for r in local)
                by_mother[mother] = values
            means = {m: fmean(x[m] for x in by_mother.values()) for m in (*MODES, 'oracle')}
            output[phase][source] = dict(means_U=means, mothers=by_mother,
                delta_U={m: means[m]-means['one_level'] for m in MODES[1:]},
                wins={m: sum(x[m]>x['one_level']+EPS for x in by_mother.values()) for m in MODES[1:]},
                losses={m: sum(x[m]<x['one_level']-EPS for x in by_mother.values()) for m in MODES[1:]},
                graph_ms={m: 1e3*fmean(r['arms'][m]['graph_s'] for r in group) for m in MODES},
                positive_second_pass={m: sum(r['arms'][m]['bound_U'] > r['arms']['one_level']['bound_U']+EPS for r in group)
                                      for m in MODES[1:]})
    return output


def run(output, cpu, smoke):
    core.psutil.Process().cpu_affinity([cpu])
    t, cpu_t = perf_counter(), process_time()
    donors = list(bank())
    if smoke:
        donors = [next(d for d in donors if d['source']==s) for s in ('GH','XTW','VRPPDL')]
    output.mkdir(parents=True,exist_ok=False)
    core.write(output/'plan.json',dict(cpu=cpu,smoke=smoke,arms=MODES,parents=[d['donor'] for d in donors]))
    warm_t = perf_counter()
    evaluate_parent(donors[0],0)
    warm_s = perf_counter()-warm_t
    rows = []
    for i, donor in enumerate(donors):
        row = evaluate_parent(donor,i)
        rows.append(row)
        core.write(output/f"{row['bank']}_{row['source']}_{row['case']}_{row['seed']}.json", row)
        print(row['bank'],row['source'],row['case'],row['seed'],
              {m:round(r['gain_U'],5) for m,r in row['arms'].items()},flush=True)
    metrics = summarize(rows)
    eligible = [m for m in MODES[1:] if all(s in metrics['terminal'] and metrics['terminal'][s]['delta_U'][m]>=1.
                and metrics['terminal'][s]['wins'][m]>=2 for s in ('GH','XTW'))]
    core.write(output/'summary.json',dict(status='COMPLETE',parents=len(rows),endpoints=len(rows)*len(MODES),
               audits=sum(r['audits'] for r in rows),metrics=metrics,gate=bool(eligible),eligible=eligible,
               wall_s=perf_counter()-t,cpu_s=process_time()-cpu_t,warm_s=warm_s,cpu=cpu))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=7)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    run(a.output,a.cpu,a.smoke)
