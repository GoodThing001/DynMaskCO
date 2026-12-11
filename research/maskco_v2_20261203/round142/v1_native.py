"""Execute frozen ORDER_SPLIT with a caller-supplied common starting fleet."""

from contextlib import contextmanager
from copy import copy
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter
from types import ModuleType, SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ASSETS = HERE / "v1"
CHECKPOINT_SHA = "ee7b83ba1deeb89bbb77b075d187a984c21b10d8a1e6e9c3bfde6effab0f726c"


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ASSETS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def _frozen_imports(**modules):
    previous = {name: sys.modules.get(name) for name in modules}
    sys.modules.update(modules)
    try:
        yield
    finally:
        for name, module in previous.items():
            if module is None:
                del sys.modules[name]
            else:
                sys.modules[name] = module


class RepairProvider:
    """The frozen slot worker's MaskCO inference path used by ORDER_SPLIT."""

    def __init__(self, arm, model, distance_only):
        if arm != "ORDER_SPLIT" or distance_only:
            raise ValueError("Expected the native ORDER_SPLIT arm")
        self.model = model
        self.inputs = None
        self.forward_calls = 0
        self.forward_seconds = 0.0

    def heatmap(self, task, routes, removed, variant, step):
        from profit_neural import predict
        import numpy as np

        started = perf_counter()
        if self.inputs is None:
            self.inputs = _asset_modules()[3].BaseInferenceInputs(task)
        logits = predict(self.model, self.inputs.build(routes, removed))
        self.forward_calls += 1
        shifted = logits - logits.max(axis=1, keepdims=True)
        heat = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
        self.forward_seconds += perf_counter() - started
        return heat


@lru_cache(maxsize=1)
def _asset_modules():
    # `compare` is imported by frozen pool_search's standalone campaign CLI.
    # The callable solver receives its runtime through explicit arguments.
    with _frozen_imports(compare=ModuleType("compare")):
        pool = load_module("round142_frozen_pool_search", "pool_search.py")
    block = load_module("round142_frozen_block_split", "block_split.py")
    calibration = load_module("round142_frozen_calibration", "calibration.py")
    inputs = load_module("round142_frozen_base_inputs", "base_inputs.py")
    return pool, block, calibration, inputs


@lru_cache(maxsize=1)
def _ready():
    import jax
    import experiment_scope as access
    import profit_core
    from profit_neural import CompiledPredictor, load_checkpoint, predict
    import run_dev72_clock
    import timed_search

    if jax.default_backend() != "cpu":
        raise ValueError("The frozen V1 comparison requires JAX CPU")
    jax.config.update("jax_default_matmul_precision", "highest")
    timed_search.single_cpu_guard()
    run_dev72_clock.semantic_check(timed_search.SearchClock)

    started = perf_counter()
    pool, block, calibration, _ = _asset_modules()
    library = pool.library()
    block.library()
    native_s = perf_counter() - started

    checkpoint = ASSETS / "f0_r0"
    metadata_path = checkpoint / "checkpoint.json"
    registered = json.loads(metadata_path.read_text(encoding="utf-8"))
    sources = registered["metadata"]["training_tasks"]
    warm_case = "r101"
    scope = access.Scope.from_dict({
        "schema": "static-profit-scope-v1",
        "status": "ACTIVE_ACCESS_POLICY",
        "scope_id": "round142-frozen-v1",
        "operations": ["initialize", "warmup", "infer", "search"],
        "allowed": [{"case": warm_case, "fold": 0, "role": "train"}],
        "artifacts": [{"kind": "checkpoint", "path": str(metadata_path),
                       "sha256": CHECKPOINT_SHA, "tasks": sources}],
    })

    started = perf_counter()
    with access.restricted_scope(scope):
        warm = profit_core.ProfitTask(warm_case, fold=0, role="train")
        batch, _ = profit_core.partial_batch(warm, warm.initial(), tuple(range(1, 11)), "maskco_base")
        trainer, meta = load_checkpoint(checkpoint)
        expected_model = {"variant": "maskco_base", "profile": "maskco_256", "seed": 2000}
        if meta["steps"] != 1440 or meta["model"] != expected_model:
            raise ValueError("Wrong frozen f0_r0 checkpoint")
        model = CompiledPredictor(trainer.model)
        del trainer
        jax.block_until_ready(model.state)
        loaded = perf_counter()
        predict(model, batch)
    finished = perf_counter()
    return SimpleNamespace(pool=pool, block=block, calibration=calibration, library=library,
                           access=access, scope=scope, model=model,
                           setup={"native_load_s": native_s, "checkpoint_load_s": loaded - started,
                                  "warmup_s": finished - loaded, "warmup_case": warm_case,
                                  "checkpoint": "f0_r0", "training_seed": 2000, "updates": 1440,
                                  "jax_version": jax.__version__, "jax_backend": jax.default_backend()})


