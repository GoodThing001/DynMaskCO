# 三来源五臂执行记录

135 个端点于北京时间 2026-12-04 13:25 启动。Python 调度进程 PID 27988，原执行会话 34811。CPU5/7 各负责独立队列，启动时可用内存 2,559,414,272 字节，磁盘可用 74,840,027,136 字节。 [参数、资源及区组分配](external_staged_online01/plan.json)

每个区组将日志和退出码写入 `external_staged_online01/<case>.log`、`external_staged_online01/<case>.exit`。该目录下的 `complete.json` 会在 135 个端点全部完成后记录计时和数量。外层顺序启动独立复算，并分别向 `external_batch01.exit`、`external_audit01.exit` 写入退出码。 [方案和复算入口](EXTERNAL_STAGED_PROTOCOL.md)

北京时间 2026-12-04 14:34 批次完成。主批与独立复算退出码均为 0，135 个端点和 9,325 条解记录全部通过。 [结果](RESULTS.md) · [独立审计](external_staged_audit01.json)
