"""Single-submit diagnostic, conditional development and locked validation."""
import importlib.util
import json
from pathlib import Path
import shlex
import time
import traceback
import transport_helpers as h

ROOT=Path(__file__).resolve().parent


def event(name,**values):
    row=dict(utc=h.utc().isoformat(),event=name,**values)
    with (ROOT/'execution_events.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(row,ensure_ascii=False),flush=True)


def drive(run,results):
    results['D']=run('D',None)
    if results['D']['status']!='COMPLETE':return
    selected='P'
    if results['D']['decision']=='RUN_B':
        results['B']=run('B',None)
        if results['B']['status']!='COMPLETE':return
        if results['B']['decision'] not in ('LOCK_P','LOCK_S'):raise ValueError('Unknown B decision')
        selected=results['B']['decision'][-1]
    elif results['D']['decision']!='LOCK_P':raise ValueError('Unknown D decision')
    results['C']=run('C',selected)


def run_stage(phase,selected):
    request=h.read(ROOT/'budget_request.json');budget=request['phases'][phase]
    if h.remaining()<budget['wall_s']+1000:raise TimeoutError('Full stage and closing reserve unavailable')
    begun=time.perf_counter();end=begun+budget['wall_s'];folder=ROOT/phase
    if phase=='C':
        h.save(ROOT/'method_lock.json',dict(selected=selected,utc=h.utc().isoformat(),after_development=True))
        import prepare_execution
        prepare_execution.prepare_C(selected)
        h.prepare_remote('C','attempt01')
        while time.perf_counter()<end-budget['shell_s']-150:
            qualification=h.observe_qualification('C','attempt01')
            if qualification['exit'] is not None:break
            time.sleep(5)
        else:raise TimeoutError('C preparation reserve exhausted')
        if qualification['result']['status']!='PASS' or int(qualification['exit'])!=0:
            raise RuntimeError('C no-data acceptance failed')
        attempt='attempt01'
    else:
        preflight=h.read(ROOT/'preflight.json')
        assert preflight['status']=='PASS' and preflight['stages'][phase]['status']=='PASS'
        attempt=preflight['stages'][phase]['attempt']
    plan=h.read(folder/'plan.json');inputs=h.read(folder/('input_manifest_'+attempt+'.json'))
    assert all(h.sha(folder/name)==value for name,value in inputs.items())
    if (folder/'launch_intent.json').exists():raise RuntimeError('Observe existing numerical job only')
    if end-time.perf_counter()<plan['shell_s']+150:raise TimeoutError('Worker and recovery reserve unavailable')
    h.save(folder/'stage_start.json',dict(utc=h.utc().isoformat(),phase=phase))
    t=h.transport(folder);connection=None
    try:
        connection=h.connect(t)
        resources=json.loads(t.execute(connection,"import os,psutil,shutil,json;print(json.dumps(dict(cpu=sorted(os.sched_getaffinity(0)),ram=psutil.virtual_memory().available,disk=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free)))"))
        h.save(folder/'launch_resources.json',resources)
        assert resources['ram']>=6*2**30 and resources['disk']>=4*2**30 and 0 in resources['cpu']
        t.execute(connection,f"from pathlib import Path;import hashlib;r=Path({str(t.REMOTE)!r});assert not (r/'owned_timeout.pid').exists();assert all(hashlib.sha256((r/n).read_bytes()).hexdigest()==v for n,v in {inputs!r}.items())")
        h.save(folder/'launch_intent.json',dict(utc=h.utc().isoformat(),inputs=inputs,remote=str(t.REMOTE),session=t.SESSION,shell_s=plan['shell_s']))
        try:
            t.tr.bounded(lambda:t.tr.remote_exec(connection,'tmux new-session -d -s '+t.SESSION+' '+shlex.quote('bash '+str(t.REMOTE/'job.sh'))),30,connection.close)
            h.save(folder/'launched.json',dict(status='LAUNCHED',utc=h.utc().isoformat()))
        except Exception as exc:
            event('submission_observation_unknown',phase=phase,error=type(exc).__name__)
            connection.close();connection=None
        previous=None
        while time.perf_counter()<end-100 and h.remaining()>1000:
            try:
                if connection is None:connection=h.connect(t)
                state=t.observe(connection)
            except Exception as exc:
                event('observation_interrupted',phase=phase,error=type(exc).__name__)
                if connection is not None:connection.close()
                connection=None;time.sleep(10);continue
            marker=(state['phase'],(state.get('ledger') or {}).get('complete'),state['exit'])
            if marker!=previous:event('observed_existing',phase=phase,state=state);previous=marker
            if state['exit'] is not None and not state['tmux_alive']:break
            time.sleep(30)
        else:raise TimeoutError('Same-job completion not observed within reserve; do not resubmit')
        h.recover(t,connection,state)
        spec=importlib.util.spec_from_file_location('report_'+phase,folder/'stage_report.py')
        report=importlib.util.module_from_spec(spec);spec.loader.exec_module(report)
        result=report.close(folder)
        h.save(folder/'delivery_close.json',dict(status=result['status'],decision=result['decision'],elapsed_s=time.perf_counter()-begun,utc=h.utc().isoformat()))
        event('stage_closed',phase=phase,status=result['status'],decision=result['decision'])
        return result
    finally:
        if connection is not None:connection.close()


def finish(results,error=None):
    from collections import Counter
    totals=Counter()
    for result in results.values():totals.update(result.get('known_request_totals',{}))
    stages={phase:results.get(phase,dict(status='NOT_RUN',decision='NOT_RUN')) for phase in ('D','B','C')}
    last=list(results.values())[-1] if results else None
    status='COMPLETE' if last and last['status']=='COMPLETE' and error is None else 'NOT_COMPLETE'
    elapsed=(h.utc()-h.dt.datetime.fromisoformat(h.read(ROOT/'campaign_start.json')['started_utc'])).total_seconds()
    summary=dict(status=status,decision=last['decision'] if last else 'PREPARATION_STOP',stages=stages,
        known_request_totals=dict(totals),wall_used_s=elapsed,wall_cap_s=23400,closed_utc=h.utc().isoformat(),
        error=error,METHOD_FINAL=False,numerical_submissions=sum((ROOT/p/'launch_intent.json').exists() for p in stages))
    h.save(ROOT/'campaign_close.json',summary)
    lines=['# 单路线经济拆分与独立验证','',f"{status} / {summary['decision']}",f'累计墙钟 {elapsed:.3f}/23400 秒。','']
    for phase in stages:
        path=ROOT/phase/'RESULTS.md'
        lines.append(path.read_text(encoding='utf-8') if path.exists() else phase+'：'+stages[phase]['status'])
    lines+=['',f'已知分类请求：{dict(totals)}。', 'D为共享前缀诊断，B为开发，C为锁定方法的未见几何筛查；METHOD_FINAL=False。']
    if error:lines+=['','未完成原因：','```',error,'```']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    event('campaign_closed',status=status,decision=summary['decision'],wall_used_s=elapsed)


def main():
    auth=h.read(ROOT/'authorization.json')
    assert auth['status']=='AUTHORIZED' and auth['token']=='APPROVE_ECONOMIC_ROUTE_SPLIT_VALIDATION_20261118'
    assert h.read(ROOT/'preflight.json')['status']=='PASS'
    if h.utc()>h.dt.datetime.fromisoformat(auth['preparation_deadline_utc']):raise TimeoutError('Preparation allocation exhausted')
    h.save(ROOT/'controller_started.json',dict(utc=h.utc().isoformat()))
    results={};error=None
    try:drive(run_stage,results)
    except BaseException:error=traceback.format_exc();event('controller_error',error=error)
    finally:finish(results,error)


if __name__=='__main__':main()
