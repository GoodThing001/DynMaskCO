"""Twenty-four spatial pools and their parent-only Round25 features."""

import numpy as np

def spatial_pools(task, routes, rng):
    ids = np.arange(1, 101)
    nodes = np.asarray(task.ins["nodes"], dtype=float)
    distances = np.asarray(task.ins["distance"], dtype=float)
    mass, window = nodes[:, 3], nodes[:, 5] - nodes[:, 4]
    quality = np.ones(101)
    waits, slack = np.zeros(101), np.zeros(101)
    for route in routes:
        for node, stop in zip(route, task.route(route).stops):
            quality[node], waits[node], slack[node] = stop["quality"], stop["wait"], nodes[node, 5] - stop["start"]
    loss = task.model.price * mass * (1 - quality)
    late_quality = quality < (1 + task.model.minimum) / 2
    left, right = map(np.asarray, zip(*(arc for route in routes for arc in zip((0, *route), (*route, 0)))))
    arc_distances = distances[left, right]
    tie_break = rng.permutation(100)
    seen, pools = set(), []

    def add(family, members, anchor=None):
        selected = tuple(sorted(map(int, members)))
        if selected in seen:
            return
        seen.add(selected)
        indices = list(selected)
        membership = np.zeros(101, dtype=bool)
        membership[indices] = True
        geometric = distances[np.ix_(indices, indices)]
        nearest = geometric.copy()
        np.fill_diagonal(nearest, np.inf)
        pools.append({
            "pool_index": len(pools), "family": family, "customers": selected,
            "original_customer_ids": [task.source_node_ids[node] for node in selected],
            "anchor": anchor, "anchor_original_customer_id": None if anchor is None else task.source_node_ids[anchor],
            "pre_action_features": {
                "total_mass_kg": float(mass[indices].sum()), "quality_loss_U": float(loss[indices].sum()),
                "mean_parent_quality": float(quality[indices].mean()), "total_parent_wait_min": float(waits[indices].sum()),
                "mean_window_width_min": float(window[indices].mean()), "mean_service_slack_min": float(slack[indices].mean()),
                "affected_routes": sum(bool(membership[list(route)].any()) for route in routes),
                "complete_routes": sum(bool(membership[list(route)].all()) for route in routes),
                "mean_pairwise_distance": float(geometric[np.triu_indices(40, 1)].mean()),
                "mean_nearest_neighbor_distance": float(nearest.min(axis=1).mean()),
                "high_quality_loss_mass_kg": float(mass[membership & late_quality].sum()),
                "boundary_distance": float(arc_distances[membership[left] != membership[right]].sum()),
            },
        })

    for node in rng.permutation(ids):
        anchor = int(node)
        near = ids[np.lexsort((tie_break, distances[anchor, ids]))]
        add("spatial", [anchor, *near[near != anchor][:39]], anchor)
        if len(pools) == 24:
            break
    if len(pools) != 24:
        raise ValueError("Twenty-four different nearest-neighbor pools required")
    return pools
