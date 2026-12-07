# 987项规范经济Split：执行前核对

2026-11-02。**PASS_METADATA_ONLY_RUNTIME_ADAPTATION_REQUIRED**。

987项矩阵、12份检查点的本地元数据、角色映射及预算算术通过。新987项工作器尚未实现或测试，远端资格未核验。本目录不构成启动授权；真实路线评价、加载权重、前向、训练、搜索及远端连接均为0。

## 可直接继承的内容

- [matrix_987_DISABLED.csv](matrix_987_DISABLED.csv)：S_C 423项、B 423项、ALNS 141项。报告标签C对应求解参数S_C，不能向旧算法传入C。
- [checkpoint_mapping.json](checkpoint_mapping.json)：12份1440步检查点，逐份比对本地checkpoint.json、repeat03目录清单、训练角色和完整训练实例集合。未读取权重；远端文件当前是否存在及字节身份未验证。
- [budget_arithmetic.json](budget_arithmetic.json)：逐池分配、余量与时间算术。
- [metadata_check.json](metadata_check.json)：元数据核对结果。
- [check_metadata.py](check_metadata.py)：仅使用标准库读取归档元数据并生成未启用清单，不导入项目算法；输出已存在时不覆盖。

|折|验证几何|实例数|检查点|训练种子|来源|单元数|
|---|---|---:|---|---|---|---:|
|0|C2|4|f0_r0/r1/r2|2000/2010/2020|repeat02|84|
|1|R|23|f1_r0/r1/r2|2100/2110/2120|repeat02|483|
|2|RC|15|f2_r0/r1/r2|2200/2210/2220|repeat03|315|
|3|C1|5|f3_r0/r1/r2|2300/2310/2320|repeat03|105|

三搜索种子为7300/7301/7302。保留旧未启动B矩阵的行顺序，删除S_D，将S_H对应槽位改为S_C；所有槽位新建身份、enabled=false、authorization=NOT_AUTHORIZED。每个实例/搜索种子有三训练重复的B与S_C，以及唯一ALNS。折连续，可按折加载三份模型，每份只加载一次。

各折train预热上下文为f0/r101、f1/rc101、f2/c105、f3/c205；已核对其属于相应折train。未来预热只用于加载资格和编译，不能产生选版指标。

## 累计预算

|池|逐单元及12次加载分配上界|总上限|未分配余量|
|---|---:|---:|---:|
|准备严格|240000|1000000|760000|
|核心严格|11703000000|11703000000|0|
|收尾/后处理严格|19838700|20000000|161300|
|独立复算|27507000|28000000|493000|
|前向尝试|12690024|12700000|9976|

全流程路线请求上限11752000000，等于前四池之和，前向不加入。余量不授权增加单元、加载或接入。每个神经单元的8000独立复算额度还需覆盖收尾独立评价，不能另行漏计。加载最多12次×600秒、每次最多2前向/20000准备严格/1000独立；不重跑原四上下文接入。

在线59220秒；单元外层74025秒；本地准备3600、上传及准入3600、加载7200、后处理/回收/报告7200秒，合计95625秒，低于108000秒总保护。后处理7200内固定工作器审计最多5400，回收报告最多1800；worker截止必须比delivery截止早1800秒，不能用搜索占掉收尾预留。

准备与执行分开授权时，实际准备耗时另列扣入108000秒，审批等待单列为日历等待；激活时不得重新获得完整30小时。不能继承原2026-11-02绝对截止时间，也不能因换进程重新起算。实际预算是否足以完成全部任务仍未经运行证明。

## 必须适配的真实入口

