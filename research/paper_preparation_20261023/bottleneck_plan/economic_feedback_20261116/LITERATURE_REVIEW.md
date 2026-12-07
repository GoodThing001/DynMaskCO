# 经济改进的归档与状态反馈：文献及最小实验

下一步优先检验“保留经济改进，但避免立即覆盖搜索状态”，以同快照、同候选的分叉诊断决定是否值得进行60秒在线比较。当前证据不支持继续平移调用时刻，也不能把B阶段负时机增量归因为某个已确定的奖励错误。

## 本项目已经观察到什么

economic_timing_20261116的B阶段99/99完整、审计及计账通过，判定STOP_DEVELOPMENT。INTERLEAVED−ALNS为+43.460572 U、7/11改善；INTERLEAVED−LATE为−1.921138 U、5/11改善、最差−64.086197 U。三个种子的时机差依次为−51.287508、+9.986037、+35.538056 U，不能称为稳定正收益。

直接经济动作收益的几何等权均值分别为INTERLEAVED 96.068741 U、LATE 58.901677 U，相差+37.167064 U；与此同时，记账中的ALNS历史收益差为−39.088203 U。二者合计为最终−1.921138 U。这是两条不同搜索路径的收益分解，不是“经济动作使ALNS损失39.09 U”的因果估计。两臂实际经济调用均为66次完成、无错过窗口，平均耗时1.515959／1.429473秒，调用总时长也不完全相同。

核查的本地来源为[阶段汇总](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_timing_20261116/online/dev/summary.json)、[动作诊断](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_timing_20261116/online/dev/online_diagnostics.json)、[状态接入](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_timing_20261116/online/timing_engine.py:79)及[ALNS适配](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/profit_search.py:219)。经济hook接受改善后执行current=best=improved，没有直接调用op_select.update；普通ALNS迭代仍在候选接受判定后更新算子分数。实际适配使用RouletteWheel([25,5,1,0],0.8,3,2)和SimulatedAnnealing(temperature,0.01,0.98)。因此“经济收益直接错奖给上一次destroy/repair”不是当前代码事实；待检验的是状态覆盖及其后续影响。

## 一手来源及实际核实内容

