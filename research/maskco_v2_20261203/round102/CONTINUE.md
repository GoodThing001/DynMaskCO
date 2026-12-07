# 路线块匹配的完整500客验证

六个短程端点和正式24端点全部完成。`actual01`的三个退出码均为0。总完成记录、独立复算汇总和逐例端点已保存在该目录，结论见 `RESULTS.md`。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round102/full_match.py --output research/maskco_v2_20261203/round102/actual02
```

上列为使用新目录的复现命令。第107轮从 `actual01` 中选取已审计的切换父解。
