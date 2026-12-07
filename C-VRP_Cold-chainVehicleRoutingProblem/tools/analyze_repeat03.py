"""Summarize the completed conditional panel from downloaded, verified records."""
from pathlib import Path
import csv
import datetime as dt
import hashlib
import json
import math
import statistics as st
import sys

import pandas as pd

E=Path(__file__).resolve().parents[1]
O=E/'results/static_delivery/fixed_adapt_repeat03_20261022'
L=O/'remote/repeat03'
P=L/'outputs/panel'
R2=E/'results/static_delivery/fixed_adapt_repeat02_20261022'
METHODS=['maskco_base','alns','vns']
LABELS={'maskco_base':'MASKCO基础适配','alns':'固定ALNS','vns':'原随机VNS'}


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,x):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mean(x):return st.mean(x)
def stamp(p):return dt.datetime.fromisoformat(Path(p).read_text().strip().replace('Z','+00:00'))
def summary(x):
    values=list(x)
    return dict(n=len(values),mean=mean(values),min=min(values),max=max(values),sum=sum(values))
def csv_write(name,rows):
    pd.DataFrame(rows).to_csv(O/name,index=False,encoding='utf-8-sig')
def hierarchical(frame,key,endpoint=False):
    """Average training repetitions, search repetitions, instances, then geometries."""
    columns=['method']+(['seconds'] if endpoint else [])
    values=frame.groupby(columns+['fold','case','search_seed'])[key].mean()
    values=values.groupby(level=columns+['fold','case']).mean()
    folds=values.groupby(level=columns+['fold']).mean()
    return folds,folds.groupby(level=columns).mean()
def resource_peak(record):
    return dict(rss_MiB=record['observed_peak_tree_rss_bytes']/2**20,
        own_gpu_MiB=record.get('observed_peak_own_gpu_MiB'))


