"""Price real native insertion slots and build the preregistered features."""

import argparse
from bisect import bisect_left
import json
from math import isclose
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'data'))
from admission_dev import FreightDevTask

TOLERANCE = 1e-6


class RouteFeatures:
    def __init__(self, task, route, before):
        self.nodes = task.ins['nodes']
        self.distance = task.ins['distance']
        self.speed = task.c['routing']['speed_km_per_min']
        self.capacity = task.c['routing']['capacity_kg']
        self.distance_cost = task.c['money']['distance_U_per_km']
        self.rate, self.price, self.cold = task.model.rate, task.model.price, task.model.cold
        self.route, self.before = route, before
        self.wait, self.mass, self.mass_wait = [0.0], [0.0], [0.0]
        for customer, stop in zip(route, before.stops):
            wait = self.wait[-1] + stop['wait']
            mass = self.nodes[customer][3]
            self.wait.append(wait)
            self.mass.append(self.mass[-1] + mass)
            self.mass_wait.append(self.mass_wait[-1] + mass * wait)

    def slot(self, customer, pos):
        route, dist = self.route, self.distance
        preceding = route[pos - 1] if pos else 0
        following = route[pos] if pos < len(route) else 0
        mass, ready, due, service = self.nodes[customer][3:7]
        detour = dist[preceding][customer] + dist[customer][following] - dist[preceding][following]
        previous_completion = self.before.stops[pos - 1]['completion'] if pos else self.before.departure
        start = max(ready, previous_completion + dist[preceding][customer] / self.speed)
        completion = start + service
        arrival_delay = completion + dist[customer][following] / self.speed - (
            previous_completion + dist[preceding][following] / self.speed)

        # A delay at the next arrival is absorbed by accumulated suffix waits.
        threshold = self.wait[pos] + arrival_delay
        stop = bisect_left(self.wait, threshold, pos + 1)
        stop_count = stop - 1
        mass_delay = (threshold * (self.mass[stop_count] - self.mass[pos])
                      - (self.mass_wait[stop_count] - self.mass_wait[pos]))
        cold_delta = self.cold * max(0.0, threshold - self.wait[-1])
        distance_delta = self.distance_cost * detour
        new_loss = self.price * self.rate * mass * (completion - self.before.departure)
        other_loss = self.price * self.rate * max(0.0, mass_delay)
        gain = self.price * mass - distance_delta - cold_delta - new_loss - other_loss
        return preceding, following, detour, gain, [distance_delta, cold_delta, new_loss, other_loss,
            mass / self.capacity, self.mass[-1] / self.capacity, (self.mass[-1] - self.mass[pos]) / self.capacity,
            self.wait[-1] - self.wait[pos], due - start]


def verify_fixed_departure(task, edited, departure, before_U, physical):
    """Check the proxy arithmetic against direct fixed-clock propagation."""
    clock, previous, distance, quality_value = departure, 0, 0.0, 0.0
    speed = task.c['routing']['speed_km_per_min']
    nodes, arcs = task.ins['nodes'], task.ins['distance']
    for customer in edited:
        arc = arcs[previous][customer]
        distance += arc
        row = nodes[customer]
        clock = max(clock + arc / speed, row[4]) + row[6]
        quality_value += task.model.price * row[3] * (1 - task.model.rate * (clock - departure))
        previous = customer
    distance += arcs[previous][0]
    clock += arcs[previous][0] / speed
    direct = quality_value - task.c['money']['distance_U_per_km'] * distance - task.model.cold * (clock - departure)
    delta = abs(direct - before_U - physical)
    if delta > TOLERANCE:
        raise ValueError(f'Fixed-departure proxy differs from direct propagation by {delta} U')
    return delta


def check_gain(reference, actual, tag):
    if (reference is None) != (actual is None):
        raise ValueError(f'Native/strict feasibility differs at {tag}')
    if actual is None:
        return 0.0
    error = abs(actual - reference)
    if error > TOLERANCE:
        raise ValueError(f'Native/strict utility differs at {tag}: {error} U')
    return error


def jsonl(path):
    with path.open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream]


