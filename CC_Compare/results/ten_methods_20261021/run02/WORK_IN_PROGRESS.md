第二阶段执行中，尚未最终交付。

服务器独立目录：`/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_v2_20261021/run02`。

六方法各完成2个完整train轮，每轮228个case-condition任务，均通过真实下一步更新恢复一致性。AM、POMO、DeepACO、CaR通过逐条件门槛，已在`compare_v2_run02_train50`独立tmux中继续20/50轮计划。物理核90/91/92/95；每方法总4小时包含前2轮，剩余时限详见`extended_resource_plan.json`。CaDA采用独立AdamW v2a，末轮228任务全零梯度/零优势，停止；旧Adam短试验保留在原acceptance目录。RouteFinder因fast_Product2/80%长期零优势停止，不能用整体平均掩盖。

训练控制器位于扩展tools/continue_comparison_v2.py，数值训练器/策略快照保持服务器payload原字节。它从第2轮及任意中断cursor恢复模型、Adam、RNG和顺序，检查下一步一致性；20/50轮存档，只查固定train面板；持续全局零优势会保存degenerate.pt并停止，超时保存timeout.pt，禁止提前checkpoint验证。

当前没有新validation预约/推理，MASKCO-base第0折仍12/12。原run01的284项SHA已两次验证不变，72冻结和作者原码验证通过。无提交、推送。

