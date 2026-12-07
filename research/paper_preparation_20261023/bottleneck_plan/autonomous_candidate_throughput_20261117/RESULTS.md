# 必要可行性筛除与候选吞吐结果

**COMPLETE / STOP_THROUGHPUT**。
总墙钟2000.997/18000秒。

# 安全筛除吞吐实验 D

COMPLETE / STOP_THROUGHPUT；完整票据22/22。

几何等权CPU比值0.896372，严格请求减少20.62%，加速几何7/11；空候选块4，比值按1计。

门槛：{"all_equivalent": true, "oracle_saving_ge15pct": true, "cpu_ratio_le85pct": false, "faster_ge8": false}
工作器墙钟34.014秒，CPU 33.92656666秒。

请求总计250,178（含缓存访问）。
{"prep_strict": 1100, "core_strict": 246697, "post_closing_strict": 427, "independent": 1954, "forward_attempts": 0}

D为固定候选量工程诊断；B为开发比较；C为已见几何的新种子复核，不是未见几何确认。METHOD_FINAL=False。

B：NOT_RUN。
C：NOT_RUN。

已回收请求总计250,178次（含缓存访问）。
{"prep_strict": 1100, "core_strict": 246697, "post_closing_strict": 427, "independent": 1954, "forward_attempts": 0}

D为固定工作量诊断；B为同时间开发；C为已见几何新种子复核。正式outer-test关闭，METHOD_FINAL=False。历史失败费用独立保留。

## 机制诊断

固定前缀共32,665个不同切点；拒绝8,227，其中QUALITY_AGE 8,073、CAPACITY 152、DEPOT_DURATION 2。仍有20,124个严格不可行候选未被该必要界捕获。原因代码是预筛选证书，不表示原oracle首先失败的约束。

n110、n125各两块均无long候选；它们保留在等权统计中，比值记1、节省记0。本方法不能改善这四块的该邻域吞吐。n129 CPU比0.383929、n115比0.698952，收益集中；n134与n148分别为1.057548和1.040060。

下一假设是增加考虑等待与时窗的必要可行性界。它属于原总授权最多2候选中的第二候选，单独建档autonomous_timewindow_throughput_20261117；本候选保持STOP_THROUGHPUT，B/C保持NOT_RUN，不重跑或降低门槛。总墙钟截止和4次提交上限不变。
