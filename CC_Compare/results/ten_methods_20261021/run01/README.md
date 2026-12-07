# 十方法复现交付：第0折开发验证 v2

2026-10-21。已执行依赖隔离、真实作者网络适配、梯度训练、检查点/优化器保存重载、原实例推理及独立审计。**本交付是首轮开发复现，不是收敛后的论文数值复现或正式四折测试。**

八项同目标方法各完成4例开发验证。OR-Tools/PyVRP的历史原路线经本轮重新审计仍全部品质违规，保持距离控制身份，没有填入同目标利润。MASKCO基础与D另外列为直接参照和候选，均不计入10项。

## 实际结果

| 方法 | 第0折可行数 | 四例平均净效益 U | 预算已用/12 | 身份 |
|---|---:|---:|---:|---|
| ALNS | 4/4 | 276,258.73 | 5 | 同目标开发适配 |
| VNS | 4/4 | 276,058.08 | 5 | 同目标开发适配 |
| OR-Tools | 0/4 | 不可用 | 见原配置 | 无效距离控制 |
| PyVRP | 0/4 | 不可用 | 见原配置 | 无效距离控制 |
| RouteFinder | 4/4 | 267,150.56 | 2 | 同目标开发适配 |
| DeepACO | 4/4 | 269,881.54 | 2 | 同目标开发适配 |
| CaR | 4/4 | 269,548.37 | 1 | 同目标开发适配 |
| AttentionModel | 4/4 | 266,931.35 | 2 | 同目标开发适配 |
| POMO | 4/4 | 268,335.77 | 2 | 同目标开发适配 |
| CaDA | 4/4 | 266,945.69 | 2 | 同目标开发适配 |
| MASKCO-base | 4/4 | 276,311.62 | 12 | 已有dev11回放 |
| Ours-D-candidate | 4/4 | 276,309.08 | 10 | 已有dev11回放 |

新运行的ALNS/VNS与六个神经适配均明确使用本机单核CPU。基础MASKCO/D来自dev11已注册GPU记录；运行硬件、批次和负载不同，不据此声明显著优胜。D比基础低2.547511856 U的原负结果保持。六个神经方法目前均低于本轮ALNS，CaDA出现100辆单客路线，不以“可行”包装为训练收敛。

## 模型、数据和时钟

- 冻结池为56源例中47例：C1=5、C2=4、R=23、RC=15。原9例不可行证据不变。第0折只训练R+RC的38例、验证c205/c206/c207/c208，C1五例测试关闭。没有生成、裁剪或变换客户实例。
- 固定100客户、20吨、K≤100、Product1/80%、P=5/3 U/kg和名义货值。唯一奖励与接纳目标为总品质交付价值减距离与制冷费用；等价损失=满值货值−净效益，改善率只使用该正分母。
- 每次append对整条候选路线重算：容量、所有客户时窗、独立择时出库、连续等待、卸货完成品质和闭合返仓。没有复制参考服务时刻，也没有只检查新客户。
- 同一ProfitTask.initial在线共同初解；每方法/每例新task与缓存。60秒包括初始化、特征、网络/数据传输、构造/原生改进/信息素更新和接纳前独立审计。仅审计在截止前完成的incumbent进入1/10/60秒结果。
- 加载与warmup只使用train实例，单独披露。closing audit、搜索超时和晚到候选另报。路线JSON序列化不纳入求解时钟，整体进程墙钟见complete_epoch_process_status.json；CPU显式运行，不伪称CUDA实验。
- 独立重放1310个有效历史incumbent（含本轮首轮和完整轮），核对时刻单调、截止、各项财务分项与最终路线。72项冻结文件SHA不变。

## 训练和方法身份

先完成32步流水线首轮，随后固定所有六方法完整遍历38个train原实例一轮，seed=1000、128维作者主体配置（DeepACO保留作者32维GNN）、Adam lr=1e-4、weight_decay=1e-6、clip=1、四个真实原实例采样起点/蚂蚁。不在首轮和完整轮之间按验证成绩挑选；两轮均保留，第二轮按新配置计费。

