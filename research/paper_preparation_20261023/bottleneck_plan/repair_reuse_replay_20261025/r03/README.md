# 保持基础B决策的repair内部复用：r03

状态：**COMPLETE**；决定：**STOP_REPAIR_REUSE_REPLAY_RULE**。

## 启动链与回归

每个launcher/tests/real进程在worker分派前均初始化数值线程1、CUDA_VISIBLE_DEVICES空值、JAX_PLATFORMS=cpu及单CPU亲和性。资源记录使用os.environ.get，不存在的键输出null；本批真实记录中CUDA键为空值、JAX平台为cpu。标准库磁盘接口及JSON路径回归1/1通过，原8项算法测试8/8通过。所有worker、报告和异常落盘均使用r03；静态链见startup_chain_review.json。

## 唯一实现差异

R在一次repair内保存pending客户×路线的容量资格、位置优先级排序和已精评动作。变化路线单独失效，未变路线保持；每步重新归并全局top8，新进入位置按原oracle精评。singleton仍请求原路线缓存，索引按当前len(routes)重建。原B、精确评价器和公共运行器未修改。

原task.route的LRU缓存属于既有机制。此次减少的是其上游重复排序及已知插入请求；没有重建精确评价器。GVNS SourceReuse面向固定源N1的未变路线总分，本模块仅在十客户repair内保留插入位置及动作结果，不恢复GVNS。

## 静态等价依据和调用包络

固定H与未变路线使容量、边界、位置优先级及原算式ΔU不变；各路线按(-priority,route_id,position)排序后归并，与原全局lexsort具有相同全序。只精评同一全局前8；变化路线清除旧资格/排序/动作，当前客户移除；singleton和regret2平分不变。缓存命中仍执行原每一top8位置的截止检查。

10+9+…+1=55个pending请求；每个最多8×2+1=17次route请求，核心≤935；repair终态≤100，独立审计≤200，合计≤1235，包含在原1435包络。源状态16次各≤200；128×1435+16×200=186880≤250000，单次≤2000。cache hit/miss每次入口均计请求，miss触发的同一次底层计算另报告但不重复计为第二个请求；绕过缓存直接调用与独立复算单独计数。没有新增填表式oracle预评估。

## 测试与真实输入预检

8项显式token/预设评分表测试覆盖局部失效、容量变化的top8替换、稳定平分、singleton/K、不可行复用、命中截止、regret决策和生命周期；不调用真实实例或物理评价器。真实阶段逐件读取原16个NPZ的B_logits、原context映射、原身份记录和四例冻结主条件，见outputs/actual_input_preflight.json；没有权重加载、网络前向、训练或外层搜索。

## 逐步等价与计时结果

16上下文全部B/R逐步等价通过后才执行96次计时修复。128次修复、1280次实际插入全部完成；16个源状态与128个新完整结果逐件独立审计。所有pending、容量合格位置、全局top8、可行选项/ΔU、regret、所选客户/位置及最终路线均核对，离散决策相同、数值差≤1e-7U。

整体16上下文中位配对speedup的几何平均：**0.544870×**。

|实例|四上下文speedup几何平均|
|---|---:|
|r101|0.567093×|
|r201|0.420087×|
|rc101|0.609052×|
|rc201|0.607468×|

|原门槛|满足|
|---|---|
|equivalent_16|True|
|full_128|True|
|independent_audit|True|
|overall_15pct|False|
|three_cases_faster|False|
|no_case_below_095|False|

原始配对秒数见outputs/raw_repairs.csv，各上下文中位数及speedup见outputs/paired_timings.csv；完整逐步记录在outputs/records.jsonl。三个计时重复用于降低波动，独立实例仍为四个。

## 请求、审计和资源

实际请求及审计计数：`{"route_requests": 71018, "independent_route_recomputations": 5771, "complete_states_audited": 144, "repairs_started": 128}`。

请求/局部复用分项见outputs/request_reuse_summary.csv；cache miss描述底层严格计算，缓存hit和局部动作复用不等同于真实重新计算。repair计时包含独立空缓存建立、局部结构、筛选/归并、原精评和终态检查；原始解析、H查表、轨迹输出和独立审计另列。所有B/R按预登记AB/BA规则交替。

环境、单CPU亲和性和线程变量见resource.json，数据无关测试、数值阶段和总保护分别为300/900/1200秒；GPU关闭，没有远端部署。独立审计包含完整覆盖、容量、有向时间窗、连续等待、服务完成品质、回仓和金额，逐路线原件见outputs/independent_routes.jsonl。

## 独立读回与分批成本

读回确认128个唯一repair、32条完整十步轨迹及96次计时结果；实际最大单repair请求849，全流程71018，未触及2000/250000限制。16源状态及128新状态独立核验通过，共5771条路线，最大绝对差2.91038e-11。读回只核对归档数值，没有新增路线评价、repair或测试。

|批次|状态|记录耗时|repair|请求|
|---|---|---:|---:|---:|
|r01|NOT_COMPLETE|1.668669s|0|0|
|r02|NOT_COMPLETE|0.943289s|0|0|
|r03|FINISHED|5.151772s|128|71018|

r01记录包含语法解析与启动shell；r02/r03为各自启动器墙钟，边界不相同，不拼接为性能结果。r03阶段墙钟：资源回归0.900747s、算法测试0.534997s、真实回放及后处理3.691353s，总5.151772s。历史失败成本分别保留，不退款、不改写。

计时48次/臂中，B/R核心route请求34089/10518、cache miss均6675，新算位置优先级349041/69909；R复用了16797条精确选项。请求和优先级计算确实减少，但总修复耗时增加。既有严格route计算的miss没有减少；没有额外性能剖析，不能将变慢精确归因于某个维护步骤。

本地CPU0，资源记录为Intel64 Family 6 Model 140 Stepping 2, GenuineIntel，Python 3.12.7、NumPy 1.26.4、psutil 5.9.0。本轮没有JAX/torch/神经模型模块导入、权重加载、前向、训练、外层搜索或远端操作。

## 结论边界

未同时满足原工程继续条件，停止这个具体复用实现，不追加数据结构、参数或计时补救。

固定回放提速不代表60秒净效益改善，也不代表优于ALNS。METHOD_FINAL、12终点、16/5/4/4预算及Q/K和其他既有STOP保持；validation新增0，正式测试关闭，监控PAUSED。无提交推送，完成后停止。

执行入口（仅本批一次）：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/run_repair_reuse_replay_r03.py`。不能重跑覆盖本目录。
