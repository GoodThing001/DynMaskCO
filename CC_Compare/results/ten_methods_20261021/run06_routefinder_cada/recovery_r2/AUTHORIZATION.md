# r2接续授权

用户明确批准按incident01/recovery_r2_plan.json单次接续RouteFinder与CaDA。r2数值修改仅为优化器恢复状态的深拷贝；先确认探测不改写保存状态，再完成真实下一步更新一致性；探测丢弃，恢复父状态后推进正式cursor。

RouteFinder从真实cursor456保持encoding_unit_rms至11400；CaDA从实际验收cursor1保持已选legal_center至456。不重跑定位或pilot，不新增候选。最多两个空闲物理CPU核，不抢占其他任务。

绝对截止不变：CaDA为2026-10-22T15:15:43Z，RouteFinder为2026-10-22T21:15:43Z，等待资源、加载和恢复检查均扣除。各分支再次失败或超时不自动重启，另一分支独立继续。

仅合格RF epoch50允许一次当前总账登记及原四例开发验证；CaDA仅train验收。其他四方法、MASKCO、repeat01不处理；正式测试关闭，不提交推送。
