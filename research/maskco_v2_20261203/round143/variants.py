"""Change one factor at a time around the frozen round142 V2 runtime."""

from time import perf_counter
from unittest.mock import patch

import v1_native
import v2_arms as base
from paid_graph_reuse import compose, cyclic_family, exact_terms, finish_graph, pack, pack_variants


def single_layer(task, routes):
    args = pack(task, routes)
    families = tuple(cyclic_family(route) for route in routes)
    layout = pack_variants(families, args[-1])
    terms = exact_terms(*args[:3], *layout[:2])
    graph = finish_graph(args, layout, terms)
    blocks, values, pairs = compose(families, graph, args[-1])
    return tuple(customer for block in blocks for customer in block), pairs, float(values.sum())


def stop_after_first(_, result):
    order, pairs, certificate = result
    return order, certificate, pairs, 0


def prepare(task, initial):
    prepared = base.prepare(task, initial)
    with base.core.operation_scope(task):
        single_layer(task, initial)
    task.route.cache_clear()
    return prepared


def run(task, initial, seed, seconds, arm, prepared, *, started):
    if arm == 'v2':
        return base.run(task, initial, seed, seconds, 'v2', prepared, started=started)
    if arm == 'one_layer':
        with patch.object(base, 'first_layer', single_layer), patch.object(base, 'second_layer', stop_after_first):
            result = base.run(task, initial, seed, seconds, 'v2', prepared, started=started)
        for event in result['history']:
            if event['origin'] == 'two_layer':
                event['origin'] = 'one_layer'
        result['graph']['layers'] = 1
        return result
    if arm == 'earlier_suffix':
        schedule = base.stage_schedule(seconds)
        start_suffix = seconds / 2
        with patch.object(base, 'stage_schedule', lambda _: (start_suffix, *schedule[1:])):
            return base.run(task, initial, seed, seconds, 'v2', prepared, started=started)
    if arm != 'v1_prefix':
        raise ValueError(f'Unregistered arm: {arm}')

    prefix_info = {}

    def use_frozen_prefix(current, common, insertion, configured, deadline, origin):
        model = v1_native.prepare(current, common)
        cap = deadline - perf_counter()
        found = v1_native.run(current, common, seed, cap, model)
        elapsed_offset = found['clock_start_perf_counter'] - origin
        cutoff = deadline - origin
        history = [dict(routes=e['routes'], score={'net_benefit_U': e['U']},
                        global_elapsed_s=elapsed_offset + e['elapsed_s'], iteration=e['iteration'])
                   for e in found['history'] if elapsed_offset + e['elapsed_s'] <= cutoff]
        prefix_info.update(method=found['method'], forwards=found['forwards'], cutoff_s=cutoff,
                           omitted_late_incumbents=len(found['history'])-len(history),
                           selected_s=history[-1]['global_elapsed_s'] if history else None,
                           search_iterations=found['iterations'])
        return dict(history=history, failure=None, selected_incumbent_in_budget=bool(history),
                    iterations=found['iterations'], global_elapsed_s=perf_counter()-origin,
                    timing={'rejected_late_candidates': prefix_info['omitted_late_incumbents']})

    with patch.object(base.core.staged, 'alns_phase', use_frozen_prefix):
        result = base.run(task, initial, seed, seconds, 'v2', prepared, started=started)
    for event in result['history']:
        if event['origin'] == 'alns':
            event['origin'] = 'v1_prefix'
    result['prefix_v1'] = prefix_info
    return result
