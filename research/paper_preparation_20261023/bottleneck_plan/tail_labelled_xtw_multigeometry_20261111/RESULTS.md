# TAIL_LABELLED 多新几何派生迁移

**COMPLETE / STOP_FIXED_RECIPE_TRANSFER**

10个预先选定的XTW空间投影，每几何5个搜索种子；审计有效250/250。旧批分数不合入。本批不是原XTW标准问题或物理实测。

|LABELLED相对|净效益 U|品质损失 U|距离费 U|制冷费 U|改善几何|最差几何 U|
|---|---:|---:|---:|---:|---:|---:|
|OFS_C|+478.541|+119.615|-569.389|-28.768|8/10|-1.275|
|TAIL_PAIR|+56.266|+0.805|-49.681|-7.390|8/10|-9.114|
|TAIL_TRIPLE|+3.254|-0.686|-2.038|-0.530|8/10|+0.000|
|ALNS|-111.035|-398.324|+460.372|+48.986|4/10|-636.264|

## 判定

{"L_C_mean_ge25": true, "L_C_geometries_ge7": true, "L_C_worst_geometry_ge_minus25": true, "L_PAIR_mean_positive": true, "L_TRIPLE_mean_ge_minus5": true, "L_ALNS_mean_ge25": false, "L_ALNS_geometries_ge7": false}

## 审计与成本

逐记录重建 PASS；回收 PASS；工作器退出0。后审计14812个状态、257620条路线。
累计扣账16410.210463秒，总保护25,200秒；其中初读600秒为保守上界，完整实耗UNKNOWN。

[逐几何配对](paired_by_geometry.csv) · [逐种子配对](paired_by_seed.csv) · [250项状态](matrix_status.csv) · [机制](mechanism_by_geometry.csv) · [费用重建](accounting_reconstruction.json) · [回收](RECOVERY.json)

正式测试、训练、监控、提交和推送均未开启。所有旧STOP及METHOD_FINAL保留。

## 交付关账

上述累计为程序报告生成时点。包含后续机制分析、PPT及最终交付的累计扣账为 **17246.635100秒**，25,200秒保护剩余 **7953.364900秒**；打包下载报告共用阶段实际886.660307/1800秒。初读600秒仍为保守上界，完整实耗UNKNOWN。

[分几何与机制解释](INTERPRETATION.md) · [最终账本](delivery_close.json) · [10页PPT](../paper_briefing_20261111/output/TAIL_LABELLED_研究汇报_10页.pptx)
