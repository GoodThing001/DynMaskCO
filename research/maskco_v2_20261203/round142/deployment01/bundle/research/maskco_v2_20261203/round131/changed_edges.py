"""Price second-layer directed edges incident to at least one new block."""

from fused_seams import (_route_value, append_customer, left_suffix_states, njit, np, price_prefix)


@njit
def price_changed_edges(nodes, roads, params, order, offsets, refs, starts, prefix, suffix, solo_gain,
                wait_bounds, original_block):
    blocks = len(starts) - 1
    longest = np.max(np.diff(offsets))
    levels = np.empty((longest, 2 * longest))
    masses = np.empty((longest, 2 * longest + 1))
    weighted = np.empty_like(masses)
    states = np.empty((longest, 6))
    valid = np.empty(longest, dtype=np.bool_)
    raw_gain = np.full((blocks, blocks), -np.inf)
    chosen = np.zeros((blocks, blocks, 2), dtype=np.int32)
    hard = np.zeros((len(nodes), len(nodes)), dtype=np.int8)
    hard[:, :] = -1
    edge = np.empty(2, dtype=np.int32)
    visited, crossing = 0, 0
    for left in range(blocks):
        if wait_bounds is not None:
            for right in range(blocks):
                raw_gain[left, right] = solo_gain[left] + solo_gain[right]
        for i in range(starts[left], starts[left + 1]):
            a, b = offsets[i], offsets[i + 1]
            left_size = b - a
            tail = order[b - 1]
            left_suffix_states(nodes, roads, params, order, a, b, states, levels, masses, weighted, valid)
            for right in range(blocks):
                if left == right or (original_block[left] >= 0 and original_block[right] >= 0):
                    continue
                for j in range(starts[right], starts[right + 1]):
                    c, d = offsets[j], offsets[j + 1]
                    head = order[c]
                    best = prefix[i, left_size] + prefix[j, d - c]
                    if wait_bounds is not None:
                        saved = roads[tail, 0] + roads[0, head] - roads[tail, head]
                        delay = (roads[0, tail] + roads[tail, head] - roads[0, head]) / params[0] + nodes[tail, 6]
                        optimistic = ((params[4] + params[5] / params[0]) * saved
                                      + params[5] * min(wait_bounds[i, 0], wait_bounds[j, 1])
                                      - params[3] * params[1] * nodes[head, 3] * delay)
                        if best - refs[i] - refs[j] + max(0., optimistic) < raw_gain[left, right] - 1e-6:
                            continue
                    if hard[tail, head] < 0:
                        edge[0], edge[1] = tail, head
                        hard[tail, head] = np.isfinite(_route_value(nodes, roads, params, edge, 2))
                    if hard[tail, head]:
                        visited += 1
                        for k in range(left_size - 1, -1, -1):
                            if not valid[k]:
                                break
                            raw, distance, mass, mass_time, latest, wait = states[k]
                            current = (raw, distance, mass, mass_time, latest, wait)
                            previous = tail
                            base = left_size - k
                            first_feasible = False
                            for l in range(c, d):
                                node = order[l]
                                current = append_customer(node, previous, *current, nodes, roads, params)
                                raw, _, mass, _, latest, wait = current
                                if (mass > params[6] + 1e-7 or latest < nodes[0, 4] - 1e-7
                                        or raw - nodes[node, 6] + wait > nodes[node, 5] + 1e-7):
                                    break
                                pos = base + l - c
                                levels[k, pos] = wait
                                masses[k, pos + 1] = mass
                                weighted[k, pos + 1] = weighted[k, pos] + nodes[node, 3] * wait
                                price = price_prefix(current, node, pos + 1, levels[k], masses[k], weighted[k],
                                                     nodes, roads, params)
                                crossing += 1
                                if not np.isfinite(price):
                                    break
                                first_feasible = True
                                candidate = prefix[i, k] + price + suffix[j, l - c + 1]
                                if candidate > best + 1e-7:
                                    best = candidate
                                previous = node
                            if not first_feasible:
                                break
                    gain = max(0., best - refs[i] - refs[j])
                    if gain > raw_gain[left, right]:
                        raw_gain[left, right] = gain
                        chosen[left, right, 0] = i
                        chosen[left, right, 1] = j
    for a in range(blocks):
        raw_gain[a, a] = 0.
        for b in range(blocks):
            if a != b:
                raw_gain[a, b] -= solo_gain[a] + solo_gain[b]
    return raw_gain, chosen, visited, crossing

