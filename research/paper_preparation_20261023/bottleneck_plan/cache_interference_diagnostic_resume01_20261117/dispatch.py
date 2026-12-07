"""Qualify, submit once, observe, recover and close the approved diagnostic."""
import datetime as dt
import importlib.util
import json
from pathlib import Path,PurePosixPath
import shlex
import time
import traceback

ROOT=Path(__file__).resolve().parent
FOLDER=ROOT/'run'
REMOTE=PurePosixPath('/home/hzeng/project/MASKCO-Main/_cache_diagnostic_resume01_20261117')
SESSION='maskco_cache_diagnostic_resume01_20261117'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def utc():return dt.datetime.now(dt.timezone.utc)
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def event(name,**kw):
    v=dict(utc=utc().isoformat(),event=name,**kw)
    with (ROOT/'execution_events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(v)+'\n')
    print(json.dumps(v),flush=True)
def remaining():return (dt.datetime.fromisoformat(read(ROOT/'authorization.json')['deadline_utc'])-utc()).total_seconds()
def transport():
    path=ROOT.parent/'tail_labelled_xtw_multigeometry_20261111/dispatch.py'
    spec=importlib.util.spec_from_file_location('cache_transport',path)
    tr=importlib.util.module_from_spec(spec);spec.loader.exec_module(tr)
    tr.HERE=tr.tr.LOCAL=FOLDER;tr.REMOTE=REMOTE;tr.SESSION=SESSION;tr.remaining=remaining
    return tr
def connect(tr):
    conn,_=tr.tr.connect(tr.ROOT/'.vscode/sftp.json');conn.get_transport().set_keepalive(30);return conn

def main():
    auth=read(ROOT/'authorization.json')
    if auth['status']!='AUTHORIZED' or auth['token']!='APPROVE_CACHE_DIAGNOSTIC_RECOVERY_20261117':raise PermissionError('Approval required')
    if (ROOT/'controller_started.json').exists():raise RuntimeError('Observe existing controller only')
    save(ROOT/'controller_started.json',dict(utc=utc().isoformat()))
    tr=transport();conn=None;decision='PREPARATION_FAILED';error=None;phase='qualification'
    try:
        if read(ROOT/'local_acceptance.json')['status']!='PASS':raise RuntimeError('Local cache tests required')
        integration=dt.datetime.fromisoformat(auth['integration_deadline_utc'])
        qdeadline=time.perf_counter()+(integration-utc()).total_seconds()
        conn=connect(tr)
        found=json.loads(tr.execute(conn,"import os,psutil,shutil,json;print(json.dumps(dict(cpu=sorted(os.sched_getaffinity(0)),ram=psutil.virtual_memory().available,disk=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free)))",deadline=qdeadline))
        save(ROOT/'resources.json',found)
        assert 0 in found['cpu'] and found['ram']>=6*2**30 and found['disk']>=4*2**30
        plan=read(FOLDER/'plan.json')
        env='taskset -c 0 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= JAX_PLATFORMS=cpu '
        job=f'''#!/bin/bash
set -u
ulimit -c 0
date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/started_utc.txt
timeout --kill-after=5s 3630s {env}{tr.PYTHON} -B -X utf8 {REMOTE}/diagnostic_worker.py {REMOTE} > {REMOTE}/run.log 2>&1 &
owned=$!
echo "$owned" > {REMOTE}/owned_timeout.pid
wait "$owned"
rc=$?
date -u +%Y-%m-%dT%H:%M:%SZ > {REMOTE}/finished_utc.txt
echo "$rc" > {REMOTE}/run.exit
exit "$rc"
'''
        (FOLDER/'job.sh').write_bytes(job.encode())
        inputs={p.relative_to(FOLDER).as_posix():tr.sha(p) for p in FOLDER.rglob('*')
                if p.is_file() and p.name!='transport_events.jsonl'}
        tr.execute(conn,f"from pathlib import Path;r=Path({str(REMOTE)!r});"
                   "assert not (r/'owned_timeout.pid').exists() and not (r/'run.exit').exists();"
                   "r.mkdir(exist_ok=True);(r/'outputs').mkdir(exist_ok=True);(r/'originals').mkdir(exist_ok=True)",deadline=qdeadline)
        sftp=tr.tr.open_sftp(conn)
        try:
            for name in inputs:
                tr.tr.bounded(lambda n=name:sftp.put(str(FOLDER/n),str(REMOTE/n)),min(30,qdeadline-time.perf_counter()),conn.close)
        finally:sftp.close()
        qualification=f'''import sys,json,hashlib,subprocess,os
from pathlib import Path
r=Path({str(REMOTE)!r});p=json.loads((r/'plan.json').read_text());w=Path(p['frozen_root'])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert all(sha(r/n)==h for n,h in {inputs!r}.items())
assert all(sha(w/n)==h for n,h in p['dependencies'].items())
sys.path[:0]=[str(r),str(w/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit')]
import diagnostic_worker
diagnostic_worker.configure(p)
from experiment_scope import Scope
Scope.from_dict(json.loads((r/'scope.json').read_text()))
import check_linux
check_linux.main()
subprocess.run(['/usr/bin/g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',str(r/'regroup.cpp'),'-o',str(r/'regroup.so')],check=True,timeout=60)
from native_tail import qualify
qualify(r)
import check_fullpath
check_fullpath.main()
subprocess.run(['bash','-n',str(r/'job.sh')],check=True,timeout=10)
print(json.dumps(dict(status='PASS',native_abi='PASS',cpu=list(os.sched_getaffinity(0)),real_data_loaded=False)))
'''
        messages=tr.execute(conn,qualification,environment=env,deadline=qdeadline)
        checks=[json.loads(line) for line in messages.splitlines() if line.startswith('{')]
        assert len(checks)==3 and all(v['status']=='PASS' for v in checks)
        save(ROOT/'preflight.json',dict(status='PASS',utc=utc().isoformat(),checks=checks,local=read(ROOT/'local_acceptance.json')))
        if utc()>=integration or remaining()<3840+300:raise TimeoutError('Complete stage and close reserve unavailable')
        event('preflight_passed')
        stage_start=time.perf_counter();stage_end=stage_start+3840
        save(ROOT/'stage_start.json',dict(utc=utc().isoformat()))
        phase='submit'
        save(FOLDER/'launch_intent.json',dict(utc=utc().isoformat(),remote=str(REMOTE),session=SESSION,inputs=inputs,wall_cap_s=3630))
        try:
            tr.tr.bounded(lambda:tr.tr.remote_exec(conn,'tmux new-session -d -s '+SESSION+' '+shlex.quote('bash '+str(REMOTE/'job.sh'))),30,conn.close)
            save(FOLDER/'launched.json',dict(status='LAUNCHED',utc=utc().isoformat()))
        except Exception as exc:
            save(FOLDER/'submission_transport_error.json',dict(status='UNKNOWN',error=type(exc).__name__))
            conn.close();conn=None
        phase='observe';previous=None
        while time.perf_counter()<stage_end-60 and remaining()>360:
            try:
                if conn is None:conn=connect(tr)
                state=tr.observe(conn)
            except Exception as exc:
                event('observation_interrupted',error=type(exc).__name__)
                if conn is not None:conn.close()
                conn=None;time.sleep(10);continue
            marker=(state['phase'],(state.get('ledger') or {}).get('complete'),state['exit'])
            if marker!=previous:event('observed_existing',state=state);previous=marker
            if state['exit'] is not None and not state['tmux_alive']:break
            time.sleep(30)
        else:raise TimeoutError('Same-job exit not confirmed within observation allocation')
        phase='recovery';rdeadline=min(time.perf_counter()+60,stage_end)
        tr.enter_recovery=lambda:rdeadline
        tr.recover(conn,state)
        phase='report'
        from report import close
        result=close();decision=result['decision']
        save(ROOT/'delivery_close.json',dict(status=result['status'],decision=decision,stage_wall_s=time.perf_counter()-stage_start))
    except BaseException:
        error=traceback.format_exc();event('controller_error',phase=phase,error=error)
        decision='PREPARATION_FAILED' if not (FOLDER/'launch_intent.json').exists() else 'NOT_COMPLETE'
        if (FOLDER/'RECOVERY.json').exists():
            from report import close
            close()
    finally:
        if conn is not None:conn.close()
        closed=dict(status='COMPLETE' if decision in ('CACHE_DIAGNOSTIC_SUPPORTED','STOP_CACHE_DIAGNOSTIC') else 'NOT_COMPLETE',
            decision=decision,phase=phase,error=error,closed_utc=utc().isoformat(),
            wall_used_s=(utc()-dt.datetime.fromisoformat(auth['started_utc'])).total_seconds(),remaining_s=max(0,remaining()),
            numerical_launch_attempted=(FOLDER/'launch_intent.json').exists(),method_final=False)
        save(ROOT/'campaign_close.json',closed)
        if not (ROOT/'RESULTS.md').exists():
            (ROOT/'RESULTS.md').write_text('# 缓存扰动诊断结果\n\n'+decision+'。数值结果NOT_RUN或NOT_COMPLETE。\n\n```\n'+str(error)+'\n```\n',encoding='utf-8')
        with (ROOT/'RESULTS.md').open('a',encoding='utf-8') as f:
            f.write(f"\n本轮总墙钟{closed['wall_used_s']:.3f}/5400秒，判定{decision}。\n")
        event('campaign_closed',**closed)

if __name__=='__main__':main()
