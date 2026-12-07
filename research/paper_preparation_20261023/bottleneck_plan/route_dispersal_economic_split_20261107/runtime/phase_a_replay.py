"""Independent 0.5-second replay of the archived C-arm Split return states."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import datetime as dt
import gzip
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback

from dispersal_core import disperse
from canonical_split_runtime import append, read, write


class ReplayQuota:
    def __init__(self):
        self.strict = 0
        self.independent = 0
        self.operations = Counter()
        self.first_failure = None

    def route(self, n=1):
        if self.strict + n >= 243200000:
            self.first_failure = 'stage A strict protection'
            raise RuntimeError(self.first_failure)
        self.strict += n

    def independent_route(self, n=1):
        if self.independent + n > 10000000:
            self.first_failure = 'independent recomputation protection'
            raise RuntimeError(self.first_failure)
        self.independent += n

    def snapshot(self):
        return dict(stage_a_strict=self.strict, independent=self.independent,
                    operations=dict(self.operations), first_failure=self.first_failure)


def archive_events(source, matrix=None):
    source = Path(source)
    cells = sorted(source.glob('cells/*_C'))
    if len(cells) != 76:
        raise ValueError('76 archived C trajectories required')
    declared = None
    if matrix is not None:
        with Path(matrix).open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        declared = {row['id']: row for row in rows if row['display_arm'] == 'C'}
        if len(rows) != 304 or len(declared) != 76:
            raise ValueError('archived 304 matrix / 76 C identities')
    found = []
    cases = set()
    for directory in cells:
        identity = read(directory / 'identity.json')
        if identity['arm'] != 'S_C' or identity['fold'] != 0 or identity['role'] != 'train' or identity['search_seed'] not in (8200, 8201):
            raise ValueError('archived C role and seed identity')
        case = identity['case']
        if declared is not None:
            row = declared.pop(identity['id'], None)
            if row is None or row['case'] != case or row['geometry'] != identity['geometry'] or int(row['search_seed']) != identity['search_seed']:
                raise ValueError('archived C trajectory/matrix identity')
        cases.add(case)
        terminal = read(directory / 'terminal.json.gz')
        if terminal['failure'] or not terminal['selected_incumbent_in_budget']:
            raise ValueError('archived C terminal failure')
        attempts = {a['iteration']: a for a in terminal['attempts']}
        history = {tuple(tuple(r) for r in item['routes']): item for item in terminal['history']}
        with gzip.open(directory / 'events.jsonl.gz', 'rt', encoding='utf-8') as stream:
            events = [json.loads(line) for line in stream]
        if len(events) != 8:
            raise ValueError('eight C trigger events per source')
        for ordinal, event in enumerate(events, 1):
            if event['ordinal'] != ordinal or event['status'] != 'COMPLETE' or type(event['accepted']) is not bool:
                raise ValueError('C trigger return status missing')
            routes = event['candidate_routes'] if event['accepted'] else event['input_routes']
            score = event['candidate_U'] if event['accepted'] else event['input_U']
            if len([x for route in routes for x in route]) != 100 or sorted(x for route in routes for x in route) != list(range(1, 101)):
                raise ValueError('archived returned complete coverage')
            item = history.get(tuple(tuple(r) for r in routes))
            if item is None or not math.isclose(item['score']['net_benefit_U'], score, rel_tol=0, abs_tol=1e-7):
                raise ValueError('archived return not present in audited history')
            attempt = attempts.get(event['iteration'])
            if attempt is None or attempt['completed_s'] is None or not event['completed_s'] <= attempt['completed_s'] <= 60:
                raise ValueError('archived trigger return timestamp bracket missing')
            # The attempt completion follows hook return. Every known upper bound is
            # below 59.5 s, so the exact logging interval cannot change the 0.5 s cap.
            if attempt['completed_s'] > 59.5:
                raise ValueError('archive cannot establish full 0.5-second return window')
            found.append(dict(source_id=identity['id'], case=case,
                              geometry=identity['geometry'], seed=identity['search_seed'],
                              ordinal=ordinal, iteration=event['iteration'],
                              split_accepted=event['accepted'],
                              returned_s_lower=event['completed_s'],
                              returned_s_upper=attempt['completed_s'],
                              routes=routes, input_U=score))
    if len(found) != 608 or len(cases) != 38 or (declared is not None and declared):
        raise ValueError('608 event / 38 instance archive identity')
    return found


def summarize(records):
    grouped = defaultdict(lambda: defaultdict(list))
    for row in records:
        grouped[row['case'], row['seed']][row['arm']].append(row)
    cases = defaultdict(list)
    for (case, seed), arms in grouped.items():
        if set(arms) != {'M', 'J'} or any(len(arms[arm]) != 8 for arm in arms):
            raise ValueError('paired replay opportunity count')
        geometry = arms['M'][0]['geometry']
        vals = {arm: dict(U=math.fsum(r['improvement_U'] for r in arms[arm]) / 8,
                          depot=math.fsum(r['depot_saving_km'] for r in arms[arm]) / 8)
                for arm in ('M', 'J')}
        cases[case].append((geometry, vals))
    by_case = []
    for case, seeds in cases.items():
        if len(seeds) != 2 or seeds[0][0] != seeds[1][0]:
            raise ValueError('two source seeds per instance')
        by_case.append(dict(case=case, geometry=seeds[0][0],
            M_U=math.fsum(s[1]['M']['U'] for s in seeds) / 2,
            J_U=math.fsum(s[1]['J']['U'] for s in seeds) / 2,
            M_depot_saving_km=math.fsum(s[1]['M']['depot'] for s in seeds) / 2))
    by_geometry = {}
    for geometry, expected in (('RC', 15), ('R', 23)):
        rows = [r for r in by_case if r['geometry'] == geometry]
        if len(rows) != expected:
            raise ValueError('geometry instance count')
        by_geometry[geometry] = dict(M_U=math.fsum(r['M_U'] for r in rows) / expected,
            J_U=math.fsum(r['J_U'] for r in rows) / expected,
            M_minus_J_U=math.fsum(r['M_U'] - r['J_U'] for r in rows) / expected,
            M_depot_saving_km=math.fsum(r['M_depot_saving_km'] for r in rows) / expected,
            M_ge5_cases=sum(r['M_U'] >= 5 for r in rows))
    rc = by_geometry['RC']
    checks = dict(complete=len(records) == 1216,
        RC_M_ge10=rc['M_U'] >= 10,
        RC_M_ge5_cases=rc['M_ge5_cases'] >= 5,
        RC_M_minus_J_positive=rc['M_minus_J_U'] > 0,
        RC_depot_saving_ge10=rc['M_depot_saving_km'] >= 10)
    return dict(status='COMPLETE', decision='PROCEED_STAGE_B' if all(checks.values()) else 'STOP_FIXED_RECIPE',
                checks=checks, by_geometry=by_geometry, by_case=sorted(by_case, key=lambda r:r['case']),
                accepted=Counter(r['arm'] for r in records if r['accepted']),
                truncated=Counter(r['arm'] for r in records if r['truncated']),
                opportunities=len(records))


def run(source, out, project, started_utc):
    scripts = Path(project).resolve() / 'C-VRP_Cold-chainVehicleRoutingProblem' / 'scripts'
    sys.path.insert(0, str(scripts))
    sys.path.insert(0, str(scripts / 'static_profit'))
    from experiment_scope import Scope, restricted_scope
    from profit_core import ProfitTask
    from completion_lookahead_accounting import instrument
    from canonical_split_bindings import meter_new
    from swap_split_core import mileage
    out = Path(out); out.mkdir(parents=True, exist_ok=False)
    quota = ReplayQuota(); records = []; current = None; failure = None
    start = time.perf_counter()
    try:
        matrix = Path(project) / ('research/paper_preparation_20261023/bottleneck_plan/'
            'endpoint_swap_economic_split_20261106/matrix_304_DISABLED.csv')
        events = archive_events(source, matrix)
        scope = Scope('route_dispersal_stage_a', frozenset((0, 'train', e['case']) for e in events),
                      frozenset({'search'}))
        tasks = {}
        with restricted_scope(scope):
            for event_index, event in enumerate(events):
                current = dict(source_id=event['source_id'], ordinal=event['ordinal'])
                key = event['case']
                if key not in tasks:
                    tasks[key] = {arm: ProfitTask(key, fold=0, role='train') for arm in ('M', 'J')}
                order = ('M', 'J') if event_index % 2 == 0 else ('J', 'M')
                for arm in order:
                    task = tasks[key][arm]
                    task.route.cache_clear()
                    meter = meter_new()
                    before = quota.snapshot()
                    current.update(arm=arm, quota_before=before)
                    with ExitStack() as stack:
                        instrument(task, quota, meter, stack)
                        moved = disperse(event['routes'], task, width=16 if arm == 'M' else 1,
                            deadline=float('inf'), requests=lambda: quota.strict,
                            input_U=event['input_U'])
                    original_depot = math.fsum(mileage(tuple(route), task.ins['distance'])[0]
                                               for route in event['routes'])
                    selected_depot = (math.fsum(mileage(tuple(route), task.ins['distance'])[0]
                                                for route in moved['routes'])
                                      if moved['accepted'] else original_depot)
                    row = dict(source_id=event['source_id'], case=key, geometry=event['geometry'],
                        seed=event['seed'], ordinal=event['ordinal'], arm=arm,
                        source_returned_s_upper=event['returned_s_upper'],
                        accepted=moved['accepted'], truncated=moved['truncated'],
                        improvement_U=(moved['candidate_U'] - event['input_U']) if moved['accepted'] else 0.0,
                        depot_saving_km=original_depot - selected_depot,
                        call=moved, usage_delta=dict(stage_a_strict=quota.strict - before['stage_a_strict'],
                            independent=quota.independent - before['independent']),
                        counts=dict(meter.count))
                    records.append(row)
                    append(out / 'replay.jsonl', row)
                if len(records) % 32 == 0:
                    write(out / 'progress.json', dict(completed=len(records), quota=quota.snapshot(),
                        elapsed_s=time.perf_counter() - start, current=current))
                if (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(started_utc)).total_seconds() > 36000 - (18240 + 5400 + 1800):
                    raise TimeoutError('fixed stage B and closure cannot fit')
        summary = summarize(records)
        write(out / 'summary.json', dict(summary, quota=quota.snapshot(),
            elapsed_s=time.perf_counter() - start), new=True)
        return summary
    except BaseException:
        failure = traceback.format_exc()
        write(out / 'failure.json', dict(status='NOT_COMPLETE', current=current,
            raw_error=failure, completed=len(records), quota=quota.snapshot(),
            elapsed_s=time.perf_counter() - start), new=True)
        raise


def main():
    p = argparse.ArgumentParser(); p.add_argument('--source', required=True)
    p.add_argument('--out', required=True); p.add_argument('--project', required=True)
    p.add_argument('--started-utc', required=True)
    a = p.parse_args()
    result = run(a.source, a.out, a.project, a.started_utc)
    print(json.dumps(dict(status=result['status'], decision=result['decision'],
                          by_geometry=result['by_geometry']), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
