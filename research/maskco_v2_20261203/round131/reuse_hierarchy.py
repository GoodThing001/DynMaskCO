"""Reuse unchanged exact directed edges in the second economic matching layer."""

import argparse
import json
from pathlib import Path
from statistics import fmean, median
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'round125'))
from hierarchical_matching import EPS, bank, compose, core, cyclic_family, matching_pairs, new_exact, np, pack
from economic_screen import price, waiting_limits
from fused_seams import block_values, fused_edges, pack_variants
from changed_edges import price_changed_edges

MODES = ('uncached', 'cached')
SOURCES = ('GH', 'XTW', 'VRPPDL')
REPEATS = 3


def exact_terms(nodes, roads, params, order, offsets):
    prefix, suffix, _ = block_values(nodes, roads, params, order, offsets)
    waits = waiting_limits(nodes, roads, params, order, offsets)
    return prefix, suffix, waits


def finish_graph(args, layout, terms, changed=None):
    order, offsets, refs, starts = layout
    prefix, suffix, waits = terms
    solo = prefix[np.arange(len(refs)), np.diff(offsets)] - refs
    best = np.asarray([a + np.argmax(solo[a:b]) for a, b in zip(starts, starts[1:])])
    gains = solo[best]
    inputs = (*args[:3], order, offsets, refs, starts, prefix, suffix, gains, waits)
    if changed is None:
        pair, variants, visited, crossing = fused_edges(*inputs)
    else:
        pair, variants, visited, crossing = price_changed_edges(*inputs, changed)
    return pair, variants, best, gains, visited, crossing


def second_families(families, refs, first):
    blocks, certificate, _ = compose(families, first, refs)
    pairs, _, _ = matching_pairs(first[0])
    joined = {min(a, b) for a, b in pairs}
    removed = {max(a, b) for a, b in pairs}
    owners = np.asarray([-1 if i in joined else i for i in range(len(families)) if i not in removed])
    choices = tuple(cyclic_family(block) if owner < 0 else families[owner]
                    for block, owner in zip(blocks, owners))
    # Original references keep the same subtraction order for unchanged edges.
    second_refs = np.asarray([bound if owner < 0 else refs[owner]
                              for bound, owner in zip(certificate, owners)])
    return choices, second_refs, owners, float(certificate.sum())


def reuse_graph(args, families, owners, first_layout, first_terms, first_price):
    order, offsets, refs, starts = layout = pack_variants(families, args[-1])
    old_starts = first_layout[-1]
    previous = np.full(len(refs), -1, dtype=np.int32)
    for block, owner in enumerate(owners):
        if owner >= 0:
            previous[starts[block]:starts[block+1]] = np.arange(old_starts[owner], old_starts[owner+1])

    width = int(np.max(np.diff(offsets))) + 1
    prefix = np.full((len(refs), width), -np.inf)
    suffix = np.full_like(prefix, -np.inf)
    waits = np.empty((len(refs), 2))
    survivors = previous >= 0
    old_width = min(width, first_terms[0].shape[1])
    prefix[survivors, :old_width] = first_terms[0][previous[survivors], :old_width]
    suffix[survivors, :old_width] = first_terms[1][previous[survivors], :old_width]
    waits[survivors] = first_terms[2][previous[survivors]]
    if not survivors.all():
        new_order, new_offsets, _, _ = pack_variants(
            tuple(family for family, owner in zip(families, owners) if owner < 0), args[-1][owners < 0])
        p, s, w = exact_terms(*args[:3], new_order, new_offsets)
        prefix[~survivors, :p.shape[1]] = p
        suffix[~survivors, :s.shape[1]] = s
        waits[~survivors] = w
    graph = finish_graph(args, layout, (prefix, suffix, waits), changed=owners)

    original_edges, original_variants = first_price[:2]
    kept = np.flatnonzero(owners >= 0)
    old_edges = original_edges[np.ix_(owners[kept], owners[kept])]
    left, right = np.nonzero(old_edges > 0.)
    a, b = kept[left], kept[right]
    va, vb = owners[a], owners[b]
    graph[0][a, b] = old_edges[left, right]
    graph[1][a, b, 0] = original_variants[va, vb, 0] - old_starts[va] + starts[a]
    graph[1][a, b, 1] = original_variants[va, vb, 1] - old_starts[vb] + starts[b]
    return graph, len(a)


