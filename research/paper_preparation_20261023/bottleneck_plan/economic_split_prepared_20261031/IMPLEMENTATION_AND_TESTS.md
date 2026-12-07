# 独立实现及无真实数据验证

**PREPARED_NOT_AUTHORIZED。** 实现只放本目录，没有修改活动搜索器、冻结评价器、第三方代码、历史输出或账本。

## 模块与调用责任

|模块|接口|责任|
|---|---|---|
|[split_core.py](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation/split_core.py)|`concatenate`|三个固定整路线串联规则；覆盖及内部有向顺序保持|
|同上|`NecessaryBounds`、`StrictArcProvider`、`enumerate_arcs`|从冻结参数导出必要条件；调用已被原分池记录器包裹的task.route；每段请求含缓存命中均照计|
|同上|`dag_partition`、`economic_split`|完整合法弧图、最优路径、原切分验证及确定性平分|
|[split_search.py](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation/split_search.py)|`run_online_cell`、`run_guided`、`AfterBAccept`|构建task前起钟、冻结B循环＋接受保存后钩子；固定前8事件，不递归，单一60秒截止|
|同上|`frozen_bindings`、`frozen_bounds`|显式调用时才解析原算子/时钟及task参数；模块导入本身不导入JAX、模型或实例加载器|
|[split_records.py](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation/split_records.py)|`CellRecorder`|独占单元目录、进度原子替换、追加事件、终点独占保存、失败原件和只读恢复|
|[split_reporting.py](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation/split_reporting.py)|`stage_report`|完整矩阵身份/截止/审计检查，几何宏平均、训练重复与唯一门槛；缺项不补0|
|[prepare_metadata.py](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation/prepare_metadata.py)|仅本地元数据准备|生成未启用矩阵与预算；无模型/路线/网络依赖，独占写入，不能重复覆盖现有文件|

`run_guided`的调用方提供已有合法task、已加载的冻结Provider、当前全局分池快照函数、`enter_closing`阶段切换、CellRecorder及实际资源保护。S_D距离回调为原`task.ins['distance'][a][b]`；S_H直接读当前修复返回的`heatmap[a,b]`。主范围expected为1…100；只有抽象测试替换为小图标签。

真实在线入口必须使用`run_online_cell(task_factory, …)`：先结束已加载Provider的GPU待完成工作，然后捕获UTC/单调起点，再构建task、参数和输入；内部clock锚定这个起点，不能在对象构建后重计60秒。输入准备耗尽60秒时，不再启动初解/修复，保存失败停止。低层`run_guided`用于接口组合和关闭等价测试，不能以预先准备task的调用方式排除在线输入成本。ALNS在其自有子进程同样用`OnlineOrigin`/`anchored_clock_factory`锚定真实输入起点，CPU来源标记sync_used=False（单独抽象回归覆盖）；不改变ALNS算子或接受规则。

冻结B/评价器的四份工作树源码与METHOD_FINAL指向的repeat03归档逐字节一致，结果记录于[matrix_summary.json](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/matrix_summary.json)。只对指定四文件直接比较字节，没有新增全仓哈希/指纹清单。原schema、compiled/highest、移除10/top8、fallback=False和regret2/singleton调用保持。

## 接受、计时与持久化

先执行原B严格评价及`clock.offer`独立审计；仅原B接受后更新当前routes/value并保存`B_ACCEPTED`进度，再进入钩子。初始化不触发Split。所有端点排序、H转存、弧评价、DP、全解评价、接受前审计和在线输出都占用同一个原始截止时钟。钩子完全不引用随机数生成器。

弧不完整或DP/评价超时返回最后已保存B；接受前审计结束晚于60秒，原clock.offer拒绝；恰好60秒结束可被计入。Split严格改善也经原clock.offer，不递归调用钩子。Split关闭时保留原B调用/RNG及事件顺序。

每次触发记录源路线、removed、原B迭代号、热图来源标记、S_H实际复用矩阵、输入/输出路线与切点、全部被评价弧及不可行原因、剪枝数、DP转移、严格完整评价/审计次数和耗时。大明细只在events.jsonl.gz保存一次，terminal.json.gz中的事件引用其行号，避免重复整份H和弧表。B原attempts、history与端点保留。

`SplitWork.segment_requests`等是已初始化的**Split子工作量计数**，不能再次加进已由task.route原instrument扣过的全局费用；真实费用以原分池快照、事件收据和一次合账为准。弧调用异常仍保存已发请求、已有history与原始错误。核心结束由调用方切到closing池，之后只允许固定选中解的收尾，不再提案；收尾/终点保存失败也保留此前记录。1/10/60沿用原clock，新增30秒只从原已审计history抽取，不重评分。

恢复路径只读identity/progress/terminal/failure，核对归属，不恢复中断的60秒搜索，不追加时长或自动启动。首次目录/终点采用独占创建，进度更新采用同目录临时文件替换；不重用旧attempt输出。

总包的真实scope、全局额度、单元额度、资源守卫、ALNS子进程剩余额度、失败一次合账及运输回收须在未来获批启动前绑定并做实际非数值入口检查。本轮没有创建这些ACTIVE运行配置或远端作业，也不以抽象测试替代真实接入。

## 测试范围与记录

[test_economic_split.py](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/implementation/test_economic_split.py)使用抽象DAG、手工有向弧权/端点评分、冻结参数数值、模拟时钟与接口替身；没有坐标、客户实例文件、真实模型、路线评价器或真实搜索。

最终30项通过，见[unit_tests_30.log](D:/PyCharm_/MASKCO-Main/research/paper_preparation_20261023/bottleneck_plan/economic_split_prepared_20261031/unit_tests_30.log)。具体覆盖：

- 96个小型抽象图与2^(n−1)分割穷举对照，含负收益、不可行弧和确定性平分；DP内部不误用接受EPS。
- 原切分的非劣性、多个边界同时变化、完整覆盖及丢失原弧拒绝。
- C/D/H三串联规则、方向和字典序平分；泛化不可行弧不会截断后续扩展。
- 容量/品质必要条件、非负前提、保持率容差换算、不同条件长度界及1134/5050调用计数。
- task构建前锚定在线钟、输入准备耗尽预算不再启动初解；审计60秒整点与超时；Split超时/严格接口错误；B在第一次Split弧调用前已保存；前8次上限和非递归。
- 从原timed_search.py抽取真实`SearchClock`和`guided_search`的AST到纯替身环境，核对关闭Split时的调用序列、实际随机抽样、接受history及attempts一致。没有执行原文件顶层imports。
- gzip完整明细/终点回读、首写、进度覆盖、终点独占、只读恢复、终点/收尾分池错误保留history和实耗。
- 实例重复与几何等权的区别、缺项/审计失败不判效果、三个训练重复与唯一ALNS记录、H门槛失败不改推S_D。

测试命令在implementation目录为`python -B -m unittest discover -s . -p test_economic_split.py -v`。本轮不运行真实数据接入、性能预跑、路线审计或数值矩阵。抽象请求数不计为真实严格请求，不能据运行秒数推断冷链吞吐。
