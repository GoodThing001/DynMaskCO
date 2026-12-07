# RF配对诊断

已完成数值启动前预登记并单次启动有限准入队列 compare_run08_admission。

准入截止 2026-10-23T07:09:36.093718+00:00；每分支取得空闲物理核后最多7200秒，两分支最多两核、合计14400 CPU秒。无资源不启动，数值失败不重试。

A：encoding_unit_rms；B：仅增加合法输出logits中心化RMS归一化。相同父cursor4685，各559新任务至5244。固定四实例、六条件、种子73001/73002/73003；放行规则见preregistration.json。

本地有限收尾器身份见completion_process.json。CaDA、六项现有基准、MASKCO及repeat不追加任务。新验证0，正式测试关闭。
