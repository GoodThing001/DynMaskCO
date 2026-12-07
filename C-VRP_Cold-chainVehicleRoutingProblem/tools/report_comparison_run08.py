"""Paired RF decision, current comparator identities, and unexecuted next plans."""
import copy
import datetime as dt
import json
from pathlib import Path
import statistics as st
import sys

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'CC_Compare/results/ten_methods_20261021'
RUN=BASE/'run08_rf_paired_diagnostic'
SIX=['ALNS','VNS','AttentionModel','POMO','DeepACO','CaR']


def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def relative(p):return str(Path(p).relative_to(ROOT)).replace('\\','/')


def paired_data(summary):
    metrics=['profit_U','quality_loss_U','distance_cost_U','cooling_U','vehicles',
        'model_minus_initial_U','effective_multichoice_entropy','legal_depot_multichoice_entropy',
        'legal_depot_probability','valid_log_probability_span','canonical_distinct_solutions']
    rows=summary['train_panels'];averages=[]
    for b in ['A','B']:
        for when in ['before','after']:
            for scope in ['all24','main80']+sorted({json.dumps(x['condition'],sort_keys=True) for x in rows}):
                rs=[x for x in rows if x['branch']==b and x['when']==when and (scope=='all24' or
                    scope=='main80' and x['condition']['profile']=='main_Product1' and x['condition']['minimum_quality']==.8 or
                    json.dumps(x['condition'],sort_keys=True)==scope)]
                if not rs:continue
                averages.append(dict(branch=b,when=when,scope=scope,cells=len(rs),**{
                    k:st.fmean(x[k] for x in rs if x[k] is not None) if any(x[k] is not None for x in rs) else None for k in metrics}))
    differences=[]
    for scope in sorted({r['scope'] for r in averages}):
        lookup={(r['branch'],r['when']):r for r in averages if r['scope']==scope}
        for name,after,before in [('Bstart_minus_Astart',('B','before'),('A','before')),
            ('Aend_minus_Astart',('A','after'),('A','before')),('Bend_minus_Bstart',('B','after'),('B','before')),
            ('Bend_minus_Aend',('B','after'),('A','after'))]:
            if after not in lookup or before not in lookup:continue
            u,v=lookup[after],lookup[before]
            differences.append(dict(comparison=name,scope=scope,**{k:u[k]-v[k] if u[k] is not None and v[k] is not None else None for k in metrics}))
    lookup={(r['branch'],r['when']):r for r in averages if r['scope']=='all24'}
    b=summary['branches'].get('B',{}).get('records',{})
    gates=dict(B_epoch22=b.get('epoch22_review.json',{}).get('passed'),
        B_epoch23=b.get('epoch23_review.json',{}).get('passed'),
        both_endpoints_complete=all(x in lookup and lookup[x]['cells']==24 for x in [('A','after'),('B','after'),('B','before')]))
    gates['Bend_above_Aend']=lookup['B','after']['profit_U']>lookup['A','after']['profit_U'] if gates['both_endpoints_complete'] else None
    gates['Bend_above_Bstart']=lookup['B','after']['profit_U']>lookup['B','before']['profit_U'] if gates['both_endpoints_complete'] else None
    return dict(averages=averages,differences=differences,gates=gates,release=all(v is True for v in gates.values()))


