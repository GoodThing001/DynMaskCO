"""One common 128-step prefix and three audited 64-step feedback branches."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
import sys
import time
import traceback

from fork_engine import NativeAudit,advance,capture,check,deadline_checks,describe,restore,snapshot,phase_deadline
from feedback import apply_feedback,best_source
from runtime_progress import RuntimeProgress


@contextmanager
def evaluate_with(task,evaluate):
    original=task.evaluate
    task.evaluate=evaluate
    try:
        yield
    finally:
        task.evaluate=original


def terminal(task,arm,events,final,origin,**extra):
    from swap_split_core import solution_mileage
    return dict(task=task.identity(),research_arm=arm,history=events,anytime={},
        final=final['score'],routes=final['routes'],
        distance_decomposition=solution_mileage(final['routes'],task.ins['distance'],final['score']['distance_km']),
        timing=dict(budget_s=225,search_finished_s=time.perf_counter()-origin,
                    endpoint_basis='FIXED_ITERATIONS',whole_block_deadline_s=225),
        failure=None,selected_incumbent_in_budget=True,**extra)


def run(root,out,plan):
    from canonical_split_bindings import audit_cell,meter_new
    from canonical_split_entry import produce
    from canonical_split_report import reconstruct
    from canonical_split_runtime import Pools,protection,read,write
    from experiment_scope import Scope,restricted_scope
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    import profit_search
    from xtw_adapter import admit
    from pilot_worker import TailQuota
    from timing_pipeline import create_state,run as economic_run

    began=time.perf_counter()
    runtime=RuntimeProgress(out)
    deadline=began+5180
    quota=Pools(plan['limits'],plan['stage_limits'])
    ledger=dict(load_sessions=0,search_starts=0,complete=0,audited=0,
                prefixes=0,economic_calls=0,blocks=0,branches=0)
    phase,current='load',None
    cells={cell['id']:cell for cell in plan['cells']}

    def progress():
        return dict(phase=phase,current=current,ledger=ledger,quota=quota.snapshot(),elapsed_s=time.perf_counter()-began,
                    runtime=runtime.snapshot())

    @contextmanager
    def ticket(cell):
        nonlocal current
        current=cell['id']
        folder=out/'cells'/current
        folder.mkdir()
        write(out/'progress.json',progress())
        before,meter=quota.snapshot(),meter_new()
        quota.begin(current,domain='online',limits=plan['cell_limits'][cell['arm']])
        bridge=TailQuota(quota)
        ledger['search_starts']+=1
        error,status=None,'FAILED'
        started=time.perf_counter()
        try:
            yield folder,bridge,meter
            status='COMPLETE'
        except BaseException:
            error=traceback.format_exc()
            runtime.finish('FAILED',error)
            raise
        finally:
            for key in ('cache_hit','cache_miss','strict_actual_computation_attempts','independent_computation_attempts'):
                quota.operations[key]+=bridge.operations[key]
            try:
                produce(out,'search',current,before,quota,meter,status=status,error=error,
                        extra=dict(block_id=cell['block_id'],accounting_unit=cell['arm']))
                write(folder/'controller.json',dict(status=status,elapsed_s=time.perf_counter()-started,
                    runtime=runtime.snapshot()),new=True)
            finally:
                quota.end()
        ledger['complete']+=1

    try:
        for name in ('loads','cells','audit'):
            (out/name).mkdir()
        with restricted_scope(Scope.from_dict(read(plan['scope_file']))):
            with protection(60,deadline-5120):
                admit(plan,quota,out)
            phase='search'
            for block in plan['blocks']:
                if time.perf_counter()+225>deadline-100:
                    raise TimeoutError('No complete block and post-audit reserve remaining')
                origin=time.perf_counter()
                block_deadline=origin+225
                prefix_deadline=phase_deadline(origin,110,block_deadline)
                with protection(225,min(block_deadline,deadline-100)):
                    common=cells[block['common_id']]
                    runtime.begin(common['id'],'prefix',128,deadline=prefix_deadline)
                    task=ProfitTask(common['case'],fold=common['fold'],role=common['role'])
                    identity=task.identity()
                    if any(identity.get(key)!=value for key,value in common['task_identity'].items()):
                        raise ValueError('Static task identity differs')
                    nominal=task.model.price*sum(row[3] for row in task.ins['nodes'])
                    with ticket(common) as (folder,bridge,meter),ExitStack() as stack:
                        cached=instrument(task,bridge,meter,stack)
                        cached.cache_clear()
                        base_evaluate=task.evaluate
                        native=NativeAudit(base_evaluate,origin,prefix_deadline)
                        with deadline_checks(profit_search,prefix_deadline,progress=runtime),evaluate_with(task,native):
                            runtime.mark('capture')
                            state=capture(task,block['seed'],prefix_deadline)
                            engine=state['engine']
                            best,cur,trace=advance(engine,state['best'],state['current'],state['selector'],
                                state['accept'],128,native,nominal,prefix_deadline,progress=runtime)
                        ledger['prefixes']+=1
                        selector,accept=state['selector'],state['accept']
                        frozen=snapshot(engine,best,cur,selector,accept)
                        frozen_description=describe(engine,best,cur,selector,accept,nominal)
                        prefix_event=native.events[-1]
                        if abs(nominal-best.objective()-prefix_event['score']['net_benefit_U'])>1e-7:
                            raise ValueError('Internal prefix best and native archive disagree')
                        runtime.mark('current_audit')
                        current_score=base_evaluate(cur.routes,audit=True)
                        check(prefix_deadline)
                        if abs(current_score['net_benefit_U']-(nominal-cur.objective()))>1e-7:
                            raise ValueError('Frozen current audit differs')
                        current_event=dict(routes=cur.routes,score=current_score,
                            elapsed_s=time.perf_counter()-origin,iteration=128,source='FROZEN_CURRENT')
                        runtime.finish('COMPLETE')
                        cached.cache_clear()
                        runtime.begin(common['id'],'economic',0)
                        runtime.mark('economic_pipeline')
                        economic_begin=time.perf_counter()
                        economic_deadline=min(economic_begin+1,block_deadline)
                        if economic_deadline-economic_begin<1:
                            raise TimeoutError('Complete one-second economic window unavailable')
                        ledger['economic_calls']+=1
                        runtime.active['deadline_wall']=economic_deadline
                        pipeline=economic_run(task,prefix_event['routes'],prefix_event['score']['net_benefit_U'],
                            'FULL',bridge,cached,start=origin,window_start=economic_begin,
                            deadline=economic_deadline,state=create_state())
                        check(block_deadline)
                        runtime.finish('COMPLETE')
                        candidate=pipeline['history'][-1] if pipeline['history'] else None
                        if candidate and candidate['score']['net_benefit_U']<=prefix_event['score']['net_benefit_U']+1e-7:
                            raise ValueError('Economic candidate must strictly improve common prefix best')
                        common_final=candidate or prefix_event
                        result=terminal(task,'COMMON',[*native.events,current_event,*pipeline['history']],
                            common_final,origin,prefix_iterations=len(trace),prefix_trace=trace,
                            alns_native_history=native.events,pipeline=pipeline,economic_candidate=candidate,
                            frozen_current=current_event,frozen_state=frozen_description,
                            branch_order=block['branch_order'],block_id=block['id'],
                            economic_window_s=[economic_begin-origin,economic_deadline-origin],
                            prefix_phase=dict(start_s=0,deadline_s=110,finished_s=current_event['elapsed_s']),
                            runtime_phases=[p for p in runtime.phases if p['ticket']==common['id']])
                        write(folder/'terminal.json.gz',result,new=True)
                    for cid in block['branch_ids']:
                        cell=cells[cid]
                        branch_begin=time.perf_counter()
                        branch_deadline=phase_deadline(branch_begin,35,block_deadline)
                        runtime.begin(cell['id'],'branch',64,offset=128,deadline=branch_deadline)
                        with ticket(cell) as (folder,bridge,meter),ExitStack() as stack:
                            cached=instrument(task,bridge,meter,stack)
                            best,cur,selector,accept=restore(engine,frozen,cached)
                            before_feedback=describe(engine,best,cur,selector,accept,nominal)
                            if before_feedback!=frozen_description:
                                raise ValueError('Branch did not restore common frozen state')
                            best,cur,receipt=apply_feedback(best,cur,candidate,nominal,cell['arm'])
                            after_feedback=describe(engine,best,cur,selector,accept,nominal)
                            tracker=NativeAudit(task.evaluate,origin,branch_deadline,events=[prefix_event])
                            with deadline_checks(profit_search,branch_deadline,progress=runtime),evaluate_with(task,tracker):
                                best,cur,trace=advance(engine,best,cur,selector,accept,64,tracker,nominal,
                                    branch_deadline,offset=128,progress=runtime)
                            runtime.finish('COMPLETE')
                            final=best_source(tracker.events,[candidate] if candidate else [])
                            events=[*tracker.events,*([candidate] if candidate else [])]
                            result=terminal(task,cell['arm'],events,final,origin,
                                branch_iterations=len(trace),branch_trace=trace,
                                alns_native_history=tracker.events,economic_candidate=candidate,
                                common_id=common['id'],block_id=block['id'],feedback=receipt,
                                before_feedback=before_feedback,after_feedback=after_feedback,
                                branch_end_state=describe(engine,best,cur,selector,accept,nominal),
                                branch_wall_s=time.perf_counter()-branch_begin,
                                branch_phase=dict(start_s=branch_begin-origin,deadline_s=branch_deadline-origin,
                                                  finished_s=time.perf_counter()-origin),route_cache_cleared=True,
                                runtime_phases=[p for p in runtime.phases if p['ticket']==cell['id']])
                            write(folder/'terminal.json.gz',result,new=True)
                        ledger['branches']+=1
                ledger['blocks']+=1
                write(out/'progress.json',progress())
            phase='post'
            with protection(100,deadline):
                for cell in plan['cells']:
                    current=cell['id']
                    audit_cell(cell,read(out/'cells'/current/'terminal.json.gz'),quota,out)
                    ledger['audited']+=1
                accounting=reconstruct(out,quota.snapshot(),plan)
                if accounting['status']!='PASS':
                    raise ValueError('Mechanism request accounting failed')
            phase,current='complete',None
            write(out/'completion.json',dict(status='COMPLETE',accounting=accounting,**progress()),new=True)
    except BaseException:
        runtime.finish('FAILED',traceback.format_exc())
        write(out/'failure.json',dict(status='NOT_COMPLETE',error=traceback.format_exc(),**progress()),new=True)
        raise
    finally:
        write(out/'progress.json',progress())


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
