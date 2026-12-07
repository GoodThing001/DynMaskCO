"""Serial process forks for paired cache, waiting and injection diagnostics."""
from contextlib import ExitStack, contextmanager
import copy
import os
from pathlib import Path
import signal
import sys
import time
import traceback


@contextmanager
def evaluating(task, tracker):
    old = task.evaluate
    task.evaluate = tracker
    try:
        yield
    finally:
        task.evaluate = old


def advance_until(state, tracker, target, deadline, runtime):
    import profit_search
    from fork_engine import deadline_checks, describe
    engine, best, current = state['engine'], state['best'], state['current']
    selector, accept = state['selector'], state['accept']
    trace = []
    with deadline_checks(profit_search, deadline, progress=runtime):
        while time.perf_counter() < target:
            tracker.iteration = len(trace)+1
            runtime.iteration_start(tracker.iteration)
            try:
                d, r = selector(engine._rng, best, current)
                runtime.mark('destroy')
                destroyed = engine.destroy_operators[d][1](current, engine._rng)
                runtime.mark('repair')
                candidate = engine.repair_operators[r][1](destroyed, engine._rng)
                if time.perf_counter() >= deadline:
                    break
                runtime.mark('accept_and_update')
                best, current, outcome = engine._eval_cand(accept, best, current, candidate)
                selector.update(candidate, d, r, outcome)
                if time.perf_counter() >= deadline:
                    break
            except TimeoutError:
                if time.perf_counter() < deadline:
                    raise
                break
            trace.append(dict(iteration=len(trace)+1, destroy=int(d), repair=int(r),
                candidate_value=float(candidate.objective()), outcome=outcome.name,
                state=describe(engine,best,current,selector,accept,state['nominal']),
                elapsed_s=time.perf_counter()-tracker.origin))
            runtime.iteration_complete(len(trace))
    state.update(best=best, current=current)
    return trace


def make_terminal(task, cell, events, origin, **extra):
    from swap_split_core import solution_mileage
    final = max(events, key=lambda e:e['score']['net_benefit_U'])
    return dict(task=task.identity(), research_arm=cell['arm'], history=events,
        anytime={}, final=final['score'], routes=final['routes'],
        distance_decomposition=solution_mileage(final['routes'],task.ins['distance'],final['score']['distance_km']),
        failure=None, selected_incumbent_in_budget=True,
        timing=dict(budget_s=cell['seconds'],search_finished_s=time.perf_counter()-origin), **extra)


def configure(plan):
    import canonical_split_runtime as rt
    import xtw_adapter
    for attr,key in [('LIMITS','limits'),('STAGES','stage_limits'),('CELL','cell_limits'),
                     ('POST','post_limits'),('STATE_LIMIT','state_limits')]:
        getattr(rt,attr).update(plan[key])
    xtw_adapter.install(plan)


