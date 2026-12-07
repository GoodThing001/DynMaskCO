"""5090 CPU-only launcher: one CPU, bounded stages, no automatic retries."""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_key]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'

import datetime
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import traceback

sys.path.insert(0,'/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/economic_destroy_region_20261025/b02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts')
from project_paths import EXTENSION_ROOT, WORKSPACE_ROOT

OUT=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090')/'outputs'
P0=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090')/'inputs/P0'
WORKER=Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p07_5090')/'source/fixed_skeleton_gap_remote.py'


def save(path,data):
    path=Path(path);temporary=path.with_name(path.name+'.tmp')
    with temporary.open('w',encoding='utf-8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
    os.replace(temporary,path)


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def stop_owned(process):
    import psutil
    parent=psutil.Process(process.pid)
    for child in parent.children(recursive=True):child.kill()
    if process.poll() is None:process.kill()
    process.wait()


def supervise(command,logname,start,cpu,mode,telemetry):
    import psutil
    watchdog=None
    with (OUT/logname).open('x',encoding='utf-8') as stream:
        process=subprocess.Popen(command,cwd=str(WORKSPACE_ROOT),stdout=stream,stderr=subprocess.STDOUT,
                                 env=os.environ.copy(),creationflags=0)
        save(OUT/(mode+'_started.json'),dict(pid=process.pid,command=command,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),cpu=cpu))
        child_start=time.perf_counter();last_sample=0
        while process.poll() is None:
            now=time.perf_counter()
            try:
                tree=[psutil.Process(process.pid)]+psutil.Process(process.pid).children(recursive=True)
                memory=0;threads=0
                for item in tree:
                    if item.cpu_affinity()!=[cpu]:raise RuntimeError('own worker tree affinity changed')
                    memory+=item.memory_info().rss;threads+=item.num_threads()
                telemetry['peak_tree_RSS_bytes']=max(telemetry['peak_tree_RSS_bytes'],memory)
                telemetry['maximum_observed_worker_OS_threads']=max(telemetry['maximum_observed_worker_OS_threads'],threads)
                if memory>4*1024**3:raise RuntimeError('4GiB RSS limit')
                if now-start>=1800:raise TimeoutError('1800-second complete batch protection')
                if mode=='tests' and now-child_start>=120:raise TimeoutError('120-second tests protection')
                noncore=now-start
                if mode=='numeric' and (OUT/'current_stage.json').exists():
                    stage=read(OUT/'current_stage.json')
                    if now-stage['phase_started']>=stage['phase_cap_s']:
                        raise TimeoutError('external phase deadline: '+stage['phase'])
                    core=('build','solve','endpoint_audit')
                    noncore-=sum(v for k,v in stage['completed_phase_seconds'].items() if k in core)
                    if stage['phase'] in core:noncore-=now-stage['phase_started']
                if noncore>=360:raise TimeoutError('360-second non-solving reserve exhausted')
                telemetry['noncore_elapsed_s']=noncore
                if now-last_sample>=1:
                    save(OUT/'telemetry.json',dict(telemetry,elapsed_s=now-start))
                    last_sample=now
            except psutil.NoSuchProcess:
                if process.poll() is None:
                    process.wait(timeout=2)
            except BaseException as exc:
                watchdog=dict(type=type(exc).__name__,message=str(exc),elapsed_s=now-start,mode=mode)
                save(OUT/'watchdog_failure.json',watchdog)
                if process.poll() is None:stop_owned(process)
                break
            time.sleep(.2)
        return process.wait(),watchdog,time.perf_counter()-child_start


