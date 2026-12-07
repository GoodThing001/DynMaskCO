"""Declared external-task mapping with the frozen route model and task methods."""
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import math
import time
import traceback

CASE = 'xtw_n101_derived'
_installed = False


def mapped_source(path):
    text = Path(path).read_text(encoding='utf-8')
    fields, sections, active = {}, {}, None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.endswith('_SECTION'):
            active = line
            sections[active] = []
        elif line in ('EOF', '-1'):
            continue
        elif active:
            sections[active].append(line.split())
        elif ':' in line:
            key, value = line.split(':', 1)
            fields[key.strip()] = value.strip()
    if fields['NAME'] != 'XTW-n101' or int(fields['DIMENSION']) != 101:
        raise ValueError('fixed XTW-n101 source required')
    coordinates = {int(r[0]): tuple(map(float, r[1:])) for r in sections['NODE_COORD_SECTION']}
    demand = {int(r[0]): float(r[1]) for r in sections['DEMAND_SECTION']}
    service = {int(r[0]): float(r[1]) for r in sections['SERVICE_TIME_SECTION']}
    windows = {int(r[0]): tuple(map(float, r[1:])) for r in sections['TIME_WINDOW_SECTION']}
    if any(set(x) != set(range(1, 102)) for x in (coordinates, demand, service, windows)):
        raise ValueError('complete source IDs required')
    q, h = float(fields['CAPACITY']), windows[1][1]
    if q != 634 or h != 3498 or windows[1][0] != 0 or demand[1] != 0 or service[1] != 0:
        raise ValueError('locked source capacity/horizon/depot differs')
    alpha, beta = 20000 / q, 1440 / h
    nodes = [[i - 1, coordinates[i][0] * beta, coordinates[i][1] * beta,
              demand[i] * alpha, windows[i][0] * beta, windows[i][1] * beta,
              service[i] * beta] for i in range(1, 102)]
    if any(not math.isfinite(v) for row in nodes for v in row):
        raise ValueError('finite mapped fields required')
    return dict(case=CASE, nodes=nodes, source_capacity=q, source_horizon=h,
                demand_scale=alpha, time_coordinate_scale=beta,
                mapping='mass=20000/Q; time,service,coordinates=1440/H; exact Euclidean',
                source_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())


def install(plan):
    global _installed
    if _installed:
        return
    import experiment_scope as scope
    import profit_core as core
    from publication_model_v1_strict import PublicationModel, load_config

    original_identity, original_task = scope.identity, core.ProfitTask
    data_path = Path(plan['paths']['workspace']) / 'derived_instance.json'
    def identity(case, fold, role):
        if case == CASE and type(fold) is int and fold == 0 and role == 'validation':
            return fold, role, case
        return original_identity(case, fold, role)
    scope.identity = identity

    class ExternalTask(original_task):
        def __init__(self, case, *, fold, role, profile='main_Product1', minimum_quality=.8, value_multiplier=1):
            scope.require_case(case, fold, role)
            if (case, fold, role, profile, minimum_quality, value_multiplier) != (CASE, 0, 'validation', 'main_Product1', .8, 1):
                raise ValueError('only the locked external case/condition is authorized')
            raw = data_path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != plan['derived_sha256']:
                raise ValueError('derived task differs from authorized payload')
            data = json.loads(raw)
            rows = data['nodes']
            if len(rows) != 101 or [r[0] for r in rows] != list(range(101)):
                raise ValueError('100 mapped customers in original order required')
            ins = dict(name=CASE, path=str(data_path), nodes=rows,
                       sha256=plan['derived_sha256'], geometry_sha256=plan['derived_geometry_sha256'],
                       distance=[[math.dist(a[1:3], b[1:3]) for b in rows] for a in rows])
            self.c = load_config()
            self.model = PublicationModel(ins, self.c, profile, minimum_quality)
            self.ins, self.fold, self.role = ins, fold, role
            self.condition = dict(profile=profile, minimum_quality=minimum_quality, value_multiplier=value_multiplier)
            self.route = lru_cache(maxsize=30000)(self.model.route)

    def task(case, **kwargs):
        return ExternalTask(case, **kwargs) if case == CASE else original_task(case, **kwargs)
    core.ProfitTask = task
    _installed = True


def admit(plan, quota, out):
    from contextlib import ExitStack
    from canonical_split_entry import meter_new, produce
    from canonical_split_runtime import write
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    before, start, meter = quota.snapshot(), time.perf_counter(), meter_new()
    error, result = None, None
    quota.begin('data_admission', domain='prep', limits=dict(prep_strict=200, independent=100, forward_attempts=0))
    try:
        task = ProfitTask(CASE, fold=0, role='validation')
        routes = tuple((i,) for i in range(1, 101))
        with ExitStack() as stack:
            instrument(task, quota, meter, stack)
            result = task.evaluate(routes, audit=True)
        write(out / 'data_admission.json', dict(status='PASS', task=task.identity(),
              witness='100 mandatory singleton routes', routes=routes, score=result,
              elapsed_s=time.perf_counter()-start), new=True)
    except BaseException:
        error = traceback.format_exc()
        raise
    finally:
        try:
            produce(out, 'load', 'data_admission', before, quota, meter,
                    status='PASS' if result is not None else 'FAILED', error=error,
                    extra=dict(elapsed_s=time.perf_counter()-start, data_role='external_transfer_case'))
        finally:
            quota.end()
