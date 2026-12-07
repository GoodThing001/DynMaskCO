# ALNS55 尾段归档筛查

状态：PREPARED_NOT_SUBMITTED。33 个当前 dev 已归档 ALNS 单元，各取 history 中最后一条 elapsed_s≤55 且 independently_audited 的 incumbent；同时冻结同 source_cell 的原 ALNS60 终点。每条起点回放 5 秒原 expanded reinsertion → 经济 SWAP*，后者最多 2 次接受、最多 2 秒且服从共享截止。无需 LABELLED、GPU、权重或训练。

该筛查以归档回放评估尾段收益，门槛使用相对原 ALNS60 的差值，已扣除归档 ALNS55→60 的机会成本。它不是新的同批端到端比较；端到端状态为 NOT_RUN。

原生 API 为 iter_candidate.polish(task,routes,value,start=...,deadline=...,iterative=False)。RR 和 SWAP 的候选池、访问顺序、严格经济目标及独立审计保持原控制臂行为。SWAP 180000 软请求在全部 sweeps 共享。

初始归档起点独立重审发生在 5 秒回放钟外，耗时单列 initial_audit_outside_replay_s，所有严格与独立请求仍借记本单元额度。新接受状态的审计在 5 秒钟内，迟到状态拒绝；收尾再审独立借记 post。每单元 core405000、closing100、independent1200；post strict1200、independent1200、states12。整个阶段零前向。

阶段上限700秒；worker450、shell510、资格80、post100（worker内部）、回收100。全局授权截止2026-11-15T13:03:50Z，执行器还保留200秒最终收口。不自动重试。

按种子先平均，再按11几何等权：相对归档 ALNS60 均差≥15U、改善几何≥6/11、最差几何差≥−25U，且33单元交付/核算全部 COMPLETE，才 selected=ALNS_TAIL。否则 selected=BASE；decision=ALNS_TAIL_SCREEN_COMPLETE。报告包含逐单元来源时间、机会成本、RR/SWAP收益，以及三项几何汇总：tail−ALNS60、tail−ALNS55、ALNS60−ALNS55。

执行命令：

```powershell
python -B -X utf8 research/paper_preparation_20261023/bottleneck_plan/autonomous_5h_20261115/alns_tail_screen/dispatch.py
```

人工验收 PASS：33 个归档源/终点绑定、共享5秒与原SWAP2秒/2次上限、额度合计、CPU-only与语法。未连接服务器、未生成或严格评价任何真实新候选。

阶段路线请求池总额：13509100；分池 {"prep_strict": 20000, "core_strict": 13365000, "post_closing_strict": 42900, "independent": 81200, "forward_attempts": 0}。