def evaluate(donor, index, repeats):
    task, _, _ = donor['panel'].task(donor['case'], donor['size'])
    original = donor['state']
    routes = tuple(map(tuple, original['routes']))
    audited = task.evaluate(routes, audit=True)
    if (task.identity() != donor['identity'] or not audited['independently_audited']
            or abs(audited['net_benefit_U'] - original['U']) > EPS):
        raise ValueError('Original archived route parent does not independently reprice')
    name = f"{donor['bank']}_{donor['source']}_{donor['case']}_{donor['seed']}"
    legacy = json.loads((ROOT / 'round125' / 'strict01' / f'{name}.json').read_text(encoding='utf-8'))
    with core.operation_scope(task):
        args = pack(task, routes)
        t = perf_counter()
        first_choices = tuple(cyclic_family(r) for r in routes)
        first_layout = pack_variants(first_choices, args[-1])
        first_terms = exact_terms(*args[:3], *first_layout[:2])
        first = finish_graph(args, first_layout, first_terms)
        first_s = perf_counter() - t
        choices, refs, owners, first_certificate = second_families(first_choices, args[-1], first)
        next_args = (*args[:-1], refs)
        clocks = {m: [] for m in MODES}
        graphs = {}
        for rep in range(repeats):
            for mode in MODES if (index + rep) % 2 == 0 else MODES[::-1]:
                t = perf_counter()
                if mode == 'uncached':
                    graphs[mode] = price(next_args, choices, 'economic_screen')
                else:
                    graphs[mode], reused = reuse_graph(next_args, choices, owners, first_layout, first_terms, first)
                clocks[mode].append(perf_counter() - t)
        uncached, cached = (graphs[m] for m in MODES)
        edge_error = float(np.max(np.abs(np.maximum(uncached[0], 0.) - np.maximum(cached[0], 0.)), initial=0.))
        positive = uncached[0] > EPS
        labels_equal = (np.array_equal(positive, cached[0] > EPS)
                        and np.array_equal(uncached[1][positive], cached[1][positive]))
        if edge_error > EPS or not labels_equal:
            raise ValueError(f'{name}: positive exact edge or variant mismatch ({edge_error} U)')
        outcomes, matched = {}, {}
        exact = new_exact()
        for mode in MODES:
            pairs, _, _ = matching_pairs(graphs[mode][0])
            matched[mode] = sorted(pairs)
            blocks, costs, _ = compose(choices, graphs[mode], refs)
            certificate = float(costs.sum())
            order = tuple(c for block in blocks for c in block)
            t = perf_counter()
            result = exact(task, order)
            split_s = perf_counter() - t
            if certificate < first_certificate - EPS or result['strict_U'] < certificate - EPS:
                raise ValueError(f'{name}: invalid two-layer strict certificate')
            outcomes[mode] = dict(gain_U=result['strict_U']-original['U'], strict_U=result['strict_U'],
                                  audit_error_U=result['audit_error_U'], certificate_U=certificate,
                                  order=order, routes=result['routes'], split_s=split_s)
        a, b = (outcomes[m] for m in MODES)
        if (matched['uncached'] != matched['cached'] or a['order'] != b['order']
                or tuple(map(tuple, a['routes'])) != tuple(map(tuple, b['routes']))
                or abs(a['certificate_U'] - b['certificate_U']) > EPS or abs(a['strict_U'] - b['strict_U']) > EPS):
            raise ValueError(f'{name}: matching or full original Split mismatch')
    legacy_result = legacy['arms']['cyclic_second']
    return dict(name=name, bank=donor['bank'], source=donor['source'], case=donor['case'], seed=donor['seed'],
                donor=donor['donor'], parent_U=original['U'], number_blocks=len(choices),
                new_blocks=int(np.sum(owners < 0)), number_variants=sum(map(len, choices)),
                reused_positive_edges=reused, edge_error_U=edge_error, positive_choices_equal=labels_equal,
                first_graph_s=first_s, first_certificate_U=first_certificate, matched=matched['cached'],
                graph_s=clocks, median_graph_s={m: median(clocks[m]) for m in MODES},
                variants_visited={m: int(graphs[m][4]) for m in MODES},
                segment_steps={m: int(graphs[m][5]) for m in MODES}, outcomes=outcomes,
                legacy_delta_U=b['gain_U']-legacy_result['gain_U'], legacy_order_equal=list(b['order']) == legacy_result['order'],
                audits=3)


