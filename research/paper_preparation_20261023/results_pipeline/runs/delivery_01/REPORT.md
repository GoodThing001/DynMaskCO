# 静态冷链结果与论文图表

归档开发结果按预登记面板、目标、硬件和时间预算分别汇总。所有金额均为U；距离为km，车辆数为实际使用路线数。

已读取233条逐实例记录、663条时间端点。每条记录保留来源路径和JSON字段位置。

## 四几何开发参照

|方法|几何等权净效益U|品质价值损失U|距离km|制冷费用U|车辆数|
|---|---:|---:|---:|---:|---:|
|MASKCO-base|259384.741062|14435.665724|7941.102235|1655.157646|35.487319|
|ALNS|259453.095719|14488.236044|7831.520551|1643.814354|34.657790|
|VNS|259205.169925|14511.324431|8033.998657|1666.173654|35.026812|

|配对方向|几何等权ΔU|实例数|
|---|---:|---:|
|MASKCO-base − ALNS|-68.354657|47|
|MASKCO-base − VNS|179.571137|47|

跨折参照为47个已开发可见实例、单开发训练种子和单搜索种子的描述性结果。神经方法使用单GPU与单CPU，经典方法使用同服务器单CPU，二者按相同60秒在线预算配对。源运行编号另存，不将四折解释为未见空间总体样本。

## 对比方法与批次

|方法|当前状态|与主模型的比较覆盖|
|---|---|---|
|ALNS|full_objective_development_validation_complete|ARCHIVED_DESCRIPTIVE_PAIRS|
|VNS|full_objective_development_validation_complete|ARCHIVED_DESCRIPTIVE_PAIRS|
|OR-Tools|distance_proxy_control_not_full_profit_baseline|DISTANCE_PROXY_SEPARATE|
|PyVRP|distance_proxy_control_not_full_profit_baseline|DISTANCE_PROXY_SEPARATE|
|RouteFinder|gpu_paired_diagnostic_gate_failed|CURRENT_ACCEPTANCE_NOT_PASSED|
|DeepACO|full_objective_development_epoch50_validation_complete|PENDING_MATCHED_BATCH|
|CaR|full_objective_development_epoch50_validation_complete|PENDING_MATCHED_BATCH|
|AttentionModel|full_objective_development_epoch50_validation_complete|PENDING_MATCHED_BATCH|
|POMO|full_objective_development_epoch50_validation_complete|PENDING_MATCHED_BATCH|
|CaDA|train_acceptance_failed_current_branch_closed|CURRENT_ACCEPTANCE_NOT_PASSED|

run04四个epoch50神经检查点在同服务器CPU上完成的四例验证独立展示；run01本地CPU首轮与38更新版本分别展示。历史候选的成绩不会升级其当前训练验收身份。

## 重复评估接入

repeat03：**PENDING_ARCHIVED_FULL_705**。
主要ΔU为**NOT_COMPLETE**。705项预登记单元保存在`pending_cells.csv`，指标为空；本地进度快照只作为状态来源。完整回收证明、12模型检查点锁和PASS_FULL_705就绪后才读取该批求解记录。

repeat01、repeat02的未完成批次保存在`inventory.csv`，不填写缺失性能。

## 图表与回溯

图形包括净效益与品质损失、费用分解、逐实例配对差值、分几何结果及1/10/60秒端点曲线。`figure_index.json`逐图指向输入表，`figure_captions.md`提供可复用图注。每幅图各存PDF、SVG和300dpi PNG。

`per_record.csv`的`raw_path`与`score_pointer`定位原JSON；汇总表中的`raw_paths`可追到所有贡献记录。`reference_reconciliation.csv`对应原跨折报告。独立回读结果见`independent_reconciliation.json`。

## 统计口径与已知限制

重复实验按训练重复→搜索重复→实例→几何依次平均。同一个经典控制不复制成多个训练重复。训练均值的样本标准差和固定权重的搜索标准差单列，单次观测的标准差为空。

原正式协议的十个独立重复、重复层几何等权差值精确双侧符号检验及三项Holm家族保持原定义；当前开发数据只作描述。不同批次不作隐式配对。

可行性、运行失败和缺失分开计数；可行率同时提供预期单元分母与可判定可行性分母。运行失败且没有合法输出时，可行性为未知。任一预期单元缺失时，完整指标为空，已有子集均值仅在available_mean字段提供。

距离代理控制的原路线存在冻结品质约束违规，净效益为空；其失败/违规状态图独立展示。其他旧目标、train诊断和机制实验仅列目录清单，各自原始材料继续作为其目标下的证据。

公开基准只有四组独立几何；同实例的搜索重复、不同时间窗变体和轨迹重放次数均不增加独立空间样本量。
