# 长路线 2-opt* 尾交换备用机制

PREPARED_ARTIFICIAL_PASS_NOT_RUN。独立模块 long_tail_exchange.py 与7项必要人工验收已完成；未连接服务器、未生成真实候选或评价真实路线，当前在线锁版未修改。

调用接口：polish(task,routes,value,*,start,deadline,now=perf_counter)，返回原尾段兼容的history/counts/cuts/exit/late。history含独立审计score/routes、共享时钟elapsed_s、gain_U、ejected_chains=[]、source_route/source_pair、cut_positions、retained_after_cut。

只遍历len(A)+len(B)>13的两路线组合，与native组客户数上限互补。每条现有非空路线按客户间最短距离选择最近12条接收路线，无向去重后筛掉≤13组合；源路线不设20客户上限、不按case特判。枚举a=0..len(A)、b=0..len(B)，新路线为A[:a]+B[b:]与B[:b]+A[a:]，两侧均保持各原片段方向，允许其中一条为空并从完整解移除。

两侧均取得可行严格经济值后，立即与当前最佳完整动作比较。净效益不严格增加的动作不接受。最多2次接受；每次整解独立审计完成时间不得超过min(外层deadline,模块启动+1秒)。搜索预留0.1秒给审计，晚完成审计拒绝；时间或软请求截断保留已完整的最佳候选，若及时审计通过则接受后停止。完整扫描无改善则停止。180000软路线请求在全部sweeps共享，实际严格与独立请求仍由调用者的instrument账本逐次计量。

备用整合顺序为ALNS58→原native→本模块最多1秒→原RR→原SWAP，全尾段仍共享2秒、全局60秒。这里交付的是机制模块，没有启动器或真实实验授权分支。若后续采用，父级需为本模块增加最多180000搜索请求、最多2次整解审计及2个post状态；在native之后覆盖整个long+RR+SWAP的桥接软额度需统一预留，不能保留原只覆盖RR+SWAP的400000额度后漏记新增调用。1秒局部预算不得加在外层2秒之外。

人工验收覆盖：全部切点的后缀覆盖/保序；完整经济动作与无改善停止；空路线合并；≤13域排除；TIME截断仍保留完整候选；独立审计迟到拒绝；共享请求上限与外层截止。

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/long_tail_candidate/acceptance.py
```

该备用仅在当前58秒开发不通过且剩余预算足够时，才由协调器决定是否准备数值筛查；当前58秒版本通过时不改锁版。暂不预注册新的性能门槛或扩大候选范围。
