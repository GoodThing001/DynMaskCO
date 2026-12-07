# RouteFinder续训与CaDA梯度修复结果

本次run06范围完整路线严格重放17,258份，其中r2训练16,916份、恢复探测4份、固定面板156份，原incident01的pilot/定位/验收step1/面板182份。计数为完整方案重放次数，不是独立实例数。重放CPU94单核，耗时133.45秒；30件输出下载SHA一致。历史结果、负结果和Excel v4保留；正式测试关闭。

## RouteFinder

作者源版本：ai4co/routefinder，commit `cc3ab078650e8db62c0562a60f421defe38d5ae3`。

实际CPU：93；分支退出码：0。
最新保存cursor：4685；检查点：D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run06_routefinder_cada\recovery_r2\remote\outputs\RouteFinder\timeout.pt。
检查点SHA：087c33e9af7f177721f48dbe5539a633d0b80e0ceeb84ff94a32cae38b57aebf。

真实命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/RouteFinder/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_routefinder_run06_r2.py --parent /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run05_degeneration_repair/RouteFinder/repair_acceptance/epoch2.pt --original-parent /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/RouteFinder/acceptance/epoch2.pt --parent-history /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run05_degeneration_repair/RouteFinder/repair_acceptance/training.jsonl --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada/recovery_r2/outputs/RouteFinder --cpu 93 --seconds 21693 --absolute-deadline 2026-10-22T21:15:43+00:00
```

在172.18.138.236服务器的独立CPU环境、tmux中，从修复分支真实epoch2/cursor456接续；下一步恢复：True；50轮六条件门槛：未完成。
配方保持encoding_unit_rms、原生网络、Adam和原任务顺序；作者原码只读。该适配版在编码出口增加单位RMS操作，不能称为作者原配方。

耗时：{"parent_cursor": 456, "cursor": 4685, "new_updates": 4229, "elapsed_s": 21606.81744034402, "hard_limit_s": 21693.0, "formal_test_enabled": false}

timeout.json：{"cursor": 4685, "status": "INCOMPLETE_NO_VALIDATION"}

## CaDA

作者源版本：CIAM-Group/CaDA，commit `b9868e1e09b3a1a3754960d830e801e51c7cb38d`。

未在规定准入余量内获得空闲物理核，本轮未启动数值任务。父检查点和原失败保持原状态。
准入记录：{"status": "RESOURCE_ADMISSION_DEADLINE", "remaining_s": 292}

## 六条件验收

第20轮为最后完整轮，cursor4560。六条件各38任务，合计227/228非零策略梯度，持续失败轮数0。第21轮仅完成125/228任务，不能计作完整验收轮。

|动力学|品质|第20轮任务|非零梯度|encoder活跃|decoder活跃|零优势比例|
|---|---|---|---|---|---|---|
|fast_Product2|80%|38|38|38|38|0.00%|
|fast_Product2|85%|38|37|37|37|2.63%|
|main_Product1|80%|38|38|38|38|0.00%|
|main_Product1|85%|38|38|38|38|0.00%|
|slow_Product3|80%|38|38|38|38|0.00%|
|slow_Product3|85%|38|38|38|38|0.00%|

## 固定r101六条件train面板

|方法|时点|cursor|greedy均值 U|采样均值 U|共同初解 U|多选择且合法返仓熵|平均方案差异数|面板策略梯度均值|
|---|---|---|---|---|---|---|---|---|
|RouteFinder|train_panel_before|456|215750.229310|215363.041057|216295.677592|0.177619|4.000000|195.953829|
|RouteFinder|train_panel_epoch20|4560|215395.446643|215232.261844|216295.677592|0.202658|4.000000|48.548026|
|CaDA|incident01_train_panel_before|0|215256.782057|212639.386002|216295.677592|1.856730|4.000000|47.783094|

|方法|时点|greedy相对本轮起点变化 U|采样均值相对本轮起点变化 U|
|---|---|---|---|
|RouteFinder|train_panel_epoch20|-354.78|-130.78|

固定面板采样相对共同初解的六条件均值：起点-932.64 U，第20轮-1063.42 U。方案差异数为同一时点四个起点所得有向方案的不同数量，不代表净效益提升。第20轮固定面板仍低于共同初解；没有epoch50面板或正式验证的模型最好解/回退结果。

同一条件和起点逐项比较已重放的有向方案：greedy 24/24、采样 24/24 在epoch2至epoch20间发生变化。

## 新增RouteFinder开发验证

|实例|1秒 U|10秒 U|60秒/采用 U|模型最好 U|共同初解 U|最终来源|可行|实测秒|失败|
|---|---|---|---|---|---|---|---|---|---|

本轮没有新的开发验证结果。

## 开发基准与限制

AttentionModel、POMO、DeepACO、CaR的既有50轮检查点和四例同单核60秒开发验证继续有效，本轮未重复运行。ALNS、VNS沿用已有全目标开发基准；OR-Tools与PyVRP仍是距离代理无效结果，不能列为同净效益目标基准。RouteFinder未完成50轮，CaDA未完成456任务，两者均尚未形成新开发验证基准。
50轮、策略梯度或可行性均不等于收敛；固定train面板与开发验证分开。当前结果不构成Ours优劣结论。正式测试关闭，未提交或推送。

## r2实际接续边界

RouteFinder起点为原cursor456；CaDA起点为已落盘的正式验收cursor1，原定位与两种pilot没有重复运行。

RouteFinder：{"accounting": {"parent_cursor": 456, "cursor": 4685, "new_updates": 4229, "elapsed_s": 21606.81744034402, "hard_limit_s": 21693.0, "formal_test_enabled": false}, "parent_restore_checks": {"model": true, "optimizer": true, "rng": true, "normalizer": true}, "saved_state_unchanged_after_probes": true, "storage_ownership": {"tensor_pairs": 234, "shared_storage": 0, "saved_state_unchanged": true, "completed_before_probe_updates": true}}

CaDA：{"accounting": {}, "parent_restore_checks": null, "saved_state_unchanged_after_probes": null, "storage_ownership": null}

CaDA r2因资源准入余量不足未启动，原截止后不再运行；真实已保存验收cursor仍为1，r2新增更新0，r2恢复核验未执行。先前已确认的tanh饱和及所选legal_center的pilot证据继续保留，未完成456任务。原首正式更新策略梯度31.0368118286，真实父检查点为上级incident01/remote/outputs/CaDA/acceptance/interrupt_step1.pt（cursor1，SHA 58805001ed576190251b8ca359bcdfa2da32ab07c18dad32267c04bff0449f47）。legal_center仅在原生tanh前减去合法动作raw logits均值；原网络、学习率、业务目标及强制首动作排除不变。作者原码保持只读，该中心化属于扩展适配偏离。

原实际梯度定位：{"advantage_abs_mean": 1.64794921875, "policy_gradient": 0.0, "nonforced_raw_gradient_all_zero": true, "nonforced_tanh_output_gradient_present": true, "nonforced_tanh_derivative_all_exact_zero": true, "all_stages_require_grad": true, "forced_first_excluded": true, "supported_cause": "float32 native tanh saturated before the policy gradient reaches raw logits", "post_optimizer_weight_decay_not_counted_as_policy_learning": true}

原预登记候选与选择：{"selected": {"recipe": "legal_center", "updates": 12, "active": 6, "native_groups_active": true, "canonical_distinct": true, "mean_profit_U": 214867.8994795671, "eligible": true}, "candidates": [{"recipe": "legal_center", "updates": 12, "active": 6, "native_groups_active": true, "canonical_distinct": true, "mean_profit_U": 214867.8994795671, "eligible": true}, {"recipe": "legal_center_rms", "updates": 12, "active": 6, "native_groups_active": true, "canonical_distinct": true, "mean_profit_U": 214075.47335497473, "eligible": true}], "pilot_updates_discarded": true}

绝对截止为CaDA 2026-10-22T15:15:43Z、RouteFinder 2026-10-22T21:15:43Z；等待资源和恢复检查共用剩余时间。原退出及39件核验材料保存在上级incident01，r2再次失败不自动重启。

## 交付

唯一Excel v5位于`workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v5.xlsx`，保留v4和历史页签。新增五页及受影响主表已实际预览检查，公式扫描无错误。原始日志、超时状态、检查点及incident01全部保留。
