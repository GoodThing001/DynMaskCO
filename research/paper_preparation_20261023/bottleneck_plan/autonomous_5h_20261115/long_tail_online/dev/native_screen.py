"""The audited 55/60 integration with a native tail and unchanged baselines."""
from collections import Counter
from pathlib import Path

import pilot_worker as worker

ARMS=('OFS_C','TAIL_PAIR','TAIL_TRIPLE','TAIL_LABELLED','ALNS')
configure_base=worker.configure_runtime


def native_polish(task,routes,value,mode,quota,cached,*,start,deadline):
    import numpy as np
    from native_tail import Native,arm_run

    m=task.model
    cfg=task.c
    native=Native(Path(__file__).with_name('regroup.so'),task.ins['distance'],
                  np.asarray(task.ins['nodes'])[:,3:7],
                  [cfg['routing']['speed_km_per_min'],m.rate,m.minimum,m.price,
                   cfg['money']['distance_U_per_km'],m.cold,cfg['routing']['capacity_kg']])
    operations=Counter()
    try:
        result=arm_run(task,native,cached,routes,value,mode,quota,operations,start=start,deadline=deadline)
        result['late']=bool(operations['late'])
        return result
    finally:
        quota.parent.operations.update(operations)
        if quota.parent.operations['native_prefixes']>114_000_000:
            quota.parent.reject('global native prefix protection')


def configure_runtime(plan):
    worker.ARMS=ARMS
    configure_base(plan)
    import tail_kernel
    tail_kernel.polish=native_polish


def qualify(workspace,plan):
    from native_tail import qualify as check_native
    check_native(workspace)
    worker.qualify(workspace,plan)


if __name__=='__main__':
    worker.WORKER_SECONDS=29_000
    worker.POST_SECONDS=1_800
    worker.configure_runtime=configure_runtime
    worker.main()
