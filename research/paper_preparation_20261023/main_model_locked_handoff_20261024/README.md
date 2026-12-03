# 固定MASKCO冷链适配版：开发收口与统一比较交接

2026-10-24｜**DEVELOPMENT_VERSION_LOCKED_FOR_HANDOFF**｜`formal_comparison_qualified=false`

交付方法是**MASKCO静态冷链任务适配（maskco_base）**。固定repeat03实际实现、配方和全部12份1440步终点，不以超过ALNS作为开发收口条件。尚无已成立的独立改进方法。

## 交付入口

|材料|内容|
|---|---|
|[METHOD_FINAL.json](METHOD_FINAL.json)|目标、硬约束、模型输入、配方、实际源码、依赖、计时及资格边界|
|[CHECKPOINTS.json](CHECKPOINTS.json)|12份终点的远端原目录、既有SHA、元数据、训练角色、教师及种子|
|[SOURCE_BINDINGS.csv](SOURCE_BINDINGS.csv)|repeat03记录的19份Python源码与工作区身份；本轮全部一致|
|[EVIDENCE.csv](EVIDENCE.csv)|逐项事实的原件引用，不重复已有全量审计|
|[COMPARATOR_BINDINGS.json](COMPARATOR_BINDINGS.json)|六对照原配置、父谱系、固定权重、作者差异及原生机制|
|[108项JSON](UNIFIED_COMPARISON_108_DRAFT.json) / [CSV](UNIFIED_COMPARISON_108_DRAFT.csv)|108个独立列项及12区组循环平衡顺序，全为DRAFT_NOT_ACTIVE|
|[预算申请](BUDGET_APPLICATION.md) / [逐方法表](BUDGET_APPLICATION.csv)|额度、精确绑定及算力申请，未登记或预留|
|[CPU资格草案](CPU_QUALIFICATION_DRAFT.md)|有限train-only前置规格，未执行、未授权|
|[正式评估缺口](FORMAL_GAPS.md)|方法处理对象、CPU资格、预算、训练随机性及统计协议待决事项|

## 方法与训练锁定

目标为全部车辆品质折算交付价值减距离费、制冷费，单位U。原100客户、20吨、至多100非空路线；覆盖、容量、服务开始时窗、完成品质、连续等待及回仓均按冻结评价器处理。U是文献比值校准的数值基准单位，不是实测商业利润。完整公式、单位、来源和限制引用METHOD_FINAL。

maskco_256：16编码层、6解码层、256维、8头、19127808参数；batch1，mask20，客户行平均CE，AdamW lr/wd=1e-4、clip1、default训练。推理compiled/highest；每次移除10客户，单次热图top8，vectorized真实净效益regret2及合法singleton，不加全位置回退；严格改善EPS1e-7。神经输入仅用问题属性和可见部分路线。

根种子2000+100×fold+10×repeat，mask等于根、shuffle根+1。全部12终点保留，不按成绩选择、不挑中间点、不做在线集成。

|模型|来源|根/mask种子 / shuffle|更新|train实例|教师|
|---|---|---|---:|---:|---:|
|f0_r0|repeat02|2000/2001|1440|38|228|
|f0_r1|repeat02|2010/2011|1440|38|228|
|f0_r2|repeat02|2020/2021|1440|38|228|
|f1_r0|repeat02|2100/2101|1440|20|120|
|f1_r1|repeat02|2110/2111|1440|20|120|
|f1_r2|repeat02|2120/2121|1440|20|120|
|f2_r0|repeat03|2200/2201|1440|9|54|
|f2_r1|repeat03|2210/2211|1440|9|54|
|f2_r2|repeat03|2220/2221|1440|9|54|
|f3_r0|repeat03|2300/2301|1440|27|162|
|f3_r1|repeat03|2310/2311|1440|27|162|
|f3_r2|repeat03|2320/2321|1440|27|162|

原权重和优化器共24件大文件仍按既有清单指向远端；本地仅有元数据与既有摘要，本轮未下载、加载或实时检查服务器。各折六条件教师及角色见CHECKPOINTS，不使用其他折权重替换。

## 源码与资源身份

以repeat03 `postrun_identity.json`及payload.zip＋code_delta.zip为实现权威。19份记录的Python源码与当前工作区一致；本轮只做该有限身份关联。独立评价器和业务配置引用既有payload身份及已完成审计，不重新扫描全仓或冻结72项。

已验证资源为Xeon Platinum8455C、共享RTX5090 GPU0。repeat02训练CPU9；repeat03训练/求解CPU18、线程1，编译准备最多4个逻辑CPU另报。JAX/jaxlib0.6.2、Flax0.10.4、Optax0.2.4、NumPy2.2.6、psutil7.2.1，default训练/highest推理。不是全流程单CPU证据。

60秒计入初始化、特征、传输、前向同步、排序/修复和接受前独立审计；加载、train暖机/JIT、越界、收尾、进程/导出、排队分别披露。1/10/60秒只接受预算内完成审计的incumbent。

## 已有证据的分层

repeat03：12模型、705单元、60128有效incumbent既有独立重算通过；几何宏平均MASKCO−ALNS为−119.0165U，对原VNS为+120.4977U。三训练重复与三搜索重复分层，四几何均已开发可见。

run10：六对照、C2四例、搜索1000/1001/1002、CPU26单线程，四神经对照各一份run04 epoch50权重。它与repeat03的硬件、训练重复及搜索种子不同，不拼成七方法排名。VNS保留四邻域随机搜索身份，不补强VNS/GVNS标签。

## 唯一待申请的统一比较

fold0 validation c205—c208，main_Product1/0.8/名义价值，搜索1000/1001/1002。主模型三权重36项，六对照72项；共同拟CPU单线程60秒，新训练0。108项已逐一绑定原配置、权重、父谱系与资格，12个实例×种子区组采用九臂循环平衡顺序。拟在线1.80 CPU小时、外层4 CPU小时仅为待审批容量。

主模型CPU资格NOT_VERIFIED，预算未预约。现行基础16/5/4/4保留，各对照按自身账；不以新名称或复用权重取得免费额度。主模型平均三权重后再按搜索及实例汇总，对照不复制为三训练样本。该方案即使获批也仅支持固定C2条件性描述，不是正式测试。

## 正式评估边界

冻结协议仍声明modified_MaskCO对基础适配、ALNS、VNS三个主要比较及原Holm家族；目前modified与基础适配没有不同处理对象，正式未就绪。另需CPU资格、精确预算准入、对比折别权重/训练重复及历史可见性处理。未核实的服务器在线可用性、CPU跨后端排序和资源时长均列NOT_VERIFIED；不据此补实验。

本轮算法改动、训练、前向、搜索、性能测试、新预算登记均0。STOP和偏好NOT_TRAINED保留，GVNS不追加，经济阶段A为独立已完成诊断、不作为本次前置；阶段B未授权。正式101—110、outer-test、监控、提交及推送保持关闭。材料交付后结束。

材料可由本目录prepare_handoff.py从原元数据生成；该脚本只导入Python标准库，输出采用新建模式。已存在交付无需重建；任何未来重建都应另用新目录，原件不覆盖。
