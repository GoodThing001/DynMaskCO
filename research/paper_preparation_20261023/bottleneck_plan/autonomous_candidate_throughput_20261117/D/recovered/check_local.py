"""Check cache separation and request accounting without research data."""
from collections import Counter
from contextlib import contextmanager
from functools import lru_cache
from types import SimpleNamespace
import json
from pathlib import Path

from cache_isolation import counted_route, economic_cache


class Meter:
    def __init__(self):
        self.count = Counter()

    @contextmanager
    def timing(self, name):
        yield


class Quota:
    def __init__(self):
        self.operations = Counter()

    def route(self):
        self.operations['strict_requests'] += 1


def main():
    computations = []

    def oracle(key):
        computations.append(key)
        if key == (-1,):
            raise ValueError('test oracle failure')
        return sum(key)

    cache = lru_cache(maxsize=2)(oracle)
    quota, meter = Quota(), Meter()
    task = SimpleNamespace(route=counted_route(cache, quota, meter))
    task.route((1,)); task.route((2,))
    before = cache.cache_info()
    saved_route = task.route
    with economic_cache(task, cache, quota, meter) as private:
        private.cache_clear()
        assert task.route((1,)) == 1
        assert task.route((1,)) == 1
        assert task.route((3,)) == 3
        assert task.route((4,)) == 4
        private.cache_clear()
        assert cache.cache_info() == before
    assert task.route is saved_route
    assert cache.cache_info() == before
    calls = len(computations)
    assert task.route((1,)) == 1 and task.route((2,)) == 2
    assert len(computations) == calls
    try:
        with economic_cache(task, cache, quota, meter):
            task.route((-1,))
    except ValueError:
        pass
    else:
        raise AssertionError('Expected test oracle failure')
    assert task.route is saved_route
    assert quota.operations['strict_requests'] == 9
    assert meter.count['route_requests'] == 9
    assert meter.count['cache_miss'] == 6
    assert meter.count['cache_hit'] == 3
    assert meter.count['strict_actual_computation_attempts'] == 6
    assert quota.operations['strict_actual_computation_attempts'] == 6
    result = dict(status='PASS', research_data_loaded=False,
        numerical_experiments_started=0, scope='private cache prototype only',
        checks=['cold private cache', 'native-style cache clearing',
                'no shared entry eviction', 'shared LRU counters unchanged',
                'warm ALNS entries retained', 'route binding restored',
                'exception restoration', 'one ticket per request',
                'hits and misses accounted', 'failed computation accounted'])
    Path(__file__).with_name('local_acceptance.json').write_text(
        json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
