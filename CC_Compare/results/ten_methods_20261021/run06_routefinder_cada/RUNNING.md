# RouteFinder续训与CaDA梯度修复

2026-10-22T21:53:12.266767+00:00最终交付：RF timeout.pt真实cursor4685，epoch20已保存，50轮未完成；CaDA实际cursor1、r2新增0、两轮未完成；新验证0。17,258份方案独立严格重放通过，30件输出SHA一致。RESULTS.md与唯一Excel v5已交付，新增页签实际预览通过，v4及全部历史保留。数值分支和收尾均结束，禁止自动重启；本次跟进将暂停。

2026-10-22 21:19 UTC更新：RF已安全限时退出，timeout.json为INCOMPLETE_NO_VALIDATION；真实timeout.pt cursor4685（20.548轮），r2新增4229，资源计时21606.817秒。第20轮cursor4560、227/228非零梯度、零优势1/228、六条件无失败、持续失败0，epoch20.pt和固定面板已保存。progress.json仍4675是较早周期快照，应使用timeout/resource_accounting的4685。证据见`recovery_r2/milestone05/`。未达50轮，未预约或启动开发验证。收尾PID25460身份相符仍存活、stderr为空，等待空闲物理核重放；不要重复启动。CaDA仍未准入，本次新增0，真实验收cursor1。

2026-10-22T18:19:23.987563+00:00更新：RF已跨过第10轮，当前完整第11轮，策略梯度非零224/228，零优势比例0.017544，六条件失败项[]，持续失败轮数0；保存cursor2625（11.513轮，r2新增2169）。证据见`recovery_r2/milestone04/`。仍CPU93单核运行，截止21:15:43Z不变；未达50轮资格，新验证0。CaDA仍到期未准入，真实验收cursor1、本次新增0。收尾PID25460身份相符、存活且stderr为空。

2026-10-22 16:19 UTC更新：RF完成第5轮，末轮228/228任务策略梯度非零，零优势比例0，六条件无失败项，持续失败轮数0；最新已见保存cursor1175（5.154轮，r2新增719）。证据保存在`recovery_r2/milestone03/`。仍运行于CPU93，截止不变；未达到50轮资格，新增验证仍为0。收尾PID25460创建时刻/命令相符且存活，stderr为空。CaDA到期未启动状态不变。

2026-10-22 15:49 UTC更新：RF最新已见保存cursor825（3.618轮，r2新增369），第3轮完整228任务中215任务策略梯度非零，零优势比例13/228，六条件未出现失败条件，持续失败轮数0。证据已回传`recovery_r2/milestone02/epoch_status.json`及progress.json。仍在CPU93单核训练；尚无50轮资格，不预约开发验证。CaDA到期未准入的结论不变。

2026-10-22 15:19 UTC更新：RF已在CPU93单次启动r2，恢复证明通过：234对保存优化器张量零共享；两次真实下一步更新模型/优化器/RNG/路线/loss/分组梯度逐值一致，保存状态不变，丢弃探测后父状态恢复一致。最新已见保存cursor500（2.193轮），仍在运行；原截止21:15:43Z不变。不可因新旧失败记录混淆而重新启动RF。

CaDA已经超过原截止15:15:43Z，r2未启动；`CaDA_not_started.json`记录RESOURCE_ADMISSION_DEADLINE、当时剩292秒。队列有启动前至少300秒的准入余量，空闲核出现时剩余不足，未创建CaDA r2数值任务。其真实已保存验收cursor仍是原interrupt_step1.pt的1，本次新增0；不是两轮验收通过，也不是新增算法负结果。禁止再启动CaDA或给它新的2小时。所有已核实新证据已回传`recovery_r2/milestone01/`。现有收尾继续等待RF，禁止重启队列/数值进程。

2026-10-22 14:36 UTC更新：用户已明确批准独立r2单次接续，授权见`recovery_r2/AUTHORIZATION.md`，不再等待批准。新有限准入队列`compare_run06_r2_admission`已启动，身份/计划见`recovery_r2/queue_started.json`与`queue_plan.json`；目前仍须等空闲物理核。只查询`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/comparison_run06_remote.py status-r2`，不要重启原失败队列或r2队列。RF原456、CaDA实际验收1接续；原绝对截止不变，r2入口显式绑定截止时间。

r2在真实探测前检查优化器保存张量不共享活优化器存储，探测后逐值确认原保存状态不变，并确认丢弃探测后父模型/优化器/RNG恢复一致。数值修改只有恢复优化器状态时deepcopy，不改网络、学习率或所选配方。

