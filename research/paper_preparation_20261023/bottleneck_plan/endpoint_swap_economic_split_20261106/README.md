# 规范经济Split首末客换位：独立开发批次

本包采用新授权 `AUTHORIZED_ENDPOINT_SWAP_SPLIT_304_ONCE`，研究范围仅限 fold0/train 的 38 例 R/RC、搜索种子 8200/8201、C/T/F/ALNS 四臂共 304 项。`plan_DISABLED.json`、`scope_DISABLED.json` 和 `matrix_304_DISABLED.csv` 是本批固定输入；调度器在单次资格通过后生成独立 ACTIVE scope 与执行计划，不覆盖禁用输入或历史批次。

每项共享 60 秒截止。C 复用已完成 987 项的 S_C 规范拼接与严格经济Split；T 在每段原顺序之外最多预选一条首两客或末两客相邻换位，经严格评价后联合选择边界；F 先固定 C 边界，再对选中路线做同样换位。预选只使用有向仓库往返与整段里程，真实净效益、可行性和接受前整解审计仍由冻结评价器决定。ALNS 为同批冻结 60 秒基线。实例×种子区组按 C/T/F/ALNS 每区组轮换首臂，四臂各 76 项。

唯一执行入口为 `runtime/canonical_split_execute.py run --prepared <本包绝对路径> --authorized AUTHORIZED_ENDPOINT_SWAP_SPLIT_304_ONCE`。控制器使用原服务器、`/home/hzeng/envs/MASKCO_env/bin/python`、单CPU线程与共享5090资格，远端独立根为 `/home/hzeng/project/MASKCO-Main/_ess01r`，本地数值原件回收为 `D:/PyCharm_/MASKCO-Main/_ess01/recovered`。冻结 f0_r0 检查点来自 repeat02，训练种子2000、1440步；加载在唯一工作器内完成。正式数值输出为 `C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/endpoint_swap_economic_split_20261106/attempt01`。

36,000 秒连续墙钟从 `activity.json` 的准备起点计算；准备与接入合计上限5,400秒，304项在线名义18,240秒，最后5,400秒预留独立审计、回收和报告。严格请求池、独立复算与前向上限写入 `runtime/canonical_split_runtime.py`；任一资格、阶段或单元保护触限即停止后续单元。数值只启动一次，不补跑或重启。

无真实数据验收覆盖定向换位、原段不可行而变体可行、T/F边界差、截止保留、304项配对门槛、实际入口失败收据及人工打包下载快照，记录在 `preparation_accounting.json`。服务器资格、真实加载、304项、审计、费用和回收均由本批调度器继续完成。本批开发门槛仅支持提出独立确认；METHOD_FINAL、12份终点、16/5/4/4及历史STOP保持，正式测试和周期监控关闭，无提交或推送。
