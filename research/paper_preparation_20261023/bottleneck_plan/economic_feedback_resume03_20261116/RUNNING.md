# 恢复03执行入口

授权方案18880秒已核查通过，控制器于2026-11-16 06:23:41 UTC独立启动，A远端工作器于06:23:47 UTC单次启动。服务器准入PASS，CPU0、单线程、GPU禁用。当前状态以`campaign_close.json`、`execution_events.jsonl`、`dispatch.stdout.log`及各阶段交付文件为准；本文件记录启动事实。

绝对截止：2026-11-16 11:34:08.869209 UTC，北京时间19:34:08。准备时间从06:19:28.869209 UTC开始计入；时钟未重置。前缀110秒、每分叉35秒、整块225秒。控制器负责A5380秒、条件B6700秒、条件C5600秒及关账。

本地控制器PID与创建时刻见`launcher.json`。已有`campaign_start.json`，不要再次运行`launch.ps1`或`dispatch.py`。A远端路径为`/home/hzeng/project/MASKCO-Main/_economic_feedback_resume03_mechanism_20261116`，tmux为`maskco_economic_feedback_resume03_mechanism_20261116`。若观察中断，只连接现有作业。

控制器在宿主权限下运行。沙箱内Get-Process可能看不到该PID，不能据此判为退出；应在相同宿主权限下只读核验PID与创建时刻，或依据持续更新日志和同一远端作业确认状态。

科学范围及门槛见[执行方案](执行方案.md)。时间与范围审阅见`preflight.json`和`recovery_scope_check.json`；本次重新执行的机制、记录及条件分支人工检查共45项通过。此前数值失败及单块诊断分别保留，不合并部分结果。

跟进任务为`03`，每小时观察一次同一控制器与作业；正常推进静默，异常或完成后在本聊天汇报一次，写入`reported_once.json`后暂停。结束报告为`RESULTS.md`，最终状态为`campaign_close.json`。跟进不承担重复提交，不重新建立已清除的总目标。
