# 基础MASKCO适配完整机制核对 v1

本轮仅静态核对，不执行路由搜索、训练或验证。m1维持STOP；这里的解释不能改写m1、v0—v3或冻结结论。

## 原论文与发布代码身份

[Chen、Li、Yan，ICLR2026论文](https://proceedings.iclr.cc/paper_files/paper/2026/file/d85816bf41e54d9b0847e02249f4fcc6-Paper-Conference.pdf)已取得正式会议全文，重点核对§4.1—4.3、Alg.1、附录E表11/13/16与F.1。论文通式为BCE；发布CVRP分支实际采用客户行softmax损失。纸面均匀比例后固定大小子集与代码的条件Bernoulli也不完全相同。Alg.1更新当前解并单独保留最好解；该差异同时有发布源码支持。表11的CVRP宽度512，表13的CVRP100为K=2、p=.3，表16标签来自HGS；主设置使用容量惩罚，附录另报严格可行空间。**这些原文数字与算法属性不应当作当前适配的参数或结果。**

作者公开commit：`29dc1cc29992f76f0864b376ba79f7d537dd09a5`。下载原件与SHA在results/static_delivery/method_identity_design_20261021/sources/receipt.json。全作者ZIP中本地共有93个文件，87个相同；差异文件：common/array_view.py, decoding/cvrp.py, decoding/mis.py, decoding/tsp.py, models/TSPModel.py, modules/MultiHeadAttention.py。本地来源快照仍按本轮前SHA只读保护，但不能称作者原字节完全一致。未在作者ZIP发现LICENSE/COPYING文件，本轮不据此推定额外许可；仅核验公开来源，不发布其源码副本。

## 逐项对照

|环节|分类|已核验实现与差异|源码证据|
|---|---|---|---|
|骨干与条件上下文|原机制已保留|保留作者CVRPModel的encode→带timestep和邻接偏置decode、对称内积头。层数16/6；“完整”仅指扩展的非smoke层数，不等于原论文全部配置。|[MASKCO_code/models/CVRPModel.py:48](../../../MASKCO_code/models/CVRPModel.py#L48)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py:49](../../scripts/static_profit/profit_neural.py#L49)|
|宽度/归一化/计算实现|工程简化|当前256维、qk_norm默认False、FP32 portable_attention；作者CVRP100脚本选512维/qk_norm/Muon。改变并非冷链必需，不能称原作者同配方。|[MASKCO_code/cvrp_scripts/train/cvrp100.sh:5](../../../MASKCO_code/cvrp_scripts/train/cvrp100.sh:5)；[MASKCO_code/models/CVRPModel.py:25](../../../MASKCO_code/models/CVRPModel.py#L25)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py:24](../../scripts/static_profit/profit_neural.py#L24)|
|训练标签身份|冷链任务必要适配|由当前净效益教师替代距离CVRP参考路线；现用VNS短预算后ALNS单调提升，未证明最优。沿用给定参考路线重建，不是无监督真实利润标签。具体短预算是开发选择。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/teacher_upgrade.py:46](../../scripts/static_profit/teacher_upgrade.py#L46)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/training_data.py:17](../../scripts/static_profit/training_data.py#L17)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run.py:181](../../scripts/static_profit/run.py#L181)|
|客户行损失|原机制已保留|CVRP作者代码使用对称邻接的log-softmax损失、忽略仓库行；当前对每行目标归一化、客户行平均CE。一般节点度2时等价；单客户往返多重边归一化需注意。不可把论文通式BCE直接当成发布CVRP代码。|[MASKCO_code/training/train_cvrp.py:65](../../../MASKCO_code/training/train_cvrp.py#L65)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py:96](../../scripts/static_profit/profit_neural.py#L96)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:165](../../scripts/static_profit/profit_core.py#L165)|
|训练掩码分布|工程简化|作者数据加载器先均匀采t，训练器按t独立Bernoulli保留路线序列位置对应的边。当前每步固定删20个客户及所有相邻原边；不是作者的全范围边掩码。|[MASKCO_code/data/CVRPDataloader.py:74](../../../MASKCO_code/data/CVRPDataloader.py#L74)；[MASKCO_code/training/train_cvrp.py:53](../../../MASKCO_code/training/train_cvrp.py#L53)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/run.py:157](../../scripts/static_profit/run.py#L157)|
|timestep含义|原机制已保留|当前传入实际保留客户边计数比例，而不是训练步号；作者也从当前邻接完成度估计t。保留了完成度条件，但训练/推理分布不相同。|[MASKCO_code/decoding/cvrp.py:103](../../../MASKCO_code/decoding/cvrp.py#L103)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:169](../../scripts/static_profit/profit_core.py#L169)|
|物理/经济输入|冷链任务必要适配|原3通道坐标/需求扩为16通道，基础版启用前11通道并含窗口、品质/价格/制冷条件和可见标志。F新增上下文未启用，D保持候选；派生输入不含隐藏教师服务时刻。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:118](../../scripts/static_profit/profit_core.py#L118)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:133](../../scripts/static_profit/profit_core.py#L133)|
|训练规模/优化/增强|工程简化|当前fold0为38原例×6条件=228教师样本，1440单样本更新约6.316遍历；固定AdamW1e-4、clip1，无作者坐标增强/大batch/Muon日程。不能按更新次数称与作者训练量相当。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py:86](../../scripts/static_profit/profit_neural.py#L86)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/training_data.py:8](../../scripts/static_profit/training_data.py#L8)；[MASKCO_code/cvrp_scripts/train/cvrp100.sh:7](../../../MASKCO_code/cvrp_scripts/train/cvrp100.sh:7)；[MASKCO_code/data/CVRPDataloader.py:60](../../../MASKCO_code/data/CVRPDataloader.py#L60)|
|推理解码/去噪日程|工程简化|基础版每次删10客户，仅一次前向；固定一张热图贯穿10客户遗憾修复。作者发布解码在渐进插边阶段重复前向，K与保留率为独立参数；当前没有多阶段刷新热图或shifted schedule。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py:84](../../scripts/static_profit/timed_search.py#L84)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:108](../../scripts/static_profit/profit_search.py#L108)；[MASKCO_code/decoding/cvrp.py:132](../../../MASKCO_code/decoding/cvrp.py#L132)；[MASKCO_code/decoding/cvrp.py:147](../../../MASKCO_code/decoding/cvrp.py#L147)|
|可见图与修复残余路线|工程简化|输入仅保留原路线两端均未删的边；实际remove_customers压缩路线并桥接删除缺口。两种上下文可不完全一致；这不是教师时刻泄露，但可能影响排序的适用分布。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:158](../../scripts/static_profit/profit_core.py#L158)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:23](../../scripts/static_profit/profit_search.py#L23)|
|路线重建的任务约束|冷链任务必要适配|用完整净效益、容量/窗口/品质/回仓硬约束评价代替距离/容量惩罚；不能照搬原CVRP允许超载的2-opt。具体top8+遗憾2/单客户兜底属于工程设计，并非唯一必要适配。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:104](../../scripts/static_profit/profit_search.py#L104)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:77](../../scripts/static_profit/profit_core.py#L77)；[MASKCO_code/lib/cvrp.hpp:109](../../../MASKCO_code/lib/cvrp.hpp:109)|
|插入排序/候选范围|工程简化|作者按全局边概率排序、结构性插边；当前以logp(a,i)+logp(i,b)−logp(a,b)筛选每客户top8，再按真实目标遗憾2决策，无额外全位置回退。二者不是同一个解码器。|[MASKCO_code/decoding/cvrp.py:108](../../../MASKCO_code/decoding/cvrp.py#L108)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:81](../../scripts/static_profit/profit_search.py#L81)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py:87](../../scripts/static_profit/timed_search.py#L87)|
|搜索当前解接受|工程简化|作者每轮把重建结果写入当前sols，再另存min_costs；当前仅严格改善最好解时同时更新routes/value。由允许工作轨迹转为贪婪单调轨迹，并非冷链硬约束要求。|[MASKCO_code/decoding/cvrp.py:155](../../../MASKCO_code/decoding/cvrp.py#L155)；[MASKCO_code/decoding/cvrp.py:193](../../../MASKCO_code/decoding/cvrp.py#L193)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py:89](../../scripts/static_profit/timed_search.py#L89)|
|初解/最好解|冷链任务必要适配|当前共享在线可行近邻初解、预算内独立审计后保存最好解；作者先神经从空结构构造。共享初解服从冻结比较协议，不应单方更换为多起点。|[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_core.py:100](../../scripts/static_profit/profit_core.py#L100)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py:28](../../scripts/static_profit/timed_search.py#L28)；[MASKCO_code/decoding/cvrp.py:146](../../../MASKCO_code/decoding/cvrp.py#L146)|
|停止/时间预算|冷链任务必要适配|原脚本按cycles/runs和前向预算停止；当前严格60秒与1/10/60秒预算内审计完成incumbent，加载/JIT另报。两者不是相同算力实验。|[MASKCO_code/cvrp_scripts/eval/cvrp100.sh:12](../../../MASKCO_code/cvrp_scripts/eval/cvrp100.sh:12)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/timed_search.py:15](../../scripts/static_profit/timed_search.py#L15)|
|作者数据/参数的完整复现|尚未核验|本轮核验论文与发布源码，没有运行原作者数据/检查点/编译库的逐步数值等价测试；也没有证明启发式冷链教师等同原HGS标签质量。作者主CVRP允许容量松弛，论文另有严格可行设置，不能直接借原表成绩。|[MASKCO_code/decoding/cvrp.py:156](../../../MASKCO_code/decoding/cvrp.py#L156)；[C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_neural.py:40](../../scripts/static_profit/profit_neural.py#L40)|
|本地来源历史|尚未核验|固定作者commit 29dc1cc29992f76f0864b376ba79f7d537dd09a5；93个共有文件87个原字节相同，6处既有兼容差异。其引入时间与原始历史commit尚未核验；本轮只读保存diff，不恢复或改动上游。|results/static_delivery/method_identity_design_20261021/sources/full_author_local_identity.json；sources/local_preexisting_changes.diff|

## 已有证据、解释假设与待验证项

**已有证据**：m1同状态训练热图减打乱平均+771.12U，但完整60秒低于基础17.35U，预登记失败。当前方法保留了masked adjacency条件建模，但没有完整保留作者训练分布、渐进解码与当前工作轨迹；所以此负结果不能推广成“原MaskCO机制在冷链无效”。

**解释假设H1**：只允许改善的工作轨迹可能过早停在局部区域。这是源码差异，尚无单因素因果实验；m1同时改变ALNS移除、SA、修复槽与随机流，不能代替该消融。优先级最高的是先核对这一缺口，而不是增加训练步数。

**解释假设H2**：mask20训练与remove10推理不是同一边完成度分布。均匀删m个客户时，一条客户—客户边的保留概率为(100−m)(99−m)/(100×99)：m=20约.6384，m=10约.8091；仓库—客户边为.8/.9。此处是组合概率，不是新实例实验。已有续训mask10分支未超过1440参照，不能据此证明所有分布修正均有效或无效。

**解释假设H3**：静态热图不随遗憾修复进度刷新、可见邻接与桥接后残余路线不同，可能使后续插入排序失配。尚未通过逐步刷新对照核验，本轮不另提第二个实验方向。

**解释假设H4**：228个启发式教师样本、较小宽度及不同优化器可能限制表示质量。但当前没有最优标签差距、作者权重迁移或同预算尺度对照，不能称为已定位的根因；不增加训练长度。

**研究定位**：候选最多是基于作者机制的工作轨迹恢复研究，不天然构成新算法创新。若无法合法获得后续验证预算或进一步独立证据，应保留当前实现，将论文目标收敛为固定复合冷链基准上的机制/适配评估与负结果，不承诺改进方法必优或能够发表某分区。
