# 静态冷链结果汇总与论文制图

交付入口：[结果报告](runs/delivery_01/REPORT.md)、[图表索引](runs/delivery_01/figure_index.json)、[独立回读核对](runs/delivery_01/independent_reconciliation.json)。

[归档配送路线案例](case_studies/README.md)提供r205、r105、r101的原坐标路线对照、费用分解、逐客归档时刻和论文案例段落，保留典型表现与不占优案例。

## 运行

在项目根目录执行；输出必须是本目录下尚不存在的新子目录。

```powershell
python -B research/paper_preparation_20261023/results_pipeline/pipeline.py --out research/paper_preparation_20261023/results_pipeline/runs/new_archive
python -B research/paper_preparation_20261023/results_pipeline/verify_outputs.py --run research/paper_preparation_20261023/results_pipeline/runs/new_archive
python -B research/paper_preparation_20261023/results_pipeline/test_aggregation.py
```

依赖为Python 3.10+、Matplotlib；已交付结果使用Python 3.12.7、Matplotlib 3.10.3。路径解析复用扩展的`scripts/project_paths.py`，不依赖工作目录定位原始结果。运行命令使用`python -B`。

`pipeline.py`只读已归档JSON/CSV、协议、方法状态和本地状态快照，不导入训练器、JAX、Torch或严格路线评价器。它不连接服务器，不调用实验执行入口。`verify_outputs.py`只核对本地后处理产物，不构造初解或重新验证原路线。

## 已接入数据