def render(summary,resource,total,exitcode):
    rows=[]
    for r in summary.get('complete_contexts',[]):
        end=r.get('endpoint')
        rows.append('|'+ '|'.join((r['case']+'/'+str(r['archive_seed']),r['status'],
            f"{r['baseline']['net_benefit_U']:.9f}", '未知' if end is None else f"{end['net_benefit_U']:.9f}",
            '未知' if r['delta_U'] is None else f"{r['delta_U']:+.9f}",f"{r['solver_call_seconds']:.3f}"))+'|')
    text='''# 固定骨架局部差距 P1 — p07_5090

状态：**{status}**；局部缺口判据：**{hypothesis}**。

完成上下文 {completed}/8，退出码 {exitcode}；完整墙钟 {wall:.3f} 秒。

|原实例/归档种子|状态|同源B U|唯一返回端点 U|ΔU|求解调用秒数|
|---|---|---:|---:|---:|---:|
{rows}

完整成本分解、路线、逐站等待/品质/金额、模型矩阵及独立审计位于contexts各子目录；全批计数见counts.json，结构化结论见summary.json。未完成、未启动和未知字段不填0。原生HiGHS日志保存在numeric.log，以BEGIN_HIGHS/END_HIGHS分段；每条solver_options.json明确threads=1。120秒求解阶段中为接口返回与端点导出固定预留1秒，原生time_limit为119秒，无额外求解或补救。

本批为5090服务器CPU限定诊断，GPU关闭。CPU亲和性、依赖与一次资源准入见resource.json，实际内存及线程观测见telemetry.json。完整墙钟包括无数据检查、资源检查、建模、求解、审计和导出；不把MILP内部线性运算计作冻结路线请求。

未认证求解器界一律valid_upper_U=null。没有改善见证保持UNKNOWN，不能解释为局部最优。宽局部域中的见证不能单独归因于top8或regret2，也不等于60秒在线收益。

METHOD_FINAL、12终点、16/5/4/4、冻结对比方法及全部STOP保持。权重/前向/训练/在线MASKCO搜索为0；正式测试关闭，监控PAUSED，无提交或推送。本批结束，不自动追加实验。
'''.format(status=summary.get('status','NOT_COMPLETE'),hypothesis=summary.get('hypothesis','NOT_COMPLETE'),
        completed=summary.get('contexts_completed',0),exitcode=exitcode,wall=total,rows='\n'.join(rows) or '|—|未完成|—|—|—|—|')
    (OUT/'RESULTS.md').write_text(text,encoding='utf-8')


