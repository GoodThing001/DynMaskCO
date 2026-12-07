# 阶段控制与计账审阅

审阅范围为根目录dispatch.py及online中的report.py、online_report_base.py、stage_plan.py、dispatch.py，结合当前99／81单元矩阵和6600／5400秒预算。仅人工指标与临时文件用例，0路线评价、0服务器连接；最终pipeline对接不在本次验收范围。

## 定点复核状态

1. **阶段观察／回收期限：已解决。** online与screen观察截止预留回收和10秒本地关账，睡眠受观察剩余时间约束；回收截止取自身额度、阶段截止减10秒和全局保留310秒的最小值；close前后检查阶段期限。在线qualification为50秒、local_close为10秒，50＋shell6480／5280＋recovery60＋local_close10仍为6600／5400秒。不会再在完整观察预算耗尽后追加一段完整回收预算。

2. **已启动但缺summary的阶段身份：主要修正已落实，输出字段待闭合。** 根dispatch与write_results均根据phase_start区分NOT_COMPLETE／NOT_RUN，campaign_close新增completed_count_is_lower_bound。尚需将independent_confirmation的默认值从NOT_RUN改为C阶段实际status；报告首行与费用说明应消费下界标记，显示已核实完成数及未完整回收阶段费用UNKNOWN。否则C已启动缺summary时，独立确认字段仍会与stage_status矛盾，文字报告也可能把已核实数当作完整总量。

## 已成立的检查

人工决策用例16项全部通过，结果见review_decisions_result.json，可复用入口为review_decisions.py。覆盖开发通过、均差不足、时机增益不足、单种子宏均值负、最差时机收益不足、改善几何数不足、缺种子、缺臂；确认通过、零时机增益、bootstrap下界不正；99／81矩阵及请求池；确认锁版一致、锁版不一致阻止进入、开发停止阻止确认。

当前矩阵各几何均为三种子三臂，确认仅9几何且无n195。各请求类别按矩阵重建与预算池相等。报告门槛与现行执行方案一致，包括确认阶段相对LATE最差≥−25 U。完整关账要求全部单元、控制器／收据／独立审计、回收退出及请求账本同时通过，实际缺失单元不会调用推进判定。确认入口要求开发COMPLETE／RUN_CONFIRMATION，并逐文件比较锁定模块，锁版差异不会进入服务器连接。

这些用例证明当前门槛与锁版控制的指定分支，不替代最终算子pipeline、真实终点和运行费用验收。阶段A的字段与门槛由其现行实现单独验收，本次未推测其schema。
