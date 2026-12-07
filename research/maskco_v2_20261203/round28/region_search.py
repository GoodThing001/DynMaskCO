"""Select one shared spatial eligibility pool inside the unchanged native loop."""

import ast
import inspect
from time import perf_counter

import numpy as np
from spatial_support import spatial_pools

FEATURES = tuple(sorted(("total_mass_kg", "quality_loss_U", "mean_parent_quality", "total_parent_wait_min",
                         "mean_window_width_min", "mean_service_slack_min", "affected_routes", "complete_routes",
                         "mean_pairwise_distance", "mean_nearest_neighbor_distance", "high_quality_loss_mass_kg",
                         "boundary_distance")))
POLICIES = ("native", "spatial_random", "compactness", "quality_exposure")


class RegionSelector:
    def __init__(self, policy, model=None):
        if policy not in (*POLICIES[1:], "neural") or policy == "neural" and model is None:
            raise ValueError("A real scorer or held-day neural artifact is required")
        self.policy, self.model = policy, model
        self.records = []
        self.construction_and_features_s = self.prediction_s = self.selection_s = 0.0

    def __call__(self, task, routes, seed, epoch):
        before = perf_counter()
        rng = np.random.default_rng([seed, epoch, 72352])
        pools = spatial_pools(task, routes, rng)
        X = np.asarray([[pool["pre_action_features"][name] for name in FEATURES] for pool in pools])
        prepared = perf_counter()
        self.construction_and_features_s += prepared - before
        if self.policy == "neural":
            scores = self.model.predict(X)
        elif self.policy == "compactness":
            scores = -X[:, FEATURES.index("mean_pairwise_distance")]
        elif self.policy == "quality_exposure":
            scores = X[:, FEATURES.index("quality_loss_U")]
        else:
            scores = np.zeros(24)
            scores[int(rng.integers(24))] = 1.0
        scored = perf_counter()
        self.prediction_s += scored - prepared
        chosen = int(np.lexsort((np.arange(24), -scores))[0])
        group = np.asarray(pools[chosen]["customers"], dtype=np.int32)
        if group.shape != (40,) or len(np.unique(group)) != 40 or group.min() < 1 or group.max() > 100:
            raise ValueError("Eligibility group must contain forty distinct original customer indices")
        selected = perf_counter()
        self.selection_s += selected - scored
        self.records.append(dict(epoch=epoch, pool_index=chosen, customers=group.tolist(),
                                 parent_routes=[list(route) for route in routes],
                                 source_customer_ids=[task.source_node_ids[i] for i in group],
                                 X12=X.tolist(), scores=np.asarray(scores).tolist(),
                                 construction_and_features_s=prepared - before,
                                 prediction_s=scored - prepared, selection_s=selected - scored))
        return group


def configured_solve(pool, selector):
    source = inspect.getsource(pool.solve)
    anchor = "        batch_rng = np.random.default_rng([seed,epochs,19])"
    if source.count(anchor) != 1:
        raise ValueError("Expected the single original post-bundle RNG boundary")
    addition = "        if not selected:\n            group = region_selector(task,unpack(state),seed,epochs)\n"
    modified = source.replace(anchor, addition + anchor)
    tree = ast.parse(modified)
    loop = next(node for node in ast.walk(tree) if isinstance(node, ast.While))
    inserted = [node for node in loop.body if isinstance(node, ast.If) and ast.unparse(node.test) == "not selected"]
    if len(inserted) != 1:
        raise ValueError("Expected one non-bundle selector intervention")
    loop.body.remove(inserted[0])
    if ast.dump(tree, include_attributes=False) != ast.dump(ast.parse(source), include_attributes=False):
        raise ValueError("An original native statement changed outside the eligibility-pool insertion")
    namespace = dict(pool.solve.__globals__, region_selector=selector)
    exec(compile(modified, str(__file__), "exec"), namespace)
    return namespace["solve"], dict(original_statements_unchanged=True, inserted_nonbundle_call_count=1,
                                    original_mask_rng_untouched=True, independent_stream=["seed", "epoch", 72352])
