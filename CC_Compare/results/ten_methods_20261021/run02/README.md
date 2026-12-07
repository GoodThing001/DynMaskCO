# 对比方法第二阶段：适配修复与训练验收

正式测试关闭；本阶段不改Ours、数据、物理参数和冻结统计检验家族。50轮是训练预算，不代表已收敛。

CPU run02范围独立重放 103997 份完整100客户路线方案；新验证逐实例记录 0 条。此计数仅含CPU范围，不是独立数据实例数。完整诊断见 stage2_summary.json、remote/outputs/diagnostics/curves.json 和 figures。

## 语义与实现身份

CaDA在扩展层将合法动作转为0/-inf注意力掩码，最终硬掩码保留；四个不同首客户的强制动作不计策略梯度。DeepACO逐蚂蚁变长完整路径包含初始仓库、每次返仓及末次返仓；无padding或虚假0→0沉积。受控张量、原实例有向边多重集合和下一步优化器恢复检查均有独立日志。

AM保留同策略greedy baseline，并非作者冻结rollout参照。CaDA正确入口为AdamW v2a；原Adam短试验保留。RouteFinder保留原RL4CO默认tanh=0，未恢复原指数奖励归一化。CaR保留原rm_n_insert和第二动作stopped逻辑，使用披露的128个完整净效益候选教师；不能称完全原样复现。

## 六方法实际训练

| 方法 | 两轮门槛 | 下一步恢复 | 已完成轮 | 状态 |
|---|---|---|---:|---|
| AttentionModel | 通过 | 逐项一致 | 18.746 | 含GPU探测预算限时停止 |
| POMO | 通过 | 逐项一致 | 26.662 | 含GPU探测预算限时停止 |
| CaDA | 未通过 | 逐项一致 | 2.000 | 训练门槛未通过 |
| DeepACO | 通过 | 逐项一致 | 27.561 | 含GPU探测预算限时停止 |
| RouteFinder | 未通过 | 逐项一致 | 2.000 | 训练门槛未通过 |
| CaR | 通过 | 逐项一致 | 29.390 | 含GPU探测预算限时停止 |

### AttentionModel

作者commit：`c9abf41ac2f878a55b20dc7e829bc942bb999631`。依赖：`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

两轮实际命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/AttentionModel/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2/train_v2.py --method AttentionModel --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/AttentionModel/acceptance --phase acceptance --cpu 91 --seconds 14400
```

最终记录 4274 次更新；末轮非零策略梯度任务 170，零优势比例 0.0。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。

完整逐实例路线、严格评价净效益与学习诊断：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\AttentionModel`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。

检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\AttentionModel\train50\gpu_pilot_budget_checkpoint.pt`；SHA256：`5a306e5520ad90a37be6f31e4e11e762fa836dfcfae23100de6c6411b131db88`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。

### POMO

作者commit：`d7c3d6ea580499a53e874fe9e065f69e799a8551`。依赖：`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

两轮实际命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/POMO/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2/train_v2.py --method POMO --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/POMO/acceptance --phase acceptance --cpu 92 --seconds 14400
```

最终记录 6079 次更新；末轮非零策略梯度任务 151，零优势比例 0.0。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。

完整逐实例路线、严格评价净效益与学习诊断：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\POMO`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。

检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\POMO\train50\gpu_pilot_budget_checkpoint.pt`；SHA256：`81a62a422eef3cb79852f645b05a7af5e8bd553318c15515515e3a7af2fea614`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。

### CaDA

作者commit：`b9868e1e09b3a1a3754960d830e801e51c7cb38d`。依赖：`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": "0.6.2", "torch-geometric": "2.7.0", "rl4co": null, "entmax": "1.3"}`。

两轮实际命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/CaDA/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/accept_cada_v2a.py --method CaDA --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/CaDA/acceptance_adamw_v2a --phase acceptance --cpu 94 --seconds 14400
```

最终记录 456 次更新；末轮非零策略梯度任务 0，零优势比例 1.0。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。

完整逐实例路线、严格评价净效益与学习诊断：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\CaDA`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。

