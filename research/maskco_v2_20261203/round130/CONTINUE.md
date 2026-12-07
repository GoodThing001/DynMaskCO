# 第130轮执行与接续

第130轮协议为两臂完整预算比较，唯一干预是末段预筛全起点使用一层或二层。执行器沿用第122轮相同的实际时钟与第127轮的构图函数。两臂从原上游共同初解完整重跑，搜索种子72541。正式矩阵只读取已准入的五个GH与三个XTW开发母实例。

第122轮完成并通过复算、已登记各计算道退出后，再按实时资源选测试核。以下以逻辑CPU3做短程功能试验，完整矩阵的核可按当时可用资源从1、3、5、7中调配。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round130/full_hierarchy.py --cpus 3 --smoke --output research/maskco_v2_20261203/round130/smoke01
python -B -X utf8 research/maskco_v2_20261203/round130/full_hierarchy.py --cpus 1 3 5 --output research/maskco_v2_20261203/round130/actual01
```

短程功能试验包含一个GH母、一个XTW母的两臂。`smoke01` 已完成四端点，710次复算最大误差为0，两臂在两个来源的图提案均及时。正式矩阵 `actual01` 的16端点、6,708次原模型复算和CPU1/3/5退出回执均已完成。实际结果与阶段分解见 `RESULTS.md`，完整轨迹汇总和资源登记见 `actual01/summary.json`、`complete.json`、`plan.json`。
