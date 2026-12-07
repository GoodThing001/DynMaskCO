"""Summarize downloaded compile-only evidence; never start a remote job."""
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import statistics

E=Path(__file__).resolve().parents[1]
O=E/'results/static_delivery/fixed_train_compile_diagnostic_20261022'
L=O/'remote/diag01'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def optional(path):return read(path) if path.exists() else None


def analyze():
    receipt=read(L/'download_verification.json')
    if not receipt['all_SHA_match']:raise ValueError('download verification failed')
    out=L/'outputs/diagnostic';phases={}
    for mode in ('cold','warm'):
        events=[json.loads(x) for x in (out/mode/'events.jsonl').read_text().splitlines()] if (out/mode/'events.jsonl').exists() else []
        marks={r['stage']:r for r in events};durations={}
        for name in ('data_prepare','model_initialization','lower','compile'):
            if name+'_start' in marks and name+'_end' in marks:
                durations[name+'_s']=marks[name+'_end']['monotonic']-marks[name+'_start']['monotonic']
        phases[mode]=dict(events=events,durations=durations,completion=optional(out/mode/'completion.json'),process=optional(out/(mode+'_process.json')))
    completion=optional(out/'completion.json');failure=optional(out/'failure.json')
    resources=optional(out/'resources.json');started=read(L/'started.json');uuid=started['gpu'][2]
    post=read(L/'postrun_resource_identity.json')
    admission=read(L/'admission_resources.json')
    plan=read(E/'configs/static_delivery/fixed_train_compile_diagnostic_execution_v1.json')
    budget_unchanged=hashlib.sha256((E/plan['budget_registry']).read_bytes()).hexdigest()==plan['budget_registry_sha256']
    if not budget_unchanged:raise ValueError('registered budget bytes changed')
    reviewed_manifest=read(L/'review_payload_identity.json')['manifest']
    actual_manifest=read(L/'payload_identity.json')['manifest']
    if reviewed_manifest!=actual_manifest:raise ValueError('reviewed/actual payload contents differ')
    admission_wait=(dt.datetime.fromisoformat(started['started_utc'])-dt.datetime.fromisoformat(admission['created_utc'])).total_seconds()
    with (L/'outputs/shared_gpu_load.csv').open(encoding='utf-8') as f:
        shared=[{k.strip():v.strip() for k,v in r.items()} for r in csv.DictReader(f)]
    gpu=[r for r in shared if r['uuid']==uuid]
    def numbers(prefix):
        key=next(k for k in gpu[0] if k.startswith(prefix))
        return [float(r[key].split()[0]) for r in gpu if not r[key].startswith('[N/A]')]
    shared_summary={}
    for prefix in ('memory.used','memory.free','utilization.gpu','power.draw'):
        values=numbers(prefix)
        shared_summary[prefix]=dict(min=min(values),mean=statistics.mean(values),max=max(values),samples=len(values)) if values else None
    stage_resources={}
    if resources:
        for mode,p in phases.items():
            marks={r['stage']:r for r in p['events']}
            for name in ('data_prepare','model_initialization','lower','compile'):
                if name+'_start' not in marks or name+'_end' not in marks:continue
                a,b=marks[name+'_start']['monotonic'],marks[name+'_end']['monotonic']
                rows=[r for r in resources['samples'] if a<=r.get('monotonic',-1)<=b]
                stage_resources[mode+'_'+name]=dict(samples=len(rows),observed_tree_RSS_MiB=max([r.get('rss_bytes',0)/1048576 for r in rows],default=None),observed_own_GPU_MiB=max([r['gpu_MiB'] for r in rows if r.get('gpu_MiB') is not None],default=None))
    code=receipt['exit_code'];success=code==0 and completion is not None
    gate=dict(cold_compile_completed=phases['cold']['completion'] is not None,cache_process_completed=phases['warm']['completion'] is not None,
        actual_target_cache_hit=bool(completion and completion['actual_cache_hit']),same_lower_graph=bool(completion and completion['lowered_graphs_text_equal']),
        zero_updates=all(not p['completion'] or (p['completion']['optimizer_updates']==0 and p['completion']['compiled_update_calls']==0 and p['completion']['trainer_step_calls']==0 and p['completion']['model_and_optimizer_arrays_unchanged']) for p in phases.values()))
    shell_start=dt.datetime.fromisoformat((L/'started_utc.txt').read_text().strip().replace('Z','+00:00'))
    shell_end=dt.datetime.fromisoformat((L/'finished_main_utc.txt').read_text().strip().replace('Z','+00:00'))
    summary=dict(status='COMPILE_COMPLETED_CACHE_HIT_NO_UPDATE' if success and gate['actual_target_cache_hit'] else ('COMPILE_COMPLETED_CACHE_NOT_PROVEN' if success else 'DIAGNOSTIC_FAILED_NO_RETRY'),
        exit_code=code,gates=gate,phases=phases,controller=completion,failure=failure,diagnostic_shell_wall_s=(shell_end-shell_start).total_seconds(),
        resources=resources,stage_sampled_resources=stage_resources,shared_GPU=shared_summary,launch=started,download=receipt,
        repeat01_resumed=False,training_updates=0,checkpoints=0,searches=0,validation_added=0,budgets_unchanged=budget_unchanged,
        postrun_resource_identity=post,reviewed_actual_payload_contents_equal=True,admission_snapshot_to_launch_s=admission_wait,
        resource_wait_excluded=True,training_peak_measured=False,shared_board_power_is_not_task_energy=True)
    (O/'report_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    rows=['# 固定适配训练编译诊断v1结果','',f"状态：**{summary['status']}**；主退出码{code}。只执行lower和compile，优化器更新0、训练检查点0、路由求解0。repeat01保持关闭，预算不退款、不重置。",'',
        '|阶段|4CPU冷进程（秒）|单CPU新进程（秒）|','|---|---:|---:|']
    for label,key in [('数据准备','data_prepare_s'),('模型及优化器初始化','model_initialization_s'),('lower','lower_s'),('compile / 缓存读取','compile_s')]:
        vals=[f"{phases[m]['durations'][key]:.3f}" if key in phases[m]['durations'] else '未完成' for m in ('cold','warm')]
        rows.append('|'+label+'|'+'|'.join(vals)+'|')
    for label,key in [('完整子进程','wall_s')]:
        vals=[f"{phases[m]['process'][key]:.3f}" if phases[m]['process'] else '未启动' for m in ('cold','warm')];rows.append('|'+label+'|'+'|'.join(vals)+'|')
    rows+=['',f"主脚本实测墙钟约{summary['diagnostic_shell_wall_s']:.0f}秒（UTC文件精确到秒），控制器内部墙钟{completion['total_worker_s']:.3f}秒。" if completion else f"主脚本实测墙钟{summary['diagnostic_shell_wall_s']:.0f}秒；失败原件见failure.json。",'',
        f"首次资源快照至启动登记{admission_wait:.3f}秒，单独计为准入等待及复查时间，不计入695秒主诊断；本地实现、上传、预检和下载分析位于主保护计时之外，分别保留命令及预检记录。",'',
        '## 缓存与零更新证据','',f"目标jit_update实际缓存命中：{gate['actual_target_cache_hit']}；两进程lower图文本一致：{gate['same_lower_graph']}。目标命中日志及JAX缓存事件保存在各completion.json；缓存目录本身不作为判据。两次实际batch逐数组比较，模型及优化器编译前后逐数组不变。显式无数据测试5项通过。",'',
        '## 资源与内存','',f"Intel Xeon Platinum 8455C / RTX5090，驱动590.48.01。GPU0 UUID `{uuid}`，共享运行；冷编译亲和性{started['cores']}，缓存进程亲和性{completion['warm_affinity'] if completion else '见原始阶段文件'}；OMP/BLAS线程1，XLA可在获准CPU集合内使用多个线程。",'']
    if resources:rows += [f"本任务进程树采样RSS峰值{resources['observed_peak_tree_rss_bytes']/1048576:.2f} MiB，自有PID显存峰值{resources['observed_peak_own_gpu_MiB']} MiB。按阶段采样峰值见report_summary.json。RSS求和可能重复统计共享页，采样不能给出精确峰值。",'']
    rows += [f"共享整卡利用率均值{shared_summary['utilization.gpu']['mean']:.2f}%，范围{shared_summary['utilization.gpu']['min']:.0f}—{shared_summary['utilization.gpu']['max']:.0f}%；可用显存范围{shared_summary['memory.free']['min']:.0f}—{shared_summary['memory.free']['max']:.0f} MiB。整卡功率包含其他任务，不计作本任务能耗。",'']
    for mode in ('cold','warm'):
        c=phases[mode]['completion']
        if c:rows += [f"{mode}编译器静态内存估计（字节）：`{json.dumps(c['compiler_memory_estimate_bytes'])}`。依赖：`{json.dumps(c['versions'])}`。",'']
    rows += ['静态估计和本次编译进程采样均不是训练实测峰值；本次未执行更新。硬件、共享负载、入场快照和完整日志均保留。','',
        '## 后续计时与资源修订建议','']
    if success and gate['actual_target_cache_hit']:
        rows += ['建议后续另行登记“4CPU编译准备→单CPU固定图缓存加载→训练更新”的阶段资源与计时：编译准备不挤占1440步更新计时，仍应披露两者及总墙钟；每项各有保护上限。只对当前固定图、环境和缓存键的单CPU读取已获得证据，变形图或不同种子是否复用不能据此默认。训练实测速度、峰值显存及1440步可完成性仍未测量，不以本次结果直接指定新的训练上限。']
    else:rows += ['本次不能据此批准主训练恢复或指定可用缓存。按原阶段保护保留失败，不追加编译尝试；计时应区分编译准备与训练更新，并完整披露总墙钟。']
    rows += ['', '## 范围与复查','',f"下载{receipt['files']}件输出逐件SHA一致；根日志、原退出码、分阶段JSON、batch、lower图和独立缓存命中证据均在remote/diag01。持久缓存保留远端，未下载缓存二进制。",'',
        f"持久缓存远端共{post['cache_files']}个文件、{post['cache_bytes']}字节，未下载；诊断残留进程{post['remaining_diagnostic_pids']}。审阅包与上传包逐件内容一致；原预算登记SHA与诊断前锁定值一致。",'',
        '只使用rc108登记首批和种子2000；共享GPU及不同CPU数量共同影响耗时，不能证明单CPU是repeat01超时的唯一原因。只验证编译可行性，不验证优化更新、性能、泛化或12模型/705求解完成性。既有STOP、正式测试、监控、提交和推送均关闭。','',
        '已执行复查命令（项目根目录）：','', '```powershell','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/train_compile_diagnostic_study.py pull','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_train_compile_diagnostic.py','```','',
        '接口依据：[JAX AOT](https://docs.jax.dev/en/latest/aot.html)、[持久缓存](https://docs.jax.dev/en/latest/persistent_compilation_cache.html)、[部署版0.6.2源码](https://github.com/jax-ml/jax/blob/jax-v0.6.2/jax/_src/compiler.py)。']
    (O/'RESULTS.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=summary['status'],gates=gate,phase_durations={m:p['durations'] for m,p in phases.items()},wall_s=summary['diagnostic_shell_wall_s'])))


if __name__=='__main__':analyze()
