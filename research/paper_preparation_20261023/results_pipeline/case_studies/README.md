# 归档配送路线案例

[论文精简段落](delivery/paper_ready_text.md) · [完整案例分析](delivery/paper_case_analysis.md) · [选例规则](delivery/selection.md) · [图注与图表索引](delivery/figure_captions.md) · [独立回读验证](delivery/independent_reconciliation.json)

使用已完成独立审计的v3跨折开发批次，展示r205、r105和r101三例。原坐标、原有向路线与原排程均保留。两种方法在每例使用相同实例、条件、模型与60秒预算，分别由该登记批次的dev20、dev14进程执行；不同硬件资源与原始运行编号随案例列明。repeat03的活动结果不读取。

## 已有材料盘点

|材料|已有内容|本次补充|
|---|---|---|
|既有results_pipeline/runs/delivery_01|配对差值、方法/实例/批次/条件、原JSON位置|三种中位表现角色的确定性选例及47例完整候选表|
|algorithm_crossfold_20261021/crossfold_audit.json|141项完成审计的开发求解及原作业状态|沿用既有审计身份，不调用路线评价器|
|同目录independent_route_details.json|141份方案的逐车出库/回仓、逐客到达/开始/完成/等待/品质和路线金额|选中六份方案的232条路线、600条客户排程导出、会计分解及解释|
|原vrptwq_instances/*.txt|原100客户与仓库坐标、需求、时窗、服务时间|直接绘制原坐标，导出坐标对照表|
|publication_model_v1.json|品质、相对货值、距离和制冷定义|派生在途货龄、逐客品质价值差和完整客户组金额贡献|
|既有论文结果表图模板|逐路线与逐客字段需求|可直接引用的案例段落及PDF/SVG/PNG图|

盘点覆盖当前结果整理目录、现行跨折审计材料和相关制图工具；当前目录未发现已成形的路线案例图。既有汇总脚本的CSV/JSON导出和路径解析直接复用，补充案例选择、完整客户组归因、路线/时序图与案例文字。

## 选例和解释

三个角色分别取全部47项差值、12项正差、35项非正差的中位数附近，不选最大改善实例；距离中位数的差在小数点后8位相同则按实例编号字典序取较小者。这是结果可见后的描述性规则，不是事先冻结的效应检验。完整候选排名和选中标记在`delivery/selection_candidates.csv`。

相同客户在两种方案中可能分属不同路线。单条路线载货集合不同，不能直接把其收益之差当作同任务差异。脚本把两方案中同车客户相连，形成不重叠的完整客户组。每组在两侧都是若干完整路线的并集，覆盖相同客户；所有组的净效益差严格加总为总差。局部路线图选差额绝对值最大的改变组，全部组均保存在`route_components.csv`。

逐客品质价值差按冻结价格×原需求×两方案归档品质之差计算。出库至完成货龄、等待差和费用分解是记录的算术派生；没有生成新的时刻、重新择时或重新评价方案。解释文字将直接观察和模型会计关系与搜索机制的推测分开。

这些公开数值基准中的实际归档解不等于真实企业实车数据。时间是模型min；0代表原仓库。M/A路线编号仅用于追踪原序列，不代表实车编号。冻结目标没有车辆启用费用；品质与费用只能按其原U标定解释。

## 输出

每例提供五组图，各存PDF、SVG和300dpi PNG：

- `all_routes`：原100客户的两方法完整路线对照，灰色为全部路线，蓝色为解释重点客户组。
- `focused_routes`：同一完整客户集合的局部路线，原坐标、访问箭头、路线编号。
- `outcome_decomposition`：总净效益、品质/距离/制冷费用分解及车辆数。
- `difference_accounting`：品质价值、距离费用、制冷费用对总ΔU的贡献。
- `archived_timing`：代表客户的本车出库、到达、服务开始、完成、客户处等待与品质。

每例机器表包括`metrics.csv`、`coordinates.csv`、`routes.csv`、`customer_schedule.csv`、`customer_pairs.csv`和`route_components.csv`。`case_data.json`保存原批次、任务身份、硬件、种子和来源路径。`detail_pointer`是可直接用于独立审计JSON的完整数组路径；`raw_path`定位求解原记录。合并数据在`delivery/cases.json`。

时序图中的黑段只表示所示客户本人的等待，不表示全路线等待。出库至该客户到达的彩色区间还可能含前序客户的服务和等待，完整明细以机器表为准。

## 复用命令

从项目根目录执行，输出使用本子目录中新的、不存在的目录。

```powershell
python -B research/paper_preparation_20261023/results_pipeline/case_studies/build_cases.py --out research/paper_preparation_20261023/results_pipeline/case_studies/new_delivery
python -B research/paper_preparation_20261023/results_pipeline/case_studies/verify_cases.py --run research/paper_preparation_20261023/results_pipeline/case_studies/new_delivery
```

可用`--summary-run`指定既有汇总目录；当前案例入口仍限定为已审计的v3配对，不会将新批次分数自动替换进历史案例。若要变更案例批次，应先为其归档结构和独立审计明细补充明确读取入口。

`validation.json`核对源坐标对应的归档路线距离、归档时间的内部关系、金额加总和组间差额；`verify_cases.py`独立重开导出CSV并逐项指回原JSON。原始文件、模型、配置、检查点、实验预算与监控任务均不写入。
