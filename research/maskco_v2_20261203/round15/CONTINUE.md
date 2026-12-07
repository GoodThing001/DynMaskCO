# 第十五轮接续

截至北京时间2026-12-04 18:02，本轮已完成。远端链状态COMPLETE、最终退出0、30区组90终点及Linux独立审计通过，tmux和本次工作器均已退出。原作业不重启。

完整原件已下载至 `batch_return01/`，`local_audit01.json` 用本机原始配送日评价器复算90终点及90共同起点，差均为0。v2减封存v1为−14.738 U，配送日描述性95%区间[−23.456,−6.829]；v2减增强ALNS为+15.892 U，区间[+4.859,+29.409]。主结论及逐日表见 `RESULTS.md`。保持封存v1原身份，v2候选暂不替代v1。

三臂正式工作器、30区组矩阵和独立审计已实现，协议见 `MATCHED_PROTOCOL.md`。运行文件 `bundle02/` 包含十个已登记开发日的真实输入及原逐日留出模型。`bundle01` 和原两臂4秒功能结果保持原身份。

远端正式隔离目录为 `/home/hzeng/project/MASKCO-Main/_maskco_v2_20261204/v1_matched02`，tmux `maskco_v2_v1_matched90_01`。已授权单次启动：三臂4秒功能通过、原生Split与Numba数值验证通过、实时资源准入后自动执行90个60秒端点，随后独立进程审计。全部为既有十日开发资料，十八个保留日关闭。

启动回执保存在本地 `batch_launch01/`。只读跟踪与回收命令：

```powershell
python -B -X utf8 research/maskco_v2_20261203/round15/batch_remote.py --mode poll --output research/maskco_v2_20261203/round15/batch_poll_NEW
python -B -X utf8 research/maskco_v2_20261203/round15/batch_remote.py --mode pull --output research/maskco_v2_20261203/round15/batch_return01
```

`poll` 每次目标目录必须新建。先读实际 `chain_state.json`、`chain.exit`、tmux及工作器PID；存在进程时继续既有工作，禁止再次launch。`pull` 只接受完整独立审计成功的90端点。最后把下载的三臂路线交给本机 `FreightDevTask.evaluate(audit=True)`，对比逐日三种子和国家分层区间。

原生v1使用原f0_r0、seed2000、1440更新、CPU JAX，原算法和六份源码保持原字节。Numba0.61.2及llvmlite0.44.0仅在前次私有vendor安装；共享环境和原库不改动。正式工作器在各自输出/native构建原生源码副本，原构建锁不写入。
