# 规范经济Split 987项锁定验证：专属执行包

**PREPARED_NOT_AUTHORIZED / REMOTE_QUALIFICATION_PENDING**。

本包完成专属入口适配、实际本地装包和无真实数据验收。服务器连接、上传、权重加载、真实前向、路线评价、搜索、训练、标签生成及监控启动均为0。当前plan的`enabled=false`、`authorization=NOT_AUTHORIZED`，scope文件为`DRAFT_NOT_AUTHORIZED`。正式结果目录未创建。

## 锁定研究与矩阵

唯一候选为原实际执行的`S_C`，显示名为C：规范路线客户元组顺序串联，B接受并保存改善后前8次触发经济Split，Split不递归。`split_core.py`、`split_search.py`、`split_records.py`与`_es01/runtime`原字节一致；原B、评价器和接受语义不变。不向求解器传入C，不加入S_H/S_D判定或选版。

只有CONFIRM阶段。直接继承已核对的987行矩阵与原行序、新槽位ID、`source_slot_id`和7300/7301/7302：S_C 423、B 423、ALNS 141。每个实例/搜索种子使用三个训练重复的S_C/B和唯一ALNS，ALNS不扩成三个独立样本。

|折|几何|实例|单元|检查点来源|
|---|---|---:|---:|---|
|0|C2|4|84|repeat02，f0_r0/r1/r2|
|1|R|23|483|repeat02，f1_r0/r1/r2|
|2|RC|15|315|repeat03，f2_r0/r1/r2|
|3|C1|5|105|repeat03，f3_r0/r1/r2|

12份终点均为1440步，逐份远端目录来自`checkpoint_mapping.json`，没有统一改成repeat03。每折进入时加载r0/r1/r2各一次，离折释放，累计12次；不重做旧接入或拼入原380项，也不登记到原1410项。

## 使用入口

实际源码位于`D:/PyCharm_/MASKCO-Main/_ces01/runtime/`。主控制入口为`canonical_split_execute.py`，工作器为`canonical_split_entry.py`；观察入口是同一控制器的`observe-existing`子命令，报告入口是`report`子命令。它们不依赖旧`delivery_failure.json`或旧attempt路径。

- [未启用计划](plan_DISABLED.json)、[未启用scope](scope_DISABLED.json)、[987行矩阵](matrix_987_DISABLED.csv)、[12检查点映射](checkpoint_mapping.json)。
- [实际未启用载荷](payload_DISABLED.zip)、[运输身份清单](payload_manifest_DISABLED.json)、[LF命令模板](job_DISABLED.sh)。
- [本地验收](LOCAL_ACCEPTANCE.md)、[路径与退出合同](ENTRY_AND_RECOVERY_CONTRACT.md)。
- [累计预算及时间归属](BUDGET_AND_PREPARATION.md)、[本轮准备账](preparation_accounting.json)。
- [未来连续执行指令](FUTURE_CONTINUOUS_EXECUTION_DRAFT.md)、[未来一条命令](未来一次启动命令草案.txt)。

未来启动需要用户另一次明确授权。本轮没有生成`launch_once`、没有调用启动命令，也没有启用ACTIVE scope。

## 资格边界

25项有区分力的本地接口用例覆盖实际入口、装包、分池、失败落盘、ALNS合账、退出码、回收目录链和门槛边界；日志与分轮受影响回归记录位于`regression/`。测试中的完整987项记录为抽象夹具，不是987次冷链实验。归档记录只用于费用接口核对。

本地没有执行Linux/bash资格检查。真实服务器依赖、资源准入、当前检查点文件和权重字节、SIGALRM/SIGUSR1/setitimer及实际bash执行仍待未来单次预检；本包不把静态脚本检查写成服务器通过。

METHOD_FINAL、12终点、16/5/4/4、全部历史STOP、DATA_ADMISSION_NOT_MET、正式测试关闭和监控PAUSED保持。无提交、推送或论文收口。
