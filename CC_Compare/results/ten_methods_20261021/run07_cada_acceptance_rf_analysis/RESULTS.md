# CaDA两轮验收与RouteFinder收益分析

CaDA：两轮完成，六条件验收未通过。真实保存cursor 456/456，本轮新增455次正式更新。RouteFinder本轮训练、推理和验证均为0。所有历史与Excel v5保留。

## CaDA实际运行

资源：172.18.138.236服务器CPU91单核，独立CaDA环境及tmux compare_run07_cada；准入等待约13分05秒，总运行耗时2300.392秒，上限7200秒。
作者commit：`b9868e1e09b3a1a3754960d830e801e51c7cb38d`；优化器配方：{"optimizer": "AdamW", "lr": 0.0003, "weight_decay": 1e-06, "source": "100/trainer.py actual AdamW; 100/run.py lr=3e-4; fresh v2a, never warm-start the Adam pilot"}。

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/CaDA/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run07_cada_acceptance_rf_analysis/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/resume_cada_run07.py --resume /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada/outputs/CaDA/acceptance/interrupt_step1.pt --prior /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada/outputs/CaDA/acceptance --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run07_cada_acceptance_rf_analysis/outputs/CaDA/acceptance --cpu 91 --seconds 7200 --absolute-deadline 2026-10-23T03:59:33.721517+00:00
```


检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run07_cada_acceptance_rf_analysis\remote\outputs\CaDA\acceptance\epoch2.pt`；SHA `82f1ec69b1811974667a433f4e194e1574e7b585110db3059a2c84457b8c5e1e`。

配方沿用legal_center、原网络/AdamW/学习率、四起点、六条件和原任务顺序。恢复使用r2优化器深拷贝；仅通过真实下一步一致性及探测后父状态恢复后才推进正式cursor。探测不计更新数。作者源码只读；合法logits中心化属于既有扩展适配偏离。

真实恢复结果：{"passed": true, "checks": {"model": true, "optimizer": true, "rng": true, "normalizer": true, "saved_state_unchanged_after_both_probes": true, "routes": true, "loss": true, "gradient_groups": true}, "parent_cursor": 1, "probe_updates_discarded": true, "restored_parent_checks": {"model": true, "optimizer": true, "rng": true, "normalizer": true}, "optimizer_storage": {"tensor_pairs": 489, "shared_storage": 0, "saved_state_unchanged": true, "completed_before_probe_updates": true}}

第一轮非零策略梯度69/228；最后活跃更新为cursor140。第二轮六条件全部零优势、零策略梯度，每个方案100辆单客户车，四起点规范化有向方案仅1种。此处是新出现的返仓策略/奖励同值退化，不能沿用原先非零优势下的tanh导数全零解释，也不能把含返仓前客户选择的全活跃态熵当作有效返仓条件熵。

## 两轮六条件

|轮次|动力学|品质|任务|非零梯度|encoder/decoder/prompt活跃|优势绝对均值|全活跃态熵|有向方案差异数|采样净效益 U|
|---|---|---|---|---|---|---|---|---|---|
|1|fast_Product2|80%|38|7|{'encoder_or_gnn': 7, 'decoder': 7, 'prompt': 7}|0.110959|1.308768|1.553|225159.14|
|1|fast_Product2|85%|38|15|{'encoder_or_gnn': 15, 'decoder': 15, 'prompt': 15}|0.187174|1.359649|2.105|225494.44|
|1|main_Product1|80%|38|16|{'encoder_or_gnn': 16, 'decoder': 16, 'prompt': 16}|0.173511|1.331590|2.132|226674.93|
|1|main_Product1|85%|38|10|{'encoder_or_gnn': 10, 'decoder': 10, 'prompt': 10}|0.116358|1.332171|1.711|228019.50|
|1|slow_Product3|80%|38|9|{'encoder_or_gnn': 9, 'decoder': 9, 'prompt': 9}|0.126816|1.305659|1.711|231825.29|
|1|slow_Product3|85%|38|12|{'encoder_or_gnn': 12, 'decoder': 12, 'prompt': 12}|0.137725|1.329653|1.895|231454.18|
|2|fast_Product2|80%|38|0|{'encoder_or_gnn': 0, 'decoder': 0, 'prompt': 0}|0.000000|1.274662|1.000|226451.48|
|2|fast_Product2|85%|38|0|{'encoder_or_gnn': 0, 'decoder': 0, 'prompt': 0}|0.000000|1.272253|1.000|226451.48|
|2|main_Product1|80%|38|0|{'encoder_or_gnn': 0, 'decoder': 0, 'prompt': 0}|0.000000|1.276238|1.000|228736.49|
|2|main_Product1|85%|38|0|{'encoder_or_gnn': 0, 'decoder': 0, 'prompt': 0}|0.000000|1.272968|1.000|228736.49|
|2|slow_Product3|80%|38|0|{'encoder_or_gnn': 0, 'decoder': 0, 'prompt': 0}|0.000000|1.275608|1.000|232103.88|
|2|slow_Product3|85%|38|0|{'encoder_or_gnn': 0, 'decoder': 0, 'prompt': 0}|0.000000|1.274435|1.000|232103.88|

