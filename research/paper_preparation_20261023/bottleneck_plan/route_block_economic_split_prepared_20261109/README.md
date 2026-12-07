# 经济优先、距离回退的路线块重排与经济Split

固定配方：RBS_FIXED_20261109。准备状态以LOCAL_ACCEPTANCE.json和activity.json为准；数值执行尚未授权。远端依赖、资源、传输及检查点可读性为PENDING。

本包检验：在原60秒内，对C返回的完整有向路线做单块移位，并重新经济Split，经济优先、距离回退是否比原C和只按距离安排候选更有效。全部车辆总净效益、品质、规范连续出库、等待、容量、时窗及回仓口径保持冻结定义，没有车辆启用费。

## 固定比较

38个fold0/train实例，R23、RC15；搜索种子8400/8401；C、D_block、G_block、ALNS，共304项。每个单元独立运行和缓存。神经臂共用f0_r0、训练种子2000、1440步检查点及相同后端，单CPU线程；ALNS仅CPU。区组内循环轮换臂序，每臂在每个位置出现19次。

共同候选池是距离前8个，加剩余候选均匀无放回抽至多8个。G只改变遍历优先级，完整经济评分为正的候选优先，其余保留距离次序。详细定义见RECIPE.md；数学与旧实验候选域区别见DESIGN.md。

## 实际入口与交付

- 唯一本地调度入口：runtime/dispatch.py的run子命令。未来完整工具参数在EXEC_TOOL_REQUEST_DISABLED.json，连续执行说明在CONTINUE_DISABLED.txt。
- 唯一远端数值入口：载荷中的scripts/static_profit/canonical_split_entry.py。调度器负责一次资源准入、载荷传输、实际入口资格、一次加载、304项、独立审计、逐记录费用重建、确认退出、一次封包、下载核对和报告。
- plan_DISABLED.json、matrix_304_DISABLED.csv、recipe_DISABLED.json、scope_DISABLED.json保持禁用。scope状态为DRAFT_NOT_AUTHORIZED。
- CHECKPOINT_MAPPING.json列明本地清单、元数据和远端checkpoint.json许可对象。ENTRY_RECOVERY_CONTRACT.md列明全部路径、阶段截止与失败契约。
- BUDGET.md与REQUEST_BUDGET_DISABLED.json列明整数申请；activity.json累计准备费用，旧专项费用不转入。
- LOCAL_ACCEPTANCE.json汇总人工验收及入口所消费的验收身份；FINAL_REVIEW.md记录入口、8＋8、时钟和预算复核。

## 判定与停止

先在实例内平均两个种子的配对差，再组内等权，最后R/RC各占1/2。RC G−C≥25 U，至少10/15例改善，最差≥−25 U，R G−C≥0，二几何G−D_block>1e−7 U；同时要求304项、审计、费用和回收完整，且实际发生经济优先遍历次序变化。全部满足为DEVELOPMENT_CANDIDATE，完整未过为COMPLETE / STOP_FIXED_RECIPE，证据不完整为NOT_COMPLETE。

任何工程异常、审计不一致、请求/资源保护或68秒外层触限停止后续单元，同一控制器保存失败并回收已有原件。正常局部截止按算法回退。零自动重试、零修复重启、零扩额，不自动改用其他版本。

## 待远端确认

本地验收仅覆盖人工接口和虚拟时钟。服务器Python/JAX/CUDA及项目依赖、共享GPU与单CPU资源、检查点原文件可读性、实际加载和远端传输尚未验证。本轮未连接服务器、未读取实例或权重、未进行真实评价或前向，未创建正式数值输出。

保留METHOD_FINAL、12份终点、16/5/4/4及全部旧STOP。正式测试、统一比较、周期监控、提交和推送关闭。
