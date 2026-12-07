# 实际入口、记录与回收合同

当前未启用，仅在新短目录适配源码。旧`_es01`、原结果及其费用账只读。

## 入口分工

|模块|实际职责|
|---|---|
|canonical_split_plan.py|继承锁定矩阵，验证CONFIRM/987、检查点、角色、预算和路径；未来授权时从已扣准备时间建立新截止|
|canonical_split_runtime.py|四路线请求池与独立前向计数、单元保护、一次合账、真实记录器和资源守卫|
|canonical_split_bindings.py|保留原ALNS调用与原审计接口；子进程指向plan的实际worker_entry|
|canonical_split_entry.py|正常run及check-only均核验授权和同一预算；按折加载三头，CONFIRM搜索、审计和费用闭合|
|canonical_split_report.py|仅读已存记录，重建生产计数/receipts/聚合账，C−B/C−ALNS和三个训练重复判定|
|canonical_split_execute.py|本地prepare；未来授权run；独立只读observe-existing；证据report|

三个原Split模块保持原字节。B的removed RNG、热图前向、repair、计时锚点、硬约束与严格改善规则沿用原实际实现。所有在线操作、记录输出和接受前独立审计计入同一60秒。外层75秒余量不增加提案或计分时间。

## 同一plan的路径

|对象|路径|
|---|---|
|本地短根|D:/PyCharm_/MASKCO-Main/_ces01|
|远端根|/home/hzeng/project/MASKCO-Main/_ces01r|
|workspace|/home/hzeng/project/MASKCO-Main/_ces01r/w|
|数值原件|/home/hzeng/project/MASKCO-Main/_ces01r/outputs|
|回收暂存|/home/hzeng/project/MASKCO-Main/_ces01r/recovery01|
|manifest|/home/hzeng/project/MASKCO-Main/_ces01r/w/payload_manifest.json|
|未来本地attempt|D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/canonical_economic_split_confirmation_20261102/attempt01|
|解压根|D:/PyCharm_/MASKCO-Main/_ces01/recovered|
|报告输入|D:/PyCharm_/MASKCO-Main/_ces01/recovered/outputs|

远端路径用POSIX字符串/PurePosixPath，Windows来源路径只作本地计划元数据。源、根日志与输出分别解压至`recovered/source`、`recovered/root`、`recovered/outputs`。不会再次拼入`_ces01`或固定旧`workspace`。

依赖包固定为旧execution所登记的`feasible_archive_campaign_20261030/attempt01/payload.zip`。实际装包读取原依赖、复制新模块及原始实例字节，ZIP成员唯一；不解析客户实例，不调用算法。运输身份沿用项目既有manifest/SHA要求，不新增独立校验框架。

## 费用与失败

加载和神经求解在finally保存实际费用、可用history、阶段及原始错误，再形成唯一receipt。ALNS子进程接收真实剩余全局池及同一批准预算，正常、异常和父保护退出均按token只合账一次；未知消耗阻断后续启动。

报告独立比较生产记录计数、receipts和全局聚合账，并核验单元与全局额度。缺生产记录、计数字段或累计启动数时标UNKNOWN/NOT_COMPLETE，金额和启动数均不静默补0；失败前incumbent不作为成功槽位。已知失败费用保留，即使业务不可判也不退款。

早期尚无outputs时，collector仍归档已有根日志、退出与失败信息；源码身份不完整时如实UNKNOWN，报告不因缺目录再次KeyError。任一步回收非零后不再下载或报告；解压、身份、费用或报告失败均使控制入口非零。

shell保留`rc=$?`、`run.exit`及`exit "$rc"`。数值工作器非零向控制入口传播；完整数值与交付但业务STOP可退出0。非零不自动重试，已有attempt、outputs、launch_once或recovery_once不被覆盖。

## 只读观察

观察不向工作器发送停止信号，不重启数值入口。读取连接异常单独记录并使本地观察/交付段非零，不能据此改写工作器为资源触限。既有工作器仍由自身的范围、时钟和资源保护约束。

未来原授权有效且回收尚未开始时，可用新的`observe-existing --attempt <实际attempt>`只读入口继续同一作业，不依赖旧失败文件，不重新准入、不重计截止、不重复成功单元。该入口不自动循环重连；已开始后失败的回收或报告不能由观察入口自动重试。确认窗口已过则停止，不延长原期限。
