"""Analyze recovered repeat02 evidence without loading a model or solving routes."""
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import statistics

E=Path(__file__).resolve().parents[1]
O=E/'results/static_delivery/fixed_adapt_repeat02_20261022'
L=O/'remote/repeat02';P=L/'outputs/panel'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def csv_write(path,rows):
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)


def verify_streams(plan,spec,training,metrics):
    import numpy as np
    pool=plan['teachers'][str(spec['fold'])];count=pool['count']
    assert training['teacher_file_sha256']==pool['sha256'] and training['teacher_count']==count
    assert all(training[k]==spec[k] for k in spec)
    rng=np.random.default_rng(spec['train_seed'])
    masks=[list(map(int,rng.choice(np.arange(1,101),20,replace=False))) for _ in range(1440)]
    assert training['masks']==masks
    rng=np.random.default_rng(spec['shuffle_seed']);indices=[]
    while len(indices)<1440:indices.extend(map(int,rng.permutation(count)))
    assert training['teacher_indices']==indices[:1440]
    assert [r['step'] for r in metrics]==list(range(1,1441))
    for row,index in zip(metrics,indices):
        assert row['teacher_index']==index and row['case']==pool['tasks'][index]['case']
        assert row['updated_parameter_leaves']>0 and math.isfinite(row['loss']) and math.isfinite(row['gradient_norm'])


def phase_resources(folder,phase):
    a=read(folder/(phase+'_start.json'))['phase_start_monotonic'];b=read(folder/(phase+'_end.json'))['monotonic']
    samples=[r for r in read(folder/'resources.json')['samples'] if a<=r.get('monotonic',-1)<=b]
    return dict(samples=len(samples),RSS_MiB=max([r.get('rss_bytes',0)/2**20 for r in samples],default=None),
        own_GPU_MiB=max([r['gpu_MiB'] for r in samples if r.get('gpu_MiB') is not None],default=None))