独立本地收尾进程PID25460已启动（身份以`recovery_r2/completion_process.json`的创建时刻和命令为准），只等待r2，不自动重启任何失败数值分支；输出位于`recovery_r2/completion_stdout.log`及stderr。原收尾文件内容相同时直接复用。后续交付与唯一Excel v5放recovery_r2，v4及incident01原39件核验结果保留。下述“等待批准”和原PID5088仅为更早历史。

2026-10-22 14:25 UTC更新：两分支在13:53 UTC获得物理空闲核后启动，均因下一步恢复核验异常退出。RF仍为正式cursor456、本轮新增0；CaDA已确认tanh饱和阻断梯度，两预登记pilot均6/6活跃，选定legal_center后完成1次正式验收更新。原39件结果与失败已回传核对，详情见`incident01/RESULTS.md`。原收尾进程也已退出，失败为排他上传已存在且逐字节相同的保护模块。

独立r2修复及零更新张量共享检查入口已准备，尚未运行恢复证明或重新启动数值任务。`incident01/recovery_r2_plan.json`列出RF原cursor456、CaDA真实step1的具体接续命令，不重跑pilot、不增加配方、不延长截止时间。本条跟进明确要求“分别单次启动，禁止重复启动”，接续授权已询问并等待用户答复；没有答复不得启动r2。只针对现有失败处理收尾，禁止重新运行旧准入队列或旧收尾进程。下述资源等待与进程PID为原启动历史，不再是存活状态。

本轮仅推进两个对比方法。2026-10-22 13:37 UTC的已核实状态：资源等待已启动，数值任务尚未获准启动；现场48个物理核均未满足空闲准入。有限队列每60秒重新检测，不停止其他任务，最多占用两个空闲物理核，每方法只启动一次。实时状态以入口`status`返回的远端启动记录和输出为准。

队列：`compare_run06_admission`；远端根目录：`/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/comparison_stage3_20261022/run06_routefinder_cada`。本地实际入口为扩展`tools/comparison_run06_remote.py`，`status`只读查询。真实准入后以远端`RouteFinder_started.json`、`CaDA_started.json`及进程输出为准。

RouteFinder保持`encoding_unit_rms`，从已通过验收的epoch2/cursor456精确续训到50轮/cursor11400。父SHA为`ba28ec2e10f5f527ab30dafbbac16c3f85352f772c44a6db6a85d9d185be4a85`，原训练顺序须绑定全部456条历史记录。恢复证明、训练和面板共用限额；保守总截止2026-10-22 21:15:43 UTC（北京时间10月23日05:15:43），准备和等待也扣除。固定保存epoch20、epoch50；连续退化则安全停止。只有合格epoch50才允许新预约一次四例开发验证，当前尚未预约。

CaDA从`author_coordinate_range`失败epoch2/cursor456暖启动诊断，父SHA为`69119f3134ebd663458291fb7017dd9a7595a2471989f3ed7e6082111fe5f024`。原末轮优势非零，零梯度原因尚待真实更新梯度链确认。仅预登记`legal_center`和`legal_center_rms`两种配方；先定位原生tanh导数与梯度断点，证据支持后才修复。pilot不计验收，选定配方另从相同父状态进行456次新验收更新和下一步恢复证明。保守总截止2026-10-22 15:15:43 UTC（北京时间23:15:43），包含准备与资源等待，不长训、不验证。

新入口：扩展`tools/comparison_run06_runtime.py`、`continue_routefinder_run06.py`、`repair_cada_run06.py`、`queue_comparison_run06.py`。原20份数值源码、作者网络和数据在独立只读快照内，使用原方法隔离CPU环境。CaDA若采用新配方，明确作为扩展适配数值偏离，不声称原作者配方复现。

固定面板保存greedy/采样净效益、共同初解及差额、多选择且合法返仓条件熵、有向路线差异和真实反向传播的策略梯度及参数组梯度。面板梯度观测不执行优化器步，前后恢复模型和RNG。

有限本地收尾进程已启动：身份见`completion_process.json`（启动PID5088，以PID、创建时刻和命令共同识别），日志见`completion_stdout.log`与`completion_stderr.log`。它只等待已有两分支；RF合格后才做一次原子预约与四例验证，再独立重放本轮新路线、回传并生成Excel v5。无需重复启动。`delivery_pending_visual_review.json`出现后须实际查看新增页签预览再完成交付。已有30分钟跟进已改为本轮，结果无变化时不重复通知。

已有AM、POMO、DeepACO、CaR50轮及16例验证保持原结果。Excel v5待本轮结果收尾后生成，v4保留。正式测试关闭；不处理repeat01，不改Ours、数据或物理参数，不提交或推送。