监测命令：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/comparison_v2_remote.py monitor`。本会话监测会话ID记录于工具调用（初始81310）；按55秒追加monitor_*.jsonl。状态快照也保留在status/。

结束后的必要步骤尚未全部实现/执行：

1. 运行helper的review50，仅完整50轮方法能产生training50_review.json。
2. 只有50轮且逐条件诊断通过者，才用全局v2账本先预约一个checkpoint50/CPU/starts4/60秒/源版本/六条件绑定的receipt，再启动comparison_v2_validate.py，C2四例各60秒及1/10/60秒incumbent。未完成则不验证。当前尚无验证launcher实际运行。
3. 在新文件名上传当前audit_comparison_v2.py、diagnose_comparison_v2.py、plot_comparison_v2.py（不覆盖最初overlay副本）；全部训练停止后单核运行。审计工具重放训练及新验证路线，读取真实检查点cursor、源、Adam/RNG；诊断用两轮checkpoint在train r101的六条件查看首客户后的返仓概率、熵、饱和及规范化路线集合数，区分车辆排列变化。
4. 完整输出仍在服务器；helper pull当前跳过已存在本地文件，因此不要中途pull活跃history。结束后生成服务器输出SHA清单、选择下载epoch2、20、50、timeout/degenerate/recovery和所有JSON/JSONL/log，逐件验证SHA。补齐私有env的pip freeze，保留源和失败。
5. 将最终summary映射成本地证据路径，写stage2_summary.json，生成曲线PNG/SVG。Excel builder已准备在workbook/build.mjs，--inspect已执行并看过before.png。第一次真正authoring前，必须成功执行Spreadsheets技能marker一次（尚未执行）；然后内置Node执行builder，检查公式、原有页签与五个预览，输出新v3，绝不覆盖v1/v2。
6. 写最终README逐方法回答动作语义、有效学习和同预算验证；记录AM保留same-policy greedy而非作者冻结rollout，RF保留native tanh=0/无指数奖励归一化，CaR保留第二动作stopped与128全净效益教师的差异。都不宣称收敛。
7. 再运行verify_layout.py、核对run01/DELIVERY_SHA256.json全部284件及72冻结，封存新交付SHA。不得自动提交/推送或开启正式测试。

额外注意：本地v2 budget_ledger.py已补充study_id/output目录和CLI真实总账保护；训练payload保存的是其早期元数据版本。精确数值续训使用服务器封存payload及对应controller。CaDA正式入口为tools/accept_cada_v2a.py，通用v2原Adam入口仅是保留的试验父版本。不要把本地元数据代码差异伪称精确旧源码续训。

Spreadsheets依赖已建立run02/workbook/node_modules只读目标junction。内置Node、Python及artifact依赖位置见load_workspace_dependencies工具；旧v2输入为run01/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v2.xlsx。新builder未真正创建xlsx。

2026-10-21 21:37续接记录（上文保留当时状态）：

- 用户通知5090空闲后已现场检查GPU1，在新私有venv继承只读CUDA基础环境Torch2.9.1+cu130，真实CUDA矩阵梯度通过。完整原train r101的硬约束/策略梯度计时：AM CUDA/CPU比1.98，POMO1.43，DeepACO1.51；均未发现迁移收益。小样本计时且与本轮CPU训练共享核92，不能当泛化/收敛证据。CaR先有同名utils冲突（独立进程后消除），再有作者默认CPU张量导致混设备失败；按作者train.py默认设备语义另建探测，65秒内仍无完整GPU更新。全部原失败保留在cuda_pilot/。不迁移当前四条CPU训练分支，不宣称CPU→CUDA精确续训，不启动额外GPU长训。
- 新增GPU探测按每方法120秒保守预留，另留60秒关闭余量，从原长训上限中扣减，不扩大4小时。服务器独立tmux compare_v2_run02_gpu_budget已核验绑定本轮四个准确PID。到期只中断这些自有训练，先原字节保存最近原子恢复检查点gpu_pilot_budget_checkpoint.pt，原始history、恢复点及日志保留。预算守护时间上海：AM 10月22日00:11:12，POMO00:19:29，DeepACO00:18:22，CaR00:11:35；提前50轮完成者不受中断。原sealed_plan不覆盖，新增守护计划独立保存。
- 有限收尾流程已实际启动：本机隐藏Python PID45520，command见completion_pipeline.started.json。每55秒只读检查，状态追加completion_pipeline.jsonl，错误另记stderr/失败JSON；它不是重复训练或定时自动化。默认沙箱Get-Process看不到这个已获审批的宿主进程，审批范围内已确认存活且日志连续追加；一次试图恢复等待时被PID防重复保护拒绝，未产生第二份流程。
- 收尾脚本tools/complete_comparison_v2.py已实现并启动：等全部已登记训练退出→review50→仅合格者在本机跨study总账预约一次验证→等待验证→独立重放（含20/50轮train固定面板和两轮诊断）→逐SHA下载→新报告/检查点清单→再次核对run01和layout→技能marker后生成Excel v3。它不能启动训练、替代epoch50或访问正式测试。新审计、验证入口使用新远程文件名，原数值训练器不改。
- Excel技能marker仍未执行；由收尾流程在第一次真正构建前紧接执行。下一轮务必先看进程/日志，不要重复marker、review50、验证预约或覆盖现有产物。自动导出后状态明确为ARTIFACT_READY_VISUAL_REVIEW_PENDING；必须实际查看五个预览并核对数值/缓存，写visual_review.json、封存新交付清单后，才能称最终交付完成。此刻v3尚未生成，不要宣称第二阶段已完成。
- 当前约训练轮数AM8.9/POMO11.4/DeepACO11.3/CaR8.9；仍无新validation，CaDA/RF不扩训。verify_layout再次PASS：5271作者原文件、47例、72项冻结不变，正式测试关闭，无提交/推送。

2026-10-21 22:31续接：用户明确要求在5090并行充分利用资源，覆盖先前“不启动GPU长训”的资源决定。

- 已实际启动独立GPU研究目录`CC_Compare/results/ten_methods_20261021/run03_gpu_parallel`；服务器`research/comparison_gpu_v3_20261021/run01`，GPU1三个进程并发AM/POMO/DeepACO。新私有venv各一套Torch2.9.1+cu130，CPU90/91/92复用原池，原CPU4条训练不停止。GPU分支共享原截止时间00:11/00:19/00:18，不延长墙钟上限；并行总计算量增加，绝不合并轮数或声称训练算力相同。
- 首先启动r1每例16轨迹，源为scripts/comparison_methods_gpu_v3/train_gpu.py。随后对原严格模型做GPU可行掩码解析转录，覆盖38×6条件、14592可达前缀、1473792位，全位一致；另在实际确定性CUDA模式重复同样核验通过。测试驱动首次仅返仓状态取模失败保留，未删状态。新gpu_masks.py/rollout_gpu.py/train_gpu_r2.py只替换掩码计算，实际所选前缀和全部32轨迹仍由原CPU严格评价器检查/独立重算。
- 仅自有GPU r1三个进程在验证后优雅停下，原r1检查点/失败/路线全保留；r2在新outputs_r2从声明种子1000重新开始32轨迹，不伪称跨版本精确续训。r2三个方法已通过真实CUDA下一步参数/Adam/RNG/路线/损失/梯度组逐项一致；初始两步全有非零策略梯度。三份真实interrupt_step1.pt已下载并与恢复证明SHA逐项核验；本机额外192份完整100客户方案重放一致，冻结72仍ad52...。运行时26份源码、依赖freeze及原作者pins已下载核验到r2_source_at_run，务必使用运行时副本，不混用后来变动的工作区模块。
- 最新GPU取样73%，最近30采样均68.3%、峰86%；实际r2更新AM50/POMO90/DeepACO130，均仍未完成两轮验收，不称收敛/有效学习全验收通过。两轮逐条件门槛仍拦截扩训，r2只有train，所有GPU新验证关闭，不消耗/重置全局验证总账。
- 服务器`compare_gpu_v3_r2_parallel`训练在跑；`compare_gpu_v3_delivery_r2`有限收尾等待训练结束后在原CPU池空闲核独立全量重放、曲线和SHA，保留原等待helper版本。Windows隐藏collector PID43880已核验存活，日志collector_stdout/stderr，等待完成后逐SHA下载并生成gpu_training_summary.json。原CPU有限收尾PID45520仍在跑，不要重复启动/预约。
- GPU工具入口`tools/comparison_gpu_v3_remote.py status-r2`、`tools/finish_gpu_v3.py status`。GPU当前README明确语义、初始梯度证据与未做验证三部分。旧r1资源monitor分隔曾写成字面\\n，原文件保留，status解析兼容；r2资源monitor为正常JSONL。
- Excel v3 builder已增加第6个预览gpu_train.png及独立“GPU并行训练v3”页：有最终GPU全量审计则用最终分支记录，否则明确显示取样时间的训练快照，不能填虚假验证分数。marker仍未手动执行，由CPU有限收尾在真正构建前执行。最终视觉核验须看6个预览，并确认GPU独立审计标志；尚未生成v3，不可称最终交付。原284件、5271作者文件及72冻结再次验证不变；无提交/推送。
