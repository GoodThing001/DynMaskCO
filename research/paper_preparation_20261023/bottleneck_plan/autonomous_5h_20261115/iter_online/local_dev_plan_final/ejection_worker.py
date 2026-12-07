"""Bind iterative SWAP refinement and best55 to the frozen 60-second worker."""
import os
import time
import native_screen
import pilot_worker as worker
import iter_candidate
import xtw_adapter

configure_base=worker.configure_runtime


def configure_runtime(plan):
    import tail_kernel
    worker.ARMS=tuple(plan['cell_limits'])
    worker.budget=lambda cells: {key:plan[key] for key in
        ('limits','stage_limits','cell_limits','post_limits','state_limits')}
    configure_base(plan)
    xtw_adapter.install(plan)

    def polish(task,routes,value,mode,quota,cached,*,start,deadline):
        result=native_screen.native_polish(task,routes,value,'LABELLED',quota,cached,
                                          start=start,deadline=deadline)
        if result['history']:
            endpoint=result['history'][-1]
            routes,value=endpoint['routes'],endpoint['score']['net_benefit_U']
        quota.strict_cap=quota.operations['strict_requests']+800_000
        addon=iter_candidate.polish(task,routes,value,start=start,deadline=deadline,
                                   iterative=mode=='EJECTION')
        result['history'].extend(addon['history'])
        result['gain_U']+=sum(h['gain_U'] for h in addon['history'])
        result.update(arm=mode,elapsed_s=time.perf_counter()-start,
                      late=result['late'] or addon['late'],ejection=addon)
        return result

    tail_kernel.polish=polish


if __name__=='__main__':
    worker.WORKER_SECONDS=int(os.environ['ROUTE_WORKER_SECONDS'])
    worker.POST_SECONDS=int(os.environ['ROUTE_POST_SECONDS'])
    worker.configure_runtime=configure_runtime
    worker.main()
