# GH500实际完整预算

三臂功能和正式15端点均已完成。正式 `actual01` 使用逻辑CPU5/7，同一母的三臂在同一逻辑核上依次执行，原日志、各母回执和完整审计均已落盘，见 `RESULTS.md`。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round81/gh_full.py --output research/maskco_v2_20261203/round81/actual01
```

通过原任务数值复算的五个GH完整双路线轨迹分别为第83、84轮提供独立的新来源后段。结果按同母与原定种子配对。
