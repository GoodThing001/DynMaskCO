"""One bounded fixed-state B/R replay. No network, training or outer search."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import copy
import csv
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time
import traceback
from unittest.mock import patch

import numpy as np

from project_paths import WORKSPACE_ROOT as ROOT, EXTENSION_ROOT as E
from experiment_scope import Scope, restricted_scope
import profit_search as B
from profit_core import ProfitTask
from repair_route_reuse import repair_reuse, ReuseInsertionIndex
from economic_shortlist_phaseA import independent_route

CASES = ('r101', 'r201', 'rc101', 'rc201')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def write_table(path, rows):
    if not rows:
        return
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


class ReplayLimits:
    def __init__(self, deadline):
        self.deadline = deadline; self.count = Counter(); self.seconds = defaultdict(float)
        self.active = None; self.unit_requests = 0

    def check(self):
        if time.perf_counter() >= self.deadline:
            raise TimeoutError('900-second replay/postprocessing protection')

    def request(self, name):
        self.check()
        if self.count['route_requests'] >= 250000 or (self.active is not None and self.unit_requests >= 2000):
            raise RuntimeError('fixed request envelope exhausted')
        self.count['route_requests'] += 1
        if self.active is not None:
            self.unit_requests += 1

    @contextmanager
    def timing(self, name):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.seconds[name] += time.perf_counter() - start

    def begin(self, ident):
        self.check()
        if self.active is not None or self.count['repairs_started'] >= 128:
            raise RuntimeError('invalid repair lifetime or count')
        self.active = ident; self.unit_requests = 0; self.count['repairs_started'] += 1


def install_empty_cache(task, limits, trace=False):
    cached = lru_cache(maxsize=30000)(task.model.route)
    task.capture_scores = trace; task.observed_scores = {}; task.latest_evaluation = None
    def route(r):
        limits.request('route_requests')
        result = cached(tuple(r))
        if task.capture_scores:
            task.observed_scores[tuple(r)] = result
        return result
    task.route = route
    evaluate = task.evaluate
    def evaluation(routes, *, audit=False):
        if audit:
            raise RuntimeError('replay uses the separately counted full independent route audit')
        value = evaluate(routes, audit=False); task.latest_evaluation = value
        return value
    task.evaluate = evaluation
    return cached


class Trace:
    def __init__(self, task):
        self.task = task; self.steps = []

    def begin(self, routes):
        self.steps.append(dict(before=[list(r) for r in routes], pending=[]))

    def option(self, routes, customer, choices, regret, index):
        if isinstance(index, ReuseInsertionIndex):
            entries = [e for rid in range(len(routes)) for e in index.route_positions(customer, rid)]
            entries.sort(key=lambda e: (e[1], e[2]))
            top = index.last_top
        else:
            edges = index.edges[index.edges[:, 4] + self.task.ins['nodes'][customer][3] <= 20000]
            if len(edges):
                rid, pos, a, b, _ = edges.T
                priorities = index.heatmap[a, customer] + index.heatmap[customer, b] - index.heatmap[a, b]
                entries = [(-float(p), int(r), int(s), int(x), int(y)) for p, r, s, x, y in zip(priorities, rid, pos, a, b)]
                top = [entries[int(j)] for j in np.lexsort((pos, rid, -priorities))[:index.topk]]
            else:
                entries, top = [], []
        selected = []
        for neg, rid, pos, a, b in top:
            old = routes[rid]; new = old[:pos] + (customer,) + old[pos:]
            score = self.task.observed_scores[new]
            delta = score.net_benefit - self.task.observed_scores[old].net_benefit if score.feasible else None
            selected.append(dict(route=rid, position=pos, a=a, b=b, priority=-neg,
                feasible=bool(score.feasible), delta_U=delta))
        self.steps[-1]['pending'].append(dict(customer=customer,
            eligible=[list(e) for e in entries], global_top8=selected,
            choices=[[float(v), rid, pos, list(route)] for v, rid, pos, route in choices], regret=float(regret)))

    def finish(self, removed, final):
        pending = sorted(removed)
        for i, step in enumerate(self.steps):
            if [r['customer'] for r in step['pending']] != pending:
                raise ValueError('pending customer order changed')
            picked = max((r['regret'], -r['customer'], r['customer'], r['choices'][0]) for r in step['pending'])
            _, _, customer, choice = picked; value, rid, pos, new = choice
            after = [list(r) for r in step['before']]
            if rid == len(after):
                after.append(new)
            else:
                after[rid] = new
            following = self.steps[i + 1]['before'] if i + 1 < len(self.steps) else [list(r) for r in final]
            if after != following:
                raise ValueError('actual insertion trajectory differs from declared regret choice')
            step['selected'] = dict(customer=customer, route=rid, position=pos, delta_U=value)
            step['after'] = after; pending.remove(customer)
        if pending:
            raise ValueError('not all masked customers were inserted')


def compare(left, right, path='trace'):
    if isinstance(left, dict):
        if not isinstance(right, dict) or left.keys() != right.keys():
            raise ValueError('discrete key difference at ' + path)
        for key in left:
            compare(left[key], right[key], path + '.' + str(key))
    elif isinstance(left, (list, tuple)):
        if not isinstance(right, (list, tuple)) or len(left) != len(right):
            raise ValueError('discrete length difference at ' + path)
        for index, (a, b) in enumerate(zip(left, right)):
            compare(a, b, path + '[' + str(index) + ']')
    elif isinstance(left, float):
        if not isinstance(right, (float, int)) or not math.isfinite(right) or abs(left - right) > 1e-7:
            raise ValueError('numeric difference at ' + path + ': ' + repr((left, right)))
    elif type(left) is not type(right) or left != right:
        raise ValueError('discrete difference at ' + path + ': ' + repr((left, right)))


def audit_complete(task, routes, expected, limits, stream, tag):
    if sorted(i for r in routes for i in r) != list(range(1, 101)) or not 0 < len(routes) <= 100 or any(not r for r in routes):
        raise ValueError('independent complete coverage/K failure')
    task.capture_scores = True
    strict = task.evaluate(routes)
    if expected is not None:
        compare(expected, strict, 'terminal_amounts')
    records = []; maximum = 0.
    for rid, route in enumerate(routes):
        actual, error = independent_route(task, tuple(route), task.observed_scores[tuple(route)], limits,
            stream, [tag, rid])
        records.append(actual); maximum = max(maximum, error)
    actual = dict(net_benefit_U=math.fsum(r['net_benefit'] for r in records),
        quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
        distance_km=math.fsum(r['distance'] for r in records),
        refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records),
        used_vehicles=len(routes), minimum_quality=min(r['min_quality'] for r in records))
    for key, value in actual.items():
        maximum = max(maximum, abs(value - strict[key]))
        if abs(value - strict[key]) > 1e-7:
            raise ValueError('independent full amount/quality difference')
    limits.count['complete_states_audited'] += 1
    return dict(status='PASS', tag=tag, routes=len(routes), max_absolute_error=maximum, values=actual)


def actual_inputs(out):
    source = ROOT/'research/paper_preparation_20261023/economic_shortlist_diagnostic_20261024'
    history = E/'results/static_delivery/economic_action_readout_20261025/run01'
    contexts = read(source/'plan.json')['contexts']; old = read(history/'execution.json')
    if contexts != old['contexts'] or len(contexts) != 16 or {c['case'] for c in contexts} != set(CASES):
        raise ValueError('original sixteen contexts changed')
    if any(len(c['removed']) != 10 or len(set(c['removed'])) != 10 or not set(c['removed']) <= set(range(1,101)) for c in contexts):
        raise ValueError('the fixed ten-customer removal envelope changed')
    identity = read(history/'outputs/P1/frozen_identity.json')
    proofs = read(history/'outputs/P1/identity_readout_checks.json')
    if (identity['id'], identity['seed'], identity['steps']) != ('f0_r0', 2000, 1440) or not proofs['passed']:
        raise ValueError('inherited B checkpoint/identity evidence invalid')
    manifest = read(history/'output_manifest.json'); heatmaps = {}; sources = []
    for context in contexts:
        path = history/'outputs/P1/cache'/(context['id']+'.npz')
        expected = manifest[path.relative_to(history).as_posix()]
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('archived B cache changed')
        with np.load(path, allow_pickle=False) as cache:
            logits = cache['B_logits'].copy()
        if logits.shape != (101, 101) or logits.dtype != np.float32 or not np.isfinite(logits).all():
            raise ValueError('original B logits invalid')
        shifted = logits - logits.max(axis=1, keepdims=True)
        heatmaps[context['id']] = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
        sources.append(dict(context=context['id'], case=context['case'], path=str(path),
            member='B_logits', shape=[101, 101], dtype='float32', sha256=expected))
    bases = {case: ProfitTask(case, fold=0, role='train', profile='main_Product1', minimum_quality=.8, value_multiplier=1) for case in CASES}
    save(out/'actual_input_preflight.json', dict(status='PASS_ACTUAL_READS', sources=sources,
        original_plan=str(source/'plan.json'), original_execution=str(history/'execution.json'),
        tasks={c:t.identity() for c,t in bases.items()}, cache_identity=identity,
        read_members_only=['B_logits'], full_model_forwards=0, weight_reads=0, new_labels=0))
    return contexts, heatmaps, bases


def one_repair(context, heat, base, arm, ident, trace_enabled, limits, audit_stream):
    task = copy.copy(base); task.route = None
    partial = B.remove_customers(context['before_routes'], context['removed'])
    trace = Trace(task) if trace_enabled else None
    stats = {}; limits.begin(ident)
    begin = time.perf_counter(); cached = install_empty_cache(task, limits, trace_enabled)
    if trace_enabled and arm == 'B':
        original_index = B.InsertionIndex
        class TracedIndex(original_index):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs); trace.begin(self.routes)
            def options(self, customer):
                choices = super().options(customer)
                priority = choices[0][0] - choices[1][0] if len(choices) > 1 else choices[0][0]
                trace.option(self.routes, customer, choices, priority, self)
                return choices
        with patch.object(B, 'InsertionIndex', TracedIndex):
            result = B.repair(task, partial, context['removed'], heatmap=heat, topk=8, regret=True,
                deadline=limits.deadline, implementation='vectorized', stats=stats, fallback=False)
    elif arm == 'B':
        result = B.repair(task, partial, context['removed'], heatmap=heat, topk=8, regret=True,
            deadline=limits.deadline, implementation='vectorized', stats=stats, fallback=False)
    else:
        result = repair_reuse(task, partial, context['removed'], heatmap=heat, topk=8, regret=True,
            deadline=limits.deadline, stats=stats, trace=trace)
    seconds = time.perf_counter() - begin
    core_requests = limits.unit_requests; core_cache = cached.cache_info()._asdict()
    terminal = task.latest_evaluation
    if trace is not None:
        trace.finish(context['removed'], result)
    audit_start = time.perf_counter()
    proof = audit_complete(task, result, terminal, limits, audit_stream, ident)
    audit_s = time.perf_counter() - audit_start
    cache_info = cached.cache_info()._asdict(); unit_requests = limits.unit_requests; limits.active = None
    cached.cache_clear(); task.observed_scores.clear()
    return dict(id=ident, context=context['id'], case=context['case'], arm=arm, repair_seconds=seconds,
        audit_seconds=audit_s, core_requests=core_requests, total_requests_including_audit=unit_requests,
        cache_core=core_cache, cache_final=cache_info, direct_uncached_model_requests=0,
        stats=stats, final=[list(r) for r in result], values=terminal, audit=proof,
        steps=trace.steps if trace else None)


def execute(out, plan):
    limits = ReplayLimits(time.perf_counter() + 900); records = []; equality = []; sources = []; reference = {}; stage = 'actual_preflight'
    scope = Scope.from_dict(plan['scope'])
    try:
        with restricted_scope(scope), (out/'independent_routes.jsonl').open('x', encoding='utf-8') as audits:
            start = time.perf_counter(); contexts, heatmaps, bases = actual_inputs(out)
            input_s = time.perf_counter() - start
            save(out/'replay_started.json', dict(input_load_seconds=input_s, model_forwards=0, weight_reads=0))
            with (out/'records.jsonl').open('x', encoding='utf-8') as log:
                stage = 'equivalence'
                for ci, context in enumerate(contexts):
                    task = copy.copy(bases[context['case']]); install_empty_cache(task, limits, True)
                    before = tuple(tuple(r) for r in context['before_routes'])
                    with limits.timing('source_audit_seconds'):
                        sources.append(audit_complete(task, before, None, limits, audits, 'source_'+context['id']))
                    pair = {}
                    order = ['B','R'] if ci % 2 == 0 else ['R','B']
                    for arm in order:
                        row = one_repair(context, heatmaps[context['id']], bases[context['case']], arm,
                            context['id']+'_equivalence_'+arm, True, limits, audits)
                        pair[arm] = row
                        export = time.perf_counter(); log.write(json.dumps(row, allow_nan=False)+'\n'); log.flush()
                        limits.seconds['trace_export_seconds'] += time.perf_counter() - export
                        records.append({k:v for k,v in row.items() if k!='steps'})
                    compare(pair['B']['steps'], pair['R']['steps'])
                    compare(pair['B']['final'], pair['R']['final'], 'final_routes')
                    compare(pair['B']['values'], pair['R']['values'], 'final_amounts')
                    reference[context['id']] = (pair['B']['final'], pair['B']['values'])
                    equality.append(dict(context=context['id'], steps=10, pending_sets=55,
                        status='PASS_STEPWISE', discrete_decisions_equal=True))
                    print(json.dumps(dict(phase='equivalence',completed=len(equality),total=16)),flush=True)
                save(out/'equivalence.json',dict(status='PASS_ALL_16',contexts=equality))
                stage = 'timed_replay'
                for ci, context in enumerate(contexts):
                    for repeat in range(3):
                        order = ['B','R'] if (ci+repeat)%2==0 else ['R','B']
                        for arm in order:
                            row=one_repair(context,heatmaps[context['id']],bases[context['case']],arm,
                                context['id']+'_repeat'+str(repeat)+'_'+arm,False,limits,audits)
                            row['repeat']=repeat
                            compare(reference[context['id']][0], row['final'], 'timed_fixed_routes')
                            compare(reference[context['id']][1], row['values'], 'timed_fixed_amounts')
                            records.append(row);log.write(json.dumps(row,allow_nan=False)+'\n');log.flush()
                    print(json.dumps(dict(phase='timed_replay',completed_contexts=ci+1,total=16)),flush=True)
            timings=[]
            for context in contexts:
                med={arm:statistics.median(r['repair_seconds'] for r in records if r['context']==context['id'] and r['arm']==arm and 'repeat' in r) for arm in ('B','R')}
                timings.append(dict(context=context['id'],case=context['case'],B_median_s=med['B'],R_median_s=med['R'],speedup=med['B']/med['R']))
            geom=lambda xs:math.exp(statistics.mean(math.log(x) for x in xs))
            per_case={case:geom([r['speedup'] for r in timings if r['case']==case]) for case in CASES}
            overall=geom([r['speedup'] for r in timings])
            gates=dict(equivalent_16=len(equality)==16,full_128=len(records)==128,
                independent_audit=limits.count['complete_states_audited']==144,overall_15pct=overall>=1.15,
                three_cases_faster=sum(v>1 for v in per_case.values())>=3,no_case_below_095=all(v>=.95 for v in per_case.values()))
            save(out/'independent_verification.json',dict(status='PASS_ALL_144_STATES',
                source_states=len(sources),new_complete_states=len(records),
                independent_routes=limits.count['independent_route_recomputations'],
                maximum_absolute_error=max([p['max_absolute_error'] for p in sources]+[r['audit']['max_absolute_error'] for r in records]),
                source_proofs=sources,new_proofs=[r['audit'] for r in records],
                checks=['coverage','capacity','directed_timeline','continuous_wait','completion_quality','return','amounts']))
            summary=dict(status='COMPLETE',decision='PASS_FIXED_REPLAY_ONLY' if all(gates.values()) else 'STOP_REPAIR_REUSE_REPLAY_RULE',
                gates=gates,overall_speedup=overall,per_case_speedup=per_case,contexts=timings,
                requests=dict(limits.count),seconds=dict(limits.seconds),input_load_seconds=input_s,
                real_replay_seconds=900-(limits.deadline-time.perf_counter()),repairs=128,insertions=1280,
                full_model_forwards=0,weight_reads=0,training_updates=0,outer_searches=0,
                budget=[16,5,4,4],validation_added=0,monitor='PAUSED')
            save(out/'completion.json',summary)
            write_table(out/'paired_timings.csv',timings)
            write_table(out/'raw_repairs.csv',[{k:v for k,v in r.items() if k not in ('steps','final','stats','values','audit','cache_core','cache_final')} | dict(
                stats=json.dumps(r['stats']),cache_core=json.dumps(r['cache_core']),cache_final=json.dumps(r['cache_final'])) for r in records])
            print(json.dumps(dict(status=summary['status'],decision=summary['decision'],overall_speedup=overall,per_case_speedup=per_case)),flush=True)
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        save(out/'completion.json',dict(status='NOT_COMPLETE',stage=stage,error=type(exc).__name__+': '+str(exc),
            requests=dict(limits.count),active_repair=limits.active,active_unit_requests=limits.unit_requests,
            completed_repairs=len(records),equivalent_contexts=len(equality),retry=False))
        raise
