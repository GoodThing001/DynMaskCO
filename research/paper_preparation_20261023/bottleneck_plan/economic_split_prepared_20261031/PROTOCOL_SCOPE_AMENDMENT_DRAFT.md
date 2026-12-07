# 经济Split专项范围修订单草案

**PREPARED_NOT_AUTHORIZED；原协议、访问策略与历史预算未修改。** 以下A/B及门槛均需新的一次明确授权，旧活动授权不转用。

## 固定处理及身份

基线为[METHOD_FINAL](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/main_model_locked_handoff_20261024/METHOD_FINAL.json)的maskco_base/compiled/highest/1440、remove10/top8/fallback=False/精确regret2/singleton/严格改善与独立审计。主条件main_Product1、品质80%、名义货值，原100客户、20吨、K≤100。仅增加B接受并保存后前8个事件的一次经济Split。

S_H是唯一候选；S_C/S_D为机制对照，不是候选池。没有V2、次数扫描、容量档案、SA/shake、客户交换、二次学习或教师标签。Split不递归触发、不消耗B移除RNG、不增加主干前向。所有臂在同一服务器、同CPU单核/单数值线程制度下运行；共享GPU负载身份逐单元保留。

## A：完整fold0/train开发

来源为[冻结几何folds](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json)的fold0.train，与f0三个终点训练来源元数据一致。38实例是R的23个窗口和RC的15个窗口：

- R：r101—r112、r201—r211。
- RC：rc101—rc108、rc201—rc204、rc206—rc208；冻结排除的rc205不补入。

仅用预定f0_r0/根2000/1440，不按成绩选择其他检查点。两个搜索种子7200/7201；B/S_C/S_D/S_H/ALNS各76项，共380项。按原fold0.train顺序，实例内种子升序组成区组；五臂从固定序列按block%5循环移位，完整执行顺序已经逐行写入[开发矩阵](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/development_matrix_DISABLED.csv)。

先按实例相同搜索种子配对、平均两个搜索种子，再按几何内实例/窗口等权，最后R和RC两组各占1/2。r101/r201/rc101/rc201仅是全池成员，不能单独触发通过。

A继续条件（完整矩阵/审计/费用前提下全部满足）：S_H−B几何宏均值≥25U；R与RC每组平均S_H−B均>0；S_H−S_D几何宏均值>0。S_H−S_C及S_H−ALNS完整报告，不用于换版。完整未过停止固定配方，不打开B。

## B：一次条件性完整历史基准复核

必须同时满足A通过和本修订单的B范围已明确获批；不能依靠repeat03旧的一次性授权开启。**B沿用repeat03实际validation映射，不读取任何fold.test角色，不重命名outer-test为train。**

|复核折/实际role|实例/几何|神经臂检查点|对应训练根|
|---|---|---|---|
|fold0 / validation|c205—c208，C2，4例|f0_r0/r1/r2|2000/2010/2020|
|fold1 / validation|r101—r112、r201—r211，R，23例|f1_r0/r1/r2|2100/2110/2120|
|fold2 / validation|rc101—rc108、rc201—rc204、rc206—rc208，RC，15例|f2_r0/r1/r2|2200/2210/2220|
|fold3 / validation|c105—c109，C1，5例|f3_r0/r1/r2|2300/2310/2320|

来源为[repeat03完整结果](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/RESULTS.md)、[checkpoint_catalog](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/checkpoint_catalog.json)和每份checkpoint.json的training_tasks。各评价几何不在对应模型的train来源内，但四组整体已被历史多批开发访问，不构成未见几何确认。

每例搜索7300/7301/7302，三个神经臂B/S_D/S_H各用对应折三份1440训练重复终点：47×3×3×3=1269项。ALNS每例每搜索种子只运行一次：141项。总1410项；S_C不进入B，不能按A结果换成S_C或S_D申报候选。

固定区组身份序列为B_r0/S_D_r0/S_H_r0/B_r1/S_D_r1/S_H_r1/B_r2/S_D_r2/S_H_r2/ALNS，按(block+5)%10循环移位。区组按fold0→3、各fold.validation原顺序、种子升序排列，完整顺序和实际远端检查点路径见[复核矩阵](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/historical_review_matrix_DISABLED.csv)。所有行enabled=False，不是任务登记。

B主要聚合：同一实例/训练重复先平均三搜索种子的配对差，平均三训练重复，再在几何内平均窗口实例，最后四几何等权。三个训练重复各自的宏差另报；ALNS记录不复制成三次运行或独立观测。窗口、种子、检查点都不增加独立几何数量。

B最终候选条件（全部待审批、全部满足）：

1. S_H−B和S_H−ALNS四几何宏均值均≥25U。
2. 对上述每个对照，至少3/4几何平均差>1e−7，最差几何均值均≥−25U。
3. 三个训练重复各自四几何宏平均S_H−B均>0。
4. S_H−S_D四几何宏均值>0，才支持该已声明热图串联机制的额外收益。
5. 全部矩阵、预算内端点、硬约束、独立审计及累计分账闭合。

完整未过判STOP_ECONOMIC_SPLIT_RULE（本新草案标签，当前未启用），不补种子、版本、时长或实例。只有S_D/S_C有效或S_H对B有效而对ALNS不达门槛时，如实报告，不改变唯一候选规则。业务通过也只形成开发候选，不能宣称优于全部冻结方法或正式泛化。

## 计时与共享约束

每单元60秒共同在线边界包括初始化、特征/传输/前向、B修复、Split排序/弧评价/DP、完整状态评价、接受前独立审计及在线记录。75秒外层只保留有界退出/收尾，不提高60秒端点。加载/JIT只在合法train上下文单列，GPU同步后开始在线钟。

保留1/10/30/60秒已审计端点及品质损失、距离费、制冷费、车辆数、分支/边界改变、Split非劣性、B与Split收益/接受数量、吞吐和耗时。超时未完成Split不产生有效改进，缺失不填0。

六冻结方法中的ALNS仅作为本批既有完整目标参照，仍需本新矩阵授权；其余五法不修改、不运行、不进行统一排名。原正式101—110、outer-test、CPU资格、108项及所有旧STOP维持关闭/停止身份。DATA_ADMISSION_NOT_MET原结论不变。