def summarize(group):
    hours = {m: [x['median_graph_s'][m] for x in group] for m in MODES}
    delta = [r['legacy_delta_U'] for r in group]
    return dict(parents=len(group), medians_mean_ms={m: 1000*fmean(hours[m]) for m in MODES},
                weighted_reduction=1-sum(hours['cached'])/sum(hours['uncached']),
                mean_paired_reduction=fmean(1-b/a for a, b in zip(hours['uncached'], hours['cached'])),
                slower=sum(b > a for a, b in zip(hours['uncached'], hours['cached'])),
                reused_edges_mean=fmean(x['reused_positive_edges'] for x in group),
                variants_visited={m: sum(r['variants_visited'][m] for r in group) for m in MODES},
                segment_steps={m: sum(r['segment_steps'][m] for r in group) for m in MODES},
                edge_error_max_U=max(r['edge_error_U'] for r in group),
                legacy_up=sum(x > EPS for x in delta), legacy_down=sum(x < -EPS for x in delta),
                legacy_tied=sum(abs(x) <= EPS for x in delta), legacy_delta_mean_U=fmean(delta),
                legacy_delta_min_U=min(delta), legacy_delta_max_U=max(delta),
                legacy_order_equal=sum(r['legacy_order_equal'] for r in group))


def run(output, cpu, smoke):
    process = core.psutil.Process()
    process.cpu_affinity([cpu])
    t, ct = perf_counter(), process_time()
    donors = list(bank())
    if smoke:
        donors = [next(d for d in donors if d['source'] == s) for s in SOURCES]
    expected = 3 if smoke else 42
    if len(donors) != expected:
        raise ValueError('The registered parent count differs from the protocol')
    output.mkdir(parents=True, exist_ok=False)
    core.write(output/'plan.json', dict(pid=process.pid, cpu=process.cpu_affinity(), smoke=smoke,
                                        parents=[(d['bank'], d['source'], d['case'], d['seed']) for d in donors],
                                        arms=MODES, repeats=REPEATS))
    warm = perf_counter()
    evaluate(donors[0], 0, 1)
    warm_s = perf_counter() - warm
    rows = []
    for index, donor in enumerate(donors):
        row = evaluate(donor, index, REPEATS)
        rows.append(row)
        core.write(output/f"{row['name']}.json", row)
        print(row['name'], {m: round(1000*v, 2) for m, v in row['median_graph_s'].items()}, flush=True)
    sources = {s: summarize([r for r in rows if r['source'] == s]) for s in SOURCES}
    phases = {p: {s: summarize(group) for s in SOURCES
                  if (group := [r for r in rows if r['bank'] == p and r['source'] == s])}
              for p in ('switch', 'terminal')}
    gate = all(sources[s]['mean_paired_reduction'] >= .25 for s in ('GH', 'XTW'))
    core.write(output/'summary.json', dict(status='COMPLETE', parents=len(rows), endpoints=2*len(rows),
        audits=sum(r['audits'] for r in rows), warm_s=warm_s, wall_s=perf_counter()-t, cpu_s=process_time()-ct,
        gate=gate, gate_name='mean_paired_reduction_gh_and_xtw_25pct', sources=sources, phases=phases))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=7, choices=[7])
    parser.add_argument('--smoke', action='store_true')
    cli = parser.parse_args()
    run(cli.output, cli.cpu, cli.smoke)
