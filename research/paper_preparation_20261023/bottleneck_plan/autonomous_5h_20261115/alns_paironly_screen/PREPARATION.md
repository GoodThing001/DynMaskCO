# 双路线组诊断消融

状态 PREPARED_NOT_SUBMITTED；人工验收PASS；0真实候选评价、0服务器连接。

33个当前dev归档ALNS55起点，与 alns_labelled_screen/probe 的完整双/三路线筛查逐条相同。每单元5秒执行仅双路线组的native LABELLED→原expanded RR→原经济SWAP*（最多2接受、最多2秒且受共享截止）。

唯一搜索行为变化是 native_tail.arm_run 调用 groups(task,routes,False,deadline-.055)，使枚举仅含双路线组。继续以arm=LABELLED调用同一个原生算子，保留标号剪枝、组内生成和划分、经济评价、严格独立审计、各项时间/请求上限，以及双路线组之间的访问排序。regroup.cpp、candidate.py、reinsertion.py、ejection_worker.py和native_screen.py与已锁定完整筛查字节一致。另增加按组大小的计数，不改变候选选择。

完整配方原先将双路线/三路线组交错访问并截取前192组；移除三路线组会改变5秒内的时间分配及可访问的双路线数量。因此本消融测量“允许三路线联合组的整个尾段增量”，并非在相同完整候选池上的单动作因果估计。

主诊断量 comparisons.archived_full_minus_paironly：已归档完整双/三路线终点减本次双路线终点，先按种子、再按11几何等权。正值表示完整配方更高。同起点跨回放标识保留，同时报告本次相对ALNS55、原ALNS60及已归档RR+SWAP的差值。该实验不用于修改已锁定候选或阈值，promotion_gate=NOT_APPLICABLE_DIAGNOSTIC_ONLY，无selected字段；交付完成时decision=PAIRONLY_ABLATION_COMPLETE。

组件表 paironly_components.csv 记录本次native/RR/SWAP接受增益、双路线/三路线组调用数、前缀和截断数，以及完整归档对应阶段增益与原有总计数。旧完整归档未记录按2/3组拆分的调用数，明确为UNKNOWN_NOT_RECORDED；不根据接受历史反推组调用数。

复用完整资格流程：probe分支编译regroup.so并执行native_tail.qualify人工用例，再启动真实回放。初始源独立审计在5秒钟外单列且计入单元请求；所有新接受状态独立审计在共享截止内，迟到排除。native前缀通过原桥接账本回写，严格与独立调用不另绕过计账。

阶段预算900秒，worker650、shell690、资格100、post100（worker内）、回收100。33单元，core805000/closing100/independent1500每单元，post strict1500/independent1500/state15；总路线池26738800。native前缀16500000，资格人工前缀另列20000。0GPU/权重/训练/前向。统一截止2026-11-15T13:03:50Z，保留200秒最终关账；单次提交，失败不自动重试。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/alns_paironly_screen/dispatch.py
```