def prepare(task, initial):
    """Warm libraries and the original frozen model outside the search clock."""
    return _ready()


def _fresh_task(task, initial):
    current = copy(task)
    current.route = lru_cache(maxsize=30000)(current.model.route)
    current.initial = lambda: initial
    return current


def qualify(task, initial, prepared):
    """Compare native route scores and frozen split output with the strict evaluator."""
    audited = _fresh_task(task, tuple(tuple(r) for r in initial))
    orders = tuple(node for route in initial for node in route)
    inputs = prepared.pool.inputs(audited)
    split_fn = prepared.block.library()
    errors = []
    for order in (orders, orders[1:4] + orders[:1] + orders[4:], orders[:5][::-1] + orders[5:]):
        value, routes, _ = prepared.block.split(split_fn, inputs, order)
        expected = audited.evaluate(routes, audit=True)["net_benefit_U"]
        if tuple(node for route in routes for node in route) != order or abs(value - expected) > 1e-6:
            raise ValueError("Frozen native economic partition differs from the strict evaluator")
        errors.append(abs(value - expected))
    return {"status": "PASS", "native_route_checks": prepared.pool.audit_kernel(prepared.library, audited),
            "native_split_checks": len(errors), "maximum_split_score_error_U": max(errors)}


def run(task, initial, seed, seconds, prepared):
    """Record the initial fleet and every incumbent admitted by OnlineClock."""
    import run_dev72_clock

    routes = tuple(tuple(r) for r in initial)
    case = task.ins["name"]

    def task_factory(requested, *, fold, role):
        if (requested, fold, role) != (case, task.fold, task.role):
            raise ValueError("Frozen solver requested a different matched task")
        return _fresh_task(task, routes)

    clocks = []
    original_clock_type = run_dev72_clock.clock_type

    def recording_clock_type(base):
        class RecordingClock(original_clock_type(base)):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                clocks.append(self)

        return RecordingClock

    with (prepared.access.restricted_scope(prepared.scope),
          _frozen_imports(block_split=prepared.block, calibration=prepared.calibration),
          patch.object(run_dev72_clock, "clock_type", recording_clock_type)):
        result = prepared.pool.solve(prepared.library, SimpleNamespace(ProfitTask=task_factory),
                                     SimpleNamespace(RepairProvider=RepairProvider), prepared.model,
                                     case, task.role, seed, "ORDER_SPLIT", seconds)
    clock, = clocks
    result["history"] = [{"routes": event["routes"], "U": event["score"]["net_benefit_U"],
                          "elapsed_s": event["elapsed_s"], "iteration": event["iteration"],
                          "source": event["source"]} for event in clock.events]
    result["elapsed_s"] = result["timing"]["search_finished_s"]
    result["online_budget_s"] = clock.seconds
    result["clock_start_perf_counter"] = clock.start
    result["clock_deadline_perf_counter"] = clock.deadline
    result["setup"] = prepared.setup
    return result
