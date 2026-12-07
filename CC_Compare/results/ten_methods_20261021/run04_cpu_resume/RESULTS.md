# 第三阶段最终结果

四个原CPU分支均完成50轮（cursor11400），下一次随机更新恢复一致性及六条件验收通过。每方法各一次四例开发验证完成，16/16例严格可行，最终均采用模型解，共同初解回退0例。RouteFinder独立修复两轮通过，CaDA独立修复两轮未通过；两修复分支均仅train。

正式测试关闭。Ours、数据、物理参数和统计家族保持原身份；全部历史结果、失败和Excel v1/v2/v3保留。

## 检查点、恢复与资源

四分支保持原配方，从实际保存cursor恢复，未落盘尾部24/4/9/1步保留为旧分支证据。探测更新已丢弃，正式续训前恢复模型、优化器与随机流；四方法没有重训已完成阶段。新阶段每方法限28800秒，最多4个物理核，独立GPU分支本阶段新增训练0秒。

| 方法 | 父保存cursor | 旧日志cursor | 本阶段更新 | 最终cursor/轮 | 新增阶段秒 | 累计CPU秒 | 末轮非零梯度 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AttentionModel | 4250 | 4274 | 7150 | 11400 / 50 | 12565.285 | 26719.564 | 228/228 |
| POMO | 6075 | 6079 | 5325 | 11400 / 50 | 7850.415 | 22009.195 | 228/228 |
| DeepACO | 6275 | 6284 | 5125 | 11400 / 50 | 6182.728 | 20340.263 | 228/228 |
| CaR | 6700 | 6701 | 4700 | 11400 / 50 | 8497.993 | 22650.730 | 228/228 |

### AttentionModel

最终检查点：[epoch50.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/cpu/outputs/AttentionModel/epoch50.pt>)

最终SHA：`6985fdb3e07092cd32c056a3e2425700663d6527f9b3a266b81384db848791e7`。父SHA：`5a306e5520ad90a37be6f31e4e11e762fa836dfcfae23100de6c6411b131db88`。

作者版本：`{"method": "AttentionModel", "snapshot_name": "AttentionModel", "upstream_repo": "wouterkool/attention-learn-to-route", "commit": "c9abf41ac2f878a55b20dc7e829bc942bb999631", "original_provenance": "CC_Compare/models/AttentionModel/SNAPSHOT_PROVENANCE.json", "original_provenance_sha256": "b153c1546bdb83431798021e1db2c9c09ddce9e313ecaed17423239720e708c9", "full_snapshot_remains_at": "CC_Compare/results/source_acquisition_20261021/AttentionModel.zip", "archive_sha256": "7958f6b3f656b625f6fa77375eb61e008bcd41d80c38546da5b23fcd65ef1159", "distributed_asset_destinations_recorded_in_provenance": true}`。

依赖：Python `3.10.19`；`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

配方：`{"optimizer": "Adam", "lr": 0.0001, "weight_decay": 0.0, "source": "options.py lr_model; baseline deviation explicitly retained"}`。

### POMO

最终检查点：[epoch50.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/cpu/outputs/POMO/epoch50.pt>)

最终SHA：`38964a63522dbaa8880ab9ff331a038718c31a4ab618d6053d5844ba74c8f389`。父SHA：`81a62a422eef3cb79852f645b05a7af5e8bd553318c15515515e3a7af2fea614`。

作者版本：`{"method": "POMO", "snapshot_name": "POMO", "upstream_repo": "yd-kwon/POMO", "commit": "d7c3d6ea580499a53e874fe9e065f69e799a8551", "original_provenance": "CC_Compare/models/POMO/SNAPSHOT_PROVENANCE.json", "original_provenance_sha256": "f64f6d1bc02c0bfb9300df5e983deec134154b938870e54952ba960ba0c0e13e", "full_snapshot_remains_at": "CC_Compare/results/source_acquisition_20261021/POMO.zip", "archive_sha256": "e61af621e256e7d3a0894fa391fc4a2f280917813b6aedc2733a5a3488000616", "distributed_asset_destinations_recorded_in_provenance": true}`。

依赖：Python `3.10.19`；`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

配方：`{"optimizer": "Adam", "lr": 0.0001, "weight_decay": 1e-06, "source": "NEW_py_ver/CVRP/POMO/train_n100.py"}`。

