# GPU1 RouteFinder A/B配对诊断

结论：**未通过**。以现有六项合格开发基准收口，不追加原样长训。

两支均由同一CPU检查点cursor4685迁移到GPU warm-start，保留模型、Adam超参数与原11400任务顺序。两支CUDA种子1000，四起点、强制首动作排除、六条件和业务目标不变。A保留encoding_unit_rms；B仅增加合法输出logits中心化及除以中心化RMS加1e-8。GPU内部恢复要求精确，CPU/GPU不作位级一致声明。

## 设备与CUDA实证

服务器172.18.138.236，物理GPU1：RTX5090，UUID `GPU-2e4908ce-34eb-30fe-81e0-225de72fe8f2`；CUDA_VISIBLE_DEVICES=1，程序内cuda:0。共享CPU5单线程、共享GPU，不要求独占，不停止其他作业。实际CUDA环境独立venv，只读复用Torch2.9.1+cu130及RF依赖。原CPU环境未修改。

真实原100客户任务：{'case': 'r111', 'condition': {'profile': 'main_Product1', 'minimum_quality': 0.8, 'value_multiplier': 1}}。同步完整更新7.721069秒，Adam step 0.196255秒；优势绝对均值0.438223，裁剪前策略梯度282.492676，参数、已有梯度、Adam矩均确认在CUDA。探测后模型/Adam/CPU及CUDA RNG恢复通过，1次探测更新丢弃，不计正式cursor。
本任务66256个GPU掩码位与原CPU严格掩码一致；复用原float64 GPU批量掩码，未重复历史全量掩码审计。实际选中前缀及完整方案仍由原严格评价器检查。实测Torch allocator峰值114.55 MiB、reserved 116.00 MiB；正式准入按两倍实测reserved加512 MiB且至少1 GiB登记。

适配上限20分钟，自预登记起至CUDA验收文件实际完成489.677秒；其中真实更新与恢复验收内部计时17.208秒，其余包含准备、导入和接口修复。A/B各最多7200秒，总截止2026-10-23T11:54:34Z，等待计入总上限。共享负载时序见gpu_load.jsonl。原run08资源不足未启动的记录保持不变。

共享负载采样181次，约每30秒记录；最小空闲显存25379 MiB，GPU总利用率快照均值33.690608%、最大68%。这些是整卡共享负载，不能归为本RF任务独占利用率。

## 实际训练与恢复

|分支|实际cursor|GPU正式新增|进程总秒数|同步更新均值秒|CPU route均值秒|严格整解评价均值秒|Adam step均值秒|恢复|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|A|5244|559|3007.702115|4.241638|0.023763|0.006995|0.006619|True|
|B|5244|559|2829.843327|4.082834|0.028939|0.006151|0.006690|True|

进程总时间按启动UTC至退出记录文件时间，包含导入、恢复、面板、训练与保存；内部训练循环elapsed另存delivery_data.json。CPU route计时包括缓存命中和prefix/dynamics调用；严格整解评价可能包含route调用，两者不能相加为独立CPU占比。同步总时间包含GPU执行、host调度与等待，不能把其剩余项全部称为GPU kernel时间。同步更新时间采用CUDA完成后读时，不把异步提交当完成。
CPU严格评价与route计时均远小于同步更新总时间；主要剩余开销位于四起点逐动作rollout、网络反向和host/device交互区间。本轮没有单独测CUDA kernel事件，不能据整卡共享利用率或上述差额认定GPU算力已饱和。

父timeout.pt SHA：`087c33e9af7f177721f48dbe5539a633d0b80e0ceeb84ff94a32cae38b57aebf`。检查点模型/Adam按CPU可移植副本落盘，训练实际设备由CUDA实证确认。

- A：[A/epoch23.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/remote/outputs/A/epoch23.pt>)，实际cursor 5244，SHA `f6bf8df37c9c750039fb252074b5dc52ad1bf6e2ede2c0cce251d04e7182c2b0`。
- B：[B/epoch23.pt](<D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run09_rf_gpu1_paired/remote/outputs/B/epoch23.pt>)，实际cursor 5244，SHA `2e4d2e3bab5122139536e76a6011ade2f3291146ebc0f0277a27171647884b5c`。

## 第22/23轮六条件门槛

