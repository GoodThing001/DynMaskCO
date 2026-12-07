"""Keep economic route queries separate from the live ALNS route cache."""
from contextlib import contextmanager
from functools import lru_cache


def counted_route(cache, quota, meter):
    def route(nodes, *args, **kwargs):
        quota.route()
        meter.count['route_requests'] += 1
        misses = cache.cache_info().misses
        try:
            with meter.timing('route_oracle_inclusive_s'):
                return cache(nodes, *args, **kwargs)
        finally:
            key = 'cache_miss' if cache.cache_info().misses > misses else 'cache_hit'
            meter.count[key] += 1
            quota.operations[key] += 1
            if key == 'cache_miss':
                meter.count['strict_actual_computation_attempts'] += 1
                quota.operations['strict_actual_computation_attempts'] += 1
    return route


@contextmanager
def economic_cache(task, alns_cache, quota, meter):
    """Use a cold private cache for one economic call, preserving ALNS entries."""
    private = lru_cache(**alns_cache.cache_parameters())(alns_cache.__wrapped__)
    previous = task.route
    task.route = counted_route(private, quota, meter)
    try:
        yield private
    finally:
        task.route = previous
        private.cache_clear()
