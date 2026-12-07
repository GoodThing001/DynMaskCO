from pathlib import Path,PurePosixPath
import json,sys
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P/'runtime'))
from rbs_budget import GLOBAL,STAGES,CELL,POST,STATE_LIMIT,ARMS
from canonical_split_plan import TOKEN,TIME_LIMITS
def read(n):return json.loads((P/n).read_text(encoding='utf-8'))
def text(n,t):(P/n).write_text(t,encoding='utf-8',newline='\n')
def save(n,x):text(n,json.dumps(x,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
plan=read('plan_DISABLED.json');old=read('HISTORICAL_COST_BASIS.json')
save('REQUEST_BUDGET_DISABLED.json',dict(status='DISABLED',global_limits=GLOBAL,stage_limits=STAGES,cell_limits=CELL,
    post_limits=POST,state_limits=STATE_LIMIT,load_operation_limits=dict(prep_strict=20000,independent=1000,forward_attempts=2),
    real_calls_during_preparation=0,source='runtime/rbs_budget.py; identical integers are in plan_DISABLED.json'))
lines=['# 时间与请求预算申请','', '状态：DISABLED；本轮不启用数值预算。准备耗时见activity.json。','',
 '## 墙钟保护','', '|阶段|上限秒|','|---|---:|']
for label,key in [('准备与人工验收','preparation'),('传输、资格、加载/JIT','transport_load'),('304×60名义计分','online_nominal'),
 ('304×8单元附加保护','cell_outer_additional'),('远端审计与费用重建','remote_audit'),('封包、下载、本地报告关账','local_recovery_report'),('其他控制共享余量','shared')]:
 lines.append(f'|{label}|{TIME_LIMITS[key]:,}|')
lines+=['|总计|36,000|','', '68秒包含60秒搜索及该单元收尾。2432秒不与68秒重复相加。资格、传输和实际加载共用1800秒；工作器进入时建立本机硬截止，跨机只传剩余秒数。928秒共享余量只使用一次，不自动冲抵阶段超额。',
 '','启动前保留304×68及未用资格/加载与7200秒收尾。每单元前保留剩余项×68及未用审计、回收预留。远端分配先扣本地3600秒，并留60秒退出/传输衔接；两者是预留而非额外费用。失败仍沿同一次调度停止确认、一次封包与回收。',
 '','准备累计和执行新增活动相加；本地控制覆盖的远端时间不再相加。未知实耗保持UNKNOWN，有证据的上界另列扣账。审批空闲单列，不计活动。后续接入工作进入新execution_activity_once.json，不能从零开始。',
 '','## 单元整数保护','', '|臂|核心严格|单元收尾严格|在线独立|前向尝试|后处理状态|后处理严格|后处理独立|','|---|---:|---:|---:|---:|---:|---:|---:|']
for a in ARMS:
 c=CELL[a];po=POST[a];lines.append('|'+a+'|'+'|'.join(f'{v:,}' for v in [c['core_strict'],c['post_closing_strict'],c['independent'],c['forward_attempts'],STATE_LIMIT[a],po['post_closing_strict'],po['independent']])+'|')
lines+=['','一次加载另外限准备严格20,000、独立1,000、前向2；它们占用下表load阶段池，不另加到总池。','',
 '## 阶段及全局整数','', '|阶段|准备严格|核心严格|收尾/后处理严格|独立复算|前向尝试|','|---|---:|---:|---:|---:|---:|']
keys=['prep_strict','core_strict','post_closing_strict','independent','forward_attempts']
for stage,limits in list(STAGES.items())+[('GLOBAL',GLOBAL)]:lines.append('|'+stage+'|'+'|'.join(f'{limits.get(k,0):,}' for k in keys)+'|')
lines+=['',f"四个路线请求池总计 {GLOBAL['total']:,}。前向尝试单列；训练0。准备人工接口未调用真实评价，因此本轮真实请求扣账为0。",'',
 '计数语义：task.route接口请求按phase入池一次；direct_model_requests是直接严格计算入口，亦按phase入池一次。route_requests+direct_model_requests对应严格池消耗；cache_hit+cache_miss=route_requests；strict_actual=cache_miss+direct。命中/未命中/底层计算是分类，不再加入请求总量。SequenceOracle内部查询命中单列，未进严格接口就不冒充严格请求。独立复算和前向分别计数。失败生产记录保留当时的已发生消耗。',
 '','阶段和单元保护都由同一个rbs_budget.py供父进程、ALNS子进程及报告器消费。全局=各阶段加总；在线=76×四臂单元保护之和。每个池单独停止，不跨池借用。',
 '','## 旧OFS完整批次的费用依据','', '以下来自380条既有搜索收据及cell_metrics_and_costs.csv，仅作工程依据，不重新计分。每臂76项。','',
 '|旧臂|核心总量|核心单元最大|在线独立总量|独立单元最大|前向总量|前向单元最大|后处理状态最大|','|---|---:|---:|---:|---:|---:|---:|---:|']
for a in ('C','P','E','J','ALNS'):
 b=old['by_arm'][a];values=[b['total']['core_strict'],b['maximum']['core_strict'],b['total']['independent'],b['maximum']['independent'],b['total']['forward_attempts'],b['maximum']['forward_attempts'],old['post_by_arm'][a]['maximum_states']]
 lines.append('|'+a+'|'+'|'.join(f'{v:,}' for v in values)+'|')
lines+=['','旧搜索收尾单元最大42次；旧后处理单元严格/独立最大3890次，状态最大99。基础核心保护15,000,000是旧最大4,795,352的约3.13倍；基础独立8,000、前向15,000仍是工程保护，不是物理最坏界。新D/G追加的组合上界见DESIGN.md。',
 '','旧OFS加载：准备严格1955、独立36、前向2。其380搜索全部完整，无本批继承搜索或失败搜索；旧整包严格核心834,619,140、收尾/后处理913,966、独立1,828,778、前向588,391。旧累计活动28,505.51468779998秒保持旧身份；转入本包费用0、结果0、剩余额度0。旧分臂后处理和逐项明细完整保留于HISTORICAL_COST_BASIS.json。',
 '','## 预算用途限制','', '请求数只是停止保护。缓存访问和实际计算不能重复相加；排列表达的组合上界不能替代完整审计成本。阶段触限或剩余不足时停止，不压缩60秒、不削减审计、不挪用回收预留。']
text('BUDGET.md','\n'.join(lines)+'\n')
cp=plan['checkpoints']['f0_r0'];remote=PurePosixPath(cp['remote_directory'])
save('CHECKPOINT_MAPPING.json',dict(status='LOCAL_METADATA_ONLY_REMOTE_PENDING',checkpoint=cp,
    catalog_local=plan['checkpoint_catalog_source'],catalog_payload_member='checkpoint_catalog.json',
    catalog_remote=plan['paths']['workspace']+'/checkpoint_catalog.json',checkpoint_directory=str(remote),
    scope_checkpoint_artifact=str(remote/'checkpoint.json'),metadata_local=cp['local_metadata'],
    shared_resolver='runtime/canonical_split_entry.py:checkpoint_record -> experiment_scope.checkpoint_metadata',
    weights_loaded_this_turn=False,remote_readability='PENDING',source_payload=plan['dependency_payload'],
    additional_required_members=['C-VRP_Cold-chainVehicleRoutingProblem/configs/static_delivery/publication_model_v1.json',
        'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json',
        'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_scientific_freeze_20261021/FREEZE_LOCK.json',
        'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py','C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/experiment_scope.py']))
py=r'D:\AA_Py\A_Anaconda\python.exe'
cmd=f'& "{py}" -B -X utf8 "{P / "runtime/dispatch.py"}" run --prepared "{P}" --authorized {TOKEN}'
request=dict(cmd=cmd,sandbox_permissions='require_escalated',workdir=plan['project'],
    justification='在另获明确数值授权后，只运行本固定路线块重排经济Split包一次；完成原服务器资格、加载、304项、独立审计、费用闭合与回收，失败即停止，不重试、不扩额。',
    yield_time_ms=10000,max_output_tokens=4000)
save('EXEC_TOOL_REQUEST_DISABLED.json',request)
text('CONTINUE_DISABLED.txt',f'''状态：PREPARED_NOT_AUTHORIZED。本文件是未来命令，不是本轮数值启动授权。

工作区：{plan['project']}
准备包：{P}
配方：RBS_FIXED_20261109；四臂C/D_block/G_block/ALNS；38例fold0/train、8400/8401，共304项。
检查点f0_r0，训练种子2000、1440步；许可对象：{remote / 'checkpoint.json'}

只有随后明确批准本固定包单次执行后，执行端才能调用下述对象。
使用exec_command的完整参数对象：{P / 'EXEC_TOOL_REQUEST_DISABLED.json'}
必须保留sandbox_permissions="require_escalated"及workdir；这是工具结构化参数，不是PowerShell选项或环境变量。
审批拒绝或不支持则记录APPROVAL_BLOCKED并停止，不能回退默认沙箱或更换通道。
不设置通用Python前缀批准，不改变全局权限、代理或防火墙。

唯一调度命令（一个完整命令）：
{cmd}

已有人工验收在源码及固定计划未改变时直接复用；调度器读取LOCAL_ACCEPTANCE.json核对已验收身份，不重复人工测试。
不再调用prepare，不直接调用数值entry，不单独启动ALNS，不创建第二套调度器。
若exec_command返回session_id，只以write_stdin等待同一会话；不得重新调用run命令。
调度器独占建立execution_activity_once.json、authorization_once.json和新结果目录；任何既有批次/启动记录均拒绝覆盖，不换目录重试。

连续流程：
1. 继承activity.json原始精度的累计准备扣账，启动连续perf_counter活动计时；读取已批准固定计划和本地验收身份。
2. 一次连接原.vscode/sftp.json配置的服务器；不打印凭据。一次资源准入，记录CPU/GPU共享负载，不排队、不临时安装依赖。
3. 维持项目层级传输原依赖和新模块，上传新载荷；实际远端解释器核对真实入口、配置、fold、FREEZE_LOCK、checkpoint_catalog与checkpoint.json/weights.npz可读性。
4. 单次启动自有tmux/工作器，按已批准剩余秒数设独立硬截止。一次实际加载/JIT及既定预热；成功后同工作器继续矩阵。
5. 固定顺序完成304项：各臂独立60秒，D/G仅前8次B接受机会之后运行最多0.5秒增量，G评分截止为t_C+0.15秒。单元外层68秒。池、种子、算法及门槛不改。
6. 独立后处理审计及逐生产记录费用重建；完整证据才形成业务判断。工程异常/审计失败/硬保护触发停止下一单元，保留首个失败和当前消耗。
7. 确认自有工作器退出，最终原件落盘后封包一次；下载、成员核验、回收报告、配对统计及累计费用关账。必要恢复连接仅用于停止确认与回收，不重启数值。
8. 回收/费用不完整为NOT_COMPLETE；完整未过门槛为COMPLETE / STOP_FIXED_RECIPE；全部研究门槛和经济优先实际暴露满足才为DEVELOPMENT_CANDIDATE。

远端Python：/home/hzeng/envs/MASKCO_env/bin/python
远端项目：/home/hzeng/project/MASKCO-Main
远端入口：{plan['worker_entry']}
远端输出：{plan['paths']['outputs']}
远端封包：{plan['paths']['recovery']}/evidence.zip
本地批次：{plan['paths']['local_attempt']}
本地回收原件：{plan['paths']['local_recovered']}
报告：本地批次/report/RESULTS.md、summary.json、paired_by_case.csv、cell_metrics_and_costs.csv、matrix_status_304.csv。
累计执行账：本地批次/activity_close.json及准备包/execution_activity_once.json。

总保护36000秒包含本轮全部准备。准备扣账见activity.json，未来可用=36000−累计已用。
传输/资格/加载共1800秒；304×60=18240秒；单元附加2432秒；远端审计3600秒；封包/下载/报告共3600秒；其他共享928秒。
始终保护7200秒审计与回收，阶段上限及全局上限同时生效，预留不重复扣账。
整数请求池、单元及阶段额度以plan_DISABLED.json和REQUEST_BUDGET_DISABLED.json为准；不跨池、不扩额。
不够容纳剩余矩阵×68及必要收尾就停止启动，失败原件仍在回收预留内处理。

零数值重试、零修复重启、不重跑成功单元、不补种子、不自动追加版本。
METHOD_FINAL、12终点、16/5/4/4及历史STOP不变。正式测试、统一比较、周期监控、提交、推送关闭。
''')
text('ENTRY_RECOVERY_CONTRACT.md',f'''# 实际入口、资格与回收契约

## 绝对路径

|对象|路径|
|---|---|
|本地Python|{py}|
|本地调度|{P / 'runtime/dispatch.py'}|
|禁用计划|{P / 'plan_DISABLED.json'}|
|未来授权记录|{P / 'authorization_once.json'}|
|未来执行活动账|{P / 'execution_activity_once.json'}|
|远端项目|/home/hzeng/project/MASKCO-Main|
|远端Python|/home/hzeng/envs/MASKCO_env/bin/python|
|独占远端根|{plan['paths']['root']}|
|远端工作目录|{plan['paths']['workspace']}|
|工作器|{plan['worker_entry']}|
|获批计划|{plan['paths']['workspace']}/execution.json|
|获批scope|{plan['paths']['workspace']}/scope.json|
|检查点目录|{remote}|
|scope许可对象|{remote / 'checkpoint.json'}|
|工作器catalog|{plan['paths']['workspace']}/checkpoint_catalog.json|
|远端输出|{plan['paths']['outputs']}|
|远端日志、退出码|{plan['paths']['root']}/run.log、run.exit|
|远端打包|{plan['paths']['recovery']}/evidence.zip|
|本地批次|{plan['paths']['local_attempt']}|
|本地回收|{plan['paths']['local_recovered']}|

Windows本地路径使用Path；远端地址使用PurePosixPath。脚本UTF-8/LF，Python始终-B -X utf8。启动与加载按真实目录解析，不依赖调用者工作目录。catalog作为载荷根成员，资格和加载共用checkpoint_record→checkpoint_metadata，冻结加载器不修改。

## 资格、加载与资源

未来调度读取原连接配置，凭据不输出。唯一资源准入检查原5090 GPU空闲显存≥5120MiB、可用RAM≥4GiB、磁盘≥10GiB；从允许CPU中选一个逻辑CPU，记录共享GPU实际设备与负载，不清空其他作业。真实远端依赖导入由preflight_command完成，未通过直接停止。

taskset和单线程环境在数值库导入前生效。神经工作器JAX_PLATFORMS=cuda、CUDA_VISIBLE_DEVICES为获准共享GPU，XLA预分配关闭；ALNS子进程仅CPU。不能将本批表述为全部方法纯CPU。

调用链：dispatch.execute→资源准入及preflight→tmux job.sh→canonical_split_entry.main/run→一次load→Backend.solve→solve_neural→block_search.run_online_cell→原C→block_core.refine。ALNS由同一工作器唯一子分支启动，父子使用同一rbs_budget整数。

准入只检查依赖、原配置与角色、清单及检查点元数据/可读性；实际权重加载和两次既定预热前向只发生在正式工作器load。加载失败也保存已知计数与原异常，不能另起加载测试后重启。

## 时限与完成状态

本地活动从execute入口开始，包含计划、连接、传输、等待自有工作器、回收和报告。1800秒传输/资格/加载共用；实际工作器进入时建立perf_counter硬截止，跨机器传剩余秒数。搜索60秒、单元68秒、矩阵外层附加2432秒、远端审计3600秒、本地打包到报告3600秒以及共享928秒同时受36000秒累计保护。

正常局部/全局算法截止返回已有合格incumbent。请求池、资源保护、68秒、程序异常和独立审计不一致都传播，停止下一行。controller_status.json是单元完成的权威状态；已保存候选不等于完成，超时不能先计成功后继续。

生产者load/search/post独立写收据，汇总receipts.jsonl再逐项与原件重建；请求、缓存、直接计算、底层尝试、独立复算和前向分别核对。缺失为UNKNOWN。decision为NOT_COMPLETE、非零退出、费用无法重建或回收未闭合时，整体不能COMPLETE。

## 退出、封包、回收

run.exit是工作器结束依据。异常分支仅管理本批owned.pid对应的进程组，校验命令和进程组身份后TERM并确认退出；关闭SSH不等于退出。无本批部署则回收NOT_APPLICABLE；已部署但无数值输出仍可回收部署/启动原件，不伪造成数值结果。

确认退出与最终状态/费用落盘后，collector只创建一次recovery目录及evidence.zip。archive成员和包外传输回执分开。下载后finalize_delivery核对成员及身份，保留包内最终状态；不静默覆盖任何已回收目录或成员。

collector、下载、核对、报告共用本地3600秒，不重置。远端审计与本地回收总预留7200秒在线不可借用。失败回收仍属同次控制器，不是数值重试。first_error、worker_error、numerical_exit、recovery_error和最终费用状态分别保存。

远端资格仍为PENDING；本轮仅人工替身验收此调用链。
''')
print('DISABLED_DOCS_WRITTEN')
