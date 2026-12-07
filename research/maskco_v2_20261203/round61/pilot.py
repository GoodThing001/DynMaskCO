"""Run one native-v1/tail and strong non-learning matched development block."""

import argparse
import ctypes
import os
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ARMS = ('v1_60', 'v1_58_tail', 'distance_58_tail', 'alns_58_tail')
CASES = ('vrppdl_be_fr_2_f_p100','vrppdl_be_mo_2_f_p100','vrppdl_nl_fr_2_f_p100','vrppdl_nl_mo_2_f_p100')
SEED = 72319
EPS = 1e-6


def check(task, row, seconds):
    audited = task.evaluate(row['routes'], audit=True)
    if (not audited['independently_audited'] or abs(audited['net_benefit_U']-row['U']) > EPS
        or not 0. <= row['global_elapsed_s'] <= seconds):
        raise ValueError('A saved strict incumbent differs from price or cutoff')


def make_suffix(kernel, native):
    fn = ctypes.CDLL(str(native)).split_order_sized
    np = kernel.np
    floats = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    integers = np.ctypeslib.ndpointer(dtype=np.int32, flags='C_CONTIGUOUS')
    requests = np.ctypeslib.ndpointer(dtype=np.int64, flags='C_CONTIGUOUS')
    fn.argtypes = [floats,floats,floats,integers,ctypes.c_int,ctypes.c_int,ctypes.c_int,integers,requests]
    fn.restype = ctypes.c_double

    def suffix(task, routes, U, model, policy, started, deadline):
        opened = perf_counter()
        opt = kernel.JitOptions(task)
        native_args = (opt.nodes,opt.distances,opt.params)
        for i in range(len(native_args)):
            if native_args[i].dtype != np.float64:
                raise ValueError('Portable Split inputs require double precision')

        def exact(task, order):
            row = kernel.evaluate(fn,native_args,order,1)
            audited = task.evaluate(row['routes'], audit=True)
            if not audited['independently_audited'] or abs(audited['net_benefit_U']-row['U']) > EPS:
                raise ValueError('Portable strict Split disagrees with the original task')
            return dict(strict_U=audited['net_benefit_U'], routes=row['routes'])

        parent = dict(U=U, routes=routes, global_elapsed_s=opened-started, origin='parent')
        best, history, calls, late = kernel.tail(task,parent,'tail_economic',exact,started,deadline)
        return dict(started_global_s=opened-started,history=history,candidate_calls=calls,
                    late_calls=late,endpoint_U=best['U'],search_finished_s=perf_counter()-started)
    return suffix


def run(args):
    os.sched_setaffinity(0, {args.cpu})
    from v1_v2_matched import read, runtime, v2_modules, v2_solve, write
    from v1_then_economics import run_arm
    inputs = read(HERE/'development_inputs.json')
    args.output.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    bridge = runtime(args.project,args.output,inputs)
    _, access, _, pool, library, factory, scope, _, native_setup = bridge
    staged, _ = v2_modules(factory,inputs)
    import tail_kernel as kernel
    suffix = make_suffix(kernel,args.native_split)
    with access.restricted_scope(scope):
        task = factory(args.case)
        initial = task.initial()
        initial_check = task.evaluate(initial,audit=True)
        U = initial_check['net_benefit_U']
        if not initial_check['independently_audited'] or abs(U-inputs['cases'][args.case]['initial_audit']['net_benefit_U']) > EPS:
            raise ValueError('Portable initial score differs from original registration')
        pool.audit_kernel(library,task)
        ins = kernel.JitOptions(task)
        staged.jit_alns._route_value(ins.nodes,ins.distances,ins.params,kernel.np.asarray([1,2],dtype=kernel.np.int32),2)
        staged.jit_alns._enumerate(ins.nodes,ins.distances,ins.params,
            kernel.np.asarray([1,2],dtype=kernel.np.int32),kernel.np.asarray([0,2],dtype=kernel.np.int32),
            3,kernel.np.empty(4),kernel.np.empty(4,dtype=kernel.np.int32),kernel.np.empty(4,dtype=kernel.np.int32))
        next(kernel.proposals(task,initial,'tail_economic'),None)
        t = perf_counter()
        suffix(task,initial,U,None,'hybrid',t,t+0.02)
    seconds,prefix = (4.,2.) if args.smoke else (60.,58.)
    order = kernel.np.random.default_rng(72391+CASES.index(args.case)).permutation(ARMS).tolist()
    write(args.output/'plan.json',dict(case=args.case,seed=SEED,cpu=args.cpu,seconds=seconds,prefix=prefix,
        initial=initial,U=U,order=order,setup_s=perf_counter()-started,smoke=args.smoke,**native_setup))
    for name in order:
        with patch.object(staged,'refine',suffix):
            if name == 'alns_58_tail':
                with access.restricted_scope(scope):
                    result = v2_solve(staged,factory,None,args.case,U,SEED,seconds,prefix)
                    if result['phase_one']['failure'] or not result['phase_one']['selected_incumbent_in_budget']:
                        raise ValueError('Actual ALNS did not complete its in-budget phase')
                    result['refinement'] = result['phase_two']
            else:
                method = 'ORDER_SPLIT_D' if name == 'distance_58_tail' else 'ORDER_SPLIT'
                result = run_arm(bridge,staged,staged.StateCandidates,args.case,SEED,initial,U,
                                 (name,method,name!='v1_60'),seconds,prefix)
        result['arm'] = name
        result['seconds'] = seconds
        with access.restricted_scope(scope):
            fresh = factory(args.case)
            tail = result.get('refinement') or {}
            check(fresh,result['handoff'],seconds if name=='v1_60' else prefix)
            for row in tail.get('history',[]):
                check(fresh,row,seconds)
            check(fresh,dict(U=result['U'],routes=result['routes'],global_elapsed_s=result['selected_s']),seconds)
        write(args.output/f'{name}.json',result)
        print(args.case,name,result['U'],flush=True)
    write(args.output/'complete.json',dict(status='COMPLETE',endpoints=4))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=Path('/home/hzeng/project/MASKCO-Main'))
    parser.add_argument('--case',choices=CASES,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--native-split',type=Path,required=True)
    parser.add_argument('--smoke',action='store_true')
    run(parser.parse_args())
