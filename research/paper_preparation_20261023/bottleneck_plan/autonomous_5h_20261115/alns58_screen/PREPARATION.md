# ALNS58 单一预定切点筛查

状态 PREPARED_NOT_SUBMITTED；人工验收PASS；未连接服务器或评价新真实候选。

只读新开发批次 alns_labelled_online/dev 的22个EJECTION轨迹：9个单元发生native接受，共15次，全部在尾段0.441651秒内完成。归档详表 native_timing_diagnostic.json。它支持测试2秒尾段，但58秒ALNS状态可能改变可达动作，不能保证保留55秒时的native收益。

来源为同一新开发批次的22个ALNS轨迹，种子14200/14201。各取最后一条elapsed_s≤55和≤58且独立审计的状态。CONTROL55给完整native→RR→SWAP共享5秒，LATE58给同一管线共享2秒，合计44单元/154秒名义回放。两个起点分别落盘 originals/alns55_* 与 originals/alns58_*，不覆盖；同轨迹两臂按索引交替先后顺序。

这是唯一预定新切点58，不追加57/59或其他切点。候选、原生算子、LABELLED组枚举、经济评价、RR/SWAP、截止和独立审计模块与 alns_labelled_screen 完全相同，仅回放起点与共享时长不同。SWAP保持最多2次接受及最多2秒，仍服从整条管线截止。

选择门槛为 LATE58−原归档ALNS60 的几何等权均差≥15 U、改善≥6/11、最差≥−25 U，且 LATE58−CONTROL55 几何等权均差严格>0，44单元与账本全部COMPLETE。decision=ALNS58_SCREEN_COMPLETE，selected=ALNS58或BASE。该门槛不修改已结束在线开发的8/11条件。

报告 schedule58_components.csv 与 summary.json 并列呈现两起点、两终点、各自ALNS60机会成本、native/RR/SWAP收益、前缀和截断。终点差分解为：LATE58−CONTROL55 = source58−source55 +（58尾段增益−55尾段增益）。两起点来自同一归档ALNS轨迹的不同时间切片，并非相同路线起点的算子消融；新的同批端到端状态为NOT_RUN。

请求计账沿完整native筛查：初始源独立重审耗时在回放钟外单列，请求仍借记；新接受完成独立审计后才进入history，迟到排除。probe资格分支在真实任务前编译regroup.so并执行人工native资格。无GPU、权重、训练或前向。

阶段700秒，worker450、shell510、资格80、post100（worker内）、回收100。每单元core805000/closing100/independent1500，post strict1500/independent1500/state15；44单元总路线请求池35644400，native前缀22000000，人工资格前缀另列20000。统一截止2026-11-15T13:03:50Z并保留200秒全局收口；单次提交、失败不自动重试。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/alns58_screen/dispatch.py
```
