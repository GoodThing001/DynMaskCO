"""Replay archived ALNS58 states under continuous and split economic calls."""
from contextlib import ExitStack
from pathlib import Path
import sys
import time
import traceback


def replay(task,routes,value,recipe,split,quota,cached,*,now=time.perf_counter,sleep=time.sleep,pipeline=None):
    from timing_pipeline import create_state, run
    pipeline=pipeline or run
    origin=now()-58
    usage=create_state()
    history,windows,records=[],[],[]
    late=False
    for index,(begin,end) in enumerate(((58,59),(59,60)) if split else ((58,60),)):
        remaining=origin+begin-now()
        if remaining>0:
            sleep(remaining)
        result=pipeline(task,routes,value,recipe,quota,cached,start=origin,
            window_start=origin+begin,deadline=origin+end,state=usage,now=now)
        for event in result['history']:
            event=dict(event,segment=index)
            history.append(event)
            routes=tuple(map(tuple,event['routes']))
            value=event['score']['net_benefit_U']
        records.extend(dict(record,segment=index) for record in result['records'])
        windows.append({k:v for k,v in result.items() if k not in ('history','records')})
        late=late or result['late']
    return dict(origin=origin,tail=dict(history=history,windows=windows,records=records,state=dict(usage),
        counts=dict(route_requests=sum(usage[k] for k in ('native_strict','long_requests','rr_requests','swap_requests'))),
        cuts=[cut for record in records for cut in record.get('cuts',[])],exit='COMPLETE',late=late,
        split=split,recipe=recipe))


def run(root, out, plan):
    from canonical_split_bindings import audit_cell, meter_new
    from canonical_split_entry import produce
    from canonical_split_report import reconstruct
    from canonical_split_runtime import Pools, protection, read, write
    from experiment_scope import Scope, restricted_scope
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    from swap_split_core import solution_mileage
    from xtw_adapter import admit
    from pilot_worker import TailQuota
    from timing_pipeline import create_state, run as economic_run

    began = time.perf_counter()
    deadline = began + 780
    quota = Pools(plan['limits'], plan['stage_limits'])
    ledger = dict(load_sessions=0,search_starts=0,complete=0,audited=0)
    phase,current = 'load',None

    def state():
        return dict(phase=phase,current=current,ledger=ledger,quota=quota.snapshot(),
                    elapsed_s=time.perf_counter()-began)

    try:
        for name in ('loads','cells','audit'):
            (out/name).mkdir()
        with restricted_scope(Scope.from_dict(read(plan['scope_file']))):
            with protection(30,deadline-750):
                admit(plan,quota,out)
            phase='search'
            for index,cell in enumerate(plan['cells']):
                if deadline-time.perf_counter() < (len(plan['cells'])-index)*2.5+150:
                    raise TimeoutError('Remaining replay and audit reserve cannot fit')
                current=cell['id']
                folder=out/'cells'/current
                folder.mkdir()
                write(out/'progress.json',state())
                before,meter=quota.snapshot(),meter_new()
                quota.begin(current,domain='online',limits=plan['cell_limits'][cell['arm']])
                bridge=TailQuota(quota)
                ledger['search_starts']+=1
                result,error=None,None
                cell_start=time.perf_counter()
                try:
                    with protection(5,deadline-150), ExitStack() as stack:
                        source=read(root/cell['source'])
                        routes=tuple(map(tuple,source['routes']))
                        task=ProfitTask(cell['case'],fold=cell['fold'],role=cell['role'])
                        identity=task.identity()
                        if any(cell['task_identity'].get(k,v)!=v for k,v in identity.items()):
                            raise ValueError('Archived task identity differs')
                        cached=instrument(task,bridge,meter,stack)
                        initial_start=time.perf_counter()
                        initial=task.evaluate(routes,audit=True)
                        if any(abs(v-source['final'][k])>1e-7 for k,v in initial.items()):
                            raise ValueError('Archived incumbent differs')
                        initial_audit_s=time.perf_counter()-initial_start
                        initial_counts=dict(bridge.operations)
                        cached.cache_clear()
                        replayed=replay(task,routes,initial['net_benefit_U'],cell['recipe'],cell['split'],bridge,cached)
                        start=replayed['origin']
                        finished=time.perf_counter()
                        tail=replayed['tail']
                        if any(h['elapsed_s']>60 or h['elapsed_s']<58 or not h['score']['independently_audited']
                               for h in tail['history']):
                            raise ValueError('Late or unaudited pipeline incumbent')
                        history=[dict(routes=routes,score=initial,elapsed_s=58),*tail['history']]
                        final=history[-1]
                        mileage=solution_mileage(final['routes'],task.ins['distance'],final['score']['distance_km'])
                        result=dict(task=identity,research_arm=cell['arm'],history=history,anytime={},
                            final=final['score'],routes=final['routes'],distance_decomposition=mileage,
                            initial_distance=solution_mileage(routes,task.ins['distance'],initial['distance_km']),
                            timing=dict(budget_s=60,replay_budget_s=2,replay_wall_s=finished-(start+58),search_finished_s=finished-start,
                                source_cutoff_s=cell['cutoff_s'],archived_incumbent_s=source['archived_elapsed_s'],
                                initial_audit_outside_replay_s=initial_audit_s),
                            initial_audit_counts=initial_counts,ejection=tail,pipeline=tail,
                            failure=None,selected_incumbent_in_budget=True)
                        write(folder/'terminal.json.gz',result,new=True)
                except BaseException:
                    error=traceback.format_exc()
                    raise
                finally:
                    for key in ('cache_hit','cache_miss','strict_actual_computation_attempts',
                                'independent_computation_attempts'):
                        quota.operations[key]+=bridge.operations[key]
                    try:
                        produce(out,'search',current,before,quota,meter,
                                status='COMPLETE' if result is not None else 'FAILED',error=error)
                        write(folder/'controller.json',dict(status='COMPLETE' if result is not None else 'NOT_COMPLETE',
                            elapsed_s=time.perf_counter()-cell_start),new=True)
                    finally:
                        quota.end()
                ledger['complete']+=1
            phase='post'
            with protection(150,deadline):
                for cell in plan['cells']:
                    current=cell['id']
                    audit_cell(cell,read(out/'cells'/current/'terminal.json.gz'),quota,out)
                    ledger['audited']+=1
                accounting=reconstruct(out,quota.snapshot(),plan)
                if accounting['status']!='PASS':
                    raise ValueError('Schedule accounting failed')
            phase,current='complete',None
            write(out/'completion.json',dict(status='COMPLETE',accounting=accounting,**state()),new=True)
    except BaseException:
        write(out/'failure.json',dict(status='NOT_COMPLETE',error=traceback.format_exc(),**state()),new=True)
        raise
    finally:
        write(out/'progress.json',state())


def main(root,out):
    import json
    plan=json.loads((root/'plan.json').read_text())
    sys.path.insert(0,str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
    import pilot_worker
    import xtw_adapter
    pilot_worker.ARMS=tuple(plan['cell_limits'])
    pilot_worker.budget=lambda cells:{key:plan[key] for key in ('limits','stage_limits','cell_limits','post_limits','state_limits')}
    pilot_worker.configure_runtime(plan)
    xtw_adapter.install(plan)
    run(root,out,plan)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))
