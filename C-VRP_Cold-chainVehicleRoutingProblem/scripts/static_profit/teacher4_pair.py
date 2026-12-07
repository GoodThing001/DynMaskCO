"""Single-factor four-teacher replacement and paired schedule checks."""
import numpy as np

INDICES=(2,74,140,188)


def compare_teacher_rows(control,candidate,indices=INDICES):
    if len(control)!=len(candidate):raise ValueError('teacher count mismatch')
    changed=[i for i,(a,b) in enumerate(zip(control,candidate)) if a!=b]
    if changed!=list(indices):raise ValueError('only the registered teacher records may change')
    for i in changed:
        if control[i]['task']!=candidate[i]['task']:raise ValueError('teacher task/condition changed')
        if candidate[i]['evaluation']['net_benefit_U']<=control[i]['evaluation']['net_benefit_U']:
            raise ValueError('registered replacement must improve the label objective')
    return dict(total=len(control),changed=changed,unchanged=len(control)-len(changed),comparison='direct record equality, no per-row hashes')


def compare_batches(control,candidate,schedule,indices=INDICES):
    changed=0
    for a,b,index in zip(control,candidate,schedule):
        same=all(np.array_equal(a[k],b[k]) for k in a)
        if index not in indices and not same:raise ValueError('unchanged teacher produced a different training batch')
        if not np.array_equal(a['features'],b['features']):raise ValueError('base static features/mask differ')
        changed+=not same
    return dict(compared_steps=len(schedule),unchanged_teacher_steps=sum(i not in indices for i in schedule),
                actual_different_batches=int(changed))
