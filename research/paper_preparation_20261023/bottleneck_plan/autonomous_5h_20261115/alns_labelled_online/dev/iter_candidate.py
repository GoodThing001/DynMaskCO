"""Compare two-step/two-second SWAP* against bounded continuation."""
from time import perf_counter

import reinsertion
import swap_economic


def polish(task,routes,value,*,start,deadline,iterative):
    rr=reinsertion.polish(task,tuple(map(tuple,routes)),value,0,
                         start=start,deadline=deadline,expanded=True)
    if rr['history']:
        routes,value=rr['history'][-1]['routes'],rr['history'][-1]['score']['net_benefit_U']
    swap_start=perf_counter()
    swap_deadline=deadline if iterative else min(deadline,swap_start+2)
    swap=swap_economic.polish(task,routes,value,start=start,deadline=swap_deadline,
                             max_sweeps=8 if iterative else 2)
    return dict(history=rr['history']+swap['history'],
                counts=dict(route_requests=rr['counts'].get('route_requests',0)+swap['counts'].get('route_requests',0)),
                cuts=rr['cuts']+swap['cuts'],exit=swap['exit'],late=rr['late'] or swap['late'],
                phases=dict(reinsertion=rr,swap=swap),
                swap_start_s=swap_start-start,swap_deadline_s=swap_deadline-start)