### DeepACO

最终检查点：[epoch50.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/cpu/outputs/DeepACO/epoch50.pt>)

最终SHA：`6579d94c0833b5919eb0b0e8061a4bff35df830b52a88e1b3f5ad8c511617750`。父SHA：`bf46c6b1ff3f036477e6b91741f5bf66f5feff5fa41bcca562abb7b14a37c302`。

作者版本：`{"method": "DeepACO", "snapshot_name": "DeepACO", "upstream_repo": "henry-yeh/DeepACO", "commit": "9a756a3fe6cf9627ecc166110a02fdbb61f2a0d7", "original_provenance": "C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/DeepACO/SNAPSHOT_PROVENANCE.json", "original_provenance_sha256": "1927112ea7dc3a572f4f6c7c03b945ec8116b5cf1dff949993937f97d4395e79", "full_snapshot_remains_at": "C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/DeepACO"}`。

依赖：Python `3.10.19`；`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

配方：`{"optimizer": "AdamW", "lr": 0.0003, "weight_decay": 0.01, "source": "cvrp/train.ipynb; one sample group/update; native T=5 is inference only"}`。

### CaR

最终检查点：[epoch50.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/cpu/outputs/CaR/epoch50.pt>)

最终SHA：`45535d797f8ab0999af35f668c46b749fc66646552f70b8830032ddd88039423`。父SHA：`5e7dae3d83a18d3cc6c3def4ed93dd11a9ff90dc9979d440f9d3a6fe6d63cbaf`。

作者版本：`{"method": "CaR", "snapshot_name": "CaR", "upstream_repo": "jieyibi/CaR-constraint", "commit": "56b25c50209b17c5d0002d56e65720c1e2da6a6b", "original_provenance": "C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/CaR/SNAPSHOT_PROVENANCE.json", "original_provenance_sha256": "26d27c1b94ab97186905447c5adcdc6cac2b02e97401088d56303c6f21f4e3d6", "full_snapshot_remains_at": "C-VRP_Cold-chainVehicleRoutingProblem/comparisons/static_coldchain/upstream/CaR"}`。

依赖：Python `3.10.19`；`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

配方：`{"optimizer": "Adam", "lr": 0.0001, "weight_decay": 1e-06, "source": "train.py; native rm_n_insert plus disclosed train-only profit relocation teacher"}`。

原20份数值源码在独立只读快照中运行，活动树没有回滚；72项冻结内容核验通过。实际环境、源码清单、控制器及访问保护版本见 [stage3_summary.json](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/stage3_summary.json>)。

实际训练启动命令：

AttentionModel，CPU 89，外层限时28800秒：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_comparison_stage3.py --method AttentionModel --resume /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/AttentionModel/train50/gpu_pilot_budget_checkpoint.pt --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/outputs/AttentionModel --cpu 89 --acceptance-proof /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/AttentionModel/acceptance/train_acceptance_review.json --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/stage3_plan.json
```

POMO，CPU 90，外层限时28800秒：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/POMO/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_comparison_stage3.py --method POMO --resume /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/POMO/train50/gpu_pilot_budget_checkpoint.pt --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/outputs/POMO --cpu 90 --acceptance-proof /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/POMO/acceptance/train_acceptance_review.json --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/stage3_plan.json
```

DeepACO，CPU 93，外层限时28800秒：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/DeepACO/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_comparison_stage3.py --method DeepACO --resume /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/DeepACO/train50/gpu_pilot_budget_checkpoint.pt --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/outputs/DeepACO --cpu 93 --acceptance-proof /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/DeepACO/acceptance/train_acceptance_review.json --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/stage3_plan.json
```

CaR，CPU 94，外层限时28800秒：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/CaR/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/continue_comparison_stage3.py --method CaR --resume /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/CaR/train50/gpu_pilot_budget_checkpoint.pt --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/outputs/CaR --cpu 94 --acceptance-proof /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/CaR/acceptance/train_acceptance_review.json --plan /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run04_cpu_resume/stage3_plan.json
```

## 六条件验收

每轮38个原100客户train实例×3动力学×80%/85%=228任务；名义货值、20吨、K≤100及严格净效益评价器保持固定。下表为末轮各条件的非零策略梯度批次数/任务数。