def main():
    if OUT.exists():raise FileExistsError('exclusive p07_5090 output already exists; no launch')
    OUT.mkdir(parents=True,exist_ok=False); start=time.perf_counter()
    failure=None; resource=None; exitcode=1
    telemetry=dict(peak_tree_RSS_bytes=0,maximum_observed_worker_OS_threads=0)
    try:
        import psutil
        process=psutil.Process();allowed=process.cpu_affinity()
        loads=psutil.cpu_percent(interval=.3,percpu=True)
        cpu=min(allowed,key=lambda c:(loads[c],c));process.cpu_affinity([cpu])
        if process.cpu_affinity()!=[cpu]:raise RuntimeError('launcher affinity mismatch')
        (OUT/'source').mkdir()
        for path in (Path(__file__),WORKER,WORKER.with_name('fixed_skeleton_gap_model.py')):
            name='launcher.py' if path==Path(__file__) else path.name
            shutil.copyfile(path,OUT/'source'/name)
        shutil.copyfile(P0/'numerical_request_DRAFT.json',OUT/'P0_numerical_request_DRAFT_original.json')
        request=read(P0/'numerical_request_DRAFT.json')
        save(OUT/'execution.json',dict(status='AUTHORIZED_P1_SERVER_ONCE',parent_proposal=request['proposal_id'],
            context_ids=request['context_ids_in_order'],limits=request['requested_limits'],cpu=cpu,
            gpu=False,highs_threads=1,base_ledger=[16,5,4,4],validation_added=0,
            user_authorization='authorized phase B; same eight native119; qualified isolated binding; return gate; zero retries',
            P0_preserved=True,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        request_ids=request['context_ids_in_order']
        context_path=P0.parent/'archived_contexts8_DRAFT.json'
        contexts=read(context_path)['contexts']
        if [row['id'] for row in contexts]!=request_ids or len(contexts)!=8:
            raise ValueError('locked context order/path mismatch')
        spec=importlib.util.spec_from_file_location('p04_preflight_worker',WORKER)
        worker_module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worker_module)
        if worker_module.OUT!=OUT or worker_module.P0!=P0:
            raise ValueError('actual launcher/worker OUT or P0 mismatch')
        import fixed_skeleton_gap_model as actual_model
        import profit_core as actual_core
        if Path(actual_model.__file__).resolve()!=WORKER.with_name('fixed_skeleton_gap_model.py').resolve():
            raise ValueError('local mathematical module shadowed by another copy')
        if Path(actual_core.__file__).resolve()!=(EXTENSION_ROOT/'scripts/static_profit/profit_core.py').resolve():
            raise ValueError('frozen evaluator imported from unexpected workspace')
        save(OUT/'path_review.json',dict(launcher_output=str(OUT),worker_output=str(worker_module.OUT),
            launcher_P0=str(P0),worker_P0=str(worker_module.P0),worker=str(WORKER),
            actual_model_file=actual_model.__file__,actual_profit_core_file=actual_core.__file__,
            context_manifest=str(context_path),contexts=len(contexts),matching_locked_IDs=True,
            mathematical_model_unchanged=True,previous_batches_read_only=True))
        resource=dict(cpu=cpu,cpu_initial_percent=loads[cpu],cpu_allowed_before=allowed,
            launcher_affinity=process.cpu_affinity(),cpu_model=platform.processor(),platform=platform.platform(),
            python=sys.version,available_RAM_bytes=psutil.virtual_memory().available,
            free_disk_bytes=shutil.disk_usage(str(OUT)).free,
            environment={k:os.environ.get(k) for k in ('CUDA_VISIBLE_DEVICES','JAX_PLATFORMS','OMP_NUM_THREADS',
                'OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},
            dependency_versions={k:importlib.metadata.version(k) for k in ('numpy','scipy','psutil')},
            explicit_highs_options=dict(threads=1),resource_admission_attempts=1)
        resource['admitted']=resource['available_RAM_bytes']>=4*1024**3 and resource['free_disk_bytes']>=4*1024**3
        save(OUT/'resource.json',resource)
        if not resource['admitted']:raise RuntimeError('one-shot resource admission failed; no waiting')
        expected={'numpy':'2.2.6','scipy':'1.15.3','psutil':'7.2.1'}
        if platform.python_version()!='3.10.19' or resource['dependency_versions']!=expected:
            raise ValueError('registered server dependency versions differ')
        worker_module.progress(worker_module.Ledger(OUT),engineering_preflight=True)
        checked=read(Path('/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/fixed_skeleton_gap_20261026/p05_5090/outputs/tests.json'))
        if checked['status']!='PASS' or checked['tests']!=10 or checked['errors'] or checked['failures']:
            raise RuntimeError('Inherited p05 server checks are not PASS')
        regression=read(P0.parent/'adapter_regression.json')
        if regression['status']!='B_SUBMITTED_READ_BACK_NATIVE_CHECKED_NO_OPTIMIZATION' or regression['counts']['run']!=0:
            raise RuntimeError('Prepared adapter regression identity differs')
        save(OUT/'tests_inherited.json',dict(source='p05_5090/outputs/tests.json',record=checked,checks_rerun=0,adapter_regression=regression,phase_A_identity=read(P0.parent/'stage_A_identity.json'),prior_state_and_return_checks=19))
        command=[sys.executable,'-B',str(WORKER),'numeric','--cpu',str(cpu)]
        rc,watchdog,numeric_wall=supervise(command,'numeric.log',start,cpu,'numeric',telemetry)
        save(OUT/'numeric_process.json',dict(exitcode=rc,watchdog=watchdog,wall_s=numeric_wall))
        exitcode=0 if rc==0 and watchdog is None else 1
    except BaseException as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
        save(OUT/'launcher_failure.json',failure);print(traceback.format_exc(),flush=True)
    summary=read(OUT/'summary.json') if (OUT/'summary.json').exists() else dict(
        status='NOT_COMPLETE',hypothesis='NOT_COMPLETE',contexts_completed=0,complete_contexts=[],
        counts=read(OUT/'counts.json') if (OUT/'counts.json').exists() else None)
    if exitcode!=0:
        summary['status']='NOT_COMPLETE';summary['hypothesis']='NOT_COMPLETE'
    summary['launcher_failure']=failure
    save(OUT/'summary.json',summary)
    total=time.perf_counter()-start
    render(summary,resource,total,exitcode)
    save(OUT/'process_completion.json',dict(exitcode=exitcode,complete_wall_s=time.perf_counter()-start,
        status=summary['status'],automatic_retries=0,telemetry=telemetry))
    print(json.dumps(dict(status=summary['status'],contexts=summary.get('contexts_completed'),
        hypothesis=summary['hypothesis'],output=str(OUT)),ensure_ascii=False),flush=True)
    return exitcode


if __name__=='__main__':raise SystemExit(main())