| 神经方法 | 参数量 | 非零梯度步/38 | 最终轮训练 s | 检查点重载 |
|---|---:|---:|---:|---|
| AttentionModel | 693,504 | 38/38 | 48.663 | 权重逐元素一致，优化器已重载 |
| POMO | 1,254,912 | 38/38 | 31.562 | 权重逐元素一致，优化器已重载 |
| CaDA | 3,422,640 | 1/38 | 44.857 | 权重逐元素一致，优化器已重载 |
| DeepACO | 67,174 | 38/38 | 34.969 | 权重逐元素一致，优化器已重载 |
| RouteFinder | 1,290,752 | 37/38 | 45.818 | 权重逐元素一致，优化器已重载 |
| CaR | 1,639,648 | 38/38 | 43.247 | 权重逐元素一致，优化器已重载 |

- AttentionModel：直接调用作者CVRP AttentionModel三层encoder、glimpse/pointer decoder，保留greedy rollout baseline；扩展层提供冻结时窗/服务/动力学/阈值特征与当前部分路线货龄/品质状态。
- POMO：作者2021 NEW_py_ver/CVRP/POMO六层模型，四个不同真实首客户，多起点组内均值baseline。明确不是2020原论文逐字节训练复现。
- RouteFinder：调用固定作者RouteFinderPolicy及其encoder，RL4CO原生decoder；业务状态、全约束动作掩码和净效益奖励由扩展环境提供。
- CaDA：调用作者100客户双注意力、稀疏/全局分支和decoder；原五项prompt经包装层增加动力学和品质阈值。38步中仅1步非零梯度，退化为100辆单客路线。该退化属于真实负结果，不作收敛或有效学习结论。
- DeepACO：调用作者cvrp/Net及ACO.update_pheronome，保留12层GNN、四蚁和信息素循环；蚂蚁按完整路线约束构造，训练用净效益，信息素采用其正等价损失成本。没有把通用ALNS搜索换名。
- CaR：调用作者SINGLEModel共享encoder、构造decoder、原rm_n_insert decoder和原链接表转移；构造REINFORCE与train-only的128个候选移位净效益教师联合更新，改进头参数实际更新。改进候选在接纳前按全部硬约束审计，无效动作逐条留痕。原rm_n_insert实现的log-likelihood对第二动作使用stopped掩码，本次保留作者行为，没有声称逐字节论文训练复现。
- 所有六方法从零训练，不把作者CVRP预训练称为冷链权重。随包38份权重及SNAPSHOT_PROVENANCE仍在原位，本轮未使用。README外链权重/外部HF资产没有假称已经获取；没有混入上游原任务数据。

## OR-Tools / PyVRP为何没有升级资格

现用OR-Tools RoutingModel距离回调和PyVRP公开Model接口的原生目标是弧成本/固定费用/维度罚项；本模型的品质货值损失同时依赖每个客户需求、整条路线共同出库时刻及连续等待，出库贡献还与本车装载客户集合耦合。当前适配没有把这一整条路线函数加入原生邻域代价与增量评价，也没有在原生搜索内实现全客户卸货品质约束。仅事后重评分不能构成同目标适配。这里不是宣称数学上绝对不能另写扩展求解器，而是明确现有接口实现尚不具备资格。

PyVRP活动源码固定0.14.0 commit，但实际历史控制使用0.11.3发行包，不能称为固定源码commit的二进制复现。原Python3.10.19无法安装0.14.0的失败与add_location接口失败完整保留。OR-Tools同样明确发行包与源commit身份，均没有以无效路线的数值填0。

## 隔离、资源与失败

服务器现场探测：Python3.10.19、Torch2.6.0+cpu、PyVRP0.11.3；96核均有明显活动，dev13–dev16在运行，因此未在服务器启动新实验或停止任何任务。resource_probe.json保存原现场信息。本机采用逐方法venv写入层，底层clean_env只读继承（Python3.12.3、Torch2.9.0+cpu）；八份dependency_locks保存完整版本。没有修改共享服务器或基础环境。

本机不使用tmux，逐任务无窗口独立进程、独立输出和日志，CPU亲和性/线程=1、最终验证每进程400秒硬上限；六项同时运行前检查空闲核与内存，分配见local_validation_resource_probe.json。服务器长任务未启动，故没有新tmux占用。

AttentionModel初次维度错误、CaR缺参数/未reset错误分别保留在failure.json。ALNS/VNS初次base-python环境ensurepip及numpy缺失失败保留原目录，另建clean_env只读继承环境运行。原始控制、安装失败、32步负结果以及CaR旧改进头未有效学习的训练轮次均未覆盖。成功训练累计成本在training.completed_training_runs；早期失败耗时未完整测量，未填造数字。

