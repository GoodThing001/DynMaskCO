# attempt05最终续接命令

项目：D:\PyCharm_\MASKCO-Main

批准终端序列策略一次attempt05连续续接。先完成包内准备、实际恢复入口非数值预检；通过后连续补完开发、后半程训练和最终同时间比较，不逐阶段等待转发。本指令覆盖此前attempt05草案的阶段额度分配和剩余数值，数值研究配方不变。当前指导端核对未连接远端、未启动数值工作。

一、入口与继承身份

先读当前AGENTS.md、原终端序列策略合同、本指令，以及C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/terminal_sequence_policy_campaign_20261028/attempt02和attempt04的RESULTS.md、execution.json或origin_execution.json、delivery_accounting.json、失败记录和矩阵。历史attempt01—04保留原状态与原件。

数值恢复源仅为attempt02/remote/outputs；时间起点为attempt04累计账本加本轮600秒指导端工程核对上界。attempt03/04没有新增数值状态，不能据此判定方法失败。

独立准备副本已在D:\PyCharm_\MASKCO-Main\_ts05p：terminal_sequence_development_worker.py、terminal_sequence_development_support.py、terminal_sequence_development_report.py，以及test_development_resume.py、review_accounting.json。该副本已经过6项原恢复/费用接口测试和4项本轮入口测试，共10/10。测试全为合成接口数据，没有读取真实实例/权重、前向、真实拟合、路线评价或搜索；不替代远端真实资产准入。

本轮同时核对并修订了check-only的json导入、当前累计历史/窗口/阶段上限、attempt05归属和报告时间判断。数值策略、特征、损失、Adam、动作支持、采样和原搜索数值函数保持。

二、绝对路径与配置

本次工作区固定为D:\PyCharm_\MASKCO-Main\_ts05；目前尚不存在。以已完整解包的_ts04为只读源码依赖来源，建立_ts05一次，保持内部相对结构，不再解压ZIP、不新增同名第二层、不改Windows设置、不覆盖历史目录。

实际源码目录为_ts05\C-VRP_Cold-chainVehicleRoutingProblem\scripts\static_profit。将_ts05p中的三个development模块覆盖到本次副本同名位置；数值依赖、原策略和resume_accounting使用_ts04实际源码原字节。_ts05p不能作为运行时额外PYTHONPATH依赖，远端必须在本次workspace内导入所有正式模块。

准备入口显式接收绝对workspace参数；所有读写从该绝对根解析，不依赖cwd、不使用Path('_ts05')重新拼根。目录父级在日志重定向前创建。不复制_ts04根下旧execution.json、authorization.json、STATUS.json作为新启动文件；它们仍绑定旧attempt和时间。

恢复资产分别放到：
1. workspace/inherited/attempt02_outputs：attempt02/remote/outputs的实际原件，含completion、continuation_origin、四份checkpoints/512、环境/H缓存、训练记录及14次搜索原件。
2. workspace/inherited/attempt02_execution.json与attempt02_delivery_accounting.json：attempt02对应原件。
3. workspace/inherited/attempt04_delivery_accounting.json：最新零数值准备成本的累计账本。
4. workspace根的environment_plan.json、sources.json、scope.json沿用原固定版本。

_ts04/inherited只有旧接入阶段材料，不能整包改名充当attempt02_outputs。检查点实际源为attempt02/remote/outputs/checkpoints/512/{F9100,F9101,S9100,S9101}.npz；已确认四文件及environments.jsonl、environment_heatmaps.npz存在，但本轮未加载真实权重。

新配置authorization为AUTHORIZED_TERMINAL_SEQUENCE_DEVELOPMENT_CONTINUATION；development_resume.attempt为attempt05，恢复预留600秒，13项inherited_valid_ids按原矩阵锁定。使用准备副本support.bind_deadlines(plan,start)绑定本次实际准备开工UTC，不复制旧日期或部署后重置开工。

三、退出码及实际入口

原tools/terminal_sequence_resume_transport.py仍绑定attempt02、旧ACTIVE和接入恢复器，禁止直接调用其inventory/package/deploy/start或只改外层输出目录。

在本包内适配一个当前development512专用的实际启动入口，明确绑定新local/remote/workspace/session、三个development模块、原数值依赖及当前预算。复用现有传输功能，不建立通用恢复框架。

本目录attempt05_checked_prepare.ps1已用原生子进程回归验证：适配进程非0时不调用测试，并原样返回退出码。可以复用该两阶段入口，参数Python、Workspace、Adapt、Tests均用绝对路径。其调用者及每次后续原生进程调用也必须立即检查$LASTEXITCODE；失败立即退出，不靠最后一项命令的0掩盖前置失败，不仅设置ErrorActionPreference就认为原生失败已传播。适配和测试各有独立日志与.exit文件。

适配成功才运行针对实际副本的受影响回归，回归成功才允许部署，实际远端预检成功才允许启动。不能把_ts04旧六项测试报告当作当前验收。复用本轮已通过的合成数值接口测试，只重跑受路径/入口绑定影响部分，不做性能预跑或机会诊断。

服务器端固定同一解释器、单CPU/线程1、LF脚本，检查实际development入口、模块导入位置、scope、路径和原资产；--check-only必须返回PASS_DEVELOPMENT_ENTRY、next_update=513、继承13项、剩余开发59和最终72，不创建数值输出目录。job必须调用terminal_sequence_development_worker.py，不能落回旧resume_worker的main。ALNS子进程同样使用该development入口的--alns分支。