|分支|轮次|动力学|品质|任务数|非零策略梯度|零优势比例|encoder活跃|decoder活跃|
|---|---:|---|---:|---:|---:|---:|---:|---:|
|A|22|fast_Product2|0.8|38|38|0.0|38|38|
|A|22|main_Product1|0.8|38|38|0.0|38|38|
|A|22|slow_Product3|0.8|38|38|0.0|38|38|
|A|22|fast_Product2|0.85|38|38|0.0|38|38|
|A|22|main_Product1|0.85|38|38|0.0|38|38|
|A|22|slow_Product3|0.85|38|38|0.0|38|38|
|A|23|fast_Product2|0.8|38|38|0.0|38|38|
|A|23|main_Product1|0.8|38|38|0.0|38|38|
|A|23|slow_Product3|0.8|38|38|0.0|38|38|
|A|23|fast_Product2|0.85|38|38|0.0|38|38|
|A|23|main_Product1|0.85|38|38|0.0|38|38|
|A|23|slow_Product3|0.85|38|38|0.0|38|38|
|B|22|fast_Product2|0.8|38|38|0.0|38|38|
|B|22|main_Product1|0.8|38|38|0.0|38|38|
|B|22|slow_Product3|0.8|38|38|0.0|38|38|
|B|22|fast_Product2|0.85|38|38|0.0|38|38|
|B|22|main_Product1|0.85|38|38|0.0|38|38|
|B|22|slow_Product3|0.85|38|38|0.0|38|38|
|B|23|fast_Product2|0.8|38|38|0.0|38|38|
|B|23|main_Product1|0.8|38|38|0.0|38|38|
|B|23|slow_Product3|0.8|38|38|0.0|38|38|
|B|23|fast_Product2|0.85|38|38|0.0|38|38|
|B|23|main_Product1|0.85|38|38|0.0|38|38|
|B|23|slow_Product3|0.85|38|38|0.0|38|38|

原每条件38任务、非零梯度至少2批、零优势不超过90%、存在的原生参数组活跃及真实下一步恢复门槛保持。补完第21轮部分任务不代替完整轮次。

## 固定train面板

r101/r201/rc101/rc201，各六条件；73001/73002/73003，每次四起点。先在每case-condition内平均三个种子，再24项等权；面板前后恢复模型、模式、CPU与CUDA RNG。模型解与共同初解分别记录，不采用初解回退替换模型收益。

|分支|时点|净效益 U|品质折损 U|距离费用 U|制冷费用 U|车辆|模型减初解 U|有效多选择熵|返仓概率|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|A|before|232691.105016|9916.575330|19755.398207|2803.588114|94.277778|-2361.293454|0.629878|0.933244|
|A|after|232899.265257|11109.051007|18485.718453|2672.631949|83.187500|-2153.133213|0.427743|0.799598|
|B|before|231537.175418|13859.536511|17163.646828|2606.307910|65.506944|-3515.223053|2.126661|0.532748|
|B|after|229520.185773|18251.926571|14874.907860|2519.646463|43.166667|-5532.212698|2.368282|0.173663|

|差额|净效益 U|品质折损 U|距离费用 U|制冷费用 U|
|---|---:|---:|---:|---:|
|Bstart_minus_Astart|-1153.929598|3942.961181|-2591.751379|-197.280204|
|Aend_minus_Astart|208.160241|1192.475677|-1269.679753|-130.956165|
|Bend_minus_Bstart|-2016.989645|4392.390060|-2288.738968|-86.661447|
|Bend_minus_Aend|-3379.079484|7142.875564|-3610.810593|-152.985486|

逐24项、六条件及main80汇总见paired_results.json、delivery_data.json与Excel v8，逐种子四起点原始路线保留于remote/outputs。放行门槛：{"B_epoch22": true, "B_epoch23": true, "both_endpoints_complete": true, "Bend_above_Aend": false, "Bend_above_Bstart": false}
同case-condition、种子和起点匹配的有向方案变化（忽略车辆排列、保留客户访问方向）：[{"comparison": "Bstart_minus_Astart", "changed": 288, "total": 288, "vehicle_order_ignored": true, "directed_customer_order_preserved": true}, {"comparison": "Aend_minus_Astart", "changed": 288, "total": 288, "vehicle_order_ignored": true, "directed_customer_order_preserved": true}, {"comparison": "Bend_minus_Bstart", "changed": 288, "total": 288, "vehicle_order_ignored": true, "directed_customer_order_preserved": true}, {"comparison": "Bend_minus_Aend", "changed": 288, "total": 288, "vehicle_order_ignored": true, "directed_customer_order_preserved": true}]

