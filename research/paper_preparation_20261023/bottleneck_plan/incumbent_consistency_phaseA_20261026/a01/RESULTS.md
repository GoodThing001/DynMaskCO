# 修复版原生绑定：阶段A隔离构建与无求解接入

状态：**PASS_PHASE_A_NO_SOLVE**。本批仅执行完整隔离构建及指定第一条归档的无求解接入，阶段B未启用，p07未启动。

## 构建与来源

构建身份：`222cce7+storage_guard_v1`。完整源码取自[HiGHS固定222cce7归档](https://codeload.github.com/ERGO-Code/HiGHS/tar.gz/222cce7)，原`HighsMipSolverData.cpp`与已审查原件逐字节一致，隔离副本仅替换为已准备的保存守卫版本。十项C++状态检查与九项返回一致性检查继承[原准备记录](../../incumbent_consistency_prepared_20261026/README.md)，未重复执行。

使用原环境Python3.10.19、SciPy1.15.3、既有pybind11 3.0.4和g++15.2.0。现有CMake/Ninja构建完整静态库，再以同一固定源码中的`src/highs_bindings.cpp`构建独立`_core`扩展；没有构建CLI、运行求解器或安装包。绑定来源与[SciPy1.15.3原构建入口](https://github.com/scipy/scipy/blob/v1.15.3/scipy/optimize/_highspy/meson.build)对应；本隔离产物采用独立CMake构建，不冒充原SciPy发布二进制。

生成的版本元数据为1.8.0、base githash为222cce7；修补身份由本记录、补丁、编译命令及产物摘要共同明确。独立适配器与既有适配器的唯一代码差异为绑定导入映射，共享包装器和site-packages未修改。

远端隔离根目录：`/home/hzeng/project/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/research/incumbent_consistency_phaseA_20261026/a01`。

## 时间与资源

一次资源准入通过：可用RAM 164.354GiB，磁盘空闲222.020GiB。自有构建、编译器及读回进程均限制CPU1，数值线程1，GPU关闭；观测峰值树RSS 1292.035MiB，保护上限4GiB。

| 阶段 | 退出码 | 墙钟秒 |
|---|---:|---:|
| configure | 0 | 8.251822 |
| native_compile | 0 | 599.397130 |
| binding_compile | 0 | 74.006424 |
| submission_readback | 0 | 0.527385 |

阶段A主墙钟682.290547秒，上限1800秒；装模/提交/读回子阶段上限60秒。首次准入至构建启动准备墙钟213.209732秒，回收1.306526秒；含准备、回收和本地报告的端到端墙钟923.023742秒。准备与回收单列，不借用阶段B额度。

## 无求解接入证据

指定上下文：`r101_1006_wall60_U_iteration1071`。原归档模型为9279列、18320行；原矩阵68530个非零项，原生按既定阈值忽略1925项后保留66605项。成本、边界、整数属性、列映射及规范化矩阵核对通过。

| 读回指标 | 实测 |
|---|---:|
| 完整B列向量最大差 | 0 |
| 原生行约束最大违反 | 5.68434188608e-14 |
| 列边界最大违反 | 0 |
| 整数最大违反 | 0 |
| 行活动值最大差 | 0 |
| B最小化目标 | 21491.608174995461 |
| B归档净效益U | 221508.391825004539 |
| 原目标换算差U | 0 |

`passModel/setSolution/getSolution`各1次；模型状态为`HighsModelStatus.kNotset`，`info.valid=false`。`initial_incumbent_verified=false`、`runtime_adoption_verified=false`。完整读回进程0.409265秒。

本批`run/solve/presolve/scipy.milp`及路线评价均0。没有读取客户原实例或权重，没有前向、训练、端点替换或在线搜索。

## 交付原件

`download/`保存本批阶段记录、完整标准输出/错误、原生提交日志、构建配置、固定源码压缩包及实际绑定；24件输出下载摘要核对通过，实际绑定已下载；动态依赖记录未引用共享HiGHS库。静态库保留远端，路径和摘要见recovery.json。

- `isolated_binding/_core.cpython-310-x86_64-linux-gnu.so`：6684104字节，SHA256 `e6fb8ccb56d8b0a98b775ad23b0842441c65127cdec93626f7a19f598e932e0a`；已下载。
- `native_build/lib/libhighs.a`：9981096字节，SHA256 `a976bfa52a0e3556201a94faad385fbc6e59d6307d216e3a0e7e4b07e3ed6400`；保留远端，未下载。

复查入口：`summary.json`、`recovery.json`、`download/build_result.json`、`download/readback_result.json`（如已完成）和各阶段`.stdout/.stderr`。`actual_start_command.txt`为本批已经执行的单次启动命令，不作为重跑入口。

## 结论与边界

完整修复版原生库及绑定已构建，指定B装入、提交和读回资格通过。本阶段不触发MIP流程，不能证明MIP实际采用B，也不能证明保存守卫已在真实求解中解决p06返回不一致。原生采纳、返回向量/目标/bound一致性及存在性见证仍属于未批准的阶段B。

p06保持COMPLETE/UNKNOWN及原件；METHOD_FINAL、12终点、旧STOP、基础预算16/5/4/4保持，新增validation0。正式测试关闭、监控PAUSED，无提交或推送。本批交付后停止。
