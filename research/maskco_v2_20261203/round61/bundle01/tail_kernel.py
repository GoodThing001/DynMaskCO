import numpy as np
from numba import njit
from time import perf_counter
from jit_alns import EPS as STRICT_EPS, JitOptions, _route_value

EPS = 1e-6


@njit
def tail_scores(nodes, distances, params, order, offsets, references):
    count = squares = 0
    prefix_mass, suffix_mass = np.empty(order.size), np.empty(order.size)
    for route in range(len(references)):
        begin, end = offsets[route], offsets[route + 1]
        cuts = end - begin - 1
        count += cuts
        squares += cuts * cuts
        mass = 0.
        for p in range(begin, end):
            prefix_mass[p] = mass
            mass += nodes[order[p], 3]
        mass = 0.
        for p in range(end - 1, begin - 1, -1):
            mass += nodes[order[p], 3]
            suffix_mass[p] = mass

    size = (count * count - squares) // 2
    moves = np.empty((size, 4), dtype=np.int32)
    distance = np.empty(size)
    economic = np.full(size, -np.inf)
    merged = np.empty(order.size, dtype=np.int32)
    # Leave borderline loads to the canonical, forward-order mass check.
    capacity_cutoff = params[6] + STRICT_EPS + max(1., params[6]) * 1e-10
    index = overloaded = left_infeasible = 0
    for i in range(len(references)):
        a, b = offsets[i], offsets[i + 1]
        for j in range(i + 1, len(references)):
            c, d = offsets[j], offsets[j + 1]
            for k in range(a + 1, b):
                x, y = order[k - 1], order[k]
                for l in range(c + 1, d):
                    z, w = order[l - 1], order[l]
                    moves[index, 0] = i
                    moves[index, 1] = j
                    moves[index, 2] = k - a
                    moves[index, 3] = l - c
                    distance[index] = distances[x, y] + distances[z, w] - distances[x, w] - distances[z, y]
                    if max(prefix_mass[k] + suffix_mass[l], prefix_mass[l] + suffix_mass[k]) > capacity_cutoff:
                        overloaded += 1
                    else:
                        left, right = k - a, l - c
                        merged[:left] = order[a:k]
                        merged[left:left + d - l] = order[l:d]
                        source = _route_value(nodes, distances, params, merged, left + d - l)
                        if np.isfinite(source):
                            merged[:right] = order[c:l]
                            merged[right:right + b - k] = order[k:b]
                            destination = _route_value(nodes, distances, params, merged, right + b - k)
                            economic[index] = source + destination - references[i] - references[j]
                        else:
                            left_infeasible += 1
                    index += 1
    return moves, distance, economic, overloaded, left_infeasible


def pack(task, routes):
    options = JitOptions(task)
    offsets = np.asarray([0, *np.cumsum([len(r) for r in routes])], dtype=np.int32)
    order = np.fromiter((x for r in routes for x in r), dtype=np.int32)
    values = np.array([task.route(r).net_benefit for r in routes])
    return options.nodes, options.distances, options.params, order, offsets, values


def fast_frontier(task, routes):
    return tail_scores(*pack(task, routes))


def proposals(task, routes, method):
    moves, distance, economic, _, _ = fast_frontier(task, routes)
    for index in np.argsort(-(distance if method == 'tail_distance' else economic), kind='stable'):
        i, j, k, l = map(int, moves[index])
        edited = list(routes)
        edited[i] = routes[i][:k] + routes[j][l:]
        edited[j] = routes[j][:l] + routes[i][k:]
        yield tuple(x for route in edited for x in route)

def tail(task,selected,method,exact,started,deadline):
    history=[];calls=0;late=0
    while perf_counter()<deadline:
        order_source=proposals(task,tuple(map(tuple,selected['routes'])),method)
        while perf_counter()<deadline:
            best=None
            for _ in range(16):
                order=next(order_source,None)
                if order is None or perf_counter()>=deadline:
                    break
                row=exact(task,order);calls+=1
                moment=perf_counter()
                if moment>deadline:
                    late+=1
                    break
                if row['strict_U']>selected['U']+EPS and (best is None or row['strict_U']>best['U']+EPS):
                    best=dict(U=row['strict_U'],routes=row['routes'],global_elapsed_s=moment-started,origin=method)
            if best is not None:
                selected=best;history.append(best)
                break
            if order is None:
                return selected,history,calls,late
    return selected,history,calls,late

def evaluate(function, args, route_order, prune):
    order=np.asarray(route_order,dtype=np.int32)
    calls=np.zeros(1,dtype=np.int64);previous=np.full(len(order)+1,-1,dtype=np.int32)
    start=perf_counter()
    value=function(*args,order,len(order),len(args[0]),prune,previous,calls)
    routes=[];end=len(order)
    while end:
        begin=int(previous[end])
        if not 0<=begin<end:
            raise ValueError('The native solver did not produce a full partition')
        routes.append(route_order[begin:end]);end=begin
    return dict(U=value,routes=tuple(reversed(routes)),calls=int(calls[0]),seconds=perf_counter()-start)
