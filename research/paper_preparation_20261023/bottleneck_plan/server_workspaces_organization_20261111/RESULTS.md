# 服务器历史工作区整理

状态：COMPLETE。22个已结束工作区已退出项目根目录，原件集中归档。没有删除本轮迁移文件。

远端归档根目录：`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/`。

根目录现在只剩`_ofs01r`这一项短名称工作区。其`w/`是TAIL_LABELLED等锁定方案仍引用的冻结运行依赖，原路径保留。

## 分类与映射

|原目录|用途|归档绝对路径|文件数|
|---|---|---|---:|
|`_ces01r`|规范经济Split_987项|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/split_history/_ces01r`|170|
|`_es01r`|早期经济Split|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/split_history/_es01r`|169|
|`_ess01r`|首末客换位Split|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/split_history/_ess01r`|162|
|`_fa01r`|可行解归档实验|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/feasible_archive/_fa01r`|119|
|`_rbs01r`|路线块重排_attempt01|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/route_block_split/_rbs01r`|170|
|`_rbs02r`|路线块重排_attempt02|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/route_block_split/_rbs02r`|1019|
|`_rds01r`|整车分流_attempt01|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/route_dispersal/_rds01r`|164|
|`_rds02r`|整车分流_attempt02|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/route_dispersal/_rds02r`|172|
|`_ts06r`|终点序列策略_attempt06|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/terminal_sequence/_ts06r`|984|
|`_fcr01r`|固定车数组重排_第01轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr01r`|9|
|`_fcr02r`|固定车数组重排_第02轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr02r`|10|
|`_fcr03r`|固定车数组重排_第03轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr03r`|11|
|`_fcr04r`|固定车数组重排_第04轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr04r`|11|
|`_fcr05r`|固定车数组重排_第05轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr05r`|14|
|`_fcr06r`|固定车数组重排_第06轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr06r`|15|
|`_fcr07r`|固定车数组重排_第07轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr07r`|13|
|`_fcr09r`|固定车数组重排_第09轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr09r`|15|
|`_fcr10r`|固定车数组重排_第10轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr10r`|19|
|`_fcr11r`|固定车数组重排_第11轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr11r`|15|
|`_fcr12r`|固定车数组重排_第12轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr12r`|14|
|`_fcr13r`|固定车数组重排_第13轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr13r`|18|
|`_fcr14r`|固定车数组重排_第14轮|`/home/hzeng/project/MASKCO-Main/archive/server_workspaces_20261111/fixed_count_regroup/_fcr14r`|15|

## 完整性与入口

迁移3308个文件，共825,653,618字节；迁移前后逐文件内容核对全部一致，22个旧位置均确认不存在。

整理前确认当前用户无项目路径关联作业、无tmux会话，并检查冻结`_ofs01r/w`中的Python、JSON、Shell文件没有引用本轮被迁移的工作区。主扩展、数据、检查点和运行环境均未移动。

`_ts06r`含未确认完整本地回收的原件，迁至terminal_sequence分类，原件完整保留。历史实验记录中的旧路径保持历史身份；本轮映射是查找这些原件的新入口。

远端新增：

- 项目根目录`服务器目录说明.md`。
- 归档根目录`README.md`及`organization_receipt.json`。
- `_ofs01r/用途说明.md`。

整理前可用空间10.889 GiB，整理后10.889 GiB。本轮是同文件系统归档移动，不将空间的其他变化记为清理收益。上轮实际删除释放2.683 GiB另见server_cleanup_verified_duplicates_20261111/RESULTS.md。

未重启、恢复或补跑实验，历史STOP与NOT_COMPLETE不变；无提交或推送。