def update_methods(summary,paired):
    doc=read(RUN/'history/methods_before.json');stage3=read(BASE/'run04_cpu_resume/stage3_summary.json')
    neural={x['method']:x for x in stage3['methods']};ca=read(BASE/'run07_cada_acceptance_rf_analysis/delivery_data.json')
    idx=[]
    for m in doc['methods']:
        old=copy.deepcopy(m);m.setdefault('history',[]).append(dict(study='run01_or_previous_metadata',record=old))
        name=m['method'];m['formal_comparison_qualified']=False;m['current_evidence']=relative(RUN/'RESULTS.md')
        m['development_baseline_usable']=name in SIX
        m['objective_identity']='distance_proxy_control' if name in ['OR-Tools','PyVRP'] else 'frozen_total_quality_adjusted_value_minus_distance_and_refrigeration_U'
        m['action_feasibility']='original100 customers; hard coverage/capacity/windows/quality/return; frozen independent evaluator'
        m['inference_contract']=dict(backend='cpu',threads=1,seconds_per_case=60,
            starts=4 if name in ['AttentionModel','POMO','DeepACO','CaR','RouteFinder','CaDA'] else None,
            common_initialization_timed=True,model_best_and_fallback_origins_separate=True)
        if name in SIX[:2]:
            m.update(status='full_objective_development_validation_complete',training_status='not_applicable_classical_search',
                trained_checkpoint=None,training_updates=0,validation_cases=4,validation_seed=1000,
                validation_fold=0,validation_backend='historical local CPU one core 60s',
                current_result=relative(BASE/'run01'/name/'validation01'),
                recipe='frozen full-profit operators; deterministic common initializer and randomized search',
                author_deviation='project full-profit adaptation; VNS is a project implementation' if name=='VNS' else 'ALNS framework with project full-profit destroy/repair operators')
            m['development_identity']=read(BASE/'run01'/name/'validation01/identity.json')
        elif name in neural:
            n=neural[name];cp=n['checkpoint'];identity=n['identity']
            m.update(status='full_objective_development_epoch50_validation_complete',trained_checkpoint=relative(Path(cp['path'])),
                trained_checkpoint_sha256=cp['sha256'],training_updates=11400,training_epochs=50,training_cases=38,
                training_status='50_epochs_six_condition_gate_passed_no_convergence_claim',
                runtime_implementation='C-VRP_Cold-chainVehicleRoutingProblem/tools/validate_comparison_stage3.py',
                training_identity=identity,validation_cases=4,validation_seed=1000,validation_fold=0,
                validation_backend='172.18.138.236 CPU single physical core 60s',
                current_result='CC_Compare/results/ten_methods_20261021/run04_cpu_resume/RESULTS.md')
            m['author_deviation']={
                'AttentionModel':'same-policy greedy baseline rather than author frozen-rollout/t-test baseline; frozen cold-chain full-profit state/masks',
                'POMO':'original multistart network and within-instance baseline; frozen cold-chain full-profit state/masks',
                'DeepACO':'full-profit reward and complete variable-length directed pheromone paths; native basic ACO bridge',
                'CaR':'native rm_n_insert with custom128 deterministic train-only full-profit relocation teacher; second-action stopped likelihood retained'}[name]
        elif name=='CaDA':
            m.update(status='train_acceptance_failed_current_branch_closed',trained_checkpoint=relative(BASE/'run07_cada_acceptance_rf_analysis/remote/outputs/CaDA/acceptance/epoch2.pt'),
                trained_checkpoint_sha256=ca['checkpoint']['sha256'],training_updates=456,training_epochs=2,
                training_status='legal_center_epoch2_zero_advantage_and_zero_policy_gradient',repair_recipe='legal_center',
                current_result='CC_Compare/results/ten_methods_20261021/run07_cada_acceptance_rf_analysis/RESULTS.md',
                validation_cases=0,validation_seed=None,validation_backend=None,
                failure_stages=dict(prior='nonzero advantage; float32 tanh derivative zero',
                    current='epoch2: zero advantage; four starts same 100 singleton routes'),
                runtime_implementation='C-VRP_Cold-chainVehicleRoutingProblem/tools/resume_cada_run07.py',
                author_deviation='author coordinate scaling and legal-logit centering; original network and legal returns retained')
        elif name=='RouteFinder':
            branches=[]
            for b,branch in summary['branches'].items():
                cp=next((x for x in branch.get('checkpoints',[]) if Path(x['path']).name=='epoch23.pt'),None)
                cp=cp or max(branch.get('checkpoints',[]),key=lambda x:x['cursor'],default=None)
                branches.append(dict(branch=b,recipe='encoding_unit_rms' if b=='A' else 'encoding_unit_rms_plus_legal_logit_rms',
                    parent_cursor=4685,new_updates=branch['new_updates'],checkpoint=cp,warm_start_new_recipe=b=='B'))
            m.update(status='paired_diagnostic_passed_next_stage_plan_only' if paired['release'] else 'paired_diagnostic_not_released_development_incomplete',
                trained_checkpoint='CC_Compare/results/ten_methods_20261021/run06_routefinder_cada/recovery_r2/remote/outputs/RouteFinder/timeout.pt',
                trained_checkpoint_sha256='087c33e9af7f177721f48dbe5539a633d0b80e0ceeb84ff94a32cae38b57aebf',
                training_updates=4685,training_epochs=4685/228,training_status='no_qualified_epoch50_or_new_validation',
                current_branches=branches,validation_cases=0,validation_seed=None,validation_backend=None,
                runtime_implementation='C-VRP_Cold-chainVehicleRoutingProblem/tools/paired_routefinder_run08.py',
                author_deviation='encoder unit RMS; B additionally legal output center/RMS; native network and Adam unchanged')
            latest=next((v for v in branches if v['branch']=='B' and v['checkpoint']),None)
            latest=latest or next((v for v in branches if v['checkpoint']),None)
            if latest:
                cp=latest['checkpoint'];local=RUN/'remote/outputs'/latest['branch']/Path(cp['path']).name
                m.update(trained_checkpoint=relative(local),trained_checkpoint_sha256=cp['sha256'],
                    actual_cursor=cp['cursor'],training_updates=latest['new_updates'] if latest['branch']=='B' else cp['cursor'],
                    parent_recipe_updates=4685,training_epochs_this_recipe=latest['new_updates']/228,
                    training_epochs=None if latest['branch']=='B' else cp['cursor']/228)
        else:
            m.update(status='distance_proxy_control_not_full_profit_baseline',training_status='not_applicable',
                main_profit_ranking_eligible=False,infeasible_score=None,
                current_result='CC_Compare/results/validation_baselines_20261021')
        idx.append({k:m.get(k) for k in ['method','status','development_baseline_usable','trained_checkpoint','trained_checkpoint_sha256','training_updates','training_status','author_deviation','current_result','formal_comparison_qualified']})
    doc.update(date='2026-10-23',latest_development_study=relative(RUN/'RESULTS.md'),
        execution_instruction='CC_Compare/docs/执行端Codex_run08_RF配对诊断与方法收口.txt',
        current_development_baselines=SIX,RouteFinder_next_stage_released=paired['release'])
    write(ROOT/'CC_Compare/configs/methods.json',doc);write(RUN/'method_status.json',dict(methods=idx,formal_test_enabled=False))
    return idx


