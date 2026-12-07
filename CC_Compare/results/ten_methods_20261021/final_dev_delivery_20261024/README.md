# 六方法最终开发交付

当前主比较固定为ALNS、VNS、AttentionModel、POMO、DeepACO和CaR，唯一数值来源为run10的72单元。RouteFinder为未完成开发适配，CaDA为训练验收未通过；OR-Tools/PyVRP为距离代理控制，不进入净效益排名。

## 配置与数据

fold0的C2开发面板c205—c208，每例保留原始100客户；搜索种子1000、1001、1002。main_Product1、品质下限80%、名义货值；容量20吨、车辆数上界100，覆盖、容量、时窗、品质和回仓均为硬约束。业务目标为品质折算交付价值减距离及制冷费用，单位U。47例原始集合及四组几何角色沿用[冻结数据划分](D:/PyCharm_/MASKCO-Main/C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json)，本批只评价其中四例开发面板。

同一服务器172.18.138.236、Intel Xeon Platinum 8455C、共享逻辑CPU26；Torch/OpenMP/BLAS均为1线程，GPU关闭。每单元60秒在线预算包含实例/特征准备、共同初解、候选生成、严格评分和接受；模型加载及train r101暖机另报。神经方法在暖机后设置搜索随机状态，每单元使用新的实例和缓存。只采用预算内完成接受的方案，保留1/10/60秒incumbent。

主均值先求每例三搜索种子均值，再对四例等权。搜索SD是每例三个种子的样本标准差再对四例平均；ALNS差额按相同实例、相同搜索种子配对。四个神经方法固定run04 epoch50/cursor11400，三个搜索种子共用相同权重。

## 主结果

|方法|净效益均值 U|实例内搜索SD均值 U|配对ALNS差额 U|最终初解回退|
|---|---:|---:|---:|---:|
|ALNS|276,288.26|52.93|0.00|0/12|
|VNS|276,090.35|71.98|-197.91|0/12|
|AttentionModel|268,079.75|97.68|-8,208.50|0/12|
|POMO|271,675.08|110.73|-4,613.18|0/12|
|DeepACO|274,459.18|46.24|-1,829.08|0/12|
|CaR|273,048.97|151.82|-3,239.29|0/12|

72/72单元硬可行；48个神经单元最终采用模型最好解，24个经典单元采用搜索解，最终共同初解回退0/72。ALNS为本批最高，DeepACO为四神经方法最高。品质折损、费用、车辆、搜索波动和解来源保存在[六方法汇总CSV](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/final_dev_delivery_20261024/comparison_results.csv)；逐实例、逐种子和各时点数据见[原始逐单元CSV](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/units.csv)及[含最终路线的JSON](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/units.json)。

## 结果、实现与检查点入口

|交付内容|入口|
|---|---|
|本批完整结果|[run10 RESULTS](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/RESULTS.md)|
|唯一数值工作簿，保留全部历史版本|[Excel v9](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/workbook/outputs/01a15de6/MASKCO_对比方法_数据集与指标总表_v9.xlsx)|
|十项最终状态及六项实现/训练/检查点|[METHODS_FINAL.json](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/final_dev_delivery_20261024/METHODS_FINAL.json)|
|论文方法、设置、结果与局限|[论文文字](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/final_dev_delivery_20261024/论文_对比方法与实验设置.md)|
|未预约、未执行的下一阶段矩阵|[后续评估计划](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/final_dev_delivery_20261024/后续评估计划.md)|
|现行方法登记|[methods.json](D:/PyCharm_/MASKCO-Main/CC_Compare/configs/methods.json)|
|作者来源commit和原始身份|[SOURCE_PINS.json](D:/PyCharm_/MASKCO-Main/CC_Compare/configs/SOURCE_PINS.json)|
|四个固定权重的完整身份及远端位置|[run10既有检查点清单](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/source_and_checkpoint_identity.json)|
|实际推理源码、配置及预算收据|[run10 recovery_r1](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/recovery_r1)，每方法×种子configuration.json|

权重入口为run04/outputs/AttentionModel、POMO、DeepACO、CaR下的epoch50.pt；精确远端路径及已有SHA以原清单为准。交付包只引用权重及来源，不复制大型文件，不重新生成身份摘要。ALNS/VNS无训练权重。

现有独立严格评价已重放269份不同单元内方案、核对408个报告引用，证据为[原路线重放结果](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/recovery_r1/remote/audit_complete.json)；Excel的23份实际预览证据为[原预览记录](D:/PyCharm_/MASKCO-Main/CC_Compare/results/ten_methods_20261021/run10_six_methods_dev72/visual_review.json)。本次仅从units.csv进行一次数值汇总核对，六项主均值、配对差额和成本与run10既有汇总在1e-6 U内一致，未重复路线审计或预览。

## 适用范围

这是同一固定检查点上的搜索重复开发比较，支持当前C2四例面板的描述性比较。三个搜索种子不是三个独立训练重复；不能解释为跨几何泛化、正式测试或收敛证据。适配偏离和物理经济假设见论文文字“局限”。本表不拼接历史批次排名，不评价MASKCO及其repeat实验。

本轮新增训练0、求解0、验证配置0；后续计划未预约、未执行。正式测试与周期监控关闭，无提交或推送。原历史结果、失败、预算及Excel版本均保留。