本轮新增完整方案由原独立严格评价器重放5924份，全部通过后才形成此汇总。重放次数不是独立实例数。无新增validation，正式测试关闭。

## 配对结果解释

B后续训练中，平均车辆由65.51降至43.17、合法返仓概率由0.532748降至0.173663；有效多选择熵由2.126661升至2.368282。对应品质折损增加4392.39 U，距离费用变化-2288.74 U、制冷费用变化-86.66 U，合计净效益变化-2016.99 U。输出归一化保持了学习梯度和方案差异，但本面板中减少返仓、合并路线带来的成本节省不足以补偿品质损失，不能据梯度活跃或熵提高判定收益改善。

## 命令、版本与失败记录

实际启动记录（已完成的单次运行）：

```bash
CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 5 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run09_rf_gpu1_paired/env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run09_rf_gpu1_paired/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/routefinder_cuda_run09_r2.py --parent /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada/recovery_r2/outputs/RouteFinder/timeout.pt --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run09_rf_gpu1_paired/outputs/A --branch A --cpu 5 --absolute-deadline 2026-10-23T09:46:20.211394+00:00
CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 5 /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run09_rf_gpu1_paired/env/bin/python -B /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run09_rf_gpu1_paired/workspace/C-VRP_Cold-chainVehicleRoutingProblem/tools/routefinder_cuda_run09_r2.py --parent /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada/recovery_r2/outputs/RouteFinder/timeout.pt --out /home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run09_rf_gpu1_paired/outputs/B --branch B --cpu 5 --absolute-deadline 2026-10-23T10:36:28.154001+00:00
```

实际命令和共享资源分别在remote/A_started.json、remote/B_started.json。实际执行扩展源码保留source/routefinder_cuda_run09_r2.py与source/paired_routefinder_run08.py，GPU掩码复用comparison_methods_gpu_v3原版本。RouteFinder作者版本为ai4co/routefinder commit cc3ab078650e8db62c0562a60f421defe38d5ae3，作者源码只读。
相对作者实现，保留原生RouteFinder网络，但使用本项目冷链business残差特征、冻结完整硬掩码与净效益策略梯度环境；A继承既有编码RMS，B只额外归一化合法输出。训练为原38实例六条件四起点，不是作者原数据分布和完整训练流程。CUDA迁移使用Torch2.9.1、关闭TF32、确定性math SDPA，两支一致。

原始identity和检查点保留CPU父身份字段；其中cpu_gradient_only及旧torch/dependencies是继承的旧元数据，不代表本轮执行设备。effective_training_identities.json单列这些继承字段并记录实际CUDA设备/依赖，实际执行由同步更新与CUDA参数/梯度/Adam矩实证确认。未改写原始检查点或失败记录。

第一适配入口在真实训练前因任务实例route计时接口退出，保留adaptation.log及退出码；在同一20分钟额度内修复，adaptation_r2完成真实CUDA更新和恢复。UUID两种显示格式已按相同UUID核对，未改变设备。正式A/B各单次启动，未自动重启。

## 后续边界

当前可用开发基准为ALNS、VNS、AttentionModel、POMO、DeepACO、CaR六项；RF尚未形成合格开发验证基准，CaDA当前分支训练验收未通过且停止追加。OR-Tools/PyVRP仍为距离代理控制，不进入主净效益排名。十项formal_comparison_qualified均保持false。

当前六项开发基准保留；RF本轮不追加长训或验证。CaDA停止追加，不处理MASKCO/repeat。

统一开发重复求解仅为拟议矩阵：6方法、c205—c208、main_Product1、品质80%、名义货值、搜索种子1000/1001/1002，共72单元，每例同硬件单CPU核60秒，在线预算4320秒。现行冻结验证种子为1000，1001/1002仍须另行授权；搜索重复不等于独立训练重复。proposed_development_matrix.json已只读核对当前总账，未预约、未执行；每方法保守最多新增3个真实配置，原额度不重置。

Excel v8保留v7与历史页，新增GPU配对、固定面板、六条件及CUDA开销页，实际预览见visual_review.json。训练诊断不构成泛化、收敛或正式比较结论。
