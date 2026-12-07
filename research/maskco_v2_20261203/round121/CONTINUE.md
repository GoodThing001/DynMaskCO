# 第121轮实测接续

第121轮在十个已准入物流200客开发日实际比较完整双路线、预筛四变体与全起点经济图。搜索种子72529，三臂同日同核，图阶段共用59.2秒切点和60秒总截止。

`smoke01` 的三臂4秒功能试验完成，371次严格复算通过。两种图提案均及时接受，随后使用剩余预算续跑双路线。正式运行 `actual01` 已完成，并在 `RESULTS.md` 汇总。核心和进程登记在 `actual01/plan.json`，按CPU保存日志与退出码，逐日保存三臂全轨迹。正式复算、汇总及完成回执见 `actual01/summary.json` 与 `actual01/complete.json`。

```powershell
python -B -X utf8 research/maskco_v2_20261203/round121/freight_full_seams.py --output research/maskco_v2_20261203/round121/actual01
```
