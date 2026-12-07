"""Summarize the registered repetition panel from downloaded failed-run evidence."""
import csv
import datetime
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import EXTENSION_ROOT as E

O=E/'results/static_delivery/fixed_adapt_repeat_20261022'
L=O/'remote/repeat01'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,value):
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
def csvout(path,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def link(label,path):return '['+label+']('+path.as_posix()+')'


def main():
    plan=read(E/'configs/static_delivery/fixed_adapt_repeat_execution_v1.json')
    started=read(L/'started.json');download=read(L/'download_verification.json')
    manifest=read(L/'output_manifest.json');root=read(L/'root_download_verification.json')
    for name,h in manifest.items():
        if sha(L/name)!=h:raise ValueError('download SHA mismatch: '+name)
    for name,item in root['files'].items():
        if sha(L/name)!=item['sha256']:raise ValueError('root evidence SHA mismatch: '+name)
    assert len(manifest)==download['verified_files']==12 and download['remote_checkpoints']==[]
    assert int((L/'run.exit').read_text())==1 and int((L/'process.exit.original').read_text())==1
    assert not root['owned_worker_processes'] and root['training_attempt_directories']==['f0_r0'] and not root['checkpoint_files']
    child=read(L/'outputs/panel/f0_r0_train.log.exit.json');assert child['exit_code']==124 and child['cap_s']==1800
    failure=read(L/'outputs/panel/failure_all.json');resources=read(L/'outputs/panel/resources_all.json')
    identity=read(L/'outputs/panel/identity_all.json')
    training_plan=read(L/'outputs/panel/training/f0_r0/training_plan.json')
    assert training_plan['train_seed']==training_plan['mask_seed']==2000 and training_plan['shuffle_seed']==2001
    assert training_plan['steps']==1440 and len(training_plan['teacher_indices'])==len(training_plan['masks'])==1440
    assert read(L/'outputs/panel/initial_freeze.json')['files']==72
    assert sha(E/'configs/static_delivery/fixed_adapt_repeat_execution_v1.json')==started['plan_sha256']
    assert sha(E/plan['registry'])==plan['registry_sha256']
    assert not (L/'outputs/panel/independent_verification.json').exists()
    for n,h in plan['source_sha256'].items():assert sha(E/n)==h,n
    training=[]
    for spec in plan['training']:
        failed=spec['id']=='f0_r0'
        training.append(dict(id=spec['id'],fold=spec['fold'],repeat=spec['repeat'],train_seed=spec['train_seed'],
            mask_seed=spec['mask_seed'],shuffle_seed=spec['shuffle_seed'],expected_steps=1440,
            status='FAILED_TRAINING_TIMEOUT' if failed else 'NOT_STARTED_AFTER_FIRST_FAILURE',
            attempted=failed,exit_code=124 if failed else None,observed_completed_steps=None,
            final_checkpoint=False,elapsed_s=child['elapsed_s'] if failed else None))
    cells=[dict(**cell,status='NOT_STARTED_AFTER_FIRST_TRAINING_FAILURE',attempted=False,
        net_benefit_U=None,equivalent_loss_cost_U=None,quality_loss_value_U=None,distance_km=None,
        refrigeration_cost_U=None,used_vehicles=None,feasible=None,U_1s=None,U_10s=None,U_60s=None,elapsed_s=None)
        for cell in plan['cells']]
    folds=[];cases=[]
    for fold in range(4):
        for method in ('maskco_base','alns','vns'):
            n=sum(c['fold']==fold and c['method']==method for c in cells)
            folds.append(dict(fold=fold,method=method,expected=n,attempted=0,completed=0,missing=n,
                net_benefit_U=None,base_minus_alns_U=None,base_minus_vns_U=None,feasibility_rate=None,solver_failure_rate=None))
        for case in plan['folds'][fold]['validation']:
            cases.append(dict(fold=fold,case=case,expected_base=9,expected_alns=3,expected_vns=3,observed=0,
                base_U=None,alns_U=None,vns_U=None,base_minus_alns_U=None,base_minus_vns_U=None,
                training_variability_U=None,search_variability_U=None))
    assert len(training)==12 and len(cells)==705 and len(cases)==47
    with (L/'outputs/shared_gpu_load.csv').open(encoding='utf-8') as f:raw=list(csv.DictReader(f,skipinitialspace=True))
    gpu_rows=[r for r in raw if r['uuid'].strip()==started['gpu'][2]]
    gpu={}
    for field in ('memory.used [MiB]','memory.free [MiB]','utilization.gpu [%]','utilization.memory [%]','power.draw [W]'):
        values=[float(re.search(r'[0-9.]+',r[field]).group()) for r in gpu_rows if re.search(r'[0-9.]+',r[field])]
        gpu[field]=dict(samples=len(values),mean=statistics.mean(values),minimum=min(values),maximum=max(values))
    utc=lambda name:datetime.datetime.fromisoformat((L/name).read_text().strip().replace('Z','+00:00'))
    shell_s=(utc('finished_main_utc.txt')-utc('started_utc.txt')).total_seconds()
    log=(L/'outputs/panel/f0_r0_train.log').read_text(encoding='utf-8')
    assert 'Compiling 597 configs for 30 fusions on a single thread.' in log
    step_rows=[]
    for line in log.splitlines():
        try:row=json.loads(line)
        except json.JSONDecodeError:continue
        if row.get('phase')=='train':step_rows.append(row)
    assert not step_rows
    missing=[name for name in ('checkpoint_lock_before_evaluation.json','independent_verification.json','completion.json','final_freeze.json')
        if not (L/'outputs/panel'/name).exists()]
    registry=read(E/plan['registry'])
    summary=dict(status='FAILED_INCOMPLETE_NO_PERFORMANCE_DATA',reported=False,main_exit=1,first_train_exit=124,
        completed_models=0,training_expected=12,training_attempted=1,training_failed=1,training_not_started=11,
        completed_solves=0,solves_expected=705,solves_attempted=0,solves_not_started=705,
        primary_metric=dict(status='NOT_COMPLETE',value_U=None,metric=plan['primary']['metric'],aggregation=plan['primary']['aggregation']),
        independent_route_audit=dict(status='NOT_REACHED_NO_SOLVE_ROUTES',saved_new_routes=0,evaluated_new_routes=0),
        training_update_count_observed=None,final_checkpoints=0,weights_downloaded=0,weights_retained_remote=0,
        initial_scientific_freeze_passed_files=72,final_scientific_freeze='NOT_REACHED',
        download=dict(output_files_SHA_verified=len(manifest),root_files_SHA_verified=len(root['files']),source_pins_match=True),
        missing_artifacts=missing,failure=failure,
        timing=dict(start_utc=utc('started_utc.txt').isoformat(),end_utc=utc('finished_main_utc.txt').isoformat(),
            start_Beijing=utc('started_utc.txt').astimezone(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
            end_Beijing=utc('finished_main_utc.txt').astimezone(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
            first_training_job_s=child['elapsed_s'],parent_resources_wall_s=resources['elapsed_s'],shell_window_s=shell_s,
            cpu_user_system_s=None,GPU_exclusive_compute_s=None,loading_warmup_s=None,compile_s=None,gradient_update_s=None),
        resource=dict(cpu_model=identity['cpu_model'],affinity=identity['cpu_affinity'],threads=identity['threads'],
            python=identity['python'],versions=identity['versions'],gpu=started['gpu'],shared=True,allocator_fraction=started['allocator_fraction'],
            observed_own_peak_gpu_MiB=resources['observed_peak_own_gpu_MiB'],
            observed_peak_tree_RSS_MiB=resources['observed_peak_tree_rss_bytes']/2**20,
            own_resource_samples=len(resources['samples']),shared_gpu_samples=len(gpu_rows),shared_gpu_statistics=gpu,
            limitations='sampled RSS/VRAM peaks; shared board utilization/power include other work; power is not own energy; wall window not CPU or GPU exclusive compute time'),
        observed_last_activity='XLA autotuning: compiling597 configs for30 fusions on a single thread; no120-step progress record',
        explanation='first training hit1800s protection without a final checkpoint; compilation/gradient time split and completed update count not measurable from saved logs',
        scientific_interpretation='execution incomplete; cannot infer relative net benefit, stability, feasibility or method superiority',
        budget_reserved_or_spent=registry['reserved_or_spent'],refund=False,retry=False,
        formal_test=False,outer_test=False,remaining_owned_workers=root['owned_worker_processes'])
    save(O/'report_summary.json',summary)
    save(O/'resource_summary.json',summary['resource'])
    csvout(O/'training_job_status.csv',training);csvout(O/'solve_cell_status.csv',cells)
    csvout(O/'per_fold_method_status.csv',folds);csvout(O/'per_case_status.csv',cases)
    peak=summary['resource']['observed_peak_tree_RSS_MiB'];util=gpu['utilization.gpu [%]'];free=gpu['memory.free [MiB]']
    report=f'''# 固定冷链MASKCO条件性重复评估v1：结果总汇报

**状态：FAILED_INCOMPLETE_NO_PERFORMANCE_DATA。唯一主要指标NOT_COMPLETE，ΔU未产生。** 首项训练f0_r0触及1800秒保护，子进程退出124；主进程退出1并停止后续启动。未自动重试或追加实验。

## 执行完整性

|项目|已完成/计划|失败|未启动|结论|
|---|---:|---:|---:|---|
|最终1440步模型|0/12|首项训练1次|其余11项|没有生成最终权重；不能把训练计划当成已完成更新|
|基础MASKCO严格60秒求解|0/423|没有启动求解|423|U、成本、可行率和耗时无观测|
|固定ALNS严格60秒求解|0/141|没有启动求解|141|没有同批控制结果|
|原VNS严格60秒求解|0/141|没有启动求解|141|没有同批控制结果|
|独立新路线重算|0份|流程未到达|705求解均缺失|无独立路线核验通过的成绩，不以空集合标PASS|

f0_r0为fold0/repeat0，初始化与mask根种子2000、shuffle2001。训练数据计划包含228个原教师、1440个样本索引及mask20；实际完成更新数没有落盘记录。日志没有120步进度行，不能据此填写实际更新数0或1440。其余登记根种子2010/2020、2100/2110/2120、2200/2210/2220、2300/2310/2320未启动；搜索3000/3001/3002均未执行。

首项失败子进程实际墙钟{child['elapsed_s']:.6f}秒，主执行器观测窗口{resources['elapsed_s']:.6f}秒；shell记录窗口{shell_s:.0f}秒，起止北京时间为18:14:55—18:44:59（UTC10:14:55—10:44:59）。总保护84000秒未触发，停止原因为首训练单元1800秒上限。

## 失败证据及解释范围

训练日志最后记录XLA自动调优在单线程上编译597个配置、30个融合计算。此后没有保存训练进度、最终检查点或训练指标文件。没有记录显存耗尽错误；自有显存观测峰值778MiB也未触及约4076MiB分配上限。

可确认的是首次训练在未取得编译完成/训练完成证据前超时。首次编译与自动调优是具体可见开销；现有记录不能准确拆分编译和梯度更新时间，不能单独确定单CPU、共享GPU或自动调优设置对超时的因果贡献。这不是MASKCO净效益低于ALNS的证据，也不构成训练稳定性或教师质量结论。

## 硬件、共享负载与成本

|项目|本次观测|
|---|---|
|CPU|Intel Xeon Platinum8455C；亲和性CPU87；OpenMP/BLAS线程1|
|GPU|RTX5090物理0卡，UUID {started['gpu'][2]}；32607MiB；驱动590.48.01|
|共享设置|其他研究任务保留，JAX不预分配，分配比例0.125|
|软件|Python3.10.19，JAX/jaxlib0.6.2，Flax0.10.4，Optax0.2.4，NumPy2.2.6，psutil7.2.1|
|自有资源采样|{len(resources['samples'])}次；进程树RSS观测峰{peak:.3f}MiB，自有GPU显存峰778MiB|
|共享0卡采样|{len(gpu_rows)}次，间隔约5秒；GPU利用率样本均值{util['mean']:.4f}%，范围{util['minimum']:.0f}—{util['maximum']:.0f}%|
|0卡共享空闲显存|样本均值{free['mean']:.3f}MiB，范围{free['minimum']:.0f}—{free['maximum']:.0f}MiB|

整卡利用率与功率包括其他任务，不能当本任务独占算力或能耗；约0.501小时的运行窗口也不是实际CPU用户/内核时间或独占GPU计算时长。RSS树求和可能重复共享页，采样峰值只是观测下界。启动前排队、上传和预检没有混入主执行器窗口；这些准备阶段没有连续时长计量，不补造完整准备成本。加载/JIT、编译及梯度更新的独立用时缺失。

## 业务指标与预算

60秒基础MASKCO−ALNS几何宏平均ΔU、各折/实例/种子U与品质损失/距离/制冷分解、车辆数、1/10/60秒端点、训练波动、搜索波动、可行率均为未观测。没有可计算的完整配对子集，不以历史v3结果替代本批，不将缺失填0。

累计预留账本保持基础15/5/4/4；fold0仍是旧12加本次一次性3。12个新登记配置中只有f0_r0已尝试并失败，其余11个未启动，预留不等于已训练或已验证；失败不退款、不重置，其他方法额度不变。

## 回收与核验

本次12份输出原件及7份根日志/退出码/时间记录逐件SHA一致。初始72项科研冻结核验通过；失败后未到达最终冻结核验，不将初始证明冒充首尾核验。全部12个源码锁与当前源文件一致。远端只出现f0_r0训练目录，未出现最终checkpoint.json，也无该实验遗留worker进程。

没有新求解路线、检查点锁或独立路线核验报告可供回收；本批权重未生成，因此不存在本批“已下载权重”或“留远端权重”。原始失败与未启动清单全部保留。没有重新训练、搜索、测试或使用其他角色新数据。

机器汇总：{link('report_summary.json',O/'report_summary.json')}。逐训练、全部705单元、逐折方法及47实例缺项清单：{link('training_job_status.csv',O/'training_job_status.csv')}；{link('solve_cell_status.csv',O/'solve_cell_status.csv')}；{link('per_fold_method_status.csv',O/'per_fold_method_status.csv')}；{link('per_case_status.csv',O/'per_case_status.csv')}。

原证据：{link('训练原日志',L/'outputs/panel/f0_r0_train.log')}；{link('子进程原退出记录',L/'outputs/panel/f0_r0_train.log.exit.json')}；{link('主失败记录',L/'outputs/panel/failure_all.json')}；{link('原始共享负载',L/'outputs/shared_gpu_load.csv')}；{link('结果下载核验',L/'download_verification.json')}；{link('根日志下载核验',L/'root_download_verification.json')}。

本次已执行的回收和分析命令（在项目根目录，重下/重写原件前应先读取现有凭证）：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_repeat_study.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/fixed_repeat_study.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/report_fixed_repeat_failure.py
```

## 最终状态

本轮结束：执行失败、矩阵未完成，无性能优胜或稳定性结论。旧v0—v3、全部机制封存、冻结文件及失败原件不改。四个历史可见几何上的原开发证据仍保持原身份，本次没有新增泛化或正式测试证据。m1/WM/刷新/四教师/偏好采集STOP保持，偏好训练NOT_TRAINED，GVNS不追加迭代。主任务不重启，汇报后暂停监控；正式101—110、outer-test、提交和推送关闭。
'''
    (O/'RESULTS.md').write_text(report,encoding='utf-8')
    print(json.dumps({k:summary[k] for k in ('status','main_exit','first_train_exit','completed_models','completed_solves','primary_metric')},ensure_ascii=False))


if __name__=='__main__':main()
