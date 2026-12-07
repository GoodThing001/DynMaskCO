"""Write disabled proposal metadata; no archive scan, features, fitting or scoring."""
import csv
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
CASES=('r101','r201','rc101','rc201')


def main():
    if (HERE/'plan_DRAFT.json').exists():raise FileExistsError('proposal already exists; no overwrite')
    tests=json.loads((HERE/'interface_tests.json').read_text(encoding='utf-8'))
    if tests['status']!='PASS' or tests['tests']!=6:raise ValueError('interface checks not passed')
    evidence=HERE.parent/'post_route_pool_research_20261026/archive_identifiability_review_DRAFT'
    inherited=json.loads((evidence/'association_facts.json').read_text(encoding='utf-8'))
    future=HERE/'run_archival_removal_ranking_v1.py'
    if future.exists():raise ValueError('unexpected numerical entry in preparation package')
    split_rows=[dict(holdout_id='loo_'+case,project_fold=0,project_role='train',
        train_cases=';'.join(c for c in CASES if c!=case),assessment_case=case,
        main_fits=1,shuffle_fits=1,shuffle_seed=41000+i,status='NOT_ENABLED') for i,case in enumerate(CASES)]
    with (HERE/'case_splits_DRAFT.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(split_rows[0]));writer.writeheader();writer.writerows(split_rows)
    plan=dict(
        proposal_id='ARCHIVAL_REMOVAL_RANKING_LOO4_V1_20261026',status='PREPARED_NOT_AUTHORIZED',
        enabled=False,registered=False,numerical_execution_authorized=False,execution_entry_prepared=False,
        parent_lineage='maskco_base',baseline='f0_r0_seed2000_final1440',
        heatmap=dict(definition='original H_B(s,R;theta) generator and theta frozen',shared_numeric_H_across_removed=False,
            shared_numeric_H_hypothesis_supported=False,requires_scope_confirmation_at_approval=True),
        input=dict(index=str(evidence/'same_source_evidence.csv'),inherited_evidence=str(evidence/'association_facts.json'),
            relation='B02_OBSERVED_BRANCH',arm='U',regime='wall60',cases=list(CASES),
            project_fold=0,role='train',search_seeds=[1006,1007],
            condition='main_Product1/.8/value1',weight_identity='f0_r0:seed2000:step1440',
            completion_status='COMPLETE_RECORD',attempt_within_budget=True,completion_counter_qualified=True,
            excluded_relations=['OLD16_FIRST_ACTION_TO_COMPLETE_REPAIR','POOL_WITNESS_EXISTING_ROUTE_ORIGIN'],
            excluded_arms=['SR','ER'],fixed32_excluded_as_duplicate_prefix=True,
            use_existing_source_groups=True,recompute_archival_statistics=False),
        data_mapping=dict(source_routes='source_record -> original cell history routes',removed='removed; verify selection_record',
            delta_U='delta_U from source_detail_record; retain source_U/candidate_U',
            component_gains=['quality_gain_U','distance_gain_U','refrigeration_gain_U'],
            outcome_and_metadata_predictor_access=False,candidate_routes_usage='duplicate isolation only',
            source_group_usage='centering/weights/split only',
            audit_metadata_usage='provenance and reporting only; no accepted-only or audited-only target selection'),
        features=dict(names=['touched_route_fraction','removed_route_HHI','emptied_route_fraction','removed_adjacent_pair_fraction'],
            dimensions=4,allowed_input_keys=['source_routes','removed'],
            forbidden_predictors=['candidate_routes','candidate_costs','accepted','completion_time','visit_index','future_trajectory',
                                  'instance_ID','customer_ID_values','seed','arm','source_group','group_size','source_U'],
            original_customers=100,remove_count=10,real_features_extracted_in_preparation=0),
        deduplication=dict(key=['source_group','removed_set'],same_input_conflict='NOT_READY_STOP_NO_PICKING',
            keep_different_removed_same_complete_output=True,repeat_observation_weights=False,
            source_group_min_unique_removed=4,exclude_tied_or_negative_labels=False,
            signatures='stored directed route tuples; no hashing; vehicle list order ignored for conservative isolation',
            purge='remove whole training source group if source-source or endpoint-endpoint signature overlaps heldout'),
        assessment=dict(type='leave_one_original_train_case_out',splits=split_rows,
            random_row_split=False,standardization='train cases after purge only; case/group/candidate balanced',
            four_head_mapping_locked=True,full_data_refit=False,
            independent_instances_not_seeds=True,geometries=['R','RC'],
            backbone_already_trained_on_assessment_cases=True,formal_validation=False),
        model=dict(family='source-group-centered ridge regression',parameters=4,intercept=False,dtype='float64',
            ridge_lambda=1.0,feature_search=False,hyperparameter_search=False,
            fit='one 4x4 normal equation per fit; no iterative checkpoint selection',
            loss='case/group/candidate-balanced squared centered complete-delta target + 1.0*l2',
            zero_feature_std=1.0,zero_centered_target_RMS=1.0),
        controls=dict(main='L_true_complete_delta',negative='S_within_training_source_label_tuple_permutation',
            simple='F_max_touched_route_fraction',random='R_exact_uniform_expectation_over_unique_visited_removed',
            retrospective='O_best_observed_only',shuffle_seeds=[41000,41001,41002,41003],
            permutations_per_holdout=1,tie_absolute_score_tolerance=1e-12,
            tie_policy='uniform expectation within all top-score ties; no target or ID tie break'),
        metrics=dict(primary='four-case equal mean of source-mean retrospective a(y)_L-a(y)_R',
            a_y='y if y>1e-7 else 0; not an online value estimator',
            primary_components='same candidate indicator y>1e-7 multiplies each archived gain; retain raw components separately',
            required=['ranking_regret_U','raw_complete_delta_vs_random_U','quality_gain','distance_gain','refrigeration_gain',
                'coverage','duplicate_purges','original_audit_levels','score_ties','feature_collisions','vehicles'],
            aggregation='source groups -> heldout case -> four cases; also R/RC description'),
        admission=dict(min_eval_groups_each_case=20,min_training_groups_each_remaining_case_after_purge=20,
            actual_U_only_support=None,actual_after_purge_support=None,
            insufficient_support='NOT_READY_before_any_fit',label_conflict='NOT_READY_before_any_fit',
            lower_limits_automatically=False,missing_to_zero=False),
        continuation=dict(all_four_holdouts_and_eight_fits_complete=True,
            mean_primary_L_minus_R_strictly_gt_U=1.0,cases_with_positive_primary_min=3,
            mean_a_y_L_minus_simple_ge_U=0.0,mean_a_y_L_minus_shuffle_strictly_gt_U=0.0,
            mean_raw_regret_L_le_random=True,
            business_failure='STOP_THIS_FIXED_FOUR_FEATURE_RECIPE_NO_RESCUE',
            all_pass='request_only_no_automatic_next_phase'),
        requested_limits=dict(raw_index_rows=50000,unique_U_candidates=20000,source_groups=1000,
            main_fits=4,negative_fits=4,total_fits=8,fit_row_exposures=160000,heldout_linear_scores=40000,
            neural_weight_reads=0,neural_forwards=0,neural_updates=0,route_requests=0,independent_recomputations=0,
            solver_calls=0,searches=0,label_collection=0,CPU_count=1,numeric_threads=1,GPU=False,
            working_set_GiB=2,output_MiB=100,total_s=900,prepare_s=180,fit_each_s=30,score_s=120,export_s=60,
            remaining_guard_s=300,automatic_retries=0,install_dependencies=False,remote_access=False),
        observed_preparation=dict(interface_tests=tests['tests'],test_status=tests['status'],model_fits=0,
            real_features=0,neural_weight_reads=0,forwards=0,route_evaluations=0,solvers=0,searches=0,
            archival_statistics_rerun=0,remote_calls=0),
        inherited_counts=dict(source_groups_all_arms=inherited['source_groups'],
            same_source_associations_all_arms=inherited['same_source_associations'],
            applying_counts_to_U_only_eligible_population=False),
        budget=dict(base_before=[16,5,4,4],base_after=[16,5,4,4],new_registration=0,new_reservation=0,
            new_validation_configurations=0,requested_train_archive_fits_only=8,
            later_validation_uses_parent_lineage_and_separate_approval=True),
        closures=dict(METHOD_FINAL_changed=False,original12_checkpoints_changed=False,old_STOPs_unchanged=True,
            monitor='PAUSED',formal_tests=False,CPU_qualification=False,unified108=False,commit=False,push=False))
    (HERE/'plan_DRAFT.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    proposed_output=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/archival_removal_ranking_20261026/a01'
    command=f'python -B "{future}" --request "{HERE / "plan_DRAFT.json"}" --output "{proposed_output}"'
    text=f'''固定B修复下移除候选排序：待审批执行指令

状态：PREPARED_NOT_AUTHORIZED；当前不执行。

拟请求一次本地train归档离线验证：严格沿plan_DRAFT.json，U-only、四实例留出、主/组内打乱各4次、同一四参数岭模型、λ=1.0，不搜索特征/模型/参数。

审批必须明确：热图冻结指原H_B(s,R;θ)生成规则，不是所有removed共用同一数值H。若要求后者，应NOT_READY，不通过当前归档标签验证。

授权后先补最小数值工作器和受影响接口检查，锁定实际文件/版本。下面仅为预定命令；run_archival_removal_ranking_v1.py当前不存在，不能把它当作已准备的数值入口，也没有执行该命令：

{command}

工作器只读同源索引及指向的原JSON；不重跑统计脚本。先过滤、同mask去重、整组隔离并做标签字段核对。每个评估实例≥20组、每组≥4个不同removed，三个训练实例隔离后各≥20组；不足或冲突即NOT_READY并退出，不能拟合、放宽或补标签。

准入通过才运行8次预定拟合，模型及尺度只用训练侧；主/打乱各4份，仅对应留出实例，不增加全数据重拟合。随机选择用组内原标签期望，不执行随机试验。任何失败停止后续，零自动重试。

报告主要a(y)改善机会、完整ΔU排序遗憾、相对随机的原完整ΔU、三费用、车辆数、覆盖、审计层级、重复/平分/表示碰撞和时间。通过全部固定门槛也只提交下一次申请，不接在线生成、搜索、强基线或正式测试。

上限：900秒、单CPU/线程1、GPU禁用、2GiB工作集/100MiB输出；8次拟合，每次≤30秒。权重/前向/路线评价/独立复算/求解/repair/搜索/新增标签/远端连接均0。

本文件不是启动授权，不register/start、不启用预算。METHOD_FINAL、12终点、16/5/4/4、旧STOP、正式测试关闭及监控PAUSED保持，不提交推送。
'''
    (HERE/'pending_execution_DRAFT.txt').write_text(text,encoding='utf-8')
    print(json.dumps(dict(status=plan['status'],enabled=False,registered=False,requested_fits=8,actual_fits=0,entry_exists=future.exists()),ensure_ascii=False))


if __name__=='__main__':main()
