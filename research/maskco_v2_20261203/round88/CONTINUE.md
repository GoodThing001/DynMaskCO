# GH追加种子的既有作业

短时功能试验和正式20端点均已完成。正式 `actual01` 的CPU3/5/7日志、退出码和严格复算均已落盘，见 `RESULTS.md`。先前的种子72319和十八个保留确认日沿用各自身份。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round88/gh_seeds.py --output research/maskco_v2_20261203/round88/actual01
```

第90轮使用十个本轮真实父解测同状态归因。
