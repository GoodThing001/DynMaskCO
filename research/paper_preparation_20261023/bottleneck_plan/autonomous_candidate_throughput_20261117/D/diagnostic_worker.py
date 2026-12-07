"""Bounded fixed-list throughput diagnosis with complete audit receipts."""
from contextlib import ExitStack, contextmanager
import datetime as dt
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback


def configure(plan):
    import canonical_split_runtime as runtime
    import xtw_adapter
    for attr,key in [('LIMITS','limits'),('STAGES','stage_limits'),('CELL','cell_limits'),
                     ('POST','post_limits'),('STATE_LIMIT','state_limits')]:
        getattr(runtime,attr).update(plan[key])
    xtw_adapter.install(plan)


def run(root,out,plan):
    from canonical_split_runtime import Pools,read,write,protection
    from canonical_split_entry import produce
    from canonical_split_bindings import meter_new,audit_cell
    from canonical_split_report import reconstruct
    from experiment_scope import Scope,restricted_scope
    from ofs_accounting import instrument
    from profit_core import ProfitTask
    from pilot_worker import TailQuota
    from runtime_progress import RuntimeProgress
    from swap_split_core import solution_mileage
    from xtw_adapter import admit
    from diagnostic_core import benchmark,check_deadline

    started=time.perf_counter();cpu_started=time.process_time();deadline=started+plan['worker_s']
    quota=Pools(plan['limits'],plan['stage_limits']);runtime=RuntimeProgress(out)
    ledger=dict(load_sessions=0,complete=0,audited=0,blocks=0)
    phase,current='load',None

    def progress():
        write(out/'progress.json',dict(phase=phase,current=current,ledger=ledger,
              elapsed_s=time.perf_counter()-started,quota=quota.snapshot(),runtime=runtime.snapshot()))

    @contextmanager
    def ticket(cell):
        before=quota.snapshot();meter=meter_new();bridge=TailQuota(quota)
        folder=out/'cells'/cell['id'];folder.mkdir()
        quota.begin(cell['id'],domain='online',limits=plan['cell_limits'][cell['arm']])
        begin=time.perf_counter();cpu=time.process_time();error=None
        try:
            yield folder,bridge,meter
        except BaseException:
            error=traceback.format_exc();runtime.finish('FAILED',error);raise
        finally:
            for key in ('cache_hit','cache_miss','strict_actual_computation_attempts','independent_computation_attempts'):
                quota.operations[key]+=bridge.operations[key]
            try:
                produce(out,'search',cell['id'],before,quota,meter,
                        status='FAILED' if error else 'COMPLETE',error=error)
                write(folder/'controller.json',dict(status='FAILED' if error else 'COMPLETE',
                    wall_s=time.perf_counter()-begin,cpu_s=time.process_time()-cpu,
                    runtime=runtime.snapshot()),new=True)
            finally:
                quota.end()

    try:
        assert os.sched_getaffinity(0)=={plan['runtime']['cpu']}
        for name in ('cells','loads','audit','children'):(out/name).mkdir()
        with restricted_scope(Scope.from_dict(read(root/'scope.json'))),protection(plan['worker_s'],deadline):
            with protection(60,min(deadline,time.perf_counter()+60)):admit(plan,quota,out)
            phase='search'
            for ci,cell in enumerate(plan['cells']):
                remaining=(len(plan['cells'])-ci)*plan['cell_protection_s']+plan['post_s']+30
                if deadline-time.perf_counter()<remaining:
                    raise TimeoutError('Remaining diagnostic cells and audits do not fit')
                current=cell['id'];progress()
                with ticket(cell) as (folder,bridge,meter),ExitStack() as stack:
                    origin=time.perf_counter();cell_deadline=origin+cell['seconds']
                    with protection(plan['cell_protection_s'],min(cell_deadline,deadline-plan['post_s'])):
                        runtime.begin(cell['id'],'fixed_list',0,deadline=cell_deadline)
                        task=ProfitTask(cell['case'],fold=cell['fold'],role=cell['role'])
                        if any(task.identity().get(k)!=v for k,v in cell['task_identity'].items()):
                            raise ValueError('Task identity differs')
                        snapshot=read(root/cell['source_snapshot'])
                        if any(snapshot['task'].get(k)!=v for k,v in cell['task_identity'].items()):
                            raise ValueError('Snapshot task identity differs')
                        routes=tuple(map(tuple,snapshot['routes']))
                        cached=instrument(task,bridge,meter,stack)
                        source_score=task.evaluate(routes,audit=True)
                        if not math.isclose(source_score['net_benefit_U'],snapshot['score']['net_benefit_U'],abs_tol=1e-7,rel_tol=0):
                            raise ValueError('Archived source value differs')
                        events=[dict(routes=routes,score=source_score,elapsed_s=time.perf_counter()-origin,
                                     iteration=0,cause='ARCHIVED_LONG_ENTRY')]
                        diagnostic=benchmark(task,routes,source_score['net_benefit_U'],cached=cached,
                            orders=cell['orders'],deadline=cell_deadline,limit=plan.get('candidate_limit',2000),runtime=runtime)
                        if diagnostic['best_routes'] is not None:
                            score=task.evaluate(diagnostic['best_routes'],audit=True)
                            check_deadline(cell_deadline,time.perf_counter)
                            if not math.isclose(score['net_benefit_U'],diagnostic['best_U'],abs_tol=1e-7,rel_tol=0):
                                raise ValueError('Best complete-solution audit differs')
                            events.append(dict(routes=diagnostic['best_routes'],score=score,
                                elapsed_s=time.perf_counter()-origin,iteration=0,cause='FIXED_LIST_BEST'))
                        check_deadline(cell_deadline,time.perf_counter)
                        write(folder/'diagnostic.json.gz',diagnostic,new=True)
                        final=events[-1]
                        terminal=dict(task=task.identity(),research_arm=cell['arm'],history=events,anytime={},
                            final=final['score'],routes=final['routes'],failure=None,selected_incumbent_in_budget=True,
                            timing=dict(budget_s=cell['seconds'],search_finished_s=time.perf_counter()-origin),
                            distance_decomposition=solution_mileage(final['routes'],task.ins['distance'],final['score']['distance_km']),
                            diagnostic=dict(moves_count=len(diagnostic['moves']),
                                full_domain_enumerated=diagnostic['enumeration']['full_domain_enumerated'],
                                verification=diagnostic['verification'],pair_metrics=diagnostic['pair_metrics'],
                                empty_domain=diagnostic['empty_domain'],best_U=diagnostic['best_U'],
                                passes=[{k:v for k,v in item.items() if k!='verdicts'} for item in diagnostic['passes']],
                                detail_file='diagnostic.json.gz'),
                            source_snapshot=cell['source_snapshot'],source_provenance={k:v for k,v in snapshot.items() if k not in ('routes','score')},
                            counts=dict(meter.count),phase_seconds=dict(meter.seconds))
                        write(folder/'terminal.json.gz',terminal,new=True)
                        runtime.finish('COMPLETE')
                ledger['complete']+=1;ledger['blocks']+=1;progress()
            phase='post'
            with protection(plan['post_s'],deadline-20):
                for cell in plan['cells']:
                    current=cell['id'];progress()
                    audit_cell(cell,read(out/'cells'/cell['id']/'terminal.json.gz'),quota,out)
                    ledger['audited']+=1
            accounting=reconstruct(out,quota.snapshot(),plan)
            expected=len(plan['derived_instances'])+2*len(plan['cells'])
            if accounting['status']!='PASS' or len(accounting['records'])!=expected:
                raise ValueError('Diagnostic request accounting does not close')
            phase='complete';current=None;progress()
            write(out/'completion.json',dict(status='COMPLETE',ledger=ledger,accounting=accounting,
                elapsed_s=time.perf_counter()-started,quota=quota.snapshot(),
                total_process_tree_cpu_s=time.process_time()-cpu_started),new=True)
    except BaseException:
        write(out/'failure.json',dict(status='NOT_COMPLETE',phase=phase,current=current,
            ledger=ledger,quota=quota.snapshot(),elapsed_s=time.perf_counter()-started,
            total_process_tree_cpu_s=time.process_time()-cpu_started,runtime=runtime.snapshot(),
            error=traceback.format_exc()),new=True)
        raise
    finally:
        progress()


def main(root):
    plan=json.loads((root/'plan.json').read_text())
    sys.path.insert(0,str(Path(plan['frozen_root'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'))
    configure(plan)
    run(root,root/'outputs',plan)


if __name__=='__main__':main(Path(sys.argv[1]))
