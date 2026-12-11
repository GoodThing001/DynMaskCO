"""Specialize only the frozen V1 input, kernel and evaluator dimensions."""

from copy import copy
from functools import lru_cache
import inspect
import math
import re
import shutil
import textwrap
from time import perf_counter

import v1_native


def replace(source, edits):
    for old, new in edits:
        if old not in source:
            raise ValueError(f'Missing frozen size literal: {old}')
        source = source.replace(old, new)
    return source


def specialize(definition, edits, namespace):
    body = replace(textwrap.dedent(inspect.getsource(definition)), edits)
    exec(compile(body, inspect.getsourcefile(definition), 'exec'), namespace)
    return namespace[definition.__name__]


@lru_cache(maxsize=2)
def sized_evaluator(n):
    import profit_core
    import publication_model_v1 as original
    import publication_model_v1_strict as strict

    route = specialize(original.PublicationModel.route,
                       [('i > 100', "i >= len(self.ins['nodes'])")], vars(original).copy())
    solution = specialize(original.PublicationModel.solution,
                          [('len(routes) > 100', f'len(routes) > {n}'),
                           ('range(1, 101)', f'range(1, {n+1})')], vars(original).copy())
    sized_base = type('SizedPublicationModel', (original.PublicationModel,),
                      dict(route=route, solution=solution))
    model = specialize(strict.PublicationModel, [],
                       dict(vars(strict), OriginalPublicationModel=sized_base))
    independent = specialize(profit_core.independent_audit,
                             [('range(1, 101)', f'range(1, {n+1})')],
                             dict(profit_core.independent_audit.__globals__))
    evaluate = specialize(profit_core.ProfitTask.evaluate,
                          [('len(routes) > 100', f'len(routes) > {n}'),
                           ('range(1,101)', f'range(1,{n+1})')],
                          dict(vars(profit_core), independent_audit=independent))
    return model, evaluate


class ProjectionTask:
    def __init__(self, row):
        self.row = row
        self.c, self.condition = row['config'], row['condition']
        self.fold, self.role = 0, 'development'
        nodes = row['nodes']
        points = [r[1:3] for r in nodes]
        self.ins = dict(name=row['case'], nodes=nodes,
                        distance=[[math.dist(a, b) for b in points] for a in points])
        model, self._evaluate = sized_evaluator(row['N'])
        self.model = model(self.ins, self.c, self.condition['profile'], self.condition['minimum_quality'])
        self.route = lru_cache(maxsize=30000)(self.model.route)

    def evaluate(self, routes, *, audit=False):
        return self._evaluate(self, routes, audit=audit)

    def initial(self):
        return tuple(map(tuple, self.row['initial_routes']))


def stage(folder, sizes):
    assets = v1_native.ASSETS
    folder.mkdir()
    for n in sizes:
        directory = folder / f'n{n}'
        directory.mkdir()
        for name in ('calibrated.json', 'block_split.py', 'split_order.cpp'):
            shutil.copyfile(assets / name, directory / name)
        cpp = replace((assets / 'masked_repair.cpp').read_text(encoding='utf-8'),
                      [('constexpr int customers = 100;', f'constexpr int customers = {n};')])
        (directory / 'masked_repair.cpp').write_text(re.sub(r'\b101\b', '(customers + 1)', cpp),
                                                     encoding='utf-8')
        pool = replace((assets / 'pool_search.py').read_text(encoding='utf-8'),
                       [('np.full(201,', f'np.full({2*n+1},'),
                        ('np.arange(1,101', f'np.arange(1,{n+1}')])
        (directory / 'pool_search.py').write_text(pool, encoding='utf-8')


OriginalProvider = v1_native.RepairProvider


@lru_cache(maxsize=2)
def inputs(n):
    import profit_core

    partial = specialize(profit_core.partial_batch,
                         [('range(1,101)', f'range(1,{n+1})'),
                          ('/(100*', f'/({n}*')], vars(profit_core).copy())
    path = v1_native.ASSETS / 'base_inputs.py'
    source = replace(path.read_text(encoding='utf-8'),
                     [('from profit_core import partial_batch,route_edges',
                       'from profit_core import route_edges'),
                      ('range(1,101)', f'range(1,{n+1})'),
                      ('np.zeros((101,101)', f'np.zeros(({n+1},{n+1})'),
                      ('sum()/200', f'sum()/{2*n}')])
    namespace = dict(partial_batch=partial)
    exec(compile(source, str(path), 'exec'), namespace)
    return namespace['BaseInferenceInputs']


class SizedProvider(OriginalProvider):
    def heatmap(self, task, routes, removed, variant, step):
        if self.inputs is None:
            self.inputs = inputs(task.row['N'])(task)
        return super().heatmap(task, routes, removed, variant, step)


@lru_cache(maxsize=2)
def runtime(directory):
    from types import ModuleType

    native = copy(v1_native._ready())
    with v1_native._frozen_imports(compare=ModuleType('compare')):
        native.pool = v1_native.load_module('scale_pool_search', directory / 'pool_search.py')
    native.block = v1_native.load_module('scale_block_split', directory / 'block_split.py')
    native.library = native.pool.library()
    native.block.library()
    return native


def prepare(task, directory, smoke):
    from profit_neural import predict

    n = task.row['N']
    native = copy(runtime(directory))
    native.scope = native.access.Scope('round153-development',
                                      frozenset({(task.fold, task.role, task.ins['name'])}),
                                      frozenset({'initialize', 'infer', 'search'}))
    initial = task.initial()
    started = perf_counter()
    with native.access.restricted_scope(native.scope):
        batch = inputs(n)(task).build(initial, tuple(range(1, 11)))
        if predict(native.model, batch).shape != (n + 1, n + 1):
            raise ValueError('Frozen neural inference output does not cover the projected customers')
        checked = v1_native.qualify(task, initial, native) if smoke else None
    native.setup = dict(native.setup, native_customers=n, size_inference_ready_s=perf_counter()-started,
                        size_qualification=checked)
    return native
