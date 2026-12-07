"""Single-submit A, conditional B, same-job recovery and final accounting."""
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
    with (ROOT/'execution_events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(json.dumps(row,ensure_ascii=False),flush=True)


def may_run_b(result):
    return result['status']=='COMPLETE' and result['decision']=='RUN_DEVELOPMENT'


def run_stage(phase):
    folder=ROOT/phase;plan=h.read(folder/'plan.json');preflight=h.read(ROOT/'preflight.json')
    attempt=preflight['stages'][phase]['attempt']
    assert preflight['status']=='PASS' and preflight['stages'][phase]['status']=='PASS'
    if phase=='B':assert may_run_b(h.read(ROOT/'A/summary.json'))
    reserve=15000 if phase=='A' else 10200
    if h.remaining()<reserve:raise TimeoutError('Stage plus conditional follow-up and final reserve unavailable')
    if (folder/'launch_intent.json').exists():raise RuntimeError('Observe existing numerical job only')
    inputs=h.read(folder/('input_manifest_'+attempt+'.json'))
    assert all(h.sha(folder/n)==v for n,v in inputs.items())
    start=time.perf_counter();end=start+plan['stage_s'];c=None;t=h.transport(folder)
    h.save(folder/'stage_start.json',dict(utc=h.utc().isoformat(),phase=phase))
    try:
        c=h.connect(t)
        resource=json.loads(t.execute(c,"import psutil,shutil,os,json;print(json.dumps(dict(ram=psutil.virtual_memory().available,disk=shutil.disk_usage('/home/hzeng/project/MASKCO-Main').free,cpu=sorted(os.sched_getaffinity(0)))))"))
        h.save(folder/'launch_resources.json',resource)
        assert resource['ram']>=6*2**30 and resource['disk']>=4*2**30 and 0 in resource['cpu']
        t.execute(c,f"from pathlib import Path;import hashlib;r=Path({str(t.REMOTE)!r});assert not (r/'owned_timeout.pid').exists();assert all(hashlib.sha256((r/n).read_bytes()).hexdigest()==v for n,v in {inputs!r}.items())")
        h.save(folder/'launch_intent.json',dict(utc=h.utc().isoformat(),inputs=inputs,remote=str(t.REMOTE),session=t.SESSION,shell_s=plan['shell_s']))
        try:
            t.tr.bounded(lambda:t.tr.remote_exec(c,'tmux new-session -d -s '+t.SESSION+' '+shlex.quote('bash '+str(t.REMOTE/'job.sh'))),30,c.close)
            h.save(folder/'launched.json',dict(status='LAUNCHED',utc=h.utc().isoformat()))
        except Exception as exc:
            h.save(folder/'submission_observation_error.json',dict(status='UNKNOWN',error=type(exc).__name__))
            c.close();c=None
        previous=None
        while time.perf_counter()<end-(80 if phase=='A' else 250) and h.remaining()>1700:
            try:
                if c is None:c=h.connect(t)
                state=t.observe(c)
            except Exception as exc:
                event('observation_interrupted',phase=phase,error=type(exc).__name__)
                if c is not None:c.close()
                c=None;time.sleep(10);continue
            marker=(state['phase'],(state.get('ledger') or {}).get('complete'),state['exit'])
            if marker!=previous:event('observed_existing',phase=phase,state=state);previous=marker
            if state['exit'] is not None and not state['tmux_alive']:break
            time.sleep(30)
        else:raise TimeoutError('Existing job exit not confirmed within stage reserve')
        h.recover(t,c,state)
        spec=importlib.util.spec_from_file_location('report_'+phase,folder/'stage_report.py')
        report=importlib.util.module_from_spec(spec);spec.loader.exec_module(report)
        result=report.close(folder)
        h.save(folder/'delivery_close.json',dict(status=result['status'],decision=result['decision'],elapsed_s=time.perf_counter()-start,utc=h.utc().isoformat()))
        event('stage_closed',phase=phase,status=result['status'],decision=result['decision'])
        return result
    finally:
        if c is not None:c.close()


def finish(results,error=None):
    auth=h.read(ROOT/'authorization.json')
    totals={};stages={p:results.get(p,dict(status='NOT_RUN',decision='NOT_RUN')) for p in ('A','B')}
    for result in results.values():
        for k,v in result.get('known_request_totals',{}).items():totals[k]=totals.get(k,0)+v
    last=list(results.values())[-1] if results else None
    status='COMPLETE' if error is None and last and last['status']=='COMPLETE' else 'NOT_COMPLETE'
    decision=last['decision'] if status=='COMPLETE' else 'NOT_COMPLETE'
    elapsed=(h.utc()-h.dt.datetime.fromisoformat(auth['started_utc'])).total_seconds()
    summary=dict(status=status,decision=decision,stages=stages,known_request_totals=totals,
        wall_used_s=elapsed,wall_cap_s=18000,closed_utc=h.utc().isoformat(),error=error,
        C='NOT_AUTHORIZED',method_final=False,numerical_submissions=sum((ROOT/p/'launch_intent.json').exists() for p in ('A','B')))
    h.save(ROOT/'campaign_close.json',summary)
    (ROOT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 当前搜索解经济重优化结果','',f'**{status} / {decision}**。',f'总墙钟{elapsed:.3f}/18000秒。','']
    for phase in ('A','B'):
        if (ROOT/phase/'RESULTS.md').exists():lines.append((ROOT/phase/'RESULTS.md').read_text(encoding='utf-8'))
        else:lines.append(f'{phase}：{stages[phase]["status"]}。')
    lines+=['',f'已回收请求总计{sum(totals.values()):,}次（含缓存访问）。',json.dumps(totals),
            '', '仅开发机制及条件同时间验证；C未授权，正式outer-test关闭，METHOD_FINAL=False。历史失败费用独立保留。']
    if error:lines+=['','## 未完成原因','```',error,'```']
    (ROOT/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    event('campaign_closed',status=status,decision=decision,wall_used_s=elapsed)


def main():
    auth=h.read(ROOT/'authorization.json')
    assert auth['status']=='AUTHORIZED' and auth['token']=='APPROVE_CURRENT_STATE_ECONOMIC_20261117'
    assert h.read(ROOT/'preflight.json')['status']=='PASS'
    if h.utc()>h.dt.datetime.fromisoformat(auth['preparation_deadline_utc']):raise TimeoutError('Preparation allocation exhausted')
    h.save(ROOT/'controller_started.json',dict(utc=h.utc().isoformat()))
    results={};error=None
    try:
        results['A']=run_stage('A')
        if may_run_b(results['A']):results['B']=run_stage('B')
    except BaseException:
        error=traceback.format_exc();event('controller_error',error=error)
    finally:finish(results,error)


if __name__=='__main__':main()