def main():
    planpath=E/'configs/static_delivery/fixed_adapt_repeat03_execution_v1.json';plan=read(planpath)
    download=read(L/'download_verification.json');identity=read(L/'postrun_identity.json')
    audit=read(P/'independent_verification.json');completion=read(P/'completion.json')
    lock=read(P/'checkpoint_lock_before_evaluation.json');initial=read(P/'initial_freeze.json');final=read(P/'final_freeze.json')
    assert int((L/'run.exit').read_text())==0 and download['all_SHA_match'] and identity['status']=='PASS'
    assert audit['status']=='PASS_FULL_705' and audit['cells']==705 and len(lock)==12 and initial==final and final['files']==72
    assert sha(E/plan['registry'])==plan['registry_sha256']
    rows=pd.read_csv(P/'per_cell.csv');anytime=pd.read_csv(P/'anytime.csv')
    assert len(rows)==705 and rows.id.is_unique and len(anytime)==2115
    cells=[];histories=0
    for cell in plan['cells']:
        result=read(P/'cells'/f"cell_{cell['id']:04d}.json")
        assert result['cell']==cell and not result['failure'] and result['selected_incumbent_in_budget']
        assert result['final']['independently_audited'] and result['history']
        histories+=len(result['history']);cells.append(result)
    assert histories==audit['incumbents_recomputed']
    assert rows.groupby('method').size().to_dict()==dict(alns=141,maskco_base=423,vns=141)
    rows['distance_cost_U']=rows.equivalent_loss_cost_U-rows.quality_loss_value_U-rows.refrigeration_cost_U
    assert max(abs(rows.distance_cost_U-rows.distance_km))<1e-6
    metrics=['net_benefit_U','equivalent_loss_cost_U','quality_loss_value_U','distance_cost_U','refrigeration_cost_U','used_vehicles']
    fold_metrics=[];macro={m:{} for m in METHODS}
    for key in metrics:
        folds,macros=hierarchical(rows,key)
        for m in METHODS:macro[m][key]=float(macros[m])
        for (m,f),value in folds.items():
            row=next((r for r in fold_metrics if r['method']==m and r['fold']==int(f)),None)
            if row is None:row=dict(method=m,fold=int(f),cases=len(plan['folds'][int(f)]['validation']));fold_metrics.append(row)
            row[key]=float(value)
    primary=macro['maskco_base']['net_benefit_U']-macro['alns']['net_benefit_U']
    assert math.isclose(primary,audit['primary_geometry_macro_delta_U'],abs_tol=1e-7,rel_tol=0)
    csv_write('per_geometry_method.csv',fold_metrics)
    paired=pd.read_csv(P/'paired_differences.csv')
    per_case=[]
    for (f,case),group in paired.groupby(['fold','case']):
        part=rows[(rows.fold==f)&(rows.case==case)]
        b=part[part.method=='maskco_base'];tm=b.groupby('repeat').net_benefit_U.mean()
        per_case.append(dict(fold=int(f),case=case,base_mean_U=mean(group.base_mean_U),alns_mean_U=mean(group.alns_U),
            vns_mean_U=mean(group.vns_U),base_minus_alns_U=mean(group.base_minus_alns_U),
            base_minus_vns_U=mean(group.base_minus_vns_U),training_means_sd_U=st.stdev(tm),
            within_weight_search_rms_sd_U=math.sqrt(mean(v*v for v in b.groupby('repeat').net_benefit_U.std())),
            **{key:mean(b[key]) for key in metrics if key!='net_benefit_U'}))
    assert len(per_case)==47;csv_write('per_instance_summary.csv',per_case)
    cases=pd.DataFrame(per_case)
    fluctuation={key:math.sqrt(mean(cases.groupby('fold')[key].apply(lambda x:mean(v*v for v in x))))
        for key in ['training_means_sd_U','within_weight_search_rms_sd_U']}
    training_panels=[];search_panels=[]
    for repeat in range(3):
        frame=rows[(rows.method!='maskco_base')|(rows.repeat==repeat)]
        _,m=hierarchical(frame,'net_benefit_U')
        training_panels.append(dict(repeat=repeat,base_U=float(m['maskco_base']),base_minus_alns_U=float(m['maskco_base']-m['alns'])))
    for seed in [3000,3001,3002]:
        _,m=hierarchical(rows[rows.search_seed==seed],'net_benefit_U')
        search_panels.append(dict(search_seed=seed,base_U=float(m['maskco_base']),base_minus_alns_U=float(m['maskco_base']-m['alns'])))
    csv_write('training_panel_repetitions.csv',training_panels);csv_write('search_panel_repetitions.csv',search_panels)
    af,am=hierarchical(anytime,'net_benefit_U',endpoint=True)
    assert not anytime.net_benefit_U.isna().any()
    endpoints=[dict(method=m,seconds=int(t),net_benefit_U=float(value)) for (m,t),value in am.items()]
    csv_write('anytime_geometry_macro.csv',endpoints)
    timings={}
    for method in METHODS:
        part=rows[rows.method==method]
        timings[method]={key:summary(part[key]) for key in ['initialization_s','search_finished_s','closing_audit_s','total_measured_s','search_overrun_s','iterations','rejected_late_candidates']}
        timings[method]['unit_process_work_s']=summary(r['unit_process_work_s'] for r in cells if r['cell']['method']==method)
        timings[method]['valid']=len(part);timings[method]['failed']=0
        timings[method]['exact_positions']=summary(r.get('operator_counts',{}).get('exact_positions',0) for r in cells if r['cell']['method']==method)
    training=[];catalog=[];phase_resources=[]
    sys.path.insert(0,str(E/'scripts/static_profit'))
    from fixed_repeat import training_streams
    for spec in plan['training']:
        inherited=spec['id'] not in plan['new_training_ids'];base=R2/'remote/repeat02/outputs/panel' if inherited else P
        folder=base/'training'/spec['id'];prep=base/'preparation'/spec['id']
        done=read(folder/'completion.json');meta=read(folder/'checkpoint/checkpoint.json')
        assert done['steps']==done['compiled_update_calls']==1440 and done['extra_optimizer_updates']==0
        assert done['train_seed']==spec['train_seed'] and meta['metadata']['seed_identity']==spec
        assert done['target_cache']['actual_target_hit'] and not done['training_cache_requests']
        assert meta['metadata']['teacher_file_sha256']==plan['teachers'][str(spec['fold'])]['sha256']
        assert sha(folder/'checkpoint/checkpoint.json')==lock[spec['id']]['metadata_sha256'] and meta['files']==lock[spec['id']]['files']
        stream=read(folder/'training_plan.json');schedule,masks=training_streams(done['teacher_count'],1440,spec['train_seed'],spec['shuffle_seed'])
        assert stream['teacher_indices']==schedule and stream['masks']==[list(m) for m in masks]
        metrics_log=read(folder/'training_metrics.json');assert len(metrics_log)==1440 and [r['step'] for r in metrics_log]==list(range(1,1441))
        assert all(math.isfinite(r['loss']) for r in metrics_log)
        for step in [1]+list(range(120,1441,120)):assert read(folder/f'step_{step}.json')['optimizer_updates']==step
        assert read(folder/'model_initialization_start.json')['precision']=='default'
        pre=read(prep/'prepare_end.json');load=read(folder/'load_end.json');train=read(folder/'training_end.json');export=read(folder/'export_end.json')
        entry=dict(id=spec['id'],fold=spec['fold'],repeat=spec['repeat'],origin='repeat02' if inherited else 'repeat03',
            train_seed=spec['train_seed'],mask_seed=spec['mask_seed'],shuffle_seed=spec['shuffle_seed'],steps=1440,
            train_instances=len(spec['cases']),teachers=done['teacher_count'],equivalent_teacher_passes=1440/done['teacher_count'],
            prepare_s=pre['phase_wall_s'],load_s=load['phase_wall_s'],training_s=train['phase_wall_s'],export_s=export['phase_wall_s'],
            preparation_target_cache_hit=pre['cache']['actual_target_hit'],load_target_cache_hit=load['cache']['actual_target_hit'],
            extra_updates=0,first_loss=metrics_log[0]['loss'],final_loss=metrics_log[-1]['loss'])
        training.append(entry)
        catalog.append(dict(id=spec['id'],origin=entry['origin'],train_seed=spec['train_seed'],steps=1440,
            remote_directory=lock[spec['id']]['path'],metadata_sha256=lock[spec['id']]['metadata_sha256'],files=meta['files'],weights_downloaded=False,
            teacher_sha256=meta['metadata']['teacher_file_sha256']))
        for phase,source in [('prepare',prep),('load',folder),('training',folder),('export',folder)]:
            resource=read(source/'resources.json');start=read(source/(phase+'_start.json'))['monotonic'];end=read(source/(phase+'_end.json'))['monotonic']
            samples=[r for r in resource['samples'] if start<=r.get('monotonic',-1)<=end]
            phase_resources.append(dict(id=spec['id'],origin=entry['origin'],phase=phase,samples=len(samples),
                peak_tree_rss_MiB=max((r.get('rss_bytes',0)/2**20 for r in samples),default=None),
                peak_own_gpu_MiB=max((r['gpu_MiB'] for r in samples if r.get('gpu_MiB') is not None),default=None)))
    csv_write('training_stage_summary.csv',training);csv_write('training_phase_resources.csv',phase_resources)
    save(O/'checkpoint_catalog.json',dict(checkpoints=catalog,weights_downloaded=False))
    loadings=[dict(fold=f,**r) for f in range(4) for r in read(P/f'fold{f}_loading.json')]
    csv_write('inference_loading_summary.csv',loadings)
    resource=read(P/'resources.json');board=pd.read_csv(L/'outputs/shared_gpu_load.csv')
    board.columns=[x.strip() for x in board.columns]
    def numeric(column):return pd.to_numeric(board[column].astype(str).str.extract(r'([-+]?\d*\.?\d+)')[0],errors='coerce')
    board['gpu_index']=numeric('index');board['util']=numeric('utilization.gpu [%]');board['free_MiB']=numeric('memory.free [MiB]')
    shared={}
    for index,group in board.groupby('gpu_index'):
        shared[str(int(index))]=dict(samples=len(group),GPU_utilization_percent=summary(group.util.dropna()),free_GPU_MiB=summary(group.free_MiB.dropna()))
    phase_sums={origin:{phase:sum(r[phase+'_s'] for r in training if r['origin']==origin) for phase in ['prepare','load','training','export']} for origin in ['repeat02','repeat03']}
    start,end=stamp(L/'started_utc.txt'),stamp(L/'finished_main_utc.txt');wall=(end-start).total_seconds();queue=read(P/'queue_accounting.json')['queue_s']
    prior1=read(E/'results/static_delivery/fixed_adapt_repeat_20261022/report_summary.json')
    diag=read(E/'results/static_delivery/fixed_train_compile_diagnostic_20261022/report_summary.json')
    prior2=read(R2/'report_summary.json')
    costs=[dict(batch='repeat01_failed',main_wall_s=prior1['timing']['shell_window_s'],queue_s=None,models=0,solves=0,exit=prior1['main_exit']),
        dict(batch='compile_diagnostic',main_wall_s=diag['diagnostic_shell_wall_s'],queue_s=diag['admission_snapshot_to_launch_s'],models=0,solves=0,exit=diag['exit_code']),
        dict(batch='repeat02_partial',main_wall_s=prior2['total_main_wall_s'],queue_s=None,models=6,solves=0,exit=prior2['exit_code']),
        dict(batch='repeat03_continuation',main_wall_s=wall,queue_s=queue,models=6,solves=705,exit=0)]
    csv_write('batch_costs.csv',costs)
    process_exits={p.name:read(p) for p in P.glob('*.log.exit.json')}
    assert all(r['exit_code']==0 for r in process_exits.values())
    unit_resource=[read(p) for p in P.glob('resources_search_fold*.json')]+[read(p) for p in P.glob('resources_classical_*.json')]
    cost=dict(start_utc=start.isoformat(),end_utc=end.isoformat(),start_Beijing=start.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat(),
        end_Beijing=end.astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat(),repeat03_main_wall_s=wall,repeat03_worker_wall_s=completion['total_worker_s'],
        repeat03_queue_s=queue,repeat03_wall_excluding_queue_s=wall-queue,training_phase_sums=phase_sums,
        search_loading_s=sum(r['loading_s'] for r in loadings),search_warmup_JIT_s=sum(r['warmup_s'] for r in loadings),
        solve_measured_sum_s=float(rows.total_measured_s.sum()),solve_initialization_sum_s=float(rows.initialization_s.sum()),
        solve_closing_audit_sum_s=float(rows.closing_audit_s.sum()),solve_overrun_sum_s=float(rows.search_overrun_s.sum()),
        fold_search_process_wall_s=sum(v['elapsed_s'] for k,v in process_exits.items() if k.startswith('fold')),
        independent_audit_process_wall_s=process_exits['independent_audit.log.exit.json']['elapsed_s'],
        all_batch_main_wall_sum_s=sum(r['main_wall_s'] for r in costs),diagnostic_admission_wait_separate_s=diag['admission_snapshot_to_launch_s'],
        original_first_start_to_final_end_calendar_s=(end-dt.datetime.fromisoformat(prior1['timing']['start_utc'])).total_seconds(),
        gaps_not_allocated_compute=True,actual_CPU_core_seconds=None,exclusive_GPU_seconds=None,task_energy=None)
    wins={target:dict(positive=int((cases[target]>1e-7).sum()),negative=int((cases[target]<-1e-7).sum()),ties=int((cases[target].abs()<=1e-7).sum()))
        for target in ['base_minus_alns_U','base_minus_vns_U']}
    losses={m:(macro[m]['equivalent_loss_cost_U']/macro['alns']['equivalent_loss_cost_U']-1)*100 for m in METHODS}
    report=dict(status='COMPLETE_CONDITIONAL_REPEATED_PANEL_REPEAT03',primary_metric_status='COMPLETE',
        primary_geometry_macro_delta_U=primary,base_minus_vns_macro_U=macro['maskco_base']['net_benefit_U']-macro['vns']['net_benefit_U'],
        inherited_models=6,new_models=6,completed_models=12,completed_solves=705,verified_optimizer_updates=17280,
        method_cell_counts=dict(alns=141,maskco_base=423,vns=141),feasible_cells=705,failed_cells=0,
        independent_audit=audit,freeze=final,download=download,postrun_identity=identity,macro=macro,per_geometry_method=fold_metrics,
        per_instance_win_loss=wins,equivalent_loss_macro_relative_ALNS_percent=losses,training_panel_repetitions=training_panels,
        search_panel_repetitions=search_panels,training_panel_macro_sd_U=st.stdev(r['base_U'] for r in training_panels),
        search_panel_macro_sd_U=st.stdev(r['base_U'] for r in search_panels),per_instance_geometry_equal_RMS_variation=fluctuation,
        anytime_macro=endpoints,timing_by_method=timings,cost=cost,batch_costs=costs,
        resources=dict(identity=read(P/'identity_search_fold0.json'),batch_peak=resource_peak(resource),
            solve_process_peak_tree_RSS_MiB=max(r['observed_peak_tree_rss_bytes']/2**20 for r in unit_resource),
            shared_GPU=shared,sampled_lower_bounds=True,shared_board_power_is_not_task_energy=True),
        budget_counts=[16,5,4,4],new_configuration_charge=0,successful_training_total=12,attempted_training_total=13,
        attempts_by_batch=dict(repeat01=1,repeat02=6,repeat03=6),zero_automatic_retries=True,
        formal_test=False,outer_test=False,geometries_historically_visible=True,new_method_claim=False,
        source_raw_reports=dict(per_cell='remote/repeat03/outputs/panel/per_cell.csv',routes='remote/repeat03/outputs/panel/independent_routes.json',
            anytime='remote/repeat03/outputs/panel/anytime.csv',variability='remote/repeat03/outputs/panel/variability.csv'))
    save(O/'report_summary.json',report)
    lines=['# 固定冷链MASKCO条件性重复评估：repeat03完整结果','',
        f'状态：**COMPLETE**。12个1440步模型与705次严格60秒求解完成；其中6模型继承repeat02、6模型由repeat03从头训练。独立审计通过705单元和{histories:,}个有效incumbent。',
        '',f'唯一主要指标：**基础MASKCO−ALNS几何等权平均配对ΔU = {primary:+.4f} U**。四个几何均值均低于ALNS；结果支持在本批条件下ALNS具有更高平均净效益。基础适配相对原随机VNS为{report["base_minus_vns_macro_U"]:+.4f} U。',
        '', '主条件固定为main_Product1、品质阈值0.8、价值乘数1；全部原100客户、多车、总净效益目标。',
        '', '## 业务结果','', '|几何/折|实例数|MASKCO U|ALNS U|原VNS U|MASKCO−ALNS U|MASKCO−VNS U|','|---|---:|---:|---:|---:|---:|---:|']
    for f in range(4):
        group={r['method']:r for r in fold_metrics if r['fold']==f};u={m:group[m]['net_benefit_U'] for m in METHODS}
        case=plan['folds'][f]['validation'][0];geometry='C2' if case.startswith('c2') else 'C1' if case.startswith('c1') else 'RC' if case.startswith('rc') else 'R'
        lines.append(f'|{geometry} / {f}|{len(plan["folds"][f]["validation"])}|{u["maskco_base"]:.4f}|{u["alns"]:.4f}|{u["vns"]:.4f}|{u["maskco_base"]-u["alns"]:+.4f}|{u["maskco_base"]-u["vns"]:+.4f}|')
    lines.append(f'|几何等权|47|{macro["maskco_base"]["net_benefit_U"]:.4f}|{macro["alns"]["net_benefit_U"]:.4f}|{macro["vns"]["net_benefit_U"]:.4f}|{primary:+.4f}|{report["base_minus_vns_macro_U"]:+.4f}|')
    lines+=['','汇总顺序固定为训练重复→搜索重复→实例→四几何等权；47例的实例加权平均不是主要指标。经典方法各141项只运行一次，没有为三个权重复制为独立样本。',
        '',f'逐实例均值比较：对ALNS为{wins["base_minus_alns_U"]["positive"]}胜/{wins["base_minus_alns_U"]["negative"]}负/{wins["base_minus_alns_U"]["ties"]}平；对原VNS为{wins["base_minus_vns_U"]["positive"]}胜/{wins["base_minus_vns_U"]["negative"]}负/{wins["base_minus_vns_U"]["ties"]}平。全部705项有完整可行解，可行率100%，主单元失败率0%。',
        '', '|方法（几何等权）|品质价值损失 U|距离费 U|制冷费 U|等价损失成本 U|车辆数|','|---|---:|---:|---:|---:|---:|']
    for m in METHODS:
        d=macro[m];lines.append(f'|{LABELS[m]}|{d["quality_loss_value_U"]:.4f}|{d["distance_cost_U"]:.4f}|{d["refrigeration_cost_U"]:.4f}|{d["equivalent_loss_cost_U"]:.4f}|{d["used_vehicles"]:.4f}|')
    lines+=['',f'等价损失成本几何宏均值相对ALNS：基础MASKCO {losses["maskco_base"]:+.4f}%，原VNS {losses["vns"]:+.4f}%。分母为ALNS等价损失成本宏均值；百分比不是净效益增幅。',
        '', '## 1/10/60秒与重复波动','', '|方法|1秒 U|10秒 U|60秒 U|','|---|---:|---:|---:|']
    for m in METHODS:
        v={r['seconds']:r['net_benefit_U'] for r in endpoints if r['method']==m}
        lines.append(f'|{LABELS[m]}|{v[1]:.4f}|{v[10]:.4f}|{v[60]:.4f}|')
    lines+=['',f'三个训练重复标签对应的几何宏平均U：'+', '.join(f'{r["base_U"]:.4f}' for r in training_panels)+f'；样本SD {report["training_panel_macro_sd_U"]:.4f} U。',
        f'三个搜索种子对应的几何宏平均U：'+', '.join(f'{r["base_U"]:.4f}' for r in search_panels)+f'；样本SD {report["search_panel_macro_sd_U"]:.4f} U。',
        f'逐实例训练均值SD的几何等权RMS为{fluctuation["training_means_sd_U"]:.4f} U；同权重搜索SD的对应RMS为{fluctuation["within_weight_search_rms_sd_U"]:.4f} U。以上为描述性波动，不作为独立样本数或置信区间。',
        '', '## 训练身份与阶段时间','', '|模型|来源|根种子|教师/原实例|等效教师遍历|准备 s|单CPU加载 s|1440更新 s|导出 s|准备/加载缓存命中|','|---|---|---:|---:|---:|---:|---:|---:|---:|---|']
    for r in training:
        lines.append(f'|{r["id"]}|{r["origin"]}|{r["train_seed"]}|{r["teachers"]}/{r["train_instances"]}|{r["equivalent_teacher_passes"]:.4f}|{r["prepare_s"]:.3f}|{r["load_s"]:.3f}|{r["training_s"]:.3f}|{r["export_s"]:.3f}|{r["preparation_target_cache_hit"]}/{r["load_target_cache_hit"]}|')
    lines+=['','所有模型从0准确更新1440次，mask根种子相同、shuffle根+1、default训练、highest推理。首步/每120步/保存记录、样本顺序和mask随机流已核对。没有额外更新或中间检查点选择。训练CE仅作诊断。',
        '', '## 严格计时与完整成本','', '|方法|单元数|初始化均值 s|求解总实测均值/最大 s|收尾审计均值 s|越界均值/最大 s|迟到候选拒绝数|','|---|---:|---:|---:|---:|---:|---:|']
    for m in METHODS:
        t=timings[m];lines.append(f'|{LABELS[m]}|{t["valid"]}|{t["initialization_s"]["mean"]:.6f}|{t["total_measured_s"]["mean"]:.6f}/{t["total_measured_s"]["max"]:.6f}|{t["closing_audit_s"]["mean"]:.6f}|{t["search_overrun_s"]["mean"]:.6f}/{t["search_overrun_s"]["max"]:.6f}|{int(t["rejected_late_candidates"]["sum"])}|')
    lines+=['','1/10/60秒只采用预算内完成独立审计的incumbent；最后一次运算和收尾耗时另列，越界工作没有计入成绩。加载/JIT单列，初始化、特征、传输、修复、接受前审计均在求解预算内。',
        '', '|批次|主墙钟 s|排队 s|成功模型|求解|退出码|','|---|---:|---:|---:|---:|---:|']
    for r in costs:lines.append(f'|{r["batch"]}|{r["main_wall_s"]:.3f}|{r["queue_s"] if r["queue_s"] is not None else "未单独测量"}|{r["models"]}|{r["solves"]}|{r["exit"]}|')
    lines += ['',f'repeat03主运行：北京时间{cost["start_Beijing"]}至{cost["end_Beijing"]}，{wall/3600:.4f}小时；其中排队{queue/60:.4f}分钟，已包含在本批墙钟。四批主墙钟合计{cost["all_batch_main_wall_sum_s"]/3600:.4f}小时；编译诊断前资源等待{cost["diagnostic_admission_wait_separate_s"]:.3f}秒另计。跨批次日历跨度含人工与其他未分配间隔，不等同占用算力。',
        f'本批推理加载{cost["search_loading_s"]:.3f}秒，预热/JIT {cost["search_warmup_JIT_s"]:.3f}秒；705项求解总实测{cost["solve_measured_sum_s"]:.3f}秒；独立审计进程{cost["independent_audit_process_wall_s"]:.3f}秒。其他父进程启动/进程收尾保留在总墙钟与分折进程原记录中，不塞入60秒成绩。',
        '', '## 资源与可复查证据','',
        '硬件：Intel Xeon Platinum 8455C，RTX5090 GPU0；训练/求解固定CPU18，编译最多4个登记可用逻辑CPU，线程1；repeat02训练CPU9。共享GPU与其他任务并行，JAX预分配关闭、显存比例0.125、autotune_level=4。',
        '依赖：'+', '.join(f'{k} {v}' for k,v in report['resources']['identity']['versions'].items())+'。',
        f'本批进程树采样峰值RSS {report["resources"]["batch_peak"]["rss_MiB"]:.3f} MiB，自有PID显存采样峰值{report["resources"]["batch_peak"]["own_gpu_MiB"]:.3f} MiB。采样峰值是下界，RSS可能重复计共享页；各训练阶段见training_phase_resources.csv。整卡负载与功率不等于本任务负载或能耗。',
        f'共享GPU0采样{shared["0"]["samples"]}次，整卡利用率均值{shared["0"]["GPU_utilization_percent"]["mean"]:.3f}%（0—100%），最小可用显存{shared["0"]["free_GPU_MiB"]["min"]:.0f} MiB；运行中负载变化不回溯改变启动前准入结论。逐时原件为`remote/repeat03/outputs/shared_gpu_load.csv`。',
        '', f'输出下载SHA通过{download["downloaded"]}件，另有12个本批权重/优化器大文件留远端；继承的12个大文件继续位于repeat02，总计24件未下载。原路径与SHA逐项列于checkpoint_catalog.json。21件源码/计划/账本身份、6件根原件SHA核对通过，自有工作器均已退出；72冻结文件首尾相同。',
        '', '- 逐单元与搜索/训练种子：`remote/repeat03/outputs/panel/per_cell.csv`。',
        '- 逐实例差值与波动：`per_instance_summary.csv`；分几何/方法：`per_geometry_method.csv`。',
        '- 全端点：`remote/repeat03/outputs/panel/anytime.csv`；宏均值：`anytime_geometry_macro.csv`。',
        '- 独立路线、时刻、品质与金额：`remote/repeat03/outputs/panel/independent_routes.json`；审计证明：同目录`independent_verification.json`。',
        '- 训练阶段、资源、加载和跨批成本：`training_stage_summary.csv`、`training_phase_resources.csv`、`inference_loading_summary.csv`、`batch_costs.csv`。',
        '- 原始日志、输出清单与下载证明：`remote/repeat03/`。',
        '', '已执行复查与回收命令：','', '```powershell',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py status',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/repeat03_study.py pull',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_repeat03.py','```',
        '', '分析入口采用新建输出模式，保留既有分析文件；不触发神经前向、训练或路由搜索。',
        '', '## 适用范围','',
        '这是四个历史开发可见几何、固定业务模型及共享算力条件下的重复观察；不是未见空间泛化或正式外层测试，也不支持已成立独立改进方法的主张。三个训练重复与三个搜索重复没有变成九份独立训练。固定ALNS和原随机VNS保留其既有身份，原VNS不视为强VNS完整复现。',
        '', 'repeat01和repeat02的原失败记录不变。累计基础预算仍16/5/4/4，新收费0；训练尝试13、成功12分别登记，显式续接不构成自动重试。m1/WM/刷新/四标签替换/偏好采集STOP，偏好训练NOT_TRAINED；GVNS不追加迭代。正式种子、outer-test、提交和推送继续关闭。']
    with (O/'RESULTS.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(dict(status=report['status'],primary=primary,macro=macro,wins=wins,cost=cost,training_macro_sd=report['training_panel_macro_sd_U'],search_macro_sd=report['search_panel_macro_sd_U'])))


if __name__=='__main__':main()