|位置|已确认行为|新专项处理|
|---|---|---|
|_es01/runtime/economic_split_entry.py:25|check硬编码380/1410/1790及旧授权、预算；真实run分A/B并自动做接入|新增独立CONFIRM阶段987项，无A阶段、无接入、无S_H门槛；正常启动也必须检查计划|
|同文件:67、301|加载保护13次/7800秒；run依赖预接入已加载r0，只在B循环加载r1/r2|改为每折r0/r1/r2各加载一次，最多12次/7200秒，离折释放，不跨折往返|
|_es01/runtime/split_search.py:95|仅接受S_C/S_D/S_H|内部保留S_C；仅报告display_arm为C|
|_es01/runtime/economic_split_runtime.py:15|全局LIMITS为旧1790项额度；run使用Pools()默认值|新父工作器、ALNS子进程、合并和报告绑定同一987项预算|
|_es01/runtime/economic_split_report.py:54及split_reporting.py|读取A/B、固定1790和S_H判定|新报告只读CONFIRM、987项、S_C−B与S_C−ALNS，并正确处理共享ALNS和训练重复|
|_es01/runtime/build_execution.py:12|原attempt、旧scope ACTIVE、旧时间与session写死|新增disabled准备构建入口；不得调用原构建器生成新任务|
|_es01/observe_existing_job.py与summarize_delivery.py|硬编码旧attempt；观察器还依赖旧delivery_failure.json|新观察/报告从显式plan、attempt、short参数取路径，不借用旧失败恢复专用入口|
|_es01/runtime/economic_split_execute.py:47|make_job绑定economic_split_entry.py；主体同时准备/连接/启动|独立本地prepare-only与未来授权run入口；不能把deploy_and_run当作准备工具执行|
|同文件:17、157|collector创建唯一recovery01并按outputs/source/root打包；本地解压至short/recovered|保留明确路径合同，按存在的原件收集；早期失败无outputs时也应回收根日志，报告保持NOT_COMPLETE|
|同文件末尾|CLI调用deploy_and_run但没有按返回状态显式设置进程退出码|新CLI传播实际工作器非零退出码；交付失败必须非零；正常数值完成但业务STOP允许0|
|entry.py:67、158与report.py:32|部分生产记录只在成功路径保存；失败receipt可能没有对应producer文件|新复制入口在finally保存失败实耗与已有history，报告缺件时列UNKNOWN而不二次KeyError；ALNS未知实耗仍停止|

原job.sh原始字节确认LF、无BOM，shell有rc=$?及exit "$rc"。这只验证旧脚本静态合同，不代表新脚本或远端依赖已通过。

## 路径和载荷

拟定本地短目录D:/PyCharm_/MASKCO-Main/_ces01，远端根/home/hzeng/project/MASKCO-Main/_ces01r，workspace为其/w、outputs为其/outputs、recovery为其/recovery01。本地实际解压目录为_ces01/recovered，原件应位于recovered/outputs、recovered/source、recovered/root。

沿用原execution.json记录的dependency_payload：feasible_archive_campaign_20261030/attempt01/payload.zip；本次只读目录清单确认其中没有与待替换的economic_split_entry/runtime/report和split_reporting同名冲突。不能随意改用旧economic_split载荷，否则原add函数可能拒绝同名不同字节。新载荷也必须在本地按真实装包逻辑检查一次。

旧依赖成员按拟定短路径计算的最长解压路径为162字符；新生成文件与回收路径需在新载荷准备后核对。远端路径在Windows构建时用PurePosixPath或已确认的POSIX字符串，不用Windows Path生成服务器反斜杠路径。

## 历史成本与资格

旧经济Split专项实耗保持：准备严格31199、核心严格492179866、收尾/后处理严格715456、独立1432660，全流程494359181；前向360042另列。它们不扣入新专项，也不退款转成新余额。新专项自身实际准备与失败成本需累计，不能重置。

原STOP、METHOD_FINAL、12终点、16/5/4/4、DATA_ADMISSION_NOT_MET不变。新方案仍是历史可见几何上的条件性研究。当前只有元数据和预算核对通过；新入口回归与远端依赖、资源、检查点文件资格待完成。下一步应执行本地适配与无数值验收，不能直接启动987项。
