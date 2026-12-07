# C 终态收益与搜索轨迹

| 比较 | 净效益提升U | 品质损失减少U | 距离成本减少U | 制冷成本减少U |
|---|---:|---:|---:|---:|
| P-ALNS | +37.227999 | +7.765219 | +27.815795 | +1.646985 |
| P-R | +13.242613 | +3.589793 | +8.697406 | +0.955414 |
| R-ALNS | +23.985386 | +4.175426 | +19.118389 | +0.691571 |

同几何、同种子的名义货值相同。以上为终态成本恒等式分解，三项成本减少之和等于净效益提高；负数表示该成本增加。

| 组件 | 臂 | 完整候选 | 路线请求 | 报告接受数 | 累计墙钟s |
|---|---|---:|---:|---:|---:|
| long | PREFILTER | 17497 | 46455 | 28 | 4.900512 |
| native | PREFILTER | NOT_RECORDED | NOT_RECORDED | 16 | 6.920494 |
| rr | PREFILTER | NOT_RECORDED | 545390 | 8 | 16.328922 |
| swap | PREFILTER | NOT_RECORDED | 415458 | 4 | 16.181437 |
| long | REFERENCE | 17886 | 356559 | 29 | 16.558045 |
| native | REFERENCE | NOT_RECORDED | NOT_RECORDED | 16 | 6.662265 |
| rr | REFERENCE | NOT_RECORDED | 347788 | 7 | 10.693311 |
| swap | REFERENCE | NOT_RECORDED | 275621 | 3 | 10.744803 |

各组件保留原计数口径。未记录的字段标记NOT_RECORDED；native的strict_requests及RR/SWAP的closed_solutions另列于JSON，不混作long的complete_candidates。

P/R对应经济调用中，32/54次源路线完全相同。完整原始迭代、请求、组件计数保存在同名JSON。

这些轨迹来自各臂自身演化的源解及缓存状态，不能把组件报告的即时增益或候选数差当作最终收益差的因果分解。D提供同源固定候选量证据，B/C提供完整同时间终态比较。