def run(root, out, plan):
    from canonical_split_runtime import Pools,read,write,protection,KEYS
    from canonical_split_entry import produce
    from canonical_split_bindings import meter_new,audit_cell
    from canonical_split_report import reconstruct
    from experiment_scope import Scope,restricted_scope
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    from pilot_worker import TailQuota
    from fork_engine import capture,NativeAudit,describe
    from feedback import apply_feedback
    from timing_pipeline import run as economic_run,create_state
    from runtime_progress import RuntimeProgress
    from xtw_adapter import admit

    start=time.perf_counter(); cpu_start=time.process_time(); deadline=start+plan['worker_s']
    children_cpu=[]
    quota=Pools(plan['limits'],plan['stage_limits'])
    runtime=RuntimeProgress(out)
    ledger=dict(load_sessions=0, prefixes=0, probes=0, branches=0, blocks=0, complete=0, audited=0)
    phase,current='load',None
    cells={c['id']:c for c in plan['cells']}

    def progress():
        write(out/'progress.json',dict(phase=phase,current=current,ledger=ledger,
              elapsed_s=time.perf_counter()-start,quota=quota.snapshot(),runtime=runtime.snapshot()))

    @contextmanager
    def ticket(q,cell):
        before=q.snapshot();meter=meter_new();bridge=TailQuota(q)
        folder=out/'cells'/cell['id'];folder.mkdir()
        q.begin(cell['id'],domain='online',limits=plan['cell_limits'][cell['arm']])
        begun=time.perf_counter();cpu=time.process_time();error=None
        try:
            yield folder,bridge,meter
        except BaseException:
            error=traceback.format_exc()
            runtime.finish('FAILED',error)
            raise
        finally:
            for key in ('cache_hit','cache_miss','strict_actual_computation_attempts','independent_computation_attempts'):
                q.operations[key]+=bridge.operations[key]
            produce(out,'search',cell['id'],before,q,meter,status='FAILED' if error else 'COMPLETE',error=error)
            write(folder/'controller.json',dict(status='FAILED' if error else 'COMPLETE',
                  wall_s=time.perf_counter()-begun,cpu_s=time.process_time()-cpu,runtime=runtime.snapshot()),new=True)
            q.end()

    def fork_ticket(cell, task, frozen, raw_cache, prefix, state_description, candidate, block_deadline):
        cap=5 if cell['arm']=='PROBE' else 35
        if time.perf_counter()+cap>block_deadline:
            raise TimeoutError('Full child protection unavailable')
        usage_path=out/'children'/(cell['id']+'_usage.json')
        before_cache=raw_cache.cache_info()._asdict()
        sys.stdout.flush();sys.stderr.flush()
        pid=os.fork()
        if pid==0:
            runtime.started_wall=time.perf_counter();runtime.started_cpu=time.process_time()
            runtime.phases=[];runtime.active=None;runtime.next_write=runtime.started_wall
            q=Pools(plan['limits'],plan['stage_limits']);ok=False
            try:
                with protection(cap-1,time.perf_counter()+cap-1):
                    with ticket(q,cell) as (folder,bridge,meter),ExitStack() as stack:
                        cached=instrument(task,bridge,meter,stack)
                        actual=describe(frozen['engine'],frozen['best'],frozen['current'],frozen['selector'],frozen['accept'],frozen['nominal'])
                        if actual!=state_description or cached.cache_info()._asdict()!=before_cache:
                            raise ValueError('Fork state or cache differs')
                        origin=time.perf_counter();cpu=time.process_time()
                        initial=dict(prefix,elapsed_s=0.,iteration=0)
                        if cell['arm']=='PROBE':
                            p=prefix['prefix_boundary_s']
                            runtime.begin(cell['id'],'probe',0,deadline=origin+1)
                            import timing_pipeline, filtered_long_tail_exchange
                            with timing_pipeline.bind_attribute(timing_pipeline,'long_tail_exchange',filtered_long_tail_exchange):
                                result=economic_run(task,prefix['routes'],prefix['score']['net_benefit_U'],
                                    'FULL',bridge,cached,start=origin-p,window_start=origin+29-p,deadline=origin+max(0.,30-p),state=create_state()) if p<30 else dict(history=[],records=[],late=False)
                            generation_s=time.perf_counter()-origin if p<30 else 0.
                            candidate=result['history'][-1] if result['history'] else None
                            terminal=make_terminal(task,cell,[initial,*result['history']],origin,
                                economic_candidate=candidate,generation_s=generation_s,prefix_boundary_s=p,pipeline=result,source_state=actual,
                                cache_before=before_cache)
                        else:
                            arm=cell['arm'];packet=candidate;candidate=packet['event'];p=packet['p'];charge=0. if arm=='NATIVE' else packet['c'];origin=origin-p-charge;end=origin+60
                            runtime.begin(cell['id'],'branch',0,deadline=end)
                            if arm in ('ARCHIVE_ONLY','INJECT_BOTH'):
                                cached.cache_clear()
                            cache_after=cached.cache_info()._asdict()
                            injected=None
                            if arm=='INJECT_BOTH':
                                frozen['best'],frozen['current'],injected=apply_feedback(
                                    frozen['best'],frozen['current'],candidate,frozen['nominal'],'RESET_BOTH')
                            events=[initial]
                            if injected and injected['injected']:
                                events.append(dict(candidate,elapsed_s=time.perf_counter()-origin))
                            runtime.mark('continuation')
                            continuation_started=time.perf_counter()-origin
                            tracker=NativeAudit(task.evaluate,origin,end,events=events)
                            with evaluating(task,tracker):
                                trace=advance_until(frozen,tracker,end,end,runtime)
                            native_final=max(e['score']['net_benefit_U'] for e in tracker.events)
                            output_events=list(tracker.events)
                            if arm=='ARCHIVE_ONLY' and candidate is not None:output_events.append(candidate)
                            terminal=make_terminal(task,cell,output_events,origin,native_final_U=native_final,source_state=actual,
                                cache_before=before_cache,cache_after_intervention=cache_after,
                                cache_end=cached.cache_info()._asdict(),feedback=injected,
                                economic_candidate=candidate,trace=trace,completed_iterations=len(trace),
                                continuation_started_s=continuation_started,scientific_window_s=60,prefix_boundary_s=p,charged_generation_s=charge,
                                cpu_s=time.process_time()-cpu)
                        runtime.finish('COMPLETE')
                        terminal.update(counts=dict(meter.count),phase_seconds=dict(meter.seconds))
                        write(folder/'terminal.json.gz',terminal,new=True)
                ok=True
            except BaseException:
                write(out/'children'/(cell['id']+'_failure.json'),dict(error=traceback.format_exc(),runtime=runtime.snapshot()),new=True)
            finally:
                write(usage_path,dict(quota=q.snapshot(),status='COMPLETE' if ok else 'FAILED',
                                     child_cpu_s=time.process_time()),new=True)
                os._exit(0 if ok else 1)
        cutoff=time.perf_counter()+cap
        while True:
            found,status=os.waitpid(pid,os.WNOHANG)
            if found:break
            if time.perf_counter()>=cutoff:
                os.kill(pid,signal.SIGTERM);os.waitpid(pid,0)
                status=1;break
            time.sleep(.05)
        if usage_path.exists():
            quota.merge(cell['id'],read(usage_path)['quota'])
            children_cpu.append(read(usage_path)['child_cpu_s'])
        else:
            raise RuntimeError('Child usage UNKNOWN; stop new starts')
        if status!=0 or read(usage_path)['status']!='COMPLETE':
            raise RuntimeError('Child failed: '+cell['id'])
        if raw_cache.cache_info()._asdict()!=before_cache:
            raise ValueError('Parent cache changed across child')
        if describe(frozen['engine'],frozen['best'],frozen['current'],frozen['selector'],frozen['accept'],frozen['nominal'])!=state_description:
            raise ValueError('Parent search state changed across child')
        ledger['complete']+=1
        return read(out/'cells'/cell['id']/'terminal.json.gz')

    try:
        assert os.sched_getaffinity(0)=={0}
        for name in ('cells','loads','audit','children'):(out/name).mkdir()
        with restricted_scope(Scope.from_dict(read(root/'scope.json'))),protection(plan['worker_s'],deadline):
            with protection(60,time.perf_counter()+60):admit(plan,quota,out)
            phase='search'
            for block in plan['blocks']:
                if time.perf_counter()+180>deadline-plan['post_s']:
                    raise TimeoutError('Full block plus post reserve unavailable')
                block_start=time.perf_counter();block_deadline=block_start+180
                common=cells[block['prefix_id']];current=common['id'];progress()
                with protection(35,block_start+35):
                    with ticket(quota,common) as (folder,bridge,meter),ExitStack() as stack:
                        runtime.begin(common['id'],'prefix',0,deadline=block_start+35)
                        task=ProfitTask(common['case'],fold=0,role='validation')
                        if any(task.identity().get(k)!=v for k,v in common['task_identity'].items()):
                            raise ValueError('Task identity differs')
                        raw_cache=instrument(task,bridge,meter,stack)
                        tracker=NativeAudit(task.evaluate,block_start,block_start+34)
                        with evaluating(task,tracker):
                            frozen=capture(task,block['search_seed'],block_start+34)
                            frozen['nominal']=task.model.price*sum(row[3] for row in task.ins['nodes'])
                            trace=advance_until(frozen,tracker,block_start+plan.get('prefix_target_s',29),block_start+34,runtime)
                        if not trace or trace[-1]['elapsed_s']<plan.get('prefix_target_s',29):
                            raise TimeoutError('Prefix did not reach a complete iteration boundary')
                        if not tracker.events:raise ValueError('No audited prefix')
                        prefix=dict(max(tracker.events,key=lambda e:e['score']['net_benefit_U']),prefix_boundary_s=time.perf_counter()-block_start)
                        description=describe(frozen['engine'],frozen['best'],frozen['current'],frozen['selector'],frozen['accept'],frozen['nominal'])
                        if abs(prefix['score']['net_benefit_U']-description['best_U'])>1e-7:
                            raise ValueError('Prefix archive differs from internal best')
                        runtime.finish('COMPLETE')
                        result=make_terminal(task,common,tracker.events,block_start,trace=trace,
                            source_state=description,cache_before=raw_cache.cache_info()._asdict(),
                            counts=dict(meter.count),phase_seconds=dict(meter.seconds))
                        write(folder/'terminal.json.gz',result,new=True)
                ledger['prefixes']+=1;ledger['complete']+=1
                current=block['probe_id'];progress()
                probe=fork_ticket(cells[current],task,frozen,raw_cache,prefix,description,None,block_deadline)
                candidate=dict(event=probe['economic_candidate'],p=probe['prefix_boundary_s'],c=probe['generation_s']);ledger['probes']+=1
                for cid in block['branch_ids']:
                    current=cid;progress()
                    fork_ticket(cells[cid],task,frozen,raw_cache,prefix,description,candidate,block_deadline)
                    ledger['branches']+=1
                ledger['blocks']+=1;progress()
            from split_diagnostic import run_sources
            run_sources(root,out,plan,quota,ticket,deadline,ledger,runtime)
            phase='post'
            with protection(plan['post_s'],deadline-10):
                for cell in plan['cells']:
                    current=cell['id'];progress()
                    audit_cell(cell,read(out/'cells'/cell['id']/'terminal.json.gz'),quota,out)
                    ledger['audited']+=1
            accounting=reconstruct(out,quota.snapshot(),plan)
            if accounting['status']!='PASS':raise ValueError('Receipt accounting differs')
            phase='complete';current=None;progress()
            write(out/'completion.json',dict(status='COMPLETE',ledger=ledger,accounting=accounting,
                elapsed_s=time.perf_counter()-start,quota=quota.snapshot(),
                parent_cpu_s=time.process_time()-cpu_start,child_cpu_s=sum(children_cpu),
                total_process_tree_cpu_s=time.process_time()-cpu_start+sum(children_cpu)),new=True)
    except BaseException:
        write(out/'failure.json',dict(status='NOT_COMPLETE',phase=phase,current=current,
            ledger=ledger,quota=quota.snapshot(),elapsed_s=time.perf_counter()-start,
            runtime=runtime.snapshot(),error=traceback.format_exc()),new=True)
        raise
    finally:
        progress()


def main(root):
    import json
    plan=json.loads((root/'plan.json').read_text())
    sys.path.insert(0,str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
    configure(plan)
    run(root,root/'outputs',plan)


if __name__=='__main__':main(Path(sys.argv[1]))
