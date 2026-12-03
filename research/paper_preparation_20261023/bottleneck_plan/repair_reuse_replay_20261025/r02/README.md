# 保持B决策的repair复用：r02

状态：**NOT_COMPLETE**。新启动器回归1项执行失败，原8项算法测试与真实回放未启动。

## 最小启动器改动

独立新入口为C-VRP_Cold-chainVehicleRoutingProblem/tools/run_repair_reuse_replay_r02.py。磁盘读取已改为shutil.disk_usage(str(out)).free；没有升级psutil、修改公共环境或添加fallback。资源记录、启动器回归、测试和数值工作位于统一异常保存路径。

原repair_route_reuse.py、repair_reuse_replay.py及原8项测试文件与r01源码快照逐字节相同。r01入口未执行，原源码快照、失败原件和成本未覆盖。

## 回归结果与停止原因

新回归调用真实record_resources及JSON写出路径，没有mock磁盘接口，没有读取原实例或B_logits。标准库磁盘读取已返回，后续资源字典直接读取os.environ['CUDA_VISIBLE_DEVICES']时因子进程中不存在该键而触发KeyError。资源记录假定该环境键存在，这是本次启动器实现的遗漏。

resource.json尚未写出；因此完整资源采集与JSON回归未通过，不能称资源预检通过，也不能据此认定GPU启用。错误发生时没有模型/GPU库调用。原始回归堆栈在launcher.log，外层堆栈在launcher_failure.log，阶段、退出码和耗时已自动保存于process_completion.json。

|项目|本批实际|
|---|---:|
|新增启动器回归|1项，失败|
|原8项算法测试|0/8|
|真实输入预检|未启动|
|逐步等价repair|0/32|
|计时repair|0/96|
|源状态/新结果独立审计|0/0|
|路线请求|0|
|权重读取/前向/训练/外层搜索|0|

计时、提速、等价性和审计结果均未产生，保持null，不填0。方法有效性未作判断。本批没有修复后重试、继续算法测试、读取真实缓存、调整R实现或扩大额度。

## 成本分账

|批次|失败阶段|记录耗时|数值回放|
|---|---|---:|---|
|r01|资源记录中的psutil磁盘接口|1.668669s（工具shell包含语法解析和启动）|未启动|
|r02|真实资源/JSON回归的环境键读取|0.943289s（启动器总墙钟）|未启动|

r02回归子进程墙钟0.918263s；它包含在启动器墙钟内，不能重复相加。两批测量边界不同，未拼成统一性能数值。资源与数值额度不退款或重置，失败尝试分别保留。

## 原定方案与缺项

r02仍登记原16上下文、原H、原B/R次序、32次逐步等价及96次计时修复。单repair≤2000请求，全流程≤250000，测试≤300s、真实回放及后处理≤900s、总≤1200s；门槛不变。缺项见missing_work.json。

全部逐步等价和独立审计没有执行，因而不存在可交付的原始配对耗时、speedup或路线核验证据。不能将启动器故障解释为R方法无效或满足继续条件。

METHOD_FINAL、12终点、预算16/5/4/4及既有STOP保持，validation新增0，正式测试关闭，监控PAUSED；无远端部署、提交或推送。按任何错误立即停止、零自动重试规则结束本批。

本批已执行一次：

```text
python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/run_repair_reuse_replay_r02.py
```

该目录保持原件，不可重复启动。
