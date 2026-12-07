"""Compile and execute only the state-fragment tests in an exclusive directory."""
import datetime
import json
from pathlib import Path
import shlex
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/tools'))
import action_calibration_t2_resume as transport
transport.LOCAL=HERE
REMOTE='/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/incumbent_consistency_prepared_20261026/nosolve01'


def save(name,value):
    with (HERE/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2,allow_nan=False)


def main():
    if (HERE/'state_check_attempt.json').exists():raise FileExistsError('This isolated test attempt is already recorded')
    source=(HERE/'state_tests.cpp').read_bytes()
    # The affinity check is part of the generated executable source.
    template=(HERE/'state_tests_template.cpp').read_text()
    if 'sched_getaffinity' not in source.decode():raise ValueError('Generated executable source lacks the real affinity check')
    code='''import os,json,subprocess,time
from pathlib import Path
r=Path(%r)
os.sched_setaffinity(0,{1})
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['JAX_PLATFORMS']='cpu'
version=subprocess.run(['/usr/bin/g++','--version'],capture_output=True,text=True,check=True,timeout=5).stdout.splitlines()[0]
command=['/usr/bin/g++','-std=c++17','-O0','-Wall',str(r/'state_tests.cpp'),'-o',str(r/'state_tests')]
t=time.perf_counter();built=subprocess.run(command,capture_output=True,text=True,timeout=60)
compile_s=time.perf_counter()-t
(r/'compile.stdout').write_text(built.stdout);(r/'compile.stderr').write_text(built.stderr)
record=dict(compiler=version,command=command,compile_exit=built.returncode,compile_s=compile_s,cpu_affinity=sorted(os.sched_getaffinity(0)),environment={k:os.environ.get(k) for k in ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},solver_calls=0,route_evaluations=0,full_HiGHS_runtime_built=False)
if built.returncode==0:
 t=time.perf_counter();checked=subprocess.run([str(r/'state_tests')],capture_output=True,text=True,timeout=20)
 record.update(test_exit=checked.returncode,test_s=time.perf_counter()-t,test_stdout=checked.stdout,test_stderr=checked.stderr)
 (r/'test.stdout').write_text(checked.stdout);(r/'test.stderr').write_text(checked.stderr)
 record['status']='PASS' if checked.returncode==0 else 'FAIL'
else:record['status']='COMPILE_FAILED'
(r/'state_checks.json').write_text(json.dumps(record))
print(json.dumps(record))
'''%REMOTE
    command='/usr/bin/taskset -c 1 /usr/bin/timeout --kill-after=2s 100s /home/hzeng/envs/MASKCO_env/bin/python -B -c '+shlex.quote(code)
    (HERE/'state_check_command.txt').write_text(command+'\n',encoding='utf-8')
    save('state_check_attempt.json',dict(attempt=1,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        destination=REMOTE,files=[dict(path='state_tests.cpp',bytes=len(source))],solver_calls_authorized=0,
        code_scope='extracted state transitions, standard C++ only; no optimizer linked',retry=False))
    client=None;started=time.perf_counter()
    try:
        client,_=transport.connect(ROOT/'.vscode/sftp.json');sf=transport.open_sftp(client)
        try:
            try:sf.lstat(REMOTE)
            except FileNotFoundError:pass
            else:raise FileExistsError('Exclusive no-solve test directory exists')
            transport.base.ssh.parents(sf,REMOTE)
            sf.put(str(HERE/'state_tests.cpp'),REMOTE+'/state_tests.cpp',confirm=True)
            with sf.open(REMOTE+'/state_tests.cpp','rb') as stream:assert stream.read()==source
        finally:sf.close()
        result=json.loads(transport.remote_exec(client,command))
        result['transport_and_check_wall_s']=time.perf_counter()-started
        result['uploaded_test_source_bytes_equal']=True
        save('state_checks.json',result)
        if result['status']!='PASS':raise RuntimeError('State-only source checks failed; stop')
        print(json.dumps(result))
    except BaseException as exc:
        save('state_check_failure.json',dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc(),retry=False))
        raise
    finally:
        if client:client.close()


if __name__=='__main__':main()