预算按最新v2台账和validation_configuration_charge合并：原ALNS/VNS的历史3+旧基准1=4，不能再将两个总数相加；本机新60秒配置再各加1=5。基础12/12只回放、D10/12；五个神经方法各2/12，CaR1/12。ALNS/VNS本机预算receipt是在进程启动后、首例结果前写入，该时序如实披露。未新增外层test访问或正式种子。

## 实际路径与复核命令

- comparison_v2.json：48项当前逐例记录（32项新同目标、8项历史神经参照、8项无效距控），20项首轮神经负结果，训练/源pin/依赖/失败/预算/排程。
- 各方法/train_full38：真实checkpoint.pt、identity.json、training_history.json、training_complete.json和source_at_run原字节快照。
- 各方法/validation_full38：四例原路线、逐车出库/返仓、逐客连续排程、财务、anytime、候选失败/晚到记录。
- 各方法/validation_full38_command.json及train_full38/identity.json：实际推理和训练argv，不是建议命令。旧命令对应已经存在的只写一次目录，复跑须新目录并复核预算。
- CC_Compare/checkpoints/ten_methods_20261021/CHECKPOINT_MANIFEST.json：真实检查点路径和SHA引用。
- historical_checkpoint_identity_audit.json与REFERENCE_MANIFEST.json：基础MASKCO/D的1440步原权重、优化器及参数量核验；原大文件从服务器只读取回reference_checkpoints，不覆盖原目录。
- workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx：9页新版本，保留v1文件和其五个未改历史页；新增逐例/训练资格/失败预算三页。

```powershell
python -B CC_Compare/scripts/verify_layout.py
CC_Compare/results/ten_methods_20261021/run01/envs/AttentionModel/Scripts/python.exe -B C-VRP_Cold-chainVehicleRoutingProblem/scripts/tests/test_ten_method_environment.py
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/audit_ten_methods.py
```

### 六方法实际训练/推理命令

**AttentionModel**

```text
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\AttentionModel\\Scripts\\python.exe", "-B", "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py", "train", "--method", "AttentionModel", "--out", "CC_Compare/results/ten_methods_20261021/run01/AttentionModel/train_full38", "--device", "cpu", "--cpu", "0", "--steps", "38", "--starts", "4", "--fold", "0", "--seed", "1000"]
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\AttentionModel\\Scripts\\python.exe", "-B", "D:\\PyCharm_\\MASKCO-Main\\C-VRP_Cold-chainVehicleRoutingProblem\\scripts\\comparison_methods\\run_construct.py", "validation", "--method", "AttentionModel", "--out", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\AttentionModel\\validation_full38", "--checkpoint", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\AttentionModel\\train_full38\\checkpoint.pt", "--budget-receipt", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\budget\\AttentionModel_full38.json", "--device", "cpu", "--cpu", "7", "--seconds", "60", "--starts", "4", "--fold", "0", "--seed", "1000"]
```

**POMO**

```text
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\POMO\\Scripts\\python.exe", "-B", "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py", "train", "--method", "POMO", "--out", "CC_Compare/results/ten_methods_20261021/run01/POMO/train_full38", "--device", "cpu", "--cpu", "1", "--steps", "38", "--starts", "4", "--fold", "0", "--seed", "1000"]
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\POMO\\Scripts\\python.exe", "-B", "D:\\PyCharm_\\MASKCO-Main\\C-VRP_Cold-chainVehicleRoutingProblem\\scripts\\comparison_methods\\run_construct.py", "validation", "--method", "POMO", "--out", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\POMO\\validation_full38", "--checkpoint", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\POMO\\train_full38\\checkpoint.pt", "--budget-receipt", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\budget\\POMO_full38.json", "--device", "cpu", "--cpu", "6", "--seconds", "60", "--starts", "4", "--fold", "0", "--seed", "1000"]
```

**CaDA**

```text
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\CaDA\\Scripts\\python.exe", "-B", "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py", "train", "--method", "CaDA", "--out", "CC_Compare/results/ten_methods_20261021/run01/CaDA/train_full38", "--device", "cpu", "--cpu", "5", "--steps", "38", "--starts", "4", "--fold", "0", "--seed", "1000"]
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\CaDA\\Scripts\\python.exe", "-B", "D:\\PyCharm_\\MASKCO-Main\\C-VRP_Cold-chainVehicleRoutingProblem\\scripts\\comparison_methods\\run_construct.py", "validation", "--method", "CaDA", "--out", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\CaDA\\validation_full38", "--checkpoint", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\CaDA\\train_full38\\checkpoint.pt", "--budget-receipt", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\budget\\CaDA_full38.json", "--device", "cpu", "--cpu", "3", "--seconds", "60", "--starts", "4", "--fold", "0", "--seed", "1000"]
```

