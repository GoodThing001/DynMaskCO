> **r01已结束：NOT_COMPLETE。** 第一池已审计端点保存后，金额字段契约缺失触发KeyError；其余七池未启动。报告见扩展结果目录route_pool_recombination_20261026/r01/RESULTS.md。原载荷保留，不修复重启。

# 同轨迹路线池重组 P1：独立执行

用户批准八池各一次9秒原生求解及1秒原始返回预留。P0输入、池列顺序、原生选项、金额及继续门槛逐字节继承；P2未授权。

本地结果目录为扩展内`results/static_delivery/route_pool_recombination_20261026/r01/`，远端为原5090项目`research/route_pool_recombination_20261026/r01/`。两处独占，不覆盖历史批次。固定CPU1、数值线程1、GPU关闭，整个自有树RSS≤4GiB；一次RAM≥4GiB、磁盘≥1GiB准入，不等待、零重试。

`payload/source/route_pool.py`直接复制P0接口。`isolated_core.py`、采纳解析、返回一致性门和固定骨架成员判断模块复制p07原件。新工作器使用集合划分装模接口，不使用旧固定骨架MILP装模接口。返回解的业务审计检查100客户精确覆盖及全部冻结约束；原p07骨架只用于改善组合的事后成员说明，不限制本池可行域。

新集成检查6项PASS（`integration_tests.json/log`），CPU0、线程1、GPU关闭；不读取真实实例、不加载原生绑定、不调用求解器/路线评价。原P0九项接口检查及p07原生身份记录继承，不重复执行。

`payload_files.json`锁定30件、9,168,305字节，包含八池、八模型、两个原身份/上下文文件、授权执行单及独立源码/Shell，无凭据。配置和原件由`build_payload.py`一次生成，原准备包不修改。实际上传前的字节名单与命令另存结果目录。

执行入口：`python -B C-VRP_Cold-chainVehicleRoutingProblem/tools/route_pool_P1_transport.py execute`。上传后实际文件逐件读回比较，job.sh要求无CR/BOM且末尾LF，执行bash -n。实际预检只导入模块、读取固定八池与模型、核对依赖/路径和隔离绑定身份，不装模、不求解、不读取原始客户TXT。资源准入在启动器中仅一次执行。

部署/导入/准入≤120秒；单池装模/提交≤5秒；求解及原始返回≤10秒，原生9秒；资格/审计/导出≤20秒。执行保护360秒，回收报告120秒，端到端600秒。阶段余量不能延长任何求解。严格和独立请求各800、新完整状态8，原B30/B60不重复审计；唯一实际返回向量先保存，再核验实际采纳和返回一致性，最后解码/审计。失败停止后续池，不以B30替代。

完整八项后按实例内双种子、再四实例等权计算R30−归档B60；全部R30不劣B30、均值>0U且至少3/4实例均值>1U才可申请P2。缺失为null，工程/资源/资格失败NOT_COMPLETE，完整而业务未过则STOP_FIXED_30S_ROUTE_POOL_RULE。METHOD_FINAL、12终点、16/5/4/4、原STOP及正式测试关闭/监控PAUSED保持。
