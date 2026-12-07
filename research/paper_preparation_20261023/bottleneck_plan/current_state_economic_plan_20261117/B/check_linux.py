"""Qualify inherited cache/state and the existing child accounting API."""
from functools import lru_cache
import json
import os
from pathlib import Path
import random
import tempfile


def main():
    from canonical_split_runtime import Pools
    import diagnostic_worker
    root=Path(__file__).resolve().parent
    plan=json.loads((root/'plan.json').read_text())
    diagnostic_worker.configure(plan)
    assert os.name=='posix' and os.sched_getaffinity(0)=={0}
    cache=lru_cache(maxsize=4)(lambda key:sum(key))
    cache((1,));cache((2,));rng=random.Random(7)
    before=(cache.cache_info()._asdict(),rng.getstate())
    with tempfile.TemporaryDirectory(dir=root) as temp:
        path=Path(temp)/'fork.json'
        pid=os.fork()
        if pid==0:
            try:
                assert (cache.cache_info()._asdict(),rng.getstate())==before
                cache.cache_clear();cache((3,));rng.random()
                q=Pools(plan['limits'],plan['stage_limits'])
                q.begin('qualification_child',domain='online',limits=plan['cell_limits']['CONTINUE'])
                q.route();q.end()
                path.write_text(json.dumps(q.snapshot()))
                os._exit(0)
            except BaseException:os._exit(1)
        _,status=os.waitpid(pid,0)
        assert status==0
        assert (cache.cache_info()._asdict(),rng.getstate())==before
        parent=Pools(plan['limits'],plan['stage_limits'])
        parent.merge('qualification_child',json.loads(path.read_text()))
        assert parent.values['core_strict']==1
    print(json.dumps(dict(status='PASS',posix_fork=True,parent_cache_and_rng_unchanged=True,
        child_receipt_merged=True,research_data_loaded=False,numerical_experiments_started=0)))

if __name__=='__main__':main()