| 方法 | 动力学 | 品质 | 非零梯度 | 零优势比例 | 原生参数组非零批次 |
| --- | --- | --- | --- | --- | --- |
| AttentionModel | fast_Product2 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| AttentionModel | main_Product1 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| AttentionModel | slow_Product3 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| AttentionModel | fast_Product2 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| AttentionModel | main_Product1 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| AttentionModel | slow_Product3 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| POMO | fast_Product2 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| POMO | main_Product1 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| POMO | slow_Product3 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| POMO | fast_Product2 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| POMO | main_Product1 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| POMO | slow_Product3 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| DeepACO | fast_Product2 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": null, "prompt": null} |
| DeepACO | main_Product1 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": null, "prompt": null} |
| DeepACO | slow_Product3 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": null, "prompt": null} |
| DeepACO | fast_Product2 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": null, "prompt": null} |
| DeepACO | main_Product1 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": null, "prompt": null} |
| DeepACO | slow_Product3 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": null, "prompt": null} |
| CaR | fast_Product2 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| CaR | main_Product1 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| CaR | slow_Product3 | 0.8 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| CaR | fast_Product2 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| CaR | main_Product1 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |
| CaR | slow_Product3 | 0.85 | 38/38 | 0.0 | {"encoder_or_gnn": 38, "decoder": 38, "prompt": null} |

## 固定train面板业务收益

同一r101六条件、同一诊断随机流；诊断前后恢复RNG。下表是六条件均值，单位U，不作为验证成绩。

| 方法 | greedy前 | greedy后 | greedy变化 | 采样均值前 | 采样均值后 | 采样变化 | 共同初解 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AttentionModel | 215,256.78 | 215,256.78 | 0.00 | 215,728.12 | 215,451.27 | -276.85 | 216,295.68 |
| POMO | 216,057.63 | 218,151.65 | 2,094.02 | 216,817.27 | 217,586.47 | 769.20 | 216,295.68 |
| DeepACO | 219,630.29 | 218,814.90 | -815.39 | 219,140.41 | 218,581.57 | -558.84 | 216,295.68 |
| CaR | 219,370.42 | 219,609.09 | 238.67 | 219,097.32 | 219,225.22 | 127.91 | 216,295.68 |

POMO与CaR采样均值上升，AM与DeepACO下降；AM greedy均值不变。梯度门槛通过与业务收益改善分别报告。逐条件前后值见Excel“固定train面板v4”和原始汇总。

## 四例开发验证

封存epoch50后，每方法使用活动项目跨study原子总账预约一次。fold0 C2 c205–c208，每例同一CPU94单核、60秒；输入准备、共同初解、候选排程审计及接受计入在线预算。模型加载与train warmup单列。所有最终采用解均在60秒内完成接受；原始elapsed包含终止与收尾审计开销，逾时候选不接受。

| 方法 | c205 U | c206 U | c207 U | c208 U | 均值 U | 可行 | 最终初解回退 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AttentionModel | 267,911.30 | 268,038.16 | 268,010.01 | 268,116.20 | 268,018.92 | 4/4 | 0/4 |
| POMO | 271,039.12 | 271,767.35 | 271,852.40 | 272,281.13 | 271,735.00 | 4/4 | 0/4 |
| DeepACO | 273,853.05 | 274,598.92 | 274,364.28 | 274,997.23 | 274,453.37 | 4/4 | 0/4 |
| CaR | 271,907.86 | 273,327.35 | 273,460.86 | 274,037.74 | 273,183.45 | 4/4 | 0/4 |

1/10/60秒incumbent及模型与共同初解的区别（单位U）：

