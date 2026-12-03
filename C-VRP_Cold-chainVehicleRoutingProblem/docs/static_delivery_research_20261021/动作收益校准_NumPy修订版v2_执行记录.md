# 动作收益校准NumPy修订版v2执行记录

执行标识`MASKCO_ACTION_CALIBRATION_VECTORIZED_V2_ONCE_20261024`。用户明确批准资源申请v2及独立新64项。现行目录`results/static_delivery/action_utility_calibration_20261024/t3_vectorized_v2_01/`；原修订申请目录保持草案字节，实际执行权限、顺序、参数身份及资源锁见新目录authorization.json、execution.json、scope.json和started.json。

## 固定方法与比较身份

固定f0_r0、seed2000、1440步终点。只读继承t2_02全部12份参数、标准化统计及四个留一实例映射；无重新拟合、网络训练或权重选择。C/N/A按原五维公式批量gather和广播，H在原热图dtype完成加减，特征／回归float64，保持先除scale再矩阵乘；参数数组加载时准备。B直接委托原基础排序类，原guided_search循环和精确regret2 repair继续使用。

单元内初次问题数组准备、可见路线摘要、特征、排序、前向同步、修复、接受前独立审计及在线输出全部计入原求解边界。精确候选范围、top8、singleton、无fallback、EPS、平分、严格改善接受及移除随机流不变。

四个原fold0/train实例r101/r201/rc101/rc201，搜索1002/1003，B/C/N/A，fixed32/wall60共64项。原顺序逐项锁定，新批完整执行；t3_01旧7项与失败候选均不拼入。

已有部分结果的观察已披露。该修订针对Python逐位置构造及额度保护，不按旧收益调整特征、参数、实例、种子、臂或门槛。所有几何已有开发可见性，本面板仅是训练条件性机制验证。

## 启动前检查与资源

本地和实际远端解压目录各28项显式无数据测试通过：14项批量公式／分数／排序／决策，14项额度、阶段隔离、分类计数、首次失败、落盘、history和截止资格。远端预检记录真实实例读取、权重加载、前向、实际路线评价及真实搜索均0。

87件载荷逐件SHA核验后，在独立tmux `maskco_action_calibration_vectorized_v2_01`单次启动；CPU3／线程1，共享5090 GPU1。UUID、容量及准入快照以新目录原件为准。自有作业树继承同一CPU，遥测子进程也受绑定。一次资源准入：显存≥5120MiB、RAM≥4GiB、磁盘≥5GiB；不足退出，不排队。主失败停止后续启动，零自动重试。

## 额度与收尾

|保护|上限|
|---|---:|
|单元在线总请求|3000000：核心2999800＋收尾200|
|全批在线总请求|90000000：核心89987200＋收尾12800|
|全流程总请求|92000000|
|后处理请求|1600000，含严格比较与独立复算|
|必审完整状态／独立路线|8000／800000|
|总前向|60000：固定预热1＋搜索最多59999|
|主保护|13500秒|
|加载/JIT/唯一预热|300秒|
|fixed32|32完整重建，核心180秒／单元210秒|
|wall60|严格60秒／单元保护90秒|
|T4|1200秒|

分类记录hit、miss、初始化直接调用及独立审计，计数互斥守恒。核心不得借用收尾；进入收尾前保存history、原错误、工作量、计数及截止身份；收尾只能核验已有最好解，不能前向、重建或恢复搜索。触限结果即使保有早期有效incumbent，整个单元仍NOT_COMPLETE，无有效60秒终点。

T4覆盖全部初解、有效incumbent、最终解和fixed32完整候选。必审集合超限停止，不删状态或扩额；其余wall60完整候选原样保留，不冒称全部完成独立后处理。

## 一次性判定

先在实例内平均两搜索种子，再对四实例等权。

- 完整64项、范围／资源／规定审计通过。
- fixed32 C−B≥0U、C−N>0U、C−A>0U。
- wall60 C−B>1U且至少3/4实例改善、C−N>0U、C−A≥0U。
- wall60重建数的四实例等权均值比C/B≥0.90。
- wall60特征摘要＋评分排序的单元均值C≤1.25×B。

任一缺失则NOT_COMPLETE；完整后任一门槛不满足按原规则停止该配方，不补救。不改为每位置排序耗时，不按较好权重／种子筛选。

## 入口与交付

已执行：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_v2_study.py execute
```

只读状态与结束后回收、汇总入口：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_v2_study.py status
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_v2_study.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/report_action_calibration_v2.py
```

新目录RESULTS.md、report_summary.json、per_unit.csv、per_case.csv、paired_differences.csv和matrix_status.csv为交付入口；主日志、候选、核心／失败诊断、独立路线明细、退出码及SHA清单保留。未形成完整独立审计前不声称验证完成。

旧t3_01保持NOT_COMPLETE，旧失败成本单列不退款。METHOD_FINAL、12份终点、基础16/5/4/4及既有STOP保持；新validation为0。正式测试、CPU资格、108项和周期监控关闭；不提交或推送。全部通过也不自动启动后续基线比较。

## 最终结果

完整64/64，主退出0，判定`STOP_ACTION_CALIBRATION_T3_RULE`。32项fixed32与32项wall60全部新执行，未合并旧7项；无主失败、无重试。

|制度|C−B U|C−N U|C−A U|
|---|---:|---:|---:|
|fixed32|42.902209|5143.652248|126.419389|
|wall60|24.607550|5423.446645|2.130926|

wall60的C−B逐实例为r101 +67.903841、r201 −31.148894、rc101 +103.321823、rc201 −41.646572 U。改善2/4，未满足至少3/4；重建数等权均值C1715.25、B2285.25，比0.750574，低于0.90；特征摘要＋评分排序均值C26.752282秒、B17.300390秒，比1.546340，高于1.25。均值收益门槛通过不能替代这三项失败门槛，因此停止该配方，不追加补救；不据此结束整体MASKCO改进研究。

|C−B平均成本分解|品质损失价值U|距离费U|制冷费U|车辆数|
|---|---:|---:|---:|---:|
|fixed32|−25.507317|−21.819042|+4.424150|−1.50|
|wall60|−19.747670|−5.755832|+0.895953|−0.25|

200件远端输出SHA通过，87件载荷源码／配置身份一致。规定独立审计通过1587个去重完整状态、70236条路线；最大绝对差2.9104e−11。新封存archive.zip的234个成员SHA通过，原t3_01原件和结论不变。

实际前向59294次，其中预热1、搜索59293。在线请求47587342次（核心47581146、收尾6196），后处理140472次，总计47727814；分类守恒，均在批准额度内。独立复算70236及比较70236正好构成后处理140472，未减少必审集合。

主执行1990.840秒，外层进程墙钟1993秒；完整单元实测合计1964.852秒，收尾审计合计0.090秒，核心越界合计4.875秒，T4独立后处理8.200秒。越界运算不向1/10/60秒端点追认成绩。CPU为Xeon Platinum 8455C，GPU为RTX5090；386条资源采样均显示自有进程树CPU3，RSS采样峰值1140.12MiB。共享整卡利用率均值3.56%，任务显存峰值及能耗未测，不以整卡指标替代。

已执行回收与汇总：

```powershell
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/action_calibration_v2_study.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/report_action_calibration_v2.py
```

新目录RESULTS.md、report_summary.json、逐单元／逐实例／逐种子差额及matrix_status.csv已经交付。current_run_state已记录COMPLETE、STOP和reported_once。作业及本轮内等待进程均已结束，没有周期自动化。后续基线比较、validation、正式测试及METHOD_FINAL替换均未执行。
