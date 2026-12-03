# 冻结主干经济动作读出run03

状态：**COMPLETE_P1_STOP**；决定：**STOP_ECONOMIC_ACTION_READOUT_P1_RULE**。

## 来源与预检

原run01根目录保持，配置明确从workspace/execution.json读取，outputs/P1仍相对于该根目录。来源清单与读取位置一致；未遍历猜测路径、复制配置或覆盖旧载荷。

本地真实目录布局回归1项通过。远端主启动前调用数值阶段同一verify_cache_source，22件来源记录和16份缓存全部通过：context映射、f0_r0/seed2000/final1440、归一化、WM源状态CE和已有身份读出证据一致。预检不加载模型权重，不作前向、更新或路线评价。原日志回归和P0数学测试沿用已通过记录。

## P1六头与留组结果

六头均从独立单位阵和新Adam开始，Q/T/S×R/RC各600步，恰好3600次更新，固定终点；R实例使用fit_RC头，RC实例使用fit_R头。没有继承历史一步、骨干重提取、补标签、调参或中途选优。

|实例|B遗憾U|Q遗憾U|T遗憾U|S遗憾U|
|---|---:|---:|---:|---:|
|r101|10.167757|11.412326|5.661205|25.803479|
|r201|5.596616|11.628450|10.513860|24.829490|
|rc101|3.675569|5.224945|5.224945|8.282717|
|rc201|0.000000|6.740584|6.740584|5.537084|
|四实例等权|4.859986|8.751576|7.035149|16.113193|

|原门槛|满足|
|---|---|
|identity|True|
|reduction_25_percent|False|
|improved_cases|False|
|no_case_increase|False|
|beats_Q|True|
|beats_S|True|
|no_feasible_shortlist|True|

T相对B平均遗憾增加44.7566%；1/4实例改善。

全部1120条动作指标使用原归档真值独立查表，最大金额差0U；没有再次评价路线或运行模型。61000/61001固定训练流已从归档顺序独立核对。逐头参数、固定训练顺序和耗时见outputs/P1/heads及analysis/head_summary.csv；留组指标、无可行top8和最佳位置覆盖见outputs/P1/per_case.json；归档动作成本分解见analysis/offline_selected_actions.csv。

P1仅处理缓存和新Q/K参数，未实例化或更新骨干/final_norm，新增完整主干前向0。run01未完成的末端冻结摘要核对仍未完成，不补称通过。

R/RC每头的拟合组与留出组指标单列于analysis/label_group_metrics.csv。它们描述标签留组，不是未见几何泛化；P1期间没有生成新路线，不追加路线审计。

## P2范围

完成0/64。主要业务指标未完成；未运行单元均NOT_STARTED，缺失为null/空值。

P1未全部满足原门槛，依规则停止本冻结主干头部配方；P2没有启动。固定状态动作遗憾不替代60秒净效益证据。

## 成本与原件

|批次|抽取|头更新|终点|P2单元|shell秒|
|---|---:|---:|---:|---:|---:|
|run01|16|1|0|0|93|
|run02|0|0|0|0|3|
|run03|0|3600|6|0|96|

累计实际更新3601次；历史一步单列，run01、run02原NOT_COMPLETE和全部成本保留。shell按秒级UTC统计，包含启动/收尾；逐阶段与完整主墙钟有包含关系，不相加。部署记录在transport_events.jsonl，主阶段、逐头编译/更新/保存耗时在progress.jsonl、head_catalog.json与training.jsonl。

CPU3／数值线程1，Intel(R) Xeon(R) Platinum 8455C；共享NVIDIA GeForce RTX 5090 GPU0，UUID GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84。一次准入显存31267MiB、RAM179.065GiB、磁盘224.897GiB。资源采样19次，样本峰值RSS998.078125MiB；共享整卡观测不是本任务独占峰值或能耗。

63件载荷身份一致；33件输出及7件根文件下载SHA通过，自有工作器0个、tmux已退出。日志、退出码、来源和检查点身份、六头参数及未启动项全部保留。主作业只启动一次，没有自动重试。

## 推断与停止

结果只涉及一个固定骨干、历史已见fold0/train四实例和16个首次mask10状态。两个标签留组头不是最终部署模型；没有独立空间泛化、ALNS/DeepACO优势或正式检验证据。输入方向、静态热图及后续插入状态覆盖的限制保持。

METHOD_FINAL、12份终点、预算16/5/4/4和既有STOP保持；validation新增0，监控PAUSED，第二训练根、强基线比较和正式测试未启用，无提交或推送。完成后停止，不自动追加。

已执行命令：

```text
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run03.py prepare
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run03.py execute
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_run03.py pull
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_economic_action_readout_run03.py
```

execute已使用一次，不可重跑；analysis/summary.json为机器可读总汇总。
