"""Five-slot continuation of the locked economic SWAP* final panel."""
import argparse
from contextlib import ExitStack
import datetime as dt
import hashlib
import json
from pathlib import Path
import signal
import time
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import economic_swap_star_worker as original
from economic_swap_star_worker import accounting, read, save, jsonl, protection, bind_cpu

IDS=[f'V1_final_rc201_4802_{a}' for a in ('G','D','Q','ALNS','B')]


class Quota(original.Quota):
    def __init__(self,ledger,*,limits=None,cells=None,history=None):
        super().__init__(ledger,limits=limits,cells=cells)
        self.history=history
        if history:
            self.core=history['core_strict'];self.post_requests=history['post_closing_strict']
            self.independent=history['independent'];self.forwards=history['forward_attempts']
            self.cells=dict(history['logical_cells']);self.operations.update(history['operations'])
            self.merged=set(history['merged_children'])
            ledger['maskco_forwards']=self.forwards
    def forward(self):
        if self.forwards>=320000:self.reject('320k cumulative MASKCO forward cap')
        self.forwards+=1;self.ledger['maskco_forwards']=self.forwards
    def snapshot(self):
        result=super().snapshot()
        result['active_attempt_first_failure']=self.first_failure
        if self.history:
            result['first_failure']=self.history['first_failure']
            result['historical_failure_context']=self.history['failure_context']
            result['historical_first_failure']=self.history['first_failure']
        return result


def inherited(plan):
    locked=read(Path(plan['workspace'])/'locked_selection.json')
    if locked['selected']!='V1' or locked['pair_limit']!=8:raise ValueError('locked V1/K8 differs')
    index=read(Path(plan['workspace'])/'inherited_index.json')
    if len(index)!=175 or len({r['id'] for r in index})!=175:raise ValueError('175 distinct successful slots required')
    for item in index:
        path=Path(item['remote_path'])
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('inherited receipt differs: '+item['id'])
    if any(i in {r['id'] for r in index} for i in IDS):raise ValueError('resume would repeat successful slot')
    cells=locked['configuration']['locked_matrices']['final_V1'][-5:]
    if [r['id'] for r in cells]!=IDS or cells!=original.matrix('V1',True)[-5:]:raise ValueError('five-slot order differs')
    return index,cells,locked


def regress(plan,out):
    out.mkdir(parents=True,exist_ok=False)
    history=read(Path(plan['workspace'])/'historical_quota.json')
    q=Quota({},history=history);q.begin_cell(IDS[0])
    assert q.cell_requests==1111837 and q.limits['cell_core_strict']-q.cell_requests==28888163
    assert q.remaining()==dict(core_strict=414381195,post_closing_strict=3888196,independent=3511601,total=421780992)
    q.route();assert q.cell_requests==1111838
    q.end_cell();allocation=q.child_request(IDS[3]);assert allocation['limits']['core_strict']==414381194
    assert allocation['prior_cell_core']==0
    q.forwards=319999;q.forward()
    try:q.forward()
    except RuntimeError:pass
    else:raise AssertionError('forward protection absent')
    assert q.snapshot()['first_failure']==history['first_failure']
    assert q.snapshot()['active_attempt_first_failure']=='320k cumulative MASKCO forward cap'
    index,cells,locked=inherited(plan)
    (out/'diagnostics').mkdir()
    clock=SimpleNamespace(events=[dict(routes=[[1]],score=dict(net_benefit_U=1))],failure='fixture',elapsed=lambda:0.)
    accounting.persist_child(out,cells[0],q,clock,original.Meter(),status='FAILED',error='data-free persistence fixture')
    state=read(out/'diagnostics'/(IDS[0]+'_child_state.json'))
    assert state['history']==clock.events and state['quota']['core_strict']==385618806
    save(out/'regression.json',dict(status='PASS_RESUME_INTERFACE',checks=['cumulative pools and logical cell','remaining child allocation',
        '175 successful slots skipped','locked V1 and five-slot order','historical failure retained and failure persistence'],
        real_searches=0,forwards=0,real_route_evaluations=0,old_tests_rerun=0,real_B_rebuilds=0))