def matrix_plan(paired):
    ledger=read(ROOT/'CC_Compare/configs/validation_budget_global_v2.json');methods=SIX+(['RouteFinder'] if paired['release'] else [])
    configs=[];counts=[]
    for method in methods:
        b=ledger['buckets'].get(method+'|0',dict(legacy_floor=0,legacy={},reservations={}))
        used=max(b['legacy_floor'],len(b['legacy']))+len(set(b['reservations'])-set(b['legacy']))
        counts.append(dict(method=method,current_used=used,cap=12,proposed_maximum_new_configurations=3,
            conservative_used_after=used+3,within_cap=used+3<=12))
        for seed in [1000,1001,1002]:
            configs.append(dict(method=method,fold=0,role='validation',cases=['c205','c206','c207','c208'],
                seed=seed,seconds=60,cpu_threads=1,backend='cpu',starts=4 if method not in ['ALNS','VNS'] else 1,
                condition=dict(profile='main_Product1',minimum_quality=.8,value_multiplier=1),
                checkpoint_rule='retain run04 epoch50' if method not in ['ALNS','VNS','RouteFinder'] else 'no checkpoint' if method in ['ALNS','VNS'] else 'future accepted B cursor11400 only',
                reservation_status='PROPOSED_NOT_RESERVED_NOT_RUN'))
    preparation={}
    for method in ['AttentionModel','POMO','DeepACO','CaR']:
        d=read(BASE/'run04_cpu_resume/remote/cpu/validations'/method/'identity.json')
        preparation[method]={k:d[k] for k in ['import_s','load_s','train_only_warmup_s']}
    model_overhead_seconds=3*sum(sum(d.values()) for d in preparation.values())
    out=dict(status='PLAN_ONLY_NOT_RESERVED_NOT_RUN',methods=methods,seeds=[1000,1001,1002],
        seed_basis='Current frozen development seed is1000; 1001/1002 are proposed search-only additions requiring explicit matrix authorization. Formal101-110 remain closed.',
        configurations=configs,counts=counts,solve_units=len(methods)*12,online_cpu_seconds=len(methods)*12*60,
        timing='same server/hardware one physical core60s; include loading case/features, initializer, candidate scheduling/audit/acceptance; report model loading and train-only warmup separately',
        ledger_snapshot_time=ledger.get('updated_at'),ledger_modified=False,
        resource_plan=dict(hardware='same172.18.138.236 CPU hardware, one idle physical core per solve; no GPU',
            sequential_online_s=len(methods)*12*60,existing_four_model_overhead_s_for_three_seeds=model_overhead_seconds,
            measured_preparation=preparation,proposed_sequential_batch_limit_s=7200 if len(methods)==6 else 9000,
            uncertainty='Historical imports/loading/warmup, not a guarantee under shared load. Classical preparation, packaging, independent replay and any future RF preparation add time; resource admission waiting is separate.'),
        registration='Before execution atomic reserve every distinct true method/fold/seed/checkpoint/source/training identity/backend/starts/timing configuration in current active ledger; do not refund failures. Four cases share one configuration; exact duplicates reuse charged identity.',
        required_preparation=['authorize additional development search seeds1001/1002','freeze six or seven method entries and source/CP identities','add seed argument to fixed-seed neural validation entry and preserve method search mechanisms','reserve true configurations against current ledger immediately before authorized execution'],
        report_fields=['case','seed','profit_U','quality_loss_U','distance_cost_U','cooling_U','vehicles','hard_feasibility','failure','incumbent1/10/60s','model_best','initial_best','selected_origin','fallback_rate'],formal_test_enabled=False)
    write(RUN/'proposed_development_matrix.json',out);return out