def collect(source, output):
    start = perf_counter()
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
    receipt = json.loads((source / 'summary.json').read_text(encoding='utf-8'))
    raw = jsonl(source / 'contexts.jsonl')
    if receipt['status'] != 'COMPLETE' or len(raw) != 240 or len({r['context_id'] for r in raw}) != 240:
        raise ValueError('Expected 240 unique native insertion contexts')
    cases = {r['case'] for r in manifest['pools'].values()}
    if len(cases) != 10 or len(manifest['pools']) != 40:
        raise ValueError('Expected ten days and forty parent/pool combinations')
    tasks = {case: FreightDevTask(case) for case in cases}
    counts = dict(contexts=0, slots=0, infeasible_slots=0, native_max_error_U=0.0,
                  proxy_max_error_U=0.0, feasible_proxy_absolute_error_sum_U=0.0,
                  feasible_proxy_max_vs_strict_U=0.0)
    output.mkdir(parents=True, exist_ok=False)
    with (output / 'labels.jsonl').open('x', encoding='utf-8') as stream:
        for ctx in raw:
            parent = manifest['pools'][ctx['pool_id']]
            task = tasks[parent['case']]
            customer = ctx['customer']
            routes = tuple(map(tuple, ctx['partial_routes']))
            pending = ctx['pending']
            if customer not in pending or sorted([i for r in routes for i in r] + pending) != list(range(1, 101)):
                raise ValueError('Native context does not partition visible and pending customers')
            singleton = task.route((customer,))
            if not singleton.feasible:
                raise ValueError('The native singleton fallback must remain feasible')
            slots = []
            if len(ctx['native_route_values_U']) != len(routes):
                raise ValueError('Native partial-route prices differ in coverage')
            native = {(r['route_index'], r['position']): r['gain_U'] for r in ctx['native_slots']}
            counts['native_max_error_U'] = max(counts['native_max_error_U'], check_gain(
                ctx['native_singleton_U'], singleton.net_benefit, (ctx['context_id'], 'singleton')))
            for rid, route in enumerate(routes):
                before = task.route(route)
                if not before.feasible:
                    raise ValueError('Native partial route is infeasible')
                counts['native_max_error_U'] = max(counts['native_max_error_U'], check_gain(
                    ctx['native_route_values_U'][rid], before.net_benefit, (ctx['context_id'], rid)))
                features = RouteFeatures(task, route, before)
                load = task.ins['nodes'][customer][3]
                for node in route:
                    load += task.ins['nodes'][node][3]
                if load > features.capacity + 1e-7:
                    continue
                for pos in range(len(route) + 1):
                    edited = route[:pos] + (customer,) + route[pos:]
                    after = task.route(edited)
                    exact = after.net_benefit - before.net_benefit if after.feasible else None
                    a, b, detour, physical, values = features.slot(customer, pos)
                    counts['native_max_error_U'] = max(counts['native_max_error_U'], check_gain(
                        native.pop((rid, pos)), exact, (ctx['context_id'], rid, pos)))
                    counts['proxy_max_error_U'] = max(counts['proxy_max_error_U'], verify_fixed_departure(
                        task, edited, before.departure, before.net_benefit, physical))
                    if exact is not None:
                        difference = abs(physical - exact)
                        counts['feasible_proxy_absolute_error_sum_U'] += difference
                        counts['feasible_proxy_max_vs_strict_U'] = max(counts['feasible_proxy_max_vs_strict_U'], difference)
                    slots.append(dict(route_index=rid, position=pos, preceding=a, following=b, detour_km=detour,
                                      physical_gain_U=physical, physical_features=values, strict_gain_U=exact))
                    counts['infeasible_slots'] += exact is None
            if native:
                raise ValueError('Native slot coverage differs from strict capacity enumeration')
            row = dict(context_id=ctx['context_id'], pool_id=ctx['pool_id'], case=parent['case'],
                       phase_s=parent['cutoff_s'], pool_index=parent['pool_index'], mode=ctx['mode'], stage=ctx['stage'],
                       step=ctx['step_index'], customer=customer, singleton_U=singleton.net_benefit,
                       native_distance_choice=ctx['native_focal_choice'],
                       partial_route_count=len(routes),
                       actual_customer=ctx['actual_selected_customer'], slots=slots)
            stream.write(json.dumps(row, allow_nan=False) + '\n')
            counts['contexts'] += 1
            counts['slots'] += len(slots)
    counts['feasible_proxy_mean_vs_strict_U'] = counts.pop('feasible_proxy_absolute_error_sum_U') / (
        counts['slots'] - counts['infeasible_slots'])
    (output / 'summary.json').write_text(json.dumps(dict(status='COMPLETE', **counts,
        wall_s=perf_counter()-start), indent=2) + '\n', encoding='utf-8')
    print(json.dumps(counts))


def join(labels, heat_path, output):
    start = perf_counter()
    raw = jsonl(labels / 'labels.jsonl')
    summary = json.loads((labels / 'summary.json').read_text(encoding='utf-8'))
    if summary['status'] != 'COMPLETE' or len(raw) != 240:
        raise ValueError('Insertion labels must be locked before joining model output')
    output.mkdir(parents=True, exist_ok=False)
    with np.load(heat_path, allow_pickle=False) as heat, (output / 'slots.jsonl').open('x', encoding='utf-8') as stream:
        if set(heat.files) != {row['pool_id'] for row in raw}:
            raise ValueError('Frozen heatmap keys differ from the registered pool IDs')
        matrices = {key: heat[key] for key in heat.files}
        if any(h.shape != (101, 101) or not np.isfinite(h).all() for h in matrices.values()):
            raise ValueError('Expected finite native 101 by 101 heatmaps')
        for row in raw:
            matrix, i = matrices[row['pool_id']], row['customer']
            for slot in row['slots']:
                a, b = slot.pop('preceding'), slot.pop('following')
                h = float(matrix[a, i] + matrix[i, b] - matrix[a, b])
                slot['heat_score'] = h
                slot['features'] = [h, *slot.pop('physical_features')]
            stream.write(json.dumps(row, allow_nan=False) + '\n')
    summary.update(heatmaps=len(matrices), join_s=perf_counter()-start)
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--heat', type=Path)
    args = parser.parse_args()
    if args.heat:
        join(args.source, args.heat, args.output)
    else:
        collect(args.source, args.output)