def run(plan,out):
    from experiment_scope import Scope,restricted_scope
    begin=time.perf_counter();deadline=begin+(dt.datetime.fromisoformat(plan['worker_deadline_utc'])-dt.datetime.now(dt.timezone.utc)).total_seconds()
    h=read(Path(plan['workspace'])/'historical_quota.json')
    ledger=dict(maskco_forwards=300000,search_units_started=176,search_units_complete=175,new_starts=0,new_complete=0,
        load_seconds=0.,post_seconds=0.,resource_wait_seconds=0.,training=0,fits=0,new_labels=0,integration_rebuilds=0)
    quota=Quota(ledger,history=h);progress=original.progress_recorder(out,begin)
    guard=original.CapacityGuard(out,deadline);telemetry=None;gpu_start=None;stage='inheritance'
    def fail_capacity(*_):raise RuntimeError(guard.failure or 'owned resource protection')
    signal.signal(signal.SIGUSR1,fail_capacity);guard.thread.start()
    try:
        with protection(max(.001,deadline-begin),deadline):
            index,cells,locked=inherited(plan);save(out/'inherited_index.json',index);save(out/'locked_selection.json',locked)
            stage='admission';waiting=time.perf_counter()
            while True:
                resource=original.resource_probe(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);jsonl(out/'admission.jsonl',resource)
                if original.resource_admitted(resource) and resource['gpu_uuid']==plan['runtime']['gpu_uuid']:break
                if time.perf_counter()-waiting>=plan['remaining_time']['wait_s']:raise RuntimeError('WAITING_RESOURCE_LIMIT')
                time.sleep(min(60,plan['remaining_time']['wait_s']-(time.perf_counter()-waiting)))
            ledger['resource_wait_seconds']=time.perf_counter()-waiting
            telemetry=original.Telemetry(plan['runtime']['cpu'],plan['runtime']['gpu_index'],out);telemetry.thread.start()
            with restricted_scope(Scope.from_dict(read(Path(plan['workspace'])/'scope.json'))):
                gpu_start=time.perf_counter()
                with protection(plan['remaining_time']['GPU_s'],deadline):
                    stage='load_and_JIT';started=time.perf_counter();progress('load_begin')
                    with protection(plan['remaining_time']['load_s'],deadline):
                        import jax
                        from profit_neural import CompiledPredictor,parameter_digest
                        from profit_core import ProfitTask
                        jax.config.update('jax_default_matmul_precision','highest');(out/'frozen').mkdir()
                        model,digest=original.load_frozen(plan,out/'frozen');predictor=CompiledPredictor(model)
                        if digest!=locked['frozen_digest']:raise ValueError('checkpoint digest differs')
                        context=next(c for c in locked['configuration']['integration_contexts'] if c['case']=='rc201')
                        task=ProfitTask('rc201',fold=0,role='train');meter=original.Meter()
                        with ExitStack() as stack:
                            accounting.instrument(task,quota,meter,stack)
                            original.Provider('B',predictor,quota,meter).heatmap(task,context['routes'],context['removed'],'maskco_base',0)
                        save(out/'warmup.json',dict(counts=dict(meter.count),quota=quota.snapshot(),real_B_rebuilds=0,searches=0))
                    ledger['load_seconds']=time.perf_counter()-started;progress('load_complete',ledger=ledger.copy())
                    folder=out/'V1_final';folder.mkdir()
                    for name in ('cells','candidates','actions','diagnostics'):(folder/name).mkdir()
                    save(folder/'matrix.json',cells);results=[]
                    for cell in cells:
                        stage=cell['id'];telemetry.check()
                        if ledger['search_units_started']>=181 or ledger['new_starts']>=5:raise RuntimeError('181 cumulative launch cap')
                        ledger['search_units_started']+=1;ledger['new_starts']+=1;progress('cell_begin',id=cell['id'],ledger=ledger.copy())
                        with protection(75,deadline):
                            if cell['arm']=='ALNS':
                                result=accounting.launch_child(cell,quota,folder,original.alns_environment(plan),Path(__file__).resolve())
                            else:result=original.solve_neural(cell,predictor,quota,folder)
                        results.append(result);ledger['search_units_complete']+=1;ledger['new_complete']+=1
                        progress('cell_complete',id=cell['id'],U=result['final']['net_benefit_U'],quota=quota.snapshot(),ledger=ledger.copy())
                    final_old=[read(Path(row['remote_path'])) for row in index if row['panel']=='V1_final']
                    all_final=final_old+results
                    if len(all_final)!=60:raise ValueError('final matrix incomplete')
                    for case in original.CASES:
                        for seed in (4800,4801,4802):
                            block=[r for r in all_final if r['case']==case and r['seed']==seed]
                            if len(block)!=5 or any(r['history'][0]['routes']!=block[0]['history'][0]['routes'] for r in block):raise ValueError('common initialization differs')
                    stage='final_audit';started=time.perf_counter()
                    states=[dict(case=r['case'],routes=e['routes'],score=e['score']) for r in all_final for e in r['history']]
                    states += [dict(case=r['case'],routes=r['routes'],score=r['final']) for r in all_final]
                    try:
                        with protection(plan['remaining_time']['post_s'],deadline):proof=original.audit_states(states,quota,folder,'independent_verification')
                    finally:ledger['post_seconds']+=time.perf_counter()-started
                    final=original.aggregate(all_final,proof);save(folder/'summary.json',final)
                    if parameter_digest(model)!=digest:raise RuntimeError('frozen parameters changed')
                    decision=('STOP_ECONOMIC_SWAP_STAR_TWO_VERSION_RULE' if not final['business_pass'] else
                        'STOP_MASKCO_SWAP_STAR_GUIDANCE_RULE' if not final['guidance_pass'] else 'PASS_ECONOMIC_MASKCO_SWAP_STAR_RULE')
                    ledger.update(worker_wall_seconds=time.perf_counter()-begin,GPU_allocated_seconds=time.perf_counter()-gpu_start)
                    save(out/'completion.json',dict(status='COMPLETE',selected='V1',decision=decision,final=final,ledger=ledger,
                        quota=quota.snapshot(),historical_quota=h,frozen_digest_before=digest,frozen_digest_after=parameter_digest(model)))
                    progress('complete',decision=decision,ledger=ledger.copy())
    except BaseException as exc:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        ledger.update(worker_wall_seconds=time.perf_counter()-begin,GPU_allocated_seconds=None if gpu_start is None else time.perf_counter()-gpu_start)
        save(out/'completion.json',dict(status='NOT_COMPLETE',phase=stage,error=type(exc).__name__+': '+str(exc),ledger=ledger,
            quota=quota.snapshot(),historical_quota=h))
        raise
    finally:
        guard.close()
        if telemetry is not None:telemetry.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--alns',type=Path);p.add_argument('--regress',action='store_true');args=p.parse_args()
    if args.alns:
        with patch.object(accounting,'Quota',Quota),patch.object(accounting,'solve_classical',original.solve_classical):
            accounting.child_main(read(args.alns),args.out)
        return
    plan=read(args.plan);bind_cpu(plan['runtime']['cpu'])
    if args.regress:regress(plan,args.out)
    else:args.out.mkdir(parents=True,exist_ok=False);run(plan,args.out)


if __name__=='__main__':main()
