# 已有HiGHS接收B启动解的核验

2026-10-26。结论：**值得继续到最小适配准备；不启动新的求解。**

当前服务器所带HiGHS确实可以接收完整B向量作为MIP启动解输入。八条B均实际提交成功并完整读回；运行中的incumbent采纳与热启动收益尚未验证。本轮没有调用优化、预处理或路线评价，没有读取原客户TXT或改写远端文件。

## 三层能力

|层次|结论|证据|
|---|---|---|
|SciPy公开milp|无初始解参数；p05包装路径装模后直接run，没有setSolution|服务器实际函数签名及包装源码；[SciPy1.15.3源码](https://raw.githubusercontent.com/scipy/scipy/v1.15.3/scipy/optimize/_highspy/_highs_wrapper.py)|
|当前安装绑定|`scipy.optimize._highspy._core._Highs`暴露passModel、setSolution、getSolution、getLp等；HighsSolution可传完整col_value|existing_backend_submission.json；实际SciPy1.15.3/HiGHS1.8.0/222cce7|
|实际MIP采纳|尚未运行，不能登记为已完成|各对象model_status仍kNotset、info.valid=false；runtime_MIP_incumbent_adoption_verified=false|

服务器Python3.10.19、NumPy2.2.6、SciPy1.15.3；独立highspy包未安装，**不需要为这条路线安装它**。已存在的私有绑定可以复用，但适配须限定该版本，不修改site-packages或共享运行器。

## 八条B的无求解实测

只读p05的model_arrays.npz、matrix.npz和baseline_embedding.npz等归档，按原列顺序装模、完整提交B并读回。

- 8/8次setSolution返回kOk；value_valid=true，完整向量均有限，列值往返误差0。
- 最大native行违反量4.547473508864641e−13；边界与整数违反量均0。
- 原生已载成本对B的目标与归档B最大差2.9103830456733704e−11U。
- 本轮16次passModel、8次setSolution；run、presolve、路线请求、原客户TXT读取、前向、训练、远端文件写入均0。第二组装模专门核对装模警告，没有重新提交或求解。

逐条数据见[evidence8.csv](evidence8.csv)，最终判定见[decision.json](decision.json)。保留原始探测与严格状态字段，不将kWarning改写成kOk。

## 装模警告的含义

八次passModel均返回kWarning。来源是HiGHS默认small_matrix_value=1e−9，忽略归档矩阵中约1e−12量级的小项；p05已有同样警告，数量逐条一致：1925、1913、1526、1873、565、519、1593、1563。

本轮读回原生矩阵，与按该相同规则归一化后的归档矩阵逐项一致；成本、列/行边界与整数类型不变。详见[model_normalization.json](model_normalization.json)。因此该警告可解释为与p05相同的装模归一化，不是本次setSolution拒绝B，也不代表已取得有效上界。

后续适配保留原生警告及规范化证据，不降低small_matrix_value、不静默修改模型。出现未解释的系数、边界、整数或警告差异时停止准备并报告。

## 从setSolution到incumbent的源码依据

[HiGHS1.8.0 Highs.cpp](https://raw.githubusercontent.com/ERGO-Code/HiGHS/v1.8.0/src/lp_data/Highs.cpp)的setSolution存储完整列向量、计算行活动值并设置value_valid。随后真正run时检查给定完整解的可行性；合格时直接进入MIP，部分/不合格启动可能触发补全计算。本路线只提交完整、已核验可行的B，不能使用部分启动代替。

[HighsMipSolver.cpp](https://raw.githubusercontent.com/ERGO-Code/HiGHS/v1.8.0/src/mip/HighsMipSolver.cpp)构造器接收已有solution，保留其目标和向量；[HighsMipSolverData.cpp](https://raw.githubusercontent.com/ERGO-Code/HiGHS/v1.8.0/src/mip/HighsMipSolverData.cpp)在runSetup处理可行启动解并更新incumbent上限。代码存在原生记录：`MIP start solution is feasible, objective value is ...`。这是未来确认实际采纳的可用证据，**本轮没有生成该运行日志**。

仅凭setSolution返回kOk或getSolution读回，不能声称已运行MIP并采用B；更不能用尚无效的getInfo/getObjectiveValue字段冒充初始primal bound。

## 是否值得继续

p05八次均达到时限，七次端点低于已知可行B；B没有被交给求解器当起点。已有接口无需安装新包就能补上这个缺口，且目标与可行性映射已有数值证据，因此最小适配准备有依据。

这不证明热启动能提高119秒内的见证率，也不证明局部联合改进一定存在。下一步唯一改动是给同一HiGHS构建提交完整B启动解；不换数学模型、不加目标截断、不延长时限、不引入其他求解器或新训练。

建议执行端只完成独立适配接口、原生采纳证据设计和未启用预算申请。现有八条探测不重跑；若要检验新适配代码的装模/提交路径，只允许预先指定第一条归档做一次无求解回归，禁止run、solve、presolve、零秒求解和微型模型求解。

将来真实求解须另行批准并使用新批次。原八条/顺序、119秒原生限制、模型与收益判据可作为申请基础；p05仅作历史参照，不把与p05差值自动解释成热启动因果效应，也不复制B充当新端点。未认证界仍为null。

本次未登记或启用求解预算。METHOD_FINAL、12终点、16/5/4/4、冻结对比方法和所有旧STOP保持；正式测试关闭、监控PAUSED，不提交推送。