| 方法 | 实例 | 1秒 | 10秒 | 60秒/最终模型 | 共同初解 | 最终来源 | 总实测秒 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AttentionModel | c205 | 266,945.69 | 267,861.59 | 267,911.30 | 262,321.91 | EPOCH50_POLICY | 60.050 |
| AttentionModel | c206 | 266,945.69 | 267,886.77 | 268,038.16 | 264,075.13 | EPOCH50_POLICY | 60.024 |
| AttentionModel | c207 | 266,945.69 | 267,783.23 | 268,010.01 | 263,444.05 | EPOCH50_POLICY | 60.024 |
| AttentionModel | c208 | 266,945.69 | 267,944.56 | 268,116.20 | 264,007.13 | EPOCH50_POLICY | 60.032 |
| POMO | c205 | 269,834.56 | 270,723.00 | 271,039.12 | 262,321.91 | EPOCH50_POLICY | 60.044 |
| POMO | c206 | 270,397.86 | 271,013.24 | 271,767.35 | 264,075.13 | EPOCH50_POLICY | 60.060 |
| POMO | c207 | 269,786.71 | 271,844.72 | 271,852.40 | 263,444.05 | EPOCH50_POLICY | 60.042 |
| POMO | c208 | 270,473.12 | 272,281.13 | 272,281.13 | 264,007.13 | EPOCH50_POLICY | 60.078 |
| DeepACO | c205 | 273,532.17 | 273,853.05 | 273,853.05 | 262,321.91 | EPOCH50_POLICY | 60.009 |
| DeepACO | c206 | 274,249.01 | 274,579.49 | 274,598.92 | 264,075.13 | EPOCH50_POLICY | 60.010 |
| DeepACO | c207 | 274,180.91 | 274,323.47 | 274,364.28 | 263,444.05 | EPOCH50_POLICY | 60.006 |
| DeepACO | c208 | 274,554.99 | 274,881.12 | 274,997.23 | 264,007.13 | EPOCH50_POLICY | 60.009 |
| CaR | c205 | 262,321.91 | 271,248.36 | 271,907.86 | 262,321.91 | EPOCH50_POLICY | 60.319 |
| CaR | c206 | 264,075.13 | 272,208.00 | 273,327.35 | 264,075.13 | EPOCH50_POLICY | 60.338 |
| CaR | c207 | 263,444.05 | 272,696.32 | 273,460.86 | 263,444.05 | EPOCH50_POLICY | 60.152 |
| CaR | c208 | 264,007.13 | 273,330.99 | 274,037.74 | 264,007.13 | EPOCH50_POLICY | 60.072 |

开发验证条件为main_Product1、品质下限80%、名义货值。CaR的四例1秒incumbent为共同初解，10/60秒均已有模型改进；最终16例全部为EPOCH50_POLICY。终止状态均为BUDGET_EXHAUSTED，failure为空，表示预先约定的搜索时间耗尽。CaR c206有4份逾时候选被拒绝；各例search结束超时约0.004–0.336秒，未接受逾时解。每例完整有向路线、独立评分、候选时间戳和模型最好解保存在 [逐实例验证目录](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/cpu/validations>)。

## 独立修复验收与失败

| 方法 | 独立配方 | 两轮更新 | 末轮非零梯度/228 | 零优势比例 | 六条件门槛 | 下一步恢复 | 诊断秒 | 两轮验收秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CaDA | author_coordinate_range | 456 | 0 | 0.000000 | 未通过 | 通过 | 75.835 | 785.102 |
| RouteFinder | encoding_unit_rms | 456 | 227 | 0.004386 | 通过 | 通过 | 72.110 | 739.063 |

RouteFinder：encoding_unit_rms在六条件均有原生参数组策略梯度；末轮227/228任务非零，37/38的单个条件仍有1个零优势任务。作者指数reward normalization单因素候选pilot仅2/6条件活跃，未筛中；原生tanh_clipping=0保持。通过两轮仅表示本轮train验收通过，未长训、未验证。

CaDA：author_coordinate_range候选pilot六条件活跃且存在真正不同的完整路线集，但两完整轮后末轮0/228策略梯度，prompt/encoder/decoder六条件均未通过。零优势比例为0，不能归因为优势全消失；保持“适配训练未通过”，没有验证。另一encoding_unit_rms候选pilot为0/6活跃、无方案差异。

修复检查点SHA：

- CaDA：[epoch2.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/repair/CaDA/source_recovered_r3/repair_acceptance/epoch2.pt>)，`69119f3134ebd663458291fb7017dd9a7595a2471989f3ed7e6082111fe5f024`，cursor456，两轮；仅train。
- RouteFinder：[epoch2.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/remote/repair/RouteFinder/repair_acceptance/epoch2.pt>)，`ba28ec2e10f5f527ab30dafbbac16c3f85352f772c44a6db6a85d9d185be4a85`，cursor456，两轮；仅train。

