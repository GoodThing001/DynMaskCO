# ALNS55 有界标号重分组尾段筛查

状态 PREPARED_NOT_SUBMITTED；人工验收 PASS；未连接服务器，未生成或评价真实新候选。

33 个当前 dev ALNS 单元，取最后一条 elapsed_s≤55 的独立审计 incumbent。随后共享 5 秒执行 native LABELLED→expanded 整路线重插入→经济 SWAP*（最多2接受、最多2秒并受共享截止）。所有33起点与刚完成 alns_tail_screen 的 RR+SWAP 起点逐条相同。

候选身份为 ALNS＋有界标号列生成与子集划分。native 保留原路线相对顺序、组≤13客户、新路线≤10客户、每组最多30000前缀/0.04秒，存在截断；只有给定列池的DP完成时才有该池上的精确划分含义，不作全邻域最优主张。方法不含学习组件。

主比较为尾段终点减原归档 ALNS60，已计入 ALNS55→60 的机会成本。按种子先平均、11几何等权：均差≥15U，改善≥6/11几何，最差≥−25U且交付/账本完整，selected=ALNS_LABELLED；否则BASE。decision=ALNS_LABELLED_SCREEN_COMPLETE。这是归档筛查，新的同批端到端比较为 NOT_RUN。

并列报告 native 管线相对上一轮 RR+SWAP 归档终点差，标识 FIXED_IDENTICAL_START_CROSS_REPLAY。该差值包含插入 native 后的时间分配与后续搜索轨迹变化。组件表另记录 native、RR、SWAP 各自实际接受收益，以及 native_truncated/native_prefixes。

管线直接复用 schedule_screen 的已冻结模块字节。configure_runtime(plan) 注入 tail_kernel.polish(task,routes,value,'EJECTION',bridge,cached,start=start,deadline=deadline)。instrument(task,TailQuota(quota),meter,stack) 覆盖严格与独立请求；native前缀计数回写父账本。初始归档重审耗时在5秒外单列，但请求在本单元借记。新状态完成独立审计后才接受，迟到状态排除；回放 worker 对所有 history 再检查时间与审计标识。

阶段900秒，worker650、shell690、资格100、post100（worker内）、回收100。资格的 probe 分支明确编译 regroup.cpp 为 regroup.so 并调用 native_tail.qualify 的4个人工实例；不加载权重。0GPU、0训练、0前向。统一截止2026-11-15T13:03:50Z并保留200秒全局收口。

每单元 core805000、closing100、independent1500；post strict1500、independent1500、states15。33单元路线请求池合计26738800；native前缀上限16500000，人工资格前缀另列20000。最多一次提交，失败零自动重试。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/alns_labelled_screen/dispatch.py
```
