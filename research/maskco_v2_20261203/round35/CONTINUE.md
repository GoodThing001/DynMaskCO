# 第三十五轮完整60秒作业

固定的 Windows CPU7 比较已完成。五秒功能检查 `smoke02/complete.json` 记载三臂通过。12端点位于 `pilot01/`，354条接受记录独立复算通过，见 `RESULTS.md`。原生热图、距离regret和经济regret均使用相同原生循环与接受时钟，保留模型前向、相关移除和贪心规则。组内顺序固定随机化。V1冻结模型加载与编译在求解钟外。

独立审计已生成 `pilot01/independent_summary.json`。原矩阵已结束。第三十六轮沿用本轮 DLL，在相同短时段上比较固定重建次数和固定时间。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round35/summarize.py research/maskco_v2_20261203/round35/pilot01
```

该命令用于完整批次但尚未生成独立审计时。报告按协议比较经济臂与两个同期对照，结论依据60秒净效益和接受后的搜索轨迹。该批为本机共享负载的同平台开发比较，Linux历史端点不与本批混排。18个保留日未进入运行。