原门槛保持：两个完整228任务轮次，228项各两次；末轮每条件38例、非零策略梯度至少2批、零优势比例不超过90%，存在的encoder/decoder/prompt组均须活跃；真实恢复一致性通过。各原生组梯度均值和两轮逐项结果见delivery_data.json与Excel v6。

## 固定r101六条件train面板

|时点|cursor|动力学|品质|模型采样均值 U|共同初解 U|采样减初解 U|合法返仓多选择熵|方案差异数|
|---|---|---|---|---|---|---|---|---|
|train_panel_before|1|slow_Product3|80%|217441.51|221119.40|-3677.88|1.904507999|4|
|train_panel_before|1|slow_Product3|85%|217777.50|221119.40|-3341.89|1.836017868|4|
|train_panel_before|1|main_Product1|80%|211477.70|215369.68|-3891.99|1.887001682|4|
|train_panel_before|1|main_Product1|85%|211708.56|215627.70|-3919.14|1.875364897|4|
|train_panel_before|1|fast_Product2|80%|207665.91|211494.78|-3828.88|1.881707864|4|
|train_panel_before|1|fast_Product2|85%|209190.67|213043.11|-3852.43|1.968067907|4|
|train_panel_after|456|slow_Product3|80%|217860.85|221119.40|-3258.55|0.000000246|1|
|train_panel_after|456|slow_Product3|85%|217860.85|221119.40|-3258.55|0.000000273|1|
|train_panel_after|456|main_Product1|80%|214944.29|215369.68|-425.39|0.000000278|1|
|train_panel_after|456|main_Product1|85%|214944.29|215627.70|-683.41|0.000000179|1|
|train_panel_after|456|fast_Product2|80%|212965.20|211494.78|1470.42|0.000000193|1|
|train_panel_after|456|fast_Product2|85%|212965.20|213043.11|-77.90|0.000000141|1|

固定六条件采样均值：212543.64 U至215256.78 U，变化2713.14 U；末点相对共同初解-1038.90 U。此处仅模型解，没有以共同初解回退替换。

新增CaDA完整方案独立严格重放1976份。原已审计step1、run06路线和RF旧路线均未重复重放。

## RouteFinder结论与建议

第5至10轮采样净效益下降2424.89 U：更少返仓、路线更长导致品质折损增加6554.95 U，超过距离和制冷节省4130.06 U。r101动作间输出跨度17.13增至48.53、原生输出未截断，更支持输出尺度扩大伴随返仓策略摆动。现有日志未隔离唯一上游原因，不能声称因果修复已验证；固定检查点面板也不能替代在线轮均值。
最小建议：只对合法输出logits中心化并做RMS归一化；保留其余配方。下一轮建议从真实cursor4685接续559任务至cursor5244，完成第22/23两个完整轮次的独立诊断，不原样扩至50轮。详见RF_ANALYSIS.md与rf_next_plan.json；本轮未实施RF修改或运行。

## 基准与限制

ALNS、VNS、AM、POMO、DeepACO、CaR原开发基准保留，本轮不重跑。CaDA本轮两轮学习验收失败，仅保留train证据；RF未完成50轮且没有新验证。OR-Tools/PyVRP距离代理不作为同净效益目标基准。正式测试关闭，validation预算无新增，未提交或推送。

## 交付

Excel v6：`workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v6.xlsx`。新增四页及受影响主表已实际预览检查，公式扫描无错误；v5及历史页签保留。独立重放使用CPU95，1976份新增正式训练/固定面板方案全部通过；恢复探测不计正式任务数。32件输出SHA核对一致。
