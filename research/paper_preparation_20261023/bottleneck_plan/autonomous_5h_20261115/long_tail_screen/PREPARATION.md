# 长路线尾交换备用筛查

PREPARED_NOT_SUBMITTED；人工验收PASS；未连接服务器、未评价真实新候选。当前58秒在线开发若通过，本备用保持NOT_RUN。只有该开发失败且全局剩余预算足够时，由协调器决定是否单次启动。现有在线锁版未修改。

22个源严格复用 alns58_screen/probe 的LATE58起点（14200/14201），同源路线与分数匹配其history[0]。每条共享2秒执行原完整native LABELLED→长路线2-opt*最多1秒→原RR→原SWAP（最多2秒并受剩余截止）。长尾仅len(A)+len(B)>13，每条路线最近12邻居，无向去重，后缀保序交换允许一侧空；最多2接受，180000共享搜索软请求，独立审计完成不得晚于局部及共享截止。原native双/三路线组字节完整保留。

native后long/RR/SWAP在同一TailQuota bridge下统一追加600000严格请求软额度，三个阶段不重置该总额度。单元core1005000、closing100、independent1700；post strict1700、independent1700、state17。相比原完整配方新增两次接受状态及200独立/200post请求，原native额度保留。初始源重审耗时单列在2秒回放外、请求仍借记；每个新状态的独立审计共享截止，晚结果拒绝。阶段账本包含native前缀及实际strict/independent调用，不为长尾另开未归并账本。

本次是开发归档筛查，不是确认。仅读取已有11开发几何的归档，不读取独立确认几何。主门槛预先固定：相对同源原ALNS60几何等权均差≥25 U、改善≥8/11、最差≥−25 U，且相对已归档LATE58完整配方均差严格>0。22单元交付/审计/账本全部COMPLETE后才应用门槛；不事后改变阈值。decision=LONG_TAIL_SCREEN_COMPLETE，selected=LONG_TAIL或BASE。

报告long_tail_components.csv分开记录native、长尾、RR、SWAP直接增益和接受数，主比较comparisons.tail_minus_archived_alns60与comparisons.long_minus_archived_late58。已归档LATE58比较是同起点跨回放，包含新增长尾对后续时间分配的影响。新的同批端到端结果为NOT_RUN。

阶段700秒，worker450、shell510、资格80、post100（worker内部）、回收100；22单元共44秒名义回放。总路线池22246400（prep20000、core22110000、closing/post39600、independent76800）；native前缀11000000，人工资格前缀另列20000。probe资格明确编译regroup.so并运行人工native实例。0GPU/权重/训练/前向；统一截止2026-11-15T13:03:50Z并保留200秒全局收口；单次提交，失败零自动重试。

人工验收覆盖原7项长尾用例；新包验证四段时钟/严格与独立桥接计数、600000统一额度、完整来源绑定、17状态与请求池、正收益及不胜旧配方时的预注册分支。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/long_tail_screen/dispatch.py
```
