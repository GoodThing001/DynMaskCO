# 原生incumbent保存一致性：独立准备与无求解检查

状态：**PREPARED_NO_SOLVE_TESTS_PASS**；**p07未启用**。

隔离源码中的最小修复已准备，C++状态检查10/10、返回一致性拦截检查9/9通过。旧分支可以在受控状态下复现bound不变、原空间向量和目标已变差；修复分支保留原可行最好解，后续真正改善时同步更新向量、目标、可行性指标和bound。

本轮没有构建完整修复版HiGHS库、加载HiGHS模型或运行求解。通过范围是实际源码分支的状态逻辑和独立返回拦截接口，不是完整原生求解器运行资格。

## 隔离实现

|文件|用途|
|---|---|
|source_original/HighsMipSolverData.cpp|原222cce7源码的独立副本|
|source_patched/HighsMipSolverData.cpp|仅应用已批准保存守卫的独立副本|
|native_storage_guard.patch|与前次草案逐字一致的最小补丁|
|source_preparation.json|原/修复实际写入分支、未改的调用方分支及来源记录|
|state_tests.cpp|直接嵌入上述C++分支的无求解测试程序|
|return_consistency.py|独立返回拦截接口，不接入现行运行器|

修复只在原空间可行分支的保存位置增加比较：当前没有可行解，或候选按原目标方向严格更好时，才保存新解及其指标；否则保留旧解。调用方对转换后目标和bound的比较保持原样。没有增加EPS、改变目标、容差、预处理、模型或搜索参数。

原源码、已安装SciPy/HiGHS、公共包装器、准备阶段适配、p06工作器与所有历史原件均未修改。补丁只存在于本目录的副本中。

## C++无求解证据

测试程序从隔离原/修复源码中直接抽取可行保存分支及addIncumbent的实际比较/更新分支，嵌入只含标准C++状态容器的程序。后变换结果是受控输入，未调用postsolve、LP、MIP或Highs类。

10项覆盖：旧缺陷复现；修复后变差候选不覆盖向量/目标/bound/指标；原空间平分稳定保留旧解；真正改善同步更新；非竞争候选不变换；仅回调路径不保存；无已有解时接收可行解；原解无效时不阻止可行替换；目标方向；连续多次候选仍保留最好状态。

执行位置是服务器独占目录：

```text
/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/incumbent_consistency_prepared_20261026/nosolve01
```

只上传一件state_tests.cpp，实际读回字节一致；使用现有/usr/bin/g++ 15.2.0、C++17、-O0/-Wall，未安装软件。编译退出0、耗时1.491390秒；测试退出0、耗时0.003445秒；连接及编译检查墙钟2.258744秒。编译/测试进程绑定CPU1，线程环境为1、GPU禁用；测试程序实际检查自身CPU亲和性。

state_checks.json保存原始编译命令、测试逐项输出和计数；compile.stdout、compile.stderr、test.stdout、test.stderr为回收原件。没有编译完整HighsMipSolverData.cpp或链接HiGHS库，因此不把本结果称为完整修复版HiGHS已通过。

## 返回一致性拦截

`check_returned_incumbent(cost, vector, info_objective, info_valid, runtime_adoption_verified, B_model_objective, native_log_text)`接在原有“同一对象实际运行、采纳消息和目标核验”之后、解码及业务审计之前。

固定本项目的最小化损失/零offset口径，按原1e−7容差核对：

- 原归档成本与实际返回向量的点乘等于有效info目标。
- 点乘目标与最后Solving report中的primal bound一致。
- 返回模型损失不高于已确认可行启动解损失。

证据缺失为NATIVE_RETURN_UNVERIFIED；不一致为NATIVE_RETURNED_INCUMBENT_INCONSISTENT，qualified_for_business_audit=false。将来执行器须保存实际返回向量、日志与原因，停止后续启动；拦截器不生成、不替换任何端点，也不调用路线评价。

9项显式白名单检查全部通过，耗时0.143146秒：

|检查|结果|
|---|---|
|原p06 rc101/1006异常归档|拒绝：最终primal bound与向量不一致，且返回值劣于已确认启动解；向量未修改|
|原p06 r101/1006正常归档|接受；只核对已有模型数组、向量和日志，没有重新评价路线|
|info目标错误|拒绝|
|最终primal bound错误|拒绝|
|info/bound互相一致但劣于启动解|拒绝|
|缺少有效info或运行采纳证据|保持未确认|
|缺少最终bound|保持null，不以0或B填充|
|返回向量不完整|拒绝，不替换|
|1e−7固定容差边界|未放宽|

return_tests.json与return_tests.log保存真实执行结果。只运行指定白名单，没有通用discover。

拦截针对原生模型层一致性，不把模型时刻目标等同于规范业务目标。前次归档中4.865e−7U的模型—业务桥接残差仍单列保留，没有降低标准或重新评价路线。

## 下一次有限验证申请

详见下一次有限验证申请_DRAFT.json及下一次有限验证申请.md，状态DRAFT_PENDING_APPROVAL，enabled=false、registered=false。

建议按两道准入顺序申请：先隔离构建修复版原生绑定并做至多一次指定归档的无求解接入核对；通过后，才允许同八条、同119秒的单次有限求解，额外返回一致性门禁生效。原生完整构建和接入尚未完成；缺少既有构建依赖就停止，不安装或修改共享环境，不回退为原未修复绑定。

本轮无新增求解预算登记；没有p07目录、载荷部署或启动。下一阶段的构建、装模及求解都需要用户明确授权，当前19项检查不能自动启用该申请。

## 计数与边界

新增求解、HiGHS装模/预处理、路线评价、原客户TXT读取、权重加载、前向、训练及在线搜索均0。C++状态测试使用可控数值容器；两条p06归档仅用于返回字段核对，没有生成新客户或物理参数。

p06原件及COMPLETE/UNKNOWN保持。METHOD_FINAL、12终点、基础预算16/5/4/4、冻结对比及全部STOP不变；正式测试关闭、监控PAUSED，无提交推送。准备完成后停止。
