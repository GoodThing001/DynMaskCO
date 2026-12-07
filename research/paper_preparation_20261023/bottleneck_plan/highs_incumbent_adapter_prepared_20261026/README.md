# 完整B启动解独立适配准备

2026-10-26。状态：**PREPARED_NOT_AUTHORIZED_FOR_SOLVE**。独立适配及唯一无求解回归通过；p06未启动，求解预算未登记或启用。p05保持COMPLETE/UNKNOWN。

## 交付接口

`incumbent_adapter.py`提供：

```text
prepare_start(archive_dir, normalization, submission, native_log_file=None)
    -> 同一个已装模并存有完整B的_Highs对象, 提交/读回证据

inspect_adoption_log(native_log_text, B_minimization_objective)
    -> 原生MIP start消息及目标差；不独自认证实际采纳
```

严格顺序为原选项配置、passModel、原生模型归一化核对、setSolution完整B、getSolution。只使用现有`scipy.optimize._highspy._core._Highs`，固定SciPy1.15.3、HiGHS1.8.0/222cce7。保留presolve=on、threads=1、time_limit=119、mip_rel_gap=0和原生日志输出。没有安装highspy、修改site-packages、公共运行器、p05模型或源码。

原归档矩阵按原列顺序提交，成本、边界、整数类型和目标最小化方向保持。小系数仅由原生默认small_matrix_value=1e−9按p05相同规则处理；适配不提前改写传入矩阵、不改变阈值。passModel的kWarning被原样保存，只有与已有归一化逐项一致时才继续；其他警告、矩阵或映射差异停止。

返回的原生对象保留所提交B；适配内没有run、solve、presolve、scipy.milp、clear或第二次passModel。将来调用者必须在另行授权后直接使用同一对象，不能装模/清理后假定B仍存在。

## 唯一新回归

只读使用指定第一条`r101_1006_wall60_U_iteration1071`的p05归档矩阵、数组、完整B及元数据。代码在原服务器内存中执行，没有部署文件或远端写入，没有读取客户TXT或加载模型权重。

|项目|实测|
|---|---:|
|passModel / setSolution / getSolution|1 / 1 / 1|
|passModel原生状态|HighsStatus.kWarning|
|setSolution原生状态|HighsStatus.kOk|
|B列值完整读回误差|0|
|原生行违反量|5.684341886080802e−14|
|边界 / 整数违反量|0 / 0|
|原生行活动值重算差|0|
|B最小化模型目标|21491.60817499546|
|名义常数−模型目标|221508.39182500454 U|
|与归档B业务值差|0 U|
|忽略小系数数量|1925，和原证据一致|
|原矩阵 / 原生矩阵非零数|68530 / 66605|
|归一化后矩阵差|0|
|适配函数耗时|0.238420秒|
|远端Python代码完整耗时，含导入|0.785885秒|
|连接及回归完整墙钟|1.391726秒|

资源为CPU1、数值线程1、GPU禁用；外部timeout为60秒。Python3.10.19，SciPy1.15.3，HiGHS1.8.0/222cce7。真实环境和全部状态见`regression_result.json`，原生输出见`regression_native_stdout.log`，实际命令已保存在`actual_regression_command.txt`。`regression_attempt.json`保留唯一尝试；入口拒绝已有尝试，不可重跑。

本轮run、solve、presolve、路线评价、前向、训练、在线搜索和新增标签均为0。旧八条提交证据和旧10项检查没有重跑。

## 四层结果身份

|层次|本轮状态|
|---|---|
|完整B提交并读回|通过|
|已载原生模型上的B可行性与目标核对|通过|
|MIP运行实际采纳B|未运行；initial_incumbent_verified=false，runtime_adoption_verified=false|
|独立审计业务端点及改进|未产生；端点/ΔU为null|

模型状态为kNotset，info.valid=false；初始primal bound、求解器界及valid_upper_U均为null。不能把getSolution中的B当作已运行MIP的incumbent，也不能把B当作未来求解返回端点。

## 继承证据

已有八条提交、归一化与判定原件位于相邻`highs_incumbent_capability_20261026/`，来源与具体计数见`evidence_inheritance.json`。历史共16次passModel、8次setSolution；本轮新增1/1，合计17/9，累计优化调用仍0。

原`existing_backend_submission.json`的早期汇总将passModel必须kOk作为条件，因此其`submission_checks_pass`及总状态保留原false。后续`model_normalization.json`逐项解释kWarning，`evidence8.csv`和`decision.json`给出可继续准备的判定。新适配明确复现该解释，不修改或覆盖早期原件。

## 待审批材料

`同八条启动解数值申请_DRAFT.json`与`未来执行与结果字段.md`仅为申请，enabled=false、registered=false、authorized_solver_calls=0。保持同八条顺序、原局部域、119秒原生限制、原存在性门槛及分池审计上限。真正运行采纳需要原生日志和目标证据，不能由本次读回替代。

本次结束。METHOD_FINAL、12终点、16/5/4/4、冻结对比和全部STOP不变；正式测试关闭、监控PAUSED，无提交推送。
