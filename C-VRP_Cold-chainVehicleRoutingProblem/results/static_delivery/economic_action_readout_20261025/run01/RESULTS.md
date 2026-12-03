# 冻结主干经济动作读出：run01结果

状态：**NOT_COMPLETE**；决定：**NOT_COMPLETE**。

主退出码：1。仅执行一次，未自动重试。

## 已完成与缺失

完成16/16次真实嵌入提取；16份WM源状态CE缓存查表核对通过。实际身份读出检查完整通过：True，最大非对角logit差0.0、H差0.0，大分差逆序0。

日志确认头部更新1/3600次，完成终点0/6。Q_fit_R首步已完成并刷新日志，随后日志接口异常；T/S和其他头未启动。没有600步头参数，也没有逐头留组指标或P1准入结论。

工程失败发生在progress接收head_update事件时：调用端和记录器同时提供elapsed_s，触发TypeError。该错误由本次接口集成引入；资源准入已通过，没有触发时间保护，不归因为资源不足、模型效果或训练损失。

P1处于NOT_COMPLETE，不能判断真实ΔU监督收益或宣布该研究假设无效。保留16缓存和唯一已记录更新，不把它们当作六头完成；旧优化器未读取，末尾冻结参数摘要核对未到达，不能宣称已完成首尾参数一致审计。

## P2范围

P2完成0/64；主要业务指标为NOT_COMPLETE/未执行，不填0，不以P1遗憾替代60秒净效益。

## 时间、资源和原件

CPU3，Intel(R) Xeon(R) Platinum 8455C；共享NVIDIA GeForce RTX 5090物理GPU0，UUID GPU-923b857e-1d9c-df7c-6ce1-1f4518cbcf84。准入显存31267MiB、RAM174.101GiB、磁盘225.031GiB。

失败记录时点91.215211秒；shell完整墙钟93秒（秒级，含退出收尾）；各头已记录工作见head_summary，加载/JIT/16次抽取见outputs/P1/extraction.json，完整逐阶段日志和共享负载见outputs/progress.jsonl与outputs/shared_resources.jsonl。分项有包含关系，不相加；整卡负载/功率不是任务能耗。

下载27件输出逐件SHA通过；62件载荷身份一致。实际已生成缓存及头日志均已下载，未生成的头参数不补造。原f0_r0权重仍在原repeat02路径，本批未下载该原权重、未读取其优化器。

原日志run.log、退出码run.exit/process.exit.original、预检preflight.json和载荷payload_manifest.json保留；失败、超时或未启动项不删除。

## 推断边界与停止

本批只取得固定f0_r0骨干在四个历史已见fold0/train实例、16个mask10首次状态上的缓存和身份读出证据；标签留组机制比较没有完成。未解决输入方向缺失、静态热图和mask20/修复中后期覆盖，不构成未见几何泛化、正式检验或强基线优势。

METHOD_FINAL、12份终点、预算16/5/4/4及全部既有STOP保持；validation新增0，监控PAUSED。正式101—110、outer-test、CPU资格、108项、第二骨干根和ALNS/DeepACO比较均未开启，无提交推送。完成后停止。

已执行：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_study.py execute`（不可重跑）。
回收：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/economic_action_readout_study.py pull`。
分析：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/analyze_economic_action_readout.py`。

## 回收与执行账

27件输出、7件根文件下载SHA均通过；原载荷62件身份一致。已确认自有工作器0个、tmux不存在，未触碰其他任务。资源遥测18份均为CPU3亲和性，采样峰值RSS1170.672MiB；共享整卡空余显存最低29943MiB、利用率范围0—1%，不是本任务独占显存/利用率或能耗。

提取阶段记录12.625157秒；首头第1次已记录更新的包围时间76.701884秒，包含其编译，不是600步训练总时间。实际失败不是超时；剩余3599次更新与64项求解未自动补齐。未生成的终点权重、留组指标和业务成本分解维持缺失。运行/失败成本保留，不退款或重置。

完整失败账见analysis/failure_closeout.json；逐头实际状态见analysis/head_summary.csv；64项未启动记录见analysis/per_unit.csv。接口缺陷留待另行授权处理，本次不修改已运行载荷、不续跑。