四、时间预算修订及本轮成本

本次改为从未用训练时间转600秒给收尾，替代旧草案的“实施转收尾”：implementation_s保持10800，training_s由10800改10200，post_s由5400改6000；三阶段合计及全包12小时不变。训练更新、轨迹数量和全部数值调用额度不变。

指导端本轮工程核对、准备副本和无数据回归按600秒实施上界单列一次，同时占端到端与既有续接窗口，不占收尾或数值请求池；已经在_ts05p/review_accounting.json及支持模块HISTORY_TIME中扣入，执行端不能再扣一次，也不能退回attempt04未扣前余额。

本次实际准备开工前累计秒数：端到端10453.853287，实施9711.962104，收尾4854.853287，加载27.901843，等待0.329152，环境47.124053，训练536.353865，GPU保守上界1448.688192。

可用余额：实施1088.037896秒，收尾1145.146713秒，训练9663.646135秒，加载1772.098157秒，等待1799.670848秒，GPU27351.311808秒；原12小时总包剩32746.146713秒，既有续接窗口剩12069.159569秒，两者同时生效，不另给4小时。

配置、工作器保护、support验证和报告器须统一使用这些值。相对attempt02的limits仅允许search_starts=145、online_s=8700、training_s=10200、post_s=6000四项变化，其余全部相同。不能再使用旧草案implementation_s=10200或报告器硬编码训练10800秒。

600秒回收预留包含在1145.146713秒收尾余额中，也从本次窗口截止提前留出，不额外加600秒。在线单元收尾、两次阶段审计及最终下载/报告共享此池，不能重复分配；不足即停止后续启动。新增时间按真实阶段计账，不能把整轮在线时间再算作实施或报告。旧3600秒审阅及attempt03/04历史成本不重复扣、不退款；未知暂停不补造。

五、请求预算和恢复内容

累计请求：准备严格16408237、在线核心30662124、后处理严格594、独立739845、合计47810800；骨干24812。对应剩余183591763、569337876、7999406、7260155、768189200；骨干425188。各池不借用。

累计搜索启动14、有效13，累计上限145，本次最多新增131；在线累计上限8700秒。旧失败512_r101_4902_S9100的47.641672秒和全部费用保留；其逻辑核心已用1329103，单元30000000上限不变，最多再用28670897。

继承四头512参数、Adam m/v、step和环境/动作RNG；继承1024环境、H/B缓存、源计划、16384条训练序列、163840训练动作、2048次更新、13有效开发单元。训练运行保持4；恢复后下一更新513，不初始化头/Adam/RNG。在线argmax不消耗训练RNG。

接入累计10、离线重建17418；离线总上限33802，剩16384仅用于后半程训练。训练总更新4096、总序列32768、总动作327680保持。不重跑接入、环境基线、已完成512训练或13项成功，不调用integrate或prepare_environments。加载允许最多一次原合法train上下文骨干预热，计加载及前向池，不产生新repair或环境。

资源保持单CPU/线程1、树RSS4GiB、共享5090、显存启动准入5120MiB、输出10GiB；不改共享环境或其他任务。

六、连续顺序及唯一重试

包内适配与实际非数值预检通过后只启动一次。允许512_r101_4902_S9100从原初解完整跑60秒一次，不续接或拼接旧47.641672秒。

按原矩阵顺序补59项开发，包括该唯一重试；审计完整72项；然后四头分别从513更新到1024，共新增2048更新、16384训练序列和163840训练动作；锁定唯一1024终点；执行原最终72项。不逐阶段等待转发，开发正负不改配方或终点。

实例仍r101/r201/rc101/rc201；开发搜索种子4900/4901/4902，最终5000/5001/5002；六臂B/F9100/F9101/S9100/S9101/冻结ALNS。各60秒、外层75秒，轮转顺序保持；F9100仍预指定交接单头，F9101训练重复，不集成、不挑最好种子或512终点。继承13项保持attempt02身份，新增归属attempt05；最终72项在本次同环境完成，不借旧批对照分数。

七、最终判定、费用和停止

每头先平均搜索种子，再平均训练种子，最后四实例等权。最终F−B均值≥25U、至少3/4实例改善>1e-7、最差≥−25U、两个F种子各自均值均>0，且矩阵、独立审计和账本完整，才过业务门槛；否则STOP_TERMINAL_SEQUENCE_POLICY_RULE。业务过但F−S<5U时STOP_TERMINAL_REWARD_ATTRIBUTION_RULE。单独报告F−ALNS及品质、距离、制冷费用分解，不以S退化替代F对B的收益。

费用使用attempt04累计加本次新增；本轮600秒工程核对上界只计一次。继承13项只用于结果，不重复入账；失败重试逻辑核心先减旧1329103再核对新增事件；保留全部失败启动成本。attempt01旧r201逐重建明细继续未知，缺失不填0。报告区分数值来源attempt02、零数值准备attempt03/04、指导端核对和attempt05新增。

准备或实际执行再次发生影响可信度的错误、持久化/审计失败、任一资源或预算触限，立即停止后续启动，保存实际状态，零自动重试、零扩额，不在本包内修复重启。无副作用只读查询或终端显示错误只停止并记录该查询，不向健康工作器发送信号；不开周期监控。

完整结束或真正失败后一次总交付。METHOD_FINAL、12原终点、基础16/5/4/4、全部旧STOP与历史原件保持；正式测试、outer-test、CPU资格及108项统一比较关闭；六对比方法不改，监控PAUSED，不提交、不推送。
