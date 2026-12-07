"""Lock and deploy the sole isolated phase-A build attempt."""
import ast
import datetime
import json
from pathlib import Path
import shlex
import time
import traceback
from inspect_build import HERE, ROOT, REMOTE, PYTHON, transport, save

SESSION='maskco_incumbent_consistency_phaseA_a01'


def main():
    if (HERE/'deployment_attempt.json').exists():
        raise FileExistsError('The sole build deployment has already been attempted')
    bottleneck=HERE.parents[1]
    prep=bottleneck/'incumbent_consistency_prepared_20261026'
    adapter=(bottleneck/'highs_incumbent_adapter_prepared_20261026/incumbent_adapter.py').read_bytes()
    old=b'from scipy.optimize._highspy import _core as core'
    assert adapter.count(old)==1
    isolated=adapter.replace(old,b'from isolated_core import core')
    (HERE/'isolated_incumbent_adapter.py').write_bytes(isolated)
    forbidden={'run','solve','presolve','milp','clear','clearModel','clearSolver'}
    for node in ast.walk(ast.parse(isolated)):
        if isinstance(node,ast.Call):
            called=node.func.attr if isinstance(node.func,ast.Attribute) else getattr(node.func,'id',None)
            if called in forbidden:raise ValueError('Forbidden numerical entry: '+called)
    for suffix in ('original','patched'):
        (HERE/('HighsMipSolverData.'+suffix+'.cpp')).write_bytes((prep/('source_'+suffix)/'HighsMipSolverData.cpp').read_bytes())
    (HERE/'native_storage_guard.patch').write_bytes((prep/'native_storage_guard.patch').read_bytes())
    capability=bottleneck/'highs_incumbent_capability_20261026'
    norm=json.loads((capability/'model_normalization.json').read_text())['contexts'][0]
    sub=json.loads((capability/'existing_backend_submission.json').read_text())['contexts'][0]
    context='r101_1006_wall60_U_iteration1071'
    assert norm['id']==sub['id']==context
    save('first_context_evidence.json',dict(normalization=norm,submission=sub,
        archive='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090/outputs/contexts/'+context))
    files=['build_worker.py','readback_once.py','isolated_core.py','isolated_incumbent_adapter.py',
           'HighsMipSolverData.original.cpp','HighsMipSolverData.patched.cpp','native_storage_guard.patch','first_context_evidence.json']
    launch_code="""import os,subprocess;from pathlib import Path;r=Path(%r);os.sched_setaffinity(0,{1});p=subprocess.run(['/usr/bin/timeout','--kill-after=2s','1800s',%r,'-B',str(r/'build_worker.py')],stdout=(r/'worker.stdout').open('wb'),stderr=(r/'worker.stderr').open('wb'));(r/'launcher.exit').write_text(str(p.returncode)+'\\n')"""%(REMOTE,PYTHON)
    entry='env PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 /usr/bin/taskset -c 1 '+PYTHON+' -B -c '+shlex.quote(launch_code)
    command='tmux new-session -d -s '+SESSION+' '+shlex.quote(entry)
    save('payload_list.json',dict(files=[dict(path=name,bytes=(HERE/name).stat().st_size) for name in files],
        destination=REMOTE,adapter_difference='sole import mapping; all other adapter bytes unchanged',
        inherited_tests=19,tests_rerun=0,phase_B_authorized=False))
    (HERE/'actual_start_command.txt').write_text(command+'\n',encoding='utf-8')
    save('deployment_attempt.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),attempt=1,retries=0,session=SESSION))
    client=None
    start=time.perf_counter()
    try:
        client,_=transport.connect(ROOT/'.vscode/sftp.json')
        sf=transport.open_sftp(client)
        try:
            for name in files:
                destination=REMOTE+'/'+name
                try:sf.lstat(destination)
                except FileNotFoundError:pass
                else:raise FileExistsError('Build payload destination already exists: '+name)
                sf.put(str(HERE/name),destination,confirm=True)
                with sf.open(destination,'rb') as stream:
                    if stream.read()!=(HERE/name).read_bytes():raise ValueError('Transport bytes differ: '+name)
        finally:sf.close()
        output=transport.remote_exec(client,command)
        save('started.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),remote=REMOTE,session=SESSION,
            files_read_back_equal=files,transport_s=time.perf_counter()-start,command_stdout=output,single_start_sent=True))
        print(json.dumps(dict(status='PHASE_A_STARTED_ONCE',session=SESSION,files=len(files))))
    except BaseException as exc:
        save('deployment_failure.json',dict(error=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),retries=0))
        raise
    finally:
        if client:client.close()


if __name__=='__main__':main()
