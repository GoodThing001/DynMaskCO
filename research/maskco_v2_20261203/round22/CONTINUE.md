# 原生经济精修先导接续

截至北京时间2026-12-04 18:42，本轮先导已完成并回收。远端状态COMPLETE、退出0、4区组16终点及Linux新进程独立审计通过，本次tmux与工作器已退出。`pilot_return01/`保存完整端点，`local_audit01.json`由本机原始FreightDevTask复算16终点、16交接值及4个共同初解/来源身份，全部通过。

神经45＋经济精修减神经原生60秒为−20.792 U，一胜三负；距离45＋经济精修减距离原生60秒为+36.007 U，三胜一负。两类后段自身平均改善仅0.719与0.475 U，差值主要已经存在于不同预算调度下的原生交接值。具体数字、时间与适用范围见 `RESULTS.md` 和 `summary01.json`。不据此启动全十日三种子矩阵，原作业不重启。

北京时间2026-12-04 18:17单次启动本轮。私有目录 `/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/native_econ_pilot01`，tmux `maskco_native_econ_pilot01`，主链PID3325259。CPU2/50和3/51准入负载均0%，可用RAM232.5GiB、磁盘354.7GiB。当前流程串联四臂4秒功能审计、实时资源门槛、四案例16个60秒端点及新进程独立审计。

固定案例为BE_FR、BE_MO、NL_FR、NL_MO，搜索种子72319。模型与原生v1参数保持原身份，经济排序后段只在原生45秒之后使用同一真实原生起点的剩余60秒总钟。完整矩阵只限16端点，未授权全十日三种子扩展。十八个确认日关闭。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round22/pilot_remote.py --mode poll --output research/maskco_v2_20261203/round22/pilot_poll_NEW
python -B -X utf8 research/maskco_v2_20261203/round22/pilot_remote.py --mode pull --output research/maskco_v2_20261203/round22/pilot_return01
python -B -X utf8 research/maskco_v2_20261203/round22/audit_pilot_local.py --input research/maskco_v2_20261203/round22/pilot_return01 --output research/maskco_v2_20261203/round22/local_audit01.json
```

先看状态、真实进程、tmux及 `chain.exit`。原作业运行或正常结束时不重新launch。每个本地观察目录新建，完整成功才pull。`pilot_launch01` 保存真实启动方案及命令。`PILOT_PROTOCOL.md` 是本轮固定验收方案。