|来源|实际核实的内容|对本研究的作用|
|---|---|---|
|Ropke、Pisinger（2006），Transportation Science，DOI:10.1287/trsc.1050.0135。[作者预印本](https://backend.orbit.dtu.dk/ws/files/3154899/An%20adaptive%20large%20neighborhood%20search%20heuristic%20for%20the%20pickup%20and%20delivery%20problem%20with%20time%20windows_TechRep_ropke_pisinger.pdf)|第3.3—3.5节：移除／插入按权重选择；新全局最优、改善当前解、接受较差但未访问解对应不同奖励；同一轮移除与插入共同获奖，分段调整权重；接受策略采用模拟退火。|current、best与接受结果会影响学习信号，这是已有ALNS机制，不是本项目新增概念。原文的分段更新与本项目逐次Roulette更新须区别。|
|N-Wouda/ALNS官方实现，2026-11-16访问。[ALNS.py](https://raw.githubusercontent.com/N-Wouda/ALNS/master/alns/ALNS.py)；[算子选择文档](https://alns.readthedocs.io/en/latest/api/select.html)；[接受准则文档](https://alns.readthedocs.io/en/latest/api/accept.html)|iterate依次选择、destroy/repair、判定outcome、更新权重。新best会同时替换best和current；其他接受只替换current。SA比较candidate与current；Roulette用BEST/BETTER/ACCEPT/REJECT结果更新权重。callback在outcome确定后执行，修改候选不会重新判定。|实现顺序决定反馈语义。单纯把经济局部搜索塞入callback不能假定其结果会重新接受、重分类。官方主分支是机制参照，本项目行为以冻结本地源码为准。|
|Santini、Ropke、Hvattum（2018），Journal of Heuristics 24:783–815，DOI:10.1007/s10732-018-9377-x。[作者全文](https://santini.in/files/papers/santini-ropke-hvattum-2018.pdf)|算法1明确区分current与best，接受后更新状态，再更新分数和接受参数；比较多个接受准则在CVRP、CMST、QAP上的表现；作者讨论迭代数和每轮计算开销会影响准则相对表现。|接受规则有实证重要性，但论文没有证明本项目回写有害，也不支持直接把其最佳准则移植为本项目答案。|
|Santini，《An Adaptive Large Neighbourhood Search Algorithm for the Orienteering Problem》，核实作者稿日期2018-10-29。[作者全文](https://santini.in/files/papers/santini-2019.pdf)|算法1把可选局部搜索放在destroy/repair之后、接受之前；第4.7节说明为控制开销，只在出现新最佳的情形调用局部搜索。|选择性调用局部搜索及其与接受规则组合已有先例；“只处理elite”不等于“只保存到外部archive且不反馈搜索”。此来源没有提供本项目拟议两种反馈策略的直接优劣结论。|

本次核查的四项来源没有建立“经济改善只存外部归档普遍优于覆盖current/best”的结论。外部归档是本项目拟检验的对照策略。ALNS、局部搜索和精英解存储均不能单独作为独立创新主张。

## 要分开的三条影响

本项目最小化的内部目标是固定名义价值减净效益，与最大化U等价。设分叉前当前解为c、内部最优为b，经济操作得到经过独立审计的q，且U(q)>U(b)。

1. **输出保留。** 将q放入外部最优归档，使最终可以交付它；这本身不要求改变搜索起点。
2. **内部best阈值。** 用q替换内部best，会让某些后续候选从BEST奖励变为BETTER或其他类别。当前SA不读取best，当前Roulette选择只读取权重，因此在固定迭代、无额外best依赖触发器的前提下，这条路径主要经奖励分类影响后续选择。
3. **current替换。** 用q替换current，改变下一轮destroy/repair的起点及SA接受基准；之后候选、奖励、随机数消耗也随之改变。这是current反馈的总效应，不能单独叫“路线结构效应”。

经济hook本身不触发普通轮盘奖励应保持不变。新分支同时更换奖励表、温度、时机或候选域，会破坏最小实验的区分力。

## 最小诊断：同快照、同注入候选、固定后续迭代

阶段A使用11个已见几何×2个新种子17000、17001，在共同128迭代前缀之后取得完整ALNS快照，共22块。每块从同一已审计best运行FULL最多1秒生成共同候选，再执行三条各64迭代的延续，共66个分叉终点。快照包括current、内部best、RNG、接受器温度、轮盘权重、迭代及其他实际控制状态。仅有终点或最佳incumbent路线不足以还原这些信息；不能把旧路线重新启动成新ALNS后称为续接。

每个快照只生成并审计一次经济候选q，三分支共享它。无改善的快照也保留，作为无操作配对；另报有改善子集，但不能只筛有改善样本作总体结论。诊断只做这一处注入，避免第二次候选本身因轨迹不同而引入新差异。

|分支|外部交付归档|内部best|current|识别用途|
|---|---|---|---|---|
|E：ARCHIVE_ONLY|加入q|保留b|保留c|保留即时收益且不反馈|
|B：BEST_ONLY|加入q|替换为q|保留c|B−E检验内部best／奖励阈值通道|
|R：RESET_BOTH|加入q|替换为q|替换为q|R−B检验额外current反馈；R−E检验完整反馈净效应|

三臂从同一RNG状态和空路线缓存开始，保持原奖励和退火更新方式，各执行64个完整ALNS迭代，不根据收益修改K。块内分叉顺序按固定种子随机排列。所有分支的最终比较值均为“各自产生的最好解与共同q的最大U”，从而排除即时注入收益造成的虚假优势。记录每轮outcome、权重、温度、接受与否、候选U、内部best和外部archive，能直接定位首次分歧。

这里固定的是注入候选q，不是强行给三条后续轨迹喂相同的完整候选序列。后者会绕开current对候选生成的作用，无法检验current反馈。相同RNG起点也不意味着后续每个随机调用完全相同；分支后的随机消耗差异属于该反馈策略的后果。

固定迭代诊断须避免原repair的墙钟deadline在续接过程中提前生效而返回fallback，否则名义K相同但完整工作量不同。保护上限触发应标NOT_COMPLETE，不补成零收益或简单追加迭代。共同候选生成和快照成本单独登记；复制一次候选给三个诊断分支不意味着可部署方法获得免费候选。

此三臂是足以分开内部best通道与额外current通道的最小设计。B−E不等于任意接受器下的纯奖励效应；只有当前已核验SA／Roulette及无其他best依赖逻辑时才有该解释。R−B包含current变化诱发的后续奖励与接受变化。

## 诊断之后才比较60秒在线

固定K回答“同一经济候选的反馈方式如何影响相同迭代深度的搜索”，不能回答“哪种方法在60秒内更好”。不同路线的repair代价、缓存、请求次数和接受频率不同；固定K即使有收益，也可能被额外计算成本抵消。

阶段A只从ARCHIVE_ONLY或BEST_ONLY中选择一个候选：相对RESET_BOTH须达到均差≥5 U、至少6/11几何改善、两个种子宏均差均>0、最差≥−25 U，并要求经济候选正收益覆盖至少4/11几何；满足者按均差选定，完全相同则选ARCHIVE_ONLY。该规则是开发选版，不是确认已超过基线；B−E和R−B同时用于机制解释。均不满足则STOP_MECHANISM，后续B/C为NOT_RUN。128迭代前缀与旧29秒调用不是同一个起点分布，因此A不能单独解释旧B为何失败。A任一块未完整完成128前缀和三个64迭代分叉，或独立审计／计账不通过，均不进入在线开发。

阶段B使用11个已见几何×三个新种子17100—17102×三臂：ALNS60、同期受控RESET_BOTH、A选定模式，共99单元。两增强臂均使用FULL、绝对窗口[29,30]与[58,59]秒、相同累计请求和审计额度；实际候选生成及独立审计成本均计入60秒。错过窗口保留并记录，末端不顺延，闲置时间返回ALNS。

两增强臂统一分离ALNS原生审计历史与经济档案，并在每次经济调用后清空路线缓存。RESET_BOTH采用这套新的审计隔离与缓存政策，是同期受控对照，不是旧穿插代码的字节复现。三种反馈模式均从调用时全局按时审计best取得经济起点，允许经济调用间串接。ARCHIVE_ONLY的外部归档不进入SA、轮盘奖励、后续destroy起点或依赖best的停止条件；BEST_ONLY则按注册处理修改内部best奖励阈值。后续调用输入随反馈策略而变化，是在线策略总效应的一部分，不再声称同候选比较。

阶段B要求选定模式相对ALNS均差≥25 U、至少8/11几何改善、三个种子宏均差均>0；相对同期RESET_BOTH均差≥10 U、至少6/11改善、最差≥−25 U。全99单元完整、独立审计及计账PASS后，且全部收益门槛通过，才进入C；失败即STOP_DEVELOPMENT，不切换候选。

阶段C锁定模式、代码、窗口、组件与额度，使用n153、n157、n162、n167、n172、n176、n181、n186、n190九个保留几何×三个新种子17200—17202×同三臂，共81单元；n195不参与。相对ALNS要求均差≥25 U、至少7/9改善、几何整簇bootstrap描述95%区间下界>0、三个种子宏均差均>0；相对同期RESET_BOTH要求均差>0、至少6/9改善、最差≥−25 U。失败即STOP_CONFIRMATION。固定面板与重复种子不构成检出25 U效应的功效保证，也不能用固定迭代成功替代同时间确认。

## 尚未解决的混杂与边界

旧B改变了调用时刻、介入时的路线结构、实际组件时间、后续ALNS路径和可完成迭代数，现有收益分解不能单独确定负时机原因。此前多个配方已在同一开发面板上选择，新的开发正结果仍需保留几何确认。外部archive若意外参与internal best奖励，或后续候选调用从archive而非内部best出发却未登记，将改变实验处理。结果应同时报告两个best各自语义、真实计时与请求，避免把“保存了好解”与“改善了搜索过程”混为一项贡献。

实验配置与停止条件以[执行方案](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_feedback_20261116/执行方案.md)为准；文献机制解释不替代本项目的配对实验和独立确认。