原适配诊断的初始、首次更新后、原epoch2记录包含尺度/编码、合法返仓与非返仓logit、条件熵、去车辆顺序后的路线集、float64/float32奖励。以下为六条件面板摘要，属于原适配机制诊断，不能替代独立修复末轮验收。

| 方法 | 诊断时点 | 首客户后平均返仓概率 | 多选择且可返仓条件熵 | tanh饱和比例 | 六条件方案差异数 | 最大cast误差U | float32丢失非零优势数 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CaDA | step0_before_first_update | 0.991168 | 0.080696 | 0.000000 | 4,4,2,1,3,3 | 0.007108503865310922 | 0 |
| CaDA | after_first_update | 0.999348 | 0.00542184 | 0.521865 | 2,1,1,1,1,1 | 0.004926456807879731 | 0 |
| CaDA | original_epoch2 | 1.000000 | 7.4171e-07 | 1.000000 | 1,1,1,1,1,1 | 0.004926456807879731 | 0 |
| RouteFinder | step0_before_first_update | 0.248166 | 1.819 | 原生无tanh clipping | 4,4,4,4,4,4 | 0.007288518245331943 | 0 |
| RouteFinder | after_first_update | 0.099478 | 1.80099 | 原生无tanh clipping | 4,4,4,4,4,4 | 0.0077865458151791245 | 0 |
| RouteFinder | original_epoch2 | 0.999992 | 4.96212e-06 | 原生无tanh clipping | 1,1,1,1,1,1 | 0.004926456807879731 | 0 |

CaDA原始分支首次更新后饱和明显增加，原epoch2完全饱和；有限修复未建立稳定策略梯度。float32对照没有把非零优势整体抹去的证据。现有证据支持保持训练失败状态，未确定单一根因。

CaDA源预检缺失退出与算法验收失败分开：原accept_cada_v2a.py缺失时没有数值更新，原日志和exit1保留；找回原字节后在source_recovered_r3独立目录执行，诊断保守扣除30秒。实际完整两轮的0梯度结果为本轮算法验收失败。原字节恢复及报告入口映射见 [complete.json](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/cada_source_recovery/complete.json>)。

## 审计、预算与交付

本阶段新增完整路线独立重放98,524份，全部通过。历史CPU103997＋GPU68848＝172845份方案；review02只重复分层432份。计数均为方案数，不能称为独立原始实例数。206份回传文件已核对，原run01/run02/GPU及v3保留记录见 [historical_delivery_preservation_final.json](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/historical_delivery_preservation_final.json>)。

| 规范方法/折 | 交付时累计配置 | 本阶段新增配置 |
| --- | --- | --- |
| AttentionModel\|0 | 3/12 | 1 |
| POMO\|0 | 3/12 | 1 |
| DeepACO\|0 | 3/12 | 1 |
| CaR\|0 | 2/12 | 1 |
| CaDA\|0 | 2/12 | 0 |
| RouteFinder\|0 | 2/12 | 0 |
| MASKCO-base\|0 | 12/12 | 0 |

训练及验证实际命令、预约先于启动的记录见 [completion_events.jsonl](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/completion_events.jsonl>)、[launch_plan.json](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/launch_plan.json>)；验证逐例route/score/1–10–60秒记录和失败字段均保留。全局账本收据在remote/cpu/validation_inputs各方法目录。

Excel v4：[MASKCO_对比方法_数据集与指标总表_v4.xlsx](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v4.xlsx>)。保留无关历史页签；本轮四方法替换主表开发验证值，CaDA/RF无本轮验证成绩；CPU轮数、旧日志cursor、独立GPU分支、回退与收敛状态分列。实际预览检查见 [visual_review.json](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run04_cpu_resume/visual_review.json>)。

## 已知限制

AM采用同策略greedy baseline，并非作者冻结rollout；CaR保留原rm_n_insert、第二动作stopped及自定义128候选profit教师。DeepACO为真实GNN与完整出库/返仓有向边信息素桥接。RF修复为独立encoding_unit_rms版本，不能冒充原检查点精确续训。

四个50轮原CPU方法仅作为本次单折、四例、同一单核60秒预算的开发参照。训练面板不保证单调改善，50轮未证明收敛；不得据此或历史排名判断Ours优劣。CaDA仍未通过训练，RF尚无本轮开发验证。正式测试继续关闭，未提交或推送。
