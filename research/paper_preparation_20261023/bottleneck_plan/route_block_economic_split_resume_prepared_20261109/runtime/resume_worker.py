"""Detached RBS continuation worker and owned-job supervisor."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback

from canonical_split_entry import Backend, alns_child
from canonical_split_plan import validate
from canonical_split_runtime import Guard, Pools, protection, read, size_tree, write
from rbs_transport import SERVER_PY, collector
from resume_contract import (checked_history, combined_accounting, historical_outputs,
                             request_budget, require, seed_quota, validate_terminal)


def boot_id():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def qualification_receipt(plan):
    receipt = read(Path(plan['paths']['root'])/'qualification_receipt.json')
    require(receipt==dict(job=plan['session'],status='PASS_RBS_ENTRY'), 'qualified job receipt')


def run(plan, out, *, backend=None, clock=time.perf_counter, protect=protection,
        guard_type=Guard, qualify=qualification_receipt, signal_setup=True):
    backend = backend or Backend()
    limits = plan['resume']['phase_remaining']
    window = plan['resume']['remote_clock']
    deadline = window['numerical_deadline']
    start = clock()
    stage, current = 'qualification_load', None
    out.mkdir(exist_ok=False)
    for name in ('cells','children','loads','audit'):
        (out/name).mkdir()
    quota = Pools(plan['limits'], plan['stage_limits'])
    ledger = dict(historical_search_starts=188, historical_complete_cells=187, historical_load_sessions=1,
                  load_sessions=0, load_seconds=0., qualification_load_s=0., post_seconds=0.,
                  inherited_audited=0, new_audited=0, search_starts=0, complete_cells=0,
                  online_seconds=0., cell_outer_seconds=0., matrix_overhead_s=0.)
    predictors, history_cost, audited = {}, None, set()
    active_start = None
    seeded = False
    cells = {c['id']:c for c in plan['cells']}
    guard = guard_type(plan['paths']['root'],out,deadline,plan['runtime']['cpu'])

    def save_state():
        now = clock()
        elapsed = now-start
        ledger['worker_elapsed_s'] = elapsed
        qualification = elapsed if stage=='qualification_load' else ledger['qualification_load_s']
        active = now-active_start if active_start is not None else 0.
        ledger['shared_used_s'] = max(0.,elapsed-qualification-
                                     ledger['post_seconds']-ledger['cell_outer_seconds']-active)
        write(out/'campaign_state.json',dict(stage=stage,current_cell=current,ledger=ledger,
              quota=quota.snapshot(),request_remaining=quota.remaining(),
              stage_requests_remaining=quota.remaining_stages(),stage_elapsed_s=active,
              worker_seconds_remaining=max(0.,deadline-now),
              post_seconds_remaining=max(0.,limits['post']-ledger['post_seconds']-
                                         (active if stage.startswith('audit_') else 0.))))

    def require_time(remaining):
        save_state()
        require(ledger['shared_used_s']<=limits['shared'], 'cumulative shared time')
        if clock()+remaining*68+(limits['post']-ledger['post_seconds'])>deadline:
            raise TimeoutError('remaining matrix and post-audit reserve')

    def audit(ids, origin, counter):
        nonlocal stage,current,active_start
        stage = 'audit_'+origin
        begin = clock()
        active_start = begin
        try:
            with protect(limits['post']-ledger['post_seconds'],deadline):
                for current in ids:
                    require(current not in audited, 'duplicate post audit')
                    require(not (out/'audit'/(current+'_receipt.json')).exists(), 'post producer already exists')
                    save_state()
                    folder = historical_outputs(plan) if origin=='inherited' else out
                    terminal = validate_terminal(folder/'cells'/current,cells[current])
                    source = 'attempt01' if origin=='inherited' else 'attempt02'
                    receipt = backend.audit(cells[current],terminal,quota,out,source_attempt=source)
                    require(receipt['id']==current and receipt['audit_complete'] is True and
                            read(out/'audit'/(current+'_receipt.json'))['status']=='COMPLETE',
                            'independent audit failed')
                    audited.add(current)
                    ledger[counter] += 1
                    if size_tree(out/'audit')>2*2**30:
                        raise RuntimeError('audit output capacity')
        finally:
            ledger['post_seconds'] += clock()-begin
            active_start = None
        require(ledger['post_seconds']<=limits['post'], 'cumulative post audit time')
        save_state()

    if signal_setup:
        def failed(signum, _):
            raise RuntimeError(guard.failure or f'owned worker termination {signum}')
        signal.signal(signal.SIGUSR1,failed)
        signal.signal(signal.SIGTERM,failed)
    guard.thread.start()
    try:
        try:
            with protect(window['qualification_deadline']-clock(),deadline):
                qualify(plan)
                history_cost, inherited, pending, files = checked_history(plan,historical_outputs(plan))
                require((inherited,pending,files)==tuple(plan['resume'][k] for k in ('inherited','pending','files')),
                        'historical mapping changed')
                budget = request_budget(plan,history_cost)
                require(budget==plan['resume']['request_budget'], 'locked cumulative request budget')
                seed_quota(quota,budget)
                seeded = True
                save_state()
                require_time(len(pending))
                predictors['f0_r0'] = backend.load(plan['checkpoints']['f0_r0'],quota,out,deadline,ledger)
                require(ledger['load_sessions']==1, 'single new load')
        finally:
            ledger['qualification_load_s'] += clock()-start
        require(clock()<=window['qualification_deadline'], 'qualification/loading deadline')
        audit(inherited,'inherited','inherited_audited')
        require(len(audited)==187, 'inheritance admission incomplete')
        stage = 'search'
        for i,current in enumerate(pending):
            require_time(len(pending)-i)
            require(188+ledger['search_starts']<305, 'cumulative search start cap')
            require(ledger['online_seconds']+60<=limits['online'], 'cumulative online time')
            ledger['search_starts'] += 1
            save_state()
            begin = clock()
            active_start = begin
            ok = False
            try:
                with protect(68,deadline):
                    result = backend.solve(cells[current],predictors,quota,out,plan)
                    require(not result['failure'] and result['selected_incumbent_in_budget'] is True and
                            result['timing']['budget_s']==60 and result['timing']['search_finished_s']>=60 and
                            all(h['elapsed_s']<=60 for h in result['history']), 'invalid credited endpoint')
                elapsed = clock()-begin
                if elapsed>68 or ledger['matrix_overhead_s']+max(0.,elapsed-60)>limits['matrix_overhead']:
                    raise TimeoutError('cumulative cell outer protection')
                ok = True
                ledger['online_seconds'] += 60
                ledger['complete_cells'] += 1
            finally:
                elapsed = clock()-begin
                ledger['cell_outer_seconds'] += elapsed
                active_start = None
                ledger['matrix_overhead_s'] += max(0.,elapsed-60) if ok else elapsed
                write(out/'cells'/current/'controller_status.json',
                      dict(status='COMPLETE' if ok else 'NOT_COMPLETE',elapsed_s=elapsed,
                           authoritative_completion=True),new=True)
                save_state()
        backend.release(predictors)
        audit(pending,'new','new_audited')
        stage = 'accounting'
        require(len(audited)==304 and ledger['search_starts']==117, 'final slot coverage')
        accounting = combined_accounting(out,quota.snapshot(),plan,history_cost)
        require(accounting['status']=='PASS', 'cumulative fee closure: '+str(accounting['issues']))
        save_state()
        require(ledger['shared_used_s']<=limits['shared'] and clock()<deadline, 'final shared/deadline protection')
        write(out/'completion.json',dict(status='AUDITED',decision='PENDING_RECOVERY',
              ledger=ledger,quota=quota.snapshot(),accounting_status='PASS'),new=True)
    except BaseException:
        write(out/'failure.json',dict(status='NOT_COMPLETE',stage=stage,current_cell=current,
              raw_error=traceback.format_exc(),ledger=ledger,quota=quota.snapshot(),
              historical_cost_initialized=seeded),new=True)
        raise
    finally:
        guard.close()


def supervise(plan, plan_path, out):
    paths = plan['paths']
    root = Path(paths['root'])
    window = plan['resume']['remote_clock']
    require(window['boot_id']==boot_id(), 'remote clock epoch changed')
    require(read(root/'submit_intent.json')['job']==plan['session'], 'owned submit identity')
    write(root/'launch_receipt.json',dict(job=plan['session'],supervisor_pid=os.getpid(),
          started_monotonic=time.perf_counter(),boot_id=boot_id()),new=True)
    deadline = window['numerical_deadline']
    process = None
    code = 1
    error = None
    started = time.perf_counter()
    def explicit_stop(signum, _):
        raise RuntimeError(f'owned supervisor termination {signum}')
    signal.signal(signal.SIGTERM,explicit_stop)
    try:
        if started>=min(deadline,window['qualification_deadline']):
            raise TimeoutError('detached worker start window exhausted')
        cpu = plan['runtime']['cpu']
        os.sched_setaffinity(0,{cpu})
        env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
                   NUMEXPR_NUM_THREADS='1', CUDA_VISIBLE_DEVICES=str(plan['runtime']['gpu_index']),
                   JAX_PLATFORMS='cuda', XLA_PYTHON_CLIENT_PREALLOCATE='false',
                   XLA_PYTHON_CLIENT_MEM_FRACTION='0.125', XLA_FLAGS='--xla_gpu_autotune_level=4',
                   STATIC_PROFIT_SCOPE_FILE=plan['scope_file'])
        with (root/'run.log').open('xb') as log:
            command = [SERVER_PY,'-B','-X','utf8',plan['worker_entry'],'--plan',str(plan_path),'--out',str(out)]
            process = subprocess.Popen(command,env=env,cwd=paths['workspace'],stdout=log,stderr=subprocess.STDOUT,
                                       start_new_session=True)
            try:
                code = process.wait(timeout=max(.001,deadline+3-time.perf_counter()))
            except subprocess.TimeoutExpired:
                error = 'remote numerical hard deadline'
                try: os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    try: os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                    process.wait()
                code = 124
    except BaseException:
        error = traceback.format_exc()
        if process is not None and process.poll() is None:
            try: os.killpg(process.pid,signal.SIGTERM)
            except ProcessLookupError: pass
            try: process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try: os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                process.wait()
    exit_at = time.perf_counter()
    if error:
        write(root/'supervisor_failure.json',dict(status='NOT_COMPLETE',raw_error=error),new=True)
    write(root/'exit_receipt.json',dict(job=plan['session'],worker_exit=code,started_monotonic=started,
          exited_monotonic=exit_at, elapsed_s=exit_at-started),new=True)
    try:
        remaining = min(140.,window['global_deadline']-time.perf_counter())
        if remaining<=0:
            raise TimeoutError('archive deadline')
        archived = subprocess.run([SERVER_PY,'-B','-X','utf8','-c',collector(plan)],
                                  capture_output=True,text=True,check=True,timeout=remaining)
        info = json.loads(archived.stdout)
        write(root/'archive_receipt.json',dict(info,job=plan['session'],worker_exit=code,
              archive_seconds=time.perf_counter()-exit_at),new=True)
    except BaseException:
        write(root/'archive_failure.json',dict(status='NOT_COMPLETE',raw_error=traceback.format_exc()),new=True)
        return 1
    return 0 if code==0 else 1


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--supervise',action='store_true')
    modes.add_argument('--alns',type=Path)
    args = parser.parse_args(argv)
    plan = read(args.plan)
    validate(plan,authorized=True)
    require(plan['resume']['remote_clock']['boot_id']==boot_id(), 'remote clock epoch changed')
    scripts = Path(plan['paths']['workspace'])/'C-VRP_Cold-chainVehicleRoutingProblem/scripts'
    sys.path[:0] = [str(scripts),str(scripts/'static_profit')]
    if args.supervise:
        return supervise(plan,args.plan,args.out)
    if args.alns:
        request = read(args.alns)
        cell = request['cell']
        require(cell['id'] in plan['resume']['pending'] and cell['arm']=='ALNS'
                and cell in plan['cells'], 'child is not a locked pending ALNS slot')
        alns_child(plan,request,args.out)
        return 0
    run(plan,args.out)
    return 0


if __name__=='__main__':
    raise SystemExit(main())