检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\CaDA\acceptance_adamw_v2a\epoch2.pt`；SHA256：`34a6848be1d608d9171f0eca5a4cad0c1c6b9bec6cb36dd8a97a31be9fbe9d62`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。

### DeepACO

作者commit：`9a756a3fe6cf9627ecc166110a02fdbb61f2a0d7`。依赖：`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

两轮实际命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/DeepACO/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2/train_v2.py --method DeepACO --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/DeepACO/acceptance --phase acceptance --cpu 94 --seconds 14400
```

最终记录 6284 次更新；末轮非零策略梯度任务 128，零优势比例 0.0。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。

完整逐实例路线、严格评价净效益与学习诊断：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\DeepACO`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。

检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\DeepACO\train50\gpu_pilot_budget_checkpoint.pt`；SHA256：`bf46c6b1ff3f036477e6b91741f5bf66f5feff5fa41bcca562abb7b14a37c302`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。

### RouteFinder

作者commit：`cc3ab078650e8db62c0562a60f421defe38d5ae3`。依赖：`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": "0.6.2", "torch-geometric": "2.7.0", "rl4co": "0.6.0", "entmax": null}`。

两轮实际命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/RouteFinder/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2/train_v2.py --method RouteFinder --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/RouteFinder/acceptance --phase acceptance --cpu 92 --seconds 14400
```

最终记录 456 次更新；末轮非零策略梯度任务 27，零优势比例 0.881578947368421。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。

完整逐实例路线、严格评价净效益与学习诊断：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\RouteFinder`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。

检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\RouteFinder\acceptance\epoch2.pt`；SHA256：`e0d9f8039b51980071d84c37d869a3957f54370acfd6dcea105625b1f335970c`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。

### CaR

作者commit：`56b25c50209b17c5d0002d56e65720c1e2da6a6b`。依赖：`{"numpy": "2.2.6", "torch": "2.6.0+cpu", "tensordict": null, "torch-geometric": "2.7.0", "rl4co": null, "entmax": null}`。

两轮实际命令：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/envs/CaR/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/workspace/C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods_v2/train_v2.py --method CaR --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02/outputs/CaR/acceptance --phase acceptance --cpu 95 --seconds 14400
```

最终记录 6701 次更新；末轮非零策略梯度任务 89，零优势比例 0.0。非零梯度在裁剪和weight decay之前测量；参数变化本身不作为有效学习证明。

完整逐实例路线、严格评价净效益与学习诊断：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\CaR`。训练耗时口径见identity、两轮review及train50/progress/timeout；时间预算和原始长训命令见extended_resource_plan.json。

检查点：`D:\PyCharm_\MASKCO-Main\CC_Compare\results\ten_methods_20261021\run02\remote\outputs\CaR\train50\gpu_pilot_budget_checkpoint.pt`；SHA256：`5e7dae3d83a18d3cc6c3def4ed93dd11a9ff90dc9979d440f9d3a6fe6d63cbaf`。各保存检查点的真实cursor、Adam/RNG/顺序与源身份见CHECKPOINT_MANIFEST_V2.json。

## 验证与预算

仅完整50轮且逐条件诊断通过者允许一个新配置；预约收据先于任务进程。未完成或退化者不使用较早检查点验证。模型最好解、共同在线初解回退、无预算内incumbent、超时及失败分开记录。MASKCO-base第0折仍受12上限约束，禁止新配置。

跨study总账：CC_Compare/configs/validation_budget_global_v2.json；本轮快照和隔离回归日志在本目录。原run01、失败、旧检查点与v1/v2 Excel均保留。

## GPU现场试验

已在独立venv以RTX5090/Torch2.9.1+cu130执行真实CUDA梯度及完整100客户训练步骤计时。首轮探测CaR发生同名utils导入冲突，失败保留，后续改为逐方法独立进程。计时仅用于资源选择，不作为新训练验收或验证结果，不宣称CPU→CUDA逐位续训。详见cuda_environment_probe.json、cuda_pilot及cuda_resource_decision.json。

## 交付核验

独立路线重放和曲线已完成；Excel v3由独立构建器生成。视觉审阅状态须以visual_review.json为准，生成成功不等于人工视觉审阅完成。未提交或推送。