**DeepACO**

```text
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\DeepACO\\Scripts\\python.exe", "-B", "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py", "train", "--method", "DeepACO", "--out", "CC_Compare/results/ten_methods_20261021/run01/DeepACO/train_full38", "--device", "cpu", "--cpu", "4", "--steps", "38", "--starts", "4", "--fold", "0", "--seed", "1000"]
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\DeepACO\\Scripts\\python.exe", "-B", "D:\\PyCharm_\\MASKCO-Main\\C-VRP_Cold-chainVehicleRoutingProblem\\scripts\\comparison_methods\\run_construct.py", "validation", "--method", "DeepACO", "--out", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\DeepACO\\validation_full38", "--checkpoint", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\DeepACO\\train_full38\\checkpoint.pt", "--budget-receipt", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\budget\\DeepACO_full38.json", "--device", "cpu", "--cpu", "5", "--seconds", "60", "--starts", "4", "--fold", "0", "--seed", "1000"]
```

**RouteFinder**

```text
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\RouteFinder\\Scripts\\python.exe", "-B", "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py", "train", "--method", "RouteFinder", "--out", "CC_Compare/results/ten_methods_20261021/run01/RouteFinder/train_full38", "--device", "cpu", "--cpu", "3", "--steps", "38", "--starts", "4", "--fold", "0", "--seed", "1000"]
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\RouteFinder\\Scripts\\python.exe", "-B", "D:\\PyCharm_\\MASKCO-Main\\C-VRP_Cold-chainVehicleRoutingProblem\\scripts\\comparison_methods\\run_construct.py", "validation", "--method", "RouteFinder", "--out", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\RouteFinder\\validation_full38", "--checkpoint", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\RouteFinder\\train_full38\\checkpoint.pt", "--budget-receipt", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\budget\\RouteFinder_full38.json", "--device", "cpu", "--cpu", "4", "--seconds", "60", "--starts", "4", "--fold", "0", "--seed", "1000"]
```

**CaR**

```text
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\CaR\\Scripts\\python.exe", "-B", "C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py", "train", "--method", "CaR", "--out", "CC_Compare/results/ten_methods_20261021/run01/CaR/train_full38", "--device", "cpu", "--cpu", "2", "--steps", "38", "--starts", "4", "--fold", "0", "--seed", "1000"]
["D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\envs\\CaR\\Scripts\\python.exe", "-B", "D:\\PyCharm_\\MASKCO-Main\\C-VRP_Cold-chainVehicleRoutingProblem\\scripts\\comparison_methods\\run_construct.py", "validation", "--method", "CaR", "--out", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\CaR\\validation_full38", "--checkpoint", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\CaR\\train_full38\\checkpoint.pt", "--budget-receipt", "D:\\PyCharm_\\MASKCO-Main\\CC_Compare\\results\\ten_methods_20261021\\run01\\budget\\CaR_full38.json", "--device", "cpu", "--cpu", "1", "--seconds", "60", "--starts", "4", "--fold", "0", "--seed", "1000"]
```

重载验收另见各方法/checkpoint_restoration_audit.json：以两个不同随机初始化的新对象重载，完整state、Adam矩、encoder输出、decoder概率与train整例路线均一致。CaDA单起点审计形状错误在checkpoint_audit_first_failure.json保留，实际实验采用四起点。求解结束后仅加固了未来receipt对检查点/后端/起点数/时限/源码的绑定；实验当次源码快照与回溯receipt核验见post_run_guard_hardening.json，未新增验证访问。

Excel通过Artifact工具重算、公式缓存数值核验及版面检查；没有打开Microsoft Excel原生应用另行重算。

## 尚未完成的正式复现环节

一轮训练没有证明收敛，CaDA已经显露退化；四折/十正式种子、验证内最终选参、每折独立检查点及方法/消融/依赖SHA正式锁定均尚未完成。正式测试保持关闭，原三项主比较与Holm校正范围未改。本轮没有自动提交、推送或改写历史。