def analyze():
    plan=read(E/'configs/static_delivery/fixed_adapt_repeat02_execution_v1.json')
    receipt=read(L/'download_verification.json');identity=read(L/'postrun_identity_verification.json')
    inventory=read(L/'outputs/batch_inventory.json');manifest=read(L/'output_manifest.json')
    assert receipt['all_SHA_match'] and identity['source_match'] and not identity['remaining_own_processes']
    assert int((L/'run.exit').read_text())==int((L/'process.exit.original').read_text())==receipt['exit_code']==1
    assert sha(E/plan['registry'])==plan['registry_sha256']
    previous=read(E/plan['previous_plan']);assert sha(E/previous['registry'])==previous['registry_sha256']
    registry=read(E/plan['registry']);assert [registry['reserved_or_spent'][str(f)]['maskco_base'] for f in range(4)]==[16,5,4,4]
    assert not inventory['completed_cell_ids'] and inventory['all_search_not_started']
    missing=inventory['not_started_models'];models=[];stage_rows=[];phase_peaks={};checkpoints=[]
    for spec in plan['training']:
        folder=P/'training'/spec['id'];prep=P/'preparation'/spec['id'];completion=folder/'completion.json'
        if not completion.exists():
            assert spec['id'] in missing and not folder.exists() and not prep.exists()
            models.append(dict(id=spec['id'],fold=spec['fold'],repeat=spec['repeat'],train_seed=spec['train_seed'],status='NOT_STARTED',steps=None));continue
        c=read(completion);pc=read(prep/'completion.json');metadata=read(folder/'checkpoint/checkpoint.json');training=read(folder/'training_plan.json')
        metrics=read(folder/'training_metrics.json')
        with (folder/'training_metrics.jsonl').open(encoding='utf-8') as f:logged=[json.loads(line) for line in f]
        assert metrics==logged;verify_streams(plan,spec,training,metrics)
        assert c['status']=='COMPLETE_1440' and c['steps']==c['compiled_update_calls']==metadata['steps']==1440
        assert c['extra_optimizer_updates']==0 and not c['training_cache_requests'] and pc['steps']==0
        assert c['target_cache']['actual_target_hit'] and c['target_cache']['events']['/jax/compilation_cache/cache_hits']==1
        assert metadata['model']==dict(variant='maskco_base',profile='maskco_256',seed=spec['train_seed'])
        assert metadata['metadata']['seed_identity']==spec and metadata['metadata']['training_tasks']==plan['teachers'][str(spec['fold'])]['tasks']
        assert metadata['learning_rate']==metadata['weight_decay']==1e-4
        assert metadata['research_lock_sha256']==read(P/'initial_freeze.json')['sha256']
        assert sha(folder/'checkpoint/checkpoint.json')==c['checkpoint_metadata_sha256']
        for name,h in metadata['files'].items():
            relative=(folder/'checkpoint'/name).relative_to(L).as_posix();assert manifest[relative]==h
            remote=read(L/'started.json')['remote']+'/'+relative
            assert dict(remote=remote,sha256=h) in receipt['checkpoints_retained_remote']
        checkpoints.append(dict(id=spec['id'],metadata_sha256=c['checkpoint_metadata_sha256'],remote_directory=remote.rsplit('/',1)[0],files=metadata['files'],weights_downloaded=False))
        expected_progress=['step_1']+['step_'+str(i) for i in range(120,1441,120)]
        events=[json.loads(x) for x in (folder/'events.jsonl').read_text().splitlines()]
        assert [r['stage'] for r in events if r['stage'].startswith('step_')]==expected_progress
        assert read(folder/'training_start.json')['optimizer_updates']==0 and read(folder/'training_end.json')['optimizer_updates']==1440
        times={};peak={}
        for stage,target,cap in [('prepare',prep,1800),('load',folder,300),('training',folder,1800),('export',folder,300)]:
            seconds=read(target/(stage+'_end.json'))['phase_wall_s'];assert seconds<=cap
            times[stage+'_s']=seconds;peak[stage]=phase_resources(target,stage)
            stage_rows.append(dict(id=spec['id'],stage=stage,seconds=seconds,cap_s=cap,**peak[stage]))
        prep_process=read(P/(spec['id']+'_prepare.log.exit.json'));train_process=read(P/(spec['id']+'_train.log.exit.json'))
        assert prep_process['exit_code']==train_process['exit_code']==0 and not prep_process['automatic_retry'] and not train_process['automatic_retry']
        prep_affinity=read(prep/'identity.json')['cpu_affinity'];train_identity=read(folder/'identity.json')
        assert 1<=len(prep_affinity)<=4 and train_identity['cpu_affinity']==[9]
        assert all(train_identity['flags'][k]=='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))
        phase_peaks[spec['id']]=peak
        models.append(dict(id=spec['id'],fold=spec['fold'],repeat=spec['repeat'],train_seed=spec['train_seed'],status='COMPLETE_1440',steps=1440,
            teacher_count=c['teacher_count'],equivalent_traversals=1440/c['teacher_count'],**times,
            total_child_wall_s=prep_process['wall_s']+train_process['wall_s'],
            process_and_interphase_overhead_s=prep_process['wall_s']+train_process['wall_s']-sum(times.values()),
            prepare_cache_hit=pc['cache']['actual_target_hit'],single_CPU_load_cache_hit=c['target_cache']['actual_target_hit'],
            training_target_cache_requests=0,compile_CPUs=','.join(map(str,prep_affinity)),train_CPU=9,
            first_loss=metrics[0]['loss'],last_loss=metrics[-1]['loss'],checkpoint_metadata_sha256=c['checkpoint_metadata_sha256']))
    complete=[r for r in models if r['status']=='COMPLETE_1440'];assert len(complete)==6 and len(missing)==6
    assert sum(r['steps'] for r in complete)==8640
    admission=read(P/'f2_r0_resource_admission.json');free=admission['free_GPU_MiB'];threshold=plan['resource_gates']['minimum_free_gpu_MiB']
    assert free<threshold and len(admission['compile_cpus'])==4
    assert all(admission['cpu_percent'][i]<10 for i in admission['compile_cpus'])
    assert admission['available_RAM_GiB']>=8 and admission['disk_free_GiB']>=15
    failure=read(P/'failure.json');assert failure['error']=='RuntimeError: resource admission unavailable; no stage started'
    with (L/'outputs/shared_gpu_load.csv').open(encoding='utf-8') as f:
        shared=[{k.strip():v.strip() for k,v in row.items()} for row in csv.DictReader(f)]
    gpu=[r for r in shared if r['uuid']==admission['GPU_uuid']]
    shared_stats={}
    for key in ('utilization.gpu [%]','memory.free [MiB]','memory.used [MiB]','power.draw [W]'):
        vals=[float(r[key].split()[0]) for r in gpu if not r[key].startswith('[N/A]')]
        shared_stats[key]=dict(samples=len(vals),minimum=min(vals),sample_mean=statistics.mean(vals),maximum=max(vals))
    resources=read(P/'resources.json');resources.pop('samples',None)
    start=dt.datetime.fromisoformat((L/'started_utc.txt').read_text().strip().replace('Z','+00:00'))
    end=dt.datetime.fromisoformat((L/'finished_main_utc.txt').read_text().strip().replace('Z','+00:00'))
    sums={phase:sum(r[phase+'_s'] for r in complete) for phase in ('prepare','load','training','export')}
    for name in ('checkpoint_lock_before_evaluation.json','independent_verification.json','final_freeze.json','completion.json'):assert not (P/name).exists()
    summary=dict(status='FAILED_INCOMPLETE_RESOURCE_ADMISSION',primary_metric_status='NOT_COMPLETE',primary_geometry_macro_delta_U=None,
        completed_models=6,expected_models=12,completed_solves=0,expected_solves=705,verified_optimizer_updates=8640,
        not_started_models=missing,not_started_cells=inventory['not_completed_cells'],exit_code=1,
        failure=dict(**failure,failed_before_model='f2_r0',free_GPU_MiB=free,required_GPU_MiB=threshold,shortfall_MiB=threshold-free,
            compile_CPUs=admission['compile_cpus'],available_RAM_GiB=admission['available_RAM_GiB'],disk_free_GiB=admission['disk_free_GiB']),
        total_main_wall_s=(end-start).total_seconds(),worker_wall_s=failure['wall_s'],registered_global_cap_s=120000,
        phase_sums_s=sums,child_wall_sum_s=sum(r['total_child_wall_s'] for r in complete),
        phase_sums_total_s=sum(sums.values()),main_outside_phase_s=(end-start).total_seconds()-sum(sums.values()),
        models=models,training_phase_resources=phase_peaks,resources=resources,shared_GPU=shared_stats,
        runtime_identity=read(P/'identity.json'),postrun_identity=identity,checkpoints=checkpoints,download=receipt,
        training_logs_checked=6,preparation_cache_hits=sum(r['prepare_cache_hit'] for r in complete),load_cache_hits=6,
        cost_and_profit_metrics=None,feasibility_rate=None,search_failure_rate=None,vehicles=None,anytime_1_10_60=None,
        training_net_profit_variability=None,search_net_profit_variability=None,
        final_freeze_and_route_audit='NOT_REACHED_NO_NEW_SEARCH_ROUTES',initial_freeze=read(P/'initial_freeze.json'),
        budget_counts=[16,5,4,4],budget_originals_unchanged=True,zero_retry=True,formal_test=False,
        full_12_checkpoint_lock=False,historical_geometry_visibility=True,queue_and_deployment_wall_s=None)
    write(O/'report_summary.json',summary);write(O/'checkpoint_catalog.json',dict(checkpoints=checkpoints,large_files_downloaded=False,source='checkpoint metadata crosschecked against job-end manifest'))
    csv_write(O/'training_stage_summary.csv',models);csv_write(O/'training_phase_resources.csv',stage_rows)
    table=['|模型 / 根种子|教师数 / 等效遍历|编译准备(s)|单CPU加载(s)|1440更新(s)|保存导出(s)|完整两子进程(s)|准备/加载缓存命中|',
        '|---|---|---:|---:|---:|---:|---:|---|']
    for r in complete:table.append(f"|{r['id']} / {r['train_seed']}|{r['teacher_count']} / {r['equivalent_traversals']:.4f}|{r['prepare_s']:.3f}|{r['load_s']:.3f}|{r['training_s']:.3f}|{r['export_s']:.3f}|{r['total_child_wall_s']:.3f}|{int(r['prepare_cache_hit'])}/1|")
    text=['# repeat02结果：六模型完成，资源准入停止','',
        '**FAILED_INCOMPLETE_RESOURCE_ADMISSION；主退出1；主要指标NOT_COMPLETE。** 已完成fold0/1各3个1440步模型，共8640次更新；fold2/3六模型及全部705次求解未启动。没有本批净效益或算法比较结果。','',
        f"第7模型f2_r0启动前，共享GPU0可用显存{free:.0f} MiB，低于登记门槛{threshold:.0f} MiB（差{threshold-free:.0f} MiB）。当时4个可用编译核、RAM {admission['available_RAM_GiB']:.2f} GiB、磁盘{admission['disk_free_GiB']:.2f} GiB均通过；唯一未通过项是GPU可用显存。原执行器按规则停止，未等待重入、降低门槛、重试或补跑。此次没有发生已启动训练阶段超时，也没有证据表明发生OOM。",'',
        '## 训练与完整耗时','',*table,'',
        f"六模型全部从0完成1440更新，首步及每120步日志齐全，最终检查点元数据与最终输出清单一致；所有12个准备/训练子进程退出0。训练计时包含每批特征、传输、更新、同步及日志。最短/最长1440步训练为{min(r['training_s'] for r in complete):.3f}/{max(r['training_s'] for r in complete):.3f}秒，均在1800秒内；加载均在300秒内，准备及导出分别在1800/300秒内。",'',
        f"准备合计{sums['prepare']:.3f}秒、加载{sums['load']:.3f}秒、更新{sums['training']:.3f}秒、导出{sums['export']:.3f}秒；阶段合计{sum(sums.values()):.3f}秒。两子进程合计{summary['child_wall_sum_s']:.3f}秒。主脚本墙钟{summary['total_main_wall_s']:.0f}秒（3小时8分7秒，起止UTC精确到秒），worker记录{summary['worker_wall_s']:.3f}秒，未触及120000秒总保护。主墙钟减阶段合计的{summary['main_outside_phase_s']:.3f}秒包含进程启动、收尾、调度、初始冻结核验及失败资源检查。",'',
        f"开始{start.isoformat()}，结束{end.isoformat()}；北京时间分别为{start.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat()}与{end.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat()}。排队/本地准备、部署和预检不计入主墙钟；未保存这些活动的独立完整耗时，不能把它们算作训练时间或用时间差推算纯排队。",'',
        '## 缓存、身份与资源','',
        '首模型准备阶段对目标jit_update未命中，在准备阶段完成新编译；其余5模型准备命中。六次单CPU加载均有目标命中日志和JAX命中事件，训练阶段目标缓存请求均0。全部样本索引、mask20序列、初始化/mask/shuffle种子和教师SHA与登记一致；模型、CE和原Trainer未改变，只保存1440步最终权重。', '',
        f"{identity['cpu_model']}，共享RTX5090 GPU0（UUID `{admission['GPU_uuid']}`），驱动590.48.01。训练固定CPU9、OMP/BLAS线程1；各模型编译亲和性详见CSV（最多4核），不称全流程单CPU。JAX/jaxlib 0.6.2、Flax0.10.4、Optax0.2.4、NumPy2.2.6、psutil7.2.1；训练default、autotune4，JAX显存比例0.125、预分配关闭。推理highest尚未执行。",'',
        f"本批进程树采样RSS峰值{resources['observed_peak_tree_rss_bytes']/2**20:.2f} MiB，自有PID显存峰值{resources['observed_peak_own_gpu_MiB']:.0f} MiB；逐阶段采样资源见training_phase_resources.csv。RSS求和可重复计共享页，采样峰值不是精确上界。共享GPU0利用率采样均值{shared_stats['utilization.gpu [%]']['sample_mean']:.2f}%，范围{shared_stats['utilization.gpu [%]']['minimum']:.0f}—{shared_stats['utilization.gpu [%]']['maximum']:.0f}%；可用显存采样范围{shared_stats['memory.free [MiB]']['minimum']:.0f}—{shared_stats['memory.free [MiB]']['maximum']:.0f} MiB。整卡功率不能当作本任务能耗。",'',
        '## 数据回收与未完成部分','',
        f"已下载{receipt['downloaded']}件输出并逐件SHA核验；另6件根日志/退出码/时间/清单SHA通过，23件运行源码/协议身份一致，无本批残留进程。12个权重/优化器大文件仍留远端，未下载；六份检查点元数据的文件SHA与结束时输出清单一致，原路径及完整SHA见checkpoint_catalog.json及remote/repeat02/download_verification.json。",'',
        '未启动模型：'+', '.join(missing)+'。全部705个单元未启动（MASKCO423、ALNS141、原VNS141）；逐ID清单保留于outputs/batch_inventory.json和report_summary.json。12模型锁未形成，初始72项冻结核验通过；最终冻结核验及705份独立路线审计未进入，没有新搜索路线需要重放。未重复全仓审查、模型执行或路线搜索。', '',
        '|待评估项|本批状态|','|---|---|','|60秒几何等权MASKCO−ALNS ΔU|NOT_COMPLETE，无数值|','|逐实例/种子/几何收益及成本、车辆数|未产生|','|1/10/60秒、可行率、搜索失败率|未产生，不填0|','|净效益训练波动及搜索波动|不可估计|','|相对原VNS|未产生，身份不升级|','',
        '六个已完成模型只证明所测共享资源条件下分阶段编译、实际缓存加载和1440次更新可完成，不能证明业务收益、稳定性或泛化。单纯CE变化不替代净效益；这是四个历史可见几何上的未完成条件性重复评估，正式测试未开。预算原件不变，基础累计16/5/4/4，不退款不重置。repeat01及v0—v3封存不变。此次结束后不自动恢复或追加实验。','',
        '## 复查入口','',
        '机器汇总：report_summary.json；逐模型阶段：training_stage_summary.csv；逐阶段采样：training_phase_resources.csv；检查点目录：checkpoint_catalog.json；原始材料：remote/repeat02/outputs/。','',
        '已执行命令（项目根目录）：','', '```powershell','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat02_study.py pull','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_repeat02.py','```','',
        'm1、WM、刷新、四标签替换、偏好采集STOP保持；偏好训练NOT_TRAINED；GVNS不追加。正式101—110、outer-test、提交和推送关闭。总汇报后暂停本监控。']
    (O/'RESULTS.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print(json.dumps(dict(status=summary['status'],models=6,solves=0,updates=8640,main_wall_s=summary['total_main_wall_s'],phase_sums_s=sums,
        peak_RSS_MiB=resources['observed_peak_tree_rss_bytes']/2**20,peak_GPU_MiB=resources['observed_peak_own_gpu_MiB'],source_checks=23,root_checks=6,downloaded=receipt['downloaded'])))


if __name__=='__main__':analyze()
