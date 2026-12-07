# B 终态收益与搜索轨迹

| 比较 | 净效益提升U | 品质损失减少U | 距离成本减少U | 制冷成本减少U |
|---|---:|---:|---:|---:|
| P-ALNS | +94.196976 | +38.784359 | +53.293291 | +2.119326 |
| P-R | +38.383036 | +21.627847 | +11.907599 | +4.847590 |
| R-ALNS | +55.813941 | +17.156512 | +41.385692 | -2.728263 |

同几何、同种子的名义货值相同。以上为终态成本恒等式分解，三项成本减少之和等于净效益提高；负数表示该成本增加。

| 组件 | 臂 | 完整候选 | 路线请求 | 报告接受数 | 累计墙钟s |
|---|---|---:|---:|---:|---:|
| long | PREFILTER | 25494 | 57226 | 31 | 8.272937 |
| native | PREFILTER | NOT_RECORDED | NOT_RECORDED | 16 | 6.071158 |
| rr | PREFILTER | NOT_RECORDED | 325407 | 3 | 14.835047 |
| swap | PREFILTER | NOT_RECORDED | 71290 | 2 | 3.018915 |
| long | REFERENCE | 20154 | 243092 | 23 | 18.339228 |
| native | REFERENCE | NOT_RECORDED | NOT_RECORDED | 15 | 6.333545 |
| rr | REFERENCE | NOT_RECORDED | 132540 | 0 | 4.734699 |
| swap | REFERENCE | NOT_RECORDED | 43596 | 2 | 1.557253 |

各组件保留原计数口径。未记录的字段标记NOT_RECORDED；native的strict_requests及RR/SWAP的closed_solutions另列于JSON，不混作long的complete_candidates。

P/R对应经济调用中，21/44次源路线完全相同。完整原始迭代、请求、组件计数保存在同名JSON。

这些轨迹来自各臂自身演化的源解及缓存状态，不能把组件报告的即时增益或候选数差当作最终收益差的因果分解。D提供同源固定候选量证据，B/C提供完整同时间终态比较。