def main():
    summary=read(RUN/'summary.json');paired=paired_data(summary);write(RUN/'paired_results.json',paired)
    methods=update_methods(summary,paired);matrix=matrix_plan(paired)
    lines=['# RouteFinder配对诊断与方法收口','',
        '唯一建议：'+('放行RF进入下一阶段，后续训练与开发验证仅制定计划，尚未启动。' if paired['release'] else '以现有六项合格开发基准收口；本轮RF未达到预登记放行条件，不追加原样长训。'),'',
        '保留ALNS、VNS、AttentionModel、POMO、DeepACO、CaR既有开发结果。CaDA当前legal_center分支停止追加。正式测试关闭，本轮新验证0，未提交或推送。','',
        '## 两分支身份与实际进度','',
        '预登记身份：同一timeout.pt父检查点cursor4685，A按原encoding_unit_rms精确续训；B仅增加合法有限输出logits中心化及除以RMS加1e-8，按继承权重/Adam/RNG的新适配配方warm-start执行。B不继承父配方的训练轮数。目标每支559次新任务至5244。',
        '', '|分支|实际cursor|新增正式任务|秒数|恢复一致性|epoch22门槛|epoch23门槛|状态|','|---|---:|---:|---:|---|---|---|---|']
    for b in ['A','B']:
        v=summary['branches'][b];rec=v.get('records',{});account=rec.get('resource_accounting.json',{})
        state='完成配对诊断' if rec.get('complete.json') else '失败' if rec.get('failure.json') else '超时/未完整' if rec.get('timeout.json') else '未启动：资源准入超限'
        lines.append('|'+ '|'.join(map(str,[b,account.get('cursor','无新检查点；父4685'),v['new_updates'],round(account['elapsed_s'],3) if 'elapsed_s' in account else '不适用',rec.get('next_update_resume.json',{}).get('passed','未执行'),rec.get('epoch22_review.json',{}).get('passed','未完成'),rec.get('epoch23_review.json',{}).get('passed','未完成'),state]))+'|')
    lines+=['','准入最多1800秒，每支取得资源后7200秒，包含恢复探测、面板、正式更新及保存；最多两个空闲物理核、合计14400 CPU秒。未启动行的4685仅指原父检查点，不表示本支完成恢复或生成新检查点。未启动是资源结论，不能作为算法负结果。真实启动命令、资源快照及绝对截止见remote/A_started.json、remote/B_started.json（存在时）。待执行模板见queue_plan.json，已结束队列不得自动重启。','',
        '实际执行的准备和准入命令：','',
        '```text','python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/comparison_run08_remote.py stage',
        'python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/comparison_run08_remote.py queue','```','',
        '## 预登记面板与放行','',
        'fold0 train：r101/r201/rc101/rc201，各六条件，名义货值；种子73001/73002/73003，每次四起点。先对每case-condition内三个种子均值，再对24项等权平均。面板前后恢复模型、模式及RNG；模型收益与共同初解单列，未以共同初解回退替换模型解。','',
        '放行门槛：'+json.dumps(paired['gates'],ensure_ascii=False),'',
        '|时点|净效益 U|品质折损 U|距离费用 U|制冷费用 U|车辆|有效多选择熵|合法返仓概率|','|---|---:|---:|---:|---:|---:|---:|---:|']
    for row in paired['averages']:
        if row['scope']=='all24':lines.append('|'+row['branch']+' '+row['when']+'|'+'|'.join('未完成' if row[k] is None else f'{row[k]:.6f}' for k in ['profit_U','quality_loss_U','distance_cost_U','cooling_U','vehicles','effective_multichoice_entropy','legal_depot_probability'])+'|')
    if not paired['averages']:lines.append('|A/B起点与终点|未完成|未完成|未完成|未完成|未完成|未完成|未完成|')
    lines+=['','|配对差额|净效益 U|品质折损 U|距离费用 U|制冷费用 U|','|---|---:|---:|---:|---:|']
    for row in paired['differences']:
        if row['scope']=='all24':lines.append('|'+row['comparison']+'|'+'|'.join(f'{row[k]:.6f}' for k in ['profit_U','quality_loss_U','distance_cost_U','cooling_U'])+'|')
    if not paired['differences']:lines.append('|同父起点、分支起终点、A/B终点|未完成|未完成|未完成|未完成|')
    lines+=['',('完整六条件及main80汇总、24项面板与逐种子原始路线分别保留于paired_results.json、summary.json和remote/outputs。' if summary['train_panels'] else '本轮没有产生面板、原始路线或新检查点；paired_results.json与summary.json保留未完成状态，不补零。')+'第22、23轮各228任务的六条件学习门槛按既有配置，不能用非零梯度或训练收益代替。',
        '',f'新增完整方案独立严格重放：{summary["new_route_replays"]}份；计数是方案重放次数，不是独立实例数。原历史审计没有重复。','',
        '## 方法现行状态','',
        'methods.json保留原字段于history，当前身份/真实检查点/证据入口已更新，作者commit和原结果未改。四个神经方法锁定原50轮检查点；RF分支状态单列，不替换为合格开发验证；CaDA末轮零优势/单客户同解与修复前非零优势tanh零导数属于不同阶段。十项formal_comparison_qualified均为false。OR-Tools/PyVRP仅距离代理控制，不进入净效益主排名，不可行不填零。','',
        '## 后续拟议矩阵','',f'方法数{len(matrix["methods"])}，c205—c208、main_Product1、品质80%、名义货值；拟议搜索种子1000/1001/1002，共{matrix["solve_units"]}单元，每单元同硬件单CPU核60秒，在线总预算{matrix["online_cpu_seconds"]}秒，加载/暖机另报。当前协议仅验证种子1000；1001/1002是新增拟议配置，需另行授权。相同检查点搜索重复不等于独立训练重复。','',
        '拟议矩阵没有预约或运行。当前总账按真实配置计费，每方法最多新增3配置、每配置四实例，额度不重置、失败不退款。现有占用与保守追加后数量见proposed_development_matrix.json。新批次须统一硬件和计时边界，现有跨硬件历史结果不用于宣布Ours优劣。',
        f'四个神经方法历史import/load/train暖机开销按三个种子共约{matrix["resource_plan"]["existing_four_model_overhead_s_for_three_seeds"]:.2f}秒；另需经典方法准备、保存及独立重放。拟议单核顺序批次上限{matrix["resource_plan"]["proposed_sequential_batch_limit_s"]}秒，准入等待另列。该估计基于既有服务器实测，尚未执行新矩阵。','',
        '## 局限与交付','',
        '本轮只用于train内配方筛选，不是验证、泛化或收敛证据。对照缺失或任一门槛失败均不放行。Excel v7保留v6和历史页，新增本轮结果与方法状态；实际预览记录见visual_review.json。']
    (RUN/'RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    write(RUN/'delivery_data.json',dict(summary=summary,paired=paired,methods=methods,matrix=matrix))


if __name__=='__main__':main()