|面板|来源|记录范围|
|---|---|---|
|crossfold_v3_development|扩展results/static_delivery/algorithm_crossfold_20261021/per_instance.csv指向的原JSON|47例×基础MASKCO/ALNS/VNS，共141条；原dev11与dev13—20来源编号保留|
|baseline_run01/run03/dev11|CC_Compare/results/validation_baselines_20261021/comparison.json指向的原JSON|原经典方法、D候选、距离代理及失败尝试；复用的基础MASKCO不重复读取为第二项实验|
|ten_run01_validation01|CC_Compare/results/ten_methods_20261021/run01/*/validation01|本地CPU首轮历史版本|
|ten_run01_validation_full38|同目录下validation_full38|38更新历史版本；与首轮分开|
|ten_run04_epoch50|run04_cpu_resume/stage3_summary.json指向的原JSON|AM/POMO/DeepACO/CaR四例CPU验证，共16条|
|repeat03|现行repeat03协议及封存回收目录|完整回收前仅输出705项待接入清单；不读活动求解文件|

目录级全量盘点见`inventory.csv`。源码、模型、旧目标、训练诊断、机制实验和旧流水线中间快照不作为新的同目标比较批次读入。未对全仓每个文件声称完成深读。逐实例完整归档和当前状态各有独立入口，历史RF/CaDA分数不会成为其当前修复分支的新成绩。

## 输出表

|文件|用途|
|---|---|
|per_record.csv|逐求解记录；方法版本、原批次、fold、实例与原标识、种子、硬件、预算、可行性、状态和金额分解|
|anytime_per_record.csv|原1/10/60秒端点；保留原JSON字段位置和有效完成时间|
|batch_summary.csv|按目标/版本/硬件/预算分层的单元计数及单元均值；完整主效应使用几何等权表|
|source_batch_summary.csv|原dev/run编号与fold的计数、可行率、失败、缺失、分项均值|
|per_instance.csv|先训练重复、后搜索种子的逐实例均值|
|per_geometry.csv|实例等权的分几何结果|
|geometry_equal_weight.csv|各几何均值等权；明确实际/预期几何数|
|paired_by_search_seed.csv|同面板、同实例、同种子差值；每侧训练重复先平均|
|paired_by_instance.csv|搜索重复平均后的逐实例配对差值|
|paired_geometry_equal_weight.csv|实例→几何的配对宏平均|
|anytime_geometry_equal_weight.csv|1/10/60秒同层次汇总|
|variability.csv|固定权重搜索SD与训练均值间SD分别报告；SD分母n−1|
|method_states.csv|十方法现行验收状态、真实检查点和证据入口|
|comparison_coverage.csv|每项对比方法与主模型已有/待接入的同批配对覆盖|
|pending_cells.csv|repeat03精确705项预登记单元，未接入指标为空|
|reference_reconciliation.csv|原跨折宏平均与流水线数值的逐项对照|
|tables.json|上述表的带类型合并版；空缺为JSON null|

CSV使用UTF-8 BOM，空缺为空单元格，列表/字典以JSON保存。若需区别空缺与0，建议读取`tables.json`或显式配置CSV空值解析。`per_record.csv`保留`status`、`record_present`、`completion_status`、`hard_feasible`、`valid_budget_result`、`failed`，这几个字段分别表示原执行状态、是否回收到记录、读取完成状态、硬可行性、严格时间界内合法结果和运行失败，不能相互替代。

`feasible_rate_expected`使用预期求解单元作分母；`feasible_rate_known`只使用可判定硬可行性的记录作分母，分母为0时留空。失败/缺失不会被记成品质约束违规。`complete`要求该组所有预期记录均有可用指标。缺失和不可行会使完整指标为空；`available_mean_*`只描述已有合法子集。独立表中列出的不完整批次主要指标固定为NOT_COMPLETE。

## 统计与比较边界

对同一实例i和搜索种子s，先计算神经训练重复均值，再与该实例该种子的一次经典控制相减。之后依次平均搜索种子、实例和四几何。四组实例数为4/23/15/5，不能直接池化47实例替代几何等权。

现行repeat03是三个训练重复和三个搜索种子的条件性重复评估。重复不作为新实例，经典控制不按神经训练重复复制。训练/搜索波动在`variability.csv`分层保存；目前历史单种子结果的SD为空。七项纯后处理测试覆盖了几何等权、控制不复制、缺失不填0、缺失端点保留、批次/目标/硬件/预算隔离、方差层次和运行失败的可行性身份。

不同硬件、目标、预算和实验批次均留在不同分层；每组配对还保存左右硬件。预登记crossfold面板允许同服务器的单GPU+CPU神经方法与CPU经典方法按等墙钟预算配对，`hardware_matched=false`明确披露资源差异。不同dev编号属于该已登记面板中的来源运行，单独保存在`source_batch_summary.csv`。其他批次之间不自动配对。主模型与run04四个神经方法缺少匹配批次时，覆盖表标记PENDING_MATCHED_BATCH，不计算跨批差额。

正式协议保留十次独立重复层几何宏平均的双侧精确符号检验（剔除零差并报告n），以及原三个主要比较的Holm家族α=0.05。当前开发结果不满足该正式设计；`statistics_protocol.json`记录DESCRIPTIVE_ONLY，p值为空。几何、时间窗变体和搜索种子不充当独立空间总体样本。

## repeat03后续接入

默认检查原执行工具的本地回收位置：

```text
C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/fixed_adapt_repeat03_20261022/
  remote/repeat03/download_verification.json
  remote/repeat03/outputs/panel/independent_verification.json
  remote/repeat03/outputs/panel/checkpoint_lock_before_evaluation.json
  remote/repeat03/outputs/panel/cells/cell_0000.json ... cell_0704.json
```

只有原回收回执为`all_SHA_match=true`且退出0、独立审计为`PASS_FULL_705`且705项全部存在、12份检查点已锁定时，才读取该批。流水线读取现有核验证明，不另生成哈希。单元身份必须与现行协议完全对应。fold0/1训练来源标为repeat02，fold2/3标为repeat03；求解批次统一为repeat03。原回收工具的下载/监控由既有执行端负责，本流水线不调用它们。

结束回收后重新运行到一个新输出子目录即可。对于另行保存在本项目内的封存面板，可传`--repeat03-panel <目录>`；仍需原官方回收回执和完整审计证据。未满足门槛时，只输出待接入状态和现行705项矩阵，不读取其临时求解分数。

## 原工具复用与补充范围

|已有实现|复用内容|本流水线补充|
|---|---|---|
|tools/verify_static_profit_crossfold.py、report_static_profit_crossfold.py|已有独立路线审计证明、逐实例来源清单、分项字段、几何宏平均口径|只读跨批规范化、原记录数值对照和论文图|
|tools/aggregate_validation_baselines.py|comparison.json证据清单与失败原件入口|原生代理身份、失败/未知可行性分开计数|
|tools/audit_comparison_stage3.py、complete_comparison_stage3.py|stage3归档验证行、固定epoch50检查点和来源身份|四方法CPU面板的机器表、配对与端点图|
|scripts/static_profit/fixed_repeat.py:audit_panel|训练→搜索→实例→几何顺序、705矩阵和PASS_FULL_705|封存回收门槛、待接入清单和不重复经典控制的通用汇总|
|tools/plot_comparison_v2.py及归档训练图|Matplotlib静态导出风格、逐批展示规则|求解端点、收益/费用分解、几何和逐实例差值图；不平滑时间端点|

没有执行已有工具的main入口：其中部分会重算路线、更新预算账本、上传/下载或启动实验。复用的是其归档接口、已核验结果和现行口径。`pipeline.py`承担新的只读拼接层，`plot_figures.py`绘图，`verify_outputs.py`重新打开本地文件逐值对照。

## 图形

每图各提供PDF、SVG和300dpi PNG；图注见`figure_captions.md`，输入表见`figure_index.json`。采用色盲友好配色，曲线同时用线型和标记区分，费用条使用纹理区分。端点连线仅帮助读图，不表示额外测量；空缺不插值。所有图均为开发结果，正式论文可沿用图形布局与数据入口，但须保持相应实验身份和统计范围。
