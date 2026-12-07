"""Optimize prior audited routes within the terminal parents' overlap components."""
from functools import lru_cache
import math
import time

from two_parent_overlap import best_route_mix

EPS = 1e-7


class ComponentDeadline(Exception):
    pass


def cover(columns, customers, *, deadline):
    bit = {c:1 << i for i,c in enumerate(sorted(customers))}
    by_mask = {}
    for r,v in sorted(columns.items()):
        mask = sum(bit[c] for c in r)
        if mask not in by_mask or v > by_mask[mask][0]:
            by_mask[mask] = (v,r)
    by_customer = {b:[(mask,v,r) for mask,(v,r) in by_mask.items() if mask & b] for b in bit.values()}

    @lru_cache(None)
    def visit(rem):
        if time.perf_counter() >= deadline:
            raise ComponentDeadline()
        if not rem:
            return 0.0, ()
        result = -math.inf, ()
        for mask,v,r in by_customer[rem & -rem]:
            if mask & rem == mask:
                q, routes = visit(rem ^ mask)
                if v+q > result[0]:
                    result = v+q, (r,*routes)
        return result

    return visit((1 << len(customers))-1)


def augmented_mix(first, second, extra, benefit, *, deadline):
    pair, pair_U, groups = best_route_mix(first, second, benefit)
    owner = {c:i for i,g in enumerate(groups) for r in g['first_routes'] for c in r}
    pools = [set(g['first_routes']+g['second_routes']) for g in groups]
    for r in extra:
        i = owner[r[0]]
        if all(owner[c] == i for c in r):
            pools[i].add(r)
    out, opened, closed, truncated, improved = [], 0, 0, 0, 0
    for group, pool in zip(groups,pools,strict=True):
        old = group['first_routes'] if group['source']==0 else group['second_routes']
        value = max(group['first_U'],group['second_U'])
        routes = old
        if len(pool)>len(set(group['first_routes']+group['second_routes'])) and group['customers']<=24:
            if time.perf_counter() < deadline:
                opened += 1
                customers = [c for r in old for c in r]
                try:
                    found, rebuilt = cover({r:benefit(r) for r in sorted(pool)}, customers,
                                           deadline=min(deadline,time.perf_counter()+0.035))
                    if time.perf_counter() >= deadline:
                        raise ComponentDeadline()
                    closed += 1
                    if found > value+EPS:
                        routes = rebuilt
                        improved += 1
                except ComponentDeadline:
                    truncated += 1
        out.extend(routes)
    return tuple(sorted(out)), dict(pair_U=pair_U, pool_U=math.fsum(benefit(r) for r in out),
                                    opened=opened, closed=closed, truncated=truncated, improved=improved)
