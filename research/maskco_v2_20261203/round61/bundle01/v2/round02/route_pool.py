"""Generate route-block relocations using only the changed boundary arcs."""

def pool(task, routes, rng):
    distance = task.ins["distance"]
    base = tuple(customer for route in routes for customer in route)
    base_length = distance[0][base[0]] + distance[base[-1]][0]
    base_length += sum(distance[a][b] for a, b in zip(base, base[1:]))
    blocks = tuple(range(len(routes)))
    proposals = {}
    for source, moved in enumerate(routes):
        left = routes[source - 1][-1] if source else 0
        right = routes[source + 1][0] if source + 1 < len(routes) else 0
        removal = distance[left][right] - distance[left][moved[0]] - distance[moved[-1]][right]
        remainder = blocks[:source] + blocks[source + 1:]
        for target in range(len(remainder) + 1):
            if target == source:
                continue
            left = routes[remainder[target - 1]][-1] if target else 0
            right = routes[remainder[target]][0] if target < len(remainder) else 0
            insertion = distance[left][moved[0]] + distance[moved[-1]][right] - distance[left][right]
            order = remainder[:target] + (source,) + remainder[target:]
            proposals[order] = base_length + removal + insertion
    nearest = sorted(proposals, key=lambda order: (proposals[order], tuple(routes[i][0] for i in order)))
    selected = nearest[:8]
    remaining = nearest[8:]
    selected.extend(remaining[index] for index in rng.permutation(len(remaining))[:16 - len(selected)])
    return base, tuple(tuple(customer for block in order for customer in routes[block]) for order in selected)
