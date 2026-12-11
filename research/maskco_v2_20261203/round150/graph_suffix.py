"""One strictly priced graph proposal followed by the common tail search."""

from time import perf_counter

import v2_arms as base
from paid_graph_reuse import compose, cyclic_family, exact_terms, finish_graph, pack, pack_variants


def single_order(task, routes):
    args = pack(task, routes)
    families = tuple(cyclic_family(route) for route in routes)
    layout = pack_variants(families, args[-1])
    terms = exact_terms(*args[:3], *layout[:2])
    graph = finish_graph(args, layout, terms)
    blocks, values, pairs = compose(families, graph, args[-1])
    return tuple(node for block in blocks for node in block), float(values.sum()), pairs


def run(task, parent, exact, method, start, deadline):
    candidate = None
    history = []
    with base.core.operation_scope(task):
        now = perf_counter()
        if method != 'pair_v1' and now < deadline:
            if method == 'single_v1':
                order, certificate, _ = single_order(task, parent['routes'])
            else:
                first = base.first_layer(task, parent['routes'])
                order, certificate, _, _ = base.second_layer('cached', first)
            if perf_counter() < deadline:
                priced = exact(task, order)
                checked = perf_counter()
                candidate = dict(routes=priced['routes'], U=priced['strict_U'], elapsed_s=checked-start)
                if candidate['U'] < certificate - base.EPS:
                    raise ValueError('Exact split below the graph lower bound')
                if checked <= deadline and candidate['U'] > parent['U'] + base.EPS:
                    history.append(dict(candidate, origin='graph_suffix'))
                    parent = dict(routes=candidate['routes'], U=candidate['U'], global_elapsed_s=checked-start)
        best, accepted, calls, late = base.call_tail(task,parent,exact,start,deadline,base.proposals)
    history.extend(dict(routes=e['routes'], U=e['U'], elapsed_s=e['global_elapsed_s'],
                        origin='economic_suffix') for e in accepted)
    return dict(candidate=candidate, history=history, best=best, calls=calls, late=late)
